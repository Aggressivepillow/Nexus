"""Optional single countermeasure key per explicit spoken request on Windows. No holds, macros or game reads."""
import ctypes
import json
import os
import re
from pathlib import Path

from . import safe_store
from .game_actions import Gate
from .official_telemetry import Action

LABELS={'noise':'Chaff / noise','decoy':'Flare / decoy','either':'Current selection'}
KEYS={**{c:ord(c) for c in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'},**{f'F{i}':111+i for i in range(1,13)}}
WORDS={'noise':r'chaff|noise','decoy':r'flares?|decoys?','either':r'counter ?measures?'}
FILE='countermeasure-keys.json'


def request(text):
    """Only whole, literal voice commands. Never infer a key from an uncertain name or quantity."""
    if not isinstance(text,str) or len(text)>96 or not text.isprintable():return None
    phrase=re.sub(r'^(?:(?:hey |ok |okay )?nexus[, ]+)?(?:please )?','',' '.join(text.lower().rstrip(' .!').split()))
    if phrase=='countermeasure fire':return 'launch','either'
    for kind,words in WORDS.items():
        if re.fullmatch(r'(?:switch to|select) (?:'+words+r')',phrase):return 'select',kind
        if re.fullmatch(r'(?:release|deploy|fire|launch|drop) (?:(?:a|the) )?(?:'+words+r')(?: please)?',phrase):return 'launch',kind
    return None


def valid(mapping):
    return (isinstance(mapping,dict) and bool(mapping) and all(k in LABELS and isinstance(v,str) and v in KEYS for k,v in mapping.items())
            and len(set(mapping.values()))==len(mapping))


def foreground(user,kernel):
    """Return a game HWND only while the foreground process is StarCitizen.exe."""
    window=user.GetForegroundWindow()
    pid=ctypes.c_uint32()
    if not window or not user.GetWindowThreadProcessId(window,ctypes.byref(pid)) or not pid.value:return None
    handle=kernel.OpenProcess(0x1000,False,pid.value)   # query limited information
    if not handle:return None
    try:
        buf=ctypes.create_unicode_buffer(1024);size=ctypes.c_uint32(len(buf))
        if kernel.QueryFullProcessImageNameW(handle,0,buf,ctypes.byref(size)) and Path(buf.value).name.casefold()=='starcitizen.exe':
            return window
    finally:kernel.CloseHandle(handle)
    return None


class KeyEvent(ctypes.Structure):
    _fields_=[('vk',ctypes.c_uint16),('scan',ctypes.c_uint16),('flags',ctypes.c_uint32),('time',ctypes.c_uint32),('extra',ctypes.c_size_t)]


class Payload(ctypes.Union):
    # INPUT's largest member is MOUSEINPUT, 32 bytes on Win64 and 24 on Win32.
    _fields_=[('key',KeyEvent),('space',ctypes.c_byte*(32 if ctypes.sizeof(ctypes.c_void_p)==8 else 24))]


class Input(ctypes.Structure):
    _fields_=[('type',ctypes.c_uint32),('data',Payload)]


def tap(user,kernel,vk):
    window=foreground(user,kernel)
    if not window:return 'Bring Star Citizen to the foreground. Nothing sent.'
    if any(user.GetAsyncKeyState(k)&0x8000 for k in (vk,16,17,18,91,92)):return 'Release the key and modifiers first. Nothing sent.'
    scan=user.MapVirtualKeyW(vk,0)
    if not scan or scan>255:return 'No scan code for that key. Nothing sent.'
    events=(Input*2)(Input(1,Payload(key=KeyEvent(0,scan,8))),Input(1,Payload(key=KeyEvent(0,scan,10))))
    if user.GetForegroundWindow()!=window:return 'Focus changed. Nothing sent.'
    sent=user.SendInput(2,events,ctypes.sizeof(Input))
    if sent==1:user.SendInput(1,ctypes.byref(events[1]),ctypes.sizeof(Input))   # release only
    return '' if sent==2 else 'Windows did not accept a complete key press.'


def send(key):
    if os.name!='nt' or key not in KEYS:return 'No supported Windows key. Nothing sent.'
    user=ctypes.WinDLL('user32');kernel=ctypes.WinDLL('kernel32')
    ptr=ctypes.c_void_p
    user.GetForegroundWindow.restype=kernel.OpenProcess.restype=ptr
    user.GetWindowThreadProcessId.argtypes=[ptr,ptr]
    user.GetAsyncKeyState.restype=ctypes.c_short
    kernel.QueryFullProcessImageNameW.argtypes=[ptr,ctypes.c_uint32,ptr,ptr]
    kernel.CloseHandle.argtypes=[ptr]
    return tap(user,kernel,KEYS[key])


class Controls:
    def __init__(self):
        self.keys={};self.selected='either';self.gate=Gate()

    def handle(self,owner,text,origin,uncertain):
        if not self.keys or not (parsed:=request(text)):return None
        if uncertain or origin not in ('wake','hotkey') or owner.closing or not owner.background_authorized(origin):
            return 'No clear direct command. Nothing sent.'
        if owner.action_confirm.currentData() not in ('never','risky'):return 'Keyboard control is off while confirmation is required.'
        if denied:=owner.crew.denied('actions'):return denied
        verb,kind=parsed
        if verb=='select':
            if kind!='either' and kind not in self.keys:return 'No key mapped for that countermeasure.'
            self.selected=kind
            return f'Nexus selection set to {LABELS[kind].lower()}. No key sent.'
        if kind=='either':kind=self.selected
        if kind not in self.keys:return 'No key mapped for that countermeasure. Nothing sent.'
        if owner.action_worker is not None or owner.action_gate.pending is not None:return 'Another action is pending. Nothing sent.'
        _,frame,fresh=owner.live_state.snapshot()
        if owner.live_stop is None or owner.live_stop.is_set() or not fresh or not frame.get('ship_class'):
            return 'No fresh vehicle telemetry. Nothing sent.'
        try:
            self.gate.propose(Action('countermeasure_'+kind,'key',False),origin='voice')
            self.gate.confirm()
            error=send(self.keys[kind])
        except (ValueError,PermissionError,LookupError,TimeoutError) as exc:return str(exc)
        except OSError:return 'Windows keyboard input unavailable.'
        return error or f'Sent one key for {LABELS[kind].lower()}.'

    def configure(self,owner,data):
        from PySide6.QtWidgets import QCheckBox,QComboBox,QDialog,QDialogButtonBox,QFormLayout,QLabel,QMessageBox
        path=Path(data)/FILE
        try:saved=safe_store.read(path,limit=2048)
        except OSError:saved={}
        box=QDialog(owner);box.setWindowTitle('Countermeasure keys')
        form=QFormLayout(box);note=QLabel('Choose your in-game countermeasure keys only. One press per clear voice request. '
              'Requires fresh ship telemetry and Star Citizen in front. Close chat and menus first. '
              'Nexus cannot verify game bindings, burst size or launch. Never assign destructive controls. '
              'Check RSI rules before use. No macros, holds or automatic repeats.')
        note.setWordWrap(True);note.setMinimumWidth(390);form.addRow(note)
        fields={}
        for kind,label in LABELS.items():
            field=QComboBox();field.addItem('Unassigned','')
            for key in KEYS:field.addItem(key,key)
            if valid(saved):field.setCurrentIndex(max(0,field.findData(saved.get(kind,''))))
            fields[kind]=field;form.addRow(label,field)
        enable=QCheckBox('Enable for this session');enable.setChecked(bool(self.keys));form.addRow(enable)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(box.accept);buttons.rejected.connect(box.reject);form.addRow(buttons)
        if not box.exec():return
        self.keys={};self.selected='either'
        mapping={k:f.currentData() for k,f in fields.items() if f.currentData()}
        if (mapping or enable.isChecked()) and not valid(mapping):
            QMessageBox.warning(owner,'Keyboard off','Choose at least one key and use a different key for each control.');return
        try:safe_store.write(path,json.dumps(mapping),limit=2048)
        except OSError:
            QMessageBox.warning(owner,'Keyboard off','The key choices could not be saved.');return
        if enable.isChecked():self.keys=mapping
        owner.output.appendPlainText('Countermeasure keys enabled for this session.' if self.keys else 'Countermeasure keys off.')
