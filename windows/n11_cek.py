"""N11 Satıcı API'sinden siparişleri çekip DİA Fatura sipariş listesine çevirir.

Kullanım: python3 -I n11_cek.py <başlangıç GG.AA.YYYY> <bitiş GG.AA.YYYY> <klasör>
  klasör: eslestirme.json ve kesilenler.json'un bulunduğu yer.
Çıktı (stdout): JSON liste (pencere tablosunun beklediği biçim, trendyol_cek.py / hepsiburada_cek.py ile aynı).
Hata olursa {"hata": "..."}.

API bilgileri Mac'te Anahtar Zinciri'nden, Windows'ta Kimlik Bilgisi Yöneticisi'nden okunur: servis "DIA Fatura N11", hesaplar: appKey, appSecret.
Yalnızca okuma (GET) yapılır; N11'de hiçbir şey değiştirilmez.

Akış (N11 REST API, 23.10.2026'da araştırıldı; resmi alan listesi herkese açık değildi, bu yüzden alanlar
Hepsiburada betiğindeki gibi birden çok olası adla ve büyük/küçük harf fark etmeden okunur):
  GET https://api.n11.com/rest/delivery/v1/shipmentPackages  (başlıklar: appkey, appsecret)
  - Tarih filtresi (startDate/endDate, ms) paketin SON DEĞİŞTİĞİ tarihe göre; en fazla 15 günlük pencere
    (sessizce kısaltılır), size en fazla 100 (sessizce kısaltılır), sayfalama page/size + totalPages.
  - Bu yüzden başlangıçtan bugüne 14 günlük dilimlerle çekilir, sipariş tarihine göre süzme sonra yapılır.
  - Sipariş tarihi yanıtta ayrı alan değil: packageHistories içindeki "Created" kaydından alınır.
Fatura tutarı güvenliği: kalem tutarı iki ayrı alandan hesaplanıp karşılaştırılır; tutmazsa sipariş "sorunlu" olur
ve kesilmez (alan anlamı doğrulanana kadar yanlış tutarlı fatura kesilmesin diye).
Son yanıtlar klasördeki n11_son_yanit.json'a yazılır (doğrulama için).
"""
import concurrent.futures as cf
import datetime as dt
import gzip
import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

SERVIS = 'DIA Fatura N11'
ADRES = 'https://api.n11.com/rest/delivery/v1/shipmentPackages'
GUN_PARCA = 14          # N11 en fazla 15 günlük pencere kabul ediyor
SAYFA = 100
TR = dt.timezone(dt.timedelta(hours=3))
BEDENLER = {'S': 0, 'M': 1, 'L': 2, 'XL': 3}
# Varsayılan kargo eşlemesi (hepsiburada_cek.py ile aynı DİA kısaltmaları). Diğerleri eslestirme.json içindeki
# "kargo" bölümünden: {"yurtiçi": {"yaz": "...", "ad": "..."}}
KARGO = {'hepsijet': {'yaz': 'hepsi', 'ad': 'HepsiJET'}, 'sürat': {'yaz': 'sür', 'ad': 'Sürat Kargo'},
         'surat': {'yaz': 'sür', 'ad': 'Sürat Kargo'}, 'aras': {'yaz': 'ar', 'ad': 'Aras Kargo'},
         'trendyol': {'yaz': 't', 'ad': 'Trendyol Express'}}
DURUM_AD = {'Created': 'Yeni', 'Picking': 'Hazırlanıyor', 'Shipped': 'Kargoda', 'Delivered': 'Teslim edildi',
            'Cancelled': 'İptal edildi', 'UnSupplied': 'Tedarik edilemedi', 'Claimed': 'Talep açılmış',
            'Returned': 'İade edildi', 'UnDelivered': 'Teslim edilemedi'}
# 07.12.2026 (kullanıcı: "N11 de diğerleri gibi aynı olsun, farkı kalmasın"): N11 kurumsalı da Trendyol/Hepsiburada kurallarıyla
# kesilir. Bu tarihten önceki N11 kurumsalları DİA'da ELLE kesildi (uygulama kilitliyordu): N11'de faturası görünmese de kesilmiş
# olabilir → uygulamayla kesilmez (çift fatura kesmektense dur). Hepsiburada'daki KURUMSAL_BASLANGIC ile aynı mantık.
KURUMSAL_BASLANGIC = dt.date(2026, 12, 8)
GRUP = {'Created': 'yeni', 'Picking': 'isleme', 'Shipped': 'tasima', 'Delivered': 'teslim', 'UnDelivered': 'yeniden',
        'Cancelled': 'iptal', 'UnSupplied': 'iptal', 'Returned': 'iptal', 'Claimed': 'iptal'}


