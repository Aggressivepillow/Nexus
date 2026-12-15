"""Defense in depth for local model inputs; serialization is not a security sandbox."""
import json
import unicodedata

def untrusted(value):
    """Serialize data with visible escapes for chat-template delimiters and controls."""
    if isinstance(value,str):
        raw=json.dumps(value,ensure_ascii=False)
        return ''.join(
            ('\\u%04x'%ord(c) if ord(c)<=0xffff else json.dumps(c,ensure_ascii=True)[1:-1]) if c in '<>[]' or unicodedata.category(c) in ('Cc','Cf','Zl','Zp') else c
            for c in raw
        )
    if isinstance(value,dict):
        return '{'+','.join(untrusted(k)+':'+untrusted(v) for k,v in value.items())+'}'
    if isinstance(value,(tuple,list)):
        return '['+','.join(untrusted(v) for v in value)+']'
    return json.dumps(value,allow_nan=False)

def valid_argument(value):
    return (isinstance(value,str) and 1<=len(value)<=100 and bool(value.strip())
            and '|' not in value and not value.lstrip().startswith('/')
            and all(unicodedata.category(c) not in ('Cc','Cf','Cs','Zl','Zp') for c in value))
