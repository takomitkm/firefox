"""Symbolize native addresses in a Firefox profile using dbghelp.dll + downloaded xul.pdb.
Pure stdlib (ctypes). Reads profile, builds addr->func map for xul.dll, resolves frames.
"""
import ctypes, ctypes.wintypes as wt, json, os, sys

class SYMBOL_INFO(ctypes.Structure):
    _pack_ = 8
    _fields_ = [("SizeOfStruct", wt.ULONG), ("TypeIndex", wt.ULONG),
                ("Reserved", ctypes.c_uint64*2), ("Index", wt.ULONG),
                ("Size", wt.ULONG), ("Address", ctypes.c_uint64),
                ("Segment", wt.ULONG), ("Flags", wt.ULONG),
                ("Value", ctypes.c_uint64), ("NameLen", wt.ULONG),
                ("MaxNameLen", wt.ULONG), ("Name", ctypes.c_char*1)]

def load_symbols(dll_path, pdb_path, base_addr):
    h=ctypes.WinDLL('dbghelp.dll')
    h.SymInitialize.argtypes=[wt.HANDLE, wt.LPCWSTR, wt.BOOL]
    h.SymInitialize.restype=wt.BOOL
    h.SymSetOptions.argtypes=[wt.ULONG]; h.SymSetOptions.restype=wt.ULONG
    h.SymLoadModuleExW.argtypes=[wt.HANDLE, wt.HANDLE, wt.LPCWSTR, wt.LPCWSTR,
                                  wt.DWORD, wt.DWORD, ctypes.c_void_p, wt.DWORD]
    h.SymLoadModuleExW.restype=ctypes.c_uint64
    h.SymFromAddrW.argtypes=[wt.HANDLE, ctypes.c_uint64, ctypes.POINTER(ctypes.c_uint64), ctypes.POINTER(SYMBOL_INFO)]
    h.SymFromAddrW.restype=wt.BOOL
    if not h.SymInitialize(None, None, False):
        print('SymInitialize failed', ctypes.get_last_error()); return None
    h.SymSetOptions(0x00000020 | 0x00000002 | 0x00000400)  # UNDNAME|LINE_DETAILS|INCLUDE_SYMSRV
    # load with explicit PDB path (SymLoadModuleExW uses ImageName to find PDB; override with pdb path as Obj)
    base=h.SymLoadModuleExW(None, None, dll_path, pdb_path, base_addr, 0, None, 0)
    print('SymLoadModuleEx base=0x%x (expected 0x%x)'%(base, base_addr))
    return h, base

def sym(h, addr):
    buf=ctypes.create_string_buffer(2048)
    si=ctypes.cast(buf, ctypes.POINTER(SYMBOL_INFO)).contents
    si.SizeOfStruct=ctypes.sizeof(SYMBOL_INFO)
    si.MaxNameLen=1024
    disp=ctypes.c_uint64()
    if h.SymFromAddrW(None, addr, ctypes.byref(disp), si):
        return si.Name.decode('utf-8','replace'), disp.value
    return None, None

if __name__=='__main__':
    prof=sys.argv[1]; addr=int(sys.argv[2],0)
    d=json.load(open(prof,encoding='utf-8'))
    p=d['processes'][4]
    libs=p['libs']
    xul=[l for l in libs if l['name']=='xul.dll'][0]
    dll=r'C:\Program Files\Mozilla Firefox\xul.dll'
    pdb=r'S:\apps\llm\agentwork\artifacts\firefox-wall-diagnostic\bug-2104915\symbols\xul.pdb'
    h,base=load_symbols(dll,pdb,xul['start'])
    name,disp=sym(h,addr)
    print('addr=0x%x name=%s disp=%s'%(addr,name,disp))