def _sifre_oku(servis, hesap):
    # Mac: Anahtar Zinciri; Windows: Kimlik Bilgisi Yöneticisi (keyring). Servis/hesap adları ikisinde aynı.
    if sys.platform == 'win32':
        import types
        try:
            import keyring
            v = keyring.get_password(servis, hesap)
        except Exception:
            v = None
        return types.SimpleNamespace(returncode=0 if v else 1, stdout=v or '')
    return subprocess.run(['/usr/bin/security', 'find-generic-password', '-s', servis, '-a', hesap, '-w'],
                          capture_output=True, text=True)


def anahtar(hesap):
    r = _sifre_oku(SERVIS, hesap)
    if r.returncode != 0:
        raise RuntimeError('N11 API bilgileri girilmemiş. Pazaryeri olarak N11 seçiliyken "Ayarlar"a basıp girin.')
    return r.stdout.strip()


def tarih(s):
    return dt.datetime.strptime(s, '%d.%m.%Y').replace(tzinfo=TR)


def yanit_oku(req, sure=25):
    """Toplam süre sınırıyla gövde okur (trendyol_cek.py'deki takılma sorununa karşı); yanıt gzip istenir.
    17.11.2026: N11 ara ara 8 sn'den yavaş yanıt veriyor, 8 sn sınırıyla çekme hiç bitmiyordu → 25 sn."""
    req.add_header('Accept-Encoding', 'gzip')
    bas = time.monotonic()
    with urllib.request.urlopen(req, timeout=sure) as r:
        parcalar = []
        while True:
            p = r.read(65536)
            if not p:
                break
            parcalar.append(p)
            if time.monotonic() - bas > sure:
                raise TimeoutError('yanıt çok yavaş geliyor')
        govde = b''.join(parcalar)
        if (r.headers.get('Content-Encoding') or '').lower() == 'gzip':
            govde = gzip.decompress(govde)
        return govde


class Baglanti:
    def __init__(self):
        self.key = anahtar('appKey')
        self.secret = anahtar('appSecret')

    def istek(self, params):
        url = ADRES + '?' + urllib.parse.urlencode(params)
        req = urllib.request.Request(url, headers={'appkey': self.key, 'appsecret': self.secret,
                                                   'Accept': 'application/json'})
        for deneme in range(4):
            try:
                govde = yanit_oku(req).decode('utf-8')
                return json.loads(govde) if govde.strip() else None
            except urllib.error.HTTPError as e:
                ayrinti = e.read().decode('utf-8', 'replace')[:300]
                if e.code in (401, 403) or 'authenticationFailed' in ayrinti:
                    raise RuntimeError('N11 API bilgileri kabul edilmedi (' + str(e.code) + '). App Key ve App Secret\'ı '
                                       'Ayarlar\'dan kontrol edin; N11 mağaza panelinde API anahtarının etkin olduğundan emin olun.')
                if e.code in (429, 500, 502, 503, 504) and deneme < 3:   # yoğunluk / geçici sunucu hatası
                    time.sleep(3 * (deneme + 1))
                    continue
                raise RuntimeError('N11 API hatası: ' + str(e.code) + ' ' + ayrinti)
            except OSError as e:   # bağlantı hatası, zaman aşımı, yarıda kesilen yanıt: artan aralıkla yeniden dene
                if deneme < 3:
                    time.sleep(2 * (deneme + 1))
                    continue
                raise RuntimeError('N11\'e bağlanılamadı ya da yanıt çok yavaş (4 deneme): ' + str(getattr(e, 'reason', e)))


# ---------- esnek alan okuma (hepsiburada_cek.py ile aynı) ----------
def _bul(d, ad):
    if not isinstance(d, dict):
        return None
    if ad in d:
        return d[ad]
    k = ad.lower()
    for a, v in d.items():
        if a.lower() == k:
            return v
    return None


def al(d, *yollar, varsayilan=None):
    """al(d, 'billingAddress.fullName', 'customerFullName') → ilk dolu değer. Büyük/küçük harf fark etmez."""
    for yol in yollar:
        v = d
        for parca in yol.split('.'):
            v = _bul(v, parca)
            if v is None:
                break
        if v not in (None, '', []):
            return v
    return varsayilan


