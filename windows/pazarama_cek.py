"""Pazarama İş Ortağım API'sinden siparişleri çekip DİA Fatura sipariş listesine çevirir (11.12.2026, kullanıcı: "pazarama ekle").

Kullanım: python3 -I pazarama_cek.py <başlangıç GG.AA.YYYY> <bitiş GG.AA.YYYY> <klasör>
Çıktı (stdout): JSON liste (n11_cek.py ile aynı biçim). Hata olursa {"hata": "..."}.

API bilgileri Windows Kimlik Bilgisi Yöneticisi'nden: servis "DIA Fatura Pazarama", hesaplar apiKey, apiSecret.
Yalnızca okuma yapılır; Pazarama'da hiçbir şey değiştirilmez.

Akış (11.12.2026'da gerçek yanıtla denendi):
  POST https://isortagimgiris.pazarama.com/connect/token  (Basic apiKey:apiSecret, grant_type=client_credentials,
       scope=merchantgatewayapi.fullaccess) → data.accessToken
  POST https://isortagimapi.pazarama.com/order/getOrdersForApi  {pageSize, pageNumber, startDate, endDate (YYYY-AA-GG)}
       → {data: [sipariş], hasNextPage, totalCount, success}. 30 günlük dilimlerle çekilir.
  Sipariş: orderNumber, orderDate "YYYY-AA-GG SS:DD", customerName/Email, billingAddress (invoiceType 1 bireysel / 2 kurumsal,
  companyName, taxNumber, taxOffice, isEInvoiceObliged, identityNumber, cityName, districtName, neighborhoodName,
  addressDetail, postalCode), items[] (product.stockCode, quantity, salePrice, totalPrice, discountAmount, cargo.companyName,
  orderItemStatus / orderItemStatusName: 3 Alındı, 12 Hazırlanıyor, 5 Kargoya Verildi, 11 Teslim Edildi).
  "Pazarama İndirimi" Pazarama'nın karşıladığı indirim, totalPrice'ta DÜŞÜLMEMİŞ gelir. 16.12.2026 (kullanıcı: "diğerleriyle
  aynı mantıkta"): Hepsiburada gibi düşülür (elle kesilen ETC…0320 ve STC…0206 da böyle).
Fatura tutarı güvenliği: totalPrice ile salePrice × adet − discountAmount karşılaştırılır; tutmazsa sipariş kesilmez.
Son yanıt klasördeki pazarama_son_yanit.json'a yazılır.
"""
import base64
import datetime as dt
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

SERVIS = 'DIA Fatura Pazarama'
TOKEN = 'https://isortagimgiris.pazarama.com/connect/token'
ADRES = 'https://isortagimapi.pazarama.com/order/getOrdersForApi'
GUN_PARCA = 30
SAYFA = 100
TR = dt.timezone(dt.timedelta(hours=3))
BEDENLER = {'S': 0, 'M': 1, 'L': 2, 'XL': 3}
KARGO = {'hepsijet': {'yaz': 'hepsi', 'ad': 'HepsiJET'}, 'sürat': {'yaz': 'sür', 'ad': 'Sürat Kargo'},
         'surat': {'yaz': 'sür', 'ad': 'Sürat Kargo'}, 'aras': {'yaz': 'ar', 'ad': 'Aras Kargo'},
         'trendyol': {'yaz': 't', 'ad': 'Trendyol Express'}}
# Bu tarihten önceki Pazarama siparişleri DİA'da ELLE kesildi (uygulama yoktu); açıklamalarında sipariş no olmayabilir →
# uygulamayla kesilmez (çift fatura kesmektense dur). n11_cek.KURUMSAL_BASLANGIC ile aynı mantık, bireysel için de.
BASLANGIC = dt.date(2026, 12, 11)
# 16.12.2026: BASLANGIC öncesi 8 sipariş DİA Fatura Listesi'nde sipariş no ve isimle arandı (salt okunur). Faturası bulunanlar
# (tutar = sipariş ya da sipariş − Pazarama indirimi) kilitli kalır; bulunmayanların tarih kilidi kalkar. Listede olmayan eski
# sipariş kilitli kalmaya devam eder.
DIA_KESILMIS = {'533507172': 'ETC2026000000320', '165724736': 'STC2026000000206', '443170864': 'ETC2026000002729'}
DIA_YOK = {'504498493', '230872202', '583058296', '500091832'}
DURUM_AD = {3: 'Alındı', 12: 'Hazırlanıyor', 5: 'Kargoya verildi', 11: 'Teslim edildi'}
GRUP = {3: 'yeni', 12: 'isleme', 5: 'tasima', 11: 'teslim'}
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'   # Pazarama Cloudflare arkasında; tarayıcı benzeri istemci adı


