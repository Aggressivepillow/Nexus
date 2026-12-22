"""The player's own pronunciation list for ship, place and other names, on top of the built-in kokoro_g2p.LEXICON.

A plain text file, ``pronunciations.txt`` in the data folder, one name per line::

    Quantanium = kwon-TAY-nee-um      # sounds like: syllables, stressed one in CAPITALS
    Olisar = oh-lih-sar               # no capitals: the first syllable takes the stress
    Pyro = /pˈIɹO/                    # advanced: Kokoro phonemes between slashes

Kokoro turns a "sounds like" spelling into phonemes with simple phonics rules (``phonics``), so it needs no
phonetics knowledge. The
Windows voice and Piper get the same spelling swapped into the text instead (phoneme lines only work with Kokoro).
The file is untrusted input: size, line and entry caps, strict character sets, and bad lines are reported, not used.
"""
import re
from pathlib import Path

from . import safe_store

FILE='pronunciations.txt'
MAX_BYTES=64_000
MAX_ENTRIES=500
NAME=re.compile(r"[A-Za-z0-9][A-Za-z0-9'’.\-]{0,39}")
SOUNDS=re.compile(r"[A-Za-z][A-Za-z' \-]{0,79}")
SYLLABLE=re.compile(r"[A-Za-z']+")
VOWELS=set('AIOWYaeiouæɑɐɒɔəɚɛɜɪʊʌᵻ')
TEMPLATE='''# Nexus pronunciation list. One name per line:  Name = how it sounds
# Write the sound with ordinary syllables, hyphens between them, and the stressed one in CAPITALS.
# Names are single words and match any capitalisation. Lines starting with # are ignored.
# Your lines win over Nexus's built-in list. Save, then use Hear it to check.
#
# Examples (remove the # to use one):
# Quantanium = kwon-TAY-nee-um
# Olisar = OH-lih-sar
# Advanced, Kokoro voice only: phonemes between slashes, e.g.  Pyro = /pˈIɹO/
'''


def path(data_dir):
    return Path(data_dir)/FILE


def parse(text):
    """(entries, problems). entries: {name: ('sounds', spelling) | ('phonemes', symbols)}; problems: [(line no, why)]."""
    from .kokoro_voice import VOCAB
    entries={};problems=[]
    if not isinstance(text,str):return entries,[(0,'Not text.')]
    if len(text.encode('utf-8'))>MAX_BYTES:return entries,[(0,f'The list is over {MAX_BYTES//1000} KB.')]
    for number,raw in enumerate(text.splitlines(),1):
        line=raw.split('#',1)[0].strip()
        if not line:continue
        name,eq,sound=line.partition('=')
        name=name.strip();sound=sound.strip()
        if not eq:problems.append((number,'Missing "=". Write: Name = how it sounds.'));continue
        if not NAME.fullmatch(name):problems.append((number,'Name must be one word: letters, digits, apostrophes or hyphens.'));continue
        if len(entries)>=MAX_ENTRIES and name not in entries:problems.append((number,f'More than {MAX_ENTRIES} names.'));continue
        if sound.startswith('/'):
            symbols=sound.strip('/').strip()
            if not symbols or not sound.endswith('/') or len(symbols)>80 or any(c not in VOCAB or c in ' ;:,.!?—…"()“”' for c in symbols):
                problems.append((number,'Phonemes must sit between slashes and use Kokoro symbols only.'));continue
            entries[name]=('phonemes',symbols)
        elif SOUNDS.fullmatch(sound) and SYLLABLE.search(sound):entries[name]=('sounds',' '.join(sound.split()))
        else:problems.append((number,'Write the sound with letters, spaces, hyphens or apostrophes only.'))
    return entries,problems


_cache={}


def load(data_dir):
    """Entries from the file (cached until it changes). A missing or unreadable file gives {}."""
    file=path(data_dir)
    try:
        info=file.stat()
        if info.st_size>MAX_BYTES:return {}
        key=(str(file),info.st_mtime_ns,info.st_size)
        if _cache.get('key')!=key:
            _cache['entries']=parse(file.read_text(encoding='utf-8',errors='replace'))[0];_cache['key']=key
        return dict(_cache['entries'])
    except OSError:return {}


def read(data_dir):
    """Text for the editor: the file, or the starter template. Raises OSError when the list exists but can't be read:
    showing the template then would let Save replace the player's list with it."""
    file=path(data_dir)
    try:
        if file.stat().st_size<=MAX_BYTES:return file.read_text(encoding='utf-8',errors='replace')
    except FileNotFoundError:pass
    return TEMPLATE


