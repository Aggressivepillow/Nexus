"""Strict import boundaries; validate before replacing live knowledge."""
import json
import re
import stat
import zipfile
from pathlib import Path

MAX_BYTES=512*1024*1024
MAX_MEMBERS=2048
MAX_CATEGORIES=512
MAX_RECORDS=1000000
MAX_RECORD_BYTES=8*1024*1024
SNAPSHOT='sc_absolute_complete_kb.json'

def read_snapshot(path):
    from .core import strict_small_json
    path=Path(path)
    if path.suffix.lower() not in ('.json','.zip'):
        raise ValueError('Choose a JSON or ZIP knowledge snapshot.')
    if not path.is_file() or path.stat().st_size>MAX_BYTES:
        raise ValueError('Invalid snapshot file or size exceeds 512 MiB.')
    try:
        if path.suffix.lower()=='.zip':
            with zipfile.ZipFile(path) as archive:
                members=archive.infolist()
                if len(members)>MAX_MEMBERS:raise ValueError('Too many ZIP members.')
                names=[i for i in members if i.filename==SNAPSHOT]
                if len(names)!=1:raise ValueError('ZIP must contain exactly one supported snapshot.')
                info=names[0]
                mode=stat.S_IFMT(info.external_attr>>16)
                if info.is_dir() or mode not in (0,stat.S_IFREG) or info.flag_bits&1:
                    raise ValueError('Snapshot ZIP member must be an unencrypted regular file.')
                if not 0<info.file_size<=MAX_BYTES or info.compress_type not in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED):
                    raise ValueError('Unsupported snapshot compression or size.')
                with archive.open(info) as f:raw=f.read(MAX_BYTES+1)
                if len(raw)!=info.file_size:raise ValueError('Snapshot member size mismatch.')
        else:
            with path.open('rb') as f:raw=f.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES:raise ValueError('Snapshot exceeds 512 MiB.')
        data=strict_small_json(raw.decode('utf-8'),max_depth=64)
    except (zipfile.BadZipFile,NotImplementedError,UnicodeError,RuntimeError,RecursionError) as exc:
        raise ValueError('Malformed or unsupported knowledge snapshot.') from exc
    if not isinstance(data,dict) or not 1<=len(data)<=MAX_CATEGORIES:
        raise ValueError('Invalid knowledge snapshot categories.')
    count=0
    for category,rows in data.items():
        validate_category(category)
        if not isinstance(rows,list):raise ValueError('Invalid knowledge record collection.')
        count+=len(rows)
        if count>MAX_RECORDS:raise ValueError('Knowledge record limit exceeded.')
    if not count:raise ValueError('Empty knowledge snapshot.')
    return data

def validate_category(category):
    if not isinstance(category,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}',category):
        raise ValueError('Invalid knowledge category.')

def record_fields(row):
    if not isinstance(row,dict):raise ValueError('Invalid knowledge record.')
    fields=[]
    for keys,default,limit in (
        (('name','title','uuid'),'Unnamed',1024),
        (('web_url','rsi_url','api_url','link'),'Imported snapshot',8192),
        (('version','game_version'),'Unknown',120),
    ):
        value=next((row[k] for k in keys if row.get(k)),default)
        if not isinstance(value,(str,int)) or type(value) is bool:
            raise ValueError('Invalid knowledge record metadata.')
        value=str(value)
        if keys[0]=='name':
            # Index label only (body keeps the provider text): providers occasionally
            # put line breaks in titles, which would otherwise reject the whole category.
            value=' '.join(part.strip() for part in re.split(r'[\t\r\n]+',value) if part.strip()) or default
        if len(value)>limit or any(ord(c)<32 or ord(c)==127 for c in value):
            raise ValueError('Invalid knowledge record metadata length or control character.')
        fields.append(value)
    try:
        body=json.dumps(row,ensure_ascii=False,allow_nan=False)
        if len(body.encode('utf-8'))>MAX_RECORD_BYTES:raise ValueError('Knowledge record exceeds 8 MiB.')
    except (UnicodeError,RecursionError) as exc:raise ValueError('Invalid knowledge record text.') from exc
    return fields[0],body,fields[1],fields[2]
