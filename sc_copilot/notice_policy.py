"""Bounded notification policy for declared in-game records."""
PRIORITY={'threat':0,'condition':1,'availability':2,'claim':3,'expedition':4,'survey':5}
MAX_VISIBLE=40

def prioritized(notices):
    return dict(sorted(notices.items(),key=lambda item:(PRIORITY.get(item[0].partition(':')[0],99),item[0])))

def fresh_notices(notices,seen):
    ordered=prioritized({k:v for k,v in notices.items() if isinstance(k,str) and isinstance(v,str)})
    fresh=[v[:400] for k,v in ordered.items() if k not in seen]
    return fresh[:MAX_VISIBLE],set(ordered),max(0,len(fresh)-MAX_VISIBLE)

def may_speak(*,enabled,visible,busy,recording,transcribing,wake,conversation,speech,dialogue):
    return enabled and visible and not any((busy,recording,transcribing,wake,conversation,speech,dialogue))

def spoken_summary(messages,omitted=0):
    if not messages:return ''
    extra=len(messages)-1+omitted
    return messages[0]+(f' {extra} additional local reminders; review the text output and your records.' if extra else '')
