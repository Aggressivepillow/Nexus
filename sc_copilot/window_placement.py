"""Window placement for a multi-monitor desk: remember where Nexus was, and never restore it off-screen.

Rectangles are plain (x, y, width, height) tuples so the logic is unit tested without Qt. `screens` are the
*available* geometries (taskbar excluded) of the monitors connected now.
"""
MIN_SIZE=(640,480)
MIN_VISIBLE=120   # pixels of the title bar area that must land on a connected screen to trust a saved spot


def valid_rect(rect):
    return (isinstance(rect,tuple) and len(rect)==4 and all(type(v) is int and -100000<=v<=100000 for v in rect)
            and rect[2]>0 and rect[3]>0)


def overlap(a,b):
    w=min(a[0]+a[2],b[0]+b[2])-max(a[0],b[0]);h=min(a[1]+a[3],b[1]+b[3])-max(a[1],b[1])
    return max(0,w)*max(0,h)


def fit(rect,screen):
    """Shrink to the screen and slide fully onto it, keeping the size the user chose where possible."""
    w=max(min(rect[2],screen[2]),min(MIN_SIZE[0],screen[2]));h=max(min(rect[3],screen[3]),min(MIN_SIZE[1],screen[3]))
    x=min(max(rect[0],screen[0]),screen[0]+screen[2]-w);y=min(max(rect[1],screen[1]),screen[1]+screen[3]-h)
    return (x,y,w,h)


def restore(saved,screens):
    """The saved rectangle fitted onto the screen showing most of its title strip, or None if it is off-screen
    (for example the upper monitor was unplugged or rearranged)."""
    screens=[s for s in screens if valid_rect(s)]
    if not valid_rect(saved) or not screens:return None
    strip=(saved[0],saved[1],saved[2],min(saved[3],40))
    best=max(screens,key=lambda s:overlap(strip,s))
    if overlap(strip,best)<min(MIN_VISIBLE*min(40,saved[3]),strip[2]*strip[3]):return None
    return fit(saved,best)


def with_title(rect,title,screens):
    """`rect` is the inside of a window, which is what Qt saves and sets; its title bar (`title` pixels) sits above that.
    The rectangle that brings the whole title bar back onto a screen, or None when it can be reached as it is."""
    screens=[s for s in screens if valid_rect(s)]
    if title<=0 or not valid_rect(rect) or not screens:return None
    x,y,w,h=rect;bar=(x,y-title,w,title)
    if any(overlap(bar,s)>=min(MIN_VISIBLE,w)*title and s[1]<=bar[1] and y<=s[1]+s[3] for s in screens):return None
    x,y,w,h=fit((x,y-title,w,h+title),max(screens,key=lambda s:overlap(rect,s)))
    return (x,y+title,w,h-title)


def preferred_screen(screens,primary):
    """First run: a monitor above the primary (the game screen) wins, then any other monitor, then the primary."""
    screens=[s for s in screens if valid_rect(s)]
    if not screens:return None
    if not valid_rect(primary):return screens[0]
    others=[s for s in screens if s!=primary]
    above=[s for s in others if s[1]+s[3]<=primary[1]+primary[3]//2 and s[1]<primary[1]]
    if above:return max(above,key=lambda s:(s[1]+s[3],s[2]*s[3]))   # the one sitting closest above the game
    return max(others,key=lambda s:s[2]*s[3]) if others else primary


def first_run(screens,primary):
    """Most of the preferred screen, centred, so the window is obvious but still movable."""
    screen=preferred_screen(screens,primary)
    if screen is None:return None
    w=max(min(MIN_SIZE[0],screen[2]),screen[2]*9//10);h=max(min(MIN_SIZE[1],screen[3]),screen[3]*9//10)
    return (screen[0]+(screen[2]-w)//2,screen[1]+(screen[3]-h)//2,w,h)


def parse(raw):
    """Saved value from QSettings (a list of strings or ints) to a validated rect, or None."""
    if isinstance(raw,str):raw=raw.split(',')
    if not isinstance(raw,(list,tuple)) or len(raw)!=4:return None
    out=[]
    for v in raw:
        if type(v) is int:out.append(v)
        elif isinstance(v,str) and len(v)<=7 and v.strip().lstrip('-').isdigit() and v.isascii():out.append(int(v))
        else:return None
    rect=tuple(out)
    return rect if valid_rect(rect) else None


def serialize(rect):
    if not valid_rect(rect):raise ValueError('Invalid window rectangle.')
    return ','.join(str(v) for v in rect)


WIDE_FROM=1900   # points across: a 3440 x 1440 screen is still wide at 150% display scaling


def is_wide(width,height):
    """A window wide enough, and low enough for its width, that things belong side by side."""
    return width>=WIDE_FROM and width>=2*height
