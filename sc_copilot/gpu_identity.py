"""Windows DXGI adapter identity, independent of Vulkan numbering.

Uses IDXGIFactory1::EnumAdapters1 and IDXGIAdapter1::GetDesc1.
No device creation, driver modification or vendor-specific dependency.
"""
import ctypes
import os
from ctypes import wintypes


class LUID(ctypes.Structure):
    _fields_=[('LowPart',wintypes.DWORD),('HighPart',wintypes.LONG)]


class DESC(ctypes.Structure):
    _fields_=[('Description',wintypes.WCHAR*128),('VendorId',wintypes.UINT),
              ('DeviceId',wintypes.UINT),('SubSysId',wintypes.UINT),
              ('Revision',wintypes.UINT),('DedicatedVideoMemory',ctypes.c_size_t),
              ('DedicatedSystemMemory',ctypes.c_size_t),('SharedSystemMemory',ctypes.c_size_t),
              ('AdapterLuid',LUID),('Flags',wintypes.UINT)]


class GUID(ctypes.Structure):
    _fields_=[('Data1',ctypes.c_uint32),('Data2',ctypes.c_uint16),('Data3',ctypes.c_uint16),
              ('Data4',ctypes.c_ubyte*8)]


def luid(high,low):
    return f'luid_0x{high & 0xffffffff:08x}_0x{low & 0xffffffff:08x}'


def adapter_record(desc):
    return {'adapter':luid(desc.AdapterLuid.HighPart,desc.AdapterLuid.LowPart),
            'name':desc.Description,'vendor_id':int(desc.VendorId),
            'device_id':int(desc.DeviceId),'capacity_bytes':int(desc.DedicatedVideoMemory),
            'shared_capacity_bytes':int(desc.SharedSystemMemory),'software':bool(desc.Flags&2)}


def inventory():
    if os.name!='nt':return []
    factory=ctypes.c_void_p()
    def method(pointer,index,result,*args):
        table=ctypes.cast(pointer,ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        return ctypes.WINFUNCTYPE(result,ctypes.c_void_p,*args)(table[index])
    def release(pointer):
        method(pointer,2,ctypes.c_ulong)(pointer)
    try:
        import uuid
        # IID_IDXGIFactory1
        iid=GUID.from_buffer_copy(uuid.UUID('770aae78-f26f-4dba-a829-253c83d1b387').bytes_le)
        create=ctypes.WinDLL('dxgi.dll',winmode=0x800).CreateDXGIFactory1
        create.argtypes=[ctypes.POINTER(GUID),ctypes.POINTER(ctypes.c_void_p)]
        create.restype=ctypes.c_long
        if create(ctypes.byref(iid),ctypes.byref(factory))!=0 or not factory.value:return []
        rows=[]
        enum=method(factory,12,ctypes.c_long,wintypes.UINT,ctypes.POINTER(ctypes.c_void_p))
        for i in range(64):
            adapter=ctypes.c_void_p()
            code=enum(factory,i,ctypes.byref(adapter))
            if code & 0xffffffff == 0x887a0002:return rows
            if code!=0 or not adapter.value:return []
            try:
                desc=DESC()
                if method(adapter,10,ctypes.c_long,ctypes.POINTER(DESC))(adapter,ctypes.byref(desc))!=0:return []
                rows.append(adapter_record(desc))
            finally:release(adapter)
        return []
    except (OSError,AttributeError,ValueError,TypeError):return []
    finally:
        if factory.value:release(factory)


def correlate(identities,counters):
    """Join only exact LUIDs. Missing counters remain unknown."""
    index={r['adapter']:r for r in counters}
    rows=[]
    for gpu in identities:
        counter=index.get(gpu['adapter'],{})
        rows.append({**gpu,'dedicated_used_bytes':counter.get('dedicated_used_bytes'),
                     'busiest_engine_percent':counter.get('busiest_engine_percent')})
    return rows


def report():
    from .wddm import sample
    return {'adapters':correlate(inventory(),sample()),
            'scope':'DXGI identity/capacity and WDDM usage matched by LUID; Vulkan index and Ollama affinity remain separate.'}
