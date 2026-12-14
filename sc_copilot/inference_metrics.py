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
