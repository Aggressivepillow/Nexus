"""UI input boundary, not advisor execution or semantic validation."""
import json
from .engineering import decode
from .gameplay import JSON_TAILS,split_args

def prepare(entry,raw):
    if not isinstance(raw,str):raise ValueError('Planner input must be text.')
    if not entry.example:return entry.verb
    if len(raw)+len(entry.verb)+1>33000:raise ValueError('Planner input exceeds 33,000 characters.')
    if entry.verb in JSON_TAILS:
        count=JSON_TAILS[entry.verb]
        parts=split_args(entry.verb,raw)
        if len(parts)!=count+1 or any(not p for p in parts):
            raise ValueError('Enter the required arguments and JSON scenario. Use the scenario editor or graphical form where available.')
        obj=decode(parts[-1])
        if not isinstance(obj,(dict,list)):raise ValueError('Scenario must be a JSON object or array.')
        parts[-1]=json.dumps(obj,ensure_ascii=False,allow_nan=False,separators=(',',':'))
        raw=' | '.join(parts)
    if len(raw)+len(entry.verb)+1>33000:raise ValueError('Planner input exceeds 33,000 characters.')
    return entry.verb+' '+raw
