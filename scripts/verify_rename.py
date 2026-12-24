"""CI only (Windows): upgrade a real published install (folders still called SC-CoPilot) with the new installer.

The program, Start menu group and pinned and desktop shortcuts move to Nexus; the installed Nexus.exe then renames the data folder, keeping
every file, and full paths saved under the old name still work. Then the same for an update started inside Nexus, which names the old
folder to the installer (/DIR=).
"""
import os
import shutil
import subprocess
import sys
import time
import urllib.request
import hashlib
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from sc_copilot import self_update

# Moved the data folder but left the program behind when it updated itself, because of /DIR.
STUCK_URL='https://github.com/Aggressivepillow/Nexus/releases/download/v0.9.43/Nexus-Setup-0.9.43.exe'
OLD_URL='https://github.com/Aggressivepillow/Nexus/releases/download/v0.9.36/Nexus-Setup-0.9.36.exe'
QUIET=['/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART']


def step(text):
    print('Rename check:',text,flush=True)      # flushed: the log is all there is when a run fails or hangs


def stop(process):
    """End a program and what it started: Setup does its work in a child process that a plain kill leaves running."""
    subprocess.run(['taskkill','/T','/F','/PID',str(process.pid)],capture_output=True,timeout=60)


def run(command,timeout,env=None):
    process=subprocess.Popen(command,env=env)
    try:code=process.wait(timeout)
    finally:
        if process.poll() is None:stop(process)
    need(code==0,f'{Path(command[0]).name} ended with exit code {code}')


def stop_leftovers(folders):
    """Anything still running from the installers or the installed program, so a failed check can't hold the job open."""
    where=' -or '.join(f"$_.Path -like '{folder}\\*'" for folder in folders)
    found=shell(f"Get-Process | Where-Object {{ $_.ProcessName -like 'Nexus*' -or ($_.Path -and ({where})) }} | "
                "ForEach-Object { \"$($_.Id) $($_.ProcessName)\"; Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue }")
    if found:step('stopped left-over processes: '+found.replace('\n',', '))


def download(url,path):
    for attempt in (1,2,3):
        try:
            with urllib.request.urlopen(url,timeout=60) as response,open(path,'wb') as out:shutil.copyfileobj(response,out)
            return
        except OSError as exc:
            step(f'download attempt {attempt} failed ({type(exc).__name__}: {exc})')
            if attempt==3:raise


def need(ok,text):
    if not ok:raise SystemExit('Rename check failed: '+text)


def shell(script):
    done=subprocess.run(['pwsh','-NoProfile','-Command',script],capture_output=True,text=True,timeout=120)
    need(done.returncode==0,done.stderr);return done.stdout.strip()


def shortcut(path,target=None):
    start=f"$l=(New-Object -ComObject WScript.Shell).CreateShortcut('{path}');"
    if target:shell(start+f"$l.TargetPath='{target}';$l.Save()")
    else:return shell(start+'$l.TargetPath')


def nexus_update(installer,target,log):
    """Run an installer exactly as an installed Nexus does, and wait for the Nexus it reopens (which here only moves the data) to end."""
    run(self_update.command(installer,target,log),300,env={**os.environ,'SC_COPILOT_MOVE_SMOKE':'1'})
    for _ in range(90):
        # Get-Process with a name that is not running makes pwsh end with 1, so the list is filtered instead.
        if not shell("Get-Process | Where-Object ProcessName -eq 'Nexus' | ForEach-Object Id"):return
        time.sleep(1)
    need(False,'the reopened Nexus did not end')


def check_update_inside_nexus(installer,published,programs,old_app,new_app,old_data,new_data):
    step('update inside Nexus: clearing the earlier test install')
    shell(f"foreach($p in '{old_app}','{new_app}','{old_data}','{new_data}'){{if(Test-Path $p){{Remove-Item $p -Recurse -Force}}}}")
    temp=Path(os.environ['RUNNER_TEMP']);stuck=temp/'Nexus-Setup-0.9.43.exe'
    step('installing 0.9.36, then letting it update itself to 0.9.43');download(STUCK_URL,stuck);run([str(published),*QUIET],300)
    old_data.mkdir(parents=True,exist_ok=True);(old_data/'desktop-settings.json').write_text('{"synthetic":1}')
    nexus_update(stuck,old_app,temp/'update-0943.log')
    need((old_app/'Nexus.exe').is_file() and not new_app.exists(),'0.9.43 was expected to stay in the old folder')
    before=files(new_data)

    links=[Path(shell("[Environment]::GetFolderPath('Desktop')"))/'My Nexus.lnk']
    pins=Path(os.environ['APPDATA'])/'Microsoft/Internet Explorer/Quick Launch/User Pinned'
    for place in ('TaskBar','StartMenu'):
        (pins/place).mkdir(parents=True,exist_ok=True);links.append(pins/place/'Nexus.lnk')
    for link in links:shortcut(link,old_app/'Nexus.exe')

    step('updating from inside Nexus with the new installer');nexus_update(installer,old_app,temp/'update-new.log')
    need((new_app/'Nexus.exe').is_file(),'no program in Programs\\Nexus after an update from inside Nexus')
    need(not old_app.exists(),f'the old program folder is still there: {list(old_app.rglob("*"))[:10] if old_app.exists() else ""}')
    need((programs/'Nexus/Nexus.lnk').is_file(),'Start menu shortcut')
    for link in [programs/'Nexus/Nexus.lnk',*links]:need(shortcut(link).lower()==str(new_app/'Nexus.exe').lower(),f'{link} still points to the old folder')
    where=shell("(Get-ItemProperty 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\SC-CoPilot-AI_is1').InstallLocation")
    need(where.rstrip('\\').lower()==str(new_app).lower(),f'Windows lists the program in {where}')
    need(files(new_data)==before,'the data changed')

    step('the next update stays in the new folder');nexus_update(installer,new_app,temp/'update-again.log')
    need((new_app/'Nexus.exe').is_file() and not old_app.exists(),'second update')
    step('uninstalling');run([str(new_app/'unins000.exe'),*QUIET],300)
    os.rmdir(old_data);shell(f"Remove-Item '{new_data}' -Recurse -Force; Remove-Item {','.join(repr(str(x)) for x in links)} -ErrorAction SilentlyContinue")
    print('Update from inside Nexus: program moved from the old folder, shortcuts and pinned shortcut files repointed, data kept.')


