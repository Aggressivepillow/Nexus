"""Part labels that StarStrings leaves out, taken from the other StarStrings-style packs.

StarStrings stays the file that is installed. The other packs share its mission changes and differ in how they name parts, so
only one thing is read from them: the class, size and grade (or tracking type, or bomb size) they put on a name StarStrings left bare.
The label is rewritten in StarStrings' own "Mil/1/A" form in front of StarStrings' own name, so none of their text reaches the game
file, and a pack that has fallen behind a patch can't bring back old text. Neither pack states a licence: nothing of theirs is stored
or shipped with Nexus; they are downloaded during an install the player starts.
"""
import re
import urllib.request

from . import starstrings

RAW='https://raw.githubusercontent.com/'
# Order matters: the first states the size in the name, so it wins over the second, which only has it in the key.
SOURCES=(RAW+'BeltaKoda/ScCompLangPackRemix/main/LIVE/data/Localization/english/global.ini',
         RAW+'ExoAE/ScCompLangPack/main/ScCompLangPack/data/Localization/english/global.ini')
CLASSES={'M':'Mil','I':'Ind','C':'Civ','R':'Cmp','S':'Sth','Military':'Mil','Industrial':'Ind','Civilian':'Civ','Competition':'Cmp','Stealth':'Sth'}
FRONT=re.compile(r'([MICRS])(\d)([A-D]) (.+)')
BEHIND=re.compile(r'(.+) (Military|Industrial|Civilian|Competition|Stealth) ([A-D])')
TRACKING=re.compile(r'(?:G-)?(IR|EM|CS) (.+)')
BOMB=re.compile(r'(B\d{1,2}) (.+)')
SIZE=re.compile(r'_s(\d\d)(?:_|\Z)')


def label(key,name,theirs):
    """The label their line puts on exactly this name, or ''."""
    if (m:=FRONT.fullmatch(theirs)) and m[4].strip()==name:return f'{CLASSES[m[1]]}/{m[2]}/{m[3]} '
    if (m:=BEHIND.fullmatch(theirs)) and m[1].strip()==name and (size:=SIZE.search(key)):return f'{CLASSES[m[2]]}/{int(size[1])}/{m[3]} '
    if (m:=TRACKING.fullmatch(theirs)) and m[2].strip()==name:return f'[{m[1]}] '
    if (m:=BOMB.fullmatch(theirs)) and m[2].strip()==name:return m[1]+' '
    return ''


def names(data):
    """{key: value} of the item name lines of a text file."""
    found={}
    for line in data.decode('utf-8-sig').split('\n'):
        key,mark,value=line.removesuffix('\r').partition('=')
        key=key.split(',')[0].casefold()
        if mark and key.startswith('item_name'):found[key]=value
    return found


def fill(data,others):
    """(the text file with labels added to bare part names, how many). Every other byte stays."""
    lines=data.split(b'\n');count=0
    for i,line in enumerate(lines):
        if b'=' not in line:continue
        head,_,tail=line.partition(b'=');ending=b'\r' if tail.endswith(b'\r') else b''
        key=head.decode('utf-8-sig','replace').split(',')[0].casefold()
        if not key.startswith('item_name'):continue
        value=tail.removesuffix(b'\r').decode('utf-8','replace');name=value.strip()
        if not name:continue
        tag=next((t for other in others if (t:=label(key,name,other.get(key,'').strip()))),'')
        if tag:lines[i]=head+b'='+tag.encode()+tail.removesuffix(b'\r')+ending;count+=1
    return b'\n'.join(lines),count


def download(url,op):
    req=urllib.request.Request(url,headers={'Accept':'text/plain','User-Agent':starstrings._agent()})
    return starstrings._read(op,req,starstrings.MAX_INI)


def add(data,op=None):
    """(the text file, a line for the player). A pack that can't be had is skipped and said."""
    op=op or starstrings.opener();others=[];missed=0
    for url in SOURCES:
        try:
            pack=download(url,op);starstrings.validate_ini(pack);others.append(names(pack))
        except (OSError,ValueError):missed+=1
    out,count=fill(data,others)
    note=f'Labels from other StarStrings-style packs added to {count} more item names.'
    if missed:note+=f' {missed} of {len(SOURCES)} of those packs could not be downloaded.'
    return out,note
