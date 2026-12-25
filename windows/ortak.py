# WaweFinance for DİA (Windows): DİA'ya dokunmayan ortak parçalar.
# Mac sürümü (kaynak_mac/dia_fatura.js) ile aynı mantık; işlev adları ve yorumlar oradakiyle eşleşir, nedenleri orada.
# Kayıtlar %APPDATA%\DIA Fatura altında (Mac'te ~/Library/Application Support/DIA Fatura); dosya biçimleri aynı,
# bu yüzden Mac'ten kopyalanan JSON'lar olduğu gibi kullanılır. DIA_FATURA_KLASOR ortam değişkeni klasörü değiştirir.
import datetime as dt
import getpass
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time

WINDOWS = sys.platform == 'win32'
PROGRAM = os.path.dirname(os.path.abspath(__file__))


def _klasor():
    if os.environ.get('DIA_FATURA_KLASOR'):
        return os.environ['DIA_FATURA_KLASOR']
    if WINDOWS:
        return os.path.join(os.environ.get('APPDATA') or os.path.expanduser('~'), 'DIA Fatura')
    return os.path.expanduser('~/Library/Application Support/DIA Fatura')


def _masaustu():
    # Masaüstü OneDrive'a taşınmış olabilir: Windows'a sorulur (CSIDL_DESKTOPDIRECTORY)
    if WINDOWS:
        try:
            import ctypes
            buf = ctypes.create_unicode_buffer(260)
            if ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, buf) == 0 and buf.value:
                return buf.value
        except Exception:
            pass
    return os.path.join(os.path.expanduser('~'), 'Desktop')


KLASOR = _klasor()
MASAUSTU = _masaustu()
os.makedirs(KLASOR, exist_ok=True)

# Şifre kasası burada, iş parçacıkları başlamadan bir kez seçilir. Yoksa ilk okuyan iş parçacıkları kurulu paketleri aynı anda
# tarıyor; EXE'de bu, açılışta çökmeye yol açtı (25.12.2026). Seçilemezse keyring eskisi gibi kendisi bulur.
if WINDOWS:
    try:
        import keyring
        from keyring.backends.Windows import WinVaultKeyring
        keyring.set_keyring(WinVaultKeyring())
    except Exception:
        pass

# Kaydın yapıldığı bilgisayar (sitede görünüyor). Alan adı Mac'ten kalma: "macKullanici" = bilgisayardaki kullanıcı adı.
BILGISAYAR = platform.node() or ''


def _kullanici():
    if WINDOWS:
        try:
            import ctypes
            n = ctypes.c_ulong(256)
            buf = ctypes.create_unicode_buffer(256)
            if ctypes.windll.secur32.GetUserNameExW(3, buf, ctypes.byref(n)) and buf.value:   # NameDisplay
                return buf.value
        except Exception:
            pass
    try:
        return getpass.getuser()
    except Exception:
        return ''


KULLANICI = _kullanici()


class Hata(Exception):
    def __init__(self, mesaj, atlanabilir=False, esc=False, durdur=False):
        super().__init__(mesaj)
        self.atlanabilir = atlanabilir
        self.esc = esc
        self.durdur = durdur   # yeniden deneme yok, kesim durur (ör. fatura numarası sırası bozuk, 19.11.2026)


class Kontrol(Hata):
    # 24.11.2026 (kullanıcı kuralları): sipariş KESİLMEZ, "KONTROL EDİLECEK" diye kilitlenir (kontrol.json) ve sıradakine geçilir.
    # Kaydet'e basılmadan atılır; açık DİA ekranı (fatura / cari kartı) kaydedilmeden kapatılır.
    def __init__(self, mesaj):
        super().__init__(mesaj)


def hata(m):
    raise Hata(m)


def cari_yok(m):
    # Cari DİA'da yok: henüz DİA'da hiçbir şey açılmadı, sipariş atlanıp sıradakine geçilebilir
    raise Hata(m, atlanabilir=True)


def s(f, *a):
    try:
        return f(*a)
    except Exception:
        return None


# ---------- dosyalar ----------
def yol(ad):
    return os.path.join(KLASOR, ad)


