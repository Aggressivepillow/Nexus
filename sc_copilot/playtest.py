"""In-game play-test checklist: one walk through every live feature, with pass/fail/skip and a short note per step.

Results are a local worksheet in DATA/playtest-results.json (bounded, validated, atomic writes). They record what the
player saw, not verified game mechanics. docs/PLAYTEST.md is generated from STEPS (`python -m sc_copilot.playtest`).
Each result keeps the Nexus build it was recorded on, so a step that failed before a fix (RETEST) asks to be run again,
and voice steps keep the voice timings measured while the step was open. report() renders a scrubbed Markdown report
to paste back into the project thread.
"""
import json
import re
import time
from dataclasses import dataclass
from pathlib import Path

STATUSES=('pass','fail','skip','not_run')
NOTE_LIMIT=500
TIMING_LIMIT=240
FILE_LIMIT=256*1024
CONTROL=re.compile(r'[\x00-\x08\x0b-\x1f\x7f-\x9f]')


@dataclass(frozen=True)
class Step:
    id:str
    phase:str
    title:str
    do:str
    expect:str
    voice:bool=False     # the dialog records voice timings measured while this step is open


STEPS=(
    # Before launching the game.
    Step('P01','Before the game','Window on the upper monitor','Start Nexus, move it to the upper monitor, close it and start it again.','It reopens on the upper monitor at the same size. The glance strip says OFF and "Not connected".'),
    Step('P02','Before the game','Glance view','Press Ctrl+G, then Ctrl+G again. Restart Nexus once while glance view is on.','Tabs hide and the tiles get bigger, then come back. Glance view is still on after the restart.'),
    Step('P03','Before the game','Offline knowledge','Type /ship Gladius (or a ship you own) and /lore Hurston in the Command deck.','Both answer from the local database with no internet request. If the database is empty, run Knowledge > Acquire initial knowledge first.'),
    Step('P04','Before the game','Spoken output','Ask any question with speech on, then press Stop speech while it is talking.','You hear the reply on the right device, and Stop speech cuts it off at once.'),
    Step('P05','Before the game','Voice input','Hold to talk (or Ctrl+Enter) and say "what is a Gladius".','The transcript matches what you said and waits for you to send it. Nothing runs on its own.'),
    # Connecting.
    Step('P06','Connect','Game telemetry settings','In the game: Options > Game Telemetry = Yes, Local Services Access = Local Only, Game Telemetry Actions = Yes. Click Game Telemetry Passphrase to copy it.','The game shows the settings and copies a passphrase.'),
    Step('P07','Connect','Wrong passphrase is refused','Operations > Connect official game telemetry, and paste a wrong passphrase on purpose.','Nexus says the game rejected the passphrase and stops. It does not keep retrying.'),
    Step('P08','Connect','Connect and receive frames','Tick the alerts you want (shield/hull, fuel, engineering, survival, gameplay events, combat watch, travel watch). Connect again with the real passphrase.','Within a few seconds the glance badge changes from OFF to OK (or CAUTION/CRITICAL if something is wrong) and the status says frames are arriving.'),
    # Flying.
    Step('P09','Ship','Shields and hull tiles','Sit in the pilot seat and power on. Compare the Shields and Hull tiles with the in-game HUD.','The numbers match the HUD to within a few percent. Ship name is right.'),
    Step('P10','Ship','Fuel tiles','Compare the H2 fuel and QT fuel tiles with the HUD fuel gauges.','Both match the HUD to within a few percent.'),
    Step('P11','Ship','Seat and gameplay events','While parked, search Operations for "seat" and press Review gameplay event receipts to enable tracking if needed. Leave the pilot seat, sit down again, then press Review gameplay event receipts again.','Seat exit and seat entry are listed, in order.'),
    Step('P12','Ship','Flight warnings','Open Flight warnings, tick Use official game telemetry, and fly a landing approach with gear up, then lower it.','Altitude and sink callouts while descending, a gear-up warning near the ground, and silence once the gear is down.'),
    Step('P13','Ship','Glance readable from the game seat','From your normal seat, glance up at Nexus during flight.','You can read the badge word and the tiles without leaning in. CAUTION and CRITICAL stand out.'),
    # Game actions.
    Step('P14','Game actions','List actions','Type /actions.','A list of every action the running game offers, combat and targeting actions included.'),
    Step('P15','Game actions','Confirmed landing gear','Say or type "toggle landing gear". Then say or type "/action v_self_destruct" and say "cancel action".','The gear moves once, straight away (no confirmation since 0.8.8). Self-destruct only shows a pending action, and nothing is sent after cancel.'),
    Step('P16','Game actions','Cancel and expiry','Request self-destruct (/action v_self_destruct) and say "cancel action". Request it again and wait 20 seconds without saying "confirm action".','Nothing is sent in either case. The pending action is dropped after 15 seconds.'),
    Step('P17','Game actions','Combat ids still need confirmation','Type /action with a combat id from /actions (for example a countermeasure or target-cycle id), then wait 15 seconds without confirming.','A pending action prompt appears; nothing is sent, and the proposal expires after 15 seconds.'),
    # Travel and situation.
    Step('P18','Travel','Location and law','Operations > Review current location, quantum travel and contract, at a station and again in space.','Location and jurisdiction match the star map. Armistice zone is yes at the station and no outside it.'),
    Step('P19','Travel','Quantum travel','Set a quantum destination and jump. Review the situation again while traveling.','Destination, ETA and distance are shown and count down. The QT fuel tile drops after the jump.'),
    Step('P20','Travel','Travel watch','With travel watch ticked, make two or three jumps, leave an armistice zone, then review quantum fuel use and range.','After each jump it says how much fuel was used and the range left. Leaving the armistice zone is announced.'),
    Step('P21','Travel','Tracked contract','Accept a contract and track it. Review the situation.','The contract title, next objective and objectives done match the mobiGlas.'),
    Step('P22','Travel','Trade from here','At a trading terminal, with a recent /prices cache, type /trade-here <patch> | <cargo SCU> | balance | 0 | 120.','Buys at your current location are ranked first, then the same planet, then the same system.'),
    # Combat and hazards.
    Step('P23','Combat and hazards','Combat watch','Take a PvE fight (a low-risk bounty). Let a missile lock on and let shields take hits.','Glance goes CRITICAL on the incoming missile or hit light, "Missile warning" is spoken with your flare and chaff counts, and a weak shield face is called out.'),
    Step('P24','Combat and hazards','After-action','Stay out of combat for at least 30 seconds after the fight.','The end of the engagement is announced and an after-action summary appears. Operations > Review combat watch lists it.'),
    Step('P25','Combat and hazards','Low shield and hull levels','Let shields fall below your HUD warning limit (default 25%), and hull below 50%, if it is safe to do so.','The tile turns CAUTION at the limit and CRITICAL at half of it, with the word as well as the colour.'),
    Step('P26','Combat and hazards','Atmosphere and radiation','Go on EVA, or walk into a hazardous or radiation area with Flight warnings open.','Survival alert for the atmosphere, and Geiger ticks that speed up with radiation.'),
    Step('P27','Combat and hazards','Death and respawn','If you die anyway, respawn and check Review gameplay event receipts.','Death and respawn are listed, and the tiles come back after you board a ship again.'),
    # Robustness and wrap-up.
    Step('P28','Wrap-up','Game closed and reopened','Close the game while connected. Wait 10 seconds, then start it again and load in.','Glance shows NO SIGNAL within about 3 seconds of closing. Nexus keeps retrying and frames resume after loading in, without pasting the passphrase again unless the game made a new one.'),
    Step('P29','Wrap-up','Frame rate','Note the game\'s frame rate in one spot with Nexus connected, then with it disconnected.','No noticeable difference, and no stutter while Nexus speaks.'),
    Step('P30','Wrap-up','Stop telemetry','Operations > Stop official game telemetry.','The badge says OFF, alerts stop, and nothing more is spoken.'),
    Step('P31','Wrap-up','Bug report','Click Report bug, describe anything that failed, and save the report. Open the file in a text editor and search it for your passphrase.','The file saves, lists your play-test results, and does not contain your passphrase.'),
    # Co-pilot and local AI (any time; the AI steps work without the game).
    Step('P32','Co-pilot and local AI','Local AI setup','Settings > Local AI > Set up local AI. Accept the download if offered, then the test message.','Each step asks first. It ends with "Test reply received" and how long it took. Note the time.'),
    Step('P33','Co-pilot and local AI','Chat answer speed','Ask a plain question, for example "what is a good starter ship for cargo". Repeat once during flight.','An answer with numbered sources. Note how long it took outside and during flight, and whether the game stuttered.'),
    Step('P34','Co-pilot and local AI','Co-pilot mode','Press Co-pilot mode and accept. Say "status report", "how is my fuel" and "where am I" (no wake word is needed while it is always listening; with Settings > Listening > Co-pilot listening = Wake phrase first, say "copilot" first).','Spoken answers that match the glance tiles and your location. Turning the mode off restores your voice settings.',True),
    Step('P35','Co-pilot and local AI','Plain-language actions','In co-pilot mode, say "turn on the lights", then "lower the gear".','Each request runs once, straight away, and Nexus says what it is doing (for example "Lowering the landing gear"). Mumbled or uncertain speech is not sent.',True),
    Step('P36','Co-pilot and local AI','Rumor, briefing and recap','Say "tell me a rumor", "what should I do next" and "session recap".','A rumor-style lead for your location (or a request to name a place), the briefing, and the session debrief.',True),
    # New since the 0.8.7 play-test (PRs 40 to 59). Voice and personality: no game needed.
    Step('P37','New: voice and personality','Kokoro voice (Emma)','Settings > Voice > Download Kokoro voice (click it again if you downloaded Kokoro before: it adds a 3 MB pronunciation file). Pick Nexus signature and click Test Kokoro voice. Then ask "what is a Drake Cutlass Black" with speech on.','A natural British voice, not the Windows voice. Ship and maker names are said as words, not spelled out letter by letter. Note any name it says wrong.'),
    Step('P38','New: voice and personality','Personality packs','Settings > Character > Personality pack: pick each pack (Nexus, Wingman, Chief, Ghost, Rook, Netrunner, Hikari) and click Hear this pack. Keep the one you like and press Save settings. Then click Write your own character, fill in the example, press Save and use, and ask "who are you?" and one ordinary question.','Each pack sounds clearly different (voice and short lines such as "Copy." for Wingman). Your own character answers under its own name and in its attitude, in the same voice as before, and still gets the facts right. Note any pack that sounds wrong or robotic.'),
    Step('P39','New: voice and personality','Comms effect','Settings > Voice > Comms effect: try Off, Helmet mic, Ship comms, Long-range radio and Datalink, clicking Test Kokoro voice each time.','It starts on Off. Ship comms has a short squelch click at the start and end. Every setting is still easy to understand over game audio.'),
    Step('P40','New: voice and personality','Banter and jokes','In co-pilot mode say "tell me a joke", then ask "are you alive?". Set Settings > Character > Banter and jokes to Off and ask for a joke again.','An original joke in the pack\'s style and a hidden reply. With Banter Off, actions get no funny remarks, but asking for a joke still works.',True),
    Step('P41','New: voice and personality','Always listening, no wake word','Press Co-pilot mode. Without a wake word say "status report". Then talk to a friend or play a video with speech for a minute.','"Status report" is answered without a wake word. Other talk gets no reply (the status line says "Voice not sent"), and Nexus never answers its own voice.',True),
    Step('P42','New: voice and personality','Voice answer speed','In co-pilot mode ask five things: "how is my fuel", "what is a Gladius", "where am I", "what should I do next" and one question of your own. Then open Diagnostics > Voice timings.','Status answers start within about 2 seconds of you stopping talking; AI answers start speaking before the whole answer is written. The step records the timings; note any answer that felt slow.',True),
    Step('P43','New: voice and personality','Typed answers stream','Type a question such as "what is a good starter ship for cargo" in the Command deck, with Speak replies on.','Words appear as the AI writes them, then the draft is replaced by the checked answer with sources. Speech starts before the answer is finished. Note how long the first words took.'),
    Step('P44','New: voice and personality','Callsign, memory and home','Set Settings > Character > Your callsign. In co-pilot mode say "I\'m flying the Cutlass Black", "my home is Area18", then "what do you remember", "where is home" and "forget my home". Say "good night" at the end of the session.','Nexus uses your callsign now and then, remembers the ship and home for the session, forgets the home when asked, and "good night" gives a spoken recap.',True),
    # Knowledge and setup.
    Step('P45','New: knowledge and setup','Knowledge downloads in the background','Start Nexus and open the Knowledge tab while it updates (or press the refresh button there). Keep using the chat meanwhile.','The chat says when the download starts and finishes, the total % bar moves, and buttons and voice stay usable. A launch with nothing new finishes quickly.'),
    Step('P46','New: knowledge and setup','Blueprint unlocks','Type "which missions unlock the <item> blueprint" for a blueprint you want (or /blueprint <item>).','A list of missions with the chance each one drops the blueprint, from the local database. Note any blueprint with no missions listed.'),
    Step('P47','New: knowledge and setup','What is it worth','Ask, typed or by voice: "can I sell a P4-AR?", "what does Quantanium sell for?", "what\'s a Cutlass Black worth?".','Answers from local data only: best place to sell, price new and cheapest place, or that no shop buys it. Ships give the in-game, rental and pledge price. Note any price that looks wrong against the in-game terminal.',True),
    Step('P48','New: knowledge and setup','Flight sticks','Operations > Flight sticks with both sticks plugged in. Ask "are my sticks swapped?". If they are, press Copy console fix and paste it in the game console (~).','Nexus names your left and right VKB stick and says whether js1 and js2 are swapped. After the console fix the left stick controls what you bound to it.'),
    Step('P49','New: knowledge and setup','AI on its own GPU','Settings > Hardware: AI runs on its own GPU is ticked. Ask two questions a minute apart, then run "ollama ps" in a terminal.','ollama ps says 100% GPU. The second answer has no long model load in Diagnostics > Voice timings or the self-test.'),
    Step('P50','New: knowledge and setup','Passphrase asked at launch','In the game, regenerate the Game Telemetry Passphrase, then start Nexus (or let it reconnect).','Nexus says the passphrase was rejected, asks once for the new one, saves it and connects by itself next launch. Cancel stops it asking.'),
    # In the ship.
    Step('P51','New: in the ship','Live displays','With telemetry connected, watch the live displays above the Command deck chat: turn the ship, start a quantum jump, go on EVA. Press Ctrl+L to pop them out.','The Ship tab compass turns with your heading and shows shield faces, Quantum shows spool and time left, Body shows health and vitals, and the tab and glance tiles switch with activity: hangar, gear down, combat, quantum, on foot. No flicker, and the game keeps its frame rate. The pop-out window works on the other monitor.'),
    Step('P52','New: in the ship','Spoken pre-flight check','Landed in the pilot seat with a door open: say "run a pre-flight check", then "are my doors locked" and "is my gear down".','Nexus leads with what to fix (the open door first), then what is fine. Quick questions get one-line answers that match the ship.',True),
    Step('P53','New: in the ship','Power plans','Say "what power plans do you have", then "travel power" and "combat power". Start spooling quantum with weapons powered and say "yes" to the tip.','Each plan sends only the steps not already in place (for example weapons off for travel). The quantum tip offers to power weapons down, and "yes" within 30 seconds does it once.',True),
    Step('P54','New: in the ship','Co-pilot tips and muting','Make a quantum jump, then fly a landing approach with the gear up. After a tip, say "stop suggesting that". Later say "resume tips".','An arrival tip before you drop out, a gear-up callout below about 150 m, and that kind of tip stops after "stop suggesting that" until you resume tips.',True),
    Step('P55','New: in the ship','Several actions and undo','Say "switch to SCM mode and turn on the lights", then "undo that" and "what did you just do?".','Both actions run in order; undo sends the opposite action and Nexus reads back what it sent. If one part cannot be matched, nothing is sent and Nexus says why.',True),
    Step('P56','New: in the ship','MFD layouts','In your ship say "save MFD layout left shields, right power and centre radar". Leave the seat and board again. Ask "what\'s my MFD layout" and "switch the left MFD to shields".','An MFD reminder once per boarding, your saved layout read back, and an honest answer that Nexus cannot switch MFDs, with your own MFD keybinds.',True),
    Step('P57','New: in the ship','Mining and salvage tools','Sit in a mining or salvage ship and enter mining or salvage mode. Pick a gadget in the Tools tab.','The Tools tab opens by itself and shows the right laser or salvage heads with their modules. A picked gadget changes the laser figures and blinks on the drawn rock.'),
    Step('P58','New: in the ship','Idle nudge and reputation','Tell Nexus "I\'m junior with Covalex" (or your contract giver). Finish three of their contracts. Another time, sit landed for 15 minutes without talking to Nexus.','A reputation check-in after the third finished contract, and one idle nudge that mentions your goal or contract.'),
    Step('P59','New: in the ship','Wrap-up: export the report','Press Export report in this window.','A Markdown report is saved to the reports folder and your Desktop and copied to the clipboard. Paste it in the project thread. It has no passphrase or user name.'),
)
# Steps that failed on 0.8.7 and were fixed in the build named: a fail recorded on an older build asks to be run again.
RETEST=dict.fromkeys(('P11','P12','P15','P16','P25','P33','P34','P35','P36'),'0.8.8')
RETEST['P33']='0.9.3'  # Starter and cargo ship questions use ranked ship records.
RETEST['P23']='0.9.14'  # Shields at zero and spent countermeasures are called out.
RETEST['P13']='0.9.2'  # Larger normal-view tiles and a separate status badge.
RETEST['P04']='0.9.1'  # Stopping a streaming reply could replay it on completion.
VERSION_TEXT=re.compile(r'\d{1,4}(?:\.\d{1,4}){0,3}')
IDS=tuple(step.id for step in STEPS)
BY_ID={step.id:step for step in STEPS}


