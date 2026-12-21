"""In-game play-test checklist: one walk through every live feature, with pass/fail/skip and a short note per step.

Results are a local worksheet in DATA/playtest-results.json (bounded, validated, atomic writes). They record what the
player saw, not verified game mechanics. docs/PLAYTEST.md is generated from STEPS (`python -m sc_copilot.playtest`).
"""
import json
import os
import re
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

STATUSES=('pass','fail','skip','not_run')
NOTE_LIMIT=500
FILE_LIMIT=256*1024
CONTROL=re.compile(r'[\x00-\x08\x0b-\x1f\x7f-\x9f]')


@dataclass(frozen=True)
class Step:
    id:str
    phase:str
    title:str
    do:str
    expect:str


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
    Step('P11','Ship','Seat and gameplay events','Leave the seat, then sit down again. Operations > Review gameplay event receipts.','Seat exit and seat entry are listed, in order.'),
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
    Step('P34','Co-pilot and local AI','Co-pilot mode','Press Co-pilot mode and accept. Say your wake phrase, then "status report", "how is my fuel" and "where am I".','Spoken answers that match the glance tiles and your location. Turning the mode off restores your voice settings.'),
    Step('P35','Co-pilot and local AI','Plain-language actions','After the wake phrase, say "turn on the lights", then "lower the gear".','Each request runs once, straight away, and Nexus says what it is doing (for example "Lowering the landing gear"). Mumbled or uncertain speech is not sent.'),
    Step('P36','Co-pilot and local AI','Rumor, briefing and recap','Say "tell me a rumor", "what should I do next" and "session recap".','A rumor-style lead for your location (or a request to name a place), the briefing, and the session debrief.'),
)
IDS=tuple(step.id for step in STEPS)
BY_ID={step.id:step for step in STEPS}


def clean_note(note):
    if not isinstance(note,str):return ''
    return CONTROL.sub(' ',note).strip()[:NOTE_LIMIT]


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
            at=row.get('at');kept[key]={'status':row['status'],'note':clean_note(row.get('note','')),'at':at if isinstance(at,str) and len(at)<=40 else ''}
    return kept


def save(path,results):
    from .release import VERSION
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    body=json.dumps({'version':1,'app_version':VERSION,'results':{k:results[k] for k in IDS if k in results}},indent=2)
    fd,temp=tempfile.mkstemp(prefix='.playtest-',dir=path.parent)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as stream:stream.write(body)
        os.replace(temp,path)
    finally:Path(temp).unlink(missing_ok=True)


def record(path,step_id,status,note=''):
    """Set one step's result; 'not_run' clears it. Returns the updated results."""
    if step_id not in BY_ID:raise ValueError('Unknown play-test step.')
    if status not in STATUSES:raise ValueError('Status must be pass, fail, skip or not_run.')
    results=load(path)
    if status=='not_run':results.pop(step_id,None)
    else:results[step_id]={'status':status,'note':clean_note(note),'at':time.strftime('%Y-%m-%d %H:%M',time.localtime())}
    save(path,results);return results


def reset(path):
    Path(path).unlink(missing_ok=True)


def counts(results):
    tally={status:0 for status in STATUSES}
    for step in STEPS:tally[results.get(step.id,{}).get('status','not_run')]+=1
    return tally


def next_step(results,after=None):
    """First step after `after` (or from the start) with no result yet, else None."""
    start=IDS.index(after)+1 if after in BY_ID else 0
    for step in STEPS[start:]+STEPS[:start]:
        if step.id not in results:return step
    return None


def summary(results):
    tally=counts(results)
    lines=[f"Play-test: {tally['pass']} pass, {tally['fail']} fail, {tally['skip']} skipped, {tally['not_run']} not run, of {len(STEPS)} steps."]
    for step in STEPS:
        row=results.get(step.id)
        if row and row['status']=='fail':lines.append(f"FAIL {step.id} {step.title}"+(': '+row['note'] if row['note'] else ''))
    upcoming=next_step(results)
    lines.append(f'Next: {upcoming.id} {upcoming.title}.' if upcoming else 'Every step has a result.')
    return '\n'.join(lines)


def markdown():
    from .release import VERSION
    lines=['# In-game play-test checklist','',
           f'Generated from `sc_copilot/playtest.py` for Nexus {VERSION}; regenerate with `python -m sc_copilot.playtest > docs/PLAYTEST.md`.','',
           'One walk through every live feature. In Nexus, press **Play-test** under the glance strip (or Diagnostics >',
           '**Play-test checklist**) to record pass, fail or skip with a short note per step; results stay in',
           '`playtest-results.json` in the data folder. When a step fails, press **Report bug for this step** so the report',
           'carries that step and the recent telemetry. **Report bug** (Ctrl+Shift+B) works any time; see the user guide.','',
           '**Diagnostics > Run self-test** fills in P03, P08, P14, P17, P31 and P32 when its checks settle them (notes start',
           '"Self-test:"), without changing results you recorded yourself.','',
           'The other steps record what you saw in the game. They are not automated and do not prove game mechanics. Skip anything',
           'unsafe for your character or ship (P25 to P27 can cost you a ship).','']
    phase=None
    for step in STEPS:
        if step.phase!=phase:
            phase=step.phase;lines+=['## '+phase,'','| Step | Check | Do | Expect |','|---|---|---|---|']
        lines.append(f'| {step.id} | {step.title} | {step.do.replace("|",chr(92)+"|")} | {step.expect.replace("|",chr(92)+"|")} |')
        if step is STEPS[-1] or STEPS[IDS.index(step.id)+1].phase!=phase:lines.append('')
    return '\n'.join(lines)


if __name__=='__main__':
    print(markdown(),end='')
