"""Koçtaş (Mirakl) Satıcı API'sinden siparişleri çekip DİA Fatura sipariş listesine çevirir (11.12.2026, kullanıcı: "koçtaş ekle").

Kullanım: python3 -I koctas_cek.py <başlangıç GG.AA.YYYY> <bitiş GG.AA.YYYY> <klasör>
Çıktı (stdout): JSON liste (n11_cek.py / pazarama_cek.py ile aynı biçim). Hata olursa {"hata": "..."}.

API anahtarı Windows Kimlik Bilgisi Yöneticisi'nden: servis "DIA Fatura Koctas", hesap apiKey.
Yalnızca okuma (GET) yapılır; Koçtaş'ta hiçbir şey değiştirilmez.

Akış (11.12.2026'da gerçek yanıtla denendi): Mirakl sunucusu https://koctas.mirakl.net
  GET /api/orders?start_date=…&end_date=…&max=100&offset=… (OR11), başlık Authorization: <anahtar>
  → {orders: [...], total_count}. Sipariş: order_id ("1107117431-D"), created_date (UTC), order_state (RECEIVED, SHIPPED,
  SHIPPING, CANCELED, REFUSED, WAITING_ACCEPTANCE …), total_price, shipping_price, shipping_company ("HepsiJet/XL"),
  customer.billing_address (firstname, lastname, street_1/2, city = il, state = ilçe, zip_code), customer_notification_email,
  has_invoice (Koçtaş'ta fatura var), order_refunds / fully_refunded, order_additional_fields: is-corporate, tax-number,
  tax-office, invoice-title, einvoice-obligated. order_lines: offer_sku (DİA stok kodu), quantity, price_unit, price,
  total_price, order_line_state. TC kimlik no gelmiyor (bireyselde 11111111111).
Fatura tutarı güvenliği: kalem price ile price_unit × adet karşılaştırılır; tutmazsa sipariş kesilmez.
"""
import datetime as dt
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

SERVIS = 'DIA Fatura Koctas'
ADRES = 'https://koctas.mirakl.net/api/orders'
GUN_PARCA = 60
SAYFA = 100
TR = dt.timezone(dt.timedelta(hours=3))
BEDENLER = {'S': 0, 'M': 1, 'L': 2, 'XL': 3}
KARGO = {'hepsijet': {'yaz': 'hepsi', 'ad': 'HepsiJET'}, 'sürat': {'yaz': 'sür', 'ad': 'Sürat Kargo'},
         'surat': {'yaz': 'sür', 'ad': 'Sürat Kargo'}, 'aras': {'yaz': 'ar', 'ad': 'Aras Kargo'},
         'trendyol': {'yaz': 't', 'ad': 'Trendyol Express'}}
# Bu tarihten önceki Koçtaş siparişleri DİA'da ELLE kesildi; uygulamayla kesilmez (çift fatura kesmektense dur)
BASLANGIC = dt.date(2026, 12, 11)
IPTAL = {'CANCELED', 'REFUSED', 'CLOSED_CANCELED'}
GRUP = {'WAITING_ACCEPTANCE': 'yeni', 'WAITING_DEBIT': 'yeni', 'WAITING_DEBIT_PAYMENT': 'yeni', 'STAGING': 'yeni',
        'SHIPPING': 'isleme', 'SHIPPED': 'tasima', 'TO_COLLECT': 'tasima', 'RECEIVED': 'teslim', 'CLOSED': 'teslim',
        'INCIDENT_OPEN': 'iade', 'REFUNDED': 'iade', 'CANCELED': 'iptal', 'REFUSED': 'iptal'}
DURUM_AD = {'yeni': 'Yeni', 'isleme': 'Hazırlanıyor', 'tasima': 'Kargoda', 'teslim': 'Teslim edildi'}


