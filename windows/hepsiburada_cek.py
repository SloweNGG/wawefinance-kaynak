"""Hepsiburada Satıcı API'sinden siparişleri çekip DİA Fatura sipariş listesine çevirir.

Kullanım: python3 -I hepsiburada_cek.py <başlangıç GG.AA.YYYY> <bitiş GG.AA.YYYY> <klasör>
  klasör: eslestirme.json ve kesilenler.json'un bulunduğu yer.
Çıktı (stdout): JSON liste (pencere tablosunun beklediği biçim, trendyol_cek.py ile aynı). Hata olursa {"hata": "..."}.

API bilgileri Mac'te Anahtar Zinciri'nden, Windows'ta Kimlik Bilgisi Yöneticisi'nden okunur: servis "DIA Fatura Hepsiburada",
  hesaplar: merchantId, servisAnahtari, kullaniciAdi (User-Agent olarak gönderilir).
Yalnızca okuma (GET) yapılır; Hepsiburada'da hiçbir şey değiştirilmez.

Akış (developers.hepsiburada.com, Sipariş Entegrasyonu, 20.10.2026'da okundu):
  1) /packages/merchantid/{id}/delivered ve /shipped: teslim edilen / kargoya verilen paketler
     (yalnızca son 1 ay; limit en fazla 50; her pakette orderNumber ve hasInvoice var).
  2) /orders/merchantid/{id}/ordernumber/{no}: siparişin kalemleri, fatura adresi (isim, e-posta, şehir), kargo.
Detay yanıtının alan adları belgelerde tam yazmadığı için alanlar birden çok olası adla ve büyük/küçük harf
fark etmeden okunur; son yanıtlar klasördeki hb_son_yanit.json'a yazılır (doğrulama için).
"""
import base64
import concurrent.futures as cf
import datetime as dt
import gzip
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

SERVIS = 'DIA Fatura Hepsiburada'
KOK = 'https://oms-external.hepsiburada.com'
SAYFA = 50
TR = dt.timezone(dt.timedelta(hours=3))
BEDENLER = {'S': 0, 'M': 1, 'L': 2, 'XL': 3}
# Varsayılan kargo eşlemesi: Hepsiburada'daki ad (küçük harf, içinde geçen) → DİA kargo alanına yazılacak kısaltma ve DİA'daki ad.
# Diğerleri eslestirme.json içindeki "kargo" bölümünden: {"hepsijet": {"yaz": "...", "ad": "..."}}
# DİA'da denendi (20.10.2026): "hepsi"→HEPSİJET, "sür"→SÜRAT KARGO, "ar"→ARAS KARGO
KARGO = {'hepsijet': {'yaz': 'hepsi', 'ad': 'HepsiJET'}, 'sürat': {'yaz': 'sür', 'ad': 'Sürat Kargo'},
         'surat': {'yaz': 'sür', 'ad': 'Sürat Kargo'}, 'aras': {'yaz': 'ar', 'ad': 'Aras Kargo'},
         'trendyol': {'yaz': 't', 'ad': 'Trendyol Express'}}
DURUM_AD = {'Delivered': 'Teslim edildi', 'InTransit': 'Kargoda', 'Packaged': 'Paketlendi', 'Open': 'Açık',
            'CancelledByMerchant': 'Satıcı iptali', 'CancelledByCustomer': 'Müşteri iptali', 'CancelledBySap': 'İptal',
            'ClaimCreated': 'Talep açılmış', 'Undelivered': 'Teslim edilemedi'}
GRUP = {'Delivered': 'teslim', 'InTransit': 'tasima', 'Packaged': 'isleme', 'Open': 'yeni', 'Undelivered': 'yeniden',
        'CancelledByMerchant': 'iptal', 'CancelledByCustomer': 'iptal', 'CancelledBySap': 'iptal', 'ClaimCreated': 'iptal'}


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
        raise RuntimeError('Hepsiburada API bilgileri girilmemiş. Pazaryeri olarak Hepsiburada seçiliyken "Ayarlar"a basıp girin.')
    return r.stdout.strip()


def tarih(s):
    return dt.datetime.strptime(s, '%d.%m.%Y').replace(tzinfo=TR)