def json_oku(p, varsayilan=None):
    try:
        with open(p, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {} if varsayilan is None else varsayilan


def json_yaz(p, veri):
    gecici = p + '.tmp'
    with open(gecici, 'w', encoding='utf-8') as f:
        json.dump(veri, f, ensure_ascii=False, indent=1)
    # Windows'ta antivirüs/yedekleme dosyayı o an tutuyorsa os.replace PermissionError veriyor: kısa aralarla yeniden dene
    for deneme in range(8):
        try:
            os.replace(gecici, p)
            return
        except PermissionError:
            if deneme == 7:
                raise
            time.sleep(0.25 * (deneme + 1))


def tr_zaman(d=None):
    d = d or dt.datetime.now()
    return d.strftime('%d.%m.%Y %H:%M:%S')


# ---------- günlük (Masaüstü\DİA Fatura Kayıtları.txt) ----------
# Her satır anında yazılır (uygulama yarıda kapansa da o ana kadarki adımlar dosyada kalsın; Mac 22.10.2026).
class Gunluk(list):
    def __init__(self):
        super().__init__()
        self.yazilan = 0
        self.baslik = False
        self.canli = False
        self.yol = os.path.join(MASAUSTU, 'DİA Fatura Kayıtları.txt')

    def sifirla(self, canli=False):
        del self[:]
        self.yazilan = 0
        self.baslik = False
        self.canli = canli

    def push(self, satir):
        self.append(satir)
        if self.canli:
            s(self.yaz)

    def yaz(self):
        ek = ('' if self.baslik else '\n=== ' + dt.datetime.now().strftime('%d.%m.%Y %H:%M:%S') + ' ===\n') + \
            ''.join(l + '\n' for l in self[self.yazilan:])
        if ek:
            with open(self.yol, 'a', encoding='utf-8') as f:
                f.write(ek)
        self.yazilan = len(self)
        self.baslik = True
        return self.yol


log = Gunluk()

# Adım süreleri (hız ölçümü)
OLCUM = {'t': 0, 'adimlar': []}


def olc_basla():
    OLCUM['t'] = time.time()
    OLCUM['adimlar'] = []


def olc(ad):
    n = time.time()
    OLCUM['adimlar'].append('%s %.1f' % (ad, n - OLCUM['t']))
    OLCUM['t'] = n
    if ad in _OLC_ADIM:
        ilerleme_adim(_OLC_ADIM[ad])


# ---------- yardımcılar ----------
def buyuk(t):
    t = str(t).replace('i', 'İ').replace('ı', 'I').upper()
    return re.sub(r'\s+', ' ', t).strip()


def kurusa(fiyat):
    t = re.sub(r'[₺\s]|TL', '', str(fiyat), flags=re.I)
    if ',' in t:
        t = t.replace('.', '').replace(',', '.')
    elif re.search(r'\.\d{3}$', t):
        t = t.replace('.', '')
    try:
        n = float(t)
    except ValueError:
        n = float('nan')
    if not (n == n) or n <= 0:
        hata('Fiyat anlaşılamadı: %s' % fiyat)
    return int(round(n * 100))


def kurus_oku(x):
    # "1.439,97" / "427,44" / "3 447,50" → kuruş (okunamazsa None)
    t = re.sub(r'[₺\s  ]|TL', '', '' if x is None else str(x), flags=re.I)
    if not t:
        return None
    if ',' in t:
        t = t.replace('.', '').replace(',', '.')
    try:
        return int(round(float(t) * 100))
    except ValueError:
        return None


def tl(kurus):
    kurus = int(kurus)
    tam = '{:,}'.format(kurus // 100).replace(',', '.')
    return tam + ',' + ('%02d' % (kurus % 100))


def birim_fiyat(toplam_kurus, adet):
    if toplam_kurus % adet == 0:
        return tl(toplam_kurus // adet)
    v = int(round(toplam_kurus * 1000 / adet))   # 1/100000 TL
    tam = '{:,}'.format(v // 100000).replace(',', '.')
    kesir = ('%05d' % (v % 100000)).rstrip('0').ljust(2, '0')
    return tam + ',' + kesir


# Varyant Miktar Girişi (SCF2010) beden sütunları: "7 / S", "8 / M", "9 / L", "10 / XL" (sütun sırası, 0 = 7/S)
BEDENLER = {'S': 0, 'M': 1, 'L': 2, 'XL': 3, '7': 0, '8': 1, '9': 2, '10': 3}


def beden_sutunu(b, no):
    k = str(b).strip().upper()
    if k not in BEDENLER:
        hata(no + 'tanımlı olmayan beden: %s (S, M, L, XL)' % b)
    return BEDENLER[k]


def kargo_kisa(k):
    if re.search(r'trendyol', k, re.I):
        return 't'
    if re.search(r'aras', k, re.I):
        return 'ar'
    if re.search(r'hepsi\s*jet', k, re.I):
        return 'hepsi'      # DİA: HEPSİJET
    if re.search(r's[üu]rat', k, re.I):
        return 'sür'        # DİA: SÜRAT KARGO
    hata('Tanımlı olmayan kargo: %s (Trendyol Express, Aras, HepsiJET, Sürat)' % k)


_STOK_CEVIRI = None


def stok_cevir(kod):
    global _STOK_CEVIRI
    if _STOK_CEVIRI is None:
        e = json_oku(yol('eslestirme.json'))
        _STOK_CEVIRI = {re.sub(r'\s+', '', k.upper()): v for k, v in (e.get('stok') or {}).items()}
    return _STOK_CEVIRI.get(re.sub(r'\s+', '', kod.upper()), kod)


# Yapıştırılan metni siparişlere çevirir (Mac'teki coz() ile aynı kurallar).
STOK_KODU = re.compile(r'^(?=.*\d)(?=.*[A-Za-zÇĞİÖŞÜçğıöşü])[\wÇĞİÖŞÜçğıöşü*,./-]{4,}$')
SAYI = re.compile(r'^₺?\s*\d[\d.,]*\s*(TL)?$', re.I)
_ANAHTARLAR = {'stokkodu': 'stok', 'stok': 'stok', 'kod': 'stok', 'fiyat': 'fiyat', 'tutar': 'fiyat', 'tarih': 'tarih',
               'adet': 'adet', 'miktar': 'adet', 'kargo': 'kargo', 'indirim': 'indirim', 'beden': 'beden', 'isim': 'isim',
               'ad': 'isim', 'ünvan': 'isim', 'unvan': 'isim', 'müşteri': 'isim', 'musteri': 'isim', 'cari': 'cari',
               'carikodu': 'cari', 'hesapkodu': 'cari'}
_KALEM_ALANI = {'fiyat', 'adet', 'indirim', 'beden'}


def _kucuk_tr(t):
    return t.replace('I', 'ı').replace('İ', 'i').lower()


def coz(metin):
    siparisler = []
    durum = {'cur': None, 'kalem': None}

    def anahtar(k):
        k = re.sub(r'\s+', '', _kucuk_tr(k))
        return 'esitle' if k.startswith('fatura') else _ANAHTARLAR.get(k)

    def yeni_siparis(isim):
        durum['cur'] = {'isim': isim, 'kalemler': []}
        durum['kalem'] = None
        siparisler.append(durum['cur'])

    def siparis():
        if not durum['cur']:
            yeni_siparis('')
        return durum['cur']

    def isim_koy(isim):
        if durum['cur'] and not durum['cur']['isim']:
            durum['cur']['isim'] = isim
        else:
            yeni_siparis(isim)

    def yeni_kalem(stok):
        siparis()
        durum['kalem'] = {'stok': stok}
        durum['cur']['kalemler'].append(durum['kalem'])

    for satir in re.split(r'\r\n|\r|\n', metin):
        satir = satir.strip()
        if not satir:
            continue
        parca = re.split(r'\s*;\s*', satir)
        if len(parca) >= 6:
            siparisler.append({'isim': parca[0], 'kalemler': [{'stok': parca[1], 'adet': parca[2], 'fiyat': parca[3]}],
                               'kargo': parca[4], 'tarih': parca[5]})
            durum['cur'] = None
            durum['kalem'] = None
            continue
        m = re.match(r'^([^:]+?)\s*:\s*(.*)$', satir)
        if not m:
            if re.match(r'^\d{2}\.\d{2}\.\d{4}$', satir):
                siparis()['tarih'] = satir
            elif re.match(r'^(trendyol|aras|hepsi\s*jet|s[üu]rat)', satir, re.I):
                siparis()['kargo'] = satir
            elif STOK_KODU.match(satir):
                yeni_kalem(satir)
            elif SAYI.match(satir) and durum['kalem'] and 'fiyat' not in durum['kalem']:
                durum['kalem']['fiyat'] = satir
            else:
                isim_koy(satir)
            continue
        k = anahtar(m.group(1))
        if not k:
            hata('Tanınmayan satır: ' + satir)
        if k == 'isim':
            isim_koy(m.group(2))
        elif k == 'stok':
            yeni_kalem(m.group(2))
        elif k in _KALEM_ALANI:
            if not durum['kalem']:
                hata('Stok kodundan önce gelen satır: ' + satir)
            if k in durum['kalem']:
                hata('Aynı ürün için ikinci kez %s: %s (her ürün için önce stok kodunu yazın)' % (m.group(1).strip(), satir))
            durum['kalem'][k] = m.group(2)
        else:
            siparis()[k] = m.group(2)

    sonuc = []
    for i, o in enumerate(siparisler):
        no = '%d. sipariş (%s): ' % (i + 1, o.get('isim') or '?')
        if not o.get('isim'):
            hata(no + 'müşteri adı eksik')
        if not o['kalemler']:
            hata(no + 'stok kodu eksik')
        for k in ('tarih', 'kargo'):
            if not o.get(k):
                hata(no + k + ' eksik')
        if not re.match(r'^\d{2}\.\d{2}\.\d{4}$', o['tarih'].strip()):
            hata(no + 'tarih GG.AA.YYYY olmalı: ' + o['tarih'])
        kalemler = []
        for j, k in enumerate(o['kalemler']):
            kn = no + '%d. ürün (%s): ' % (j + 1, k['stok'])
            if not k.get('fiyat'):
                hata(kn + 'fiyat eksik')
            try:
                adet = float(str(k.get('adet') or '1').replace(',', '.'))
            except ValueError:
                adet = 0
            if not adet > 0 or int(adet) != adet:
                hata(kn + 'adet tam sayı olmalı: %s' % k.get('adet'))
            adet = int(adet)
            kurus = kurusa(k['fiyat'])
            aciklama = ''
            if 'indirim' in k:
                ind = kurusa(k['indirim']) if re.sub(r'[₺\s]|TL', '', str(k['indirim']), flags=re.I) else 0
                if ind >= kurus:
                    hata(kn + 'indirim fiyattan büyük olamaz')
                birim = birim_fiyat(kurus - ind, adet)
                aciklama = ' (%s − %s = %s)' % (tl(kurus), tl(ind), tl(kurus - ind))
            else:
                birim = birim_fiyat(kurus, 1)
            ty_kod = k['stok'].strip()
            dia_kod = stok_cevir(ty_kod)
            kalemler.append({'stok': dia_kod, 'tyStok': ty_kod if dia_kod != ty_kod else '', 'adet': str(adet), 'fiyat': birim,
                             'fiyatGiris': birim.replace('.', ''), 'aciklama': aciklama,
                             'beden': beden_sutunu(k['beden'], kn) if k.get('beden') else None,
                             'bedenAd': k['beden'].strip().upper() if k.get('beden') else ''})
        esitle = tl(kurusa(o['esitle'])) if o.get('esitle') else None
        if esitle and any(k['aciklama'] for k in kalemler):
            hata(no + '"Faturalanacak" ile ürün İndirim satırı birlikte kullanılamaz')
        sonuc.append({'isim': o['isim'].strip(), 'cari': (o.get('cari') or '').strip(), 'kalemler': kalemler, 'esitle': esitle,
                      'esitleGiris': esitle.replace('.', '') if esitle else None, 'kargo': kargo_kisa(o['kargo']),
                      'kargoAd': o['kargo'].strip(), 'tarih': o['tarih'].strip()})
    return sonuc


def ozet_satiri(o):
    kalemler = ' + '.join(
        k['stok'] + (' (%s %s)' % (o.get('pazarAd') or 'Trendyol', k['tyStok']) if k.get('tyStok') else '') +
        (' (%s)' % k['bedenAd'] if k.get('bedenAd') else '') + ' %s x %s%s' % (k['adet'], k['fiyat'], k.get('aciklama') or '')
        for k in o['kalemler'])
    return o['isim'] + (' [%s]' % o['cari'] if o.get('cari') else '') + ' · ' + kalemler + \
        (' → G.Toplam ' + o['esitle'] if o.get('esitle') else '') + ' · ' + o.get('kargoAd', '') + ' · ' + o.get('tarih', '')


def beklenen_toplam_k(o):
    # Faturanın olması gereken G. Toplam'ı (kuruş): eşitle varsa o, yoksa pazaryeri toplamı, yoksa kalemlerden
    if o.get('esitle'):
        return kurus_oku(o['esitle'])
    if o.get('toplam'):
        return kurus_oku(o['toplam'])
    t = 0.0
    for k in o['kalemler']:
        t += float(str(k['fiyat']).replace('.', '').replace(',', '.')) * float(k['adet']) * 100
    return int(round(t))


# ---------- tercihler (ayarlar.json) ----------
TEMALAR = json_oku(os.path.join(PROGRAM, 'temalar.json'), {'tonlar': {}, 'adlar': {}})


def tercihler():
    return json_oku(yol('ayarlar.json'))


# Bireysel (Trendyol commercial false) siparişte alıcı adında bu ifadeler geçerse kesilmez, KONTROL EDİLECEK (24.11.2026,
# kullanıcı: Kılavuz Paz Tic ve San Ltd Şti bireysel gelmişti). ayarlar.json'daki "sirketKelimeleri" ile değiştirilebilir;
# her ifade kelime olarak aranır (büyük/küçük harf ve noktalar önemsiz: "a.ş." = "AŞ" = "A.Ş.").
SIRKET_KELIMELERI = ['Ltd', 'Şti', 'A.Ş.', 'Anonim', 'Limited', 'Tic', 'San', 'Paz']


def sirket_kelimeleri():
    t = tercihler()
    if not isinstance(t.get('sirketKelimeleri'), list):
        t['sirketKelimeleri'] = SIRKET_KELIMELERI   # dosyada görünsün, elle düzenlenebilsin
        s(json_yaz, yol('ayarlar.json'), t)
    return [str(x) for x in t['sirketKelimeleri'] if str(x).strip()]


def kontrol_ayarlari():
    # Pencerdeki "Kontroller" sayfası için (24.11.2026): şirket adı kontrolü açık mı, kelimeler, kilitli siparişler
    t = tercihler()
    return {'sirketKontrol': t.get('sirketKontrol', True) is not False, 'sirketKelimeleri': sirket_kelimeleri(),
            'kilitler': [dict(x, siparisNo=n) for n, x in sorted(kontrol_listesi().items(), key=lambda a: a[1].get('zaman') or '', reverse=True)
                         if x.get('kalici') or not x.get('acildi')]}


def kontrol_ayari_kaydet(acik, kelimeler):
    t = tercihler()
    t['sirketKontrol'] = acik is True
    temiz = []
    for k in kelimeler if isinstance(kelimeler, list) else []:
        k = ' '.join(str(k or '').split())[:40]
        if k and k.lower() not in [x.lower() for x in temiz]:
            temiz.append(k)
    t['sirketKelimeleri'] = temiz[:100]
    json_yaz(yol('ayarlar.json'), t)
    return kontrol_ayarlari()


def sirket_adi_mi(isim, kelimeler):
    # Eşleşen ifade ya da ''. Noktalar atılıp kelime sınırıyla aranır ("Tic." eşleşir, "Ticaret" ve "Sanem" eşleşmez)
    duz = ' ' + re.sub(r'[\s.,;:/()\-]+', ' ', buyuk(str(isim or '')).replace('.', '')) + ' '
    for k in kelimeler:
        kk = re.sub(r'[\s.,;:/()\-]+', ' ', buyuk(k).replace('.', '')).strip()
        if kk and (' %s ' % kk) in duz:
            return k
    return ''


# ---------- KONTROL EDİLECEK (kesilmeden kilitlenen siparişler, kontrol.json) ----------
# {sipariş no: {isim, neden, zaman, acildi?, kalici?}}. acildi: kullanıcı kilidi kaldırdı (otomatik kontroller bir daha
# kilitlemez). kalici: kullanıcı "bir daha kesme" dedi, listeden kaldırılamaz.
def kontrol_listesi():
    return json_oku(yol('kontrol.json'))


def kontrol_ekle(o, neden, kalici=False):
    no = str((o or {}).get('siparisNo') or '')
    if not no:
        return
    k = kontrol_listesi()
    k[no] = {'isim': (o or {}).get('isim') or '', 'neden': str(neden or '')[:400], 'zaman': tr_zaman(), 'bilgisayar': BILGISAYAR}
    if kalici:
        k[no]['kalici'] = True
    json_yaz(yol('kontrol.json'), k)


def kontrol_kaldir(no):
    k = kontrol_listesi()
    x = k.get(no)
    if not x or x.get('kalici'):
        return False
    x['acildi'] = tr_zaman()
    json_yaz(yol('kontrol.json'), k)
    return True


def tercih_kaydet(anahtar, deger):
    if anahtar == 'cariAc':   # "Cari yoksa aç" modu (açık/kapalı)
        t = tercihler()
        t['cariAc'] = deger is True
        s(json_yaz, yol('ayarlar.json'), t)
        return
    if anahtar not in ('tema', 'pazar'):
        return
    gecerli = {'tema': ['', 'gece', 'neon', 'ametist', 'lacivert'] + list(TEMALAR['tonlar']), 'pazar': ['ty', 'hb', 'n11', 'pz', 'kt']}[anahtar]
    if str(deger or '') not in gecerli:
        return
    t = tercihler()
    t[anahtar] = str(deger or '')
    s(json_yaz, yol('ayarlar.json'), t)


def pencere_html():
    # Tema hiç seçilmediyse varsayılan Siyah; "Sistem" ('') de geçerli bir seçim
    t = tercihler()
    temiz = {'tema': re.sub(r'[^a-z]', '', str(t['tema'] if 'tema' in t else 'siyah')),
             'pazar': re.sub(r'[^a-z0-9]', '', str(t.get('pazar') or '')), 'cariAc': t.get('cariAc') is True}
    tonlar = TEMALAR['tonlar']
    with open(os.path.join(PROGRAM, 'arayuz.html'), encoding='utf-8') as f:
        html = f.read()
    html = html.replace('<head>', '<head><script>window.TERCIH=%s;window.SITE_TEMA=%s</script>' %
                        (json.dumps(temiz, ensure_ascii=False), json.dumps(tonlar)), 1)
    if temiz['tema'] in tonlar:
        kok = ' data-arka="%s" data-ton="%s"' % (temiz['tema'], tonlar[temiz['tema']])
    elif temiz['tema']:
        kok = ' data-tema="%s"' % temiz['tema']
    else:
        kok = ''
    return html.replace('<html lang="tr">', '<html lang="tr"' + kok + '>', 1) if kok else html


# ---------- şifreler ----------
# Mac'te Anahtar Zinciri; Windows'ta Kimlik Bilgisi Yöneticisi (keyring). Servis/hesap adları aynı.
TY_SERVIS = 'DIA Fatura Trendyol'
HB_SERVIS = 'DIA Fatura Hepsiburada'
N11_SERVIS = 'DIA Fatura N11'
PZ_SERVIS = 'DIA Fatura Pazarama'
KT_SERVIS = 'DIA Fatura Koctas'
AW_SERVIS = 'DIA Fatura Appwrite'
GH_SERVIS = 'DIA Fatura GitHub'
PAZAR_AYAR = {
    'kt': {'servis': KT_SERVIS, 'ad': 'Koçtaş', 'alanlar': [   # 11.12.2026
        {'hesap': 'apiKey', 'baslik': 'API anahtarı (Koçtaş Satış Ortağım (Mirakl) → Profil → API anahtarı):', 'gizli': True}]},
    'pz': {'servis': PZ_SERVIS, 'ad': 'Pazarama', 'alanlar': [   # 11.12.2026
        {'hesap': 'apiKey', 'baslik': 'API Key (Pazarama İş Ortağım → Hesabım → Entegrasyon Bilgileri):', 'gizli': True},
        {'hesap': 'apiSecret', 'baslik': 'API Secret:', 'gizli': True}]},
    'n11': {'servis': N11_SERVIS, 'ad': 'N11', 'alanlar': [
        {'hesap': 'appKey', 'baslik': 'App Key (N11 mağaza paneli → Hesabım → API Hesap Bilgileri; anahtar etkin olmalı):', 'gizli': True},
        {'hesap': 'appSecret', 'baslik': 'App Secret:', 'gizli': True}]},
    'ty': {'servis': TY_SERVIS, 'ad': 'Trendyol', 'alanlar': [
        {'hesap': 'saticiId', 'baslik': 'Satıcı ID (Trendyol satıcı paneli → Hesap Bilgilerim → Entegrasyon Bilgileri):', 'gizli': False},
        {'hesap': 'apiKey', 'baslik': 'API Key:', 'gizli': True},
        {'hesap': 'apiSecret', 'baslik': 'API Secret:', 'gizli': True}]},
    'hb': {'servis': HB_SERVIS, 'ad': 'Hepsiburada', 'alanlar': [
        {'hesap': 'merchantId', 'baslik': 'Merchant ID (Hepsiburada satıcı paneli → Bilgilerim → Entegrasyon):', 'gizli': False},
        {'hesap': 'servisAnahtari', 'baslik': 'Servis Anahtarı (Bilgilerim → Entegrasyon → Entegratör Bilgileri → Servis Anahtarı):', 'gizli': True},
        {'hesap': 'kullaniciAdi', 'baslik': 'Entegratör kullanıcı adı (isteklerde User-Agent olarak gönderilir):', 'gizli': False}]},
    # Windows'ta yeni: Mac'te Appwrite anahtarı elle Anahtar Zinciri'ne konmuştu, burada uygulamadan girilir
    'aw': {'servis': AW_SERVIS, 'ad': 'Appwrite', 'alanlar': [
        {'hesap': 'anahtar', 'baslik': 'Appwrite API anahtarı (dia-fatura projesi; Mac\'teki uygulamanın kullandığı anahtar):', 'gizli': True}]},
    # 24.12.2026: EXE'nin kendini güncellemesi (guncelle.py); yalnız okuma yetkili anahtar yeter
    'gh': {'servis': GH_SERVIS, 'ad': 'Güncelleme', 'alanlar': [
        {'hesap': 'anahtar', 'baslik': 'GitHub anahtarı (yalnız wawefinance-kaynak deposu, Contents: Read-only):', 'gizli': True}]},
    # 01.12.2026 (kullanıcı: "telefonuma bildirim gelsin"): kesim olayları Telegram botuyla telefona gönderilir
    'tg': {'servis': 'DIA Fatura Telegram', 'ad': 'Telegram bildirimleri', 'alanlar': [
        {'hesap': 'botToken', 'baslik': "Telegram bot anahtarı (Telegram'da @BotFather → /newbot sonunda verilen, 123456:ABC... "
                                         "biçimindeki token).\n\nKaydetmeden ÖNCE telefonda botunuzu açıp Başlat'a basın.", 'gizli': True}]},
}
TG_SERVIS = PAZAR_AYAR['tg']['servis']


def _tg_istek(token, yontem, veri=None, sure=10):
    import urllib.request
    import urllib.parse
    url = 'https://api.telegram.org/bot%s/%s' % (token, yontem)
    istek = urllib.request.Request(url, data=urllib.parse.urlencode(veri).encode() if veri else None)
    with urllib.request.urlopen(istek, timeout=sure) as r:
        return json.loads(r.read().decode('utf-8'))


def telegram_baglan():
    """Bot anahtarı kaydedildikten sonra: bota en son yazan sohbet (kullanıcının Başlat'ı) bulunur, ayarlar.json'a yazılır,
    deneme mesajı gönderilir. Dönüş: (True, mesaj) | (False, neden)."""
    token = sifre_oku(TG_SERVIS, 'botToken')
    if not token:
        return False, 'Bot anahtarı kayıtlı değil'
    try:
        r = _tg_istek(token, 'getUpdates')
    except Exception as e:
        return False, 'Telegram\'a ulaşılamadı ya da anahtar yanlış (%s)' % e
    sohbet = None
    for u in reversed(r.get('result') or []):
        m = u.get('message') or u.get('my_chat_member') or {}
        c = (m.get('chat') or {})
        if c.get('id'):
            sohbet = c['id']
            break
    if not sohbet:
        return False, "Bota henüz mesaj gelmemiş: telefonda botunuzu açıp Başlat'a (ya da herhangi bir mesaj) basın, sonra yeniden kaydedin"
    a = json_oku(yol('ayarlar.json'))
    a['telegramSohbet'] = sohbet
    json_yaz(yol('ayarlar.json'), a)
    try:
        _tg_istek(token, 'sendMessage', {'chat_id': sohbet, 'text': '✅ WaweFinance bildirimleri açıldı. Fatura kesimleri buraya gelecek.'})
    except Exception as e:
        return False, 'Sohbet bulundu ama deneme mesajı gönderilemedi (%s)' % e
    return True, 'Telegram bağlandı; telefona deneme mesajı gönderildi.'


BILDIRIM_DINLEYICI = []   # 02.12.2026: aynı bildirimler sitenin "Olay akışı"na da gider (site_komut)


def telegram(metin):
    """Kesim olayını telefona gönderir. Arka planda, beklemeden; ayar yoksa ya da Telegram'a ulaşılamazsa sessizce geçer
    (kesim hiçbir zaman bildirim yüzünden durmaz)."""
    for f_ in list(BILDIRIM_DINLEYICI):
        try:
            f_(metin)
        except Exception:
            pass
    try:
        sohbet = json_oku(yol('ayarlar.json')).get('telegramSohbet')
        token = sohbet and sifre_oku(TG_SERVIS, 'botToken')
        if not token:
            return
        import threading

        def gonder_():
            try:
                _tg_istek(token, 'sendMessage', {'chat_id': sohbet, 'text': str(metin)[:3500], 'disable_web_page_preview': 'true'})
            except Exception:
                pass
        threading.Thread(target=gonder_, daemon=True).start()
    except Exception:
        pass


def sifre_oku(servis, hesap):
    if WINDOWS:
        try:
            import keyring
            return keyring.get_password(servis, hesap)
        except Exception:
            return None
    r = subprocess.run(['/usr/bin/security', 'find-generic-password', '-s', servis, '-a', hesap, '-w'], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def sifre_yaz(servis, hesap, deger):
    if WINDOWS:
        import keyring
        keyring.set_password(servis, hesap, deger)
        return True
    r = subprocess.run(['/usr/bin/security', 'add-generic-password', '-U', '-s', servis, '-a', hesap, '-w', deger], capture_output=True)
    return r.returncode == 0


# ---------- alt süreçler ----------
def _python():
    # pythonw.exe ile açıldıysa da betikler aynı Python ile çalışır; konsol penceresi açılmaz
    return sys.executable


def _gizli():
    return {'creationflags': 0x08000000} if WINDOWS else {}   # CREATE_NO_WINDOW


def _ortam():
    e = dict(os.environ)
    e['DIA_FATURA_KLASOR'] = KLASOR
    e['PYTHONIOENCODING'] = 'utf-8'
    return e


def betik_calistir(betik, args, sure, bekle_cb=None):
    # Çıktı dosyaya yazılır (büyük JSON boruyu doldurup süreci kilitlemesin); beklerken bekle_cb() çağrılır
    fd, cikis = tempfile.mkstemp(prefix='wawefinance_', suffix='.json')
    os.close(fd)
    try:
        with open(cikis, 'wb') as f:
            p = subprocess.Popen([_python(), os.path.join(PROGRAM, betik)] + list(args), stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.DEVNULL,
                                 env=_ortam(), **_gizli())
            son = time.time() + sure
            while p.poll() is None:
                if time.time() > son:
                    p.kill()
                    return None, 'zaman aşımı'
                if bekle_cb:
                    bekle_cb()
                time.sleep(0.1)
        with open(cikis, encoding='utf-8') as f:
            return f.read().strip(), p.returncode
    finally:
        s(os.remove, cikis)


def trendyol_cek(bas, bit, pazar, bekle_cb=None, ekle=None, bekleyen=False):
    betik = {'hb': 'hepsiburada_cek.py', 'n11': 'n11_cek.py', 'pz': 'pazarama_cek.py', 'kt': 'koctas_cek.py'}.get(pazar, 'trendyol_cek.py')
    if ekle and pazar not in ('hb', 'ty'):   # sipariş no ile ekleme: Hepsiburada (15.12.2026) ve Trendyol (23.12.2026)
        hata('Sipariş no ile ekleme yalnız Hepsiburada ve Trendyol için')
    cikti, kod = betik_calistir(betik, [bas, bit, KLASOR] + ([','.join(ekle)] if ekle else ['bekleyen'] if bekleyen and pazar == 'hb' else []), 4 * 60, bekle_cb)
    if cikti is None:
        hata('Çekme 4 dakikada bitmedi; internet bağlantısını kontrol edip yeniden deneyin')
    if not cikti:
        hata('Çekme sonuç vermedi (çıkış kodu %s)' % kod)
    v = json.loads(cikti)
    if isinstance(v, dict) and v.get('hata'):
        hata(v['hata'])
    # Betik bazı siparişleri okuyamadıysa {"liste": [...], "uyari": "..."} döner (19.11.2026): uyarı CEKIM_UYARI'da
    CEKIM_UYARI[0] = ''
    if isinstance(v, dict) and 'liste' in v:
        CEKIM_UYARI[0] = str(v.get('uyari') or '')
        return v['liste']
    return v


CEKIM_UYARI = ['']


# ---------- Appwrite eşitlemesi ----------
# Ana kayıt Appwrite, kesilenler.json onun yerel kopyası. Her değişiklik appwrite_sira\ altına ayrı dosya olarak bırakılır;
# appwrite_gonder.py arka planda gönderip siler. Buradaki hiçbir hata kesimi durdurmaz.
AW = {'gorev': None, 'son': 0.0, 'sayac': 0}


def appwrite_gonder():
    try:
        if AW['gorev'] and AW['gorev'].poll() is None:
            return
        AW['son'] = time.time()
        AW['gorev'] = subprocess.Popen([_python(), os.path.join(PROGRAM, 'appwrite_gonder.py')], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                       stderr=subprocess.DEVNULL, env=_ortam(), **_gizli())
    except Exception:
        pass


def appwrite_sirala(is_):
    try:
        klasor = yol('appwrite_sira')
        os.makedirs(klasor, exist_ok=True)
        is_['bilgisayar'] = BILGISAYAR
        is_['macKullanici'] = KULLANICI
        AW['sayac'] += 1
        json_yaz(os.path.join(klasor, '%d-%03d.json' % (int(time.time() * 1000), AW['sayac'] % 1000)), is_)
        appwrite_gonder()
    except Exception:
        pass


def appwrite_kesilen(siparis_no, kayit, neden=None):
    appwrite_sirala({'tablo': 'kesilenler', 'siparisNo': siparis_no, 'kayit': kayit,
                     'kaldirildi': dt.datetime.utcnow().isoformat() + 'Z' if neden else None, 'neden': neden})


def appwrite_hatali():
    # Appwrite'ın reddettiği (gönderilemeyip appwrite_hatali\ altına ayrılmış) kesilen kayıtları: [siparisNo]
    klasor = yol('appwrite_hatali')
    l = []
    try:
        for f in sorted(os.listdir(klasor)):
            if f.endswith('.json'):
                v = json_oku(os.path.join(klasor, f))
                l.append(str(v.get('siparisNo') or f) if isinstance(v, dict) else f)
    except OSError:
        pass
    return l


def appwrite_hatali_yeniden_dene():
    # Program her açılışta ayrılmış kayıtları bir kez daha sıraya koyar (19.11.2026): önceden bir daha hiç gönderilmiyordu.
    # Yine reddedilirse gönderici onları tekrar appwrite_hatali\ altına ayırır.
    kaynak, hedef = yol('appwrite_hatali'), yol('appwrite_sira')
    try:
        dosyalar = [f for f in os.listdir(kaynak) if f.endswith('.json')]
    except OSError:
        return 0
    os.makedirs(hedef, exist_ok=True)
    n = 0
    for f in dosyalar:
        try:
            os.replace(os.path.join(kaynak, f), os.path.join(hedef, f))
            n += 1
        except OSError:
            pass
    if n:
        appwrite_gonder()
    return n


# ---------- canlı kesim ilerlemesi (kullanıcı isteği 30.10.2026) ----------
# Sitedeki "Şu an kesiliyor" barı için: her siparişin hangi adımda olduğu Appwrite "ilerleme" tablosuna doğrudan yazılır
# (sıra dosyası yok; anlık bilgi, kaybolursa önemi yok). Tek arka plan iş parçacığı gönderir, kesim hiç beklemez;
# aynı siparişin bekleyen eski adımı yenisiyle değişir. Hata olursa sessizce geçer (tablo yoksa, internet yoksa).
ADIMLAR = ['Sırada', 'Cari bulundu', 'Fatura açıldı', 'Fatura No alındı', 'Ürünler girildi', 'Tutar doğrulandı', 'Kargo ve tarih', 'Kaydedildi']
# olc() adı → adım (Ürünler girildi fatura.py'den ilerleme_adim(4) ile)
_OLC_ADIM = {'cari': 1, 'fatura-ekranı': 2, 'fatura-no': 3, 'kalemler': 5, 'kargo-tarih': 6}
ILERLEME = {'o': None, 'oturum': '', 'adim': 0, 'son': {}, 'bekleyen': {}, 'is': None, 'kosul': None, 'ayar': None}


def _ilerleme_gonderici():
    import appwrite_gonder as aw
    k = ILERLEME['kosul']
    while True:
        with k:
            while not ILERLEME['bekleyen']:
                k.wait()
            sid = next(iter(ILERLEME['bekleyen']))
            veri = ILERLEME['bekleyen'].pop(sid)
            ILERLEME['gonderiliyor'] = True
        try:
            if ILERLEME['ayar'] is None or not ILERLEME['ayar']['anahtar']:   # anahtar sonradan girilirse de çalışsın
                ILERLEME['ayar'] = dict(aw.AYAR, anahtar=aw.anahtar())
            if ILERLEME['ayar']['anahtar']:
                aw.istek(ILERLEME['ayar'], 'PUT', '/tablesdb/%s/tables/ilerleme/rows/%s' % (aw.AYAR['veritabaniId'], sid), {'data': veri}, sure=8)
        except aw.BaglantiYok:
            # 16.12.2026: internet kesilince "kesilmedi" bilgisi kayboluyor, sitede sipariş "Sırada" kalıyordu. Yeniden denenir
            # (bu arada aynı siparişin daha yeni bilgisi geldiyse o geçerlidir)
            with k:
                ILERLEME['bekleyen'].setdefault(sid, veri)
            ILERLEME['gonderiliyor'] = False
            if not ILERLEME.get('kapandi'):
                time.sleep(3)
        except Exception:
            pass
        finally:
            ILERLEME['gonderiliyor'] = False


def fatura_turu_kodu(o):
    # Sitedeki şema ağacı için (23.11.2026): "ETC·B" bireysel e-arşiv, "STC·KK" e-fatura kuruluş, "ETC·KS" kurumsal şahıs e-arşiv…
    # İlerleme tablosuna yeni sütun açılamadığı için adimAd'ın sonuna eklenir (sütun 40 karakteri kabul ediyor, denendi)
    kb = (o or {}).get('kurumsalBilgi') or {}
    if not kb:
        return 'ETC·B'
    return ('STC' if kb.get('eFatura') else 'ETC') + '·' + ('KK' if kb.get('tur') == 'Kuruluş' else 'KS')


def ilerleme(o, adim, durum='calisiyor', mesaj=''):
    try:
        import threading
        if not o or not o.get('siparisNo') or ILERLEME.get('kapandi'):
            return
        if ILERLEME['is'] is None:
            ILERLEME['kosul'] = threading.Condition()
            ILERLEME['is'] = threading.Thread(target=_ilerleme_gonderici, daemon=True)
            ILERLEME['is'].start()
        no = o['siparisNo']
        ILERLEME['son'][no] = durum
        # Bu siparişe kesimde yeni cari açıldıysa sitede her adımda görünsün (16.11.2026)
        yc = o.get('cariEklendi')
        if yc and yc != '?' and 'Yeni cari' not in (mesaj or '') and durum in ('calisiyor', 'kesildi', 'durdu', 'atlandi'):
            mesaj = ((mesaj + ' · ') if mesaj else '') + 'Yeni cari: ' + yc
        veri = {'siparisNo': no, 'isim': o.get('isim') or '', 'pazar': 'Hepsiburada' if no.startswith('HB-') else 'N11' if no.startswith('N11-') else 'Pazarama' if no.startswith('PZ-') else 'Koçtaş' if no.startswith('KT-') else 'Trendyol',
                'tutar': o.get('toplam') or '', 'urunler': ', '.join('%s ×%s' % (k.get('stok'), k.get('adet')) for k in o.get('kalemler') or [])[:250],
                'adim': adim, 'adimAd': ((ADIMLAR[adim] if 0 <= adim < len(ADIMLAR) else '') + ' | ' + fatura_turu_kodu(o))[:40],
                'durum': durum, 'mesaj': (mesaj or '')[:500],
                'oturum': ILERLEME['oturum'], 'bilgisayar': BILGISAYAR, 'zaman': dt.datetime.now(dt.timezone.utc).isoformat()}
        sid = re.sub(r'[^A-Za-z0-9._-]', '_', no)
        sid = ('x' + sid if not sid[:1].isalnum() else sid)[:36]
        with ILERLEME['kosul']:
            ILERLEME['bekleyen'].pop(sid, None)
            ILERLEME['bekleyen'][sid] = veri
            ILERLEME['kosul'].notify()
    except Exception:
        pass


def ilerleme_basla(o):
    ILERLEME['o'], ILERLEME['adim'] = o, 0
    ilerleme(o, 0, 'calisiyor')


def ilerleme_adim(n):
    if ILERLEME['o'] is not None and n > ILERLEME['adim']:
        ILERLEME['adim'] = n
        ilerleme(ILERLEME['o'], n)


def ilerleme_bitir(durum, mesaj=''):
    if ILERLEME['o'] is not None:
        ilerleme(ILERLEME['o'], len(ADIMLAR) - 1 if durum == 'kesildi' else ILERLEME['adim'], durum, mesaj)
    ILERLEME['o'] = None


def ilerleme_kapanis(mesaj, siparisler=(), sure=6):
    """Uygulama penceresi kapanırken (02.12.2026, kullanıcı: kapattım ama sitede hâlâ "kesiliyor"): bu oturumda sırada bekleyen
    ya da kesilmekte olan siparişler sitede "kesilmedi" olur; sonra gelen adım bildirimleri yok sayılır. Bekleyen bildirimler
    en çok `sure` saniye içinde gönderilir. Dönüş: "kesilmedi" yapılan sipariş sayısı."""
    import time
    acik = {no for no, d in ILERLEME['son'].items() if d in ('sirada', 'calisiyor')}
    n = 0
    o = ILERLEME['o']
    if o is not None and o.get('siparisNo') in acik:
        ilerleme(o, ILERLEME['adim'], 'kesilmedi', mesaj)
        acik.discard(o['siparisNo'])
        n += 1
    for o in siparisler or ():
        if isinstance(o, dict) and o.get('siparisNo') in acik:
            ilerleme(o, 0, 'kesilmedi', mesaj)
            acik.discard(o['siparisNo'])
            n += 1
    ILERLEME['kapandi'] = True
    son = time.time() + sure
    while time.time() < son and (ILERLEME['bekleyen'] or ILERLEME.get('gonderiliyor')):
        time.sleep(0.1)
    return n


def appwrite_rapor(r):
    appwrite_sirala({'tablo': 'yazdirilanlar', 'rapor': r})


def appwrite_sira_kontrol():
    if time.time() - AW['son'] < 60:
        return
    AW['son'] = time.time()
    try:
        if any(re.match(r'^[^.].*\.json$', f) for f in os.listdir(yol('appwrite_sira'))):
            appwrite_gonder()
    except Exception:
        pass


# 14.12.2026 kullanıcı: "uygulama tamamen siteye bağımlı olmasın". Bağlantı yokken eşitleme 45 sn bekliyordu (Çek, Kes,
# açılış). Önce Appwrite sunucusuna 4 sn'lik bağlantı denenir (ad çözme dahil, ayrı iş parçacığında); ulaşılamazsa hemen
# geçilir. Sonuç 60 sn hatırlanır.
APPWRITE_SUNUCU = ('fra.cloud.appwrite.io', 443)
_ERISIM = {'zaman': 0.0, 'var': True}


def appwrite_erisilebilir(sure=4.0):
    import socket
    import threading
    if time.time() - _ERISIM['zaman'] < 60:
        return _ERISIM['var']
    sonuc = []

    def dene():
        try:
            socket.create_connection(APPWRITE_SUNUCU, timeout=sure).close()
            sonuc.append(True)
        except OSError:
            sonuc.append(False)
    t = threading.Thread(target=dene, daemon=True)
    t.start()
    t.join(sure + 0.5)
    var = bool(sonuc and sonuc[0])
    _ERISIM.update(zaman=time.time(), var=var)
    return var


def appwrite_esitle(bekle_cb=None):
    # Appwrite'taki etkin kesilenleri kesilenler.json'a ekler; yerelden hiçbir kaydı silmez,
    # gönderilmeyi bekleyen değişikliği olan siparişlere dokunmaz. Dönüş: {tamam, eklenen}
    # 16.11.2026 (Appwrite okuma kotası): yalnız son çekişten sonra değişen satırlar okunur; son görülen zaman
    # appwrite_cek_son.txt'de. Yerel liste boşsa (yeni bilgisayar, silinmiş dosya) hepsi okunur.
    # 19.11.2026: imleç dosyasında son eşitlemedeki yerel kayıt sayısı ve son TAM okuma günü de tutulur. Yerel liste o
    # sayıdan azsa (dosya bozulmuş/eski yedekten dönülmüş) ya da bugün hiç tam okuma yapılmadıysa hepsi okunur: yalnız
    # "son çekişten sonra değişenler" okunursa yerelde kaybolan eski kayıtlar bir daha geri gelmiyordu.
    son_yol = yol('appwrite_cek_son.txt')
    yerel = kesilenler()   # okunamazsa Hata: eşitleme de kesim de durur
    bugun = dt.date.today().isoformat()
    try:
        imlec = open(son_yol, encoding='utf-8').read().strip()
    except OSError:
        imlec = ''
    try:
        iv = json.loads(imlec) if imlec.startswith('{') else {'enYeni': imlec}
    except ValueError:
        iv = {}
    son = str(iv.get('enYeni') or '')
    if not yerel or len(yerel) < int(iv.get('sayi') or 0) or iv.get('tamGun') != bugun:
        son = ''
    if not appwrite_erisilebilir():
        return {'tamam': False, 'eklenen': 0, 'hata': "internet yok ya da Appwrite'a ulaşılamıyor"}
    try:
        cikti, _ = betik_calistir('appwrite_gonder.py', ['cek'] + ([son] if son else []), 45, bekle_cb)
        bulut = json.loads(cikti) if cikti else None
    except Exception:
        bulut = None
    if not bulut or not bulut.get('tamam'):
        h = str((bulut or {}).get('hata') or '')
        if re.search(r'limit|quota|429|exceeded', h, re.I):
            h = 'Appwrite aylık okuma kotası dolmuş olabilir: ' + h[:120]
        return {'tamam': False, 'eklenen': 0, 'hata': h[:200]}
    k = kesilenler()
    eklenen = 0
    for no, kayit in bulut['kayitlar'].items():
        if no not in k and no not in bulut['bekleyen']:
            k[no] = kayit
            eklenen += 1
    if eklenen:
        json_yaz(yol('kesilenler.json'), k)
    # birleştirme yazıldıktan SONRA kaydedilir
    yeni_iv = {'enYeni': bulut.get('enYeni') or son, 'sayi': len(k), 'tamGun': bugun if not son else iv.get('tamGun')}
    if not son and eklenen:
        log.push('(Appwrite tam eşitleme: yerelde eksik %d kesilen kayıt Appwrite\'tan geri alındı)' % eklenen)
    s(lambda: open(son_yol, 'w', encoding='utf-8').write(json.dumps(yeni_iv)))
    return {'tamam': True, 'eklenen': eklenen, 'okunan': bulut.get('okunan')}


# ---------- kesilenler (mükerrer fatura koruması) ----------
def kesilenler():
    # Mükerrer fatura koruması bu listeye dayanıyor: dosya VAR ama okunamıyorsa (antivirüs anlık tutuyor, yarım yazılmış)
    # boş liste SAYILMAZ (19.11.2026). Önceden {} dönüyordu; sonraki kayıt boş listenin üstüne yazılıp bütün kayıtları
    # siliyordu. Birkaç kez denenir, olmazsa durulur.
    p = yol('kesilenler.json')
    son_hata = None
    for deneme in range(6):
        if not os.path.exists(p):
            return {}
        try:
            with open(p, encoding='utf-8') as f:
                v = json.load(f)
            if isinstance(v, dict):
                return v
            son_hata = 'beklenmeyen biçim (%s)' % type(v).__name__
        except Exception as e:
            son_hata = '%s: %s' % (type(e).__name__, e)
        time.sleep(0.3 * (deneme + 1))
    raise Hata('Kesilen faturalar dosyası (kesilenler.json) okunamadı: %s. Mükerrer fatura riski olduğu için devam edilmedi; '
               'programı kapatıp açın, düzelmezse %s klasörüne bakın' % (son_hata, KLASOR))


def kesilenler_var():
    return len(kesilenler()) > 0


def kesildi_olarak_isaretle(o, son, oturum, kontrol=None):
    # kontrol: kayıttan sonraki doğrulamada tutmayanlar (24.11.2026): fatura kesildi ama "KONTROL EDİLECEK" notuyla yazılır
    if not o.get('siparisNo'):
        return
    kayit = {'isim': o['isim'], 'faturaNo': son.get('faturaNo') or '', 'fis': son.get('fis') or '', 'tarih': o.get('tarih'),
             'kesim': tr_zaman(), 'tutar': o.get('toplam') or '', 'oturum': oturum or '',
             'bilgisayar': BILGISAYAR, 'macKullanici': KULLANICI}
    if kontrol:
        kayit.update({'not': 'KONTROL EDİLECEK', 'kontrol': True, 'sorun': ('Kayıt doğrulama: ' + '; '.join(kontrol))[:300]})
    # Önce Appwrite sırasına (19.11.2026): yerel dosya yazılamasa da kayıt kaybolmasın, eşitlemeyle geri gelsin
    appwrite_kesilen(o['siparisNo'], kayit)
    k = kesilenler()
    k[o['siparisNo']] = kayit
    json_yaz(yol('kesilenler.json'), k)


def kontrol_kilidi_yaz(o, son, oturum, sorun):
    # Kaydet'e basıldıktan SONRA sorun çıktı (19.11.2026): fatura DİA'ya kaydolmuş olabilir. Sipariş "kontrol edilecek"
    # diye kesilenlere yazılır; böylece bir sonraki kesimde aynı siparişe ikinci fatura kesilmez. DİA'da fatura yoksa
    # listede kilit açılır (Kesim kilidi), sipariş yeniden kesilir.
    if not o.get('siparisNo'):
        return False
    kayit = {'isim': o['isim'], 'faturaNo': son.get('faturaNo') or '', 'fis': son.get('fis') or '', 'tarih': o.get('tarih'),
             'kesim': tr_zaman(), 'tutar': o.get('toplam') or '', 'oturum': oturum or '', 'not': 'KONTROL EDİLECEK',
             'kontrol': True, 'sorun': str(sorun or '')[:300], 'bilgisayar': BILGISAYAR, 'macKullanici': KULLANICI}
    try:
        k = kesilenler()
    except Hata:
        appwrite_kesilen(o['siparisNo'], kayit)   # yerel okunamıyor: en azından Appwrite'a gitsin
        raise
    if o['siparisNo'] in k:
        return False   # kesildi diye zaten yazılmış
    appwrite_kesilen(o['siparisNo'], kayit)
    k[o['siparisNo']] = kayit
    json_yaz(yol('kesilenler.json'), k)
    return True


def elle_kesildi_yaz(o, fno):
    # Dönüş: hata metni ya da None
    k = kesilenler()
    for sn, x in k.items():
        if fno and sn != o['siparisNo'] and x.get('faturaNo') == fno:
            return '%s zaten %s siparişinde kayıtlı.' % (fno, x.get('isim'))
    k[o['siparisNo']] = {'isim': o['isim'], 'faturaNo': fno, 'fis': '', 'tarih': o.get('tarih'), 'kesim': tr_zaman(),
                         'tutar': o.get('toplam') or '', 'elle': True, 'bilgisayar': BILGISAYAR, 'macKullanici': KULLANICI}
    json_yaz(yol('kesilenler.json'), k)
    appwrite_kesilen(o['siparisNo'], k[o['siparisNo']])
    o['kesildi'] = True
    o['elleKesildi'] = True
    o['secili'] = False
    return None


def kayit_kaldir(o, neden, arsivle):
    k = kesilenler()
    kayit = k.get(o['siparisNo'])
    if kayit:
        if arsivle:
            arsiv = json_oku(yol('kesilenler_acilan.json'))
            liste = arsiv.get('kayitlar') if isinstance(arsiv.get('kayitlar'), list) else []
            liste.append({'siparisNo': o['siparisNo'], 'kayit': kayit, 'acilis': tr_zaman()})
            s(json_yaz, yol('kesilenler_acilan.json'), {'kayitlar': liste})
        del k[o['siparisNo']]
        json_yaz(yol('kesilenler.json'), k)
        appwrite_kesilen(o['siparisNo'], kayit, neden)
    o['kesildi'] = False
    o['elleKesildi'] = False


# DİA'nın "İlgili Kayıt Bulunamadı" dediği stok kodları: bu kodlu siparişler listede kilitli gelir
def bilinmeyen_stoklar():
    return json_oku(yol('bilinmeyen_stok.json'))


def bilinmeyen_stok_kaydet(kod, o):
    b = bilinmeyen_stoklar()
    b[kod] = {'tarih': tr_zaman(), 'siparis': '%s %s' % (o.get('isim') or '', o.get('siparisNo') or '')}
    s(json_yaz, yol('bilinmeyen_stok.json'), b)


def bilinmeyen_stok_isaretle(liste):
    b = bilinmeyen_stoklar()
    for o in liste:
        yok = []
        for k in o.get('kalemler') or []:
            if b.get(k['stok']) and k['stok'] not in yok:
                yok.append(k['stok'])
        if not yok or o.get('kesildi'):
            continue
        o['stokYok'] = yok
        o['secili'] = False
        o['kilit'] = o.get('kilit') or 'DİA’da stok kodu yok: %s (çevirisini yazın ya da DİA’da tanımlayın)' % ', '.join(yok)
        o.setdefault('bilgi', []).append('DİA’da stok kodu yok: %s — kilitli' % ', '.join(yok))


def bilinmeyen_stok_kaldir(o):
    b = bilinmeyen_stoklar()
    for k in o.get('stokYok') or []:
        b.pop(k, None)
    s(json_yaz, yol('bilinmeyen_stok.json'), b)
    if (o.get('kilit') or '').startswith('DİA’da stok kodu yok'):
        o['kilit'] = ''
    o['bilgi'] = [x for x in (o.get('bilgi') or []) if not x.startswith('DİA’da stok kodu yok')]
    o['stokYok'] = None


# ---------- kesilen faturaların listesi: yazdır / PDF / arşiv ----------
# Uygulama hiçbir zaman yazıcıya göndermez: PDF varsayılan görüntüleyicide açılır, yazdırmayı kullanıcı yapar.
AY_ADLARI = ['Ocak', 'Şubat', 'Mart', 'Nisan', 'Mayıs', 'Haziran', 'Temmuz', 'Ağustos', 'Eylül', 'Ekim', 'Kasım', 'Aralık']
RAPOR_KOK = os.path.join(MASAUSTU, 'Kesilen Fatura Raporları')


def iki(n):
    return '%02d' % n


def tr_dk(d):
    return d.strftime('%d.%m.%Y %H:%M')


def kesim_zamani(x):
    m = re.search(r'(\d{1,2})\.(\d{1,2})\.(\d{4})(?:\s+(\d{1,2}):(\d{2})(?::(\d{2}))?)?', x.get('kesim') or x.get('kaynak') or '')
    if not m:
        return None
    try:
        return dt.datetime(int(m.group(3)), int(m.group(2)), int(m.group(1)), int(m.group(4) or 0), int(m.group(5) or 0), int(m.group(6) or 0))
    except ValueError:
        return None


def tutar_sayi(t):
    try:
        return float(re.sub(r'\s', '', str(t or '')).replace('.', '').replace(',', '.'))
    except ValueError:
        return 0.0


def kesilen_satirlari(siparisler):
    k = kesilenler()
    tutarlar = {o['siparisNo']: o.get('toplam') for o in (siparisler or []) if o.get('siparisNo')}
    l = []
    for no, x in k.items():
        z = kesim_zamani(x)
        l.append({'no': re.sub(r'^(HB|N11|PZ|KT)-', '', no), 'pazar': 'Hepsiburada' if no.startswith('HB-') else 'N11' if no.startswith('N11-') else 'Pazarama' if no.startswith('PZ-') else 'Koçtaş' if no.startswith('KT-') else 'Trendyol',
                  'isim': x.get('isim') or '', 'faturaNo': x.get('faturaNo') or '', 'tutar': x.get('tutar') or tutarlar.get(no) or '',
                  'siparis': x.get('tarih') or '', 'kesim': tr_dk(z) if z else '', 't': z.timestamp() if z else 0,
                  'gun': z.strftime('%Y-%m-%d') if z else '', 'oturum': x.get('oturum') or '', 'elle': bool(x.get('elle'))})
    l.sort(key=lambda r: (r['t'], r['faturaNo']))
    # Son kesim: en son kesim çalışmasında kesilenler; eski kayıtlarda çalışma bilgisi yok: aralarında en çok 10 dk olan son blok
    kesilen = [r for r in l if r['t'] and not r['elle']]
    if kesilen:
        sonuncu = kesilen[-1]
        if sonuncu['oturum']:
            for r in kesilen:
                r['son'] = r['oturum'] == sonuncu['oturum']
        else:
            sonuncu['son'] = True
            i = len(kesilen) - 2
            while i >= 0 and not kesilen[i]['oturum'] and kesilen[i + 1]['t'] - kesilen[i]['t'] <= 600:
                kesilen[i]['son'] = True
                i -= 1
    for r in l:
        r['son'] = bool(r.get('son'))
        del r['oturum']
        del r['t']
    return l


def yazdirilanlar():
    a = json_oku(yol('yazdirilanlar.json'))
    return a['raporlar'] if isinstance(a.get('raporlar'), list) else []


def yazdirilanlari_yaz(liste):
    json_yaz(yol('yazdirilanlar.json'), {'raporlar': liste})


def yazdirma_verisi(siparisler):
    return {'satirlar': kesilen_satirlari(siparisler), 'arsiv': [
        {'id': r['id'], 'zaman': r['zaman'], 'gun': r['gun'], 'baslik': r['baslik'], 'adet': len(r['satirlar']), 'toplam': r['toplam'],
         'basildi': r.get('basildi') or 0, 'pdfVar': bool(r.get('pdf')) and os.path.exists(r['pdf']),
         'ara': ' '.join(' '.join([x.get('isim', ''), x.get('no', ''), x.get('faturaNo', ''), x.get('pazar', '')]) for x in r['satirlar'])}
        for r in reversed(yazdirilanlar())]}


RAPOR_SUTUN_SATIR = 57   # A4'e iki sütun × 57 satır = sayfa başına 114 fatura


def rapor_html(r):
    def e(x):
        return str('' if x is None else x).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;')
    say, eksik, elle_var, gunler = {}, 0, False, []
    for x in r['satirlar']:
        say[x['pazar']] = say.get(x['pazar'], 0) + 1
        if not x.get('tutar'):
            eksik += 1
        if x.get('elle'):
            elle_var = True
        g = str(x.get('kesim') or '')[:10]
        if g and g not in gunler:
            gunler.append(g)
    kesim_araligi = (gunler[0] if len(gunler) == 1 else gunler[0] + ' – ' + gunler[-1]) if gunler else ''
    sayfa_basi = RAPOR_SUTUN_SATIR * 2
    sayfa_sayisi = max(1, -(-len(r['satirlar']) // sayfa_basi))
    ozet = '%d fatura (%s)' % (len(r['satirlar']), ', '.join('%s %d' % (p, n) for p, n in say.items())) + \
        (' · Kesim: ' + kesim_araligi if kesim_araligi else '') + ' · Hazırlanma: ' + r['zaman']
    toplam_satiri = '<tr class="top"><td></td><td colspan="4">Toplam %d fatura%s</td><td class="s">%s</td></tr>' % (
        len(r['satirlar']), ' (%d faturada tutar yok)' % eksik if eksik else '', e(r['toplam']) + ' ₺' if eksik < len(r['satirlar']) else '—')

    def tablo(dilim, bas, son_mu):
        satirlar = ''.join(
            '<tr><td class="s">%d</td><td class="ad">%s%s</td><td>%s</td><td class="m">%s</td><td class="m">%s</td><td class="s">%s</td></tr>' % (
                bas + i + 1, e(x['isim']), '*' if x.get('elle') else '', 'HB' if x['pazar'] == 'Hepsiburada' else 'N11' if x['pazar'] == 'N11' else 'PZ' if x['pazar'] == 'Pazarama' else 'KT' if x['pazar'] == 'Koçtaş' else 'TY',
                e(x['no']), e(x['faturaNo']), e(x.get('tutar')))
            for i, x in enumerate(dilim))
        return ('<table><colgroup><col style="width:19pt"><col><col style="width:15pt"><col style="width:47pt"><col style="width:64pt"><col style="width:38pt"></colgroup>'
                '<thead><tr><th class="s">#</th><th>Müşteri</th><th></th><th>Sipariş No</th><th>Fatura No</th><th class="s">Tutar</th></tr></thead><tbody>' +
                satirlar + (toplam_satiri if son_mu else '') + '</tbody></table>')

    sayfalar = []
    for sp in range(sayfa_sayisi):
        bas = sp * sayfa_basi
        sol = r['satirlar'][bas:bas + RAPOR_SUTUN_SATIR]
        sag = r['satirlar'][bas + RAPOR_SUTUN_SATIR:bas + sayfa_basi]
        son_sayfa = sp == sayfa_sayisi - 1
        sayfalar.append('<div class="sayfa%s"><div class="ust"><b>Kesilen Faturalar</b> · Sayfa %d/%d · %s · %s</div><div class="ikili">%s%s</div>%s</div>' % (
            '' if son_sayfa else ' kir', sp + 1, sayfa_sayisi, e(r['baslik']), e(ozet),
            tablo(sol, bas, son_sayfa and not sag), tablo(sag, bas + RAPOR_SUTUN_SATIR, son_sayfa) if sag else '<table></table>',
            '<div class="not">* DİA\'da elle kesildi olarak işaretlenen sipariş</div>' if son_sayfa and elle_var else ''))
    return ('<!doctype html><html lang="tr"><head><meta charset="utf-8"><style>'
            '@page{size:A4;margin:28pt}'
            'body{font:8pt "Segoe UI","Helvetica Neue",Helvetica,Arial,sans-serif;color:#000;margin:0}'
            '.sayfa{width:539pt}.kir{page-break-after:always}'
            '.ust{font-size:7.5pt;color:#333;margin:0 0 4pt;padding-bottom:2pt;border-bottom:.8pt solid #000;line-height:1.25}'
            '.ust b{font-size:9.5pt;color:#000}'
            '.ikili{display:flex;gap:12pt;align-items:flex-start}.ikili table{width:263.5pt;table-layout:fixed;border-collapse:collapse}'
            'th{text-align:left;font-weight:600;font-size:7pt;border-bottom:.7pt solid #000;padding:1.2pt 1.5pt}'
            'td{padding:1.5pt 1.5pt;border-bottom:.35pt solid #bbb;line-height:1.15;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}'
            '.s{text-align:right}.m{font-family:Consolas,Menlo,monospace;font-size:6.3pt}'
            'tr.top td{border:0;border-top:.7pt solid #000;font-weight:600;overflow:visible;text-overflow:clip}.not{font-size:7pt;color:#444;margin-top:3pt}'
            '</style></head><body>' + ''.join(sayfalar) + '</body></html>')


def _edge():
    adaylar = [os.path.join(os.environ.get(k, ''), 'Microsoft', 'Edge', 'Application', 'msedge.exe')
               for k in ('ProgramFiles(x86)', 'ProgramFiles', 'LOCALAPPDATA')]
    for a in adaylar:
        if a and os.path.exists(a):
            return a
    return shutil.which('msedge')


def rapor_ciktisi(r, pdf_yol):
    # Edge'in görünmez (headless) modu HTML'i PDF'e yazar; yazıcıya hiçbir şey gitmez. Ayrı profil: açık Edge'e karışmasın.
    html_yol = yol('.rapor_gecici.html')
    with open(html_yol, 'w', encoding='utf-8') as f:
        f.write(rapor_html(r))
    edge = _edge()
    if not edge:
        hata('PDF için Microsoft Edge bulunamadı')
    profil = os.path.join(tempfile.gettempdir(), 'wawefinance_edge_pdf')
    url = 'file:///' + html_yol.replace('\\', '/')
    try:
        subprocess.run([edge, '--headless', '--disable-gpu', '--no-first-run', '--no-pdf-header-footer',
                        '--user-data-dir=' + profil, '--print-to-pdf=' + pdf_yol, url],
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60, **_gizli())
    except subprocess.TimeoutExpired:
        hata('PDF 60 sn\'de oluşmadı; tekrar deneyin')
    if not os.path.exists(pdf_yol):
        hata('PDF oluşmadı (Edge PDF yazmadı)')


def rapor_pdf_yaz(r):
    d = dt.datetime.fromisoformat(r['iso'].replace('Z', '+00:00')).astimezone() if 'T' in r['iso'] else dt.datetime.now()
    klasor = os.path.join(RAPOR_KOK, str(d.year), AY_ADLARI[d.month - 1])
    os.makedirs(klasor, exist_ok=True)
    ad = '%s.%s.%d %s.%s - %s (%d fatura)' % (iki(d.day), iki(d.month), d.year, iki(d.hour), iki(d.minute),
                                              re.sub(r'[\\/:*?"<>|]', '-', str(r.get('kisa') or 'Liste')), len(r['satirlar']))
    r['pdf'] = os.path.join(klasor, ad + '.pdf')
    rapor_ciktisi(r, r['pdf'])


def rapor_yeri(r):
    return 'Masaüstü › ' + ' › '.join(os.path.relpath(r['pdf'], MASAUSTU).split(os.sep))


def rapor_islemi(m):
    # m: sayfadan {islem: 'pdf' | 'yazdir' | 'ac', baslik, kisa, satirlar} ya da geçmişten {islem, id}. Sayfada gösterilecek mesaj.
    liste = yazdirilanlar()
    if m.get('id'):
        r = next((x for x in liste if x['id'] == m['id']), None)
        if not r:
            hata('Rapor arşivde bulunamadı')
        if not (r.get('pdf') and os.path.exists(r['pdf'])):   # PDF silinmiş ya da taşınmışsa arşivdeki satırlardan yeniden yaz
            rapor_pdf_yaz(r)
            yazdirilanlari_yaz(liste)
            appwrite_rapor(r)
    else:
        anahtar = m['baslik'] + '|' + ','.join(x.get('faturaNo') or x.get('no') or '' for x in m['satirlar'])
        son = liste[-1] if liste else None
        if son and son.get('anahtar') == anahtar and son.get('pdf') and os.path.exists(son['pdf']):
            r = son
        else:
            d = dt.datetime.now().astimezone()
            toplam = sum(tutar_sayi(x.get('tutar')) for x in m['satirlar'])
            iso = d.astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.') + '%03dZ' % (d.microsecond // 1000)
            r = {'id': iso, 'iso': iso, 'zaman': tr_dk(d), 'gun': d.strftime('%Y-%m-%d'), 'baslik': m['baslik'], 'kisa': m.get('kisa'),
                 'anahtar': anahtar, 'toplam': tl(int(round(toplam * 100))), 'basildi': 0, 'satirlar': m['satirlar'],
                 'bilgisayar': BILGISAYAR, 'macKullanici': KULLANICI}
            rapor_pdf_yaz(r)
            liste.append(r)
            yazdirilanlari_yaz(liste)
            appwrite_rapor(r)
    if m.get('islem') == 'ac':
        os.startfile(r['pdf'])
        return ''
    if m.get('islem') != 'yazdir':
        return 'PDF kaydedildi: ' + rapor_yeri(r)
    os.startfile(r['pdf'])   # yazdırmayı kullanıcı yapar
    return 'PDF açıldı: kontrol edip Ctrl+P ile yazdırın. Kayıt: ' + rapor_yeri(r)


# ---------- resim ekleme raporu (resimler.json) ----------
def resim_raporu():
    return json_oku(yol('resimler.json'), {'gruplar': {}})


def resim_rapora_ekle(grup, kod, resim):
    r = resim_raporu()
    r.setdefault('gruplar', {})
    g = r['gruplar'].setdefault(grup, {'kodlar': [], 'resim': '', 'ilk': '', 'son': ''})
    simdi = tr_zaman()
    if kod not in g['kodlar']:
        g['kodlar'].append(kod)
    g['resim'] = resim
    g['son'] = simdi
    g['sonIso'] = dt.datetime.utcnow().isoformat() + 'Z'
    if not g['ilk']:
        g['ilk'] = simdi
    s(json_yaz, yol('resimler.json'), r)


def resim_ekran_verisi(ozet=None):
    r = resim_raporu()
    y = tercihler().get('resimYolu') or ''
    gruplar = sorted(({'ad': ad, 'sayi': len(g['kodlar']), 'kodlar': g['kodlar'], 'resim': g.get('resim'), 'son': g.get('son'),
                       'sira': g.get('sonIso') or ''} for ad, g in (r.get('gruplar') or {}).items()), key=lambda x: x['sira'], reverse=True)
    return {'yol': y, 'dosya': os.path.basename(y), 'gruplar': gruplar, 'ozet': ozet}