def var_mi(d, *adlar):
    return any(_bul(d, a) is not None for a in adlar)


def kurus(v):
    if isinstance(v, dict):
        v = al(v, 'amount', 'value')
    try:
        return int(round(float(v or 0) * 100))
    except (TypeError, ValueError):
        return 0


def liste_ici(v):
    if isinstance(v, list):
        return v
    for a in ('content', 'items', 'data', 'shipmentPackages', 'packages'):
        x = _bul(v, a)
        if isinstance(x, list):
            return x
    return []


def tarih_oku(v):
    if not v:
        return None
    if isinstance(v, (int, float)):
        return dt.datetime.fromtimestamp(v / (1000 if v > 1e11 else 1), TR)
    s = str(v).strip().replace('Z', '+00:00')
    s = re.sub(r'(\.\d{6})\d+', r'\1', s)
    for f in (None, '%d.%m.%Y %H:%M:%S', '%d.%m.%Y %H:%M', '%d.%m.%Y'):
        try:
            t = dt.datetime.fromisoformat(s) if f is None else dt.datetime.strptime(s, f)
            return t.astimezone(TR) if t.tzinfo else t.replace(tzinfo=TR)
        except ValueError:
            continue
    return None


# ---------- çekme ----------
def paketler(b, bas):
    """Başlangıçtan bugüne 14 günlük dilimlerle çeker. Durum filtresi verilmeyince tüm durumlar gelir (23.10.2026'da
    doğrulandı: filtresiz 27 = Picking 4 + Shipped 4 + Delivered 19). Paket kimliğine göre tekilleştirilir."""
    son = dt.datetime.now(TR) + dt.timedelta(days=1)
    dilimler, t = [], bas
    while t < son:
        t2 = min(t + dt.timedelta(days=GUN_PARCA), son)
        dilimler.append((t, t2))
        t = t2
    def getir(dilim):
        t1, t2 = dilim
        sonuc, sayfa = [], 0
        while True:
            p = {'startDate': int(t1.timestamp() * 1000), 'endDate': int(t2.timestamp() * 1000) - 1,
                 'page': sayfa, 'size': SAYFA}
            v = b.istek(p)
            sonuc.extend(liste_ici(v))
            sayfa += 1
            if sayfa >= int(al(v, 'totalPages') or 0) or sayfa > 200:
                break
        return sonuc
    tekil = {}
    with cf.ThreadPoolExecutor(max_workers=2) as ex:   # N11'i aynı anda çok istekle yormamak için 2
        for parca in ex.map(getir, dilimler):
            for p in parca:
                kimlik = str(al(p, 'id', 'shipmentPackageId', 'packageId') or '') or json.dumps(p, sort_keys=True)[:200]
                tekil[kimlik] = p
    return list(tekil.values())


# ---------- DİA'ya çeviri (trendyol_cek.py / hepsiburada_cek.py ile aynı kurallar) ----------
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


def dia_kodu(kalem, esl):
    n = str(al(kalem, 'stockCode', 'merchantSku', 'sellerStockCode') or '').strip()
    cev = {k.upper().replace(' ', ''): v for k, v in (esl.get('stok') or {}).items()}
    return cev.get(n.upper().replace(' ', ''), n), n


def kargo_bul(ad, esl):
    tablo = dict(KARGO)
    tablo.update({k.lower(): v for k, v in (esl.get('kargo') or {}).items()})
    for anahtar_, v in tablo.items():
        if anahtar_ in ad.lower():
            return v
    return None


def kalem_tutari(s, adet):
    """Kalemin faturalanacak tutarı (kuruş) ve bir uyarı (varsa).
    Birincil: sellerInvoiceAmount (satıcının faturalayacağı tutar, kalem toplamı). İkincil: birim fiyat × adet − satıcı
    indirimi. İkisi de varsa karşılaştırılır; tutmazsa alan anlamı belirsiz demektir → uyarı (sipariş kesilmez)."""
    fatura = kurus(al(s, 'sellerInvoiceAmount')) if var_mi(s, 'sellerInvoiceAmount') else None
    birim = kurus(al(s, 'price', 'listPrice')) if var_mi(s, 'price', 'listPrice') else None
    hesap = None
    if birim is not None:
        indirim = kurus(al(s, 'totalSellerDiscountPrice', 'sellerDiscount')) if var_mi(s, 'totalSellerDiscountPrice', 'sellerDiscount') else 0
        hesap = birim * adet - indirim
    if fatura is not None and hesap is not None and abs(fatura - hesap) > max(adet, 2):
        return fatura, f'tutar doğrulanamadı (sellerInvoiceAmount {tl(fatura)}, fiyat×adet−indirim {tl(hesap)})'
    if fatura is not None:
        return fatura, None
    if hesap is not None:
        return hesap, None
    return 0, 'kalem tutarı okunamadı'


