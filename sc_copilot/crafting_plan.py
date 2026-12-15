"""Conservative batch material planning against explicitly declared inventory."""
from decimal import Decimal
import math
import re
from .blueprint_knowledge import matching_records
from .location_intelligence import name,text

def amount(v,*,positive=False):
    if type(v) not in (float,int) or not math.isfinite(v) or not 0<=v<=1e12 or (positive and v==0):
        raise ValueError('Material quantities must be finite, bounded numbers.')
    return Decimal(str(v))

def key(title,unit):
    title=text(title);unit=text(unit)
    if not title or not unit:raise ValueError('Explicit material name and unit required; no unit inference.')
    return title.casefold(),unit.casefold()

def plan(kb,version,item,batches,inventory):
    if not isinstance(batches,str) or not re.fullmatch(r'[1-9][0-9]{0,3}',batches) or int(batches)>1000:
        raise ValueError('Enter 1–1000 crafting batches.')
    batches=int(batches)
    rows=matching_records(kb,version,item)
    if len(rows)!=1 or not rows[0][3]:
        return 'Crafting estimate withheld: one uniquely matched blueprint with an explicit matching version tag is required.'
    title,recipe,source,_=rows[0]
    ingredients=recipe.get('ingredients')
    if not isinstance(ingredients,list) or not 1<=len(ingredients)<=200:
        return 'Crafting estimate withheld: complete explicit ingredient quantities and units are not available.'
    if recipe.get('tiers'):
        return 'Crafting estimate withheld: tier selection and tier-specific material requirements are not established.'
    if not isinstance(inventory,list) or len(inventory)>500:raise ValueError('Inventory must be a list of up to 500 declared material rows.')
    owned={}
    for entry in inventory:
        if not isinstance(entry,dict) or set(entry)!={'name','unit','quantity'}:raise ValueError('Inventory rows require name, unit and quantity.')
        k=key(entry['name'],entry['unit'])
        owned[k]=owned.get(k,Decimal(0))+amount(entry['quantity'])
    required={};labels={}
    for entry in ingredients:
        if not isinstance(entry,dict):raise ValueError('Ingredient metadata incomplete.')
        title0=name(entry.get('commodity')) or name(entry.get('resource')) or name(entry.get('item')) or name(entry)
        unit=entry.get('unit')
        k=key(title0,unit)
        if any(entry.get(f) is not None for f in ('quality','min_quality','minimum_quality','tier','quality_min','quality_max')):
            return 'Crafting estimate withheld: quality or tier requirements require separate verified inventory matching.'
        quantities=[amount(entry[f],positive=True) for f in ('quantity','amount') if entry.get(f) is not None]
        if not quantities or len(set(quantities))!=1:raise ValueError('Missing or conflicting ingredient quantities.')
        required[k]=required.get(k,Decimal(0))+quantities[0]*batches
        labels[k]=(title0,unit)
    lines=[f'{title} [{version}] — {batches} crafting batches; source: {source[:180]}.',
           'Required material | declared inventory | shortfall (same explicit unit only):']
    for k,qty in sorted(required.items()):
        have=owned.get(k,Decimal(0));missing=max(Decimal(0),qty-have)
        n,u=labels[k]
        lines.append(f'{n}: {qty:f} {u} | {have:f} | {missing:f}')
    lines.append('Arithmetic only; no unit conversion, quality eligibility, output count, availability, or unlocked recipe inferred. Inventory is supplied for this calculation and is not changed.')
    return '\n'.join(lines)
