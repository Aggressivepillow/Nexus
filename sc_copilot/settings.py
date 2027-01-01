"""Validated local settings; never stores credentials or recorded audio."""
import json
from pathlib import Path

from . import data_home
from .theme import LOOKS,THEMES
DEFAULTS = dict(model='qwen2.5:3b', whisper_path='', voice='', wake_phrase='copilot', rate=0, volume=80, speak_replies=True, speak_alerts=True, alerts=False, piper_executable='', piper_model='', piper_balanced='', piper_military='', piper_technical='', piper_immersive='')

DEFAULTS['overlay_opacity']=100
DEFAULTS['ui_font_size']=19
DEFAULTS['voice_command_keys']={}
# Voice on by default (owner request 2026-12-19). Saved choices are kept on upgrade; older files lack copilot_on_launch, so
# co-pilot mode (which speaks replies and alerts for the session) still starts at launch for them.
DEFAULTS['copilot_on_launch']=True
# Owner request 2026-12-19: fetch base.en at launch when no Whisper folder is set (whisper_setup, SHA-256 pinned).
DEFAULTS['whisper_auto_download']=True
# Proactive co-pilot tips (anticipation.py): off, quiet, normal or chatty.
DEFAULTS['proactive_level']='normal'
# Owner request 2026-12-21: combat callouts (combat_watch.py) on without ticking anything first.
DEFAULTS['combat_callouts']=True
# Owner request 2026-12-21: dogfighting tips for a new pilot (combat_coach.py), with their own switch.
DEFAULTS['combat_coach']=True
# Owner request 2026-12-22: the local model works out new wordings and picks one of Nexus's own answers (understand.py).
DEFAULTS['understand']=True
# Owner request 2026-12-22: Nexus comments on what happens (reactions.py).
DEFAULTS['reactions']=True
# Owner request 2026-12-23: a short remark about the ship just boarded (ship_remarks.py).
DEFAULTS['ship_remarks']=True
# Live Game.log reading (game_log.py), kill counting included. On by default by owner decision 2026-12-22, knowing CIG has not approved it.
DEFAULTS['game_log']=True
# Owner request 2026-12-23: the knowledge records stay unpacked in memory while the game runs (ready_records.py).
DEFAULTS['ready_records']=True
# Owner request 2026-12-24: the Diagnostics performance record (perf_record.py) starts with Nexus.
DEFAULTS['performance_record']=True
# Owner request 2026-12-27: Diagnostics > Track final AI request timings (kept in memory only) is on unless turned off.
DEFAULTS['inference_timings']=True
# Owner request 2026-12-22: "stop talking" is heard while Nexus speaks (stop_talking.py).
DEFAULTS['voice_stop']=True
# Owner request 2026-12-22: a crew beside the ship computer, first a traffic controller with their own voice (controller.py).
DEFAULTS['controller']=True
DEFAULTS['controller_voice']='controller_bright'
# Owner request 2026-12-22 (Wingman AI's features): made-up radio chatter (chatter.py) and the player's own sounds (event_sounds.py).
DEFAULTS['chatter']=False             # owner request 2026-12-23; was on
DEFAULTS['chatter_often']='some'
DEFAULTS['chatter_volume']=55         # percent of the voice volume
# A file saved while chatter was on by default (no chatter_off_applied) is switched off once; turning it on again is kept.
DEFAULTS['chatter_off_applied']=True
DEFAULTS['event_sounds']=True         # silent until the player picks a file
DEFAULTS['event_sounds_volume']=70
# Owner request 2026-12-27: a death screen with a sound (death_screen.py), on until switched off.
DEFAULTS.update(death_screen=True,death_screen_look='shuffle',death_screen_monitor='',death_screen_builtin=True,death_screen_quotes=True,death_screen_words='',death_screen_ship_words='')
# Tip kinds the player muted with "stop suggesting that" (anticipation.KINDS); "resume tips" clears them.
DEFAULTS['proactive_muted']=[]
# Natural local voice and hands-free end of speech (2026-12-20). Kokoro needs its files (Settings > Voice download);
# without them speech falls back to Piper or the Windows voice.
DEFAULTS['kokoro_enabled']=True
DEFAULTS['kokoro_voice']='nexus_signature'
# A voice made from the player's own recording (pocket_voice) for the ship computer; '' uses the Kokoro voice above.
DEFAULTS['own_voice']=''
# Off: warnings stay in the acted recordings the owner chose, also with an own voice (owner decision 2026-12-22).
DEFAULTS['own_voice_warnings']=False
DEFAULTS['thinking_sound']=True
# Comms effect on the Kokoro voice (voice_fx.EFFECTS). Owner request 2026-12-21: off by default. A file saved before this
# (no comms_off_applied) is switched off once, because the old default or a personality pack may have set it; later choices are kept.
DEFAULTS['comms_effect']='off'
DEFAULTS['voice_expression']='full'
DEFAULTS['voice_clips']=True
DEFAULTS['comms_off_applied']=True
DEFAULTS['endpoint_ms']=700          # stop listening after this pause; 0 keeps the fixed 8 s capture
# Owner decision 2026-12-20: game actions run without a second "confirm action", except those that can't be undone.
DEFAULTS['action_confirm']='risky'
DEFAULTS['run_ai_picks']=True      # owner decision 2026-12-26
# Owner request 2026-12-20: "AI runs on its own GPU" on by default. False until the one-time reset of an old saved 'off' ran.
DEFAULTS['ai_gpu_default_applied']=False
# Owner request 2026-12-20: wake phrase "copilot" by default. A file saved before this (no wake_copilot_applied key)
# that still holds the old default "hey copilot" moves to "copilot" once; a phrase the player chose is kept.
DEFAULTS['wake_copilot_applied']=True
OLD_WAKE='hey copilot'
# Owner request 2026-12-20: Kokoro voice Emma (British) by default. A file saved before this (no kokoro_emma_applied)
# that still holds the old default Heart moves to Emma once; a voice the player chose is kept.
DEFAULTS['kokoro_emma_applied']=True
OLD_KOKORO_VOICE='af_heart'
# Owner request 2026-12-20: a more unique default voice. A file saved before this that still holds stock Emma (the
# previous default) moves to the Nexus signature blend once; any other voice the player chose is kept.
DEFAULTS['kokoro_signature_applied']=True
OLD_SIGNATURE_VOICE='bf_emma'
# Owner request 2026-12-20: reconnect official telemetry at launch when a passphrase is stored (DPAPI).
DEFAULTS['telemetry_on_launch']=True
# Owner request 2026-12-20: co-pilot mode listens all the time, no wake word ('always'); 'wake' keeps the wake phrase.
DEFAULTS['listen_mode']='always'
# Owner request 2026-12-22 (Wingman's settings): the player's own talk key and a key that stops Nexus talking (hotkey.py).
DEFAULTS['talk_key']='Ctrl+Alt+F9'
DEFAULTS['talk_key_on']=False
DEFAULTS['talk_hold']=False
DEFAULTS['stop_key']=''
# The same request: small choices from everyday.py and whats_new.py. mic_name and speaker_name are device names ('' is the Windows default).
DEFAULTS.update(mic_name='',speaker_name='',mic_sensitivity=50,longest_speech=12,own_words=[],stop_phrases=[],slow_line=True,answer_stats=False,hide_private=False,whats_new=True,whats_new_seen='')
# Owner request 2026-12-22: a flight stick, throttle or mouse button for the same two jobs (buttons.py), '' for none.
DEFAULTS['talk_button']=''
DEFAULTS['silence_button']=''
DEFAULTS.update(theme='lilac',look='dark')      # colours: theme.THEMES and theme.LOOKS
VOICE_ON=('speak_replies','speak_alerts','copilot_on_launch')
DEFAULTS.update({'piper_'+name:'' for name in ('abathur','cyberpunk','casual','engineer','veteran','netrunner')})

