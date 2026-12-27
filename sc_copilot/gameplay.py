"""Offline, snapshot-backed gameplay advisors; no game actions or live claims."""
from .superseded import CURRENT
import json
import math
import re
from decimal import Decimal, InvalidOperation


def category_query(category):
    return 'category : "' + category.replace('"', '""') + '"'


def patch(value):
    return [int(p) for p in re.findall(r'\d+',value if isinstance(value,str) else '')[:6]]


def current(rows):
    """Without the older records that a loaded stats file replaced (stats_file.py keeps both, under one UUID)."""
    rows=list(rows)
    newer={r['uuid']:patch(r.get('version')) for r in rows if r.get('stats_file') and isinstance(r.get('uuid'),str)}
    if not newer:return rows
    return [r for r in rows if not (isinstance(r.get('uuid'),str) and r['uuid'] in newer and patch(r.get('version'))<newer[r['uuid']])]


def records(kb, category):
    from . import ready_records
    with kb.connect() as db:
        if ready_records.loaded(db):return current(ready_records.rows(db,category))
        return current(json.loads(body) for (body,) in db.execute('SELECT body FROM records WHERE records MATCH ? AND category=? AND '+CURRENT, (category_query(category),category)))


def named(kb, category, name):
    from .exact_index import exact_filter
    name=name.strip()
    extra,params=exact_filter(category,name)
    with kb.connect() as db:
        rows = db.execute('SELECT body FROM records WHERE category=? AND lower(name)=lower(?) AND '+CURRENT+extra,(category,name,*params)).fetchall()
        if not rows and category=='ships':
            from .ship_aliases import resolve
            canonical=resolve(db,name)
            if canonical is not None:
                extra,params=exact_filter(category,canonical)
                rows=db.execute('SELECT body FROM records WHERE category=? AND lower(name)=lower(?) AND '+CURRENT+extra,(category,canonical,*params)).fetchall()
    if len(rows)>1:
        rows=current(json.loads(body) for body, in rows)
        if all(row.get('uuid') for row in rows):     # a variant the Wiki no longer lists is older than the rest
            newest=max(patch(row.get('version'))[:3] for row in rows)
            rows=[row for row in rows if patch(row.get('version'))[:3]==newest]
        if len(rows)==1:return rows[0]
        if category=='ships':
            from .ship_catalog import standard
            chosen=standard(rows)
            if chosen is not None:return chosen
    if len(rows) != 1:
        raise ValueError(f'Expected one exact {category} name for {name!r}; found {len(rows)}. Use knowledge search to find the exact name.')
    return json.loads(rows[0][0])


def at(row, *keys):
    for key in keys:
        if not isinstance(row, dict):
            return None
        row = row.get(key)
    return row


