"""Application-level limits; not operating-system memory quotas."""
MAX_MODEL_CHARS=65536
MAX_HISTORY_QUESTION=33000
MAX_HISTORY_ANSWER=1048576
MAX_HISTORY_ROWS=10000
MAX_DISPLAY_APPEND=65536
MAX_DISPLAY_BLOCKS=2000
MAX_DISPLAY_CHARS=524288

def display_excerpt(text,limit=MAX_DISPLAY_APPEND):
    if not isinstance(text,str):text=str(text)
    if len(text)<=limit:return text
    notice='\n[Display truncated; original result exceeds display limit.]'
    return text[:limit-len(notice)]+notice
