"""Local-first conversational routing and explicitly managed player context."""
import re
import json

PERSONAS = {'balanced': 'Clear, friendly and practical.', 'military': 'Concise tactical briefing; no invented facts.', 'technical': 'Precise engineering terms and assumptions.', 'immersive': 'In-universe flight companion; label fiction and uncertainty.'}
PERSONAS.update({'abathur':'Clipped analytical science-fiction delivery, original wording.', 'cyberpunk':'Neon-noir technical tone, original wording.', 'casual':'Relaxed conversational delivery.', 'engineer':'Practical engineering specialist.', 'veteran':'Experienced pilot, restrained and practical.', 'netrunner':'Technical operations specialist, original wording.'})
TRAITS = {'formality','humor','verbosity','confidence','role'}
PROFILES = {'light': (4096, 350, '0'), 'balanced': (8192, 650, '1m'), 'quality': (12288, 1000, '3m'), 'deep': (16384, 1500, '3m'), 'offline': (0, 0, '0')}
FIELDS = {'ship': 100, 'location': 100, 'goal': 300, 'persona': 20, 'performance': 20, 'explore': 3, 'tools':3, 'memory':3, 'semantic':3, 'adaptive':3, 'vector':3, 'gpu_guard':3, 'private':3, 'workload':8, 'ram_reserve':3, 'vram_reserve':3, 'vram_total':3, 'gpu_adapter':64, 'cpu_threads':2, 'gpu_layers':3, 'hybrid':3, 'gpu_bound':3, 'speech_verbosity':20, 'ai_gpu':10, 'callsign':24, 'pack':20, 'banter':5, 'home':48, **{k:20 for k in TRAITS}}


from .inference_settings import DEFAULTS as INFERENCE_DEFAULTS
FIELDS.update({key:5 for key in INFERENCE_DEFAULTS})


def ai_own_gpu(profile):
    """AI runs on its own GPU unless the player turned it off: no saved value means on (owner default, 2026-12-20)."""
    return (profile or {}).get('ai_gpu','dedicated')!='shared'


def apply_own_gpu_default(kb):
    """One-time upgrade step: drop a saved 'shared' so the new on-by-default applies. Older Save wrote 'shared' whenever
    the box was unticked, so a stored value doesn't prove the player chose it. Untick and Save again afterwards to keep it off."""
    if preferences(kb).get('ai_gpu')=='shared':preferences(kb,'ai_gpu','')