def yanit_oku(req, sure=8):
    """İsteği gönderir, yanıt gövdesini toplam süre sınırıyla okur. Trendyol bazen başlığı hemen gönderip gövdeyi
    göndermeden bekliyor (21.10.2026 ölçümü: ~10 istekte 1; normal istek 0,5-1 sn). Eskiden okuma her parça için ayrı
    zaman aşımına baktığından dakikalarca asılı kalıyordu. Şimdi toplam 8 sn'yi geçerse TimeoutError verir; çağıran
    yeniden dener. Yanıt gzip istenir: aktarılan veri ~10'da 1'e iner, takılma ihtimali azalır."""
    req.add_header('Accept-Encoding', 'gzip')
    bas = time.monotonic()
    with urllib.request.urlopen(req, timeout=8) as r:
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
        self.merchant = anahtar('merchantId')
        self.kimlik = base64.b64encode((self.merchant + ':' + anahtar('servisAnahtari')).encode()).decode()
        self.ua = anahtar('kullaniciAdi')

    def istek(self, yol, params=None):
        url = KOK + yol + ('?' + urllib.parse.urlencode(params) if params else '')
        req = urllib.request.Request(url, headers={'Authorization': 'Basic ' + self.kimlik, 'User-Agent': self.ua,
                                                   'Accept': 'application/json'})
        for deneme in range(4):
            try:
                govde = yanit_oku(req).decode('utf-8')
                return json.loads(govde) if govde.strip() else None
            except urllib.error.HTTPError as e:
                if e.code in (401, 403):
                    raise RuntimeError('Hepsiburada API bilgileri kabul edilmedi (' + str(e.code) + '). Merchant ID, Servis Anahtarı '
                                       've kullanıcı adını (User-Agent) Ayarlar\'dan kontrol edin.')
                if e.code == 404:
                    return None
                if e.code == 429 and deneme < 3:
                    time.sleep(2 + deneme * 2)
                    continue
                raise RuntimeError('Hepsiburada API hatası: ' + str(e.code) + ' ' + e.read().decode('utf-8', 'replace')[:200])
            except OSError as e:   # bağlantı hatası, zaman aşımı, yarıda kesilen yanıt: yeniden dene
                if deneme < 3:
                    time.sleep(2)
                    continue
                raise RuntimeError('Hepsiburada\'ya bağlanılamadı ya da yanıt çok yavaş (4 deneme): ' + str(getattr(e, 'reason', e)))


# ---------- esnek alan okuma ----------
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
    """al(d, 'invoice.address.email', 'email') → ilk dolu değer. Büyük/küçük harf fark etmez."""
    for yol in yollar:
        v = d
        for parca in yol.split('.'):
            v = _bul(v, parca)
            if v is None:
                break
        if v not in (None, '', []):
            return v
    return varsayilan


def tutar(v):
    """{'amount': 12.5, 'currency': 'TRY'} ya da 12.5 → kuruş"""
    if isinstance(v, dict):
        v = _bul(v, 'amount')
    try:
        return int(round(float(v or 0) * 100))
    except (TypeError, ValueError):
        return 0


def liste_ici(v):
    """Yanıt doğrudan liste ya da {items|data|content|packages: [...]} olabilir."""
    if isinstance(v, list):
        return v
    for a in ('items', 'data', 'content', 'packages', 'orders'):
        x = _bul(v, a)
        if isinstance(x, list):
            return x
    return []


def paketler(b, tur):
    sonuc, offset = [], 0
    while True:
        v = b.istek(f'/packages/merchantid/{b.merchant}/{tur}', {'offset': offset, 'limit': SAYFA})
        parca = liste_ici(v)
        sonuc.extend(parca)
        if len(parca) < SAYFA or offset > 5000:
            break
        offset += SAYFA
    return sonuc


def tarih_oku(v):
    if not v:
        return None
    if isinstance(v, (int, float)):
        return dt.datetime.fromtimestamp(v / (1000 if v > 1e11 else 1), TR)
    s = str(v).strip().replace('Z', '+00:00')
    s = re.sub(r'(\.\d{6})\d+', r'\1', s)          # .NET'in 7 haneli kesirli saniyesi
    for f in (None, '%d.%m.%Y %H:%M:%S', '%d.%m.%Y %H:%M', '%d.%m.%Y'):
        try:
            t = dt.datetime.fromisoformat(s) if f is None else dt.datetime.strptime(s, f)
            return t.astimezone(TR) if t.tzinfo else t.replace(tzinfo=TR)
        except ValueError:
            continue
    return None


# ---------- DİA'ya çeviri (trendyol_cek.py ile aynı kurallar) ----------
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
    hb = str(al(kalem, 'merchantSku', 'merchantSKU', 'stockCode') or '').strip()
    cev = {k.upper().replace(' ', ''): v for k, v in (esl.get('stok') or {}).items()}
    return cev.get(hb.upper().replace(' ', ''), hb), hb


def kargo_bul(ad, esl):
    tablo = dict(KARGO)
    tablo.update({k.lower(): v for k, v in (esl.get('kargo') or {}).items()})
    for anahtar_, v in tablo.items():
        if anahtar_ in ad.lower():
            return v
    return None


