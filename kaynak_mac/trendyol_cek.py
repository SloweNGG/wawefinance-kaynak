"""Trendyol Satıcı API'sinden siparişleri çekip DİA Fatura sipariş listesine çevirir.

Kullanım: python3 -I trendyol_cek.py <başlangıç GG.AA.YYYY> <bitiş GG.AA.YYYY> <klasör>
  klasör: eslestirme.json ve kesilenler.json'un bulunduğu yer.
Çıktı (stdout): JSON liste (pencere tablosunun beklediği biçim). Hata olursa {"hata": "..."}.

API bilgileri (Satıcı ID, API Key, API Secret) macOS Anahtar Zinciri'nden okunur:
  servis "DIA Fatura Trendyol", hesaplar: saticiId, apiKey, apiSecret.
Yalnızca okuma (GET) yapılır; Trendyol'da hiçbir şey değiştirilmez.

Fiyat kuralları (Excel/metin ile aynı):
  - Tek ürünlü sipariş: birim fiyat = faturalanacak tutar ÷ adet.
  - Çok ürünlü sipariş: ürünler birim satış fiyatıyla girilir; indirim varsa
    İndirim satırı "G.Toplamı Eşitle" = siparişin toplam faturalanacak tutarı.
"""
import base64
import datetime as dt
import gzip
import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request

SERVIS = 'DIA Fatura Trendyol'
ADRES = 'https://apigw.trendyol.com/integration/order/sellers/{}/orders'
GUN_PARCA = 13          # Trendyol tek istekte en fazla ~2 haftalık aralık kabul ediyor
SAYFA = 200
TR = dt.timezone(dt.timedelta(hours=3))
BEDENLER = {'S': 0, 'M': 1, 'L': 2, 'XL': 3}
DURUMLAR = {'Created': 'Oluşturuldu', 'Picking': 'Hazırlanıyor', 'Invoiced': 'Faturalandı', 'Shipped': 'Kargoda',
            'AtCollectionPoint': 'Teslim noktasında', 'Delivered': 'Teslim edildi', 'UnDelivered': 'Teslim edilemedi',
            'Cancelled': 'İptal edildi', 'Returned': 'İade edildi', 'UnSupplied': 'Tedarik edilemedi', 'Awaiting': 'Bekliyor'}
# Trendyol satıcı panelindeki sekmelere göre gruplar
GRUP = {'Created': 'yeni', 'Awaiting': 'yeni', 'Picking': 'isleme', 'Invoiced': 'isleme',
        'Shipped': 'tasima', 'AtCollectionPoint': 'tasima', 'Delivered': 'teslim',
        'UnDelivered': 'yeniden', 'Cancelled': 'iptal', 'Returned': 'iptal', 'UnSupplied': 'iptal'}


