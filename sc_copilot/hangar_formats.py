"""HangarXPLOR hangar exports (shiplist.json and shiplist.csv), read without any RSI account access.

Format source: dolkensp/HangarXPLOR src/web_resources/HangarXPLOR.Download.js. The JSON file is a top-level array
with one object per ship (not per pledge): ship_code, ship_name (the custom name when set), manufacturer_code,
manufacturer_name, name (title without manufacturer), lti, warbond, entity_type 'ship', pledge_id, pledge_name,
pledge_date, pledge_cost, and unidentified/lookup for ships the extension did not recognise. The CSV has the header
"Manufacturer, Ship, Lti, Warbond, ID, Pledge, Cost, Date", where Ship is ship_name. FleetYards and other fleet tools
import the same files.
"""
import csv
import io
import re
from dataclasses import dataclass

MAX_SHIPS=1000
CSV_HEADER=('manufacturer','ship','lti','warbond','id','pledge','cost','date')

@dataclass(frozen=True)
class Item:
    name:str           # Model name used to match the knowledge base.
    custom:str|None    # Custom ship name the player set, if any.
    manufacturer:str
    pledge_id:str
    pledge_name:str
    lti:bool
    warbond:bool
    cost:str
    date:str
    recognised:bool    # False when HangarXPLOR marked the ship as unidentified.

def clean(value,limit=120):
    if value is None:return ''
    if isinstance(value,bool) or not isinstance(value,(str,int,float)):raise ValueError('Unexpected value type in hangar export.')
    value=' '.join(str(value).split())
    if len(value)>limit or any(ord(c)<32 for c in value):raise ValueError('Hangar export field too long or not printable.')
    return value

def flag(value):
    if isinstance(value,bool):return value
    if isinstance(value,str) and value.strip().casefold() in ('true','false'):return value.strip().casefold()=='true'
    raise ValueError('lti and warbond must be true or false.')

def is_json_export(data):
    return isinstance(data,list) and bool(data) and all(isinstance(e,dict) and e.get('entity_type')=='ship' and 'pledge_id' in e for e in data)

def from_json(data):
    if not is_json_export(data):raise ValueError('Not a HangarXPLOR shiplist.json export.')
    if len(data)>MAX_SHIPS:raise ValueError(f'At most {MAX_SHIPS} ships per import.')
    items=[]
    for entry in data:
        name=clean(entry.get('name'))
        if not name:raise ValueError('Each ship needs a name.')
        shown=clean(entry.get('ship_name'))
        items.append(Item(name,shown if shown and shown.casefold()!=name.casefold() else None,clean(entry.get('manufacturer_name')),
                          clean(entry.get('pledge_id'),40),clean(entry.get('pledge_name')),flag(entry.get('lti',False)),flag(entry.get('warbond',False)),
                          clean(entry.get('pledge_cost'),40),clean(entry.get('pledge_date'),40),'unidentified' not in entry))
    return items

def from_csv(text):
    rows=list(csv.reader(io.StringIO(text),skipinitialspace=True))
    if not rows or tuple(c.strip().casefold() for c in rows[0])!=CSV_HEADER:raise ValueError('Not a HangarXPLOR shiplist.csv export (unexpected header).')
    body=[r for r in rows[1:] if any(c.strip() for c in r)]
    if len(body)>MAX_SHIPS:raise ValueError(f'At most {MAX_SHIPS} ships per import.')
    items=[]
    for row in body:
        if len(row)!=len(CSV_HEADER):raise ValueError('Each CSV row needs 8 columns.')
        manufacturer,ship,lti,warbond,pledge_id,pledge,cost,date=(c.strip() for c in row)
        ship=clean(ship)
        if not ship:raise ValueError('Each ship needs a name.')
        # The CSV's Ship column is the custom name when one is set, so the model may not be recoverable here.
        items.append(Item(ship,None,clean(manufacturer),clean(pledge_id,40),clean(pledge),flag(lti),flag(warbond),clean(cost,40),clean(date,40),True))
    return items

def resolve(kb,item):
    """Knowledge-base ship name for an export item, or None. Tries the model name, then manufacturer + model."""
    from .gameplay import named
    candidates=[item.name]
    if item.manufacturer:candidates.append(item.manufacturer+' '+item.name)
    candidates.append(re.sub(r'\s+(edition|pack)$','',item.name,flags=re.I))
    for candidate in dict.fromkeys(candidates):
        try:return named(kb,'ships',candidate)['name']
        except ValueError:continue
    return None

def save_pledges(db,items):
    """Pledge context for CCU and buyback planning. Idempotent by pledge id and position within the pledge."""
    db.execute('CREATE TABLE IF NOT EXISTS hangar_pledge_items (pledge_id TEXT NOT NULL, ordinal INTEGER NOT NULL, ship TEXT NOT NULL, custom_name TEXT, pledge_name TEXT, lti INTEGER NOT NULL, warbond INTEGER NOT NULL, cost TEXT, pledge_date TEXT, PRIMARY KEY(pledge_id,ordinal))')
    seen={};added=0
    for item in items:
        if not item.pledge_id:continue
        ordinal=seen.get(item.pledge_id,0);seen[item.pledge_id]=ordinal+1
        added+=db.execute('INSERT OR IGNORE INTO hangar_pledge_items VALUES (?,?,?,?,?,?,?,?,?)',
                          (item.pledge_id,ordinal,item.name,item.custom,item.pledge_name,int(item.lti),int(item.warbond),item.cost,item.date)).rowcount
    return added