# Bireysel siparişte alıcı adı şirket gibiyse KONTROL EDİLECEK (trendyol_cek.py ile aynı kural; -I ile çalıştığı için kopya)
SIRKET_KELIMELERI = ['Ltd', 'Şti', 'A.Ş.', 'Anonim', 'Limited', 'Tic', 'San', 'Paz']
# Hepsiburada kurumsal siparişleri uygulamayla bu tarihte ve sonra VERİLEN siparişlerde kesilir (01.12.2026)
KURUMSAL_BASLANGIC = dt.date(2026, 12, 1)
# Bu tarihten önceki ama DİA'da KESİLMEDİĞİ doğrulanan siparişler (01.12.2026, salt okunur tarama: Fatura Listesi'nde isimle,
# Cari Kart Listesi'nde VKN/TC ile; hiçbirinde fatura yok). Kullanıcı "kesmek istiyorum" dedi: yalnız bunlarda tarih kilidi
# kalkar; talep, Hepsiburada'da faturası var ve KONTROL EDİLECEK kilitleri aynen geçerli. Diğer eski kurumsallar kilitli kalır.
DOGRULANMIS_ESKI = {
    '4325221167', '4180477790', '4874061428', '4251302884', '4539385227', '4595363167', '4480971967', '4542028135',
    '4730018461', '4428704549', '4071807746', '4803398269', '4197959972', '4603498663', '4203978821', '4555266738',
    '4164031906', '4637985078', '4089449299', '4710384544', '4783273527', '4291309005', '4116919065', '4337380012',
    '4415444119', '4726512025', '4764345398', '4203613050', '4344616725'}


def _buyuk(t):
    return str(t or '').replace('i', 'İ').replace('ı', 'I').upper()


def sirket_adi_mi(isim, kelimeler):
    duz = ' ' + re.sub(r'[\s.,;:/()\-]+', ' ', _buyuk(isim).replace('.', '')) + ' '
    for k in kelimeler or []:
        kk = re.sub(r'[\s.,;:/()\-]+', ' ', _buyuk(k).replace('.', '')).strip()
        if kk and (' %s ' % kk) in duz:
            return str(k)
    return ''


TALEP_SAYILMAZ = {'Cancelled', 'Rejected'}   # iptal edilen / satıcının reddettiği talep kilit nedeni değil


def talep_turleri(b):
    """Hepsiburada talepleri (GET /claims/merchantid/{m}, sayfa sayfa): {sipariş no: {talep türü, ...}}. Alınamazsa None.
    01.12.2026 (HAYATİ ÇELİK 4603498663): sipariş verisinde her talep türü kalemde "ClaimCreated" görünüyor; "Faturam
    gelmedi" (MissingInvoice) talebi iade sanılıp sipariş kilitleniyordu. Tür ancak bu listeden okunuyor."""
    try:
        d, off = {}, 0
        while off < 20000:
            p = b.istek(f'/claims/merchantid/{b.merchant}', {'offset': off, 'limit': 100}) or []
            if isinstance(p, dict):
                p = liste_ici(p)
            for x in p:
                if str(al(x, 'status') or '') in TALEP_SAYILMAZ:
                    continue
                d.setdefault(str(al(x, 'orderNumber') or '').strip(), set()).add(str(al(x, 'claimType') or '?'))
            if len(p) < 100:
                return d
            off += 100
        return d
    except Exception:
        return None


