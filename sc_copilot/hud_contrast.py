"""Robust grayscale stretching for cropped HUD text."""

def contrast_table(sample, inverted=False):
    if not sample:
        raise ValueError('No pixels selected.')
    values=sorted(sample)
    trim=len(values)//100
    low,high=values[trim],values[-1-trim]
    if high-low<8:
        low,high=values[0],values[-1]
    if high==low:
        low,high=0,255
    table=bytes(max(0,min(255,round((v-low)*255/(high-low)))) for v in range(256))
    return bytes(255-v for v in table) if inverted else table
