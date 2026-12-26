"""What a saved trade run needs besides prices: is it legal, do the boxes fit, how long is the flight, and the
places the player marked as dangerous (owner request 2026-12-26). No network, no model.

Times are estimates: saved orbit distances at the ship's quantum drive speed, plus a fixed allowance for spooling,
approach and loading.
"""
import json
import math
import time
from pathlib import Path

from .safe_store import read,write

FORMAT='nexus-trade-dangers-v1'
LIMIT=64*1024
MAX_DANGERS=50
LOADING=5                  # assumed minutes to load or unload
LEG=2                      # spool and approach for one quantum flight
NEARBY=1.5                 # two terminals in the same orbit
JUMP=12                    # another star system: the jump point and tunnel
SPEED=2e8                  # metres a second when the ship's drive is not known (a common mid-size drive)
SIZES=(32,24,16,8,4,2,1)


def boxes(text):
    return {int(n) for n in text.split(',') if n.isdigit()} if isinstance(text,str) else set()


def ship_facts(record):
    """(quantum speed in m/s or None, largest box in SCU or None) from a saved ship record."""
    if not isinstance(record,dict):return None,None
    quantum=record.get('quantum')
    speed=quantum.get('quantum_speed') if isinstance(quantum,dict) else None
    if type(speed) not in (int,float) or not 1e6<=speed<=1e10:speed=None
    grids=record.get('cargo_grids')
    sizes=[g.get('max_scu_box') for g in grids if isinstance(g,dict)] if isinstance(grids,list) else []
    sizes=[int(s) for s in sizes if type(s) in (int,float) and 1<=s<=32]
    return speed,max(sizes) if sizes else None


def fitting(buy,sell,largest):
    """Box sizes both ends handle and the ship takes: a set, or None when the reports don't say."""
    a,b=boxes(buy.get('container_sizes')),boxes(sell.get('container_sizes'))
    if not a or not b:return None
    both=a&b
    return {s for s in both if largest is None or s<=largest}


def flight(a,b,distances,speed=None):
    """Estimated minutes of flying between two terminal rows, or None when it can't be told."""
    sa,sb=a.get('id_star_system'),b.get('id_star_system')
    oa,ob=a.get('id_orbit'),b.get('id_orbit')
    if sa and sb and sa!=sb:return JUMP
    if not oa or not ob:return None
    if oa==ob:return NEARBY
    gm=distances.get((oa,ob))
    return None if gm is None else gm*1e9/(speed or SPEED)/60+LEG


def minutes(start,buy,sell,distances,speed=None):
    """Whole run: fly to the buy terminal (0 when start is None: you are there), load, fly, unload."""
    first=0 if start is None else flight(start,buy,distances,speed)
    second=flight(buy,sell,distances,speed)
    return None if first is None or second is None else first+second+2*LOADING


def usual_boxes(units,largest):
    """[(count, size)] to request for this much cargo, biggest first."""
    out=[];left=int(units)
    for size in SIZES:
        if size>(largest or 32):continue
        count,left=divmod(left,size)
        if count:out.append((count,size))
    return out


def path(data=None):
    if data is None:from .core import DATA as data
    return Path(data)/'trade_dangers.json'


def dangers(file=None):
    data=read(file or path(),limit=LIMIT)
    rows=data.get('places') if data.get('format')==FORMAT else None
    return [r for r in (rows if isinstance(rows,list) else [])[:MAX_DANGERS]
            if isinstance(r,dict) and isinstance(r.get('place'),str) and r['place'].strip() and isinstance(r.get('note'),str)]


def _save(rows,file):
    write(file or path(),json.dumps({'format':FORMAT,'places':rows},indent=1),format=FORMAT,limit=LIMIT)


def mark(place,note='',file=None,*,now=None):
    place=' '.join(str(place).split())[:80];note=' '.join(str(note).split())[:120]
    rows=[r for r in dangers(file) if r['place'].casefold()!=place.casefold()]
    rows.append({'place':place,'note':note,'at':time.time() if now is None else now})
    _save(rows[-MAX_DANGERS:],file)


def unmark(place,file=None):
    rows=dangers(file);kept=[r for r in rows if r['place'].casefold()!=' '.join(str(place).split()).casefold()]
    if len(kept)==len(rows):return False
    _save(kept,file);return True


def warnings(rows,marked):
    """Lines about the player's marked places that any of these terminal rows is at."""
    out=[]
    for mark_ in marked:
        want=mark_['place'].casefold()
        fields=('terminal_name','space_station_name','city_name','outpost_name','moon_name','planet_name','orbit_name')
        if any(want in str(row.get(f) or '').casefold() for row in rows for f in fields):
            out.append(f"You marked {mark_['place']} as dangerous"+(f": {mark_['note']}" if mark_['note'] else '')+'.')
    return out