def siparis_cevir(no, pk, bas, bit, esl, kesilen):
    """pk: bu siparişin paketleri (N11'de bir sipariş birden çok pakete bölünebilir)"""
    ilk = pk[0]
    # Yanıtta orderDate yok (23.10.2026'da gerçek yanıtla görüldü): sipariş tarihi packageHistories içindeki ilk
    # "Created" kaydı. Geçmiş boşsa olası doğrudan alanlara bakılır.
    siparis_t = None
    for p in pk:
        olusma = [tarih_oku(al(h, 'createdDate')) for h in al(p, 'packageHistories', varsayilan=[])
                  if str(al(h, 'status') or '') == 'Created']
        siparis_t = siparis_t or min((t for t in olusma if t), default=None) or \
            tarih_oku(al(p, 'orderDate', 'createdDate', 'creationDate', 'orderCreateDate'))
    if siparis_t is None:
        return None, 'sipariş tarihi okunamadı'
    if not (bas.date() <= siparis_t.date() <= bit.date()):
        return None, None
    sorun, bilgi, kalemler = [], [], []
    durumlar = [str(al(p, 'shipmentPackageStatus', 'status') or '') for p in pk]
    for p, pdurum in zip(pk, durumlar):
        if pdurum in ('Cancelled', 'UnSupplied'):
            continue                                    # iptal edilen paketin kalemleri faturaya girmez
        for s in al(p, 'lines', 'items', 'orderLines', varsayilan=[]):
            kod, n11_kod = dia_kodu(s, esl)
            adet = int(al(s, 'quantity') or 1)
            net, uyari = kalem_tutari(s, adet)
            ad = str(al(s, 'productName', 'name') or '')
            if uyari:
                sorun.append(uyari + (' (' + ad[:40] + ')' if ad else ''))
            if not kod:
                sorun.append('satıcı stok kodu yok (' + ad[:40] + ')')
            m = re.search(r'\b(XS|S|M|L|XL|XXL)\s*Beden', ad, re.I)
            beden = m.group(1).upper() if m else ''
            if beden and beden not in BEDENLER:
                sorun.append('tanımlı olmayan beden: ' + beden)
            kalemler.append({'stok': kod, 'tyStok': '' if kod == n11_kod else n11_kod, 'adet': str(adet),
                             'beden': BEDENLER.get(beden), 'bedenAd': beden, 'faturalanacakK': net})
    if not kalemler:
        return None, None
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
    kargo_ad = str(next((al(p, 'cargoProviderName', 'shipmentCompanyName', 'cargoCompany') for p in pk
                         if al(p, 'cargoProviderName', 'shipmentCompanyName', 'cargoCompany')), '') or '')
    kg = kargo_bul(kargo_ad, esl)
    if not kg:
        sorun.append('tanımlı olmayan kargo: ' + (kargo_ad or '(boş)'))
    durum = 'Delivered' if 'Delivered' in durumlar else next((d for d in durumlar if d not in ('Cancelled', 'UnSupplied')), durumlar[-1])
    if durum != 'Delivered':
        bilgi.append('N11: ' + DURUM_AD.get(durum, durum))
    fa = al(ilk, 'billingAddress') or {}
    vergi_no = re.sub(r'\D', '', str(al(fa, 'taxId', 'taxNumber') or al(ilk, 'taxId') or ''))
    kurumsal = len(vergi_no) == 10               # 10 hane = VKN (şirket); 11 hane TCKN = şahıs, e-arşiv kesilir
    # 07.12.2026: Hepsiburada'daki gibi kurumsalBilgi kurulur (ünvan = fatura adresindeki ad, VKN, vergi dairesi). N11'de
    # e-fatura mükellefi bilgisi yok → STC/ETC kararı DİA'nın (TÜRMOB + posta kutusu). Bilgi eksikse eskisi gibi kilitli.
    kurumsal_bilgi, kurumsal_kilit = None, ''
    anahtar_no_ = 'N11-' + no
    if kurumsal:
        firma = ' '.join(str(al(fa, 'companyName', 'title', 'fullName', 'name') or '').split())
        vd = ' '.join(str(al(fa, 'taxHouse', 'taxOffice') or al(ilk, 'taxOffice') or '').split())
        if not firma or not vd:
            kurumsal_kilit = 'Kurumsal sipariş: N11\'de firma bilgisi eksik (ad "%s", vergi dairesi "%s") — elle kesin' % (firma, vd)
        else:
            kurumsal_bilgi = {'unvan': firma, 'vkn': vergi_no, 'vergiDairesi': vd, 'eFatura': False, 'tyEFatura': None, 'tur': 'Kuruluş'}
            if siparis_t.date() < KURUMSAL_BASLANGIC:
                kurumsal_kilit = ('Kurumsal sipariş %s öncesi: DİA\'da elle kesilmiş olabilir — uygulamayla kesilmez'
                                  % KURUMSAL_BASLANGIC.strftime('%d.%m.%Y'))
            kesik_no = str((kesilen.get(anahtar_no_) or {}).get('faturaNo') or '')
            if kesik_no[:3] in ('STC', 'ETC'):
                kurumsal_bilgi['eFatura'] = kesik_no.startswith('STC')
            bilgi.append('Kurumsal: %s · VKN %s' % (('e-fatura (STC)' if kurumsal_bilgi['eFatura'] else 'e-arşiv (ETC)')
                                                    if kesik_no[:3] in ('STC', 'ETC') else 'STC/ETC kararı DİA\'da', vergi_no))
    n11_fatura = any(al(p, 'invoiceLink') or al(p, 'invoiceDate') for p in pk)
    if n11_fatura:
        bilgi.append("N11'de faturası var")
    iade = any(al(p, 'isReturned') is True for p in pk)
    # Talep açılmış (Claimed) ya da iade (Returned) olan paket/kalem varsa da kilitlenir (17.11.2026, kullanıcı kararı:
    # yanlış/kusurlu gönderim talepli siparişlere fatura kesilmez). Önceden bir paket teslim edilmişse diğerindeki talep
    # görülmüyordu.
    talep_durum = {'Claimed', 'Returned', 'UnDeliveredAndReturned'}
    talep = any(d in talep_durum for d in durumlar) or any(
        str(al(s, 'orderItemLineItemStatusName', 'status') or '') in talep_durum
        for p in pk for s in al(p, 'lines', 'items', 'orderLines', varsayilan=[]))
    if iade:
        bilgi.append('N11: iade edilmiş — kilitli')
    elif talep:
        bilgi.append('N11: talep/iade açılmış — kilitli')
        iade = True
    anahtar_no = 'N11-' + no
    onceki = kesilen.get(anahtar_no)
    if onceki:
        bilgi.append('Daha önce kesildi' + (' (elle)' if onceki.get('elle') else '') + ': ' + str(onceki.get('faturaNo') or '-'))
    isim = ' '.join(str(al(fa, 'fullName', 'name') or al(ilk, 'customerfullName', 'customerFullName') or '').split())
    eposta = str(al(ilk, 'customerEmail', 'email') or '').strip()
    sehir = str(al(fa, 'city') or al(ilk, 'shippingAddress.city') or '').strip()
    if not isim:
        sorun.append('müşteri adı okunamadı')
    if kurumsal_bilgi:
        isim = kurumsal_bilgi['unvan']   # kurumsalda cari ünvanı fatura bilgisindeki ad (Hepsiburada'daki gibi)
    iptal_var = any(d in ('Cancelled', 'UnSupplied') for d in durumlar)
    if iptal_var:
        bilgi.append('N11: pakette iptal edilen kalem var — tutarı kontrol edin')
    # Cari bu adla bulunamazsa denenecek diğer adlar: müşteri ve teslimat adresindeki kişi (12.11.2026)
    diger = []
    for x in (al(ilk, 'customerfullName', 'customerFullName'), al(ilk, 'shippingAddress.fullName', 'shippingAddress.name')):
        x = ' '.join(str(x or '').split())
        if x and x.lower() != isim.lower() and x.lower() not in [d.lower() for d in diger]:
            diger.append(x)
    # DİA'da cari yoksa yeni cari açmak için (17.11.2026). N11'de district = ilçe, neighborhood = mahalle, tcId = TC (doluysa)
    ac_adres = ' '.join(str(al(fa, 'address') or '').split())
    mahalle = ' '.join(str(al(fa, 'neighborhood') or '').split())
    if mahalle and mahalle.upper() not in ac_adres.upper():
        ac_adres = (mahalle + ' ' + ac_adres).strip()
    tc = re.sub(r'\D', '', str(al(fa, 'tcId') or ''))
    cari_bilgi = {'adres': ac_adres, 'il': ' '.join(str(al(fa, 'city') or '').split()), 'ilce': ' '.join(str(al(fa, 'district') or '').split()),
                  'postaKodu': str(al(fa, 'postalCode') or '').strip(), 'tc': tc if len(tc) == 11 else '11111111111', 'odemePlani': 'N11'}
    return {
        'id': anahtar_no, 'siparisNo': anahtar_no, 'pazar': 'n11', 'pazarAd': 'N11',
        'isim': isim, 'digerIsimler': diger, 'cariBilgi': cari_bilgi, 'eposta': eposta, 'cari': '', 'sehir': sehir,
        'kalemler': kalemler, 'esitle': esitle, 'esitleGiris': esitle.replace('.', '') if esitle else None,
        'toplam': tl(toplam), 'kargo': kg['yaz'] if kg else '', 'kargoAd': kg['ad'] if kg else kargo_ad,
        'tarih': siparis_t.strftime('%d.%m.%Y'), 'sorun': sorun, 'bilgi': bilgi,
        'secili': False, 'uygun': not sorun and not bilgi,
        'kesildi': bool(onceki), 'elleKesildi': bool(onceki and onceki.get('elle')),
        'faturaVar': n11_fatura, 'kurumsal': kurumsal, 'kurumsalBilgi': kurumsal_bilgi, 'tyDurum': GRUP.get(durum, 'diger'),
        'kilit': (('Talep/iade açılmış sipariş' if talep else 'İade edilmiş sipariş') + ': uygulamayla kesilmez') if iade else kurumsal_kilit,
        'iade': iade, 'n11Siparis': no,   # N11'e fatura linki gönderirken orderNumber
    }, None


