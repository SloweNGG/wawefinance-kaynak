# Herkese açık kopyada müşteri adı / numara kalmış mı?
import glob, json, os, re, sys
k = sys.argv[1]
r = r"C:\Users\YapıHırdavat\Desktop\WaweFinance Windows Paketi"
tr = lambda s: s.replace('İ', 'i').replace('I', 'ı').lower()
soz = lambda s: re.findall(r'\w+', s)
AD = re.compile(r'(?i)(ad|isim|unvan|ünvan|musteri|müşteri|alici|alıcı|firma|name|customer)')
adlar = set()


def gez(x, a=''):
    if isinstance(x, dict):
        for c, b in x.items(): gez(b, c)
    elif isinstance(x, list):
        for b in x: gez(b, a)
    elif isinstance(x, str) and AD.search(a) and len(x) <= 120:
        w = soz(tr(x))
        if len(w) >= 2: adlar.add(tuple(w))


for p in glob.glob(r + r'\veri\*.json') + glob.glob(os.path.expandvars(r'%APPDATA%\DIA Fatura\*.json')):
    try: gez(json.load(open(p, encoding='utf-8-sig')))
    except Exception: pass
ikili = {a[:2] for a in adlar} - {('teslim', 'edildi'), ('sürat', 'kargo'), ('aras', 'kargo')}
ilk = {a[0] for a in adlar if len(a[0]) > 3}
B = r"[A-ZÇĞİÖŞÜ][a-zçğıöşü]+"
CIFT = re.compile(rf"{B} {B}(?: {B})?")
print('kayıtlardaki ad:', len(adlar))
for d, alt, fs in os.walk(k):
    if '.git' in alt: alt.remove('.git')
    for f in fs:
        p = os.path.join(d, f); a = p[len(k) + 1:]
        for i, l in enumerate(open(p, encoding='utf-8').read().split('\n'), 1):
            w = soz(tr(l))
            b = [' '.join(x) for x in zip(w, w[1:]) if x in ikili]
            c = [m[0] for m in CIFT.finditer(l) if soz(tr(m[0]))[0] in ilk]
            n = [x for x in re.findall(r'(?<!\d)\d{9,}(?!\d)|PZ-\d+|(?:STC|ETC)\d+', l)
                 if x not in ('11111111111', 'ETC2026000001234', '4000000000')]
            if b or c or n: print(f'{a}:{i} {b[:3]} {c[:4]} {n[:4]}')
