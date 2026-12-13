"""Optional terminal interface to the same supported desktop engine."""
from .core import DATA, Knowledge, Ollama, answer
from .intelligence import preferences


def main():
    kb=Knowledge(DATA/'knowledge.sqlite')
    print('SC Co-Pilot terminal companion. /help lists commands; /quit exits. No game inputs.')
    while True:
        try: question=input('Pilot> ').strip()
        except (EOFError,KeyboardInterrupt): break
        if question=='/quit': break
        if not question: continue
        profile=preferences(kb)
        try: print(answer(question,kb,Ollama(performance=profile.get('performance','light'))))
        except (ValueError,OSError) as exc: print('Request failed:',type(exc).__name__)


if __name__=='__main__': main()