def siparis_cevir(no, det, pk, bas, bit, esl, kesilen, kontrol=None, kelimeler=None, talepler=None):
    """det: sipariş detayı yanıtı, pk: bu siparişin paket listesindeki kayıtları"""
    kontrol = kontrol or {}
    kelimeler = SIRKET_KELIMELERI if kelimeler is None else kelimeler
    # Detay yanıtı {orderNumber, ..., items: [...]} ya da doğrudan kalem listesi olabilir
    if isinstance(det, list):
        ust, kalemler_ham = {}, det
    else:
        ust = det or {}
        kalemler_ham = al(ust, 'items', 'lineItems', 'orderLines') or ([ust] if al(ust, 'merchantSku', 'sku') else [])
    ilk = kalemler_ham[0] if kalemler_ham else {}
    siparis_t = tarih_oku(al(ust, 'orderDate', 'createdDate') or al(ilk, 'orderDate'))
    if siparis_t is None:
        return None, 'sipariş tarihi okunamadı'
    if not (bas.date() <= siparis_t.date() <= bit.date()):
        return None, None
    sorun, bilgi, kalemler = [], [], []
    durumlar, talep = [], False
    # Yanlış/kusurlu gönderim talebinde Hepsiburada ürünün yenisini ayrı paketle gönderiyor: yeni kalemin oluşma nedeni
    # "ClaimRenewProductAccepted" (17.11.2026, Yaşar Çoban 4372228007). Müşteri tek ürün için bir kez ödedi: yeniden
    # gönderilen kalem faturaya girmez (kullanıcı kararı), asıl kalem kesilir; o kalemdeki talep yenisiyle çözüldüğü için
    # sipariş kilitlenmez. Yenisi gönderilmemiş talepler eskisi gibi kilitler.
    yenilenen = {}
    for s in kalemler_ham:
        if 'renew' in str(al(s, 'creationReason') or '').lower():
            k_ = str(al(s, 'merchantSku', 'sku') or '')
            yenilenen[k_] = yenilenen.get(k_, 0) + 1
    for s in kalemler_ham:
        durum = str(al(s, 'status') or '')
        durumlar.append(durum)
        if durum.startswith('Cancelled'):
            continue                                    # iptal edilen kalem faturaya girmez
        if 'renew' in str(al(s, 'creationReason') or '').lower():
            bilgi.append('Hepsiburada: %s yeniden gönderim (yanlış/kusurlu gönderim yerine) — faturaya girmez' % (al(s, 'merchantSku', 'sku') or ''))
            continue
        kod, hb_kod = dia_kodu(s, esl)
        adet = int(al(s, 'quantity') or 1)
        # Fiyat: unitPrice/totalPrice Hepsiburada'da İNDİRİMLER DÜŞÜLMÜŞ tutar (merchantDiscount ve hbDiscount ayrıca
        # bilgi olarak geliyor). Hepsiburada'nın KDV alanı da totalPrice üzerinden: 20.10.2026'da 177 kalemin hepsinde tuttu.
        # Bu yüzden faturalanacak tutar = totalPrice; indirim ayrıca düşülmez.
        birim = tutar(al(s, 'unitPrice', 'price'))
        net = tutar(al(s, 'totalPrice')) or birim * adet
        if not kod:
            sorun.append('satıcı stok kodu yok (' + str(al(s, 'productName', 'name') or al(s, 'sku', 'hbSku') or '')[:40] + ')')
        # Beden ürün adından ("... L Beden"); beden istemeyen bir üründe DİA penceresi açılmazsa kesim güvenle durur
        m = re.search(r'\b(XS|S|M|L|XL|XXL)\s*Beden', str(al(s, 'productName', 'name') or ''), re.I)
        beden = m.group(1).upper() if m else ''
        if beden and beden not in BEDENLER:
            sorun.append('tanımlı olmayan beden: ' + beden)
        k_ = str(al(s, 'merchantSku', 'sku') or '')
        if durum == 'ClaimCreated' and yenilenen.get(k_):
            yenilenen[k_] -= 1                            # talep yenisi gönderilerek çözülmüş: bu kalem kesilir
        elif durum == 'ClaimCreated' and talepler is not None and talepler.get(no) \
                and all(t == 'MissingInvoice' for t in talepler[no]):
            pass                                          # yalnız "Faturam gelmedi" talebi: iade değil, fatura kesilir (01.12.2026)
        elif durum == 'ClaimCreated':
            talep = True                                 # iade/talep açılmış: sipariş kilitlenir (kullanıcı kararı 20.10.2026)
            bilgi.append('Hepsiburada: iade/talep açılmış (' + kod + ') — kilitli')
        kalemler.append({'stok': kod, 'tyStok': '' if kod == hb_kod else hb_kod, 'adet': str(adet),
                         'beden': BEDENLER.get(beden), 'bedenAd': beden,
                         'birimK': birim, 'faturalanacakK': net, 'indirimK': 0})
    if not kalemler:
        return None, None
    toplam = sum(k['faturalanacakK'] for k in kalemler)
    esitle = None
    # Her kalem kendi indirimli birim fiyatıyla girilir. Adede tam bölünmeyen bir tutar varsa (kuruş yuvarlaması)
    # çok kalemli siparişte G.Toplamı Eşitle ile toplam Hepsiburada tutarına sabitlenir.
    for k in kalemler:
        k['fiyat'] = birim_fiyat(k['faturalanacakK'], int(k['adet']))
    if len(kalemler) > 1 and any(k['faturalanacakK'] % int(k['adet']) for k in kalemler):
        esitle = tl(toplam)
    for k in kalemler:
        k['fiyatGiris'] = k['fiyat'].replace('.', '')
        k['aciklama'] = ''
        for alan in ('birimK', 'faturalanacakK', 'indirimK'):
            del k[alan]
    kargo_ad = str(al(ilk, 'cargoCompanyModel.name', 'cargoCompany') or al(ust, 'cargoCompany') or
                   next((al(p, 'cargoCompany') for p in pk if al(p, 'cargoCompany')), '') or '')
    kg = kargo_bul(kargo_ad, esl)
    if not kg:
        sorun.append('tanımlı olmayan kargo: ' + (kargo_ad or '(boş)'))
    # Durum: paket listesinden (teslim/kargoda), yoksa kalem durumlarından
    pk_durum = next((p['_tur'] for p in pk if p.get('_tur') == 'Delivered'), pk[0]['_tur'] if pk else '')
    durum = pk_durum or ('Delivered' if 'Delivered' in durumlar else (durumlar[-1] if durumlar else ''))
    if durum != 'Delivered':
        bilgi.append('Hepsiburada: ' + DURUM_AD.get(durum, durum))
    # Fatura durumu: hasInvoice (paket listesinde ve detayda)
    hi = [al(p, 'hasInvoice') for p in pk] + [al(ust, 'hasInvoice')]
    hb_fatura = any(x is True or str(x).lower() == 'true' for x in hi)
    fatura = al(ust, 'invoice') or al(ilk, 'invoice') or {}
    kurumsal = bool(str(al(fatura, 'taxNumber') or '').strip())
    anahtar_no = 'HB-' + no
    # Kurumsal (01.12.2026, kullanıcı isteği): Trendyol'daki kurallarla kesilir. Hepsiburada fatura bilgisinde VKN/TC
    # (taxNumber), vergi dairesi (taxOffice) ve ad (address.name) veriyor; e-fatura mükellefi bilgisi YOK → tür kararı
    # tamamen DİA'nın (TÜRMOB + posta kutusu). 10 hane VKN → Kuruluş, 11 hane TC → Şahıs. Bilgi eksikse kilitli kalır.
    kurumsal_bilgi, kurumsal_kilit = None, ''
    if kurumsal:
        vkn = re.sub(r'\D', '', str(al(fatura, 'taxNumber') or ''))
        firma = ' '.join(str(al(fatura, 'address.name', 'name') or '').split())
        vd = ' '.join(str(al(fatura, 'taxOffice') or '').split())
        if not firma or len(vkn) not in (10, 11) or (len(vkn) == 10 and not vd):
            kurumsal_kilit = 'Kurumsal sipariş: Hepsiburada\'da firma bilgisi eksik (ad "%s", VKN "%s", vergi dairesi "%s") — elle kesin' % (firma, vkn, vd)
        else:
            kurumsal_bilgi = {'unvan': firma, 'vkn': vkn, 'vergiDairesi': vd, 'eFatura': False, 'tyEFatura': None,
                              'tur': 'Kuruluş' if len(vkn) == 10 else 'Şahıs'}
            # Bu tarihten önceki Hepsiburada kurumsalları DİA'da elle kesildi (uygulama kilitliyordu); Hepsiburada'da faturası
            # görünmese de kesilmiş olabilir → uygulamayla kesilmez (yanlış/çift fatura kesmektense dur)
            if siparis_t.date() < KURUMSAL_BASLANGIC and no not in DOGRULANMIS_ESKI:
                kurumsal_kilit = ('Kurumsal sipariş %s öncesi: DİA\'da elle kesilmiş olabilir — uygulamayla kesilmez'
                                  % KURUMSAL_BASLANGIC.strftime('%d.%m.%Y'))
            kesik_no = str((kesilen.get(anahtar_no) or {}).get('faturaNo') or '')
            if kesik_no[:3] in ('STC', 'ETC'):
                kurumsal_bilgi['eFatura'] = kesik_no.startswith('STC')
            bilgi.append('Kurumsal: %s · %s %s' % (('e-fatura (STC)' if kurumsal_bilgi['eFatura'] else 'e-arşiv (ETC)') if kesik_no[:3] in ('STC', 'ETC')
                                                   else 'STC/ETC kararı DİA\'da', 'VKN' if len(vkn) == 10 else 'TC', vkn))
    if hb_fatura:
        bilgi.append("Hepsiburada'da faturası var")
        if kurumsal_bilgi and not kurumsal_kilit:
            kurumsal_kilit = "Kurumsal sipariş: Hepsiburada'da faturası var (elle kesilmiş) — uygulamayla kesilmez"
    onceki = kesilen.get(anahtar_no)   # uygulamayla kesilen ya da elle "kesildi" işaretlenen
    if onceki:
        bilgi.append('Daha önce kesildi' + (' (elle)' if onceki.get('elle') else '') + ': ' + str(onceki.get('faturaNo') or '-'))
    isim = ' '.join(str(al(fatura, 'address.name', 'name') or al(ust, 'customer.name', 'customerName') or al(ilk, 'customerName') or '').split())   # çift boşluk → tek
    # KONTROL EDİLECEK (kontrol.json) ve bireyselde şirket gibi görünen alıcı adı (trendyol_cek.py ile aynı kural)
    kontrol_nedeni = ''
    kx = kontrol.get(anahtar_no) or {}
    if kx and (kx.get('kalici') or not kx.get('acildi')):
        kontrol_nedeni = str(kx.get('neden') or 'kontrol edilecek')
    elif not kurumsal and not kx.get('acildi'):
        kel = sirket_adi_mi(isim, kelimeler)
        if kel:
            kontrol_nedeni = 'bireysel siparişte alıcı adı şirket gibi ("%s"): vergi no yok, elle bakın' % kel
    if kontrol_nedeni:
        bilgi.append('KONTROL EDİLECEK: ' + kontrol_nedeni)
    eposta = str(al(fatura, 'address.email', 'email') or al(ust, 'deliveryAddress.email', 'shippingAddress.email') or
                 al(ilk, 'shippingAddress.email') or '').strip()
    sehir = str(al(fatura, 'address.city', 'city') or al(ust, 'deliveryAddress.city', 'shippingAddress.city') or
                al(ilk, 'shippingAddress.city') or '').strip()
    if not isim:
        sorun.append('müşteri adı okunamadı')
    if kurumsal_bilgi:
        isim = kurumsal_bilgi['unvan']   # kurumsalda cari ünvanı fatura bilgisindeki ad (yeni caride TÜRMOB'un ünvanı yazılır)
    # Cari bu adla bulunamazsa denenecek diğer adlar: müşteri ve teslimat adresindeki kişi (12.11.2026)
    diger = []
    for x in (al(ust, 'customer.name', 'customerName'), al(ilk, 'customerName'), al(ust, 'deliveryAddress.name', 'shippingAddress.name'),
              al(ilk, 'shippingAddress.name')):
        x = ' '.join(str(x or '').split())
        if x and x.lower() != isim.lower() and x.lower() not in [d.lower() for d in diger]:
            diger.append(x)
    # DİA'da cari yoksa yeni cari açmak için (17.11.2026). Hepsiburada'da town = ilçe, district = mahalle; TC gelmiyor
    fa = al(fatura, 'address') or {}
    ac_adres = ' '.join(str(al(fa, 'address') or '').split())
    mahalle = ' '.join(str(al(fa, 'district') or '').split())
    if mahalle and mahalle.upper() not in ac_adres.upper():
        ac_adres = (mahalle + ' ' + ac_adres).strip()
    cari_bilgi = {'adres': ac_adres, 'il': ' '.join(str(al(fa, 'city') or '').split()), 'ilce': ' '.join(str(al(fa, 'town') or '').split()),
                  'postaKodu': '', 'tc': '11111111111', 'odemePlani': 'HEPSİBURADA'}
    return {
        'id': anahtar_no, 'siparisNo': anahtar_no, 'pazar': 'hb', 'pazarAd': 'Hepsiburada',
        'isim': isim, 'digerIsimler': diger, 'cariBilgi': cari_bilgi, 'eposta': eposta, 'cari': '', 'sehir': sehir,
        'kalemler': kalemler, 'esitle': esitle, 'esitleGiris': esitle.replace('.', '') if esitle else None,
        'toplam': tl(toplam), 'kargo': kg['yaz'] if kg else '', 'kargoAd': kg['ad'] if kg else kargo_ad,
        'tarih': siparis_t.strftime('%d.%m.%Y'), 'sorun': sorun, 'bilgi': bilgi,
        'secili': False, 'uygun': not sorun and not bilgi,
        'kesildi': bool(onceki), 'elleKesildi': bool(onceki and onceki.get('elle')),
        'faturaVar': hb_fatura, 'kurumsal': kurumsal, 'kurumsalBilgi': kurumsal_bilgi, 'tyDurum': GRUP.get(durum, 'diger'),
        'kilit': 'İade/talep açılmış sipariş: uygulamayla kesilmez' if talep else
                 ('KONTROL EDİLECEK: ' + kontrol_nedeni) if kontrol_nedeni else kurumsal_kilit,
        'kontrolNedeni': kontrol_nedeni, 'kontrolKalici': bool(kx.get('kalici')),
        'eskiKurumsal': bool(kurumsal and siparis_t.date() < KURUMSAL_BASLANGIC and no not in DOGRULANMIS_ESKI),   # elle kesilenler: fatura yükleme sayfasında gösterilmez
        # Hepsiburada paket numaraları: fatura linkini göndermek için (01.12.2026)
        'paketNo': sorted({str(al(p, 'packageNumber') or '').strip() for p in pk if str(al(p, 'packageNumber') or '').strip()}),
    }, None