def anahtar(hesap):
    try:
        import keyring
        v = keyring.get_password(SERVIS, hesap)
    except Exception:
        v = None
    if not v:
        raise RuntimeError('Pazarama API bilgileri girilmemiş. Pazaryeri olarak Pazarama seçiliyken "Ayarlar"a basıp girin.')
    return v.strip()


def tarih(s):
    return dt.datetime.strptime(s, '%d.%m.%Y').replace(tzinfo=TR)


def _istek(url, veri, basliklar, form=False, sure=40):
    h = {'User-Agent': UA, 'Accept': 'application/json'}
    h.update(basliklar)
    if form:
        govde = urllib.parse.urlencode(veri).encode()
        h['Content-Type'] = 'application/x-www-form-urlencoded'
    else:
        govde = json.dumps(veri).encode()
        h['Content-Type'] = 'application/json'
    for deneme in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=govde, headers=h, method='POST'), timeout=sure) as r:
                return json.loads(r.read().decode('utf-8') or 'null')
        except urllib.error.HTTPError as e:
            ayrinti = e.read().decode('utf-8', 'replace')[:300]
            if e.code in (400, 401, 403) and 'token' in url:
                raise RuntimeError('Pazarama API bilgileri kabul edilmedi (%s). API Key ve Secret\'ı Ayarlar\'dan kontrol edin '
                                   '(anahtarın süresi dolmuş ya da yenisi üretilmiş olabilir).' % e.code)
            if e.code in (429, 500, 502, 503, 504) and deneme < 3:
                time.sleep(3 * (deneme + 1))
                continue
            raise RuntimeError('Pazarama API hatası: %s %s' % (e.code, ayrinti))
        except OSError as e:
            if deneme < 3:
                time.sleep(2 * (deneme + 1))
                continue
            raise RuntimeError('Pazarama\'ya bağlanılamadı (4 deneme): %s' % getattr(e, 'reason', e))


def jeton():
    kimlik = base64.b64encode(('%s:%s' % (anahtar('apiKey'), anahtar('apiSecret'))).encode()).decode()
    v = _istek(TOKEN, {'grant_type': 'client_credentials', 'scope': 'merchantgatewayapi.fullaccess'},
               {'Authorization': 'Basic ' + kimlik}, form=True)
    t = ((v or {}).get('data') or {}).get('accessToken') or (v or {}).get('access_token')
    if not t:
        raise RuntimeError('Pazarama oturum anahtarı alınamadı: %s' % str(v)[:200])
    return t


def siparisler(bas, bit):
    t = jeton()
    son = bit.date() + dt.timedelta(days=1)
    g, tum = bas.date(), {}
    while g <= son:
        g2 = min(g + dt.timedelta(days=GUN_PARCA), son)
        sayfa = 1
        while True:
            v = _istek(ADRES, {'pageSize': SAYFA, 'pageNumber': sayfa, 'startDate': g.isoformat(), 'endDate': g2.isoformat()},
                       {'Authorization': 'Bearer ' + t})
            if not isinstance(v, dict) or v.get('success') is False:
                raise RuntimeError('Pazarama siparişleri okunamadı: %s' % str((v or {}).get('message') if isinstance(v, dict) else v)[:200])
            for o in v.get('data') or []:
                tum[str(o.get('orderNumber') or o.get('orderId'))] = o
            if not v.get('hasNextPage') or sayfa > 200:
                break
            sayfa += 1
        g = g2 + dt.timedelta(days=1)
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
    # Tutar sayı ya da {"value": 1550.0, ...} olarak geliyor
    if isinstance(v, dict):
        v = v.get('value')
    try:
        return int(round(float(v or 0) * 100))
    except (TypeError, ValueError):
        return None


def tek(s):
    return ' '.join(str(s or '').split())


def dia_kodu(kalem, esl):
    n = str(((kalem.get('product') or {}).get('stockCode')) or '').strip()
    cev = {k.upper().replace(' ', ''): v for k, v in (esl.get('stok') or {}).items()}
    return cev.get(n.upper().replace(' ', ''), n), n