def numeric(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def ship_summary(row):
    from .ship_pick import hull_of
    hull,older=hull_of(row)
    if older:hull=f'{hull:g} (from version {older})'
    fields = [('Role', row.get('role')), ('Cargo SCU', row.get('cargo_capacity')), ('Shield HP', row.get('shield_hp')), ('Hull HP', hull if older else row.get('health')), ('SCM m/s', at(row,'speed','scm')), ('Pilot DPS', at(row,'weaponry','pilot_dps')), ('Pilot sustained DPS', at(row,'weaponry','pilot_sustained_dps'))]
    return f"{row['name']} — " + '; '.join(f'{k}: {v if v is not None else "unknown"}' for k,v in fields) + provenance(row)


def provenance(row):
    return f" [snapshot {row.get('version') or 'version unknown'}; {row.get('web_url') or row.get('link') or 'imported data'}]"


def loadout(kb, name):
    ship = named(kb, 'ships', name)
    lines = [ship_summary(ship), 'Editable hardpoints and current snapshot equipment (not confirmed installed in your game):']
    categories = {'WeaponGun','Shield','Cooler','PowerPlant','QuantumDrive','WeaponMining','SalvageHead'}
    def walk(ports):
        for p in ports or []:
            if not isinstance(p,dict):
                continue
            yield p
            yield from walk(p.get('ports'))
    for p in walk(ship.get('ports')):
        if p.get('editable') is not True or not (p.get('type') in categories or any(isinstance(t,dict) and t.get('type') in categories for t in (p.get('compatible_types') or []))):
            continue
        lo, hi = at(p,'sizes','min'), at(p,'sizes','max')
        lines.append(f"{p.get('name')}: {p.get('type')} S{lo}–S{hi}; fitted: {at(p,'equipped_item','name') or 'unknown'}; compatible types: {', '.join(t.get('type','?') for t in (p.get('compatible_types') or []) if isinstance(t,dict)) or 'unknown'}")
    if len(lines)==2:
        lines.append('No editable matching hardpoints in snapshot.')
    lines.append('Size alone does not establish compatibility. Verify subtype, tags, power, cooling and current patch in game.')
    return '\n'.join(lines)


def ranked(kb, kind, size, limit=10):
    mapping = {'weapon': ('items_WeaponGun', ('vehicle_weapon','damage_per_shot')), 'shield': ('items_Shield', ('shield','max_health')), 'regen': ('items_Shield', ('shield','regen_rate'))}
    if kind not in mapping or not 1 <= size <= 10:
        raise ValueError('Use weapon, shield or regen and size 1–10.')
    category, path = mapping[kind]
    candidates = [(at(r,*path),r) for r in records(kb,category) if r.get('size')==size and numeric(at(r,*path))]
    candidates.sort(key=lambda pair: (-pair[0],pair[1]['name']))
    return '\n'.join([f'{kind} S{size}: ranked by {".".join(path)}; no compatibility guarantee.'] + [f"{r['name']}: {v}{provenance(r)}" for v,r in candidates[:limit]]) if candidates else 'No comparable numeric values in snapshot.'


def missions(kb, term):
    words = re.findall(r'\w+',term.lower())
    if not words:
        raise ValueError('Enter a mission keyword, e.g. salvage.')
    rows = []
    for r in records(kb,'missions'):
        hay = ' '.join(str(r.get(k) or '') for k in ('title','name','description','debug_name')).lower()
        if r.get('released') is True and r.get('not_for_release') is not True and r.get('work_in_progress') is not True and r.get('illegal') is False and all(w in hay for w in words):
            rows.append(r)
    rows.sort(key=lambda r: -(r['reward_min'] if numeric(r.get('reward_min')) else -1))
    return '\n'.join(['Released legal mission candidates in snapshot; reward minimum, not availability or hourly earnings.'] + [f"{r.get('title') or r.get('name')}: {r.get('reward_min')} {r.get('reward_currency') or 'currency unknown'}{provenance(r)}" for r in rows[:10]]) if rows else 'No matching released legal missions found.'


def industry(kb, kind, size):
    category = {'mining':'items_WeaponMining','salvage':'items_SalvageHead'}[kind]
    rows = [r for r in records(kb,category) if r.get('size')==size and 'tractor beam' not in str(r.get('name','')).casefold()]   # the Wiki files S3 tractor beams under SalvageHead
    return '\n'.join([f'{kind} S{size} snapshot equipment; compare in-game compatibility.']+[f"{r['name']}: {json.dumps(r.get('mining_laser') or r.get('description_data') or {})[:900]}{provenance(r)}" for r in rows[:10]]) if rows else 'No equipment of that size found.'


def trade(capacity, budget, buy, sell, fees):
    try:
        capacity,budget,buy,sell,fees = map(Decimal,(capacity,budget,buy,sell,fees))
    except InvalidOperation as exc:
        raise ValueError('Use numeric inputs.') from exc
    if not all(x.is_finite() and 0<=x<=Decimal('1e12') for x in (capacity,budget,buy,sell,fees)) or buy<=0 or fees>budget:
        raise ValueError('Nonnegative finite values required; buy price > 0; fees <= budget; maximum 1e12.')
    units = min(capacity//1,(budget-fees)//buy)
    return f'Whole SCU: {units}; purchase: {units*buy:.2f} aUEC; projected net: {units*(sell-buy)-fees:.2f} aUEC. User-provided prices, no live verification; excludes unentered costs and stock limits.'


def route(kb, origin, destination):
    rows = [named(kb,'locations',n) for n in (origin,destination)]
    from .refuel_ask import along,area,locations
    places=locations(kb);ends=[area(places,r['name']) for r in rows]
    # A name in several systems ("Pyro Gateway") says nothing certain about where to refuel.
    stops=along(places,ends) if all(isinstance(e,list) for e in ends) and len({r['name'].casefold() for r in rows})==2 else []
    return '\n'.join([f"{r['name']}: system {r.get('system') or 'unknown'}, parent {at(r,'parent','name') or 'unknown'}{provenance(r)}" for r in rows]+(stops+['Stops come from station descriptions in the location records; services are not verified live.'] if stops else [])+['Endpoint lookup only. No validated distance, jump graph, fuel requirement or travel time. Plan the actual route in the in-game starmap.'])


def inventory(kb, action, args):
    from .location_inventory import command
    return command(kb, action, args)



def hangar(kb, action, args):
    with kb.connect() as db:
        db.execute('CREATE TABLE IF NOT EXISTS hangar (id INTEGER PRIMARY KEY, name TEXT NOT NULL, location TEXT NOT NULL)')
        if action=='add':
            if len(args)!=2 or not all(a.strip() for a in args):
                raise ValueError('Use /hangar-add ship | location')
            row=named(kb,'ships',args[0]); db.execute('INSERT INTO hangar(name,location) VALUES (?,?)',(row['name'],args[1]))
        elif action=='remove':
            if len(args)!=1: raise ValueError('Use /hangar-remove ID')
            db.execute('BEGIN IMMEDIATE')
            from .hangar_availability import table
            table(db)
            ident=int(args[0])
            if not db.execute('DELETE FROM hangar WHERE id=?',(ident,)).rowcount: raise ValueError('Unknown hangar ID.')
            db.execute('DELETE FROM hangar_availability WHERE hangar_id=?',(ident,))
        return '\n'.join(f'{i}: {n} @ {l}' for i,n,l in db.execute('SELECT id,name,location FROM hangar ORDER BY id')) or 'Hangar is empty.'


HELP = '/status; /briefing; /profile; /profile-set ship|location|goal|persona|performance (use one key then | value); /profile-clear; /ship name; /compare name | name; /loadout name; /rank weapon|shield|regen | size; /missions keyword; /mining size; /salvage size; /trade capacity | budget | buy | sell | fees; /hangar; /hangar-add ship | location; /hangar-remove ID; /inventory [location]; /inventory-find item; /inventory-set item | quantity | optional location; /inventory-move item | quantity | from | to; /route origin | destination; /prices commodity (internet request to UEX); /fit ship | combat/sustain/stealth; /combat attacker | target; /efficiency keyword'


# The final argument of these commands is JSON; literal pipes inside its strings
# are data, not argument separators. All non-JSON commands keep the old grammar.
JSON_TAILS = {'/craft-plan':3,'/operation-decision':0,'/history-recommend':0,'/crew-workload':0,'/engineering-faults':0,'/shield-stress':0,'/industry-options':0,'/profession-check':0,'/mission-trade-plan':0,'/crew-pair-contingencies':0,'/expedition-replan':4,'/expedition-contingencies':0,'/practice-compare':0,'/cargo-risk':0,'/ccu-chain':0,'/joint-owned-plan':7,'/repair-material-plan':0,'/expedition-save':2,'/operation-review':0,'/crew-assignment':0,'/crew-contingencies':0,'/expedition-plan':0,'/repair-plan':0,'/weapon-compare':0,'/engineering-timeline':0,'/engineering-save':1,'/engineering-optimize':0,
              '/configuration-check':1,'/configuration-save':2,'/shared-capacitor':0,
              '/configuration-route':3,'/configuration-owned-budget':3,'/mission-chain':0,'/cargo-basket':0,'/equipment-budget':0}


def split_args(verb, tail):
    if not tail.strip():return []
    if verb in JSON_TAILS:return [s.strip() for s in tail.split('|',JSON_TAILS[verb])]
    return [s.strip() for s in tail.split('|')]


def command(kb, question):
    if not question.startswith('/'): return None
    verb, _, tail = question.strip().partition(' ')
    args = split_args(verb,tail)
    if verb=='/planner-help':
        from .planner_catalog import help_text
        return help_text(tail.strip())
    if verb in ('/remind','/reminders','/remind-cancel','/remind-clear'):
        from .timed_reminders import handle,shared
        return handle(shared(),question.strip())
    try:
        if verb=='/material-discovery':
            from .material_discovery import report
            if len(args)!=2:raise ValueError('Use /material-discovery exact-version | material name.')
            return report(kb,*args)
        if verb=='/craft-plan':
            from .crafting_plan import plan
            from .engineering import decode
            if len(args) not in (3,4):raise ValueError('Use /craft-plan version | item | batches | optional inventory JSON.')
            return plan(kb,*args[:3],decode(args[3]) if len(args)==4 else [])
        if verb=='/local-time':
            from .local_time import command as sun_command
            return sun_command(kb,question)
        if verb=='/blueprint':
            from .blueprint_knowledge import report
            if len(args) not in (1,2):raise ValueError('Use /blueprint crafted item name, or /blueprint exact-version | crafted item name.')
            return report(kb,*args)
        if verb in ('/item-value','/item-sell'):
            from .item_value import lookup
            if len(args)!=1 or not args[0].strip():raise ValueError(f'Use {verb} item, ship or commodity name.')
            return lookup(kb,'sell' if verb=='/item-sell' else 'value',args[0].strip())[0] or f'No local item, ship or commodity matches {args[0].strip()[:80]}. Refresh knowledge in Diagnostics or check the name.'
        if verb=='/item-shops':
            from .item_shops import report
            if len(args)!=2:raise ValueError('Use /item-shops exact-version | item name.')
            return report(kb,*args)
        if verb in ('/location-info','/find-facility'):
            from .location_intelligence import lookup,find
            if verb=='/location-info' and len(args)==2:return lookup(kb,*args)
            if verb=='/find-facility' and len(args) in (2,3):return find(kb,*args)
            raise ValueError('Use /location-info version | name or /find-facility version | exact amenity | optional system.')
        if verb=='/guide':
            from .gameplay_guides import report
            return report(tail.strip())
        if verb=='/patch-notes':
            from .patch_notes import find
            terms=tail.split()
            if len(terms)>2:raise ValueError('Use /patch-notes [patch] [LIVE|PTU|EPTU].')
            return find(kb,*terms)
        from .operational_lessons import command as lesson_command
        result=lesson_command(kb,verb,args)
        if result is not None:return result
        from .crew_objectives import command as objective_command
        result=objective_command(kb,verb,args)
        if result is not None:return result
        from .operational_context import command as operational_context_command
        result=operational_context_command(kb,verb,args)
        if result is not None:return result
        from .expedition_risk import command as expedition_risk_command
        from .practice_compare import command as practice_compare_command
        from .cargo_risk import command as cargo_risk_command
        for advisor in (expedition_risk_command,practice_compare_command,cargo_risk_command):
            result=advisor(kb,verb,args)
            if result is not None:return result
        from .ccu_chain import command as ccu_chain_command
        result=ccu_chain_command(kb,verb,args)
        if result is not None:return result
        from .record_history import command as record_history_command
        result=record_history_command(kb,verb,args)
        if result is not None:return result
        from .hangar_availability import command as hangar_availability_command
        result=hangar_availability_command(kb,verb,args)
        if result is not None:return result
        from .fleet_recommend import command as fleet_recommend_command
        result=fleet_recommend_command(kb,verb,args)
        if result is not None:return result
        from .operation_review import command as operation_review_command
        result=operation_review_command(kb,verb,args)
        if result is not None:return result
        from .crew_assignment import command as crew_assignment_command
        result=crew_assignment_command(kb,verb,args)
        if result is not None:return result
        from .expedition_register import command as expedition_register_command
        result=expedition_register_command(kb,verb,args)
        if result is not None:return result
        from .expedition import command as expedition_command
        result=expedition_command(kb,verb,args)
        if result is not None:return result
        from .condition_planner import command as repair_command
        result=repair_command(kb,verb,args)
        if result is not None:return result
        from .combat_compare import command as comparison_command
        result=comparison_command(kb,verb,args)
        if result is not None:return result
        from .activity_history import command as activity_command
        result=activity_command(kb,verb,args)
        if result is not None:return result
        from .exploration import command as exploration_command
        result=exploration_command(kb,verb,args)
        if result is not None:return result
        if verb=='/session-new' and not args:return kb.new_session()
        if verb=='/session-summary' and not args:return kb.session_summary()
        if verb=='/database-check' and not args:
            from .integrity import check
            return check(kb)
        if verb=='/lifeform-associations':
            from .lifeform_index import associations
            if len(args)!=2:raise ValueError('Use /lifeform-associations location/mission/faction/habitat | exact name.')
            return associations(kb,*args)
        if verb in ('/creature','/npc'):
            from .lifeform_index import lookup
            if len(args)!=1:raise ValueError('Use '+verb+' name or search terms.')
            return lookup(kb,'creatures' if verb=='/creature' else 'npcs',args[0])
        if verb=='/lore':
            from .lore import lookup as lore_lookup
            if len(args)!=1:raise ValueError('Use /lore topic or exact Galactapedia title.')
            return lore_lookup(kb,args[0])
        if verb=='/knowledge-search':
            if len(args)!=3:raise ValueError('Use /knowledge-search category | exact version | search terms')
            category,version,query=args
            rows=kb.search(query,limit=10,category=category,version=version)
            return '\n'.join(f'{name} [{ver}] — {source[:240]}\n{snippet[:500]}' for _,name,snippet,source,ver in rows) or 'No matching records in requested category and version; no fallback.'
        from .context_slots import command as context_command
        result=context_command(kb,verb,args)
        if result is not None:return result
        if verb=='/patch-field-compare':
            from .patch_field_compare import compare
            if len(args)!=4:raise ValueError('Use /patch-field-compare category | reference patch | target patch | exact reference name.')
            return compare(kb,*args)
        if verb=='/patch-identity-compare':
            from .patch_identity import compare
            if len(args)!=3:raise ValueError('Use /patch-identity-compare category | reference patch | target patch.')
            return compare(kb,*args)
        if verb=='/entity-lookup':
            from .entity_lookup import lookup
            if len(args)!=3:raise ValueError('Use /entity-lookup category | exact version | exact name or uuid:ID')
            return lookup(kb,*args)
        if verb=='/detail-coverage':
            from .provider_details import coverage_text
            if len(args) not in (1,2):raise ValueError('Use /detail-coverage category | exact requested patch (omit patch for archive categories).')
            return coverage_text(kb,*args)
        from .profession_workflow import command as profession_workflow_command
        result=profession_workflow_command(verb,args)
        if result is not None:return result
        if verb=='/operation-decision':
            from .operation_decision import command as decision_command
            return decision_command(kb,args)
        if verb=='/history-recommend':
            from .history_recommend import command as historical_command
            return historical_command(kb,args)
        if verb=='/crew-workload':
            from .crew_workload import command as workload_command
            return workload_command(args)
        if verb=='/engineering-faults':
            from .fault_diagnosis import command as fault_command
            return fault_command(args)
        if verb=='/shield-stress':
            from .shield_stress import command as shield_stress_command
            return shield_stress_command(kb,args)
        if verb=='/industry-options':
            from .industry_options import command as industry_options_command
            return industry_options_command(args)
        if verb=='/mission-trade-plan':
            from .mission_trade_plan import command as mission_trade_command
            return mission_trade_command(kb,args)
        if verb=='/cached-trade-fuel-plan':
            from .trade_fuel_plan import command as trade_fuel_command
            return trade_fuel_command(kb,args)
        if verb=='/knowledge-quality':
            from .knowledge_quality import report
            if len(args)!=1:raise ValueError('Use /knowledge-quality exact snapshot version.')
            return report(kb,args[0])
        if verb=='/knowledge-coverage':
            from .coverage import coverage
            if len(args)!=1:raise ValueError('Use /knowledge-coverage exact snapshot version')
            return coverage(kb,args[0])
        from .operations import command as plan_command, HELP as PLAN_HELP
        from .advanced import command as advanced_command, HELP as ADVANCED_HELP
        from .player_tools import command as player_command, HELP as PLAYER_HELP
        from .training import command as training_command, HELP as TRAIN_HELP
        from .mission_tools import command as mission_command, HELP as MISSION_HELP
        from .fleet_tools import command as fleet_command, HELP as FLEET_HELP
        from .completion import command as completion_command, HELP as COMPLETION_HELP
        from .community_cache import command as cache_command, HELP as CACHE_HELP
        from .trade_here import command as here_command, HELP as HERE_HELP
        from .trade_loop import command as loop_command, HELP as LOOP_HELP
        from .run_plan import command as run_plan_command, HELP as RUN_PLAN_HELP
        from .ship_catalog import command as catalog_command, HELP as CATALOG_HELP
        from .sprint import command as sprint_command, HELP as SPRINT_HELP
        from .fuel_routes import command as fuel_command, HELP as FUEL_HELP
        from .engineering import command as engineering_command, HELP as ENGINEERING_HELP
        from .ship_advisor import command as ship_command, HELP as SHIP_HELP
        from .joint_loadout import command as joint_command, HELP as JOINT_HELP
        from .redundancy import command as redundancy_command, HELP as REDUNDANCY_HELP
        from .weapon_advisor import command as weapon_command, HELP as WEAPON_HELP
        from .signature_advisor import command as signature_command, HELP as SIGNATURE_HELP
        from .configurations import command as config_command, HELP as CONFIG_HELP
        from .config_report import command as report_command, HELP as REPORT_HELP
        from .mission_economy import command as economy_command, HELP as ECONOMY_HELP
        from .keybinds import command as keybind_command, HELP as KEYBIND_HELP
        from .sticks import command as sticks_command, HELP as STICKS_HELP
        from .mining import command as mining_command, HELP as MINING_HELP
        from . import base_plan,event_calendar,org_play,player_market
        for module in (event_calendar,player_market,org_play,base_plan):
            result=module.command(kb,verb,args)
            if result is not None:return result
        mined=mining_command(kb,verb,args)
        if mined is not None:return mined
        for advisor in (keybind_command,sticks_command,economy_command,report_command,config_command,signature_command,weapon_command,redundancy_command,joint_command,ship_command,engineering_command,fuel_command,sprint_command,completion_command,cache_command,here_command,loop_command,run_plan_command,catalog_command):
            result=advisor(kb,verb,args)
            if result is not None:return result
        if verb=='/remote-crew':return 'Peer sharing has been removed from this personal-only build. Local crew planning remains available.'
        if verb=='/demo' and not args:
            from .replay import demo
            return demo()
        for advisor in (fleet_command,training_command,mission_command):
            result=advisor(kb,verb,args)
            if result is not None: return result
        player=player_command(kb,verb,args)
        if player is not None: return player
        if verb=='/help': return '/material-discovery version | material; /patch-field-compare category | reference | target | name; /craft-plan version | item | batches | optional inventory JSON; /blueprint item (newest stored version) or /blueprint version | item; /item-shops version | item; /item-value item (what it is worth, offline); /item-sell item (where to sell it, offline); /location-info version | name; /find-facility version | amenity | optional system; /guide [topic]; /patch-notes [patch] [LIVE|PTU|EPTU]; /planner-help [search terms] — searchable planner catalog; '+'; '.join(m.HELP for m in (event_calendar,player_market,org_play,base_plan))+'; '+MINING_HELP+'; '+ECONOMY_HELP+'; '+REPORT_HELP+'; '+CONFIG_HELP+'; '+SIGNATURE_HELP+'; '+WEAPON_HELP+'; '+REDUNDANCY_HELP+'; '+JOINT_HELP+'; '+SHIP_HELP+'; '+ENGINEERING_HELP+'; '+SPRINT_HELP+'; /profile-set tools | on/off; /profile-set memory | on/off; '+COMPLETION_HELP+'; '+CACHE_HELP+'; '+HERE_HELP+'; '+LOOP_HELP+'; '+RUN_PLAN_HELP+'; '+CATALOG_HELP+'; '+FLEET_HELP+'; '+TRAIN_HELP+'; '+KEYBIND_HELP+'; '+STICKS_HELP+'; '+MISSION_HELP+'; /demo; '+PLAYER_HELP+'; '+HELP+'; '+PLAN_HELP+'; '+ADVANCED_HELP+'; /generation-plan ship | total power target | total cooling target'
        if verb=='/generation-plan':
            from .optimizer import generation_plan
            if len(args)!=3: raise ValueError('Use /generation-plan ship | power target | cooling target')
            return generation_plan(kb,*args)
        advanced=advanced_command(kb,verb,args)
        if advanced is not None: return advanced
        plan=plan_command(kb,verb,args)
        if plan is not None: return plan
        if verb=='/ship': return ship_summary(named(kb,'ships',tail))
        if verb=='/compare' and 2<=len(args)<=5: return '\n'.join(ship_summary(named(kb,'ships',a)) for a in args)
        if verb=='/loadout': return loadout(kb,tail)
        if verb=='/fit' and len(args)==2:
            from .planning import fit_candidates
            return fit_candidates(kb,*args)
        if verb=='/combat' and len(args)==2:
            from .planning import combat
            return combat(kb,*args)
        if verb=='/efficiency':
            from .planning import efficiency
            return efficiency(kb,tail)
        if verb=='/rank' and len(args)==2: return ranked(kb,args[0],int(args[1]))
        if verb=='/missions': return missions(kb,tail)
        if verb in ('/mining','/salvage'): return industry(kb,verb[1:],int(tail))
        if verb=='/trade' and len(args)==5: return trade(*args)
        if verb=='/route' and len(args)==2: return route(kb,*args)
        if verb=='/refinery-yields':
            from .refinery_yields import update_reply
            return update_reply(kb)
        if verb=='/prices':
            from .market import prices
            return prices(tail.strip())
        if verb in ('/inventory','/inventory-set','/inventory-find','/inventory-move'): return inventory(kb,verb.removeprefix('/inventory').strip('-'),args)
        if verb in ('/hangar','/hangar-add','/hangar-remove'): return hangar(kb,verb.removeprefix('/hangar').strip('-'),args)
        return HELP
    except (ValueError, ArithmeticError) as exc:
        return f'Advisor input: {exc}'
