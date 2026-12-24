"""CI only (Windows): upgrade a real published install (folders still called SC-CoPilot) with the new installer.

The program, Start menu group and pinned and desktop shortcuts move to Nexus; the installed Nexus.exe then renames the data folder, keeping
every file, and full paths saved under the old name still work.
"""
import os
import subprocess
import sys
import urllib.request
import hashlib
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
OLD_URL='https://github.com/Aggressivepillow/Nexus/releases/download/v0.9.36/Nexus-Setup-0.9.36.exe'
QUIET=['/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART']


def need(ok,text):
    if not ok:raise SystemExit('Rename check failed: '+text)


def shell(script):
    done=subprocess.run(['pwsh','-NoProfile','-Command',script],capture_output=True,text=True,timeout=120)
    need(done.returncode==0,done.stderr);return done.stdout.strip()


def shortcut(path,target=None):
    start=f"$l=(New-Object -ComObject WScript.Shell).CreateShortcut('{path}');"
    if target:shell(start+f"$l.TargetPath='{target}';$l.Save()")
    else:return shell(start+'$l.TargetPath')


def files(folder):
    return {str(p.relative_to(folder)):hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.rglob('*') if p.is_file()}


def main():
    if os.environ.get('GITHUB_ACTIONS')!='true' or os.name!='nt':raise SystemExit('Only for the disposable Windows CI runner.')
    local=Path(os.environ['LOCALAPPDATA']);programs=Path(os.environ['APPDATA'])/'Microsoft/Windows/Start Menu/Programs'
    old_app=local/'Programs/SC-CoPilot';new_app=local/'Programs/Nexus';old_data=local/'SC-CoPilot';new_data=local/'Nexus'
    installers=list((ROOT/'dist/installer').glob('Nexus-Setup-*.exe'));need(len(installers)==1,'expected one installer')
    shell(f"foreach($p in '{old_app}','{new_app}','{old_data}','{new_data}'){{if(Test-Path $p){{Remove-Item $p -Recurse -Force}}}}")
    published=Path(os.environ['RUNNER_TEMP'])/'Nexus-Setup-0.9.36.exe';urllib.request.urlretrieve(OLD_URL,published)
    subprocess.run([str(published),*QUIET],check=True,timeout=300)
    need((old_app/'Nexus.exe').is_file() and (programs/'Star Citizen Co-Pilot/Nexus.lnk').is_file(),'the published version did not install as expected')

    (old_data/'whisper/base.en').mkdir(parents=True,exist_ok=True)
    (old_data/'knowledge.sqlite').write_bytes(os.urandom(5_000_000));(old_data/'desktop-settings.json').write_text('{"synthetic":1}')
    (old_data/'whisper/base.en/model.bin').write_bytes(os.urandom(1_000_000))
    before=files(old_data)
    desktop=Path(shell("[Environment]::GetFolderPath('Desktop')"))/'My Nexus.lnk'
    pinned=Path(os.environ['APPDATA'])/'Microsoft/Internet Explorer/Quick Launch/User Pinned/TaskBar/Nexus.lnk';pinned.parent.mkdir(parents=True,exist_ok=True)
    for link in (desktop,pinned):shortcut(link,old_app/'Nexus.exe')

    subprocess.run([str(installers[0]),*QUIET],check=True,timeout=300)
    need((new_app/'Nexus.exe').is_file(),'no program in Programs\\Nexus')
    need(not old_app.exists(),f'the old program folder is still there: {list(old_app.rglob("*"))[:10] if old_app.exists() else ""}')
    need((programs/'Nexus/Nexus.lnk').is_file() and not (programs/'Star Citizen Co-Pilot').exists(),'Start menu group')
    for link in (desktop,pinned):need(shortcut(link).lower()==str(new_app/'Nexus.exe').lower(),f'{link.name} still points to the old folder')
    need(files(old_data)==before,'the installer touched the data')

    subprocess.run([str(new_app/'Nexus.exe')],env={**os.environ,'SC_COPILOT_MOVE_SMOKE':'1'},check=True,timeout=120)
    need(files(new_data)==before,'the data is not all in the Nexus folder')
    need(os.path.isjunction(old_data),'no junction at the old name')
    need((old_data/'whisper/base.en/model.bin').is_file(),'a saved path under the old name no longer works')

    # Installing again stays put, and uninstalling keeps the data.
    subprocess.run([str(installers[0]),*QUIET],check=True,timeout=300)
    need((new_app/'Nexus.exe').is_file() and not old_app.exists(),'reinstall')
    subprocess.run([str(new_app/'unins000.exe'),*QUIET],check=True,timeout=300)
    need(not (new_app/'Nexus.exe').exists() and files(new_data)==before,'uninstall')
    os.rmdir(old_data);shell(f"Remove-Item '{new_data}' -Recurse -Force; Remove-Item '{desktop}','{pinned}'")
    print('Upgrade from 0.9.36: program, Start menu, shortcuts and data folder renamed to Nexus with every file kept.')


if __name__=='__main__':main()