OKUNAMAYAN = []   # detayı okunamayan siparişler (pencerede uyarı olarak gösterilir)


def _pk_detaydan(det):
    """Sipariş no ile eklenen (paket listesinde olmayan) siparişin paket bilgisi detaydaki kalemlerden (15.12.2026)."""
    kalem = (al(det, 'items') or []) if isinstance(det, dict) else (det if isinstance(det, list) else [])
    pk = []
    for s in kalem:
        st = str(al(s, 'status') or '')
        if st.startswith('Cancelled'):
            continue
        pk.append({'_tur': 'Delivered' if st == 'Delivered' else ('InTransit' if st in ('InTransit', 'Shipped') else st),
                   'packageNumber': al(s, 'packageNumber'), 'hasInvoice': al(s, 'hasInvoice'), 'cargoCompany': al(s, 'cargoCompany')})
    return pk


# 16.12.2026 (kullanıcı: "görünsün de kilitli olsun, yanılma olmasın"): Hepsiburada ~30 günden önce teslim edilenleri listede
# vermiyor, faturasız kalan sipariş gözden kayboluyordu. Faturasız görülen teslimatların yalnız numarası hb_bekleyen.json'da
# tutulur; listeden düşünce detaydan okunup KİLİTLİ gösterilir. Kesmek için "Sipariş no ile ekle" ile getirilir (kilitsiz gelir).
BEKLEYEN_EK = {'4372228007'}   # Yaşar Çoban: faturası kesildi, yeniden gönderim paketinde faturası görünmüyor


