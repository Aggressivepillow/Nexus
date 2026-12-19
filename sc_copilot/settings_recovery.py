"""Portable UI preferences only. Never restore executable paths or enable audio."""
import hashlib
import json
import re
from pathlib import Path
from .settings import DEFAULTS,MAX_SETTINGS_BYTES,VOICE_ON,validate
from .core import strict_small_json,validate_local_model

KEYS=('model','rate','volume','overlay_opacity')
FORMAT='sc-copilot-portable-settings-v1'

def read(path):
    with Path(path).open('rb') as f:raw=f.read(MAX_SETTINGS_BYTES+1)
    if len(raw)>MAX_SETTINGS_BYTES:raise ValueError('Settings file too large.')
    return raw

def checked(values):
    if not isinstance(values,dict) or set(values)!=set(KEYS):raise ValueError('Unexpected portable settings fields.')
    valid=validate(values)
    for k,v in values.items():
        if type(v) is not type(DEFAULTS[k]) or valid[k]!=v:raise ValueError('Invalid portable setting: '+k)
    validate_local_model(valid['model'])
    return {k:valid[k] for k in KEYS}

def write_new(path,raw):
    with Path(path).open('xb') as f:f.write(raw)

def export(source,destination):
    if Path(source).resolve()==Path(destination).resolve():raise ValueError('Select a separate backup file.')
    obj=strict_small_json(read(source).decode('utf-8'))
    if not isinstance(obj,dict):raise ValueError('Expected saved desktop settings.')
    values=checked({k:obj.get(k,DEFAULTS[k]) for k in KEYS})
    raw=json.dumps({'format':FORMAT,'settings':values},sort_keys=True,indent=2).encode('utf-8')
    write_new(destination,raw)
    return 'Portable settings exported. SHA-256: '+hashlib.sha256(raw).hexdigest()+'. Keep separately with the trusted backup; no model paths, microphone settings or player records included.'

def recover(source,expected,destination,*,protected=None):
    if not isinstance(expected,str) or not re.fullmatch(r'[0-9a-fA-F]{64}',expected):raise ValueError('Provide trusted SHA-256.')
    src,dest=Path(source),Path(destination)
    if src.resolve()==dest.resolve() or (protected is not None and dest.resolve()==Path(protected).resolve()):
        raise ValueError('Choose a separate new recovery file, not active settings.')
    raw=read(src)
    if hashlib.sha256(raw).hexdigest()!=expected.lower():raise ValueError('Settings backup checksum mismatch.')
    obj=strict_small_json(raw.decode('utf-8'))
    if not isinstance(obj,dict) or set(obj)!={'format','settings'} or obj['format']!=FORMAT:raise ValueError('Unsupported portable settings format.')
    values=checked(obj['settings'])
    output={**DEFAULTS,**{k:False for k in VOICE_ON},**values}   # recovery never turns audio on
    write_new(dest,json.dumps(output,indent=2).encode('utf-8'))
    return 'Created separate recovered desktop settings file. Local paths and voice activation reset to defaults. Active configuration unchanged; close the app before manually replacing desktop-settings.json.'