def clean_note(note,limit=NOTE_LIMIT):
    if not isinstance(note,str):return ''
    return CONTROL.sub(' ',note).strip()[:limit]


def version_key(text):
    """(0, 8, 9) for '0.8.9'; () for anything that is not a plain version."""
    return tuple(int(part) for part in text.split('.')) if isinstance(text,str) and VERSION_TEXT.fullmatch(text) else ()


def needs_retest(step_id,row):
    """A fail recorded before the build that fixed the step (or by a Nexus too old to record its build)."""
    fixed=RETEST.get(step_id)
    return bool(fixed and isinstance(row,dict) and row.get('status')=='fail' and version_key(row.get('build',''))<version_key(fixed))


def pending(results,step_id):
    return step_id not in results or needs_retest(step_id,results[step_id])


def load(path):
    """Saved results keyed by step id. A missing, oversized or malformed file counts as nothing recorded."""
    path=Path(path)
    try:
        if not path.is_file() or path.stat().st_size>FILE_LIMIT:return {}
        data=json.loads(path.read_text(encoding='utf-8'))
    except (OSError,ValueError):return {}
    rows=data.get('results') if isinstance(data,dict) else None
    if not isinstance(rows,dict):return {}
    kept={}
    for key,row in rows.items():
        if key in BY_ID and isinstance(row,dict) and row.get('status') in STATUSES[:3]:
            at=row.get('at');build=row.get('build')
            kept[key]={'status':row['status'],'note':clean_note(row.get('note','')),'at':at if isinstance(at,str) and len(at)<=40 else ''}
            if version_key(build):kept[key]['build']=build
            if row.get('timing'):kept[key]['timing']=clean_note(row['timing'],TIMING_LIMIT)
    return kept


