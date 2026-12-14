"""Local synchronization presets. Loading a preset does not authorize network access."""
import json
import os
import tempfile
from pathlib import Path
from .scheduled_refresh import validate_batch
from .automatic_refresh import scope
from .market_schedule import validate_names,selection
from .core import strict_small_json

LIMIT=64*1024


def validate(raw):
    if not isinstance(raw,dict) or set(raw)!={'format','wiki','market'} or raw['format']!=1 or type(raw['format']) is not int:
        raise ValueError('Invalid synchronization preset.')
    wiki,market=raw['wiki'],raw['market']
    if wiki is not None:
        if not isinstance(wiki,dict) or set(wiki)!={'targets','version','minutes','automatic','path'}:raise ValueError('Invalid Wiki preset.')
        if type(wiki['automatic']) is not bool or type(wiki['minutes']) is not int or not 60<=wiki['minutes']<=10080:raise ValueError('Invalid Wiki schedule.')
        targets=(scope if wiki['automatic'] else validate_batch)(wiki['targets'],wiki['version'])
        path=wiki['path']
        if wiki['automatic']:
            if path is not None:raise ValueError('Automatic schedule must not contain proposal path.')
        elif not isinstance(path,str) or not path or len(path)>4096 or any(ord(c)<32 for c in path) or not Path(path).is_absolute() or Path(path).suffix.lower()!='.json':
            raise ValueError('Reviewed schedule requires an absolute JSON proposal path.')
        wiki={**wiki,'targets':','.join(n for n,_ in targets),'version':wiki['version'].strip()}
    if market is not None:
        if not isinstance(market,dict) or set(market)!={'catalog','names','minutes'} or type(market['catalog']) is not bool or type(market['minutes']) is not int or not 15<=market['minutes']<=60:
            raise ValueError('Invalid market preset.')
        if market['catalog']:
            if market['names']!=[]:raise ValueError('Catalog preset rediscovers local names on resume.')
        else:
            market={**market,'names':list(validate_names(market['names'],8))}
    return {'format':1,'wiki':wiki,'market':market}


def save(path,raw):
    data=json.dumps(validate(raw),ensure_ascii=False,allow_nan=False).encode('utf-8')
    if len(data)>LIMIT:raise ValueError('Preset exceeds size limit.')
    path=Path(path)
    fd,tmp=tempfile.mkstemp(prefix='.sync-',dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as stream:stream.write(data)
        os.replace(tmp,path)
    finally:Path(tmp).unlink(missing_ok=True)


def load(path):
    with Path(path).open('rb') as stream:raw=stream.read(LIMIT+1)
    if len(raw)>LIMIT:raise ValueError('Preset exceeds size limit.')
    return validate(strict_small_json(raw.decode('utf-8'),max_depth=16))


def capture(wiki,repeat,market):
    """Capture only recurring settings, never deadlines or transient authorization."""
    config={'format':1,'wiki':None,'market':None}
    if wiki is not None and repeat:
        targets,version,path,_=wiki
        config['wiki']={'targets':targets,'version':version,'minutes':repeat,'automatic':path is None,'path':None if path is None else str(Path(path).resolve())}
    if market is not None:
        names,minutes,_=market
        catalog=isinstance(names,tuple)
        config['market']={'catalog':catalog,'names':[] if catalog else list(selection(names)),'minutes':minutes}
    return validate(config)
