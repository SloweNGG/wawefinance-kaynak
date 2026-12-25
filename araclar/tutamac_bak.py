# Çalışan WaweFinance'ın standart giriş/çıkış tutamaçları geçerli mi (yalnız okur)
import ctypes, sys
from ctypes import wintypes as w
k = ctypes.WinDLL('kernel32', use_last_error=True); n = ctypes.WinDLL('ntdll')
k.OpenProcess.restype = w.HANDLE; k.GetCurrentProcess.restype = w.HANDLE
k.ReadProcessMemory.argtypes = [w.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p]
k.DuplicateHandle.argtypes = [w.HANDLE, w.HANDLE, w.HANDLE, ctypes.POINTER(w.HANDLE), w.DWORD, w.BOOL, w.DWORD]
n.NtQueryInformationProcess.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, ctypes.c_ulong, ctypes.c_void_p]
h = k.OpenProcess(0x0400 | 0x0010 | 0x0040, False, int(sys.argv[1]))
print('açıldı', bool(h))
b = (ctypes.c_void_p * 6)(); n.NtQueryInformationProcess(h, 0, b, ctypes.sizeof(b), None)
def oku(a):
    v = ctypes.c_uint64(); k.ReadProcessMemory(h, a, ctypes.byref(v), 8, None); return v.value
p = oku(b[1] + 0x20)
for ad, o in (('giriş', 0x20), ('çıkış', 0x28), ('hata', 0x30)):
    t = oku(p + o); y = w.HANDLE()
    ok = k.DuplicateHandle(h, t, k.GetCurrentProcess(), ctypes.byref(y), 0, False, 2) if t else None
    print(ad, hex(t), 'geçerli' if ok else 'boş' if ok is None else 'GEÇERSİZ (WinError %d)' % ctypes.get_last_error())