def save(path,results):
    from .release import VERSION
    from .safe_store import write
    body=json.dumps({'version':1,'app_version':VERSION,'results':{k:results[k] for k in IDS if k in results}},indent=2)
    write(path,body,limit=FILE_LIMIT)


def record(path,step_id,status,note='',timing=''):
    """Set one step's result; 'not_run' clears it. Returns the updated results. timing: voice timings seen during the step."""
    if step_id not in BY_ID:raise ValueError('Unknown play-test step.')
    if status not in STATUSES:raise ValueError('Status must be pass, fail, skip or not_run.')
    results=load(path)
    if status=='not_run':results.pop(step_id,None)
    else:
        from .release import VERSION
        results[step_id]={'status':status,'note':clean_note(note),'at':time.strftime('%Y-%m-%d %H:%M',time.localtime()),'build':VERSION}
        if timing:results[step_id]['timing']=clean_note(timing,TIMING_LIMIT)
    save(path,results);return results


def reset(path):
    Path(path).unlink(missing_ok=True)


def counts(results):
    tally={status:0 for status in STATUSES}
    for step in STEPS:tally[results.get(step.id,{}).get('status','not_run')]+=1
    return tally


def retests(results):
    return [step.id for step in STEPS if step.id in results and needs_retest(step.id,results[step.id])]


