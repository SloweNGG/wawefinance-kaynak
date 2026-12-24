#!/usr/bin/env python3
# DİA Fatura → Appwrite eşitlemesi (kullanıcı isteği 26.10.2026).
# Uygulama yerel JSON'a yazmaya devam eder; her değişiklik appwrite_sira/ altına bir dosya olarak bırakılır, bu betik
# sıradakileri Appwrite'a gönderip dosyaları siler. İnternet yoksa hiçbir dosyaya dokunmadan çıkar; uygulama sonra yine çağırır.
#
#   python3 -I appwrite_gonder.py          sıradakileri gönder
#   python3 -I appwrite_gonder.py hepsi    kesilenler.json, kesilenler_acilan.json ve yazdirilanlar.json'un tamamını gönder
#   python3 -I appwrite_gonder.py cek      önce sıradakileri gönderir, sonra Appwrite'taki etkin kesilenleri JSON olarak yazar:
#                                          {"tamam": true, "kayitlar": {siparisNo: kesilenler.json kaydı}, "bekleyen": [siparisNo]}
#                                          Appwrite'a ulaşılamazsa {"tamam": false, "hata": "..."}
#
# Ayarlar aşağıda sabittir, API anahtarı Anahtar Zinciri'ndedir ("DIA Fatura Appwrite" / "anahtar"): klasördeki dosyalar
# silinse de eşitleme çalışır (kullanıcı isteği 26.10.2026).
#
# Sıra dosyası biçimleri (dia_fatura.js yazar):
#   {"tablo": "kesilenler", "siparisNo": "...", "kayit": {...kesilenler.json kaydı}, "kaldirildi": ISO|null, "neden": "..."}
#   {"tablo": "yazdirilanlar", "rapor": {...yazdirilanlar.json raporu}}
#   İkisinde de "bilgisayar" / "macKullanici": sırayı yazan bilgisayar (28.10.2026'dan önceki sıra dosyalarında yok).
#   Kayıt ya da raporun kendisinde varsa o geçer: faturayı kesen bilgisayar, kaldıran ya da yeniden basan değil.
import datetime as dt
import fcntl
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

KLASOR = os.path.dirname(os.path.abspath(__file__))
SIRA = os.path.join(KLASOR, 'appwrite_sira')
HATALI = os.path.join(KLASOR, 'appwrite_hatali')
GUNLUK = os.path.join(KLASOR, 'appwrite_gunluk.txt')
TR = dt.timezone(dt.timedelta(hours=3))   # Türkiye 2016'dan beri yaz saati uygulamıyor
TOPLU = 100                               # Free planda toplu işlemde istek başına en çok 100 satır
AYAR = {'endpoint': 'https://fra.cloud.appwrite.io/v1', 'projeId': 'dia-fatura', 'veritabaniId': 'fatura',
        'tablolar': {'kesilenler': 'kesilenler', 'yazdirilanlar': 'yazdirilanlar'}}
SERVIS = 'DIA Fatura Appwrite'


class BaglantiYok(Exception):
    pass


def gunluge(metin):
    satir = dt.datetime.now().strftime('%d.%m.%Y %H:%M:%S') + ' ' + metin + '\n'
    try:
        eski = open(GUNLUK, encoding='utf-8').readlines()[-500:] if os.path.exists(GUNLUK) else []
        with open(GUNLUK, 'w', encoding='utf-8') as f:
            f.writelines(eski + [satir])
    except OSError:
        pass


