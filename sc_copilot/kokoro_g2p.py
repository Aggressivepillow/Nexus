"""Text to Kokoro phonemes without GPL code: Misaki's English lexicon (Apache-2.0, the G2P Kokoro was trained with),
a Nexus word list for Star Citizen names (the player's own pronunciations.txt goes on top, ``use_list``), and the g2p_en neural model (Apache-2.0) for words neither knows.

Misaki normally tags words with spaCy and needs its English model; that is ~100 MB, needs a model that is not on PyPI
(so ``pip-audit --strict`` cannot check it) and is hard to freeze. A small rule tagger stands in: it covers what the
lexicon uses tags for (punctuation, numbers, "a", "the", "to", "in", "I", proper nouns and acronyms). Homographs such
as "read" or "live" take Misaki's default reading.

The g2p_en weights (``checkpoint20.npz``, 3.3 MB) come with the Kokoro download (``kokoro_setup``). Without them
unknown words are built from known halves or phonics rules; only acronyms are spelled out. Text is untrusted; output is phonemes.
"""
import re
import sys
import types
from pathlib import Path

FALLBACK_FILE='g2p_en_checkpoint20.npz'
MAX_WORD=40

# Nexus pronunciations, in Kokoro/Misaki phoneme symbols (US). Keys are matched as written, then lower case.
# Edit freely: one entry per word that sounds wrong. Stress mark goes right before the stressed vowel.
LEXICON={
    'Nexus':'nˈɛksəs','Quantanium':'kwɑntˈAniəm','Olisar':'ˈOlɪsɑɹ','Lorville':'lˈɔɹvɪl','Vanduul':'vændˈul',
    'Hadanite':'hˈædənˌIt','Laranite':'lˈɛɹənˌIt','Agricium':'əɡɹˈɪsiəm','Daymar':'dˈAmɑɹ','Yela':'jˈɛlə',
    'Babbage':'bˈæbɪʤ','Stanton':'stˈæntən','Hurston':'hˈɜɹstən','ArcCorp':'ˈɑɹkkˌɔɹp','microTech':'mˈIkɹOtˌɛk',
    'Orison':'ˈɔɹɪsən','Crusader':'kɹusˈAdəɹ','Pyro':'pˈIɹO','Levski':'lˈɛvski','Grimhex':'ɡɹˈɪmhˌɛks',
    'Aphorite':'ˈæfəɹˌIt','Dolivine':'dˈɑlɪvˌin','Bexalite':'bˈɛksəlˌIt','Taranite':'tˈɛɹənˌIt','Borase':'bˈɔɹAs',
    'Idris':'ˈIdɹɪs','Starfarer':'stˈɑɹfˌɛɹəɹ','Banu':'bˈɑnu','Tevarin':'tˈɛvəɹɪn','Esperia':'ɛspˈɪɹiə',
    'Khartu':'kˈɑɹtu','Kruger':'kɹˈuɡəɹ','Cellin':'sˈɛlɪn','Klescher':'klˈɛʃəɹ','Delamar':'dˈɛləmˌɑɹ',
    'Shubin':'ʃˈubɪn','Covalex':'kˈOvəlˌɛks','Greycat':'ɡɹˈAkˌæt','Aopoa':'ˌAOpˈOə','Xian':'ʃiˈɑn',"Xi'an":'ʃiˈɑn',
    'Rayari':'ɹAˈɑɹi','Syulen':'sjˈulən','Starlancer':'stˈɑɹlˌænsəɹ','Railen':'ɹˈAlən','aUEC':'ˌAjˌuˌiˈsi',
    'ICE':'ˈIs','callsign':'kˈɔlsˌIn','netrunner':'nˈɛtɹˌʌnəɹ','shh':'ʃ','callouts':'kˈɔlˌWts','fuelled':'fjˈuəld','tidied':'tˈIdid',
    'Starmap':'stˈɑɹmˌæp','Invictus':'ɪnvˈɪktəs','Luminalia':'lˌumɪnˈAliə','XenoThreat':'zˈinOθɹˌɛt','Xenothreat':'zˈinOθɹˌɛt',
    'Jumptown':'ʤˈʌmptˌWn','Fortuna':'fɔɹʧˈunə','Coramor':'kˈɔɹəmˌɔɹ','Baijini':'bIʤˈini','Everus':'ˈɛvəɹəs','Tressler':'tɹˈɛsləɹ',
    'UEC':'jˌuˌiˈsi','SCU':'ˌɛssˌiˈju','UEX':'jˌuˌiˈɛks','Mobiglas':'mˈObiɡlˌæs','mobiGlas':'mˈObiɡlˌæs',
}

