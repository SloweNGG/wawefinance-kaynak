# WaweFinance for DİA: kurumsal (e-fatura, STC) faturaların PDF'ini Trendyol'a API ile yükler (30.11.2026, kullanıcı isteği).
# Neden: e-arşiv (ETC) faturayı DİA siparişin şifreli e-postasına (pf+…@trendyolmail.com) gönderiyor, Trendyol oradan alıyor.
# E-fatura (STC) GİB üzerinden alıcının posta kutusuna gidiyor; Trendyol görmüyor, sipariş "Fatura Bekleniyor"da kalıyor.
# Trendyol API: POST /integration/sellers/{satıcı}/seller-invoice-file, multipart: shipmentPackageId (metin) + file (PDF,
# en çok 10 MB). Pakette fatura varsa Trendyol 409 ile reddeder (aynı fatura iki kez gitmez).
# PDF'ler "Masaüstü\E-Ticaret Kurumsal Faturalar" klasöründen (ve Trendyol / Hepsiburada / N11 alt klasörlerinden) alınır. Her PDF'in METNİ okunur (pypdf): fatura no, alıcı VKN/TCKN,
# alıcı e-postası (siparişe özel pf+…@trendyolmail.com), not'taki sipariş no, ödenecek tutar ve ünvan siparişle
# karşılaştırılır; dosya adı önemli değil. Zorunlu kontrollerden biri tutmazsa yüklenmez. Yükleme yalnız kullanıcı onayıyla.
import base64
import datetime as _dt
import os
import re
import threading
import urllib.error
import urllib.parse
import urllib.request
import uuid

import ortak
import trendyol_cek as ty

ADRES = 'https://apigw.trendyol.com/integration/sellers/{}/seller-invoice-file'
# 01.12.2026 kullanıcı isteği: ana klasör "E-Ticaret Kurumsal Faturalar", içinde pazaryeri başına alt klasör.
# PDF hangi alt klasöre (ya da ana klasöre) konursa konsun okunur; eşleştirme PDF'in içindeki fatura no ile yapılır.
KLASOR = os.path.join(ortak.MASAUSTU, 'E-Ticaret Kurumsal Faturalar')
ALT_KLASORLER = ('Trendyol', 'Hepsiburada', 'N11', 'Pazarama', 'Koçtaş')
ESKI_KLASOR = os.path.join(ortak.MASAUSTU, 'Trendyol Faturaları')
EN_BUYUK = 10 * 1024 * 1024
BIZIM_VKN = '8161275355'   # Tahir Coşkun Yapı Hırdavat (faturada satıcı olarak geçer; alıcı sayılmaz)
_ONBELLEK = {}             # {yol: (değişme zamanı, bilgi)}
# 03.12.2026 "KONTROL'ü doğrula" (kontrol_dogrula.py): son denemenin sonucu {sipariş no: metin}; işaret kalan satırın
# nedeninde gösterilir (uygulama açık kaldıkça; kayda yazılmaz)
DOGRULAMA = {}
# Ünvan karşılaştırmasında sayılmayan genel kelimeler
_GENEL = {'LTD', 'ŞTİ', 'STİ', 'LİMİTED', 'ŞİRKETİ', 'ŞİRKET', 'SANAYİ', 'SAN', 'VE', 'TİCARET', 'TİC', 'ANONİM', 'AŞ', 'İNŞAAT',
          'TURİZM', 'PAZARLAMA', 'İTHALAT', 'İHRACAT', 'GIDA', 'TEKSTİL', 'HİZMETLERİ', 'DIŞ', 'İÇ'}


def yuklenenler():
    return ortak.json_oku(ortak.yol('trendyol_yuklenen.json'))


def pdf_metni(yol):
    try:
        import pypdf
    except ImportError:
        raise ortak.Hata('PDF okuma kütüphanesi (pypdf) kurulu değil')
    r = pypdf.PdfReader(yol)
    return '\n'.join((p.extract_text() or '') for p in r.pages)


def _tutar(s):
    k = ortak.kurus_oku(s)
    return k


def pdf_bilgi(yol):
    """PDF'ten okunanlar: faturaNo, vknler (alıcı), eposta, siparisNo, tutarK (ödenecek, kuruş), unvan, ettn, hata"""
    try:
        zaman = os.path.getmtime(yol)
    except OSError:
        return {'hata': 'dosya okunamadı'}
    if yol in _ONBELLEK and _ONBELLEK[yol][0] == zaman:
        return _ONBELLEK[yol][1]
    b = {}
    try:
        t = pdf_metni(yol)
    except ortak.Hata as e:
        b = {'hata': str(e)}
    except Exception as e:
        b = {'hata': 'PDF okunamadı (%s)' % type(e).__name__}
    else:
        m = re.search(r'Fatura\s*No\s*:?\s*([A-Z]{3}\d{13})', t)
        b['faturaNo'] = m.group(1) if m else ''
        # 01.12.2026: DİA bir kez iki faturayı tek PDF'e yazdı (319 + 315); dosyadaki bütün fatura numaraları
        b['faturaNolar'] = sorted(set(re.findall(r'Fatura\s*No\s*:?\s*([A-Z]{3}\d{13})', t)))
        alici_metni = '\n'.join(s for s in t.split('\n') if not re.search(r'Taşıyan|Kargo', s, re.I))   # kargo firmasının VKN'si sayılmaz
        b['vknler'] = sorted({x for x in re.findall(r'(?:VKN|TCKN|VKN/TCKN|T\.?C\.?\s*Kimlik\s*No)\s*:?\s*(\d{10,11})', alici_metni) if x != BIZIM_VKN})
        m = re.search(r'([\w.+-]+@(?:trendyolmail|hepsifatura)\.com)', t, re.I)
        b['eposta'] = m.group(1).lower() if m else ''
        # Not "Sipariş No : T-123…" / "HB-…" / "N11-…" (01.12.2026) ya da eski "Sipariş No: 123…"
        m = re.search(r'S[İI]PAR[İI][ŞS]\s*NO\s*:?\s*(?:T-|HB-|N11-|PZ-|KT-)?(\d{6,})', t, re.I)
        b['siparisNo'] = m.group(1) if m else ''
        m = re.search(r'Ödenecek\s*Tutar\s*:?\s*([\d.\s]+,\d{2})', t) or re.search(r'Vergiler\s*Dahil\s*Toplam\s*Tutar\s*:?\s*([\d.\s]+,\d{2})', t)
        b['tutarK'] = _tutar(m.group(1)) if m else None
        b['tutar'] = m.group(1).strip() if m else ''
        m = re.search(r'SAYIN\s*\n(.*?)\n(?:[^\n]*(?:MAH|CAD|SK|SOK|BULVAR|Kapı|No:)[^\n]*)', t, re.S | re.I)
        b['unvan'] = ' '.join(m.group(1).split()) if m else ''
        m = re.search(r'ETTN\s*:?\s*([0-9a-f-]{36})', t, re.I)
        b['ettn'] = m.group(1) if m else ''
    _ONBELLEK[yol] = (zaman, b)
    return b