def kargo_bul(ad, esl):
    tablo = dict(KARGO)
    tablo.update({k.lower(): v for k, v in (esl.get('kargo') or {}).items()})
    for a, v in tablo.items():
        if a in ad.lower():
            return v
    return None


def pz_indirim(metin):
    """'(Pazarama İndirimi - 39.99 TL)' → 3999 (satırın tamamı için). Yoksa 0; yazıp tutarı okunamazsa None."""
    m = str(metin or '')
    if not re.search(r'pazarama\s*[iİı]nd[iİı]r[iİı]m', m, re.I):
        return 0
    l = re.findall(r'pazarama\s*[iİı]nd[iİı]r[iİı]m[iİı]?\s*-\s*(\d+(?:\.\d{1,2})?)\s*TL', m, re.I)
    return int(round(float(l[0]) * 100)) if len(l) == 1 else None


def kalem_durum(s):
    ad = str(s.get('orderItemStatusName') or '')
    kod = s.get('orderItemStatus')
    if re.search(r'iptal', ad, re.I):
        return 'iptal', ad
    if re.search(r'iade|talep', ad, re.I):
        return 'iade', ad
    return GRUP.get(kod, 'diger'), ad or DURUM_AD.get(kod, str(kod))


def siparis_cevir(o, bas, bit, esl, kesilen):
    no = str(o.get('orderNumber') or '').strip()
    try:
        siparis_t = dt.datetime.strptime(str(o.get('orderDate') or '')[:16], '%Y-%m-%d %H:%M').replace(tzinfo=TR)
    except ValueError:
        return None, '%s: sipariş tarihi okunamadı' % no
    if not (bas.date() <= siparis_t.date() <= bit.date()):
        return None, None
    sorun, bilgi, kalemler, gruplar, iade, iptal_var = [], [], [], [], False, False
    kargo_ad, pz_ind = '', 0
    for s in o.get('items') or []:
        grup, durum_ad = kalem_durum(s)
        gruplar.append(grup)
        if grup == 'iptal':
            iptal_var = True
            continue                              # iptal edilen kalem faturaya girmez
        if grup == 'iade':
            iade = True
        if grup == 'diger':
            sorun.append('bilinmeyen kalem durumu: %s' % durum_ad)
        kod, pz_kod = dia_kodu(s, esl)
        adet = int(s.get('quantity') or 1)
        top, satis, ind = para(s.get('totalPrice')), para(s.get('salePrice')), para(s.get('discountAmount')) or 0
        ad = tek((s.get('product') or {}).get('name'))
        if top is None or satis is None:
            sorun.append('kalem tutarı okunamadı (%s)' % ad[:40])
            top = top or 0
        elif abs(top - (satis * adet - ind)) > max(adet, 2):
            sorun.append('tutar doğrulanamadı (totalPrice %s, fiyat×adet−indirim %s) (%s)' % (tl(top), tl(satis * adet - ind), ad[:40]))
        pzi = pz_indirim(s.get('discountDescription'))
        if pzi is None or pzi >= max(top, 1):
            sorun.append('Pazarama indirimi okunamadı (%s)' % str(s.get('discountDescription'))[:60])
        else:
            top -= pzi
            pz_ind += pzi
        if not kod:
            sorun.append('satıcı stok kodu yok (%s)' % ad[:40])
        m = re.search(r'\b(XS|S|M|L|XL|XXL)\s*Beden', ad, re.I)
        beden = m.group(1).upper() if m else ''
        if beden and beden not in BEDENLER:
            sorun.append('tanımlı olmayan beden: ' + beden)
        kalemler.append({'stok': kod, 'tyStok': '' if kod == pz_kod else pz_kod, 'adet': str(adet),
                         'beden': BEDENLER.get(beden), 'bedenAd': beden, 'faturalanacakK': top})
        kargo_ad = kargo_ad or tek((s.get('cargo') or {}).get('companyName'))
    if not kalemler:
        return None, None
    toplam = sum(k['faturalanacakK'] for k in kalemler)
    if not iptal_var and pz_indirim(o.get('discountDescription')) != pz_ind:
        sorun.append('Pazarama indirimi siparişle kalemlerde farklı (%s)' % str(o.get('discountDescription'))[:60])
    esitle = None
    for k in kalemler:
        k['fiyat'] = birim_fiyat(k['faturalanacakK'], int(k['adet']))
    if len(kalemler) > 1 and any(k['faturalanacakK'] % int(k['adet']) for k in kalemler):
        esitle = tl(toplam)
    for k in kalemler:
        k['fiyatGiris'] = k['fiyat'].replace('.', '')
        k['aciklama'] = ''
        del k['faturalanacakK']
    kg = kargo_bul(kargo_ad, esl)
    if not kg:
        sorun.append('tanımlı olmayan kargo: ' + (kargo_ad or '(boş)'))
    sira = ['teslim', 'tasima', 'isleme', 'yeni']
    durum = next((d for d in sira if d in gruplar), gruplar[-1] if gruplar else 'diger')
    if durum != 'teslim':
        bilgi.append('Pazarama: ' + {'tasima': 'Kargoda', 'isleme': 'Hazırlanıyor', 'yeni': 'Yeni'}.get(durum, durum))
    fa = o.get('billingAddress') or {}
    sa = o.get('shipmentAddress') or {}
    vergi_no = re.sub(r'\D', '', str(fa.get('taxNumber') or ''))
    kurumsal = str(fa.get('invoiceType')) == '2' and len(vergi_no) in (10, 11)
    if str(fa.get('invoiceType')) == '2' and not kurumsal:
        sorun.append('kurumsal fatura istenmiş ama vergi numarası okunamadı')
    anahtar_no = 'PZ-' + no
    kurumsal_bilgi, kilit = None, ''
    if kurumsal:
        firma, vd = tek(fa.get('companyName')), tek(fa.get('taxOffice'))
        if not firma or (len(vergi_no) == 10 and not vd):
            kilit = 'Kurumsal sipariş: Pazarama\'da firma bilgisi eksik (ad "%s", vergi dairesi "%s") — elle kesin' % (firma, vd)
        elif any(firma.lower() in tek((s.get('product') or {}).get('name')).lower() or
                 (len(firma) > 25 and tek((s.get('product') or {}).get('name')).lower()[4:29] in firma.lower()) for s in o.get('items') or []):
            # 16.12.2026 (PZ-171811074): müşteri firma adına ürün adını yazmış; bu adla cari açılmasın
            kilit = 'Firma adı yerine ürün adı yazılmış (VKN %s, müşteri %s): doğru ünvanı öğrenip elle kesin' % (vergi_no, tek(o.get('customerName')))
        else:
            efat = fa.get('isEInvoiceObliged')
            efat = efat if isinstance(efat, bool) else None
            kurumsal_bilgi = {'unvan': firma, 'vkn': vergi_no, 'vergiDairesi': vd, 'eFatura': bool(efat), 'tyEFatura': efat,
                              'tur': 'Kuruluş' if len(vergi_no) == 10 else 'Şahıs'}
            kesik_no = str((kesilen.get(anahtar_no) or {}).get('faturaNo') or '')
            if kesik_no[:3] in ('STC', 'ETC'):
                kurumsal_bilgi['eFatura'] = kesik_no.startswith('STC')
            bilgi.append('Kurumsal: %s · VKN %s' % ('e-fatura (STC)' if kurumsal_bilgi['eFatura'] else 'e-arşiv (ETC)', vergi_no))
    if no in DIA_KESILMIS:
        kilit = "DİA'da elle kesilmiş (%s) — yeniden kesilmez" % DIA_KESILMIS[no]
    elif siparis_t.date() < BASLANGIC and no not in DIA_YOK and not kilit:
        kilit = ('Pazarama siparişi %s öncesi: DİA\'da elle kesilmiş olabilir — uygulamayla kesilmez' % BASLANGIC.strftime('%d.%m.%Y'))
    if iade:
        bilgi.append('Pazarama: iade/talep açılmış — kilitli')
    if iptal_var:
        bilgi.append('Pazarama: siparişte iptal edilen kalem var — tutarı kontrol edin')
    onceki = kesilen.get(anahtar_no)
    if onceki:
        bilgi.append('Daha önce kesildi' + (' (elle)' if onceki.get('elle') else '') + ': ' + str(onceki.get('faturaNo') or '-'))
    isim = tek(fa.get('nameSurname')) or tek(o.get('customerName'))
    if not isim:
        sorun.append('müşteri adı okunamadı')
    if kurumsal_bilgi:
        isim = kurumsal_bilgi['unvan']
    diger = []
    for x in (o.get('customerName'), sa.get('nameSurname'), fa.get('nameSurname')):
        x = tek(x)
        if x and x.lower() != isim.lower() and x.lower() not in [d.lower() for d in diger]:
            diger.append(x)
    adres = tek(fa.get('addressDetail'))
    mah = tek(fa.get('neighborhoodName'))
    if mah and mah.upper() not in adres.upper():
        adres = (mah + ' ' + adres).strip()
    tc = re.sub(r'\D', '', str(fa.get('identityNumber') or ''))
    cari_bilgi = {'adres': adres, 'il': tek(fa.get('cityName')), 'ilce': tek(fa.get('districtName')),
                  'postaKodu': str(fa.get('postalCode') or '').strip(), 'tc': tc if len(tc) == 11 else '11111111111',
                  'odemePlani': 'PAZARAMA'}
    return {
        'id': anahtar_no, 'siparisNo': anahtar_no, 'pazar': 'pz', 'pazarAd': 'Pazarama',
        'isim': isim, 'digerIsimler': diger, 'cariBilgi': cari_bilgi, 'eposta': str(o.get('customerEmail') or fa.get('customerEmail') or '').strip(),
        'cari': '', 'sehir': tek(fa.get('cityName') or sa.get('cityName')),
        'kalemler': kalemler, 'esitle': esitle, 'esitleGiris': esitle.replace('.', '') if esitle else None,
        'toplam': tl(toplam), 'kargo': kg['yaz'] if kg else '', 'kargoAd': kg['ad'] if kg else kargo_ad,
        'tarih': siparis_t.strftime('%d.%m.%Y'), 'sorun': sorun, 'bilgi': bilgi,
        'secili': False, 'uygun': not sorun and not bilgi,
        'kesildi': bool(onceki), 'elleKesildi': bool(onceki and onceki.get('elle')),
        'faturaVar': False, 'kurumsal': kurumsal, 'kurumsalBilgi': kurumsal_bilgi, 'tyDurum': 'iptal' if not [g for g in gruplar if g != 'iptal'] else durum,
        'kilit': ('Talep/iade açılmış sipariş: uygulamayla kesilmez' if iade else kilit),
        'iade': iade, 'pzSiparis': no, 'pzSiparisId': str(o.get('orderId') or ''), 'pzIndirim': tl(pz_ind),
    }, None


