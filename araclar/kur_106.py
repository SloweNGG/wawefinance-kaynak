# 1.0.1'i programın kendi güncelleme betiğiyle kurar. Uygulama meşgulse hiçbir şey yapmaz.
import ctypes
import json
import os
import shutil
import subprocess
import sys
import time
from ctypes import wintypes

B = os.path.dirname(os.path.abspath(__file__))
W = r'C:\Users\YapıHırdavat\Desktop\WaweFinance Windows Paketi\windows'
H = r'C:\Users\YapıHırdavat\Desktop\WaweFinance Program'
KD = os.path.join(B, 'is_106', 'WaweFinance Program.yeni')
SURUM = '1.0.6'
sys.path.insert(0, W)
import guncelle
import ortak
import site_komut as sk

u = ctypes.windll.user32
if open(os.path.join(KD, 'surum.txt'), encoding='utf-8').read().strip() != SURUM:
    sys.exit('üretilen sürüm 1.0.6 değil; KURULMADI')
pencereler = []
G0 = os.path.getsize(ortak.yol('guncelle_gunluk.txt'))


@ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
def tara(h, _l):
    b = ctypes.create_unicode_buffer(200)
    u.GetWindowTextW(h, b, 200)
    if u.IsWindowVisible(h) and b.value == 'WaweFinance for DİA':
        pid = wintypes.DWORD()
        u.GetWindowThreadProcessId(h, ctypes.byref(pid))
        pencereler.append((h, pid.value))
    return True


u.EnumWindows(tara, 0)
print('açık pencere:', pencereler)
if pencereler:
    d = {}
    for ek in ('-d', '-k'):
        r = sk._istek('GET', sk._tablo('uzak') + '/' + sk._pc_kimlik() + ek)
        d[ek] = json.loads((r.get('data', r)).get('veri') or '{}')
    if d['-d'].get('mesgul') or d['-d'].get('kesim'):
        sys.exit('uygulama meşgul; KURULMADI')
    if d['-k'].get('durum') == 'dia' and not (d['-k'].get('dia') or {}).get('bitis'):
        sys.exit('Karşılaştır işi sürüyor; KURULMADI')
shutil.rmtree(H + '.yeni', ignore_errors=True)
shutil.copytree(KD, H + '.yeni')
surec = pencereler[0][1] if pencereler else 999999
guncelle.degistir_baslat(SURUM, surec, H)
for h, _p in pencereler:
    u.PostMessageW(h, 0x0010, 0, 0)
g = ortak.yol('guncelle_gunluk.txt')
for _ in range(100):
    time.sleep(1)
    if os.path.getsize(g) > G0:
        s = open(g, encoding='utf-8-sig').read().strip().split('\n')[-1]
        print(s, '| kurulu:', open(os.path.join(H, 'surum.txt'), encoding='utf-8').read() if os.path.exists(os.path.join(H, 'surum.txt')) else 'eski (1.0.0)')
        break
else:
    print('100 saniyede sonuç yazılmadı')