def _damaged(raw):
    """Not plain UTF-8 text (saved in another encoding, or filled with zeros by a crash)."""
    try:return '\0' in raw.decode('utf-8')
    except UnicodeDecodeError:return True


def save(data_dir,text):
    """Write the list if every line is valid. Returns the problems; nothing is written when there are any."""
    entries,problems=parse(text)
    if problems:return problems
    safe_store.write(path(data_dir),text if text.endswith('\n') else text+'\n',limit=MAX_BYTES,check=_damaged)
    _cache.clear()
    return []


def spoken(sound):
    """'kwon-TAY-nee-um' -> 'kwon tay nee um': the spelling other voices read out."""
    return ' '.join(SYLLABLE.findall(sound)).lower()


def stressed(sound):
    """Index of the stressed syllable: the first in CAPITALS (more than one letter, or the only syllable), else 0."""
    parts=SYLLABLE.findall(sound)
    return next((i for i,s in enumerate(parts) if s.isupper() and (len(s)>1 or len(parts)==1)),0)


# "Sounds like" spellings follow phonics, not English dictionary spelling: longest match first.
PHONICS=sorted({
    'igh':'I','eye':'I','air':'ɛɹ','are':'ɛɹ','ear':'ɪɹ','eer':'ɪɹ','oor':'ʊɹ','our':'Wɹ','ure':'jʊɹ',
    'ay':'A','ai':'A','ey':'A','ei':'A','ee':'i','ea':'i','ie':'I','ye':'I','oh':'O','oa':'O','oe':'O','ow':'W',
    'oo':'u','ew':'u','ue':'u','ou':'W','oy':'Y','oi':'Y','aw':'ɔ','au':'ɔ','ar':'ɑɹ','or':'ɔɹ','er':'ɜɹ','ur':'ɜɹ',
    'ir':'ɜɹ','ah':'ɑ','uh':'ʌ','ih':'ɪ','eh':'ɛ','ch':'ʧ','sh':'ʃ','th':'θ','dh':'ð','zh':'ʒ','ng':'ŋ','ph':'f',
    'ck':'k','qu':'kw','kh':'k','a':'æ','e':'ɛ','i':'ɪ','o':'ɑ','u':'ʌ','y':'j','j':'ʤ','c':'k','g':'ɡ','r':'ɹ',
    'x':'ks','b':'b','d':'d','f':'f','h':'h','k':'k','l':'l','m':'m','n':'n','p':'p','s':'s','t':'t','v':'v','w':'w','z':'z',
}.items(),key=lambda kv:-len(kv[0]))
MAGIC_E={'a':'A','e':'i','i':'I','o':'O','u':'u'}


def phonics(syllable,stress=False):
    """Phonemes for one respelled syllable by phonics rules: 'tay' -> tA, 'lih' -> lɪ, 'kwon' -> kwɑn."""
    word=syllable.lower().replace("'",'');out='';i=0
    magic=len(word)>=3 and word[-1]=='e' and word[-2] not in 'aeiouy' and word[-3] in MAGIC_E
    while i<len(word):
        if magic and i==len(word)-3:out+=MAGIC_E[word[i]];i+=1;continue
        if magic and i==len(word)-1:break
        if i and word[i]==word[i-1] and word[i] not in 'aeiouy':i+=1;continue          # lilly -> one l
        if word[i]=='y' and i==len(word)-1 and i>0 and word[i-1] not in 'aeiou':   # by, fly -> I; lily -> i
            out+='i' if any(c in 'aeiou' for c in word[:i]) else 'I';i+=1;continue
        for letters,sound in PHONICS:
            if word.startswith(letters,i):out+=sound;i+=len(letters);break
        else:i+=1
    return out if stress else out.replace('ʌ','ə')


def to_phonemes(sound):
    """Phonemes for a "sounds like" spelling: phonics per syllable, then one primary stress before the first vowel of
    the stressed syllable."""
    parts=SYLLABLE.findall(sound);mark=stressed(sound);out=''
    for i,part in enumerate(parts):
        ps=phonics(part,i==mark)
        if i==mark and len(parts)>1 or len(parts)==1:
            at=next((j for j,c in enumerate(ps) if c in VOWELS),0);ps=ps[:at]+'ˈ'+ps[at:]
        out+=ps
    return out


def respell(text,entries):
    """Swap each listed name in text for its spoken spelling (for voices without a phoneme dictionary)."""
    sounds={k.casefold():spoken(v) for k,(kind,v) in entries.items() if kind=='sounds'}
    if not sounds or not isinstance(text,str):return text
    return re.sub(r"[A-Za-z0-9][A-Za-z0-9'’.\-]*[A-Za-z0-9]|[A-Za-z0-9]",lambda m:sounds.get(m.group(0).casefold(),m.group(0)),text)