def calistir(bas, bit, klasor):
    if bit < bas:
        raise RuntimeError('Bitiş tarihi başlangıçtan önce olamaz')
    b = Baglanti()
    esl, kesilen = json_oku(klasor + '/eslestirme.json'), json_oku(klasor + '/kesilenler.json')
    tum = paketler(b, bas)
    gruplar = {}
    for p in tum:
        no = str(al(p, 'orderNumber', 'orderNo') or '').strip()
        if no:
            gruplar.setdefault(no, []).append(p)
    try:   # doğrulama için son yanıtlar (yalnızca bu bilgisayarda)
        with open(klasor + '/n11_son_yanit.json', 'w', encoding='utf-8') as f:
            json.dump(gruplar, f, ensure_ascii=False, indent=1)
    except OSError:
        pass
    cikti, hatalar = [], []
    for no, pk in gruplar.items():
        o, sorun = siparis_cevir(no, pk, bas, bit, esl, kesilen)
        if o:
            cikti.append(o)
        elif sorun:
            hatalar.append(no + ': ' + sorun)
    if hatalar and not cikti:
        raise RuntimeError('N11 siparişleri okunamadı: ' + ', '.join(hatalar[:5]))
    OKUNAMAYAN[:] = hatalar   # 19.11.2026: önceden bunlar listeden sessizce düşüyordu
    cikti.sort(key=lambda o: (o['tarih'][6:], o['tarih'][3:5], o['tarih'][:2], o['isim']))
    return cikti


OKUNAMAYAN = []


if __name__ == '__main__':
    try:
        _l = calistir(tarih(sys.argv[1]), tarih(sys.argv[2]), sys.argv[3])
        if OKUNAMAYAN:
            _l = {'liste': _l, 'uyari': "N11'de %d sipariş okunamadı, listede YOK: %s%s" % (
                len(OKUNAMAYAN), ', '.join(OKUNAMAYAN[:8]), ' …' if len(OKUNAMAYAN) > 8 else '')}
        print(json.dumps(_l, ensure_ascii=False))
    except Exception as e:  # pencerede gösterilecek
        print(json.dumps({'hata': str(e)}, ensure_ascii=False))