def klasorleri_hazirla():
    """Ana klasörü ve pazaryeri alt klasörlerini açar. Eski "Trendyol Faturaları" klasöründeki PDF'ler (silinmeden)
    "Trendyol" alt klasörüne taşınır; eski klasör boş kalırsa kaldırılır."""
    for a in ALT_KLASORLER:
        os.makedirs(os.path.join(KLASOR, a), exist_ok=True)
    if os.path.isdir(ESKI_KLASOR):
        hedef = os.path.join(KLASOR, 'Trendyol')
        for f in os.listdir(ESKI_KLASOR):
            k, h = os.path.join(ESKI_KLASOR, f), os.path.join(hedef, f)
            if os.path.isfile(k) and not os.path.exists(h):
                try:
                    os.replace(k, h)
                except OSError:
                    pass
        try:
            os.rmdir(ESKI_KLASOR)   # yalnız boşsa kaldırılır
        except OSError:
            pass


def klasor_tara(alt=None):
    """Klasördeki PDF'ler: {fatura no: [yol, ...]} ve okunamayanlar [(dosya, neden)]. Fatura no PDF'in içinden okunur.
    alt: yalnız ana klasör + bu pazaryeri alt klasörü (sayfada tek pazaryeri seçilince; 01.12.2026)."""
    klasorleri_hazirla()
    harita, okunamayan = {}, []
    dosyalar = []
    for k in (KLASOR,) + tuple(os.path.join(KLASOR, a) for a in ALT_KLASORLER if not alt or a == alt):
        try:
            dosyalar += [(os.path.relpath(os.path.join(k, f), KLASOR), os.path.join(k, f)) for f in sorted(os.listdir(k))]
        except OSError:
            pass
    for f, yol in dosyalar:
        if not f.lower().endswith('.pdf') or not os.path.isfile(yol):
            continue
        b = pdf_bilgi(yol)
        no = b.get('faturaNo')
        if not no:
            m = re.search(r'[A-Z]{3}\d{13}', f.upper())
            no = m.group(0) if m else ''
        if not no:
            okunamayan.append((f, b.get('hata') or 'içinde fatura numarası bulunamadı'))
            continue
        harita.setdefault(no, []).append(yol)
    return harita, okunamayan


def _kelimeler(s):
    s = ortak.buyuk(re.sub(r'[.,/()\-]', ' ', str(s or '')))
    return {w for w in s.split() if len(w) >= 3 and w not in _GENEL}


def kontrol_et(o, fno, yol):
    """PDF'i siparişle karşılaştırır. Dönüş: [(ad, durum, ayrıntı)] durum: 'ok' | 'hata' (yüklemeyi durdurur) | 'bilgi'"""
    b = pdf_bilgi(yol)
    if b.get('hata'):
        return [('PDF', 'hata', b['hata'])]
    k = []
    k.append(('Fatura no', 'ok' if b['faturaNo'] == fno else 'hata', b['faturaNo'] or 'okunamadı'))
    if len(b.get('faturaNolar') or []) > 1 or len(b.get('vknler') or []) > 1:
        k.append(('Tek fatura', 'hata', 'PDF\'te birden çok fatura/alıcı var: %s' % ', '.join((b.get('faturaNolar') or []) + (b.get('vknler') or []))))
    bek = ortak.kurus_oku(o.get('toplam'))
    if b['tutarK'] is None or bek is None:
        k.append(('Tutar', 'hata', 'okunamadı'))
    else:
        k.append(('Tutar', 'ok' if abs(b['tutarK'] - bek) <= 1 else 'hata', '%s (sipariş %s)' % (b['tutar'], o.get('toplam'))))
    vkn = re.sub(r'\D', '', str((o.get('kurumsalBilgi') or {}).get('vkn') or ''))
    if vkn:
        k.append(('VKN/TC', 'ok' if vkn in b['vknler'] else 'hata', ', '.join(b['vknler']) or 'okunamadı'))
    ep = str(o.get('eposta') or '').lower().strip()
    if ep and b['eposta']:
        if b['eposta'] != ep and str(fno).startswith('STC') and vkn and vkn in b['vknler']:
            # 23.12.2026 (Labcal STC371): e-fatura GİB üzerinden gider, e-postaya değil. Aynı firmanın sonraki siparişinde cari
            # VKN ile bulunur ve kartta ilk siparişin e-postası kalır; VKN tutuyorsa e-posta farkı yüklemeyi durdurmaz.
            k.append(('E-posta', 'bilgi', '%s (e-fatura GİB üzerinden gider; VKN tutuyor, sorun değil)' % b['eposta']))
        else:
            k.append(('E-posta', 'ok' if b['eposta'] == ep else 'hata', b['eposta']))
    elif ep:
        k.append(('E-posta', 'bilgi', 'PDF\'te yok'))
    if b['siparisNo']:
        k.append(('Sipariş no', 'ok' if b['siparisNo'] == re.sub(r'^(HB|N11|PZ|KT)-', '', str(o.get('siparisNo'))) else 'hata', b['siparisNo']))
    else:
        k.append(('Sipariş no', 'bilgi', 'PDF\'te yok (eski fatura)'))
    ortak_ = _kelimeler(b['unvan']) & (_kelimeler((o.get('kurumsalBilgi') or {}).get('unvan')) | _kelimeler(o.get('isim')))
    k.append(('Ünvan', 'ok' if ortak_ else 'bilgi', b['unvan'] or 'okunamadı'))
    return k


