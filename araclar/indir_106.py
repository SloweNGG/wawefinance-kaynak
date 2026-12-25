# 1.0.6 yayınlanınca yeni indirme koduyla ayrı klasöre indirir (kurulu programa dokunmaz)
import os
import sys
import time
sys.path.insert(0, r'C:\Users\YapıHırdavat\Desktop\WaweFinance Windows Paketi\windows')
import guncelle as g
import ortak
S = '1.0.6'
B = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'is_106')
os.makedirs(B, exist_ok=True)
g.klasor = lambda: os.path.join(B, 'WaweFinance Program')
_yol = ortak.yol
ortak.yol = lambda ad: os.path.join(B, ad) if ad == 'guncelleme.zip' else _yol(ad)
son = time.time() + 55 * 60
while True:
    try:
        v = g.son_surum()
        if v['surum'] == S:
            break
    except ortak.Hata as e:
        print(time.strftime('%H:%M:%S'), e, flush=True)
    if time.time() > son:
        sys.exit('55 dakikada yayınlanmadı')
    time.sleep(60)
print(time.strftime('%H:%M:%S'), 'yayınlandı:', v['not'], flush=True)
ac = g._ac


def _ac(url, tur='', sure=20, bas=None):
    if bas:
        print(time.strftime('%H:%M:%S'), 'kaldığı yerden sürüyor: %d' % bas, flush=True)
    return ac(url, tur, sure, bas)


g._ac = _ac
g.hazirla(v, lambda y: y % 25 == 0 and print(time.strftime('%H:%M:%S'), '%%%d' % y, flush=True))
print(time.strftime('%H:%M:%S'), 'indi, denetim geçti', flush=True)