# Hikari's Japanese words: ɔ is a short o, O a long one. japanese_accent gives them their Japanese sounds.
JAPANESE={
    'Hikari':'hikˈɑɹi','Hai':'hˈI','hai':'hˈI','Yosh':'jˈɔʃ','Sugoi':'suɡˈɔi','Ganbatte':'ɡɑnbˈɑttɛ','ganbatte':'ɡɑnbˈɑttɛ',
    'Ikuzo':'ikˈuzO','Sumimasen':'sumimˈɑsɛn','Gomen':'ɡɔmˈɛn','Oyasumi':'ɔjˈɑsumi','Wakarimashita':'wɑkɑɹimˈɑʃtɑ',
    'desu':'dˈɛs','ne':'nˈA','sugoi':'suɡˈɔi','yosh':'jˈɔʃ',
    'yatta':'jˈɑttɑ','daijoubu':'dIʤˈObu','sasuga':'sɑsˈuɡɑ','ohayou':'Ohˈɑjo','ojamashimasu':'ɔʤɑmɑʃimˈɑs','ikke':'ˈikkɛ',
    'genki':'ɡˈɛŋki','douitashimashite':'dOitɑʃimˈɑʃtɛ','arigatou':'ɑɹiɡˈɑtO','kirei':'kˈiɹA','sakura':'sɑkˈuɹɑ',
    'wakarimashita':'wɑkɑɹimˈɑʃtɑ','gozaimasu':'ɡɔzImˈɑs','konnichiwa':'kɔnniʧiwˈɑ','okaeri':'ɔkˈɑɛɹi','ryoukai':'ɹjOkˈI','mochiron':'mɔʧˈiɹɔn',
    'senchou':'sˈɛnʧO','onegaishimasu':'ɔnɛɡIʃimˈɑs','chotto':'ʧˈɔttɔ','matte':'mˈɑttɛ',
    'hontou':'hOntˈO','subarashii':'subɑɹɑʃˈi','kashikomarimashita':'kɑʃikɔmɑɹimˈɑʃtɑ',
    'yokatta':'jɔkˈɑttɑ','otsukaresama':'ɔʦukɑɹɛsˈɑmɑ','hajimemashite':'hɑʤimɛmˈɑʃtɛ','nani':'nˈɑni',
    'yoroshiku':'jɔɹɔʃˈiku','nasai':'nɑsˈI','ikimashou':'ikimɑʃˈO','yukkuri':'jukkˈuɹi','douzo':'dˈOzɔ','deshita':'dˈɛʃtɑ','kanpeki':'kɑmpɛkˈi','iie':'ˈiɛ',
    'hoshi':'hˈɔʃi','umi':'ˈumi',
    'mou':'mˈO','ichido':'iʧˈidɔ','ehehe':'ˈɛhɛhɛ','gomen':'ɡɔmˈɛn',
}
LEXICON.update(JAPANESE)

WORD=re.compile(r"[A-Za-z]+(?:['’][A-Za-z]+)*|\d+(?:[.,]\d+)*%?|\S")
VERB_BEFORE=frozenset('to will would can could should must might may shall i you we they please do does did let'.split())
NOUN_BEFORE=frozenset('the a an my your his her its our their this that these those of'.split())
PUNCT_TAG={'.':'.','!':'.','?':'.',',':',',';':':',':':':','—':':','–':':','-':':','(':'-LRB-',')':'-RRB-',
           '"':'``','“':'``','”':"''",'$':'$','#':'#','…':':'}
SIMPLE={'a':'DT','an':'DT','the':'DT','to':'TO','in':'IN','of':'IN','on':'IN','at':'IN','by':'IN','for':'IN',
        'i':'PRP','and':'CC','or':'CC','is':'VBZ','are':'VBP','was':'VBD','were':'VBD'}


def _misaki():
    """Import misaki.en without spaCy: that module imports spaCy at the top but only uses it in what we replace."""
    try:import spacy  # noqa: F401  (a real spaCy is fine too)
    except ImportError:
        import importlib.machinery
        stub=types.ModuleType('spacy');stub.__doc__='Stub: Nexus tags words itself (kokoro_g2p).'
        stub.__spec__=importlib.machinery.ModuleSpec('spacy',None)
        sys.modules.setdefault('spacy',stub)
    from misaki import en
    return en


