"""CI only (Windows): the update as Nexus starts it itself, with the real installer and the real Nexus.exe.

1. While Nexus still runs, the installer waits, then replaces the program, keeps the data and opens Nexus again.
2. When Nexus does not end, the installer gives up and changes nothing.
"""
import hashlib
import os
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from sc_copilot import self_update


def need(ok,text):
    if not ok:raise SystemExit('Self-update check failed: '+text)


def running(exe):
    """Process ids of this exact Nexus.exe."""
    script=f"Get-Process Nexus -ErrorAction SilentlyContinue | Where-Object Path -eq '{exe}' | ForEach-Object Id"
    return subprocess.run(['pwsh','-NoProfile','-Command',script],capture_output=True,text=True,timeout=60).stdout.split()


def update(data,found,target):
    """Start the update the way Nexus does, and return the installer's process."""
    started=[]
    problem=self_update.start(data,found,target,popen=lambda *a,**k:started.append(subprocess.Popen(*a,**k)))
    need(not problem and started,problem);return started[0]


def main():
    if os.environ.get('GITHUB_ACTIONS')!='true' or os.name!='nt':raise SystemExit('Only for the disposable Windows CI runner.')
    installers=list((ROOT/'dist/installer').glob('Nexus-Setup-*.exe'));need(len(installers)==1,'expected one installer')
    built=installers[0];raw=built.read_bytes();version=self_update.VERSION
    found=self_update.Offer(version,len(raw),hashlib.sha256(raw).hexdigest())
    self_update.VERSION='0.0.1'      # this build stands in for the newer one
    work=Path(tempfile.gettempdir())/f'nexus update {uuid.uuid4().hex}';target=work/'program files';data=work/'data'
    home=self_update.folder(data);home.mkdir(parents=True);(home/found.name).write_bytes(raw);(data/'desktop-settings.json').write_text('{"synthetic":1}')
    exe=target/'Nexus.exe';old=target/'licenses'/'NEXUS-LICENSE.txt';os.environ['SC_COPILOT_SMOKE']='1'
    subprocess.run([str(built),'/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART',f'/DIR={target}'],check=True,timeout=300)
    try:
        need(exe.is_file(),'first installation');old.write_text('old version')

        # A smoke-test Nexus ends by itself after a second or two, so it is held open until the installer is seen waiting for it.
        hold=work/'hold';hold.write_text('');os.environ['SC_COPILOT_SMOKE_HOLD']=str(hold)
        nexus=subprocess.Popen([str(exe)]);time.sleep(1);need(nexus.poll() is None,'Nexus should still be running')
        setup=update(data,found,target);time.sleep(10)
        need(nexus.poll() is None,f'the held Nexus ended on its own (exit code {nexus.poll()})');need(setup.poll() is None and old.read_text()=='old version','the installer did not wait for Nexus')
        hold.unlink();del os.environ['SC_COPILOT_SMOKE_HOLD']
        need(nexus.wait(90)==0,'Nexus was not left to end by itself');again=False;deadline=time.time()+300
        while time.time()<deadline and not again:
            again=bool(running(exe))
            if not again and setup.poll() is not None:time.sleep(1);again=bool(running(exe));break
        code=setup.wait(300);need(code==0,f'installer exit code {code}');need(again,'Nexus was not opened again')
        need(old.read_text()!='old version','the program was not replaced')
        need((data/'desktop-settings.json').read_text()=='{"synthetic":1}','the data folder changed')
        need(self_update.outcome(data,version)==(True,version),'the new version would not know about the update')
        for _ in range(90):
            if not running(exe):break
            time.sleep(1)
        print('Update while Nexus was closing: waited, replaced, data kept, Nexus opened again.')

        old.write_text('old version')
        with exe.open('rb'):      # an open file handle stands in for a Nexus that does not end
            code=update(data,found,target).wait(300)
        need(code!=0 and old.read_text()=='old version',f'an update that could not go on changed files (exit code {code})')
        need(self_update.outcome(data,'0.0.1')==(False,version),'the old version would not know that the update failed')
        print(f'Update while Nexus did not end: gave up with exit code {code}, nothing replaced.')
    finally:
        remove=target/'unins000.exe'
        if remove.is_file():subprocess.run([str(remove),'/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART'],timeout=300)


if __name__=='__main__':main()
