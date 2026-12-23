"""Patch-day helper: after a Star Citizen update, clear the shader cache, update StarStrings and refresh knowledge.

Each step is optional and runs only after one explicit user confirmation (the Qt dialog asks before deleting).
Steps are independent: a failure in one is reported and the next still runs.

Shader cache: the game keeps compiled shaders in ``%LOCALAPPDATA%\\Star Citizen``, one folder per game build
(for example ``sc-alpha-4.0.2`` or ``starcitizen_live_...``), each holding a ``shaders`` folder. RSI support's
troubleshooting steps after a patch say to delete them; the game rebuilds them on the next start (the first load is
slower). Nexus only removes direct child folders of that root that look like those build folders, never files,
links or junctions, and never anything outside the root. The exact folder names are not verified on a live PC.

New-build notice: the LIVE folder's ``build_manifest.id`` (read best effort by ``starstrings.game_build``) is compared
with the build recorded at the last patch-day run. Reading it is local only; no network.
"""
import json
import os
import re
import shutil
import stat
import time
from pathlib import Path

from . import safe_store,starstrings,text_stats

STATE_NAME='patch_day.json'
MAX_STATE=64*1024
SHADER_PARENT='Star Citizen'
BUILD_DIR_RE=re.compile(r'^(sc-alpha|sc-beta|sc-|starcitizen)[\w.\-]*$',re.IGNORECASE)
MAX_SCAN_FILES=200_000
MAX_TARGETS=64
STEPS=('shaders','knowledge','starstrings')   # knowledge first: the text pack takes its figures from it


# ---- state -----------------------------------------------------------------------------------------------------

def read_state(data_dir):
    """Last run and build. Raises OSError when the file exists but can't be read, so a save never drops the other one."""
    data=safe_store.read(Path(data_dir)/STATE_NAME,limit=MAX_STATE);out={}
    if isinstance(data.get('build'),str) and len(data['build'])<=80:out['build']=data['build']
    if isinstance(data.get('last_run'),int):out['last_run']=data['last_run']
    return out


def load_state(data_dir):
    try:return read_state(data_dir)
    except OSError:return {}


def save_state(data_dir,state):
    safe_store.write(Path(data_dir)/STATE_NAME,json.dumps({k:state[k] for k in ('build','last_run') if k in state}),limit=MAX_STATE)


# ---- shader cache ----------------------------------------------------------------------------------------------

def shader_root(env=None):
    """%LOCALAPPDATA%\\Star Citizen, or None when LOCALAPPDATA is unset (non-Windows) or the folder is missing."""
    env=os.environ if env is None else env
    base=env.get('LOCALAPPDATA','')
    if not base or len(base)>300:return None
    root=Path(base)/SHADER_PARENT
    try:
        if _is_link(root) or not root.is_dir():return None
    except OSError:return None
    return root


def _is_link(path):
    """Symlink or Windows junction/reparse point. Such entries are never followed or removed."""
    try:st=os.lstat(path)
    except OSError:return True
    if stat.S_ISLNK(st.st_mode):return True
    if getattr(st,'st_file_attributes',0)&getattr(stat,'FILE_ATTRIBUTE_REPARSE_POINT',0x400):return True
    isjunction=getattr(os.path,'isjunction',None)
    return bool(isjunction and isjunction(path))


def _size(folder,budget):
    """Bounded walk without following links. Returns (bytes, files, complete)."""
    total=files=0
    stack=[folder]
    while stack:
        try:entries=list(os.scandir(stack.pop()))
        except OSError:continue
        for entry in entries:
            try:
                if entry.is_symlink() or _is_link(entry.path):continue
                if entry.is_dir(follow_symlinks=False):stack.append(entry.path)
                else:
                    total+=entry.stat(follow_symlinks=False).st_size;files+=1
                    if files>=budget:return total,files,False
            except OSError:continue
    return total,files,True


def scan_shaders(root):
    """List shader build folders under root as dicts {name, bytes, files}. Root must come from shader_root()."""
    if root is None:return []
    out=[];budget=MAX_SCAN_FILES
    try:entries=sorted(os.scandir(root),key=lambda e:e.name.casefold())
    except OSError:return []
    for entry in entries[:MAX_TARGETS*4]:
        try:
            if not BUILD_DIR_RE.match(entry.name) or _is_link(entry.path) or not entry.is_dir(follow_symlinks=False):continue
        except OSError:continue
        size,files,complete=_size(entry.path,max(budget,1));budget-=files
        out.append({'name':entry.name,'bytes':size,'files':files,'complete':complete})
        if len(out)>=MAX_TARGETS:break
    return out


def human(n):
    for unit in ('bytes','KB','MB','GB'):
        if n<1024 or unit=='GB':return f'{n:.0f} {unit}' if unit=='bytes' else f'{n:.1f} {unit}'
        n/=1024


def shader_summary(found):
    if not found:return 'Shader cache: nothing to clear.'
    size=sum(f['bytes'] for f in found);files=sum(f['files'] for f in found)
    more='' if all(f['complete'] for f in found) else ' or more'
    return f'Shader cache: {len(found)} build folder(s), {human(size)}{more} in {files} file(s).'