def liste(siparisler, alt=None):
    """Sayfa için satırlar: Trendyol + kurumsal + Trendyol'da faturası yok siparişler.
    [{siparisNo, isim, toplam, faturaNo, paket, pdf, dosya, kontroller, hazir, neden}] ve klasörde eşleşmeyen PDF'ler."""
    kesilen = ortak.kesilenler()
    yuk = yuklenenler()
    harita, okunamayan = klasor_tara(alt)
    kullanilan = set()
    satirlar = []
    for o in siparisler or []:
        no = str(o.get('siparisNo') or '')
        # Trendyol, Hepsiburada (01.12.2026) ve N11 (07.12.2026). Hepsiburada'nın 01.12.2026, N11'in 08.12.2026 öncesi kurumsalları
        # DİA'da elle kesildi: bizde kaydı yoksa gösterilmez (yoksa hepsi "henüz kesilmedi" diye listeyi doldururdu)
        # 14.12.2026 kullanıcı: Koçtaş siparişe özel e-posta vermiyor; BİREYSEL (e-arşiv) faturalar da PDF olarak Koçtaş'a yüklenir
        kt_ = no.startswith(('KT-', 'PZ-'))   # 16.12.2026: Pazarama da (bireysel + kurumsal, link ile)
        if not no or not (o.get('kurumsal') or kt_):
            continue
        if kt_ and o.get('kilit') and not kesilen.get(no):
            continue   # Koçtaş'ta faturası olan eski sipariş (koctas_cek kilidi) ya da elle kesilecek sipariş
        if no.startswith('N11-') and not kesilen.get(no) and 'öncesi' in str(o.get('kilit') or ''):
            continue   # N11'in 08.12.2026 öncesi kurumsalı: elle kesildi (n11_cek.KURUMSAL_BASLANGIC)
        if o.get('faturaVar') or o.get('tyDurum') == 'iptal':
            continue
        if o.get('eskiKurumsal') and not kesilen.get(no):
            continue
        hb_ = no.startswith('HB-')
        x = {'siparisNo': no, 'isim': o.get('isim') or no, 'toplam': o.get('toplam') or '', 'tarih': o.get('tarih') or '',
             'pazar': 'Hepsiburada' if hb_ else 'N11' if no.startswith('N11-') else 'Pazarama' if no.startswith('PZ-') else 'Koçtaş' if no.startswith('KT-') else 'Trendyol',
             'faturaNo': '', 'paket': '', 'pdf': '', 'dosya': '', 'kontroller': [], 'hazir': False, 'neden': '', 'pdfYok': False,
             'kontrolVar': False}
        satirlar.append(x)
        kay = kesilen.get(no) or {}
        fno = str(kay.get('faturaNo') or '')
        x['faturaNo'] = fno
        # 03.12.2026 "Eksik PDF'leri al" düğmesi: kesilmiş, yüklenmemiş e-faturanın PDF'i klasörde yoksa (teslim edilmemiş ya da
        # KONTROL EDİLECEK olsa da) DİA'dan alınabilir. PDF almak yükleme değildir; yükleme kuralları değişmez.
        x['pdfYok'] = fno.startswith('STC') and not harita.get(fno) and not (no in yuk and yuk[no].get('sonuc') == 'yuklendi')
        # 03.12.2026 "KONTROL'ü doğrula" düğmesi: işaretli e-fatura DİA Fatura Listesi'nden (salt okunur) ve PDF'ten doğrulanabilir
        x['kontrolVar'] = fno.startswith('STC') and bool(kay.get('kontrol') or kay.get('not') == 'KONTROL EDİLECEK') and \
            not (no in yuk and yuk[no].get('sonuc') == 'yuklendi')
        if o.get('tyDurum') not in (None, 'teslim'):
            x['neden'] = 'henüz teslim edilmedi'
            continue
        if not fno:
            x['neden'] = 'henüz kesilmedi'
            continue
        if not fno.startswith('STC') and not (kt_ and fno.startswith('ETC')):
            x['neden'] = 'e-arşiv (ETC): DİA e-postayla gönderiyor, yüklenmez'
            continue
        if kay.get('kontrol') or kay.get('not') == 'KONTROL EDİLECEK':
            x['neden'] = 'kayıt KONTROL EDİLECEK olarak işaretli' + (
                (' · son doğrulama: ' + DOGRULAMA[no]) if DOGRULAMA.get(no) else " · \"KONTROL'ü doğrula\" ile DİA'dan doğrulanabilir")
            continue
        if no in yuk and yuk[no].get('sonuc') == 'yuklendi':
            x['neden'] = 'daha önce yüklendi (%s)' % yuk[no].get('zaman')
            continue
        # N11 faturayı paket no ile değil sipariş no (orderNumber) ile alıyor
        # Koçtaş (Mirakl) belgeyi kendi sipariş kimliğine (ör. 1107117431-D) bağlıyor
        paket = [o.get('n11Siparis') or no[4:]] if no.startswith('N11-') else [o.get('pzSiparisId')] if no.startswith('PZ-') else [o.get('ktSiparis')] if kt_ else \
            [p for p in (o.get('paketNo') or []) if p]
        paket = [p for p in paket if p]
        if len(paket) != 1:
            x['neden'] = '%s paket numarası %s (listeyi yeniden çekin)' % (x['pazar'], len(paket) or 'yok')
            continue
        x['paket'] = paket[0]
        yollar = harita.get(fno) or []
        if not yollar and kt_:
            # e-arşiv PDF'i "E-Arşiv Faturalar\Koçtaş" klasöründe (earsiv_pdf.py ile alınır)
            ea = os.path.join(ortak.MASAUSTU, 'E-Arşiv Faturalar', x['pazar'], fno + '.pdf')
            yollar = [ea] if os.path.isfile(ea) else []
        if not yollar:
            x['neden'] = 'PDF klasörde yok'
            continue
        if len(yollar) > 1:
            x['neden'] = 'klasörde bu faturanın %d PDF\'i var' % len(yollar)
            continue
        yol = yollar[0]
        kullanilan.add(yol)
        x['pdf'], x['dosya'] = yol, os.path.basename(yol)
        if os.path.getsize(yol) > EN_BUYUK:
            x['neden'] = 'PDF 10 MB\'tan büyük'
            continue
        x['kontroller'] = kontrol_et(o, fno, yol)
        bozuk = [a for a, d, _ in x['kontroller'] if d == 'hata']
        if bozuk:
            x['neden'] = 'PDF siparişle tutmuyor: ' + ', '.join(bozuk)
            continue
        x['hazir'] = True
    # Trendyol'a yüklenmiş faturaların PDF'leri "eşleşmeyen" sayılmaz; ayrı listede gösterilir (son 30)
    yuklenen = sorted(({'siparisNo': n, 'isim': x.get('isim'), 'faturaNo': x.get('faturaNo'), 'zaman': x.get('zaman'),
                        'sonuc': x.get('sonuc'), 'mesaj': x.get('mesaj')} for n, x in yuk.items()),
                      key=lambda x: ortak.kesim_zamani({'kesim': x.get('zaman')}) or _dt.datetime.min, reverse=True)[:30]
    yuklenen_fno = {x['faturaNo'] for x in yuklenen if x.get('sonuc') in ('yuklendi', 'zatenVar')}
    # 01.12.2026: kesilenlerde kaydı olan (ör. pazaryerinde faturası zaten olan, elle kesilmiş) faturaların PDF'leri de
    # "eşleşmeyen" sayılmaz; arşiv olarak klasörde durabilirler
    yuklenen_fno |= {str(x.get('faturaNo') or '') for x in kesilen.values() if x.get('faturaNo')}
    bos = [os.path.basename(y) for no, ys in harita.items() for y in ys if y not in kullanilan and no not in yuklenen_fno]
    bos += ['%s (%s)' % (f, n) for f, n in okunamayan]
    return satirlar, bos, yuklenen


