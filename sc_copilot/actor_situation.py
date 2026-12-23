"""Where the player is and what they are doing, from the official 5.0 telemetry (SDK 5.0.4 types.proto).

Location, law (jurisdiction, armistice, CrimeStat), quantum travel and the tracked contract. Session memory only:
none of these keys are in telemetry_history.FIELDS, so they are never recorded, and none are logged.
"""
import math
import re

MAX_LEVELS=8
CONTROL=re.compile(r'[\x00-\x1f\x7f-\x9f]')
# What the StarStrings text pack adds to contract names ("<EM4>[150/400 Rep] [BP]*</EM4>"), and the game's own colour tags.
PACK_NOTE=re.compile(r'\[(?:[-+\d][-+\d/., ]{0,80} Rep|BP)\]\*?',re.I)
TAG=re.compile(r'</?EM\d{0,2}>',re.I)
QT_STATES={'QUANTUM_TRAVEL_STATE_'+s:s.lower() for s in ('OFF','IDLE','ALIGNING','TRAVELING','COOLDOWN')}
KEYS=('location_names','jurisdiction','armistice_zone','crime_stat','qt_state','qt_destination','qt_eta_s','qt_remaining_km',
      'contract_title','contract_id','contract_giver','contract_objective','contract_done','contract_total','contract_ends_ms')

def text(value,limit=100):
    if not isinstance(value,str):return None
    value=' '.join(value.split())
    return value if 1<=len(value)<=limit and not CONTROL.search(value) else None

def plain(value):
    """A contract name or objective as a person would say it: no colour tags, no StarStrings reputation or blueprint notes."""
    return ' '.join(TAG.sub(' ',PACK_NOTE.sub(' ',value)).split()) if isinstance(value,str) else value

def name(item):
    return text(getattr(item,'display_name',None)) or text(getattr(item,'id',None))

def finite(value,high):
    return type(value) in (int,float) and math.isfinite(value) and 0<=value<=high

def project(frame,present):
    out={}
    state=present(frame,'actor.state')
    if state is not None:
        location=present(state,'location')
        if location is not None:
            levels=present(location,'hierarchy')
            names=tuple(n for n in (name(i) for i in list(levels or ())[:MAX_LEVELS]) if n)
            if names:out['location_names']=names
            jurisdiction=present(location,'jurisdiction')
            if jurisdiction is not None and name(jurisdiction):out['jurisdiction']=name(jurisdiction)
            # A plain proto3 bool: inside a present location message, absent means the game reported false.
            if 'armistice_zone' in location.DESCRIPTOR.fields_by_name:out['armistice_zone']=bool(present(location,'armistice_zone'))
        crime=present(state,'crime_stat')   # Documented as 0 when none, so absent inside a present state is 0.
        if 'crime_stat' not in state.DESCRIPTOR.fields_by_name:pass
        elif crime is None or (type(crime) is int and 0<=crime<=10):out['crime_stat']=crime or 0
    travel=present(frame,'vehicle.state.quantum_travel')
    if travel is not None:
        value=present(travel,'state')
        field=travel.DESCRIPTOR.fields_by_name.get('state')
        member=field.enum_type.values_by_number.get(value) if type(value) is int and field is not None and field.enum_type else None
        if member is not None and member.name in QT_STATES:out['qt_state']=QT_STATES[member.name]
        destination=present(travel,'destination')
        if destination is not None and name(destination):out['qt_destination']=name(destination)
        eta=present(travel,'eta_seconds')
        if finite(eta,7*86400):out['qt_eta_s']=round(eta,1)
        remaining=present(travel,'remaining_distance_m')
        if finite(remaining,1e13):out['qt_remaining_km']=round(remaining/1000,1)
    return out


class Contracts:
    """The game sends contract details once per revision; keep them until the revision changes or tracking stops."""
    def __init__(self):self.revision=None;self.details={}

    def update(self,frame,present):
        tracked=present(frame,'actor.state.tracked_contract')
        if tracked is None:
            self.revision=None;self.details={};return {}
        revision=present(tracked,'revision') or 0
        details=present(tracked,'details')
        if details is not None:
            self.revision=revision;self.details=self.read(details,present)
        elif revision!=self.revision:
            self.details={}   # New revision whose details have not arrived yet.
        return dict(self.details)

    @staticmethod
    def read(details,present):
        out={}
        title=text(plain(present(details,'title')),120)
        if title:out['contract_title']=title
        ident=text(present(details,'contract_id'),80)
        if ident:out['contract_id']=ident
        giver=text(present(details,'giver_name'),120)
        if giver:out['contract_giver']=giver
        objective=text(plain(present(details,'current_objective.text')),200)
        if objective:out['contract_objective']=objective
        done,total=present(details,'objectives_completed') or 0,present(details,'objectives_total') or 0
        if type(total) is int and 0<total<=100 and type(done) is int and 0<=done<=total:
            out['contract_done'],out['contract_total']=done,total
        ends=present(details,'ends_at_unix_ms')
        if type(ends) is int and 0<ends<253402300799000:out['contract_ends_ms']=ends
        return out


def where(values):
    names=values.get('location_names')
    return ' > '.join(names) if isinstance(names,tuple) and names else None

def describe(values,*,now_ms=None):
    """Short human lines for the situation readout. Empty list when nothing is known."""
    import time
    lines=[]
    place=where(values)
    if place:
        law=[]
        if values.get('jurisdiction'):law.append(values['jurisdiction'])
        if values.get('armistice_zone') is True:law.append('armistice zone')
        lines.append('Location: '+place+(' ('+', '.join(law)+')' if law else ''))
    if type(values.get('crime_stat')) is int and values['crime_stat']>0:lines.append(f'CrimeStat {values["crime_stat"]}: avoid security checkpoints and armistice landing zones until cleared.')
    if values.get('qt_state') in ('aligning','traveling'):
        parts=['Quantum '+values['qt_state']]
        if values.get('qt_destination'):parts.append('to '+values['qt_destination'])
        if 'qt_eta_s' in values:parts.append(f'ETA {values["qt_eta_s"]:.0f}s')
        if 'qt_remaining_km' in values:parts.append(f'{values["qt_remaining_km"]:,.0f} km left')
        lines.append(' '.join(parts))
    if values.get('contract_title'):
        line='Contract: '+values['contract_title']
        if 'contract_total' in values:line+=f' ({values["contract_done"]}/{values["contract_total"]} objectives)'
        if 'contract_ends_ms' in values:
            now_ms=time.time()*1000 if now_ms is None else now_ms
            left=(values['contract_ends_ms']-now_ms)/60000
            line+=f', {left:.0f} min left' if left>=0 else ', time limit passed'
        lines.append(line)
        if values.get('contract_objective'):lines.append('Next objective: '+values['contract_objective'])
    return lines