def bekleyen_ekle(b, klasor, liste, pk, esl, kesilen, kontrol, kelimeler, talepler):
    yol = klasor + '/hb_bekleyen.json'
    d = json_oku(yol)
    d = d if isinstance(d, dict) else {}
    biten = set(d.get('biten') or [])
    aday = set(d.get('bekleyen') or []) | DOGRULANMIS_ESKI | BEKLEYEN_EK | {k[3:] for k in kontrol if k.startswith('HB-')}
    aday = {n for n in aday if str(n).isdigit()} - biten - set(pk)
    bekleyen = {o['siparisNo'][3:] for o in liste if o['tyDurum'] == 'teslim' and not o['faturaVar']}
    genis = (dt.datetime(2000, 1, 1, tzinfo=TR), dt.datetime(2100, 1, 1, tzinfo=TR))

    def oku(no):
        try:
            return no, b.istek(f'/orders/merchantid/{b.merchant}/ordernumber/{urllib.parse.quote(no)}')
        except Exception:
            return no, None
    ekler, okunamayan = [], []
    with cf.ThreadPoolExecutor(max_workers=8) as ex:
        for no, det in ex.map(oku, sorted(aday)):
            if det is None:
                bekleyen.add(no)
                okunamayan.append(no)
                continue
            p = _pk_detaydan(det)
            if not p or all(str(x['hasInvoice']).lower() == 'true' for x in p):
                biten.add(no)   # iptal ya da bütün paketlerinin faturası var: bir daha sorulmaz
                continue
            bekleyen.add(no)
            o, _s = siparis_cevir(no, det, p, genis[0], genis[1], esl, kesilen, kontrol, kelimeler, talepler)
            if not o:
                okunamayan.append(no)
                continue
            if o['faturaVar'] or o['kesildi']:
                o['faturaVar'] = False   # paketlerinden birinin faturası yok: "Faturası yok" süzgecinde görünsün
                o['kilit'] = "Hepsiburada'da bir paketinin faturası görünmüyor ama fatura kesilmiş — YENİDEN KESMEYİN, mevcut faturayı panelden yükleyin"
            elif not o['kilit']:
                o['kilit'] = ('30 günden önce teslim edildi, faturası kesilmemiş. Gerekirse carisini DİA\'da açın, sonra '
                              '"Sipariş no ile ekle" ile getirip kesin: ' + no)
            o['uygun'] = False
            ekler.append(o)
    try:
        with open(yol + '.yeni', 'w', encoding='utf-8') as f:
            json.dump({'bekleyen': sorted(bekleyen), 'biten': sorted(biten)}, f)
        os.replace(yol + '.yeni', yol)
    except OSError:
        pass
    return ekler, okunamayan