def yukle(paket, pdf_yol):
    """PDF'i Trendyol'a yükler. Dönüş: (durum, mesaj) — durum 'yuklendi' | 'zatenVar' | 'hata'."""
    satici = ty.anahtar('saticiId')
    kimlik = base64.b64encode((ty.anahtar('apiKey') + ':' + ty.anahtar('apiSecret')).encode()).decode()
    with open(pdf_yol, 'rb') as f:
        veri = f.read()
    sinir = uuid.uuid4().hex
    govde = b''.join([
        ('--%s\r\nContent-Disposition: form-data; name="shipmentPackageId"\r\n\r\n%s\r\n' % (sinir, paket)).encode(),
        ('--%s\r\nContent-Disposition: form-data; name="file"; filename="fatura.pdf"\r\nContent-Type: application/pdf\r\n\r\n' % sinir).encode(),
        veri, ('\r\n--%s--\r\n' % sinir).encode()])
    for magaza in (None, 'TR'):
        basliklar = {'Authorization': 'Basic ' + kimlik, 'User-Agent': '%s - SelfIntegration' % satici,
                     'Content-Type': 'multipart/form-data; boundary=' + sinir, 'Accept': 'application/json'}
        if magaza:
            basliklar['storeFrontCode'] = magaza
        req = urllib.request.Request(ADRES.format(satici), data=govde, method='POST', headers=basliklar)
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return 'yuklendi', 'Trendyol kabul etti (%s)' % r.status
        except urllib.error.HTTPError as e:
            metin = e.read().decode('utf-8', 'replace')[:300]
            if e.code == 409:
                return 'zatenVar', 'Trendyol\'da bu pakete ait fatura zaten var'
            if e.code == 400 and 'storefront' in metin.lower() and not magaza:
                continue   # mağaza kodu istendi: TR ile bir kez daha
            if e.code in (401, 403):
                return 'hata', 'Trendyol API izni yok (%s): %s' % (e.code, metin)
            return 'hata', 'Trendyol %s: %s' % (e.code, metin)
        except OSError as e:
            return 'hata', 'Trendyol\'a bağlanılamadı: %s' % getattr(e, 'reason', e)
    return 'hata', 'Trendyol mağaza kodu (storeFrontCode) kabul edilmedi'


def kaydet(siparis_no, isim, fno, paket, yol, durum, mesaj, link='', yedek=''):
    k = yuklenenler()
    k[siparis_no] = {'isim': isim, 'faturaNo': fno, 'paket': paket, 'dosya': os.path.basename(yol or ''), 'sonuc': durum,
                     'mesaj': mesaj[:300], 'zaman': ortak.tr_zaman(), 'bilgisayar': ortak.BILGISAYAR}
    if link:
        k[siparis_no]['link'] = link
    if yedek:
        k[siparis_no]['yedek'] = yedek
    ortak.json_yaz(ortak.yol('trendyol_yuklenen.json'), k)


# ---------- Hepsiburada (01.12.2026) ----------
# Hepsiburada API'si PDF dosyası ALMIYOR: "Fatura Linki Gönderme" (PUT /packages/merchantid/{m}/packagenumber/{paket}/invoice)
# yalnız faturanın internetten indirilebilen linkini alıyor (kendi SSS'leri: ".pdf uzantılı http url"). PDF önce Appwrite'taki
# "faturalar" kutusuna konur (herkes okuyabilir, yalnız uygulama yazabilir), linki gönderilir. Kullanıcı kararı: link kalıcı,
# Appwrite'tan SİLİNMEZ (silinirse Hepsiburada'daki fatura bozulur). contentType "pdf" gönderilir: Hepsiburada linki ayrıca
# sorgulamaz (".../view" ile bittiği için uzantıya bakmasın).
AW_KUTU = 'faturalar'


