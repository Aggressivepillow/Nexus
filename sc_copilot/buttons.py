"""Flight stick, throttle, gamepad and mouse buttons for "talk to Nexus" and "stop talking" (owner request 2026-12-22).

Read-only. Windows Raw Input hands a copy of each stick report to Nexus while another program has focus, so Star Citizen still
gets every press and no button is ever blocked, changed or sent. Only the buttons the player chose are acted on; nothing about
the others is kept or logged. Mouse buttons are limited to the middle and the two side buttons, checked one by one with
GetAsyncKeyState, because following every mouse movement in the background would cost time during play.

Tracker holds the rules and needs no Windows; Reader is the Windows part, one thread that runs only while a button is chosen or
being chosen. A hat switch counts only when the stick reports it as buttons.
"""
import ctypes
import hashlib
import re
import sys
import threading
import time
from dataclasses import dataclass

MOUSE={3:'middle button',4:'side button 1 (back)',5:'side button 2 (forward)'}
MOUSE_KEYS={3:0x04,4:0x05,5:0x06}     # VK_MBUTTON, VK_XBUTTON1, VK_XBUTTON2
MAX_BUTTON=256
MAX_DEVICES=32
MAX_REFUSED=256
SETTLE=0.3       # a button already on when a stick first reports is a switch left on, not a press
SAVED=re.compile(r'stick:([0-9A-F]{4}):([0-9A-F]{4}):([0-9a-f]{8}):(\d{1,3}):([^\x00-\x1f\x7f]{0,80})')


@dataclass(frozen=True)
class Device:
    vid:str
    pid:str
    unit:str         # short hash of the Windows device path: tells two identical sticks apart without saving the path
    name:str=''


@dataclass(frozen=True)
class Button:
    kind:str         # 'mouse' or 'stick'
    number:int
    device:Device|None=None

    def save(self):
        d=self.device
        return f'mouse:{self.number}' if self.kind=='mouse' else f'stick:{d.vid}:{d.pid}:{d.unit}:{self.number}:{d.name}'

    def label(self):
        if self.kind=='mouse':return 'Mouse '+MOUSE[self.number]
        from .sticks import VENDORS
        d=self.device
        return f'{d.name or (VENDORS.get(d.vid,"USB")+" flight stick")}, button {self.number}'

    def same(self,other):
        return other is not None and self.save()==other.save()


def clean_name(text):
    return re.sub(r'\s+',' ',re.sub(r'[\x00-\x1f\x7f]',' ',text if isinstance(text,str) else '')).strip()[:80]


def parse(text):
    """A saved choice back into a Button, or None for "off" and for anything Nexus did not write."""
    text=text if isinstance(text,str) else ''
    if text in ('mouse:3','mouse:4','mouse:5'):return Button('mouse',int(text[-1]))
    m=SAVED.fullmatch(text)
    if not m or not 1<=int(m.group(4))<=MAX_BUTTON:return None
    return Button('stick',int(m.group(4)),Device(m.group(1),m.group(2),m.group(3),clean_name(m.group(5))))


