"""Conservative submission decisions for local voice transcripts."""
def auto_allowed(text,existing,*,armed,visible,busy):
    if not armed or not visible or busy or existing.strip():return False
    if not isinstance(text,str) or not 1<=len(text.strip())<=2000:return False
    if any(ord(c)<32 for c in text) or text.lstrip().startswith('/'):return False
    if text.strip().casefold() in ('explore on','explore off'):return False
    return True