def validate(raw):
    if not isinstance(raw,dict): raw={}
    result=DEFAULTS.copy()
    from .game_input_policy import validate_mappings
    for key, default in DEFAULTS.items():
        val=raw.get(key)
        if type(val) is type(default):
            if isinstance(val,str) and len(val)>4096: continue
            if isinstance(val,str):val=data_home.current(val)      # a folder inside the data folder, saved before its rename
            if key=='rate' and not -10<=val<=10: continue
            if key in ('volume','event_sounds_volume') and not 0<=val<=100: continue
            if key=='chatter_volume' and not 10<=val<=100:continue
            if key=='death_screen_look' and val not in ('shuffle','street','ember'):continue
            if key.startswith('death_screen_') and isinstance(val,str) and len(val)>200:continue
            if key=='chatter_often' and val not in ('rare','some','often'):continue
            if key=='overlay_opacity' and not 30<=val<=100:continue
            if key=='ui_font_size' and not 13<=val<=22:continue
            if key=='proactive_level' and val not in ('off','quiet','normal','chatty'):continue
            if key=='endpoint_ms' and not (val==0 or 300<=val<=2000):continue
            if key in ('kokoro_voice','controller_voice'):
                from .kokoro_voice import VOICES,current
                if key=='kokoro_voice':val=current(val)      # a controller with a retired voice gets the default back
                if val not in VOICES:continue
            if key=='own_voice' and val:
                from .pocket_voice import ID
                from .voice_cloud import ELEVEN,ELEVEN_ID
                if not (ID.match(val) or val.startswith(ELEVEN) and ELEVEN_ID.fullmatch(val[len(ELEVEN):])):continue
            if key=='comms_effect':
                from .voice_fx import EFFECTS
                if val not in EFFECTS:continue
            if key=='voice_expression' and val not in ('full','half','off'):continue
            if key=='action_confirm' and val not in ('risky','all','never'):continue
            if key=='listen_mode' and val not in ('always','wake'):continue
            if key in ('talk_key','stop_key'):
                from .hotkey import clean
                val=clean(val)
                if not val and key=='talk_key':continue
            if key in ('theme','look') and val not in (THEMES if key=='theme' else LOOKS):continue
            if key=='mic_sensitivity' and not 0<=val<=100 or key=='longest_speech' and not 5<=val<=25 or key in ('mic_name','speaker_name','whats_new_seen') and len(val)>200:continue
            if key in ('own_words','stop_phrases'):
                from . import everyday
                val=everyday.words(val) if key=='own_words' else everyday.phrases(val)
            if key in ('talk_button','silence_button'):
                from .buttons import parse
                val=val if parse(val) else ''
            if key=='proactive_muted':
                from .anticipation import KINDS
                val=sorted({k for k in val[:32] if isinstance(k,str) and k in KINDS})
            result[key]=validate_mappings(val) if key=='voice_command_keys' else val
    if result['stop_key']==result['talk_key']:result['stop_key']=''
    if result['silence_button']==result['talk_button']:result['silence_button']=''
    if raw.get('wake_copilot_applied') is not True and result['wake_phrase'].strip().casefold()==OLD_WAKE:
        result['wake_phrase']=DEFAULTS['wake_phrase']
    if raw.get('kokoro_emma_applied') is not True and result['kokoro_voice']==OLD_KOKORO_VOICE:
        result['kokoro_voice']=DEFAULTS['kokoro_voice']
    if raw.get('kokoro_signature_applied') is not True and result['kokoro_voice']==OLD_SIGNATURE_VOICE:
        result['kokoro_voice']=DEFAULTS['kokoro_voice']
    if raw.get('comms_off_applied') is not True:result['comms_effect']=DEFAULTS['comms_effect']
    if raw.get('chatter_off_applied') is not True:result['chatter']=DEFAULTS['chatter']
    return result

