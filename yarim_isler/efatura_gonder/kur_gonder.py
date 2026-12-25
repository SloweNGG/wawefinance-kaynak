# 14.12.2026 bağlantı yokken hızlı geçiş: ortak.py + earsiv_pdf.py
# Uygulama meşgulse ya da kesim sürüyorsa hiçbir şey yapmaz. Kurulu dosya, geliştirmeye başlarken alınan tabandan farklıysa
# (arada başka biri değiştirdiyse) kurmaz. Uygulama kapatılır (WM_CLOSE), değişen dosyalar yedeklenip kopyalanır, BASLAT.bat
# Claude'dan bağımsız (WMI) çalışır.
import ctypes, filecmp, json, os, shutil, subprocess, sys, time
from ctypes import wintypes
B = os.path.dirname(os.path.abspath(__file__))
W = r'C:\Users\YapıHırdavat\Desktop\WaweFinance Windows Paketi\windows'
G = os.path.join(B, 'gelistir_gonder')
Y = os.path.join(B, 'yedek_gonder')
DOSYALAR = ['efatura.py', 'site_komut.py', 'uygulama.pyw']
u = ctypes.windll.user32

degisen = [d for d in DOSYALAR if not os.path.exists(os.path.join(W, d)) or not filecmp.cmp(os.path.join(G, d), os.path.join(W, d), shallow=False)]
print('değişen:', degisen)
if not degisen:
    sys.exit('kurulacak değişiklik yok')
for d in degisen:
    t = os.path.join(G, d + '.taban')
    if os.path.exists(t) and not filecmp.cmp(t, os.path.join(W, d), shallow=False):
        sys.exit('%s kurulu hali tabandan farklı (arada değişmiş); KURULMADI' % d)
sys.path.insert(0, W)
import site_komut as sk
r = sk._istek('GET', sk._tablo('uzak') + '/' + sk._pc_kimlik() + '-d')
durum = json.loads((r.get('data', r)).get('veri') or '{}')
print('uygulama durumu güncellendi:', r.get('$updatedAt'), '· meşgul:', durum.get('mesgul') or '-', '· kesim:', bool(durum.get('kesim')))
if durum.get('mesgul') or durum.get('kesim'):
    sys.exit('uygulama meşgul (%s); KURULMADI' % (durum.get('mesgul') or 'kesim'))
# Karşılaştır'daki DİA işi (PDF / iptal) bitmeden kurulmaz: iptalde işaretler kaldırılırken kapatılırsa DİA'da işaret kalır
rk = sk._istek('GET', sk._tablo('uzak') + '/' + sk._pc_kimlik() + '-k')
vk = json.loads((rk.get('data', rk)).get('veri') or '{}')
if vk.get('durum') == 'dia' and not ((vk.get('dia') or {}).get('bitis')):
    sys.exit('Karşılaştır işi sürüyor (%s); KURULMADI' % ((vk.get('dia') or {}).get('suan') or 'DİA işi'))
pencereler = []


@ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
def tara(h, _l):
    n = u.GetWindowTextLengthW(h)
    if n and u.IsWindowVisible(h):
        b = ctypes.create_unicode_buffer(n + 1)
        u.GetWindowTextW(h, b, n + 1)
        if b.value.startswith('WaweFinance for D'):
            pid = wintypes.DWORD()
            u.GetWindowThreadProcessId(h, ctypes.byref(pid))
            pencereler.append((h, b.value, pid.value))
    return True
u.EnumWindows(tara, 0)
print('pencere:', [(t, p) for _h, t, p in pencereler])


def calisiyor(pid):
    k = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)
    if not k:
        return False
    kod = wintypes.DWORD()
    ctypes.windll.kernel32.GetExitCodeProcess(k, ctypes.byref(kod))
    ctypes.windll.kernel32.CloseHandle(k)
    return kod.value == 259


for h, _t, pid in pencereler:
    u.PostMessageW(h, 0x0010, 0, 0)
for _ in range(60):
    if not any(calisiyor(p) for _h, _t, p in pencereler):
        break
    time.sleep(0.5)
else:
    sys.exit('uygulama kapanmadı; dosyalar kopyalanmadı')
print('uygulama kapandı')
os.makedirs(Y, exist_ok=True)
for d in degisen:
    if os.path.exists(os.path.join(W, d)):
        shutil.copy2(os.path.join(W, d), os.path.join(Y, d + '.kurulu'))
    shutil.copy2(os.path.join(G, d), os.path.join(W, d))
    assert filecmp.cmp(os.path.join(G, d), os.path.join(W, d), shallow=False)
    print('kuruldu:', d)
komut = ("$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{CommandLine='cmd.exe /c \"%s\"'; "
         "CurrentDirectory='%s'}; exit $r.ReturnValue") % (os.path.join(W, 'BASLAT.bat'), W)
r = subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command', komut], creationflags=0x08000000)
if r.returncode != 0:
    sys.exit('BASLAT.bat WMI ile açılamadı (kod %s); uygulamayı masaüstündeki kısayoldan açın' % r.returncode)
print('BASLAT.bat çalıştırıldı (Claude\'dan bağımsız)', time.strftime('%H:%M:%S'))