def json_oku(yol, bos):
    try:
        with open(yol, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return bos


# ---------- yerel kayıt → Appwrite satırı ----------
def satir_id(x):
    # Appwrite: a-z A-Z 0-9 . - _, özel karakterle başlayamaz, en çok 36 karakter
    x = re.sub(r'[^A-Za-z0-9._-]', '_', str(x))
    return ('x' + x if not x[:1].isalnum() else x)[:36]


def tr_zaman(metin):
    # "21.10.2026 17:34:34" ya da "19.10.2026 elle/uygulama" → ISO (dia_fatura.js kesimZamani ile aynı kural)
    m = re.search(r'(\d{1,2})\.(\d{1,2})\.(\d{4})(?:\s+(\d{1,2}):(\d{2})(?::(\d{2}))?)?', metin or '')
    if not m:
        return None
    g, a, y, s, d, sn = (int(v or 0) for v in m.groups())
    return dt.datetime(y, a, g, s, d, sn, tzinfo=TR).isoformat()


def tutar_sayi(t):
    try:
        return float(re.sub(r'\s', '', str(t or '')).replace('.', '').replace(',', '.'))
    except ValueError:
        return None


def kesilen_satiri(is_):
    no, k = is_['siparisNo'], is_.get('kayit') or {}
    return satir_id(no), {
        'siparisNo': no,
        'pazar': 'Hepsiburada' if no.startswith('HB-') else 'N11' if no.startswith('N11-') else 'Trendyol',
        'isim': k.get('isim') or None,
        'faturaNo': k.get('faturaNo') or None,
        'fis': k.get('fis') or None,
        'tarih': k.get('tarih') or None,
        'kesim': k.get('kesim') or None,
        'kesimZamani': tr_zaman(k.get('kesim') or k.get('kaynak')),
        'tutar': k.get('tutar') or None,
        'tutarSayi': tutar_sayi(k.get('tutar')),
        'elle': bool(k.get('elle')),
        'oturum': k.get('oturum') or None,
        'kaynak': k.get('kaynak') or None,
        'not': k.get('not') or None,
        'kaldirildi': is_.get('kaldirildi') or None,
        'kaldirmaNedeni': is_.get('neden') or None,
        'bilgisayar': k.get('bilgisayar') or is_.get('bilgisayar') or None,
        'macKullanici': k.get('macKullanici') or is_.get('macKullanici') or None,
    }


def rapor_satiri(is_):
    r = is_['rapor']
    satirlar = r.get('satirlar') or []
    return satir_id(re.sub(r'[^0-9A-Za-z]', '', r['id'])), {
        'raporId': r['id'],
        'iso': r.get('iso') or None,
        'zaman': r.get('zaman') or None,
        'gun': r.get('gun') or None,
        'baslik': r.get('baslik') or None,
        'kisa': r.get('kisa') or None,
        'anahtar': r.get('anahtar') or None,
        'toplam': r.get('toplam') or None,
        'toplamSayi': tutar_sayi(r.get('toplam')),
        'adet': len(satirlar),
        'basildi': int(r.get('basildi') or 0),
        'pdf': r.get('pdf') or None,
        'satirlar': json.dumps(satirlar, ensure_ascii=False),
        'bilgisayar': r.get('bilgisayar') or is_.get('bilgisayar') or None,
        'macKullanici': r.get('macKullanici') or is_.get('macKullanici') or None,
    }


SATIR = {'kesilenler': kesilen_satiri, 'yazdirilanlar': rapor_satiri}


# ---------- Appwrite ----------
def anahtar():
    r = subprocess.run(['/usr/bin/security', 'find-generic-password', '-s', SERVIS, '-a', 'anahtar', '-w'],
                       capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ''


def istek(ayar, yontem, yol, govde, sure=20):
    req = urllib.request.Request(ayar['endpoint'].rstrip('/') + yol, method=yontem,
                                 data=None if govde is None else json.dumps(govde, ensure_ascii=False).encode('utf-8'),
                                 headers={'Content-Type': 'application/json', 'X-Appwrite-Project': ayar['projeId'],
                                          'X-Appwrite-Key': ayar['anahtar']})
    try:
        with urllib.request.urlopen(req, timeout=sure) as y:
            return json.loads(y.read() or b'{}')
    except urllib.error.HTTPError as e:
        metin = e.read().decode('utf-8', 'replace')[:300]
        if e.code in (401, 403, 408, 429) or e.code >= 500:   # anahtar/kota/sunucu sorunu: sıra beklesin
            raise BaglantiYok('HTTP %d %s' % (e.code, metin))
        raise ValueError('HTTP %d %s' % (e.code, metin))
    except (urllib.error.URLError, OSError) as e:
        raise BaglantiYok(str(getattr(e, 'reason', e)))


def tablo_yolu(ayar, tablo):
    return '/tablesdb/%s/tables/%s/rows' % (ayar['veritabaniId'], ayar['tablolar'][tablo])


def gonder(ayar, isler):
    """isler: [(kaynak, is)] sıralı. Aynı satırın yalnızca son hali gider. Gönderilemeyen (hatalı) kaynakları döndürür."""
    son = {}   # (tablo, satır id) → (veri, [kaynaklar])
    for kaynak, is_ in isler:
        sid, veri = SATIR[is_['tablo']](is_)
        onceki = son.pop((is_['tablo'], sid), (None, []))[1]
        son[(is_['tablo'], sid)] = (veri, onceki + [kaynak])   # pop+ekle: sıra son değişikliğe göre
    hatali = []
    for tablo in SATIR:
        grup = [(sid, v, k) for (t, sid), (v, k) in son.items() if t == tablo]
        for i in range(0, len(grup), TOPLU):
            parca = grup[i:i + TOPLU]
            try:
                istek(ayar, 'PUT', tablo_yolu(ayar, tablo), {'rows': [dict(v, **{'$id': sid}) for sid, v, _ in parca]})
                yield tablo, [k for _, _, ks in parca for k in ks], None
            except ValueError:
                # Toplu işlem ya hep ya hiç: hatalı satırı bulmak için tek tek dene
                for sid, v, ks in parca:
                    try:
                        istek(ayar, 'PUT', tablo_yolu(ayar, tablo) + '/' + sid, {'data': v})
                        yield tablo, ks, None
                    except ValueError as e:
                        yield tablo, ks, str(e)


def sira_dosyalari():
    try:
        return sorted(os.path.join(SIRA, f) for f in os.listdir(SIRA) if f.endswith('.json'))
    except OSError:
        return []


def bekleyen_siparisler():
    return sorted({is_['siparisNo'] for is_ in (json_oku(y, None) for y in sira_dosyalari())
                   if is_ and is_.get('tablo') == 'kesilenler' and is_.get('siparisNo')})


# Appwrite satırı → kesilenler.json kaydı (yalnızca dolu alanlar; kesilen_satiri'nin tersi)
YEREL_ALANLAR = ['isim', 'faturaNo', 'fis', 'tarih', 'kesim', 'tutar', 'oturum', 'kaynak', 'not', 'bilgisayar', 'macKullanici']


def yerel_kayit(v):
    k = {a: v[a] for a in YEREL_ALANLAR if v.get(a)}
    for a in ('isim', 'faturaNo', 'fis', 'tarih'):   # uygulamanın yazdığı kayıtlarda bu alanlar hep var
        k.setdefault(a, '')
    if v.get('elle'):
        k['elle'] = True
    return k


def cek(ayar):
    kayitlar, imlec = {}, None
    while True:
        q = [{'method': 'isNull', 'attribute': 'kaldirildi'}, {'method': 'limit', 'values': [500]}]
        if imlec:
            q.append({'method': 'cursorAfter', 'values': [imlec]})
        yol = tablo_yolu(ayar, 'kesilenler') + '?' + urllib.parse.urlencode(
            [('queries[]', json.dumps(x)) for x in q] + [('total', 'false')])
        satirlar = istek(ayar, 'GET', yol, None, sure=10).get('rows', [])
        for r in satirlar:
            v = r.get('data', r)   # yanıt sürümüne göre sütunlar "data" altında ya da satırın kendisinde
            if v.get('siparisNo'):
                kayitlar[v['siparisNo']] = yerel_kayit(v)
        if len(satirlar) < 500:
            return kayitlar
        imlec = satirlar[-1]['$id']


def siradakiler(ayar):
    isler = []
    for yol in sira_dosyalari():
        is_ = json_oku(yol, None)
        if not is_ or is_.get('tablo') not in SATIR:
            os.makedirs(HATALI, exist_ok=True)
            os.replace(yol, os.path.join(HATALI, os.path.basename(yol)))
            gunluge('okunamayan sıra dosyası ayrıldı: ' + os.path.basename(yol))
            continue
        isler.append((yol, is_))
    if not isler:
        return
    gonderilen = 0
    try:
        for tablo, kaynaklar, hata in gonder(ayar, isler):
            if hata:
                os.makedirs(HATALI, exist_ok=True)
                for k in kaynaklar:
                    os.replace(k, os.path.join(HATALI, os.path.basename(k)))
                gunluge('%s gönderilemedi, appwrite_hatali/ altına ayrıldı: %s' % (tablo, hata))
                continue
            for k in kaynaklar:
                os.remove(k)
            gonderilen += len(kaynaklar)
    except BaglantiYok as e:
        gunluge('bağlantı yok, %d kayıt sırada bekliyor: %s' % (len(isler) - gonderilen, e))
        return
    gunluge('%d sıra kaydı gönderildi' % gonderilen)


def hepsi(ayar):
    kesilen = json_oku(os.path.join(KLASOR, 'kesilenler.json'), {})
    isler = [('kesilen ' + no, {'tablo': 'kesilenler', 'siparisNo': no, 'kayit': k}) for no, k in kesilen.items()]
    # Kilidi açılmış, yeniden kesilmemiş siparişler: kaldırılmış olarak
    for a in json_oku(os.path.join(KLASOR, 'kesilenler_acilan.json'), {}).get('kayitlar', []):
        if a.get('siparisNo') and a['siparisNo'] not in kesilen:
            isler.append(('açılan ' + a['siparisNo'], {'tablo': 'kesilenler', 'siparisNo': a['siparisNo'], 'kayit': a.get('kayit'),
                                                       'kaldirildi': tr_zaman(a.get('acilis')), 'neden': 'kilit açıldı'}))
    for r in json_oku(os.path.join(KLASOR, 'yazdirilanlar.json'), {}).get('raporlar', []):
        isler.append(('rapor ' + r['id'], {'tablo': 'yazdirilanlar', 'rapor': r}))
    sayac, hatalar = {}, []
    for tablo, kaynaklar, hata in gonder(ayar, isler):
        if hata:
            hatalar.append('%s: %s' % (', '.join(kaynaklar), hata))
        else:
            sayac[tablo] = sayac.get(tablo, 0) + len(kaynaklar)
    ozet = 'tamamı gönderildi: ' + ', '.join('%s %d' % kv for kv in sayac.items()) + (' · %d hata' % len(hatalar) if hatalar else '')
    gunluge(ozet)
    print(ozet)
    for h in hatalar:
        print('HATA', h)


def main():
    mod = sys.argv[1] if len(sys.argv) > 1 else ''
    ayar = dict(AYAR, anahtar=anahtar())
    if not ayar['anahtar']:
        gunluge('Anahtar Zinciri\'nde "%s" anahtarı yok, eşitleme yapılmadı' % SERVIS)
        if mod == 'cek':
            print(json.dumps({'tamam': False, 'hata': 'Appwrite anahtarı Anahtar Zinciri\'nde yok'}, ensure_ascii=False))
        return
    os.makedirs(SIRA, exist_ok=True)
    # Aynı anda tek gönderici (uygulama bir faturada çağırırken öbürü hâlâ çalışıyor olabilir). "cek" sonucu kesimi
    # belirlediği için bekler; arka plan gönderimi beklemez, sıradakileri bir sonraki çağrı gönderir.
    kilit = open(os.path.join(SIRA, '.kilit'), 'w')
    try:
        fcntl.flock(kilit, fcntl.LOCK_EX | (0 if mod == 'cek' else fcntl.LOCK_NB))
    except OSError:
        return
    if mod == 'hepsi':
        hepsi(ayar)
    siradakiler(ayar)
    if mod == 'cek':
        try:
            sonuc = {'tamam': True, 'kayitlar': cek(ayar), 'bekleyen': bekleyen_siparisler()}
        except (BaglantiYok, ValueError) as e:
            sonuc = {'tamam': False, 'hata': str(e)}
            gunluge('Appwrite\'tan okunamadı: %s' % e)
        print(json.dumps(sonuc, ensure_ascii=False))


if __name__ == '__main__':
    try:
        main()
    except Exception as e:   # uygulama çıktıyı okumuyor: beklenmedik hata günlüğe
        gunluge('HATA %s: %s' % (type(e).__name__, e))
        raise