def next_step(results,after=None,only=None):
    """First step after `after` (or from the start) with no result yet or a fail to re-test, else None. only: ids to consider."""
    start=IDS.index(after)+1 if after in BY_ID else 0
    for step in STEPS[start:]+STEPS[:start]:
        if (only is None or step.id in only) and pending(results,step.id):return step
    return None


def summary(results):
    tally=counts(results)
    lines=[f"Play-test: {tally['pass']} pass, {tally['fail']} fail, {tally['skip']} skipped, {tally['not_run']} not run, of {len(STEPS)} steps."]
    for step in STEPS:
        row=results.get(step.id)
        if row and row['status']=='fail' and not needs_retest(step.id,row):lines.append(f"FAIL {step.id} {step.title}"+(': '+row['note'] if row['note'] else ''))
    again=retests(results)
    if again:lines.append(f'Fixed since your last test, run again: {", ".join(again)}.')
    upcoming=next_step(results)
    lines.append(f'Next: {upcoming.id} {upcoming.title}.' if upcoming else 'Every step has a result.')
    return '\n'.join(lines)


REPORT_LIMIT=200*1024


def report(results,voice_report='',secrets=(),now=None):
    """Markdown report to paste into the project thread. Notes and timings are scrubbed like a bug report (no passphrase,
    user name, paths, emails or tokens); ValueError if a known secret would still be in it."""
    from .bug_report import scrub
    from .release import VERSION
    def cell(text,limit):return scrub(text,secrets,limit).replace('|','/').replace('\n',' ').strip() or '—'
    tally=counts(results);again=retests(results)
    lines=['# Nexus play-test report','',f'Nexus {VERSION} · exported {time.strftime("%Y-%m-%d %H:%M",time.localtime(now))}','',
           f"**{tally['pass']} pass, {tally['fail']} fail, {tally['skip']} skipped, {tally['not_run']} not run** of {len(STEPS)} steps."]
    if again:lines.append(f'Still to re-test after fixes: {", ".join(again)}.')
    fails=[step for step in STEPS if results.get(step.id,{}).get('status')=='fail' and not needs_retest(step.id,results[step.id])]
    if fails:
        lines+=['','## Failed','']
        lines+=[f'- **{s.id} {s.title}**: {cell(results[s.id].get("note",""),NOTE_LIMIT)}'+(f' (voice: {cell(results[s.id]["timing"],TIMING_LIMIT)})' if results[s.id].get('timing') else '') for s in fails]
    phase=None
    for step in STEPS:
        if step.phase!=phase:
            phase=step.phase;lines+=['',f'## {phase}','','| Step | Check | Result | Build | Voice timing | Note |','|---|---|---|---|---|---|']
        row=results.get(step.id,{});status=row.get('status','not run').replace('_',' ')
        if needs_retest(step.id,row):status='fail, re-test'
        lines.append(f"| {step.id} | {step.title} | {status} | {row.get('build') or '—'} | {cell(row.get('timing',''),TIMING_LIMIT)} | {cell(row.get('note',''),NOTE_LIMIT)} |")
    if voice_report:lines+=['','## Voice timings this session','','```',scrub(voice_report,secrets,4000),'```']
    lines+=['','Results are what the player saw, not verified game mechanics.','']
    body='\n'.join(lines)
    if len(body.encode('utf-8'))>REPORT_LIMIT:raise ValueError('Play-test report is too large.')
    if any(isinstance(secret,str) and secret and secret in body for secret in secrets):raise ValueError('Play-test report still contained a secret; nothing was saved.')
    return body