class Tracker:
    """Turns the set of buttons that are down into "talk went down" and "talk came up". Safe to use from two threads."""
    def __init__(self,emit,captured=None,changed=None,clock=time.monotonic):
        self.emit=emit;self.captured=captured or (lambda button:None);self.changed=changed or (lambda:None);self.clock=clock
        self.lock=threading.RLock()
        self.chosen={};self.devices={};self.seen={};self.down={};self.mouse_down=frozenset()
        self.active=set();self.muted=set();self.capturing=False;self.baseline={}

    def choose(self,chosen):
        """chosen: {'talk': Button or None, ...}. A button that is held right now counts from its next press."""
        with self.lock:
            old=self.chosen;self.chosen={name:b for name,b in chosen.items() if b is not None}
            lost=[n for n in sorted(self.active) if n not in self.chosen or not self.chosen[n].same(old.get(n))]
            self.active.difference_update(lost)
            self.muted={n for n,b in self.chosen.items() if n not in self.active and self._is_down(b)}
            self._forget()
        for name in lost:self.emit(name,False)

    def idle(self):
        with self.lock:return not self.chosen and not self.capturing

    def capture(self,on=True):
        with self.lock:
            self.capturing=on;self.baseline={'mouse':self.mouse_down} if on else {}
            if not on:self._forget()

    def attach(self,handle,device):
        with self.lock:
            if handle not in self.devices and len(self.devices)<MAX_DEVICES:self.devices[handle]=device;self.seen[handle]=self.clock()
        self.changed()

    def detach(self,handle):
        with self.lock:
            self.devices.pop(handle,None);self.seen.pop(handle,None)
            for table in (self.down,self.baseline):
                for key in [k for k in table if k[0]==handle]:del table[key]
        self._update();self.changed()

    def detach_all(self):
        for handle in list(self.devices):self.detach(handle)
        self.mouse(())

    def handle_for(self,button):
        """The connected stick a choice belongs to: the same unit, else the only one of that model and name (another USB port)."""
        d=button.device
        exact=[h for h,x in self.devices.items() if (x.vid,x.pid,x.unit)==(d.vid,d.pid,d.unit)]
        alike=[h for h,x in self.devices.items() if (x.vid,x.pid,x.name)==(d.vid,d.pid,d.name)]
        return exact[0] if exact else alike[0] if len(alike)==1 else None

    def connected(self,button):
        with self.lock:return button.kind=='mouse' or self.handle_for(button) is not None

    def wants(self,handle):
        with self.lock:
            return handle in self.devices and (self.capturing or any(b.kind=='stick' and self.handle_for(b)==handle for b in self.chosen.values()))

    def wants_mouse(self):
        with self.lock:return self.capturing or any(b.kind=='mouse' for b in self.chosen.values())

    def _forget(self):
        for key in [k for k in self.down if not self.wants(k[0])]:del self.down[key]

    def _is_down(self,button):
        if button.kind=='mouse':return button.number in self.mouse_down
        handle=self.handle_for(button)
        return any(key[0]==handle and button.number in now for key,now in self.down.items())

    def report(self,handle,report_id,buttons):
        """One stick report. Sticks with several report ids send part of their buttons in each, so they are kept apart."""
        now=frozenset(b for b in buttons if 1<=b<=MAX_BUTTON);key=(handle,report_id);found=None
        with self.lock:
            if handle not in self.devices:return
            first=key not in self.down;self.down[key]=now
            if self.capturing:found=self._moved(key,now,lambda n:Button('stick',n,self.devices[handle]))
            if first and self.clock()-self.seen[handle]<SETTLE:
                self.muted|={n for n,b in self.chosen.items() if b.kind=='stick' and self.handle_for(b)==handle and b.number in now}
        self._finish(found)

    def mouse(self,buttons):
        found=None
        with self.lock:
            self.mouse_down=frozenset(buttons)&frozenset(MOUSE)
            if self.capturing:found=self._moved('mouse',self.mouse_down,lambda n:Button('mouse',n))
        self._finish(found)

    def _moved(self,key,now,make):
        # Throttles report switches left on as held buttons, so the choice is the first button that changes, not one that is on.
        before=self.baseline.setdefault(key,now);moved=before^now
        if len(moved)!=1:self.baseline[key]=now;return None
        # The press that makes the choice must not also talk or silence.
        self.capturing=False;self.baseline={};self.muted|={n for n,b in self.chosen.items() if self._is_down(b)}
        return make(next(iter(moved)))

    def _finish(self,found):
        if found is not None:self.captured(found)
        self._update()

    def _update(self):
        events=[]
        with self.lock:
            for name,button in self.chosen.items():
                now=self._is_down(button)
                if not now:
                    self.muted.discard(name)
                    if name in self.active:self.active.discard(name);events.append((name,False))
                elif name not in self.active and name not in self.muted and not self.capturing:self.active.add(name);events.append((name,True))
        for name,down in events:self.emit(name,down)


# --- Windows Raw Input -------------------------------------------------------------------------------------------------
WM_QUIT,WM_DEVICE_CHANGE,WM_INPUT,WM_TIMER=0x0012,0x00FE,0x00FF,0x0113
RID_INPUT,PREPARSED,DEVICE_NAME,DEVICE_INFO=0x10000003,0x20000005,0x20000007,0x2000000B
INPUTSINK,DEVNOTIFY,REMOVE=0x100,0x2000,0x1
CONTROLS=(4,5,8)                      # generic desktop usages: joystick, gamepad, multi-axis controller
HID_TYPE,BUTTON_PAGE,HIDP_SUCCESS=2,9,0x00110000
FAILED=0xFFFFFFFF
MAX_REPORT=64*1024
MOUSE_MS=15
H,D,U16,I=ctypes.c_void_p,ctypes.c_uint32,ctypes.c_ushort,ctypes.c_int
P=ctypes.POINTER


class RawDevice(ctypes.Structure):_fields_=[('page',U16),('usage',U16),('flags',D),('target',H)]
class ListedDevice(ctypes.Structure):_fields_=[('handle',H),('type',D)]
class Header(ctypes.Structure):_fields_=[('type',D),('size',D),('device',H),('wparam',H)]
class HidInfo(ctypes.Structure):_fields_=[('size',D),('type',D),('vid',D),('pid',D),('version',D),('page',U16),('usage',U16),('spare',D*2)]
class Message(ctypes.Structure):
    _fields_=[('hwnd',H),('message',ctypes.c_uint),('wparam',H),('lparam',H),('time',D),('x',ctypes.c_long),('y',ctypes.c_long),('private',D)]