def calistir(bas, bit, klasor, ekle=None, bekleyen=False):
    """ekle: sipariş numaraları (15.12.2026, kullanıcı: "sipariş no ile ekle"). Hepsiburada paket listesi yalnız son
    ~30 günde teslim edilenleri veriyor; numarası bilinen sipariş ise detaydan her zaman okunur. Bu kipte tarih
    süzülmez ve yalnız bu siparişler döner."""
    if bit < bas:
        raise RuntimeError('Bitiş tarihi başlangıçtan önce olamaz')
    b = Baglanti()
    esl, kesilen = json_oku(klasor + '/eslestirme.json'), json_oku(klasor + '/kesilenler.json')
    kontrol, ayar = json_oku(klasor + '/kontrol.json'), json_oku(klasor + '/ayarlar.json')
    kelimeler = ayar.get('sirketKelimeleri') if isinstance(ayar.get('sirketKelimeleri'), list) else SIRKET_KELIMELERI
    if ayar.get('sirketKontrol') is False:   # "Kontroller" sayfasından kapatıldı
        kelimeler = []
    pk = {}
    if ekle:
        bas, bit = dt.datetime(2000, 1, 1, tzinfo=bas.tzinfo), dt.datetime(2100, 1, 1, tzinfo=bit.tzinfo)
    for tur, ad in (() if ekle else (('delivered', 'Delivered'), ('shipped', 'InTransit'))):
        for p in paketler(b, tur):
            no = str(al(p, 'orderNumber') or '').strip()
            if not no:
                continue
            p['_tur'] = ad
            # Siparişten önce teslim edilmiş olamaz: teslim tarihi aralıktan önceyse detayına bakmaya gerek yok
            td = tarih_oku(al(p, 'deliveredDate', 'shippedDate'))
            if td and td.date() < bas.date():
                continue
            pk.setdefault(no, []).append(p)
    for no in ekle or []:
        pk.setdefault(no, [])
    ham, cikti, hatalar = {}, [], []
    talepler = talep_turleri(b)   # alınamazsa None: "ClaimCreated" eskisi gibi kilitler (güvenli taraf)

    def detay(no):
        if ekle and not pk[no]:   # elle yazılan numara yanlış olabilir: Hepsiburada başka satıcının/olmayan siparişte 403 veriyor
            try:
                return no, b.istek(f'/orders/merchantid/{b.merchant}/ordernumber/{urllib.parse.quote(no)}')
            except Exception:
                return no, None
        return no, b.istek(f'/orders/merchantid/{b.merchant}/ordernumber/{urllib.parse.quote(no)}')
    with cf.ThreadPoolExecutor(max_workers=8) as ex:
        for no, det in ex.map(detay, list(pk)):
            ham[no] = {'paketler': pk[no], 'detay': det}
            if det is None:
                hatalar.append(no)
                continue
            if ekle and not pk[no]:
                pk[no] = _pk_detaydan(det)
                if not pk[no]:
                    hatalar.append(no + ': siparişin bütün kalemleri iptal')
                    continue
            o, sorun = siparis_cevir(no, det, pk[no], bas, bit, esl, kesilen, kontrol, kelimeler, talepler)
            if o:
                cikti.append(o)
            elif sorun:
                hatalar.append(no + ': ' + sorun)
    try:   # doğrulama için son yanıtlar (yalnızca bu bilgisayarda; sipariş no ile eklemede asıl çekimin kaydı ezilmez)
        if ekle:
            raise OSError
        with open(klasor + '/hb_son_yanit.json', 'w', encoding='utf-8') as f:
            json.dump(ham, f, ensure_ascii=False, indent=1)
    except OSError:
        pass
    if bekleyen and not ekle and (bit.date() - bas.date()).days >= 28:
        ek_, ok_ = bekleyen_ekle(b, klasor, cikti, pk, esl, kesilen, kontrol, kelimeler, talepler)
        cikti += ek_
        hatalar += ok_
    if hatalar and not cikti:
        raise RuntimeError('Hepsiburada sipariş detayları okunamadı: ' + ', '.join(hatalar[:5]))
    OKUNAMAYAN[:] = hatalar   # 19.11.2026: önceden bunlar listeden sessizce düşüyordu
    cikti.sort(key=lambda o: (o['tarih'][6:], o['tarih'][3:5], o['tarih'][:2], o['isim']))
    return cikti