def clear_shaders(root,names):
    """Delete the named build folders directly under root. Re-validates every name; returns a report line."""
    if root is None:return 'Shader cache: folder not found (nothing deleted).'
    root=Path(root)
    if _is_link(root):return 'Shader cache: folder is a link; nothing deleted.'
    removed=[];failed=[];skipped=0
    for name in list(names)[:MAX_TARGETS]:
        if not isinstance(name,str) or not BUILD_DIR_RE.match(name) or Path(name).name!=name:skipped+=1;continue
        target=root/name
        try:
            if _is_link(target) or not target.is_dir() or target.resolve().parent!=root.resolve():skipped+=1;continue
        except OSError:skipped+=1;continue
        errors=[]
        shutil.rmtree(target,onexc=lambda fn,path,exc:errors.append(type(exc).__name__))
        (failed if errors or target.exists() else removed).append(name)
    parts=[f'Shader cache: cleared {len(removed)} build folder(s).']
    if failed:parts.append(f'{len(failed)} folder(s) could not be fully removed; close Star Citizen and the RSI Launcher and try again.')
    if skipped:parts.append(f'{skipped} entry(ies) skipped.')
    if removed:parts.append('The first game start will be slower while shaders rebuild.')
    return ' '.join(parts)


# ---- game build ------------------------------------------------------------------------------------------------

def game_build(data_dir,drives=None):
    """(build string or '', LIVE folder or None). Uses the StarStrings folder override when set."""
    live,_=starstrings.resolve_game_dir(starstrings.load_state(data_dir),drives)
    return (starstrings.game_build(live) if live else ''),live


def new_build(data_dir,drives=None):
    """Local only. Returns the new build string when it differs from the last recorded one, else ''.
    The first sighting is recorded silently so a fresh install does not nag."""
    build,_=game_build(data_dir,drives)
    if not build:return ''
    try:state=read_state(data_dir)
    except OSError:return ''   # in use: not a first sighting
    if not state.get('build'):
        state['build']=build
        try:save_state(data_dir,state)
        except OSError:pass
        return ''
    return build if build!=state['build'] else ''


def mark_done(data_dir,build,now=None):
    state=read_state(data_dir);state['last_run']=int(now if now is not None else time.time())
    if build:state['build']=build
    save_state(data_dir,state)


# ---- plan and run ----------------------------------------------------------------------------------------------

def plan(data_dir,drives=None,env=None):
    """Read-only overview used by the dialog. Returns (text, shader root, found folders, starstrings_installed)."""
    build,live=game_build(data_dir,drives);state=load_state(data_dir)
    lines=[f'Game build: {build}.' if build else 'Game build: unknown (LIVE folder or build_manifest.id not found).']
    if build and state.get('build') and build!=state['build']:lines.append(f'New since the last patch-day run (was {state["build"]}).')
    if state.get('last_run'):lines.append('Last patch-day run: '+time.strftime('%Y-%m-%d %H:%M',time.localtime(state['last_run']))+'.')
    root=shader_root(env);found=scan_shaders(root)
    lines.append(shader_summary(found) if root else 'Shader cache: %LOCALAPPDATA%\\Star Citizen not found.')
    installed=bool(starstrings.load_state(data_dir).get('installed'))
    lines.append('StarStrings: installed through Nexus; will update to the latest release.' if installed else
                 'StarStrings: not installed through Nexus yet (tick the box to install it).' if live else
                 'StarStrings: Star Citizen LIVE folder not found.')
    lines.append('Knowledge: refreshes ships, locations, missions, items and lore from the Star Citizen Wiki (5-10 minutes).')
    return '\n'.join(lines),root,found,installed


def run(data_dir,steps,*,root=None,names=(),kb=None,progress=None,install=None,acquire=None,drives=None):
    """Run the chosen steps in order. Callers have already confirmed with the user.
    install(data_dir) and acquire(kb, progress) are injected for testing; defaults use the real modules."""
    report=progress or (lambda line:None);out=[]
    def note(line):out.append(line);report(line)
    steps=[s for s in STEPS if s in set(steps)]
    if not steps:return 'Patch-day helper: no steps selected.'
    note('Patch-day helper: '+', '.join(steps)+'.')
    if 'shaders' in steps:
        try:note(clear_shaders(root,names))
        except OSError as exc:note(f'Shader cache: not cleared ({type(exc).__name__}).')
    if 'knowledge' in steps:
        if kb is None and acquire is None:note('Knowledge: not refreshed (no knowledge database).')
        else:
            if acquire is None:
                from .bootstrap_knowledge import acquire as real
                from .refresh_coordination import coordinated
                acquire=lambda k,p:coordinated(k,lambda:real(k,progress=p))
            note('Knowledge: refreshing from the Star Citizen Wiki…')
            try:result=acquire(kb,report)
            except Exception as exc:result=f'Operation failed: {type(exc).__name__}'
            result=(result or '').strip() or 'Knowledge: no result.'
            if result.startswith('Operation failed:'):result+='\nNo knowledge was changed. Check that this PC can open https://api.star-citizen.wiki in a browser.'
            note(result)
    if 'starstrings' in steps:
        install=install or (lambda d:starstrings.install_latest(d,force=True,extras=text_stats.chosen(d,kb)))
        note('StarStrings: updating…')
        try:result=install(data_dir)
        except Exception as exc:result=f'StarStrings update failed ({type(exc).__name__}).'
        note(result.splitlines()[-1] if result else 'StarStrings: no result.')
    build,_=game_build(data_dir,drives)
    try:mark_done(data_dir,build)
    except OSError:pass
    note('Patch-day helper finished.')
    return '\n'.join(out)