def _windows():
    """Own library handles, so the argument types set here never affect other modules using ctypes.windll."""
    load=lambda name:ctypes.WinDLL(name,use_last_error=True,winmode=0x800)   # System32 only
    user,kernel,hid=load('user32.dll'),load('kernel32.dll'),load('hid.dll')
    def sign(call,result,*args):call.restype=result;call.argtypes=list(args)
    sign(user.CreateWindowExW,H,D,ctypes.c_wchar_p,ctypes.c_wchar_p,D,I,I,I,I,H,H,H,H)
    sign(user.DestroyWindow,I,H);sign(user.GetMessageW,I,P(Message),H,ctypes.c_uint,ctypes.c_uint);sign(user.DispatchMessageW,H,P(Message))
    sign(user.PostThreadMessageW,I,D,ctypes.c_uint,H,H);sign(user.SetTimer,H,H,H,ctypes.c_uint,H);sign(user.KillTimer,I,H,H)
    sign(user.GetAsyncKeyState,ctypes.c_short,I)
    sign(user.RegisterRawInputDevices,I,P(RawDevice),ctypes.c_uint,ctypes.c_uint)
    sign(user.GetRawInputDeviceList,D,P(ListedDevice),P(D),ctypes.c_uint)
    sign(user.GetRawInputDeviceInfoW,D,H,ctypes.c_uint,H,P(D));sign(user.GetRawInputData,D,H,ctypes.c_uint,H,P(D),ctypes.c_uint)
    sign(kernel.GetCurrentThreadId,D);sign(kernel.CreateFileW,H,ctypes.c_wchar_p,D,D,H,D,D,H);sign(kernel.CloseHandle,I,H)
    sign(hid.HidD_GetProductString,ctypes.c_ubyte,H,H,ctypes.c_ulong)
    sign(hid.HidP_GetUsages,D,I,U16,U16,P(U16),P(ctypes.c_ulong),H,H,ctypes.c_ulong)
    return user,kernel,hid


