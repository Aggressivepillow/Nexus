"""Bounded local NDJSON generation with cooperative cancellation."""
from .resource_limits import MAX_MODEL_CHARS

class GenerationCancelled(OSError):
    pass

def read_stream(response,cancel,progress=None):
    from .core import strict_small_json
    parts=[];size=0;total=0;last=0
    while True:
        if cancel.is_set():raise GenerationCancelled()
        raw=response.readline(2*1024*1024+1)
        if cancel.is_set():raise GenerationCancelled()
        total+=len(raw)
        if not raw or total>2*1024*1024:raise ValueError('Incomplete or oversized stream')
        row=strict_small_json(raw.decode('utf-8'))
        if not isinstance(row,dict) or row.get('error') or not isinstance(row.get('message'),dict):raise ValueError('Invalid stream record')
        content=row['message'].get('content','')
        if not isinstance(content,str):raise ValueError('Invalid stream content')
        size+=len(content)
        if size>MAX_MODEL_CHARS:raise ValueError('Oversized stream text')
        parts.append(content)
        if progress and (size-last>=256 or (size and not last)):
            progress(size);last=size
        if row.get('done') is True:
            text=''.join(parts)
            if not text.strip():raise ValueError('Empty stream')
            return text,row