def anahtar():
    try:
        import keyring
        v = keyring.get_password(SERVIS, 'apiKey')
    except Exception:
        v = None
    if not v:
        raise RuntimeError('Koçtaş API anahtarı girilmemiş. Pazaryeri olarak Koçtaş seçiliyken "Ayarlar"a basıp girin.')
    return v.strip()


def tarih(s):
    return dt.datetime.strptime(s, '%d.%m.%Y').replace(tzinfo=TR)


def istek(k, params):
    url = ADRES + '?' + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={'Authorization': k, 'Accept': 'application/json'})
    for deneme in range(4):
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                return json.loads(r.read().decode('utf-8') or '{}')
        except urllib.error.HTTPError as e:
            ayrinti = e.read().decode('utf-8', 'replace')[:300]
            if e.code in (401, 403):
                raise RuntimeError('Koçtaş API anahtarı kabul edilmedi (%s). Ayarlar\'dan kontrol edin (panelde yeni anahtar '
                                   'üretildiyse eskisi geçersizdir).' % e.code)
            if e.code in (429, 500, 502, 503, 504) and deneme < 3:
                time.sleep(3 * (deneme + 1))
                continue
            raise RuntimeError('Koçtaş API hatası: %s %s' % (e.code, ayrinti))
        except OSError as e:
            if deneme < 3:
                time.sleep(2 * (deneme + 1))
                continue
            raise RuntimeError('Koçtaş\'a bağlanılamadı (4 deneme): %s' % getattr(e, 'reason', e))


def utc(t):
    return t.astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def siparisler(bas, bit):
    k = anahtar()
    son = bit + dt.timedelta(days=1)
    g, tum = bas, {}
    while g < son:
        g2 = min(g + dt.timedelta(days=GUN_PARCA), son)
        ofs = 0
        while True:
            v = istek(k, {'start_date': utc(g), 'end_date': utc(g2), 'max': SAYFA, 'offset': ofs})
            l = v.get('orders') or []
            for o in l:
                tum[str(o.get('order_id'))] = o
            ofs += SAYFA
            if not l or ofs >= int(v.get('total_count') or 0) or ofs > 20000:
                break
        g = g2
    return list(tum.values())


# ---------- DİA'ya çeviri (n11_cek.py ile aynı kurallar) ----------
def tl(k):
    return f'{k // 100:,}'.replace(',', '.') + f',{k % 100:02d}'