def anahtar(hesap):
    r = subprocess.run(['/usr/bin/security', 'find-generic-password', '-s', SERVIS, '-a', hesap, '-w'],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError('Trendyol API bilgileri girilmemiş. Pencerede "Trendyol ayarları"na basıp girin.')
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


def istek(satici, kimlik, params):
    url = ADRES.format(satici) + '?' + '&'.join(f'{k}={v}' for k, v in params.items())
    req = urllib.request.Request(url, headers={
        'Authorization': 'Basic ' + kimlik,
        'User-Agent': f'{satici} - SelfIntegration',
        'Accept': 'application/json',
    })
    for deneme in range(4):
        try:
            return json.loads(yanit_oku(req).decode('utf-8'))
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise RuntimeError('Trendyol API bilgileri kabul edilmedi (' + str(e.code) + '). Satıcı ID / API Key / API Secret\'ı kontrol edin.')
            if e.code == 429 and deneme < 3:
                time.sleep(3)
                continue
            raise RuntimeError('Trendyol API hatası: ' + str(e.code) + ' ' + e.read().decode('utf-8', 'replace')[:200])
        except OSError as e:   # bağlantı hatası, zaman aşımı, yarıda kesilen yanıt: yeniden dene
            if deneme < 3:
                time.sleep(2)
                continue
            raise RuntimeError('Trendyol\'a bağlanılamadı ya da yanıt çok yavaş (4 deneme): ' + str(getattr(e, 'reason', e)))


def paketler(bas, bit):
    satici = anahtar('saticiId')
    kimlik = base64.b64encode((anahtar('apiKey') + ':' + anahtar('apiSecret')).encode()).decode()
    sonuc, t = [], bas
    # Trendyol'un tarih filtresi paketin son değiştiği tarihe göre çalışıyor; o yüzden başlangıçtan bugüne kadar
    # her şey çekilir, sipariş tarihine göre süzme siparisler() içinde yapılır.
    son = max(bit, dt.datetime.now(TR)) + dt.timedelta(days=1)
    while t < son:
        t2 = min(t + dt.timedelta(days=GUN_PARCA), son)
        sayfa = 0
        while True:
            v = istek(satici, kimlik, {'startDate': int(t.timestamp() * 1000), 'endDate': int(t2.timestamp() * 1000) - 1,
                                       'page': sayfa, 'size': SAYFA, 'orderByField': 'CreatedDate', 'orderByDirection': 'ASC'})
            sonuc.extend(v.get('content') or [])
            sayfa += 1
            if sayfa >= int(v.get('totalPages') or 0):
                break
        t = t2
    return sonuc


def kurus(x):
    return int(round(float(x or 0) * 100))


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


def dia_kodu(satir, esl):
    barkod, ad = str(satir.get('barcode') or ''), str(satir.get('productName') or '')
    for onek, kod in (esl.get('barkod') or {}).items():
        if barkod.startswith(onek):
            ek = barkod[len(onek):].upper()
            m = re.search(r'\b(XS|S|M|L|XL|XXL)\s*Beden', ad, re.I)
            return kod, ek or (m.group(1).upper() if m else '')
    ty = str(satir.get('merchantSku') or satir.get('stockCode') or '').strip()
    cev = {k.upper().replace(' ', ''): v for k, v in (esl.get('stok') or {}).items()}
    return cev.get(ty.upper().replace(' ', ''), ty), ''


def siparisler(paket_listesi, bas, bit, esl, kesilen):
    gruplar = {}
    for p in paket_listesi:
        gruplar.setdefault(str(p.get('orderNumber')), []).append(p)
    cikti = []
    for no, ps in gruplar.items():
        ilk = ps[0]
        siparis_t = dt.datetime.fromtimestamp((ilk.get('orderDate') or 0) / 1000, TR)
        if not (bas.date() <= siparis_t.date() <= bit.date()):
            continue                            # uygulama tarafında sipariş tarihine göre süz
        sorun, bilgi, kalemler = [], [], []
        for p in ps:
            for s in p.get('lines') or []:
                kod, beden = dia_kodu(s, esl)
                adet = int(s.get('quantity') or 1)
                # Trendyol alanları (19.10.2026'da gerçek siparişlerle doğrulandı):
                #   amount = indirimsiz birim fiyat, discount = birim başına indirim, price = indirimli birim fiyat
                birim = kurus(s.get('amount') if s.get('amount') is not None else s.get('price'))
                net = kurus(s.get('price'))
                indirim = (birim - net) * adet
                if not kod or kod == 'merchantSku':
                    sorun.append('DİA stok kodu bilinmiyor (' + str(s.get('productName') or '')[:40] + ')')
                if beden and beden not in BEDENLER:
                    sorun.append('tanımlı olmayan beden: ' + beden)
                kalemler.append({'stok': kod, 'tyStok': '' if kod == s.get('merchantSku') else str(s.get('merchantSku') or ''),
                                 'adet': str(adet), 'beden': BEDENLER.get(beden), 'bedenAd': beden,
                                 'birimK': birim, 'faturalanacakK': net * adet, 'indirimK': indirim})
        if not kalemler:
            continue
        toplam = sum(k['faturalanacakK'] for k in kalemler)
        # Güvenlik: satırlardan hesaplanan toplam, Trendyol'un paket toplamıyla tutmalı
        # Faturalanacak tutar = Trendyol'un paket toplamı (paneldeki "Faturalanacak Tutar"). Satırlardan hesaplanan
        # toplam kuruş yuvarlaması yüzünden 1 kuruş farklı çıkabiliyor (20.10.2026, Aslıhan Abay: 427,43 / 427,44):
        # her zaman Trendyol'unkini kullan. Fark satır sayısından büyükse veri tutarsızdır, kesme.
        if all(p.get('totalPrice') is not None for p in ps):
            ty_toplam = sum(kurus(p.get('totalPrice')) for p in ps)
            if abs(ty_toplam - toplam) > len(kalemler):
                sorun.append(f'tutar tutarsız (hesap {tl(toplam)}, Trendyol {tl(ty_toplam)})')
            toplam = ty_toplam
        esitle = None
        if len(kalemler) == 1:
            k = kalemler[0]
            k['faturalanacakK'] = toplam
            k['fiyat'] = birim_fiyat(toplam, int(k['adet']))
        else:
            for k in kalemler:
                k['fiyat'] = tl(k['birimK'])
            if any(k['indirimK'] for k in kalemler) or sum(k['birimK'] * int(k['adet']) for k in kalemler) != toplam:
                esitle = tl(toplam)
        for k in kalemler:
            k['fiyatGiris'] = k['fiyat'].replace('.', '')
            k['aciklama'] = ''
            for alan in ('birimK', 'faturalanacakK', 'indirimK'):
                del k[alan]
        kargo = str(ilk.get('cargoProviderName') or '')
        kisa = 't' if re.search('trendyol', kargo, re.I) else 'ar' if re.search('aras', kargo, re.I) else ''
        if not kisa:
            sorun.append('tanımlı olmayan kargo: ' + kargo)
        # Birden fazla paket varsa: hepsi iptal/iade ise sipariş iptal sayılır, biri teslim edildiyse teslim
        durumlar = [str(p.get('status') or '') for p in ps]
        durum = 'Delivered' if 'Delivered' in durumlar else durumlar[-1]
        if durum != 'Delivered':
            bilgi.append('Trendyol: ' + DURUMLAR.get(durum, durum))
        kurumsal = bool(ilk.get('commercial'))
        # İade edilmiş paket varsa sipariş kilitlenir (kullanıcı kararı 20.10.2026)
        iade = 'Returned' in durumlar
        # Kargo teslim edemeyip geri gönderdiyse (Aysun Buz, 22.10.2026) Trendyol paneli bunu teslim edilenlerin arasında
        # gösteriyor; pencere de "Teslim edilen"de kilitli olarak gösterir (alan: iade)
        geri_dondu = any(str(p.get('shipmentPackageStatus') or '') == 'UnDeliveredAndReturned' for p in ps)
        if iade:
            bilgi = [b for b in bilgi if b != 'Trendyol: ' + DURUMLAR['Returned']]
            bilgi.append('Trendyol: teslim edilemedi, geri döndü — kilitli' if geri_dondu else 'Trendyol: iade edilmiş — kilitli')
        # Trendyol'daki 'Fatura Bekleniyor' = invoiceStatus NotInvoiced; yüklenmişse Invoiced / invoiceLink dolu
        ty_fatura = any(p.get('invoiceStatus') == 'Invoiced' or p.get('invoiceLink') for p in ps)
        if kurumsal:
            bilgi.append('Kurumsal (e-fatura) — kilitli, DİA\'da elle kesin')
        if ty_fatura:
            bilgi.append("Trendyol'da faturası var")
        onceki = kesilen.get(no)   # uygulamayla kesilen ya da elle "kesildi" işaretlenen
        if onceki:
            bilgi.append('Daha önce kesildi' + (' (elle)' if onceki.get('elle') else '') + ': ' + str(onceki.get('faturaNo') or '-'))
        fa = ilk.get('invoiceAddress') or {}
        # Trendyol bazı isimleri çift boşlukla veriyor ("MUSA  YILMAZ"); DİA kartında tek boşluk var ve Mac'te çift boşluk
        # yazınca otomatik nokta konuyor ("MUSA. YILMAZ") → cari bulunamıyordu (21.10.2026)
        isim = ' '.join((fa.get('fullName') or f"{ilk.get('customerFirstName', '')} {ilk.get('customerLastName', '')}").split())
        cikti.append({
            'id': no, 'siparisNo': no, 'isim': isim, 'eposta': ilk.get('customerEmail') or '', 'cari': '',
            'sehir': str(fa.get('city') or (ilk.get('shipmentAddress') or {}).get('city') or ''),
            'kalemler': kalemler, 'esitle': esitle, 'esitleGiris': esitle.replace('.', '') if esitle else None,
            'toplam': tl(toplam), 'kargo': kisa, 'kargoAd': kargo.replace(' Marketplace', ''),
            'tarih': siparis_t.strftime('%d.%m.%Y'), 'sorun': sorun, 'bilgi': bilgi,
            'secili': False, 'uygun': not sorun and not bilgi,
            'kesildi': bool(onceki), 'elleKesildi': bool(onceki and onceki.get('elle')),
            'faturaVar': ty_fatura, 'kurumsal': kurumsal, 'kilit': ('Teslim edilemedi, geri döndü' if geri_dondu else 'İade edilmiş sipariş') + ': uygulamayla kesilmez' if iade else '', 'iade': iade,   # Trendyol'daki fatura durumu; bizim kestiklerimiz 'Daha önce kesildi' uyarısıyla ayrıca işaretli
            'tyDurum': GRUP.get(durum, 'diger'),
        })
    cikti.sort(key=lambda o: (o['tarih'][6:], o['tarih'][3:5], o['tarih'][:2], o['isim']))
    return cikti


if __name__ == '__main__':
    try:
        bas, bit, klasor = tarih(sys.argv[1]), tarih(sys.argv[2]), sys.argv[3]
        if bit < bas:
            raise RuntimeError('Bitiş tarihi başlangıçtan önce olamaz')
        paket = paketler(bas, bit)
        print(json.dumps(siparisler(paket, bas, bit, json_oku(klasor + '/eslestirme.json'), json_oku(klasor + '/kesilenler.json')), ensure_ascii=False))
    except Exception as e:  # pencerede gösterilecek
        print(json.dumps({'hata': str(e)}, ensure_ascii=False))
