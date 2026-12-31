"""A light Japanese American accent for a Kokoro voice: American English, with the Japanese words said the Japanese way.

The English keeps its R, L, TH, V and word endings, so names and numbers stay clear. Only the long O and A lose their glide,
as in Japanese ("go" as goh). Words from ``kokoro_g2p.JAPANESE`` get plain Japanese vowels and a tapped R.
A stronger, fully Japanese accent was tried first (Git history, 2026-12-31); the owner wanted Japanese American.
Pure text to text, no model. Every symbol made here is in kokoro_voice.VOCAB.
"""
import re
from .kokoro_g2p import JAPANESE

NATIVE=frozenset(JAPANESE.values())
ENGLISH=str.maketrans({'O':'oː','A':'eː'})
SOUNDS=str.maketrans({'ɹ':'ɾ','A':'eː','O':'oː','I':'ai','ɑ':'a','ɔ':'o','ɛ':'e','ɪ':'i','u':'ɯ'})


def apply(phonemes):
    """Phoneme string -> the same words with the accent; spaces and punctuation stay where they are."""
    return re.sub(r'[^\s;:,.!?—…"()“”]+',lambda m:m.group(0).translate(SOUNDS if m.group(0) in NATIVE else ENGLISH),phonemes)