MAX_SETTINGS_BYTES = 1024 * 1024


def read(path):
    """Saved settings, with defaults for anything missing or invalid. Raises OSError when the file can't be read."""
    with Path(path).open('rb') as stream:
        raw=stream.read(MAX_SETTINGS_BYTES+1)
    if len(raw)>MAX_SETTINGS_BYTES:return DEFAULTS.copy()
    from .core import strict_small_json
    try:return validate(strict_small_json(raw.decode('utf-8')))
    except (ValueError,RecursionError):return DEFAULTS.copy()


def load(path):
    try:return read(path)
    except OSError:return DEFAULTS.copy()


def save(path, raw):
    """Replace the settings file. Returns where a damaged old file was kept, or None."""
    from .safe_store import write
    return write(path,json.dumps(validate(raw),indent=2),limit=MAX_SETTINGS_BYTES)


def problem(path):
    """Why load() is giving defaults although a settings file exists: 'locked', 'damaged' or '' (nothing wrong)."""
    from .safe_store import damaged
    try:return 'damaged' if damaged(path,limit=MAX_SETTINGS_BYTES) else ''
    except OSError:return 'locked'


def update(path, **changes):
    """Change a few saved settings and keep the rest. Raises OSError, saving nothing, when the file can't be read: writing
    then would replace every other setting with its default."""
    try:saved=read(path)
    except FileNotFoundError:saved=DEFAULTS.copy()
    return save(path,{**saved,**changes})