def appwrite_yukle(fno, yol):
    """PDF'i Appwrite'a koyar (dosya kimliği = fatura no). Zaten varsa yeniden yüklemez. Dönüş: herkese açık link."""
    import appwrite_gonder as aw
    ay = dict(aw.AYAR, anahtar=aw.anahtar())
    if not ay['anahtar']:
        raise ortak.Hata('Appwrite anahtarı bu bilgisayarda yok')
    if not re.match(r'^[A-Z]{3}\d{13}$', fno or ''):
        raise ortak.Hata('Fatura numarası beklenen biçimde değil: %s' % fno)
    link = '%s/storage/buckets/%s/files/%s/view?project=%s' % (ay['endpoint'].rstrip('/'), AW_KUTU, fno, ay['projeId'])
    with open(yol, 'rb') as f:
        veri = f.read()
    sinir = uuid.uuid4().hex
    # permissions[]: kutu dosya bazlı izne geçince (16.12.2026) bu link yine açılabilsin
    govde = b''.join([
        ('--%s\r\nContent-Disposition: form-data; name="fileId"\r\n\r\n%s\r\n' % (sinir, fno)).encode(),
        ('--%s\r\nContent-Disposition: form-data; name="permissions[]"\r\n\r\nread("any")\r\n' % sinir).encode(),
        ('--%s\r\nContent-Disposition: form-data; name="file"; filename="%s.pdf"\r\nContent-Type: application/pdf\r\n\r\n' % (sinir, fno)).encode(),
        veri, ('\r\n--%s--\r\n' % sinir).encode()])
    req = urllib.request.Request('%s/storage/buckets/%s/files' % (ay['endpoint'].rstrip('/'), AW_KUTU), data=govde, method='POST',
                                 headers={'X-Appwrite-Project': ay['projeId'], 'X-Appwrite-Key': ay['anahtar'],
                                          'Content-Type': 'multipart/form-data; boundary=' + sinir})
    try:
        with urllib.request.urlopen(req, timeout=60):
            pass
    except urllib.error.HTTPError as e:
        metin = e.read().decode('utf-8', 'replace')[:300]
        if e.code == 409:   # aynı fatura daha önce konmuş: aynı linki kullan
            return link
        if e.code == 401:
            raise ortak.Hata("Appwrite anahtarının dosya izni yok (Storage: files.read/files.write): %s" % metin)
        raise ortak.Hata('Appwrite %s: %s' % (e.code, metin))
    except OSError as e:
        raise ortak.Hata("Appwrite'a bağlanılamadı: %s" % getattr(e, 'reason', e))
    return link


