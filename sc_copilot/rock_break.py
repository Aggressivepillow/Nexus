"""Whether the player's lasers can break a rock: "can my laser break a 12000 kg rock with 30% resistance?" (2026-12-24).

CIG publishes no formula and the telemetry carries no rock data, so the player says the mass and resistance from the scan
panel and the answer is a community estimate, always called one:

    effective resistance = rock resistance x every resistance modifier (laser, modules, gadget)
    power needed = mass x 0.2 / (1 - effective resistance), against the lasers' summed maximum power

The model is mort13's Breakability Chart (MIT), as used by IrregularsToolkit (BreakCalculator.cs). It has not been checked
in the game for 5.0. Laser, module and gadget figures come from the saved item records. No model, no network.
"""
import re
import sqlite3

from .tool_fit import Catalog,Fits,part,resolve

COEFFICIENT=0.2
CLOSE=0.8            # above this share of the lasers' power it is a coin toss
ASK=re.compile(r'\b(?:break|crack|fracture)\b',re.I)
QUESTION=re.compile(r'^(?:(?:nexus|hey|ok|okay|so|and)\b[, ]*)*(?:can|could|will|would|do|does|is|am|what about|how about)\b',re.I)
NUMBER=r'(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)'
MASS=(re.compile(r'\bmass(?:\s+(?:is|of|at))?\s*:?\s*'+NUMBER+r'\s*(k\b|thousand\b)?',re.I),
      re.compile(NUMBER+r'\s*(k|thousand)?\s*(?:kg|kilos?|kilograms?|mass)\b',re.I),
      re.compile(r'\b(\d{1,3}(?:,\d{3})+|\d{3,7})()\s+(?:mass\s+)?(?:rock|deposit|asteroid|boulder)\b',re.I))
RESISTANCE=(re.compile(r'\bresist(?:ance|ant)?(?:\s+(?:is|of|at))?\s*:?\s*(\d{1,3}(?:\.\d+)?|zero)',re.I),
            re.compile(r'(\d{1,3}(?:\.\d+)?|zero|no)\s*(?:%|percent)?\s*resist',re.I))
WORDS={'i':'1','ii':'2','iii':'3','one':'1','two':'2','three':'3'}


def parse(text):
    """{'mass', 'resistance'} (either may be None) for a question about breaking a rock, else None. Pure."""
    if not isinstance(text,str) or len(text)>200:return None
    t=' '.join(text.split())
    if not ASK.search(t) or not QUESTION.match(t):return None
    mass=resistance=None
    for pattern in MASS:
        if m:=pattern.search(t):
            mass=float(m[1].replace(',',''))*(1000 if m[2] else 1);break
    for pattern in RESISTANCE:
        if m:=pattern.search(t):
            resistance=0.0 if m[1].casefold() in ('zero','no') else float(m[1]);break
    if mass is None and resistance is None and not re.search(r'\b(?:rock|deposit|asteroid|boulder)\b',t,re.I):return None
    return {'mass':mass,'resistance':resistance}


def spoken(name):
    """'helix 1' for 'Helix I Mining Laser', so a part is found however its number is said."""
    words=re.sub(r'\b(?:mining laser|module|mining gadget)\b',' ',name.casefold()).replace('-',' ').split()
    return ' '.join(WORDS.get(w,w) for w in words)


def mentioned(text,names):
    """The names the player said, longest first so "helix ii" is not read as "helix i"."""
    low=' '+spoken(re.sub(r'[^\w\s-]',' ',text))+' ';found=[]
    for name in sorted(names,key=lambda n:-len(spoken(n))):
        key=' '+spoken(name)+' '
        while key.strip() and key in low:found.append(name);low=low.replace(key,' | ',1)
    return found


def requirement(mass,resistance,multiplier):
    """Power needed, or None when the resistance left over is total."""
    left=1-min(max(resistance/100*multiplier,0),1)
    return None if left<=0 else mass*COEFFICIENT/left


def totals(lasers,gadget=None):
    """(summed power, resistance multiplier) of [(tool part, [module parts])], passive modules only."""
    power=0;multiplier=1.0
    for tool,modules in lasers:
        factor=1.0
        for m in [None]+list(modules):
            item=tool if m is None else m
            multiplier*=1+item.modifiers.get('resistance',0)/100
            if m is not None:factor*=1+m.stats.get('power_modifier',0)
        power+=tool.stats.get('power_max',0)*factor
    if gadget is not None:multiplier*=1+gadget.modifiers.get('resistance',0)/100
    return power,multiplier


def breaks(lasers,rock,gadget=None):
    power,multiplier=totals(lasers,gadget)
    need=requirement(rock['mass'],rock['resistance'],multiplier)
    return need is not None and need<=power


