import sys,random,json,os; sys.path.insert(0,'.')
from pathlib import Path; from sc_copilot.core import Knowledge
cats={'missions': 10725, 'comm_links_index': 6149, 'comm_links_details': 6122, 'locations': 4080, 'blueprints_index': 3355, 'items_Paints': 2129, 'galactapedia_index': 1480, 'galactapedia_details': 1480, 'items_Char_Armor_Helmet': 1408, 'items_Char_Clothing_Torso_1': 1081, 'items_Char_Armor_Torso': 1017, 'items_Char_Armor_Legs': 1007, 'items_Char_Armor_Arms': 990, 'items_WeaponPersonal': 920, 'ships': 912, 'items_Char_Clothing_Legs': 745, 'items_Char_Clothing_Torso_0': 686, 'items_Char_Clothing_Feet': 623, 'items_FlightController': 552, 'items_WeaponGun': 530, 'npcs': 509, 'items_Turret': 505, 'items_Char_Armor_Undersuit': 443, 'items_Char_Clothing_Hat': 431, 'commodities_index': 413, 'commodities_details': 413, 'items_FuelTank': 371, 'items_WeaponDefensive': 360, 'items_WeaponAttachment': 341, 'items_Char_Armor_Backpack': 337, 'items_QuantumFuelTank': 313, 'items_Armor': 309, 'items_MissileLauncher': 296, 'items_ShieldController': 292, 'items_Char_Clothing_Hands': 263, 'items_Food': 254, 'items_PowerPlant': 252, 'items_Cooler': 231, 'items_TurretBase': 217, 'items_Shield': 201, 'items_Missile': 195, 'items_QuantumDrive': 171, 'items_Drink': 164, 'items_Radar': 132, 'items_Flair_Surface': 120, 'items_RemovableChip': 87, 'items_Module': 79, 'items_MiningModifier': 62, 'items_FPS_Consumable': 58, 'items_ExternalFuelTank': 58, 'items_Flair_Wall': 50, 'items_MobiGlas': 44, 'items_WeaponMining': 42, 'items_Flair_Floor': 40, 'items_ToolArm': 38, 'items_Char_Accessory_Eyes': 34, 'items_BombLauncher': 32, 'items_WheeledController': 29, 'items_Suit': 28, 'items_Flair_Cockpit': 26, 'creatures': 25, 'items_UtilityTurret': 24, 'items_ManneuverThruster': 24, 'items_Bottle': 24, 'items_TractorBeam': 18, 'items_SelfDestruct': 14, 'items_LifeSupportGenerator': 14, 'items_EMP': 14, 'items_SalvageModifier': 12, 'items_SalvageHead': 12, 'items_GroundVehicleMissileLauncher': 12, 'items_Gadget': 12, 'items_QuantumInterdictionGenerator': 10, 'items_JumpDrive': 10, 'items_Battery': 10, 'items_FuelIntake': 8, 'items_Grenade': 7, 'items_MainThruster': 6, 'items_Bomb': 6, 'items_WeaponMount': 4}
p=Path('tmpkb/k.sqlite');p.parent.mkdir(exist_ok=True);p.unlink(missing_ok=True);kb=Knowledge(p);R=random.Random(1)
w=['w%d'%i for i in range(8000)]
with kb.connect() as db:
  for c,n in cats.items():
    size=6000 if 'details' in c else 1900
    def rows():
      for i in range(n):
        name=f'{c} {R.choice(w)} {i}' if c!='ships' else ['Gladius','Cutlass Black','Hull A','X1'][i] if i<4 else f'Ship {i}'
        if c=='galactapedia_details' and i==5:name='Hurston'
        b={'name':name,'uuid':f'{c}-{i}','id':i,'type':'x','stats':{f'f{j}':R.random()*100 for j in range(size//60)},'description':' '.join(R.choices(w,k=size//10))}
        yield (c,name,json.dumps(b),'https://x','5.0.0.100')
    db.executemany('INSERT INTO records(category,name,body,source,version) VALUES (?,?,?,?,?)',rows())
print(os.path.getsize(p)/1e6)

import time,sqlite3,ctypes
from contextlib import contextmanager
from sc_copilot import core,ready_records as rr,stay_resident as sr
from sc_copilot.core import answer
from sc_copilot.desktop_tools import process_memory_bytes as mem
Q=['/ship X1','/lore Hurston','how fast is the Gladius','where can I buy armor','what is a Cutlass Black worth','who founded Hurston','tell me about the Gladius','refuel near Hurston']
def run(label):
    out=[]
    for q in Q:
        t=time.perf_counter()
        try:answer(q,kb,None)
        except Exception as e:print(q,type(e).__name__,e)
        out.append(time.perf_counter()-t)
    print(f'{label:28}',*(f'{x:6.2f}' for x in out),f'sum {sum(out):.2f}',flush=True)
def drop():open('/proc/sys/vm/drop_caches','w').write('3')

plain=Knowledge.connect
@contextmanager
def mapped(self):
    db=sqlite3.connect(self.path,timeout=30)
    try:
        db.execute('PRAGMA mmap_size=1073741824')
        with db:yield db
    finally:db.close()
for label,c in (('plain',plain),('mmap',mapped),('plain',plain),('mmap',mapped)):Knowledge.connect=c;run(label)
Knowledge.connect=mapped
print(rr.load(kb));run('mmap+shelf');run('mmap+shelf')
G=lambda v:round((v or 0)/2**20)
k=ctypes.WinDLL('kernel32',use_last_error=True);k.GetCurrentProcess.restype=ctypes.c_void_p
def trim():
    f=k.SetProcessWorkingSetSize;f.argtypes=[ctypes.c_void_p,ctypes.c_size_t,ctypes.c_size_t];r=f(k.GetCurrentProcess(),2**64-1,2**64-1);return r,ctypes.get_last_error()
print('used MB',G(mem()));print('trim',trim(),'MB',G(mem()));run('after trim');run('again')
u=mem();print('hold',sr.set_minimum(u),ctypes.get_last_error(),'MB',G(mem()))
k.SetProcessWorkingSetSizeEx.argtypes=[ctypes.c_void_p,ctypes.c_size_t,ctypes.c_size_t,ctypes.c_uint32]
# What the system's own trimming does: a second process that takes almost all free memory.
import subprocess
def squeeze():
    free=core.available_memory_bytes();n=max(0,free-250*2**20)
    code="import time\nb=[]\nfor i in range(%d):\n    b.append(bytearray(b'x%%d'%%i*(1024*1024//4))[:64*2**20])\ntime.sleep(4)"%(n//2**20)
    code="import time\nb=bytearray(%d)\nfor i in range(0,len(b),4096):b[i]=i&255\ntime.sleep(3)"%(free+600*2**20)
    p=subprocess.Popen([sys.executable,'-c',code]);low=10**12
    while p.poll() is None:low=min(low,mem());time.sleep(.2)
    return 'exit',p.returncode,'lowest MB',G(low),'free MB',G(core.available_memory_bytes())
print('squeeze held',squeeze());run('after, held')
print('release',sr.set_minimum(0),ctypes.get_last_error());print('squeeze free',squeeze());run('after, not held')
