"""The long voice check: about five hours of sentences, spoken by the Windows voice, heard by Whisper, then followed to where
Nexus would take them. It runs by itself and sends nothing to the game.

Each sentence is tried twice over. First as written: does it reach the right part of Nexus at all? Then as heard: the
Windows voice reads it, Whisper writes down what it heard, and that text takes the same path. So a result says whether
the fault is in understanding the words or in hearing them. A game action is only matched by name here, against a fixed
list of action ids; nothing is proposed, confirmed or sent. The voice is the computer's, not the player's, so a sentence
that passes can still be misheard in play.
"""
import json
import re
import subprocess
import tempfile
import time
import wave
from pathlib import Path
from . import voice_sweep_names
from .voice_sweep_list import LIST

SECONDS=5*3600                                                        # the owner's "a 5 hour question thing", overnight (2026-12-27)
PACES=(0,3,-3)                                                        # steps on the Windows speech rate: as set, faster, slower

ACTIONS='''v_lights v_toggle_landing_system v_deploy_landing_system v_retract_landing_system v_open_all_doors v_close_all_doors
v_lock_all_doors v_unlock_all_doors v_invoke_ping v_flightready v_toggle_qdrive_engagement v_attack1 v_weapon_cycle_fwd v_self_destruct
v_eject v_power_toggle_shields v_power_toggle_thrusters v_ifcs_toggle_cruise_control v_toggle_missile_mode'''.split()


def cases():
    """((expected, group, sentence), ...) from the list."""
    out=[];head=None
    for line in LIST.strip().splitlines():
        if '|' in line:head=line.split('|',1)
        else:out.append((head[0],head[1],line))
    return tuple(out)


def catalog():
    from .official_telemetry import Action
    from .ship_commands import ACTIONS as SHIP
    names=dict.fromkeys([*ACTIONS,*(name for group in SHIP.values() for name in group[:1])])
    return tuple(Action(name,'spaceship_general',False) for name in names)


def follow(kb,text,actions,provider):
    """(where the window would take this spoken sentence, the reply when it is one that can be shown)."""
    from . import answer_check,black_box,body_ask,desktop_apps,handy,hauling,music,ship_state,stop_talking,timed_reminders,web_ask
    from .action_intent import match
    from .copilot_voice import wake_command
    from .game_actions import DEFAULT_BINDINGS,parse
    if not (answer_check.heard(text) or wake_command(text,catalog=actions,bindings=DEFAULT_BINDINGS)):return 'ignored',''
    if black_box.asked(text):return 'blackbox',''
    if body_ask.parse(text) is not None:return 'body',''
    if ship_state.asks(text) or ship_state.short_reply(text,{},False) is not None and parse(text,actions,DEFAULT_BINDINGS) is None:
        return 'state',''                                              # "gear up" says how it is and asks before changing it
    if stop_talking.asked(text):return 'stop',''
    for name,module in (('handy',handy),('hauling',hauling),('music',music),('apps',desktop_apps),('web',web_ask)):
        if module.parse(text) is not None:return name,''
    if timed_reminders.parse(text) is not None:return 'timer',''
    bound=parse(text,actions,DEFAULT_BINDINGS)                       # the player's own saved phrases act before the word matching
    if bound is not None and bound[0]=='propose':return 'action '+bound[1][0].name,''
    found=match(text,actions)
    if found is not None and found[0]!='none':
        kind,detail=found
        return ('action '+detail.name,'') if kind not in ('say','choose') else (kind,str(detail if kind=='say' else ', '.join(a.name for a in detail)))
    got=answer_check.trace(kb,text,provider,spoken=True)
    where=got.route if got.route in ('model','offline','status') else 'answer'
    return where,answer_check.shown(got.reply)


