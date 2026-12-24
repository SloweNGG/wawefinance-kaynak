"""Hepsiburada Satıcı API'sinden siparişleri çekip DİA Fatura sipariş listesine çevirir.

Kullanım: python3 -I hepsiburada_cek.py <başlangıç GG.AA.YYYY> <bitiş GG.AA.YYYY> <klasör>
  klasör: eslestirme.json ve kesilenler.json'un bulunduğu yer.
Çıktı (stdout): JSON liste (pencere tablosunun beklediği biçim, trendyol_cek.py ile aynı). Hata olursa {"hata": "..."}.

API bilgileri macOS Anahtar Zinciri'nden okunur: servis "DIA Fatura Hepsiburada",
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


def anahtar(hesap):
    r = subprocess.run(['/usr/bin/security', 'find-generic-password', '-s', SERVIS, '-a', hesap, '-w'],
                       capture_output=True, text=True)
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


def siparis_cevir(no, det, pk, bas, bit, esl, kesilen):
    """det: sipariş detayı yanıtı, pk: bu siparişin paket listesindeki kayıtları"""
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
    for s in kalemler_ham:
        durum = str(al(s, 'status') or '')
        durumlar.append(durum)
        if durum.startswith('Cancelled'):
            continue                                    # iptal edilen kalem faturaya girmez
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
        if durum == 'ClaimCreated':
            talep = True                                  # iade/talep açılmış: sipariş kilitlenir (kullanıcı kararı 20.10.2026)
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
    if kurumsal:
        bilgi.append('Kurumsal (e-fatura) — kilitli, DİA\'da elle kesin')
    if hb_fatura:
        bilgi.append("Hepsiburada'da faturası var")
    anahtar_no = 'HB-' + no
    onceki = kesilen.get(anahtar_no)   # uygulamayla kesilen ya da elle "kesildi" işaretlenen
    if onceki:
        bilgi.append('Daha önce kesildi' + (' (elle)' if onceki.get('elle') else '') + ': ' + str(onceki.get('faturaNo') or '-'))
    isim = ' '.join(str(al(fatura, 'address.name', 'name') or al(ust, 'customer.name', 'customerName') or al(ilk, 'customerName') or '').split())   # çift boşluk → tek
    eposta = str(al(fatura, 'address.email', 'email') or al(ust, 'deliveryAddress.email', 'shippingAddress.email') or
                 al(ilk, 'shippingAddress.email') or '').strip()
    sehir = str(al(fatura, 'address.city', 'city') or al(ust, 'deliveryAddress.city', 'shippingAddress.city') or
                al(ilk, 'shippingAddress.city') or '').strip()
    if not isim:
        sorun.append('müşteri adı okunamadı')
    return {
        'id': anahtar_no, 'siparisNo': anahtar_no, 'pazar': 'hb', 'pazarAd': 'Hepsiburada',
        'isim': isim, 'eposta': eposta, 'cari': '', 'sehir': sehir,
        'kalemler': kalemler, 'esitle': esitle, 'esitleGiris': esitle.replace('.', '') if esitle else None,
        'toplam': tl(toplam), 'kargo': kg['yaz'] if kg else '', 'kargoAd': kg['ad'] if kg else kargo_ad,
        'tarih': siparis_t.strftime('%d.%m.%Y'), 'sorun': sorun, 'bilgi': bilgi,
        'secili': False, 'uygun': not sorun and not bilgi,
        'kesildi': bool(onceki), 'elleKesildi': bool(onceki and onceki.get('elle')),
        'faturaVar': hb_fatura, 'kurumsal': kurumsal, 'tyDurum': GRUP.get(durum, 'diger'),
        'kilit': 'İade/talep açılmış sipariş: uygulamayla kesilmez' if talep else '',
    }, None


def calistir(bas, bit, klasor):
    if bit < bas:
        raise RuntimeError('Bitiş tarihi başlangıçtan önce olamaz')
    b = Baglanti()
    esl, kesilen = json_oku(klasor + '/eslestirme.json'), json_oku(klasor + '/kesilenler.json')
    pk = {}
    for tur, ad in (('delivered', 'Delivered'), ('shipped', 'InTransit')):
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
    ham, cikti, hatalar = {}, [], []

    def detay(no):
        return no, b.istek(f'/orders/merchantid/{b.merchant}/ordernumber/{urllib.parse.quote(no)}')
    with cf.ThreadPoolExecutor(max_workers=8) as ex:
        for no, det in ex.map(detay, list(pk)):
            ham[no] = {'paketler': pk[no], 'detay': det}
            if det is None:
                hatalar.append(no)
                continue
            o, sorun = siparis_cevir(no, det, pk[no], bas, bit, esl, kesilen)
            if o:
                cikti.append(o)
            elif sorun:
                hatalar.append(no + ': ' + sorun)
    try:   # doğrulama için son yanıtlar (yalnızca bu bilgisayarda)
        with open(klasor + '/hb_son_yanit.json', 'w', encoding='utf-8') as f:
            json.dump(ham, f, ensure_ascii=False, indent=1)
    except OSError:
        pass
    if hatalar and not cikti:
        raise RuntimeError('Hepsiburada sipariş detayları okunamadı: ' + ', '.join(hatalar[:5]))
    cikti.sort(key=lambda o: (o['tarih'][6:], o['tarih'][3:5], o['tarih'][:2], o['isim']))
    return cikti


if __name__ == '__main__':
    try:
        print(json.dumps(calistir(tarih(sys.argv[1]), tarih(sys.argv[2]), sys.argv[3]), ensure_ascii=False))
    except Exception as e:  # pencerede gösterilecek
        print(json.dumps({'hata': str(e)}, ensure_ascii=False))
