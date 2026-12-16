"""Optional server-reported timing, not independently measured GPU performance."""
def parse_metrics(payload):
    if not isinstance(payload,dict):return {}
    result={}
    for key in ('total_duration','load_duration','prompt_eval_duration','eval_duration'):
        value=payload.get(key)
        if type(value) is int and 0<=value<=10**15:
            result[key+'_ms']=round(value/10**6,3)
    for key in ('prompt_eval_count','eval_count'):
        value=payload.get(key)
        if type(value) is int and 0<=value<=10**7:result[key]=value
    for count,duration,label in [('prompt_eval_count','prompt_eval_duration','prompt_tokens_per_second'),
                                 ('eval_count','eval_duration','generated_tokens_per_second')]:
        n=payload.get(count);d=payload.get(duration)
        if count in result and duration+'_ms' in result and d>0:
            rate=n*10**9/d
            if rate<=10**7:result[label]=round(rate,2)
    return result


def _number(value, maximum):
    import math
    return value if type(value) in (int,float) and math.isfinite(value) and 0 <= value <= maximum else None


def timing_summary(rows):
    """Summarize successful observations only; missing server fields stay unknown."""
    from statistics import median
    def values(key, server=False):
        result=[]
        for row in rows:
            if row.get('status')!='ok':continue
            metrics=row.get('server_metrics')
            source=metrics if server and isinstance(metrics,dict) else ({} if server else row)
            n=_number(source.get(key),10**9)
            if n is not None:result.append(n)
        return result
    fields={'request_ms':('request_ms',False),'reply_pipeline_ms':('pipeline_ms',False),
            'load_ms':('load_duration_ms',True),'prompt_ms':('prompt_eval_duration_ms',True),
            'generation_ms':('eval_duration_ms',True),'tokens_per_second':('generated_tokens_per_second',True),
            'server_total_ms':('total_duration_ms',True)}
    result={'attempts':len(rows),'successful':sum(row.get('status')=='ok' for row in rows)}
    for label,(source,on_server) in fields.items():
        samples=values(source,on_server)
        result['median_'+label]=round(median(samples),2) if samples else None
        result[label+'_samples']=len(samples)
    if result['load_ms_samples'] and result['server_total_ms_samples']:
        # Only compare load and total on the same observations.
        ratios=[]
        for row in rows:
            metrics=row.get('server_metrics')
            if row.get('status')!='ok' or not isinstance(metrics,dict):continue
            load=_number(metrics.get('load_duration_ms'),10**9)
            total=_number(metrics.get('total_duration_ms'),10**9)
            if load is not None and total and load<=total:ratios.append(load/total)
        if ratios and median(ratios)>=.5:
            result['observation']='Model loading accounts for at least half of the median paired server duration. A smaller model may help; managed mode still requests release to protect gameplay.'
    return result


class InferenceSession:
    """Opt-in bounded metadata only; no prompts, replies, timestamps or disk writes."""
    def __init__(self, limit=120):
        from collections import deque
        from threading import Lock
        if type(limit) is not int or not 1<=limit<=240:raise ValueError('Invalid history limit.')
        self._lock=Lock()
        self._rows=deque(maxlen=limit)
        self._enabled=False
        self._epoch=0

    def configure(self, enabled):
        if type(enabled) is not bool:raise ValueError('Expected boolean.')
        with self._lock:
            self._enabled=enabled
            self._epoch+=1
            self._rows.clear()

    def clear(self):
        with self._lock:
            self._epoch+=1
            self._rows.clear()

    def ticket(self):
        with self._lock:
            return self._epoch if self._enabled else None

    def record(self, ticket, model, context, generation, status, request_ms, pipeline_ms, metrics):
        from .core import validate_local_model
        if ticket is None:return
        try:validate_local_model(model)
        except ValueError:return
        if (type(context) is not int or not 1<=context<=16384 or type(generation) is not int
                or not 1<=generation<=1500 or status not in ('ok','failed')):return
        request_ms=_number(request_ms,10**9);pipeline_ms=_number(pipeline_ms,10**9)
        if request_ms is None or pipeline_ms is None or pipeline_ms<request_ms:return
        keys=('total_duration_ms','load_duration_ms','prompt_eval_duration_ms','eval_duration_ms',
              'prompt_eval_count','eval_count','prompt_tokens_per_second','generated_tokens_per_second')
        safe={}
        if status=='ok' and isinstance(metrics,dict):
            for key in keys:
                value=_number(metrics.get(key),10**9)
                if value is not None:safe[key]=value
        row={'model':model,'context':context,'generation_cap':generation,'status':status,
             'request_ms':round(request_ms,2),'pipeline_ms':round(pipeline_ms,2),'server_metrics':safe}
        with self._lock:
            if self._enabled and ticket==self._epoch:self._rows.append(row)

    def report(self):
        with self._lock:
            rows=list(self._rows);enabled=self._enabled
        groups={}
        for row in rows:
            key=(row['model'],row['context'],row['generation_cap'])
            groups.setdefault(key,[]).append(row)
        return {'enabled':enabled,'summary':timing_summary(rows),
                'by_model_and_budget':[{'model':m,'context':c,'generation_cap':g,**timing_summary(group)}
                                       for (m,c,g),group in groups.items()],
                'scope':'Session-only final local model request timings and request-to-model-completion wall time; excludes speech playback and final reply formatting. No prompts or answers retained.'}