class Reader:
    """The background thread. start() and stop() may be called again and again; failed(reason) reports that it could not run."""
    def __init__(self,tracker,failed=None):
        self.tracker=tracker;self.failed=failed or (lambda reason:None)
        self.thread=None;self.thread_id=0;self.ready=threading.Event()

    def running(self):return self.thread is not None and self.thread.is_alive()

    def start(self):
        if self.running():return True
        if sys.platform!='win32':self.failed('Stick and mouse buttons need Windows.');return False
        self.ready.clear();self.thread=threading.Thread(target=self._run,name='nexus-buttons',daemon=True);self.thread.start()
        return True

    def stop(self):
        thread,self.thread=self.thread,None
        if thread is None or not thread.is_alive():return
        if self.ready.wait(3) and self.thread_id:self.user.PostThreadMessageW(self.thread_id,WM_QUIT,None,None)
        if thread is not threading.current_thread():thread.join(3)

    def _run(self):
        window=None;registered=False;self.thread_id=0;self.preparsed={};self.refused=set()
        try:
            self.user,self.kernel,self.hid=_windows()
            # A message-only window: never shown, never focused. WM_INPUT is posted to it, so the loop below sees every report.
            window=self.user.CreateWindowExW(0,'STATIC','Nexus buttons',0,0,0,0,0,H(-3),None,None,None)
            if not window:raise OSError('window')
            self._register(INPUTSINK|DEVNOTIFY,window);registered=True
            for handle in self._list():self._attach(handle)
            if not self.user.SetTimer(window,1,MOUSE_MS,None):raise OSError('timer')
            self.thread_id=self.kernel.GetCurrentThreadId();self.ready.set()
            message=Message()
            while self.user.GetMessageW(ctypes.byref(message),None,0,0)>0:
                if message.message==WM_INPUT:self._input(message.lparam)
                elif message.message==WM_TIMER:
                    if self.tracker.wants_mouse():self.tracker.mouse(n for n,key in MOUSE_KEYS.items() if self.user.GetAsyncKeyState(key)&0x8000)
                    continue
                elif message.message==WM_DEVICE_CHANGE:
                    self.refused.discard(message.lparam)
                    if message.wparam==1:self._attach(message.lparam)
                    else:self.preparsed.pop(message.lparam,None);self.tracker.detach(message.lparam)
                self.user.DispatchMessageW(ctypes.byref(message))   # lets Windows free the report
        except Exception as exc:self.failed('Nexus could not read stick and mouse buttons ('+type(exc).__name__+').')
        finally:
            self.thread_id=0;self.ready.set()
            try:
                if registered:self._register(REMOVE,None)
                if window:self.user.KillTimer(window,1);self.user.DestroyWindow(window)
            except OSError:pass
            self.tracker.detach_all()   # a button held at this moment is let go

    def _register(self,flags,window):
        rows=(RawDevice*len(CONTROLS))(*[RawDevice(1,usage,flags,window) for usage in CONTROLS])
        if not self.user.RegisterRawInputDevices(rows,len(CONTROLS),ctypes.sizeof(RawDevice)):raise OSError('register')

    def _list(self):
        count=D(0);size=ctypes.sizeof(ListedDevice)
        self.user.GetRawInputDeviceList(None,ctypes.byref(count),size)
        rows=(ListedDevice*(min(count.value,512)+8))();count=D(len(rows))
        got=self.user.GetRawInputDeviceList(rows,ctypes.byref(count),size)
        return [] if got==FAILED else [row.handle for row in rows[:got] if row.type==HID_TYPE]

    def _info(self,handle,what,char=1):
        size=D(0);self.user.GetRawInputDeviceInfoW(handle,what,None,ctypes.byref(size))
        if not 0<size.value<=MAX_REPORT:return None
        data=ctypes.create_string_buffer(size.value*char)
        return None if self.user.GetRawInputDeviceInfoW(handle,what,data,ctypes.byref(size)) in (0,FAILED) else data

    def _attach(self,handle):
        if not handle or handle in self.preparsed:return
        info=HidInfo(size=ctypes.sizeof(HidInfo));size=D(ctypes.sizeof(HidInfo))
        if self.user.GetRawInputDeviceInfoW(handle,DEVICE_INFO,ctypes.byref(info),ctypes.byref(size)) in (0,FAILED):return
        if info.type!=HID_TYPE or info.page!=1 or info.usage not in CONTROLS:return
        path=self._info(handle,DEVICE_NAME,2);parsed=self._info(handle,PREPARSED)
        if path is None or parsed is None:return
        path=path.raw.decode('utf-16-le','replace').split('\0')[0]
        self.preparsed[handle]=parsed
        self.tracker.attach(handle,Device(f'{info.vid&0xFFFF:04X}',f'{info.pid&0xFFFF:04X}',
            hashlib.sha256(path.casefold().encode()).hexdigest()[:8],self._product(path)))

    def _product(self,path):
        handle=self.kernel.CreateFileW(path,0,3,None,3,0,None)   # no read or write access, shared with everyone
        if handle in (None,H(-1).value):return ''
        try:
            text=ctypes.create_unicode_buffer(127)
            return clean_name(text.value) if self.hid.HidD_GetProductString(handle,text,ctypes.sizeof(text)) else ''
        finally:self.kernel.CloseHandle(handle)

    def _input(self,raw):
        head=ctypes.sizeof(Header);size=D(0)
        self.user.GetRawInputData(raw,RID_INPUT,None,ctypes.byref(size),head)
        if not head+8<size.value<=MAX_REPORT:return
        data=ctypes.create_string_buffer(size.value)
        if self.user.GetRawInputData(raw,RID_INPUT,data,ctypes.byref(size),head)==FAILED:return
        handle=Header.from_buffer(data).device
        if handle not in self.preparsed:
            # Plugged in, or woken up, without the notice about it reaching this thread. Tried once per device.
            if handle in self.refused:return
            self._attach(handle)
            if handle not in self.preparsed:
                if len(self.refused)<MAX_REFUSED:self.refused.add(handle)
                return
        if not self.tracker.wants(handle):return
        for report in split_reports(data.raw[head:]):
            pressed=self._pressed(self.preparsed[handle],report)
            if pressed is not None:self.tracker.report(handle,report[0],pressed)

    def _pressed(self,parsed,report):
        """Button numbers that are down, or None when this report carries no buttons."""
        usages=(U16*MAX_BUTTON)();count=ctypes.c_ulong(MAX_BUTTON);body=ctypes.create_string_buffer(report,len(report))
        status=self.hid.HidP_GetUsages(0,BUTTON_PAGE,0,usages,ctypes.byref(count),parsed,body,len(report))
        return usages[:count.value] if status==HIDP_SUCCESS else None


def split_reports(body):
    """RAWHID: report size, report count, then the reports."""
    size,count=int.from_bytes(body[:4],'little'),int.from_bytes(body[4:8],'little')
    if not size or count>1024 or 8+size*count>len(body):return []
    return [body[8+i*size:8+(i+1)*size] for i in range(count)]
