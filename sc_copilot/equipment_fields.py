"""Read-only experimental equipment observations; no targeting or game actions.
Schema reference: https://github.com/Sokren/sc-telemetry-deck/blob/main/schema/sc_extrait.proto
"""
from .flight_fields import descriptor_at
from google.protobuf.descriptor import FieldDescriptor as F

LIMIT=128
MAX_AMOUNT=2**32-1
FIELDS=('weapon_entries_reported','weapon_powered_reported','weapon_ready_reported','weapon_preset_members_reported','weapon_preset_index','decoy_amount','noise_amount')

def valid(key,value):
    return key in FIELDS and type(value) is int and 0<=value<=(LIMIT if key.endswith('_reported') else MAX_AMOUNT)

def repeated_at(descriptor,name,spec):
    parent=descriptor_at(descriptor,'weapons')
    if parent is None or parent.type!=F.TYPE_MESSAGE:return None
    field=parent.message_type.fields_by_name.get(name)
    if field is None or not field.is_repeated or field.type!=F.TYPE_MESSAGE:return None
    for key,kind in spec.items():
        child=field.message_type.fields_by_name.get(key)
        if child is None or child.is_repeated or child.type!=kind:return None
    return field

def coverage(descriptor):
    weapons=repeated_at(descriptor,'weapons',{'is_powered':F.TYPE_BOOL,'ready_to_fire':F.TYPE_BOOL,'contained_in_preset':F.TYPE_BOOL})
    cm=repeated_at(descriptor,'countermeasures',{'type':F.TYPE_ENUM,'amount':F.TYPE_UINT32})
    if cm is not None:
        names=cm.message_type.fields_by_name['type'].enum_type.values_by_name
        if not all('COUNTERMEASURE_TYPE_'+n in names for n in ('DECOY','NOISE')):cm=None
    preset=descriptor_at(descriptor,'weapons.preset_index')
    return weapons is not None,cm is not None,preset is not None and preset.type==F.TYPE_UINT32

def project(frame,present):
    result={}
    weapons_ok,cm_ok,preset_ok=coverage(frame.DESCRIPTOR)
    if preset_ok:
        v=present(frame,'weapons.preset_index')
        if v is None and present(frame,'weapons') is not None:v=0   # 0-based, so the first group is the one left out
        if valid('weapon_preset_index',v):result['weapon_preset_index']=v
    if weapons_ok:
        rows=present(frame,'weapons.weapons')
        if rows is not None and 0<len(rows)<=LIMIT:
            result['weapon_entries_reported']=len(rows)
            for key,source in [('weapon_powered_reported','is_powered'),('weapon_ready_reported','ready_to_fire'),('weapon_preset_members_reported','contained_in_preset')]:
                result[key]=sum(present(row,source) is True for row in rows)   # a listed weapon without the flag is the game's "no"
    if cm_ok:
        rows=present(frame,'weapons.countermeasures')
        if rows is not None and 0<len(rows)<=LIMIT:
            candidates={}
            for row in rows:
                enum=row.DESCRIPTOR.fields_by_name['type'].enum_type
                tag=present(row,'type')
                member=enum.values_by_number.get(tag) if type(tag) is int else None
                key={'COUNTERMEASURE_TYPE_DECOY':'decoy_amount','COUNTERMEASURE_TYPE_NOISE':'noise_amount'}.get(member.name if member else '')
                if key:
                    candidates.setdefault(key,[]).append(present(row,'amount') or 0)   # a listed type without an amount has 0 left
            for key,amounts in candidates.items():
                if len(amounts)==1 and valid(key,amounts[0]):result[key]=amounts[0]
    return result

def report(state):
    lines=['Experimental equipment observations; verify in game.']
    for field in FIELDS:
        item=state.get(field)
        lines.append(field+': '+str(item.value if item is not None and item.source=='experimental local telemetry' and valid(field,item.value) else 'unknown'))
    lines.append('Reported positive flags are not total installed equipment or a readiness guarantee. Empty lists and duplicate countermeasure types are not treated as zero inventory. Ballistic and missile ammunition quantities are not established.')
    return '\n'.join(lines)