def preferences(kb, key=None, value=None):
    with kb.connect() as db:
        db.execute('CREATE TABLE IF NOT EXISTS preferences (key TEXT PRIMARY KEY, value TEXT NOT NULL)')
        if key is not None:
            if value is not None:db.execute('BEGIN IMMEDIATE')
            if key not in FIELDS: raise ValueError('Unknown preference.')
            if value is not None:
                value = value.strip()
                if len(value)>FIELDS[key] or any(ord(c)<32 for c in value): raise ValueError('Invalid preference value.')
                if key in INFERENCE_DEFAULTS:
                    from .inference_settings import validate
                    validate(key,value)
                if key=='persona' and value and value not in PERSONAS: raise ValueError('Unknown personality.')
                if key=='pack' and value:
                    from .personality_packs import PACKS,CUSTOM,OWN
                    if value not in PACKS and value not in (CUSTOM,OWN):raise ValueError('Unknown personality pack.')
                if key=='banter' and value and value not in ('off','some','lots'):raise ValueError('Choose off, some or lots.')
                if key=='home' and value:
                    from .banter import valid_home
                    if not valid_home(value):raise ValueError('Home location: up to 48 letters, digits, spaces, dots, apostrophes or hyphens.')
                if key=='callsign':
                    from .persona_lines import valid_callsign
                    if not valid_callsign(value):raise ValueError('Callsign: up to 24 letters, digits, spaces, apostrophes or hyphens, starting with a letter.')
                if key in ('explore','tools','memory','semantic','adaptive','vector','gpu_guard','private','hybrid','gpu_bound') and value and value not in ('on','off'): raise ValueError('Choose on or off.')
                if key in TRAITS|{'speech_verbosity'} and value and value not in ('low','medium','high') and key!='role': raise ValueError('Trait level must be low, medium or high.')
                if key=='role' and value and value not in ('pilot','engineer','gunner','medic','trader','explorer'): raise ValueError('Choose a supported role.')
                if key=='performance' and value and value not in PROFILES: raise ValueError('Unknown performance mode.')
                if key=='workload' and value and value not in ('manual','gameplay','desktop'):raise ValueError('Choose manual, gameplay or desktop.')
                if key=='ai_gpu' and value and value not in ('shared','dedicated'):raise ValueError('Choose shared or dedicated.')
                ranges={'ram_reserve':(2,128),'vram_reserve':(0,96),'vram_total':(1,128),'cpu_threads':(1,32),'gpu_layers':(-1,128)}
                if key in ranges and value:
                    lo,hi=ranges[key]
                    if not re.fullmatch(r'-?\d{1,3}',value) or not lo<=int(value)<=hi:raise ValueError('Resource setting outside supported range.')
                if key=='gpu_adapter' and value and not re.fullmatch(r'luid_0x[0-9a-fA-F]{8}_0x[0-9a-fA-F]{8}',value):raise ValueError('Enter a sampled WDDM adapter LUID.')
                if key=='gpu_bound' and value=='on':
                    selected=db.execute("SELECT value FROM preferences WHERE key='gpu_adapter'").fetchone()
                    if not selected or not re.fullmatch(r'luid_0x[0-9a-fA-F]{8}_0x[0-9a-fA-F]{8}',selected[0]):raise ValueError('Select a sampled adapter LUID before confirming Ollama placement.')
                if key=='gpu_adapter':
                    old=db.execute("SELECT value FROM preferences WHERE key='gpu_adapter'").fetchone()
                    if (old[0] if old else '')!=value:db.execute("DELETE FROM preferences WHERE key='gpu_bound'")
                if key=='private':
                    from .memory_state import private,advance
                    if private(db)!=(value=='on'):advance(db)
                if value: db.execute('INSERT INTO preferences VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(key,value))
                else: db.execute('DELETE FROM preferences WHERE key=?',(key,))
        return dict(db.execute('SELECT key,value FROM preferences'))


def clear_preferences(kb):
    with kb.connect() as db:
        db.execute('PRAGMA secure_delete=ON')
        db.execute('BEGIN IMMEDIATE')
        db.execute('CREATE TABLE IF NOT EXISTS preferences (key TEXT PRIMARY KEY, value TEXT NOT NULL)')
        # Preserve the explicit privacy opt-out when resetting gameplay context.
        db.execute("DELETE FROM preferences WHERE key<>'private'")
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='context_slots'").fetchone():db.execute('DELETE FROM context_slots')


def control(kb, question):
    if question.lower().strip() in ('explore on','explore off','/explore-mode on','/explore-mode off'):
        mode=question.split()[-1].lower(); preferences(kb,'explore',mode); return 'Explore mode '+mode+'. Rumor framing never invents discoveries.'
    if question == '/profile': return json.dumps(preferences(kb), ensure_ascii=False) or '{}'
    if question == '/profile-clear':
        clear_preferences(kb); return 'Player preferences cleared.'
    if question.startswith('/profile-set '):
        key, sep, value = question[len('/profile-set '):].partition('|')
        if not sep: return 'Use /profile-set ship | Gladius (empty value removes field).'
        try: return json.dumps(preferences(kb,key.strip(),value),ensure_ascii=False)
        except ValueError as exc: return str(exc)
    return None


def ship_names(kb, question, profile):
    from .ship_aliases import mentions,resolve
    with kb.connect() as db:
        result=mentions(db,question)
        if not result and profile.get('ship') and re.search(r'\b(my ship|my fighter|my vehicle)\b',question,re.I):
            try:canonical=resolve(db,profile['ship'])
            except ValueError:canonical=None
            if canonical:result=[canonical]
        return result


EXPEDITION_FOLLOWUPS=frozenset(('what is next for that expedition?','what is next for that expedition',"what's next for that expedition?",'show that expedition again','what is the next expedition step?','what is the next expedition step'))


def route_question(kb, question, profile, speaker=None):
    """Deterministic, local-only read advisor selection. No arbitrary execution.
    speaker: the crew member who was asked; what the player switched off for them gets their refusal (crew_skills)."""
    from .crew_skills import denied,denied_command
    from .gameplay import command
    q=question.lower().strip(); cmd=None
    if len(q)>2000 or '|' in q or '\n' in q: return None
    from .fleet_summary import reply as fleet_reply   # "tell me about my fleet", "what is my fleet missing"
    fleet=fleet_reply(kb,question)
    if fleet is not None:return denied(speaker,'gear') or fleet
    from .refinery_yields import reply as refinery_reply   # "where should I refine Quantainium"
    refined=refinery_reply(kb,question)
    if refined is not None:return denied(speaker,'trade') or refined
    from .rock_break import reply as break_reply   # "can my laser break a 12000 kg rock with 30% resistance"
    broken=break_reply(kb,question,profile)
    if broken is not None:return denied(speaker,'trade') or broken
    from .scan_ask import reply as scan_reply   # "what is a 9510 signature"
    scanned=scan_reply(question)
    if scanned is not None:return denied(speaker,'trade') or scanned
    from .split_ask import reply as split_reply   # "split 600k four ways"
    shared=split_reply(question)
    if shared is not None:return denied(speaker,'trade') or shared
    from .blueprints_owned import reply as owned_blueprints   # "do I have the P4-AR blueprint"; adding is copilot_route's
    owned=owned_blueprints(question,change=False)
    if owned is not None:return denied(speaker,'gear') or owned
    from .ship_ask import reply as ship_list   # "what does Drake make", "what ship can I buy with 1 million aUEC"
    listed=ship_list(kb,question)
    if listed is not None:return denied(speaker,'gear') or listed
    from .part_pick import price_reply   # "how much is a size 3 shield"
    priced=price_reply(kb,question)
    if priced is not None:return denied(speaker,'gear') or priced
    from .item_value import reply as item_value   # owner request 2026-12-20: casual "can I sell this?" / "what's it worth?"
    value=item_value(kb,question)
    if value is not None:return denied(speaker,'trade') or value
    from .combat_coach import reply as coach_reply   # owner request 2026-12-21: dogfighting basics in plain words
    coached=coach_reply(question)
    if coached is not None:return denied(speaker,'combat') or coached
    from .org_ask import reply as org_reply   # player organizations, guild halls and the factions of a system
    org=org_reply(kb,question)
    if org is not None:return denied(speaker,'lore') or org
    from .place_ask import reply as place_reply   # "what moons does Hurston have", "where can I mine Quantanium", "where is Cubby Blast"
    placed=place_reply(kb,question)
    if placed is not None:return denied(speaker,'travel') or placed
    from .armor_ask import reply as armor_reply   # "best heavy armor"
    from .gun_ask import named_reply as gun_numbers   # "what's the damage of the P4-AR"
    from .gun_ask import armor_reply as through_armor   # "what does the P4-AR do against heavy armor"
    worn=armor_reply(kb,question) or through_armor(kb,question) or gun_numbers(kb,question)
    if worn is not None:return denied(speaker,'gear') or worn
    from .ship_about import reply as ship_about   # crew, size, guns, fitted parts, beds and role of a named ship
    about=ship_about(kb,question)
    if about is not None:return denied(speaker,'gear') or about
    from .stat_ask import reply as stat_reply   # "pitch rate of the Gladius", "stats on the FR-76 shield": the saved figures
    figure=stat_reply(kb,question)
    if figure is not None:return denied(speaker,'gear') or figure
    from .part_pick import reply as best_part   # "best size 3 shield", "best quantum drive for my Cutlass Black"
    part=best_part(kb,question,profile)
    if part is not None:return denied(speaker,'gear') or part
    from .ship_pick import reply as ship_pick   # "best fighter", "good starter ship for cargo": the records, said as they stand
    picked=ship_pick(kb,question)
    if picked is not None:return denied(speaker,'gear') or picked
    from .field_notes import said as how_to_said   # med beds and bed logout: the note itself
    noted=how_to_said(question)
    if noted is not None:return noted
    if q in ('show my mission board','show mission board','list my missions','my active missions'): cmd='/mission-board'
    elif q in ('show my progress','show mission progress','how am i progressing?'): cmd='/progress'
    elif q in ('audit knowledge','check knowledge quality','show knowledge audit'): cmd='/knowledge-audit'
    elif q in ('what should i do next?','recommend my next step','what should i do next'): cmd='/recommend'
    elif q in ('show crew readiness','show my crew board'): cmd='/crew-board'
    elif q in ('crew operational briefing','show crew operational briefing','brief me on crew objectives'): cmd='/crew-operation-briefing'
    elif q in EXPEDITION_FOLLOWUPS:
        if profile.get('private')=='on' or profile.get('memory')!='on':return None
        recent=kb.recent_context()
        if not recent:return None
        # Only a contiguous explicit review and at most one recognized follow-up.
        # Never recover the expedition identity from an AI-generated response.
        previous=recent[-1][0].strip()
        if previous.casefold() in EXPEDITION_FOLLOWUPS:
            if len(recent)<2:return None
            previous=recent[-2][0].strip()
        match=re.fullmatch(r'(?:review|show) saved expedition ([^|\r\n]{1,100})',previous,re.I)
        if not match:return None
        cmd='/expedition-show '+match[1]
    elif q in ('show operational context','show my operational context','what am i working on?'): cmd='/operation-context'
    elif q in ('run operational preflight','review my departure readiness','review my operational readiness'): cmd='/operation-preflight'
    elif q in ('show my expeditions','show expedition progress','list saved expeditions','show expedition board'): cmd='/expedition-list'
    elif re.fullmatch(r'(?:review|show) saved expedition [^|\n]{1,100}',question.strip(),re.I):
        cmd='/expedition-show '+re.sub(r'^(?:review|show) saved expedition ','',question.strip(),flags=re.I)
    elif q in ('show my pledges','show my buybacks','list my pledges'): cmd='/pledges'
    elif q in ('show hangar availability','which of my ships are available?','show my available ships'):cmd='/hangar-availability'
    elif q in ('show lore coverage','show galactapedia coverage'):cmd='/detail-coverage galactapedia_details'
    elif q in ('show comm-link coverage','show comm link coverage'):cmd='/detail-coverage comm_links_details'
    elif q in ('show my reputation','show faction reputation'):cmd='/reputation'
    elif q in ('show my organizations','show my orgs'):cmd='/orgs'
    elif q in ('go dark','lights out','stealth mode'): cmd='/training stealth'
    elif q in ('lights on','lights off','ship lights on','ship lights off'): cmd='/training lights'
    elif q in ('missile defense','missile warning'): cmd='/training missile defense'
    elif (match:=re.fullmatch(r"(?:(?:what|which) missions? (?:unlocks?|gives?|rewards?) (?:me )?(?:the )?(.{2,100}?) blueprint|how (?:do|can) i (?:unlock|get) (?:the )?(.{2,100}?) blueprint|where (?:do|can) i get (?:the )?(.{2,100}?) blueprint)[?.!]?",question.strip(),re.I)):
        cmd='/blueprint '+next(g for g in match.groups() if g).strip()   # owner request 2026-12-20: which missions unlock a blueprint
    elif re.fullmatch(r"(?:are|is) my (?:flight )?(?:sticks|joysticks|hosas) (?:swapped|reversed|backwards|mixed up|the wrong way round)\??|(?:check|show) my (?:flight )?(?:sticks|joysticks|stick order|joystick order)|which (?:stick|joystick) is js ?[12]\??|(?:my )?(?:sticks|joysticks) (?:are )?(?:swapped|reversed)",q):cmd='/sticks'   # owner request 2026-12-21
    elif q in ('show my keybinds','show ship controls','show my ship controls','keybind cheat sheet','show keybind cheat sheet','what are my keybinds?','what are my ship controls?'): cmd='/keybind-sheet'
    elif (match:=re.fullmatch(r'(?:show |give me )?(?:the |a )?(?:profession workflow|advanced workflow|workflow) for ([a-z ]{1,40})[?.]?',q)):
        from .profession_workflow import WORKFLOWS
        job=match.group(1).strip()
        if job not in WORKFLOWS:return None
        cmd='/profession-workflow '+job
    elif re.fullmatch(r'(?:show |give me )?(?:a )?practice plan for (engineering|hauling|mining|salvage|medical|exploration|combat|racing|towing|data running|base building)[?.]?',q):
        cmd='/practice-plan '+re.search(r'practice plan for (.+?)[?.]?$',q).group(1)
    elif re.fullmatch(r"(?:show |check |list )?(?:me )?(?:my )?refinery(?: jobs?| timers?| orders?| status)?[?.]?|(?:how long (?:on|until|for) (?:my )?refinery(?: jobs?)?|is my refinery(?: job)? (?:done|ready))[?.]?",q): cmd='/refinery'
    elif re.fullmatch(r'(?:show|list|what is in|what.s in) (?:me )?(?:my )?hangar[?.]?',q): cmd='/hangar'
    elif re.fullmatch(r'(?:show|list|what is in|what.s in) (?:me )?(?:my )?inventory[?.]?',q): cmd='/inventory'
    elif (match:=re.fullmatch(r"(?:what is|what.s) in (?:my )?(.{1,120} (?:weapon rack|weapon locker|suit locker|cargo hold|storage|gun rack))(?:[?.])?",q)):
        cmd='/inventory '+match[1].strip()
    elif (match:=re.fullmatch(r"(?:what do i have|what have i left|show (?:my )?inventory|what.s in my inventory) (?:at|on|in|aboard) (?:my )?(.{1,160}?)[?.]?",q)):
        cmd='/inventory '+match[1].strip()
    elif (match:=re.fullmatch(r"(?:where (?:is|are) my|where did i leave (?:my )?|find (?:my )?inventory item)\s*(.{1,160}?)[?.]?",q)):
        cmd='/inventory-find '+match[1].strip()
    else:
        names=ship_names(kb,question,profile)
        if any('|' in n or '\n' in n for n in names): return None
        if len(names)==2 and re.search(r'\b(compare|versus|vs)\b',q): cmd='/compare '+' | '.join(names)
        elif len(names)==2 and re.search(r'\b(combat assessment|shield break|shield damage estimate)\b',q): cmd='/combat '+' | '.join(names)
        elif len(names)==1 and re.search(r'\b(?:readiness|ready)\b',q):
            roles=[r for r in ('combat','hauling','mining','salvage','medical','exploration','engineering') if re.search(r'\b'+r+r'\b',q)]
            if len(roles)==1:cmd=f'/ship-readiness {names[0]} | {roles[0]}'
        elif len(names)==1 and re.search(r'\b(loadout|hardpoints|hardpoint)\b',q):
            if re.search(r'\b(stealth|combat|sustain)\b',q):
                mode='stealth' if 'stealth' in q else 'sustain' if 'sustain' in q else 'combat'
                cmd=f'/fit {names[0]} | {mode}'
            else: cmd='/loadout '+names[0]
        elif len(names)==1 and re.fullmatch(r'(?:show (?:me )?)?(?:recorded )?(?:signatures? (?:for|of) .+|.+ signatures?)[?.]?',q): cmd='/ship-signatures '+names[0]
        elif len(names)==1 and re.fullmatch(r'(?:show (?:me )?)?(?:redundancy (?:for|of) .+|.+ redundancy)[?.]?',q): cmd='/redundancy '+names[0]
        elif len(names)==1 and re.search(r'\b(maintenance|condition|repair reminders)\b',q): cmd='/maintenance '+names[0]
        elif len(names)==1 and re.search(r'\b(power budget|cooling budget|resource audit)\b',q): cmd='/resources '+names[0]
        elif len(names)==1 and re.search(r'\b(stats|statistics|specifications|specs)\b',q): cmd='/ship '+names[0]
        else:
            match=re.search(r'\b(?:size|s)\s*([1-9]|10)\b',q)
            if match:
                size=match[1]
                if 'mining' in q: cmd='/mining '+size
                elif 'salvage' in q: cmd='/salvage '+size
                elif re.search(r'\b(best|rank|highest|strongest)\b',q):
                    kind='regen' if 'regen' in q else 'shield' if 'shield' in q else 'weapon' if 'weapon' in q else None
                    if kind: cmd=f'/rank {kind} | {size}'
            if not cmd:
                m=re.fullmatch(r'(?:find|show|list) (?:me )?([a-z0-9 -]{1,60}) missions[?.]?',q)
                if m: cmd='/missions '+m[1].strip()
    if not cmd: return None
    # Never route network requests, state changes or arbitrary commands from natural language.
    if refused:=denied_command(speaker,cmd):return refused
    # The answer comes first; where it came from follows it.
    return command(kb,cmd)+f'\n\nOffline advisor ({cmd})'
