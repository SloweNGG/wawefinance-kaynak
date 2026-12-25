# Kaldığı yerden devam: gerçek _ac + sahte sunucu (yönlendirmesiz; API adresi yerele çevrilir)
import hashlib
import http.server
import io
import os
import sys
import tempfile
import threading
import time
import zipfile
t = tempfile.mkdtemp(prefix='wf_devam_')
os.environ['DIA_FATURA_KLASOR'] = t
sys.path.insert(0, r'C:\Users\YapıHırdavat\Desktop\WaweFinance Windows Paketi\windows')
import guncelle as g
import ortak
b = io.BytesIO()
with zipfile.ZipFile(b, 'w') as z:
    z.writestr('WaweFinance.exe', os.urandom(5 << 20))
    z.writestr('surum.txt', '1.0.4')
B = b.getvalue()
ISTEK = []


class S(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        ad = self.path.rsplit('/', 1)[1]
        if ad == 'sha':
            v = hashlib.sha256(B).hexdigest().encode()
            self.send_response(200); self.send_header('Content-Length', str(len(v))); self.end_headers(); self.wfile.write(v)
            return
        a = self.headers.get('Range')
        ISTEK.append(a)
        n = len(ISTEK)
        bas = int(a[6:-1]) if a else 0
        if ad == 'h500' and n == 2:
            self.send_error(502); return
        if ad == 'h401':
            self.send_error(401); return
        if ad == 'bastan':
            bas = 0
        self.send_response(206 if bas else 200)
        if bas:
            self.send_header('Content-Range', 'bytes %d-%d/%d' % (bas + (1 if ad == 'yanlis' else 0), len(B) - 1, len(B)))
        v = B[bas:]
        self.send_header('Content-Length', str(len(v)))
        self.end_headers()
        if ad == 'olu' and n > 1:
            v = b''
        kes = ad != 'tam' and n < 4 or ad == 'olu'
        self.wfile.write(v[:1500000] if kes else v)
        self.wfile.flush()
        if ad == 'sus' and n < 4:
            time.sleep(4)            # susma: istemci zaman aşımına düşer
        self.close_connection = True

    def log_message(self, *a):
        pass


s = http.server.ThreadingHTTPServer(('127.0.0.1', 0), S)
threading.Thread(target=s.serve_forever, daemon=True).start()
g.API = 'http://127.0.0.1:%d' % s.server_port
g.klasor = lambda: os.path.join(t, 'P')
ortak.sifre_oku = lambda *a: 'deneme'
ac = g._ac
g._ac = lambda u, tur='', sure=20, bas=None: ac(u, tur, min(sure, 2), bas)
ind = g._indir
g._indir = lambda u, y, i=None: ind(u, y, i, 0.05)
BEKLENEN = {'tam': True, 'kop': True, 'sus': True, 'bastan': True, 'h500': True, 'olu': False, 'h401': False, 'yanlis': False}
kotu = 0
for ad, bek in BEKLENEN.items():
    ISTEK.clear(); y = []; b0 = time.time()
    try:
        g.hazirla({'sha': g.API + '/sha', 'zip': g.API + '/' + ad, 'surum': '1.0.4'}, y.append)
        ok, m = True, sorted(os.listdir(os.path.join(t, 'P.yeni')))
    except ortak.Hata as e:
        ok, m = False, e
    iyi = ok == bek and not os.path.exists(os.path.join(t, 'guncelleme.zip')) and y == sorted(set(y))
    kotu += not iyi
    print('GEÇTİ' if iyi else 'KALDI', ad, '|', m, '| istek', ISTEK, '| son %', y[-1:], '| %.1f sn' % (time.time() - b0))
print('KALAN HATA:', kotu)