def birim_fiyat(toplam, adet):
    if toplam % adet == 0:
        return tl(toplam // adet)
    v = round(toplam * 1000 / adet)
    return f'{v // 100000:,}'.replace(',', '.') + ',' + f'{v % 100000:05d}'.rstrip('0').ljust(2, '0')


def json_oku(yol):
    try:
        with open(yol, encoding='utf-8') as f:
            return json.load(f)
    except (FileNotFoundError, ValueError):
        return {}


def para(v):
    try:
        return int(round(float(v) * 100))
    except (TypeError, ValueError):
        return None


def tek(s):
    return ' '.join(str(s or '').split())


def ek_alan(o, kod):
    for a in o.get('order_additional_fields') or []:
        if a.get('code') == kod:
            return a.get('value')
    return None


def evet(v):
    if isinstance(v, bool):
        return v
    s = str(v or '').strip().lower()
    return True if s == 'true' else False if s == 'false' else None


def dia_kodu(kalem, esl):
    n = str(kalem.get('offer_sku') or kalem.get('product_shop_sku') or '').strip()
    cev = {k.upper().replace(' ', ''): v for k, v in (esl.get('stok') or {}).items()}
    return cev.get(n.upper().replace(' ', ''), n), n


def kargo_bul(ad, esl):
    tablo = dict(KARGO)
    tablo.update({k.lower(): v for k, v in (esl.get('kargo') or {}).items()})
    for a, v in tablo.items():
        if a in ad.lower():
            return v
    return None


def siparis_cevir(o, bas, bit, esl, kesilen):
    # Sipariş no: Mirakl order_id "1107117431-D" (müşteri siparişi + mağaza harfi). Programın her yerinde sipariş no yalnız
    # rakam bekleniyor (açıklama, PDF, site): müşteri sipariş no (commercial_id, "1107117431") kullanılır; API için order_id
    # ktSiparis'te tutulur. Aynı müşteri siparişinden iki mağaza siparişi gelirse calistir() ikisini de sorunlu yapar.
    no = str(o.get('commercial_id') or '').strip() or re.sub(r'-[A-Z]$', '', str(o.get('order_id') or '').strip())
    if not re.match(r'^\d{5,20}$', no):
        return None, '%s: sipariş numarası beklenen biçimde değil' % o.get('order_id')
    try:
        siparis_t = dt.datetime.fromisoformat(str(o.get('created_date')).replace('Z', '+00:00')).astimezone(TR)
    except ValueError:
        return None, '%s: sipariş tarihi okunamadı' % no
    if not (bas.date() <= siparis_t.date() <= bit.date()):
        return None, None
    sorun, bilgi, kalemler = [], [], []
    durum_s = str(o.get('order_state') or '')
    iptal_var = False
    for s in o.get('order_lines') or []:
        ld = str(s.get('order_line_state') or '')
        if ld in IPTAL:
            iptal_var = True
            continue
        kod, kt_kod = dia_kodu(s, esl)
        adet = int(s.get('quantity') or 1)
        fiyat, birim = para(s.get('price')), para(s.get('price_unit'))
        ad = tek(s.get('product_title'))
        if fiyat is None:
            sorun.append('kalem tutarı okunamadı (%s)' % ad[:40])
            fiyat = 0
        elif birim is not None and abs(fiyat - birim * adet) > max(adet, 2):
            sorun.append('tutar doğrulanamadı (tutar %s, birim×adet %s) (%s)' % (tl(fiyat), tl(birim * adet), ad[:40]))
        if s.get('promotions'):
            sorun.append('kalemde promosyon var, tutarı kontrol edin (%s)' % ad[:40])
        if not kod:
            sorun.append('satıcı stok kodu yok (%s)' % ad[:40])
        m = re.search(r'\b(XS|S|M|L|XL|XXL)\s*Beden', ad, re.I)
        beden = m.group(1).upper() if m else ''
        if beden and beden not in BEDENLER:
            sorun.append('tanımlı olmayan beden: ' + beden)
        kalemler.append({'stok': kod, 'tyStok': '' if kod == kt_kod else kt_kod, 'adet': str(adet),
                         'beden': BEDENLER.get(beden), 'bedenAd': beden, 'faturalanacakK': fiyat})
    if not kalemler:
        return None, None
    if para(o.get('shipping_price')):
        sorun.append('siparişte kargo ücreti var (%s): faturaya nasıl gireceği belli değil' % o.get('shipping_price'))
    toplam = sum(k['faturalanacakK'] for k in kalemler)
    esitle = None
    for k in kalemler:
        k['fiyat'] = birim_fiyat(k['faturalanacakK'], int(k['adet']))
    if len(kalemler) > 1 and any(k['faturalanacakK'] % int(k['adet']) for k in kalemler):
        esitle = tl(toplam)
    for k in kalemler:
        k['fiyatGiris'] = k['fiyat'].replace('.', '')
        k['aciklama'] = ''
        del k['faturalanacakK']
    kargo_ad = tek(o.get('shipping_company'))
    kg = kargo_bul(kargo_ad, esl)
    if not kg:
        sorun.append('tanımlı olmayan kargo: ' + (kargo_ad or '(boş)'))
    grup = GRUP.get(durum_s, 'diger')
    if grup == 'diger':
        sorun.append('bilinmeyen sipariş durumu: ' + durum_s)
    elif grup in ('yeni', 'isleme', 'tasima'):
        bilgi.append('Koçtaş: ' + DURUM_AD[grup])
    iade = grup == 'iade' or bool(o.get('fully_refunded')) or bool(o.get('order_refunds')) or bool(o.get('has_incident'))
    if iade:
        bilgi.append('Koçtaş: iade/sorun kaydı açılmış — kilitli')
    if iptal_var:
        bilgi.append('Koçtaş: siparişte iptal edilen kalem var — tutarı kontrol edin')
    kt_fatura = bool(o.get('has_invoice'))
    if kt_fatura:
        bilgi.append("Koçtaş'ta faturası var")
    cu = o.get('customer') or {}
    fa = cu.get('billing_address') or {}
    sa = cu.get('shipping_address') or {}
    anahtar_no = 'KT-' + no
    kurumsal = evet(ek_alan(o, 'is-corporate')) is True
    vergi_no = re.sub(r'\D', '', str(ek_alan(o, 'tax-number') or ''))
    kurumsal_bilgi, kilit = None, ''
    if kurumsal:
        firma, vd = tek(ek_alan(o, 'invoice-title') or fa.get('company')), tek(ek_alan(o, 'tax-office'))
        if not firma or len(vergi_no) not in (10, 11) or (len(vergi_no) == 10 and not vd):
            kilit = 'Kurumsal sipariş: Koçtaş\'ta firma bilgisi eksik (ad "%s", VKN "%s", vergi dairesi "%s") — elle kesin' % (firma, vergi_no, vd)
        else:
            efat = evet(ek_alan(o, 'einvoice-obligated'))
            kurumsal_bilgi = {'unvan': firma, 'vkn': vergi_no, 'vergiDairesi': vd, 'eFatura': bool(efat), 'tyEFatura': efat,
                              'tur': 'Kuruluş' if len(vergi_no) == 10 else 'Şahıs'}
            kesik_no = str((kesilen.get(anahtar_no) or {}).get('faturaNo') or '')
            if kesik_no[:3] in ('STC', 'ETC'):
                kurumsal_bilgi['eFatura'] = kesik_no.startswith('STC')
            bilgi.append('Kurumsal: %s · VKN %s' % ('e-fatura (STC)' if kurumsal_bilgi['eFatura'] else 'e-arşiv (ETC)', vergi_no))
    # 14.12.2026 kullanıcı: eski siparişler büyük ihtimalle kesilmedi, uygulamayla kesilecek. Yalnız Koçtaş'ta faturası
    # olanlar kilitli kalır; ötekilerde kesimden önceki DİA Fatura Listesi (sipariş no) kontrolü yine çalışır.
    # (14.12.2026: "emin olun" notu bilgi'ye yazılınca sipariş "hazır" sayılmıyordu — kesilemedi; not kaldırıldı)
    if siparis_t.date() < BASLANGIC and not kilit and kt_fatura:
        kilit = 'Koçtaş siparişi %s öncesi ve Koçtaş\'ta faturası var: DİA\'da kesilmiş — uygulamayla kesilmez' % BASLANGIC.strftime('%d.%m.%Y')
    onceki = kesilen.get(anahtar_no)
    if onceki:
        bilgi.append('Daha önce kesildi' + (' (elle)' if onceki.get('elle') else '') + ': ' + str(onceki.get('faturaNo') or '-'))
    isim = tek('%s %s' % (fa.get('firstname') or '', fa.get('lastname') or '')) or tek('%s %s' % (cu.get('firstname') or '', cu.get('lastname') or ''))
    if not isim:
        sorun.append('müşteri adı okunamadı')
    if kurumsal_bilgi:
        isim = kurumsal_bilgi['unvan']
    diger = []
    for x in ('%s %s' % (cu.get('firstname') or '', cu.get('lastname') or ''), '%s %s' % (sa.get('firstname') or '', sa.get('lastname') or ''),
              '%s %s' % (fa.get('firstname') or '', fa.get('lastname') or '')):
        x = tek(x)
        if x and x.lower() != isim.lower() and x.lower() not in [d.lower() for d in diger]:
            diger.append(x)
    adres = tek('%s %s' % (fa.get('street_1') or '', fa.get('street_2') or ''))
    cari_bilgi = {'adres': adres, 'il': tek(fa.get('city')), 'ilce': tek(fa.get('state')),
                  'postaKodu': str(fa.get('zip_code') or '').strip(), 'tc': '11111111111', 'odemePlani': 'KOÇTAŞ'}
    return {
        'id': anahtar_no, 'siparisNo': anahtar_no, 'pazar': 'kt', 'pazarAd': 'Koçtaş',
        'isim': isim, 'digerIsimler': diger, 'cariBilgi': cari_bilgi, 'eposta': str(o.get('customer_notification_email') or '').strip(),
        'cari': '', 'sehir': tek(fa.get('city') or sa.get('city')),
        'kalemler': kalemler, 'esitle': esitle, 'esitleGiris': esitle.replace('.', '') if esitle else None,
        'toplam': tl(toplam), 'kargo': kg['yaz'] if kg else '', 'kargoAd': kg['ad'] if kg else kargo_ad,
        'tarih': siparis_t.strftime('%d.%m.%Y'), 'sorun': sorun, 'bilgi': bilgi,
        'secili': False, 'uygun': not sorun and not bilgi,
        'kesildi': bool(onceki), 'elleKesildi': bool(onceki and onceki.get('elle')),
        'faturaVar': kt_fatura, 'kurumsal': kurumsal, 'kurumsalBilgi': kurumsal_bilgi,
        'tyDurum': 'iptal' if grup == 'iptal' else grup,
        'kilit': ('Talep/iade açılmış sipariş: uygulamayla kesilmez' if iade else kilit),
        'iade': iade, 'ktSiparis': str(o.get('order_id') or ''),
    }, None


def calistir(bas, bit, klasor):
    if bit < bas:
        raise RuntimeError('Bitiş tarihi başlangıçtan önce olamaz')
    esl, kesilen = json_oku(klasor + '/eslestirme.json'), json_oku(klasor + '/kesilenler.json')
    tum = siparisler(bas, bit)
    try:
        with open(klasor + '/koctas_son_yanit.json', 'w', encoding='utf-8') as f:
            json.dump(tum, f, ensure_ascii=False, indent=1)
    except OSError:
        pass
    cikti, hatalar = [], []
    for o in tum:
        try:
            s, sorun = siparis_cevir(o, bas, bit, esl, kesilen)
        except Exception as e:
            s, sorun = None, '%s: %s' % (o.get('order_id'), e)
        if s:
            cikti.append(s)
        elif sorun:
            hatalar.append(sorun)
    if hatalar and not cikti:
        raise RuntimeError('Koçtaş siparişleri okunamadı: ' + ', '.join(hatalar[:5]))
    say = {}
    for s in cikti:
        say[s['siparisNo']] = say.get(s['siparisNo'], 0) + 1
    for s in cikti:
        if say[s['siparisNo']] > 1:
            s['sorun'].append('aynı sipariş numarasıyla %d Koçtaş siparişi var: elle kesin' % say[s['siparisNo']])
            s['uygun'] = False
    OKUNAMAYAN[:] = hatalar
    cikti.sort(key=lambda o: (o['tarih'][6:], o['tarih'][3:5], o['tarih'][:2], o['isim']))
    return cikti


OKUNAMAYAN = []


if __name__ == '__main__':
    try:
        _l = calistir(tarih(sys.argv[1]), tarih(sys.argv[2]), sys.argv[3])
        if OKUNAMAYAN:
            _l = {'liste': _l, 'uyari': "Koçtaş'ta %d sipariş okunamadı, listede YOK: %s%s" % (
                len(OKUNAMAYAN), ', '.join(OKUNAMAYAN[:8]), ' …' if len(OKUNAMAYAN) > 8 else '')}
        print(json.dumps(_l, ensure_ascii=False))
    except Exception as e:
        print(json.dumps({'hata': str(e)}, ensure_ascii=False))
