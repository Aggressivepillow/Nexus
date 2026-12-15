"""Declared positive/negative wake-listener trials, not speaker authentication."""
from .voice import wake_request

class Trials:
    def __init__(self):
        self.reset()

    def reset(self):
        self.phrase=None
        self.environment=None
        self.positive=[0,0]
        self.negative=[0,0]

    def record(self,phrase,environment,expected,detected):
        wake_request(phrase)
        if environment not in ('quiet','gameplay') or type(expected) is not bool or type(detected) is not bool:
            raise ValueError('Invalid wake trial.')
        if self.phrase!=phrase or self.environment!=environment:
            self.reset()
            self.phrase=phrase
            self.environment=environment
        counter=self.positive if expected else self.negative
        counter[0]+=1
        counter[1]+=int(detected)

    def report(self):
        if self.phrase is None:return 'No completed wake trials.'
        p,h=self.positive
        n,f=self.negative
        positive=f'{h}/{p} ({100*h/p:.1f}%)' if p else 'not measured'
        negative=f'{f}/{n} ({100*f/n:.1f}%)' if n else 'not measured'
        return (f'Wake phrase: {self.phrase}; declared environment: {self.environment}.\n'
                f'Positive trials with detection: {positive}. Negative trials with detection: {negative}.\n'
                'One detection maximum per trial. Negative trial detection fraction is not a false activations-per-hour estimate. '
                'No audio or speaker identity retained; cancelled or failed trials excluded.')