def report_name():
    return time.strftime('Nexus-playtest-report-%Y%m%d-%H%M%S.md',time.localtime())


def markdown():
    from .release import VERSION
    lines=['# In-game play-test checklist','',
           f'Generated from `sc_copilot/playtest.py` for Nexus {VERSION}; regenerate with `python -m sc_copilot.playtest > docs/PLAYTEST.md`.','',
           'One walk through every live feature. In Nexus, press **Play-test** under the glance strip (or Diagnostics >',
           '**Play-test checklist**) to record pass, fail or skip with a short note per step; results stay in',
           '`playtest-results.json` in the data folder, with the Nexus build each one was recorded on. When a step fails, press',
           '**Report bug for this step** so the report carries that step and the recent telemetry. **Report bug** (Ctrl+Shift+B)',
           'works any time; see the user guide.','',
           'The window opens on the next step to do and moves on after each result. **Show** picks all steps, only the steps',
           'still to do, or only the features new since the 0.8.7 play-test (P37 onwards). A step that failed on 0.8.7 and has',
           'been fixed since (P04, P11 to P13, P15, P16, P25, P33 to P36) is marked RETEST and counts as still to do.',
           'Steps marked (voice) record the voice timings Nexus measured while the step was open: time to first spoken word and',
           'where it went (transcribing, AI, speech). **Export report** saves a Markdown report to the `reports` folder and your',
           'Desktop and copies it to the clipboard, scrubbed like a bug report, to paste into the project thread.','',
           '**Diagnostics > Run self-test** fills in P03, P08, P14, P17, P31 and P32 when its checks settle them (notes start',
           '"Self-test:"), without changing results you recorded yourself.','',
           'The other steps record what you saw in the game. They are not automated and do not prove game mechanics. Skip anything',
           'unsafe for your character or ship (P25 to P27 can cost you a ship).','']
    phase=None
    for step in STEPS:
        if step.phase!=phase:
            phase=step.phase;lines+=['## '+phase,'','| Step | Check | Do | Expect |','|---|---|---|---|']
        lines.append(f'| {step.id} | {step.title}{" (voice)" if step.voice else ""} | {step.do.replace("|",chr(92)+"|")} | {step.expect.replace("|",chr(92)+"|")} |')
        if step is STEPS[-1] or STEPS[IDS.index(step.id)+1].phase!=phase:lines.append('')
    return '\n'.join(lines)


if __name__=='__main__':
    print(markdown(),end='')