def speak(text,folder,voice,rate,volume,run=subprocess.run):
    """The sentence as the Windows voice says it: 16 kHz mono samples."""
    from .voice import render_command,render_request
    path=Path(folder)/'sentence.wav';path.unlink(missing_ok=True)
    exe,args=render_command()
    done=run([exe,*args],input=render_request(text,path,voice,rate,volume),capture_output=True,timeout=60,
             creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if done.returncode:raise OSError('Windows speech failed')
    with wave.open(str(path),'rb') as audio:return audio.readframes(audio.getnframes())


def plain(text):
    return re.sub(r'[^a-z0-9]','',text.casefold())


def check(path,*,hear=None,model='',progress=None,cancel=None,sentences=None,extras=False,seconds=None,seed=0,keep=None,clock=time.monotonic,paces=(0,)):
    """Run the list. With extras the questions about every saved name follow it, and seconds ends the run. When everything has been
    asked before then, the next of paces has the voice read it all again that much faster or slower. keep(results)
    is called now and then, so a long run that is cut off still leaves something. hear(sentence), or hear(sentence, pace) on a later reading, gives what was heard; None checks the written words only. With a model named, the
    sentences meant for the AI model are also answered by it and graded for wording."""
    from . import answer_check as ac
    from .intelligence import preferences
    from .misheard import names,repaired
    kb=ac.Quiet(path,performance='light',adaptive='off',gpu_guard='off',workload='manual',tools='off',semantic='off',vector='off',persona='balanced',callsign='',home='')
    known=names(kb);actions=catalog();stand_in=ac.Listener('stand-in','light',False)
    asked=sentences or cases();out=[];ask_model=None
    core=len(asked)
    if extras:
        try:asked=(*asked,*voice_sweep_names.extra(kb,seed))
        except Exception as exc:
            if progress is not None:progress(f'The questions about saved names could not be made ({type(exc).__name__}).')
    if hear is None:paces=(0,)                                        # the written words come out the same every time
    start=clock()
    if model:
        profile=preferences(ac.Quiet(path))
        ask_model=ac.Listener(model,profile.get('performance') if profile.get('performance') not in (None,'','offline') else 'light',True)
    rounds=((pace,n,item) for pace in paces for n,item in enumerate(asked,1))
    for i,(pace,n,(expected,group,sentence,*name)) in enumerate(rounds,1):
        if cancel is not None and cancel.is_set():break
        if seconds is not None and clock()-start>=seconds:break
        entry={'extra':n>core,'pace':pace,'question':sentence,'group':group,'expected':expected,'heard':'','status':ac.GOOD,'problems':[],'reply':''}
        try:
            where,reply=follow(kb,repaired(sentence,known),actions,stand_in)
            if where!=expected:entry['problems'].append(f'Even typed, it goes to "{where}", expected "{expected}".')
            heard_where=where
            if hear is not None:
                entry['heard']=(hear(sentence,pace) if pace else hear(sentence)).strip()
                heard_where,heard_reply=follow(kb,repaired(entry['heard'],known),actions,stand_in) if entry['heard'] else ('nothing heard','')
                if where==expected and heard_where!=expected:
                    entry['problems'].append(f'Misheard as "{entry["heard"]}", which goes to "{heard_where}", expected "{expected}".')
                elif name and heard_where==expected and plain(name[0]) not in plain(repaired(entry['heard'],known)) and heard_reply!=reply:
                    entry['problems'].append(f'Heard another name: "{entry["heard"]}", which gets a different answer than "{name[0]}".')
                reply=heard_reply or reply
            if expected=='answer' and heard_where=='answer' and (n<=core and not pace or entry['problems']):entry['reply']=reply[:600]   # a thousand good replies would bury the report
            if ask_model is not None and not pace and expected=='model' and where=='model':
                got=ac.trace(kb,sentence,ask_model,spoken=True,cancel=cancel)
                if got.route=='model' and not ac.DOWN.search(got.reply):
                    entry['reply']=ac.shown(got.reply)[:1200];entry['problems']+=ac.wording(entry['reply'])
                else:ask_model=None;entry['problems'].append('The AI model gave no answer; the rest are checked without it.')
        except Exception as exc:entry['problems'].append(f'The check itself failed ({type(exc).__name__}).')
        if entry['problems']:entry['status']=ac.BAD
        out.append(entry)
        if keep is not None and i%100==0:keep(out)
        if progress is not None and (entry['problems'] or i%25==0):
            of=f'{i} of {len(asked)*len(paces)}' if seconds is None else f'{i} asked, {max(0,round((seconds-(clock()-start))/60))} minutes left'
            progress(of+'  '+(sentence+''.join('\n      '+p for p in entry['problems']) if entry['problems'] else 'checked'))
    return out


SHOWN=200                                                             # failures listed on screen; the report has all of them


def summary(results):
    bad=[r for r in results if r['status']!='pass']
    out=[f'Long voice check: {len(results)-len(bad)} of {len(results)} sentences went where they should, {len(bad)} did not.']
    extra=[r for r in results if r.get('extra')]
    if extra:
        for label,part in (('The fixed list',[r for r in results if not r.get('extra')]),('Questions about saved names',extra)):
            out.append(f'{label}: {sum(r["status"]=="pass" for r in part)} of {len(part)}.')
    for label,part in (('Read faster',[r for r in results if r.get('pace',0)>0]),('Read slower',[r for r in results if r.get('pace',0)<0])):
        if part:out.append(f'{label}: {sum(r["status"]=="pass" for r in part)} of {len(part)}.')
    for row in bad[:SHOWN]:out.append('  '+row['question']+''.join('\n      '+p for p in row['problems']))
    if len(bad)>SHOWN:out.append(f'  ... and {len(bad)-SHOWN} more, all in the report file.')
    return '\n'.join(out)


def report(results,*,model='',spoken=True,secrets=()):
    from .bug_report import scrub
    from .release import VERSION
    clean=lambda text,limit:scrub(text,secrets,limit)
    return {'kind':'nexus-voice-check','version':VERSION,'model':clean(model,80),'spoken':spoken,'made':time.strftime('%Y-%m-%d %H:%M',time.localtime()),
            'results':[{**r,'question':clean(r['question'],200),'heard':clean(r['heard'],200),'problems':[clean(p,400) for p in r['problems'][:6]],'reply':clean(r['reply'],1200)} for r in results]}


def default_name():
    return time.strftime('Nexus-voice-check-%Y%m%d-%H%M%S.json',time.localtime())
