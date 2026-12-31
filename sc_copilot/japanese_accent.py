"""A Japanese accent for a Kokoro voice: rewrites English phonemes (kokoro_g2p) the way a Japanese speaker tends to say them.

Japanese has five plain vowels, one sound for R and L, no TH or V, and few words that end in a consonant other than N.
Nothing is dropped or reordered: only sounds change. The caller leaves warnings out (kokoro_voice): with the accent, speech
recognition heard "pull up" as "put up". Pure text to text, no model. Every symbol made here is in kokoro_voice.VOCAB.
"""
import re

STRESS='ˈˌ'
# Longest first. An R after a vowel is not said; it makes the vowel long or adds an "a".
VOWELS=(('ɜɹ','aː'),('əɹ','aː'),('ɚ','aː'),('ɑɹ','aː'),('ɔɹ','oː'),('ɪɹ','ia'),('iɹ','ia'),('ɛɹ','ea'),('ʊɹ','ɯa'),
        ('A','eː'),('O','oː'),('I','ai'),('W','aɯ'),('Y','oi'),
        ('æ','a'),('ʌ','a'),('ə','a'),('ᵊ','a'),('ɐ','a'),('ɑ','a'),('ɔ','o'),('ɛ','e'),('ɜ','a'),('ɪ','i'),('ᵻ','i'),('ʊ','ɯ'),('u','ɯ'))
VOWEL_AFTER=re.compile(f'[{STRESS}]?[AIOWYaeiouæɑɐɒɔəɚɛɜɪʊʌᵻᵊ]')
CONSONANTS=str.maketrans({'ɹ':'ɾ','l':'ɾ','T':'ɾ','θ':'s','ð':'z','v':'b','ʔ':'t'})
SOFT=(('s','ɕ','i'),('h','ɸ','ɯ'))        # SI is said SHI, HU is said FU
# A vowel is added at the end of a word only: added inside words as well, speech recognition lost one word in three.
FINAL=re.compile('([bdfɡkmptʃʒʤʧɾ])$')
ADDED={'t':'o','d':'o','ʧ':'i','ʤ':'i','ʃ':'ɯ'}


def _vowels(word):
    out='';i=0
    while i<len(word):
        for old,new in VOWELS:
            # "very", "hero": an R before another vowel is said, so only the vowel in front of it changes.
            if word.startswith(old,i) and not (old.endswith('ɹ') and VOWEL_AFTER.match(word,i+len(old))):
                out+=new;i+=len(old);break
        else:out+=word[i];i+=1
    return out


def _word(word):
    stressed=any(mark in word for mark in STRESS)
    word=_vowels(word).translate(CONSONANTS)
    # Unstressed little words ("at", "and", "of") run into the next word and get no extra vowel.
    if stressed:word=FINAL.sub(lambda m:m.group(1)+ADDED.get(m.group(1),'ɯ'),word)
    for old,new,vowel in SOFT:word=re.sub(f'{old}(?=[{STRESS}]?{vowel})',new,word)
    return word


def apply(phonemes):
    """Phoneme string -> the same words with the accent; spaces and punctuation stay where they are."""
    return re.sub(r'[^\s;:,.!?—…"()“”]+',lambda m:_word(m.group(0)),phonemes)
