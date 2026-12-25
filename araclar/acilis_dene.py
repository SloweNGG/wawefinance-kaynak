import json, os, subprocess, sys, time, ctypes
sys.path.insert(0, r'C:\Users\YapıHırdavat\Desktop\WaweFinance Windows Paketi\windows')
import ortak, site_komut as sk, comtypes.client as cc
u = ctypes.windll.user32; u.FindWindowW.restype = ctypes.c_void_p; u.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p]
bul = lambda: u.FindWindowW(None, 'WaweFinance for DİA')
iz, ck = ortak.yol('appwrite_cek_son.txt'), ortak.yol('cokme.txt'); c0 = os.path.getsize(ck)
lnk = r'C:\Users\YapıHırdavat\Desktop\WaweFinance for DIA.lnk'
def mesgul():
    r = sk._istek('GET', sk._tablo('uzak') + '/' + sk._pc_kimlik() + '-d'); d = json.loads((r.get('data', r)).get('veri') or '{}')
    return d.get('mesgul') or d.get('kesim')
def ac():
    subprocess.run(['powershell', '-NoProfile', '-Command', "$s=New-Object -ComObject Shell.Application;$h=0;$s.Windows().FindWindowSW(0,$null,8,[ref]$h,1).Document.Application.ShellExecute('%s')" % lnk], stdin=subprocess.DEVNULL)
N = int(sys.argv[1]); iyi = 0
for i in range(N):
    if mesgul(): sys.exit('program meşgul, deneme bırakıldı')
    h = bul()
    if h: u.PostMessageW(h, 0x10, None, None)
    for _ in range(40):
        if 'WaweFinance.exe' not in subprocess.run(['tasklist', '/FI', 'IMAGENAME eq WaweFinance.exe'], capture_output=True, stdin=subprocess.DEVNULL).stdout.decode('ascii', 'ignore'): break
        time.sleep(.25)
    else: print(i + 1, 'kapanmadı'); break
    m = os.path.getmtime(iz); t = time.time(); ac()
    while time.time() - t < 20 and not (bul() and os.path.getmtime(iz) > m): time.sleep(.25)
    ok = bool(bul()) and os.path.getmtime(iz) > m; iyi += ok
    print(i + 1, 'açıldı, yardımcı çalıştı' if ok else 'AÇILMADI', '%.1f sn' % (time.time() - t), flush=True)
    time.sleep(1.5)
yeni = open(ck, 'rb').read()[c0:].decode('utf-8', 'replace')
print('sonuç %d/%d' % (iyi, N), '| yeni çökme:', yeni.count('access violation') + yeni.count('Fatal'), '| açık:', bool(bul()))