def tag_words(text,homograph=None):
    """[(word, tag, whitespace)] with a small rule tagger. homograph(word) says whether the lexicon reads a word
    differently by part of speech ("use", "close", "record"): such words are verbs at the start of a sentence or
    after "to", a modal or a pronoun, nouns after a determiner, otherwise Misaki's default reading."""
    out=[];start=True;quote=False
    matches=list(WORD.finditer(text))
    for i,m in enumerate(matches):
        word=m.group(0);end=m.end();nxt=matches[i+1].start() if i+1<len(matches) else len(text)
        space=' ' if nxt>end and text[end:nxt].strip()=='' else ''
        before=text[m.start()-1:m.start()] if m.start() else ' '
        prev=out[-1][0].lower() if out else ''
        if word in ('-','–') and not space and before.strip():tag='HYPH'   # in-game, push-to-talk: one word
        elif word=='"':tag="''" if quote else '``';quote=not quote
        elif word in PUNCT_TAG:tag=PUNCT_TAG[word]
        elif word[0].isdigit():tag='CD'
        elif word.lower() in SIMPLE and not (word.isupper() and len(word)>1):tag=SIMPLE[word.lower()]
        elif word.isupper() and len(word)>1:tag='NNP'
        elif word[0].isupper() and not start:tag='NNP'
        elif homograph and homograph(word.lower()):tag='VB' if start or prev in VERB_BEFORE else 'NN' if prev in NOUN_BEFORE else 'XX'
        else:tag='NN'
        out.append((word,tag,space));start=tag=='.'
    return out


class Spell:
    """For acronyms and words without a vowel: say the letters."""
    def __init__(self,lexicon):self.lexicon=lexicon
    def __call__(self,token):
        letters=[self.lexicon.golds.get(c.upper()) or self.lexicon.golds.get(c.lower()) for c in token.text if c.isalpha()]
        letters=[p if isinstance(p,str) else (p or {}).get('DEFAULT') for p in letters]
        return (' '.join(p for p in letters if p) or None),1


class Sound:
    """Unknown words without the neural file: known halves ("Jump" + "town"), then phonics rules. Only acronyms are spelled."""
    def __init__(self,lexicon,spell):self.lexicon=lexicon;self.spell=spell
    def known(self,word):
        for words in (self.lexicon.golds,self.lexicon.silvers):
            ps=words.get(word) or words.get(word.lower())
            if isinstance(ps,dict):ps=ps.get('DEFAULT')
            if isinstance(ps,str) and ps:return ps
        return None
    def halves(self,word):
        cuts=[m.start() for m in re.finditer(r'(?<=[a-z])[A-Z]',word)] or sorted(range(3,len(word)-2),key=lambda i:abs(2*i-len(word)))
        for i in cuts:
            a,b=self.known(word[:i]),self.known(word[i:])
            if a and b:return a+b.replace('ˌ','').replace('ˈ','ˌ')
        return None
    def __call__(self,token):
        word=''.join(c for c in token.text if c.isascii() and c.isalpha())[:MAX_WORD]
        if not word or word.isupper() and len(word)<=4 or not re.search('[aeiouy]',word,re.I):return self.spell(token)
        from .pronunciations import to_phonemes
        return (self.halves(word) or to_phonemes(re.sub(r'(?<=[a-z])(?=[A-Z])','-',word)) or None),1


