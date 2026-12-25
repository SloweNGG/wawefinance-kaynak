# EXE'nin alt işlerini fatura kesmeden dener (boş kayıt klasörüyle, yalnız okuma)
import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
import time
x = sys.argv[1]
k = tempfile.mkdtemp(prefix='wf_dene_')
e = dict(os.environ, DIA_FATURA_KLASOR=k, PYTHONIOENCODING='utf-8')
b, a = dt.date.today().strftime('%d.%m.%Y'), (dt.date.today() - dt.timedelta(days=1)).strftime('%d.%m.%Y')
isler = {n: [n + '_cek.py', a, b, k] for n in ('trendyol', 'hepsiburada', 'n11', 'pazarama', 'koctas')}
isler['appwrite'] = ['appwrite_gonder.py', 'cek', dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.000+00:00')]
isler['kesif'] = ['kesif.py', 'pencereler']
p = {}
for ad, arg in isler.items():
    f = open(os.path.join(k, ad + '.out'), 'wb+')
    p[ad] = (subprocess.Popen([os.path.join(x, 'WaweFinance.exe'), '--betik'] + arg, stdout=f, stderr=subprocess.STDOUT, env=e, creationflags=0x08000000), f)
son = time.time() + 75
for ad, (q, f) in p.items():
    try:
        q.wait(max(1, son - time.time()))
    except subprocess.TimeoutExpired:
        q.kill()
        print(ad, 'ZAMAN AŞIMI')
        continue
    f.seek(0)
    o = f.read().decode('utf-8', 'replace').strip()
    try:
        v = json.loads(o)
        oz = 'sipariş: %d' % len(v) if isinstance(v, list) else str({c: (d if not isinstance(d, (list, dict)) else len(d)) for c, d in v.items()})[:160]
    except ValueError:
        oz = o[-300:]
    print(ad, '| kod', q.returncode, '|', oz)
