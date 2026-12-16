"""FTS candidate narrowing for exact SQL predicates; no ranking or schema changes."""
import re

def exact_filter(category=None,name=None):
    parts=[]
    if category is not None:
        if not isinstance(category,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}',category):
            raise ValueError('Exact category required.')
        parts.append('category : "'+category+'"')
    # Restrict name optimization to simple ASCII words. Other names retain
    # their original SQL equality scan to preserve tokenizer/case semantics.
    if isinstance(name,str) and re.fullmatch(r'[A-Za-z0-9]+(?: [A-Za-z0-9]+)*',name):
        parts.append('name : "'+name+'"')
    if not parts:return '',()
    return ' AND records MATCH ?',(' AND '.join(parts),)