def chosen_lasers(catalog,question):
    """Lasers named in the question, each as (part, [passive modules named])."""
    by_name={}
    for row in catalog.items('WeaponMining'):
        p=part('WeaponMining',row)
        # One record per name; the Wiki also lists test copies without modifiers.
        if p and p.stats.get('power_max',0)>1 and (p.name not in by_name or p.modifiers and not by_name[p.name].modifiers):by_name[p.name]=p
    said=mentioned(question,by_name)
    if not said:   # "with a helix": the family name alone, when only one size is meant
        for family in ('arbor','helix','hofstede','impact','klein','lancet','pitman','lawson'):
            if re.search(r'\b'+family+r'\b',question,re.I):
                options=sorted((n for n in by_name if family in n.casefold()),key=lambda n:(by_name[n].size or 0,n))
                if options:said=[options[0]];break
    return [(by_name[n],[]) for n in said]


def fitted_lasers(kb,catalog,question,profile,ship_class,fits):
    """(ship name, [(laser, modules)], modules left out because they must be switched on) from the player's mining fit."""
    from .intelligence import ship_names
    from .gameplay import named
    from .ship_catalog import by_class
    record=None
    names=ship_names(kb,question,profile or {})
    if names:record=named(kb,'ships',names[0])
    if record is None and ship_class:record=by_class(kb,ship_class)
    if record is None and (profile or {}).get('ship'):record=named(kb,'ships',profile['ship'])
    if record is None:return None,[],[]
    fit=resolve(catalog,record,fits.get(record.get('class_name')) if fits else {})
    lasers=[];active=[]
    for f in fit:
        if f.mount.kind!='WeaponMining' or f.tool is None:continue
        lasers.append((f.tool,[m for m in f.modules if m and not m.active]))
        active+=[m for m in f.modules if m and m.active]
    return record.get('name'),lasers,active


def answer(rock,lasers,label,active,gadgets,placed=None):
    power,multiplier=totals(lasers,placed)
    need=requirement(rock['mass'],rock['resistance'],multiplier)
    head=f"{rock['mass']:,.0f} kg at {rock['resistance']:g}% resistance with {label}"+(f' and a {placed.name}' if placed else '')
    if need is not None and need<=power:
        verdict='Yes, it should break' if need<=CLOSE*power else 'Probably, but it is close'
        out=f'{verdict}: {head} needs about {need:,.0f} laser power and you have {power:,.0f}.'
    else:
        out=f'No: {head} needs '+(f'about {need:,.0f} laser power' if need is not None else 'more than any power can give')+f' and you have {power:,.0f}.'
        helps=[g.name for g in gadgets if g.modifiers.get('resistance',0)<0 and breaks(lasers,rock,g)] if placed is None else []
        if helps:out+=' It should break with '+('an ' if helps[0][0] in 'AEIOU' else 'a ')+' or '.join(helps[:3])+' gadget on the rock.'
        if active and breaks([(t,m+[a for a in active]) if i==0 else (t,m) for i,(t,m) in enumerate(lasers)],rock,placed):
            out+=' Switching on your '+' and '.join(a.name for a in active)+' should also do it.'
        elif not helps:out+=' Leave it, or bring another miner.'
    return out+' This is a community estimate, not the game\'s own formula.'


def reply(kb,question,profile=None,ship_class=None,fits=None):
    """The answer, a request for the missing figure, or None when this is not about breaking a rock."""
    rock=parse(question)
    if rock is None:return None
    missing=[n for n in ('mass','resistance') if rock[n] is None]
    if missing:return 'Tell me the '+' and '.join(missing)+' from the scan, like "can I break a 12,000 kg rock with 30% resistance?"'
    if not 0<rock['mass']<=1e7 or not 0<=rock['resistance']<=100:return 'Those figures look wrong. Give me the mass in kg and the resistance from 0 to 100 percent.'
    if fits is None:
        from .core import DATA
        fits=Fits(str(DATA/'tool_fits.json'))
    catalog=Catalog(kb)
    try:
        gadgets=catalog.gadgets()
        lasers=chosen_lasers(catalog,question);active=[]
        if lasers:label=' and '.join(t.name.replace(' Mining Laser','') for t,_ in lasers)
        else:
            name,lasers,active=fitted_lasers(kb,catalog,question,profile,ship_class,fits)
            label=f"your {name}'s "+(f'{len(lasers)} lasers together' if len(lasers)>1 else lasers[0][0].name.replace(' Mining Laser','')) if lasers else ''
    except (sqlite3.Error,ValueError):lasers=[]
    lasers=[(t,m) for t,m in lasers if t.stats.get('power_max')]
    if not lasers:
        return 'I need to know your laser. Say which one, like "with a Helix I", or name your mining ship. The laser figures come from the knowledge download.'
    said=mentioned(question,[g.name for g in gadgets])
    return answer(rock,lasers,label,active,gadgets,next((g for g in gadgets if said and g.name==said[0]),None))
