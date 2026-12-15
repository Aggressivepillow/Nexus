"""Defense in depth for local model inputs; serialization is not a security sandbox."""
import json
import unicodedata

def untrusted(value):
    """Serialize data with visible escapes for chat-template delimiters and controls."""
    raw=json.dumps(value,ensure_ascii=False,separators=(',',':'))
    return ''.join(
        '\\u%04x'%ord(c) if c in '<>[]' or unicodedata.category(c) in ('Cc','Cf','Zl','Zp') else c
        for c in raw
    )

def valid_argument(value):
    return (isinstance(value,str) and 1<=len(value)<=100 and bool(value.strip())
            and '|' not in value and not value.lstrip().startswith('/')
            and all(unicodedata.category(c) not in ('Cc','Cf','Cs','Zl','Zp') for c in value))