if __name__ == '__main__':
    try:
        _bek = 'bekleyen' in sys.argv[4:]
        _ekle = [x for x in re.split(r'[^0-9]+', sys.argv[4]) if x] if len(sys.argv) > 4 and not _bek else None
        _l = calistir(tarih(sys.argv[1]), tarih(sys.argv[2]), sys.argv[3], _ekle, _bek)
        if _ekle:   # bulunamayanlar uyarıya
            _yok = [x for x in _ekle if 'HB-' + x not in {o['id'] for o in _l}]
            if _yok:
                _l = {'liste': _l, 'uyari': 'Hepsiburada\'da bulunamayan ya da kesilecek kalemi olmayan sipariş: %s%s' % (
                    ', '.join(_yok[:8]), (' — ' + '; '.join(OKUNAMAYAN[:5])) if OKUNAMAYAN else '')}
        elif OKUNAMAYAN:
            _l = {'liste': _l, 'uyari': 'Hepsiburada\'da %d siparişin detayı okunamadı, listede YOK: %s%s. Biraz sonra yeniden çekin.' % (
                len(OKUNAMAYAN), ', '.join(OKUNAMAYAN[:8]), ' …' if len(OKUNAMAYAN) > 8 else '')}
        print(json.dumps(_l, ensure_ascii=False))
    except Exception as e:  # pencerede gösterilecek
        print(json.dumps({'hata': str(e)}, ensure_ascii=False))