def hb_link_gonder(paket, siparis_no, link, fno):
    """Fatura linkini Hepsiburada'ya gönderir. Dönüş: (durum, mesaj) — 'yuklendi' | 'zatenVar' | 'hata'"""
    import json as _json
    import hepsiburada_cek as hbc
    b = hbc.Baglanti()
    govde = {'invoices': [{'orderNumber': re.sub(r'^HB-', '', siparis_no), 'invoiceLink': link, 'contentType': 'pdf',
                           'serialNumber': fno[:3], 'rowNumber': fno[3:]}]}
    req = urllib.request.Request('%s/packages/merchantid/%s/packagenumber/%s/invoice' % (hbc.KOK, b.merchant, paket),
                                 data=_json.dumps(govde).encode('utf-8'), method='PUT',
                                 headers={'Authorization': 'Basic ' + b.kimlik, 'User-Agent': b.ua,
                                          'Content-Type': 'application/json', 'Accept': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return 'yuklendi', 'Hepsiburada kabul etti (%s)' % r.status
    except urllib.error.HTTPError as e:
        metin = e.read().decode('utf-8', 'replace')[:300]
        if e.code == 409 or re.search(r'already|zaten|mevcut', metin, re.I):
            return 'zatenVar', "Hepsiburada'da bu pakete ait fatura zaten var: %s" % metin
        if e.code in (401, 403):
            return 'hata', 'Hepsiburada API izni yok (%s): %s' % (e.code, metin)
        return 'hata', 'Hepsiburada %s: %s' % (e.code, metin)
    except OSError as e:
        return 'hata', "Hepsiburada'ya bağlanılamadı: %s" % getattr(e, 'reason', e)


# ---------- N11 (07.12.2026, kullanıcı: "N11 de diğerleri gibi aynı olsun") ----------
# N11 de PDF almıyor, fatura LİNKİ alıyor: eski tip SOAP servisi SellerInvoiceService → SaveLinkSellerInvoice
# (WSDL https://api.n11.com/ws/SellerInvoiceService.wsdl; alanlar: auth{appKey, appSecret}, url, orderNumber, invoiceDateTime,
# invoiceNumber). Kurallar (n11 Mağaza Destek): https olmalı, linkteki dosya uzantısı pdf/png/jpeg, en çok 2048 karakter; her
# siparişte 1 aktif link (yeniden gönderilen eskisinin yerine geçer). PDF Hepsiburada'daki gibi Appwrite "faturalar" kutusuna
# konur (kalıcı, silinmez). Appwrite linki ".../view?project=..." diye bittiği için sonuna "&dosya=<fatura no>.pdf" eklenir;
# N11 uzantıyı linkin yolundan okuyup reddederse hata mesajı olduğu gibi gösterilir (ilk gerçek denemede görülecek).
N11_FATURA_ADRES = 'https://api.n11.com/ws/sellerInvoiceService/'


def _xml(s):
    return str(s or '').replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;')


def n11_link_gonder(siparis_no, link, fno, fatura_tarihi=''):
    """Fatura linkini N11'e gönderir. Dönüş: (durum, mesaj) — 'yuklendi' | 'zatenVar' | 'hata'"""
    import n11_cek as n11
    try:
        key, secret = n11.anahtar('appKey'), n11.anahtar('appSecret')
    except Exception as e:
        return 'hata', str(e)
    url = link if link.lower().split('?')[0].endswith('.pdf') or link.lower().endswith('.pdf') else link + '&dosya=%s.pdf' % fno
    if len(url) > 2048:
        return 'hata', 'Fatura linki 2048 karakterden uzun'
    zaman = fatura_tarihi or _dt.datetime.now().strftime('%d/%m/%Y %H:%M')
    govde = ('<?xml version="1.0" encoding="UTF-8"?>'
             '<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" xmlns:sch="http://www.n11.com/ws/schemas">'
             '<soapenv:Header/><soapenv:Body><sch:SaveLinkSellerInvoiceRequest>'
             '<auth><appKey>%s</appKey><appSecret>%s</appSecret></auth>'
             '<url>%s</url><orderNumber>%s</orderNumber><invoiceDateTime>%s</invoiceDateTime><invoiceNumber>%s</invoiceNumber>'
             '</sch:SaveLinkSellerInvoiceRequest></soapenv:Body></soapenv:Envelope>') % (
        _xml(key), _xml(secret), _xml(url), _xml(re.sub(r'^N11-', '', siparis_no)), _xml(zaman), _xml(fno))
    req = urllib.request.Request(N11_FATURA_ADRES, data=govde.encode('utf-8'), method='POST',
                                 headers={'Content-Type': 'text/xml; charset=utf-8', 'SOAPAction': ''})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            yanit = r.read().decode('utf-8', 'replace')
    except urllib.error.HTTPError as e:
        yanit = e.read().decode('utf-8', 'replace')
        if e.code in (401, 403):
            return 'hata', 'N11 API izni yok (%s): %s' % (e.code, yanit[:300])
    except OSError as e:
        return 'hata', "N11'e bağlanılamadı: %s" % getattr(e, 'reason', e)
    durum = re.search(r'<status>\s*([^<]*)</status>', yanit)
    hmesaj = re.search(r'<errorMessage>\s*([^<]*)</errorMessage>', yanit)
    if durum and durum.group(1).strip().lower() == 'success':
        return 'yuklendi', 'N11 kabul etti'
    m = (hmesaj.group(1).strip() if hmesaj else '') or re.sub(r'<[^>]+>', ' ', yanit)[:300]
    if re.search(r'already|zaten|mevcut', m, re.I):
        return 'zatenVar', "N11'de bu siparişe ait fatura zaten var: %s" % m
    return 'hata', 'N11: %s' % ' '.join(m.split())[:300]


# ---------- Pazarama (16.12.2026) ----------
# POST https://isortagimapi.pazarama.com/order/invoice-link {invoiceLink, orderid, deliveryCompanyId: null, trackingNumber: null}:
# null gönderilince fatura siparişin bütün ürünlerine yüklenir. PDF almaz, link alır. Siparişte fatura var mı diye sorulamıyor.
# Bireysel faturada ad/adres var ve "faturalar" kutusu kutu düzeyinde read("any") iken dosyaları dışarıdan LİSTELENEBİLİYOR.
# Bu yüzden Pazarama PDF'i izinsiz (gizli) konur, yalnız dosya jetonlu link verilir; kutu hâlâ herkese açıksa YÜKLENMEZ.
def _aw_istek(ay, yontem, yol, veri=None, tur='application/json'):
    import json as _json
    if isinstance(veri, dict):
        veri = _json.dumps(veri).encode('utf-8')
    b = {'X-Appwrite-Project': ay['projeId'], 'X-Appwrite-Key': ay['anahtar']}
    if veri is not None:
        b['Content-Type'] = tur
    with urllib.request.urlopen(urllib.request.Request(ay['endpoint'].rstrip('/') + yol, data=veri, method=yontem, headers=b), timeout=60) as r:
        return _json.loads(r.read().decode('utf-8') or '{}')


def appwrite_gizli_link(fno, yol):
    """PDF'i izinsiz koyar, yalnız jetonla açılan link döndürür; linkin PDF verdiği, jetonsuz VERMEDİĞİ denenir."""
    import appwrite_gonder as aw
    ay = dict(aw.AYAR, anahtar=aw.anahtar())
    if not ay['anahtar']:
        raise ortak.Hata('Appwrite anahtarı bu bilgisayarda yok')
    if not re.match(r'^[A-Z]{3}\d{13}$', fno or ''):
        raise ortak.Hata('Fatura numarası beklenen biçimde değil: %s' % fno)
    with open(yol, 'rb') as f:
        veri = f.read()
    kutu = '/storage/buckets/' + AW_KUTU
    fid = 'g-' + fno
    try:
        k = _aw_istek(ay, 'GET', kutu)
        if k.get('$permissions') or not k.get('fileSecurity'):
            raise ortak.Hata('Fatura kutusu herkese açık; müşteri bilgisi görünmesin diye yüklenmedi (kutu ayarı gerekli)')
        sinir = uuid.uuid4().hex
        govde = b''.join([
            ('--%s\r\nContent-Disposition: form-data; name="fileId"\r\n\r\n%s\r\n' % (sinir, fid)).encode(),
            ('--%s\r\nContent-Disposition: form-data; name="file"; filename="%s.pdf"\r\nContent-Type: application/pdf\r\n\r\n' % (sinir, fno)).encode(),
            veri, ('\r\n--%s--\r\n' % sinir).encode()])
        try:
            _aw_istek(ay, 'POST', kutu + '/files', govde, 'multipart/form-data; boundary=' + sinir)
        except urllib.error.HTTPError as e:
            if e.code != 409:   # 409: daha önce konmuş
                raise
        jy = '/tokens/buckets/%s/files/%s' % (AW_KUTU, fid)
        eski = [t for t in _aw_istek(ay, 'GET', jy).get('tokens') or [] if t.get('secret') and not t.get('expire')]
        jeton = (eski[0] if eski else _aw_istek(ay, 'POST', jy, {})).get('secret')
    except urllib.error.HTTPError as e:
        raise ortak.Hata('Appwrite %s: %s' % (e.code, e.read().decode('utf-8', 'replace')[:200]))
    except OSError as e:
        raise ortak.Hata("Appwrite'a bağlanılamadı: %s" % getattr(e, 'reason', e))
    if not jeton:
        raise ortak.Hata('Appwrite gizli link anahtarı vermedi')
    acik = '%s%s/files/%s/view?project=%s' % (ay['endpoint'].rstrip('/'), kutu, fid, ay['projeId'])
    link = '%s&token=%s&dosya=%s.pdf' % (acik, urllib.parse.quote(jeton, safe=''), fno)

    def pdf_mi(u):
        try:
            with urllib.request.urlopen(u, timeout=60) as r:
                return r.read() == veri
        except (urllib.error.HTTPError, OSError):
            return False
    if not pdf_mi(link):
        raise ortak.Hata("Faturanın linki açılmadı ya da içindeki PDF farklı; Pazarama'ya gönderilmedi")
    if pdf_mi(acik):
        raise ortak.Hata("Fatura anahtarsız da açılıyor; Pazarama'ya gönderilmedi")
    return link


def pz_link_gonder(siparis_id, link):
    """Dönüş: (durum, mesaj) — 'yuklendi' | 'zatenVar' | 'hata'"""
    import json as _json
    import pazarama_cek as pz
    if not re.match(r'^[0-9a-f]{8}-([0-9a-f]{4}-){3}[0-9a-f]{12}$', str(siparis_id or ''), re.I):
        return 'hata', 'Pazarama sipariş kimliği anlaşılamadı (%s)' % siparis_id
    try:
        t = pz.jeton()
    except Exception as e:
        return 'hata', str(e)[:300]
    req = urllib.request.Request('https://isortagimapi.pazarama.com/order/invoice-link', method='POST',
                                 data=_json.dumps({'invoiceLink': link, 'orderid': siparis_id, 'deliveryCompanyId': None,
                                                   'trackingNumber': None}).encode('utf-8'),
                                 headers={'Authorization': 'Bearer ' + t, 'User-Agent': pz.UA,
                                          'Content-Type': 'application/json', 'Accept': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            y = _json.loads(r.read().decode('utf-8', 'replace') or '{}')
    except urllib.error.HTTPError as e:
        return 'hata', 'Pazarama %s: %s' % (e.code, ' '.join(e.read().decode('utf-8', 'replace').split())[:300])
    except (OSError, ValueError) as e:
        return 'hata', 'Pazarama yanıtı alınamadı (%s); panelden bakın' % getattr(e, 'reason', e)
    if isinstance(y, dict) and y.get('success') is True:
        return 'yuklendi', 'Pazarama kabul etti'
    m = ' '.join(str((y or {}).get('userMessage') or (y or {}).get('message') or y).split())[:300]
    if re.search(r'already|zaten|mevcut', m, re.I):
        return 'zatenVar', "Pazarama'da bu siparişin faturası zaten var: %s" % m
    return 'hata', 'Pazarama: %s' % m


# ---------- Koçtaş (14.12.2026, kullanıcı: "bireyselleri de pdf olarak yükleyeceğiz koçtaşa") ----------
# Mirakl: GET /api/orders/documents?order_ids=… (yüklü belgeler), POST /api/orders/{order_id}/documents (OR74, multipart:
# "files" PDF + "order_documents" JSON {file_name, type_code}). Elle yüklenmiş faturada tür CUSTOMER_INVOICE, dosya adı
# "<fatura no>.pdf" görüldü (1107117431-D, ETC2026000002596). Siparişte müşteri faturası zaten varsa yeniden gönderilmez.
KT_ADRES = 'https://koctas.mirakl.net'


def _kt_istek(yol, veri=None, tur=None):
    import koctas_cek as kt
    try:
        anahtar = kt.anahtar()
    except Exception as e:
        raise ortak.Hata('Koçtaş API anahtarı okunamadı: %s' % e)
    b = {'Authorization': anahtar, 'Accept': 'application/json'}
    if tur:
        b['Content-Type'] = tur
    req = urllib.request.Request(KT_ADRES + yol, data=veri, method='POST' if veri is not None else 'GET', headers=b)
    with urllib.request.urlopen(req, timeout=60) as r:
        t = r.read().decode('utf-8', 'replace')
    import json as _json
    return _json.loads(t) if t.strip() else {}


def koctas_faturalari(kt_siparis):
    """Koçtaş'ta bu siparişe yüklenmiş müşteri faturalarının dosya adları"""
    d = _kt_istek('/api/orders/documents?order_ids=' + urllib.parse.quote(kt_siparis))
    return [x.get('file_name') or '' for x in d.get('order_documents') or [] if x.get('type') == 'CUSTOMER_INVOICE']


def koctas_yukle(kt_siparis, pdf_yol, fno):
    """PDF'i Koçtaş siparişine müşteri faturası olarak yükler. Dönüş: (durum, mesaj) — 'yuklendi' | 'zatenVar' | 'hata'"""
    import json as _json
    if not kt_siparis or not re.match(r'^\d{5,20}-[A-Z0-9]{1,3}$', str(kt_siparis)):
        return 'hata', 'Koçtaş sipariş kimliği anlaşılamadı (%s)' % kt_siparis
    try:
        var = koctas_faturalari(kt_siparis)
    except urllib.error.HTTPError as e:
        return 'hata', 'Koçtaş belgeleri okunamadı (%s): %s' % (e.code, e.read().decode('utf-8', 'replace')[:200])
    except (OSError, ortak.Hata) as e:
        return 'hata', "Koçtaş'a bağlanılamadı: %s" % getattr(e, 'reason', e)
    if var:
        return 'zatenVar', "Koçtaş'ta bu siparişin faturası zaten var (%s); yeniden gönderilmedi" % ', '.join(var)
    with open(pdf_yol, 'rb') as f:
        veri = f.read()
    ad_ = '%s.pdf' % fno
    sinir = uuid.uuid4().hex
    belge = _json.dumps({'order_documents': [{'file_name': ad_, 'type_code': 'CUSTOMER_INVOICE'}]})
    govde = b''.join([
        ('--%s\r\nContent-Disposition: form-data; name="files"; filename="%s"\r\nContent-Type: application/pdf\r\n\r\n' % (sinir, ad_)).encode(),
        veri,
        ('\r\n--%s\r\nContent-Disposition: form-data; name="order_documents"; filename="order_documents.json"\r\n'
         'Content-Type: application/json\r\n\r\n%s\r\n--%s--\r\n' % (sinir, belge, sinir)).encode()])
    try:
        y = _kt_istek('/api/orders/%s/documents' % urllib.parse.quote(kt_siparis), govde, 'multipart/form-data; boundary=' + sinir)
    except urllib.error.HTTPError as e:
        return 'hata', 'Koçtaş reddetti (%s): %s' % (e.code, ' '.join(e.read().decode('utf-8', 'replace').split())[:300])
    except (OSError, ortak.Hata) as e:
        return 'hata', "Koçtaş'a bağlanılamadı: %s" % getattr(e, 'reason', e)
    if y.get('errors_count'):
        return 'hata', 'Koçtaş: %s' % ' '.join(_json.dumps(y.get('order_documents') or y, ensure_ascii=False).split())[:300]
    # Yüklendiğini Koçtaş'tan geri okuyarak doğrula
    try:
        son = koctas_faturalari(kt_siparis)
    except Exception:
        son = []
    if ad_ in son:
        return 'yuklendi', 'Koçtaş kabul etti (siparişte görünüyor)'
    return 'yuklendi', 'Koçtaş kabul etti (siparişte henüz görünmedi; Koçtaş panelinden bakın)'


# ---------- Google Drive yedeği (01.12.2026) ----------
# Drive masaüstü programı Drive'ı bir sürücü harfiyle açıyor (bu bilgisayarda G:\Drive'ım). Yüklenen her faturanın PDF'i
# "WaweFinance Faturalar\<Pazaryeri>" klasörüne kopyalanır; Drive programı buluta kendisi yükler. Drive yoksa atlanır.
def drive_klasoru():
    import string
    for h in string.ascii_uppercase[3:]:
        for ad in ("Drive'ım", 'My Drive'):
            kok = '%s:\\%s' % (h, ad)
            if os.path.isdir(kok):
                return os.path.join(kok, 'WaweFinance Faturalar')
    return ''


def drive_yedekle(yol, fno, pazar):
    """PDF'i Drive'a kopyalar. Dönüş: kopyanın yolu ya da '' (Drive yok / kopyalanamadı)."""
    import shutil
    kok = drive_klasoru()
    if not kok or not yol or not os.path.isfile(yol):
        return ''
    try:
        hedef_k = os.path.join(kok, pazar)
        os.makedirs(hedef_k, exist_ok=True)
        hedef = os.path.join(hedef_k, '%s.pdf' % fno)
        if not os.path.isfile(hedef) or os.path.getsize(hedef) != os.path.getsize(yol):
            shutil.copy2(yol, hedef)
        return hedef
    except OSError:
        return ''


# 03.12.2026: yükleme hem masaüstündeki sayfadan hem siteden ("Fatura yükle") yapılabiliyor. İkisi aynı anda çalışırsa
# trendyol_yuklenen.json birbirini ezmesin ve aynı fatura iki kez gönderilmesin diye yüklemeler tek tek yapılır.
_YUKLEME_KILIDI = threading.Lock()


def pazaryerine_yukle(h):
    """Sayfadaki hazır satırı ilgili pazaryerine yükler, Drive'a yedekler, kaydeder. Dönüş: (durum, mesaj).
    Bu fatura bu arada (öbür sayfadan) yüklendiyse yeniden gönderilmez."""
    with _YUKLEME_KILIDI:
        k = yuklenenler().get(h['siparisNo']) or {}
        if k.get('sonuc') == 'yuklendi' and k.get('faturaNo') == h['faturaNo']:
            return 'zatenVar', 'Bu fatura daha önce yüklendi (%s); yeniden gönderilmedi' % (k.get('zaman') or '')
        return _pazaryerine_yukle(h)


def _pazaryerine_yukle(h):
    link = ''
    no_ = str(h.get('siparisNo') or '')
    if (h.get('pazar') == 'Pazarama') != no_.startswith('PZ-'):
        return 'hata', 'Pazaryeri ile sipariş numarası tutmuyor; yüklenmedi'
    if (h.get('pazar') == 'Koçtaş') != no_.startswith('KT-'):
        return 'hata', 'Pazaryeri ile sipariş numarası tutmuyor; yüklenmedi'
    if no_.startswith('PZ-'):
        try:
            durum_, mesaj = pz_link_gonder(h['paket'], appwrite_gizli_link(h['faturaNo'], h['pdf']))
        except ortak.Hata as e:
            durum_, mesaj = 'hata', str(e)
    elif no_.startswith('KT-'):
        durum_, mesaj = koctas_yukle(h['paket'], h['pdf'], h['faturaNo'])
    elif h.get('pazar') in ('Hepsiburada', 'N11'):
        try:
            link = appwrite_yukle(h['faturaNo'], h['pdf'])
        except ortak.Hata as e:
            durum_, mesaj = 'hata', str(e)
        else:
            if h.get('pazar') == 'N11':
                durum_, mesaj = n11_link_gonder(h['siparisNo'], link, h['faturaNo'])
            else:
                durum_, mesaj = hb_link_gonder(h['paket'], h['siparisNo'], link, h['faturaNo'])
    else:
        durum_, mesaj = yukle(h['paket'], h['pdf'])
    yedek = drive_yedekle(h['pdf'], h['faturaNo'], h.get('pazar') or 'Trendyol') if durum_ in ('yuklendi', 'zatenVar') else ''
    kaydet(h['siparisNo'], h['isim'], h['faturaNo'], h['paket'], h['pdf'], durum_, mesaj, link, yedek)
    return durum_, mesaj + ('' if not durum_ in ('yuklendi', 'zatenVar') else (' · Drive yedeği alındı' if yedek else ' · Drive yedeği alınamadı'))