class Neural:
    """g2p_en's GRU (numpy only) for unknown words: ARPAbet out, mapped to Misaki's US phoneme symbols."""
    PHONES=['<pad>','<unk>','<s>','</s>']+'AA0 AA1 AA2 AE0 AE1 AE2 AH0 AH1 AH2 AO0 AO1 AO2 AW0 AW1 AW2 AY0 AY1 AY2 B CH D DH EH0 EH1 EH2 ER0 ER1 ER2 EY0 EY1 EY2 F G HH IH0 IH1 IH2 IY0 IY1 IY2 JH K L M N NG OW0 OW1 OW2 OY0 OY1 OY2 P R S SH T TH UH0 UH1 UH2 UW UW0 UW1 UW2 V W Y Z ZH'.split()
    LETTERS=['<pad>','<unk>','</s>']+list('abcdefghijklmnopqrstuvwxyz')
    VOWEL={'AA':'ɑ','AE':'æ','AH':'ʌ','AO':'ɔ','AW':'W','AY':'I','EH':'ɛ','ER':'ɜɹ','EY':'A','IH':'ɪ','IY':'i','OW':'O',
           'OY':'Y','UH':'ʊ','UW':'u'}
    CONS={'B':'b','CH':'ʧ','D':'d','DH':'ð','F':'f','G':'ɡ','HH':'h','JH':'ʤ','K':'k','L':'l','M':'m','N':'n','NG':'ŋ',
          'P':'p','R':'ɹ','S':'s','SH':'ʃ','T':'t','TH':'θ','V':'v','W':'w','Y':'j','Z':'z','ZH':'ʒ'}
    KEYS=('enc_emb','enc_w_ih','enc_w_hh','enc_b_ih','enc_b_hh','dec_emb','dec_w_ih','dec_w_hh','dec_b_ih','dec_b_hh','fc_w','fc_b')
    def __init__(self,path,spell=None):
        import numpy as np
        self.np=np
        with np.load(str(path),allow_pickle=False) as data:
            if set(self.KEYS)-set(data.files):raise ValueError('Unexpected g2p_en weights.')
            self.w={k:np.asarray(data[k],dtype=np.float32) for k in self.KEYS}
        self.spell=spell
    def _cell(self,x,h,p):
        np=self.np;w=self.w;a=x@w[p+'_w_ih'].T+w[p+'_b_ih'];b=h@w[p+'_w_hh'].T+w[p+'_b_hh'];n=a.shape[-1]//3
        r=1/(1+np.exp(-(a[:,:n]+b[:,:n])));z=1/(1+np.exp(-(a[:,n:2*n]+b[:,n:2*n])));c=np.tanh(a[:,2*n:]+r*b[:,2*n:])
        return (1-z)*c+z*h
    def arpabet(self,word):
        np=self.np;w=self.w
        ids=[self.LETTERS.index(c) for c in word.lower() if c in self.LETTERS[3:]][:MAX_WORD]+[2]
        h=np.zeros((1,w['enc_w_hh'].shape[1]),np.float32)
        for i in ids:h=self._cell(w['enc_emb'][[i]],h,'enc')
        out=[];x=w['dec_emb'][[2]]
        for _ in range(MAX_WORD):
            h=self._cell(x,h,'dec');p=int((h@w['fc_w'].T+w['fc_b']).argmax())
            if p==3:break
            if p>3:out.append(self.PHONES[p])
            x=w['dec_emb'][[p]]
        return out
    def phonemes(self,word):
        out=''
        for p in self.arpabet(word):
            if p[-1].isdigit():
                base,stress=p[:-1],p[-1];sym=self.VOWEL.get(base,'')
                if stress=='0' and base=='AH':sym='ə'
                elif stress=='0' and base=='ER':sym='əɹ'
                out+={'1':'ˈ','2':'ˌ'}.get(stress,'')+sym
            else:out+=self.CONS.get(p,'')
        return out
    def __call__(self,token):
        text=token.text
        if not any(c.isalpha() for c in text):return None,None
        if text.isupper() and len(text)<=4 and self.spell:return self.spell(token)  # acronym: say the letters
        return (self.phonemes(text) or None),1


class Phonemizer:
    """phonemize(text) -> Kokoro phoneme string."""
    def __init__(self,fallback_weights=None,british=False):
        en=_misaki();self.en=en
        outer=self
        class G2P(en.G2P):
            def __init__(self):
                self.version=None;self.british=british;self.lexicon=en.Lexicon(british);self.unk=''
                self.fallback=None
            def tokenize(self,text,tokens,features):
                # Capitals for emphasis or a heading ("STARMAP") are a word, not an acronym.
                words=[(w.capitalize() if len(w)>4 and w.isascii() and w.isalpha() and w.isupper() and re.search('[AEIOUY]',w) and w not in self.lexicon.golds else w,t,s)
                       for w,t,s in tag_words(text,outer.homograph)]
                return [en.MToken(text=w,tag=t,whitespace=s,_=en.MToken.Underscore(is_head=True,num_flags='',prespace=False))
                        for w,t,s in words]
        self.g2p=G2P()
        for word,ps in LEXICON.items():self.g2p.lexicon.golds[word]=ps
        self.base=dict(self.g2p.lexicon.golds);self.user_key=()
        spell=Spell(self.g2p.lexicon);self.neural=None
        if fallback_weights and Path(fallback_weights).is_file():
            try:self.neural=Neural(fallback_weights,spell)
            except (OSError,ValueError,KeyError):self.neural=None
        self.g2p.fallback=self.neural or Sound(self.g2p.lexicon,spell)
    def use_list(self,entries):
        """Apply the player's pronunciation list (pronunciations.load) over the built-in words; {} restores them."""
        from .pronunciations import to_phonemes
        key=tuple(sorted(entries.items()))
        if key==self.user_key:return
        golds=self.g2p.lexicon.golds;golds.clear();golds.update(self.base)
        for name,(kind,value) in entries.items():
            ps=value if kind=='phonemes' else to_phonemes(value)
            if not ps:continue
            for form in {name,name.lower(),name[:1].upper()+name[1:].lower()}:golds[form]=ps
        self.user_key=key
    def homograph(self,word):
        return isinstance(self.g2p.lexicon.golds.get(word),dict)
    def phonemize(self,text):
        text=re.sub(r'\s+',' ',str(text)).strip()
        if not text:return ''
        phonemes,_=self.g2p(text,preprocess=False)
        return re.sub(r'\s+',' ',phonemes).strip()