def files(folder):
    return {str(p.relative_to(folder)):hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.rglob('*') if p.is_file()}


def main():
    if os.environ.get('GITHUB_ACTIONS')!='true' or os.name!='nt':raise SystemExit('Only for the disposable Windows CI runner.')
    local=Path(os.environ['LOCALAPPDATA']);programs=Path(os.environ['APPDATA'])/'Microsoft/Windows/Start Menu/Programs'
    old_app=local/'Programs/SC-CoPilot';new_app=local/'Programs/Nexus';old_data=local/'SC-CoPilot';new_data=local/'Nexus'
    installers=list((ROOT/'dist/installer').glob('Nexus-Setup-*.exe'));need(len(installers)==1,'expected one installer')
    try:
        check(installers[0],local,programs,old_app,new_app,old_data,new_data)
        check_update_inside_nexus(installers[0],Path(os.environ['RUNNER_TEMP'])/'Nexus-Setup-0.9.36.exe',programs,old_app,new_app,old_data,new_data)
    finally:stop_leftovers((old_app,new_app))


def check(installer,local,programs,old_app,new_app,old_data,new_data):
    step('clearing earlier test installs')
    shell(f"foreach($p in '{old_app}','{new_app}','{old_data}','{new_data}'){{if(Test-Path $p){{Remove-Item $p -Recurse -Force}}}}")
    published=Path(os.environ['RUNNER_TEMP'])/'Nexus-Setup-0.9.36.exe';step('downloading the published 0.9.36 installer');download(OLD_URL,published)
    step('installing 0.9.36');run([str(published),*QUIET],300)
    need((old_app/'Nexus.exe').is_file() and (programs/'Star Citizen Co-Pilot/Nexus.lnk').is_file(),'the published version did not install as expected')

    step('making test data and shortcuts')
    (old_data/'whisper/base.en').mkdir(parents=True,exist_ok=True)
    (old_data/'knowledge.sqlite').write_bytes(os.urandom(5_000_000));(old_data/'desktop-settings.json').write_text('{"synthetic":1}')
    (old_data/'whisper/base.en/model.bin').write_bytes(os.urandom(1_000_000))
    before=files(old_data)
    desktop=Path(shell("[Environment]::GetFolderPath('Desktop')"))/'My Nexus.lnk'
    pinned=Path(os.environ['APPDATA'])/'Microsoft/Internet Explorer/Quick Launch/User Pinned/TaskBar/Nexus.lnk';pinned.parent.mkdir(parents=True,exist_ok=True)
    for link in (desktop,pinned):shortcut(link,old_app/'Nexus.exe')

    step('upgrading with the new installer');run([str(installer),*QUIET],300)
    need((new_app/'Nexus.exe').is_file(),'no program in Programs\\Nexus')
    need(not old_app.exists(),f'the old program folder is still there: {list(old_app.rglob("*"))[:10] if old_app.exists() else ""}')
    need((programs/'Nexus/Nexus.lnk').is_file() and not (programs/'Star Citizen Co-Pilot').exists(),'Start menu group')
    for link in (desktop,pinned):need(shortcut(link).lower()==str(new_app/'Nexus.exe').lower(),f'{link.name} still points to the old folder')
    need(files(old_data)==before,'the installer touched the data')

    step('renaming the data folder');run([str(new_app/'Nexus.exe')],120,env={**os.environ,'SC_COPILOT_MOVE_SMOKE':'1'})
    need(files(new_data)==before,'the data is not all in the Nexus folder')
    need(os.path.isjunction(old_data),'no junction at the old name')
    need((old_data/'whisper/base.en/model.bin').is_file(),'a saved path under the old name no longer works')

    # Installing again stays put, and uninstalling keeps the data.
    step('installing again');run([str(installer),*QUIET],300)
    need((new_app/'Nexus.exe').is_file() and not old_app.exists(),'reinstall')
    step('uninstalling');run([str(new_app/'unins000.exe'),*QUIET],300)
    need(not (new_app/'Nexus.exe').exists() and files(new_data)==before,'uninstall')
    os.rmdir(old_data);shell(f"Remove-Item '{new_data}' -Recurse -Force; Remove-Item '{desktop}','{pinned}'")
    print('Upgrade from 0.9.36: program, Start menu, shortcuts and data folder renamed to Nexus with every file kept.')


if __name__=='__main__':main()