def calistir(bas, bit, klasor):
    if bit < bas:
        raise RuntimeError('Bitiş tarihi başlangıçtan önce olamaz')
    esl, kesilen = json_oku(klasor + '/eslestirme.json'), json_oku(klasor + '/kesilenler.json')
    tum = siparisler(bas, bit)
    try:
        with open(klasor + '/pazarama_son_yanit.json', 'w', encoding='utf-8') as f:
            json.dump(tum, f, ensure_ascii=False, indent=1)
    except OSError:
        pass
    cikti, hatalar = [], []
    for o in tum:
        try:
            s, sorun = siparis_cevir(o, bas, bit, esl, kesilen)
        except Exception as e:   # tek siparişin bozuk verisi listeyi düşürmesin
            s, sorun = None, '%s: %s' % (o.get('orderNumber'), e)
        if s:
            cikti.append(s)
        elif sorun:
            hatalar.append(sorun)
    if hatalar and not cikti:
        raise RuntimeError('Pazarama siparişleri okunamadı: ' + ', '.join(hatalar[:5]))
    OKUNAMAYAN[:] = hatalar
    cikti.sort(key=lambda o: (o['tarih'][6:], o['tarih'][3:5], o['tarih'][:2], o['isim']))
    return cikti


OKUNAMAYAN = []


if __name__ == '__main__':
    try:
        _l = calistir(tarih(sys.argv[1]), tarih(sys.argv[2]), sys.argv[3])
        if OKUNAMAYAN:
            _l = {'liste': _l, 'uyari': "Pazarama'da %d sipariş okunamadı, listede YOK: %s%s" % (
                len(OKUNAMAYAN), ', '.join(OKUNAMAYAN[:8]), ' …' if len(OKUNAMAYAN) > 8 else '')}
        print(json.dumps(_l, ensure_ascii=False))
    except Exception as e:
        print(json.dumps({'hata': str(e)}, ensure_ascii=False))
