# WaweFinance for DİA (Windows): DİA'nın ekranını okuma ve kullanma katmanı.
# Mac'te System Events + erişilebilirlik (AX) ağacıyla yapılan her şeyin Windows karşılığı: UI Automation (pywinauto, uia),
# gerçek fare/klavye için SendInput. fatura.py ve resim.py Mac kodundaki adlarla aynı işlevleri kullanır (pencere, bul,
# tikla, yaz, tus, noktaDegeri...). Rol adları Mac'teki gibi döndürülür (AXButton, AXTextField...) ki aktarılan koşullar
# aynı kalsın; eşleme ROL tablosunda.
#
# ÖLÇÜLMEDİ: Bu dosya Windows'taki DİA görülmeden yazıldı. Pencere adları, rol eşlemesi, tablo okuma ve ekran noktaları
# ilk kurulumda kesif.py ile doğrulanmalı (WINDOWS_TASIMA.md 8. bölüm). Ekran noktaları noktalar.json'da, DİA ana
# penceresinin sol üst köşesine göre (piksel).
import ctypes
import os
import re
import time
from ctypes import wintypes

import ortak
from ortak import hata, s, log

# Bütün koordinatlar fiziksel piksel olsun (ekran ölçeği %125/%150 iken UIA, fare ve ekran görüntüsü aynı ölçüde)
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

from pywinauto.controls.uiawrapper import UIAWrapper              # noqa: E402
from pywinauto.uia_element_info import UIAElementInfo             # noqa: E402
from pywinauto.uia_defines import IUIA                            # noqa: E402

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

AYAR = ortak.json_oku(os.path.join(ortak.PROGRAM, 'noktalar.json'))
# Kullanıcının ölçtüğü değerler program klasörünü güncellerken kaybolmasın: %APPDATA%\DIA Fatura\noktalar.json önce gelir
_OLCULEN = ortak.json_oku(ortak.yol('noktalar.json'))
_NOKTALAR = dict(AYAR.get('noktalar') or {})
_NOKTALAR.update(_OLCULEN.get('noktalar') or {})
AYAR.update(_OLCULEN)
AYAR['noktalar'] = _NOKTALAR
DIA_BASLIK = re.compile(AYAR.get('diaBaslik') or r'^DİA')
DIA_EXE = (AYAR.get('diaExe') or '').lower()      # boşsa başlığı "DİA" ile başlayan pencerenin süreci


def delay(sn):
    time.sleep(sn)


# ---------- DİA süreci ve pencereleri ----------
EnumWindowsProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


def _baslik(hwnd):
    n = user32.GetWindowTextLengthW(hwnd)
    b = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, b, n + 1)
    return b.value


def _pid(hwnd):
    p = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
    return p.value


def _exe(pid):
    h = kernel32.OpenProcess(0x1000, False, pid)   # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return ''
    try:
        b = ctypes.create_unicode_buffer(1024)
        n = wintypes.DWORD(1024)
        if kernel32.QueryFullProcessImageNameW(h, 0, b, ctypes.byref(n)):
            return os.path.basename(b.value).lower()
        return ''
    finally:
        kernel32.CloseHandle(h)


def _ust_pencereler():
    # Görünür üst düzey pencereler, öndeki önce (EnumWindows z-sırasıyla döner)
    l = []

    def cb(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            l.append(hwnd)
        return True
    user32.EnumWindows(EnumWindowsProc(cb), 0)
    return l


DIA = {'pid': None}


def dia_pid():
    if DIA['pid'] and any(_pid(h) == DIA['pid'] for h in _ust_pencereler()):
        return DIA['pid']
    DIA['pid'] = None
    pencereler = _ust_pencereler()
    adaylar = []
    for h in pencereler:
        p = _pid(h)
        if DIA_EXE and _exe(p) == DIA_EXE:
            DIA['pid'] = p
            return p
        # 19.11.2026: başlığı "DİA" ile başlayan HER pencere DİA sayılıyordu; Not Defteri'nde "DİA Fatura Kayıtları.txt" ya da
        # Gezgin'de "DIA Fatura" klasörü açıksa o program DİA sanılıyordu. Bilinen başka programlar atlanır; birden çok aday
        # varsa ekran kodlu (SCF/SİS) penceresi olan seçilir.
        if not DIA_EXE and DIA_BASLIK.search(_baslik(h)) and p != os.getpid() and p not in adaylar and _exe(p) not in DIA_DEGIL:
            adaylar.append(p)
    for p in adaylar:
        if any(_pid(h) == p and re.search(r'SCF\d{4}|SİS\d{4}', _baslik(h) or '') for h in pencereler):
            DIA['pid'] = p
            return p
    DIA['pid'] = adaylar[0] if adaylar else None
    return DIA['pid']


DIA_DEGIL = {'notepad.exe', 'notepad++.exe', 'explorer.exe', 'python.exe', 'pythonw.exe', 'winword.exe', 'excel.exe', 'code.exe',
             'claude.exe', 'acrord32.exe', 'acrobat.exe', 'sumatrapdf.exe', 'wordpad.exe'}


# 04.12.2026: DİA girişten sonra içi boş (yalnız başlık çubuğu) bir "DİA App 3.3.3d (win64bit)" penceresi açık kalabiliyor.
# Başlığı "DİA" ile başladığı için pencere('^DİA') onu seçti, sekme şeridi bulunamadı ("DİA'da yeni sekme (+) düğmesi
# bulunamadı"; 56 siparişin hiçbiri kesilemedi). Oturumu açık ([SCF1100] gibi ekran kodlu) bir DİA penceresi varken bu boş
# pencere listede sona alınır, ana pencere ve "DİA önde mi" kararlarında sayılmaz. Yalnız giriş ekranı açıksa eskisi gibi.
BOS_KABUK = re.compile(r'^DİA App\b')
EKRAN_KODLU = re.compile(r'\[[A-ZÇĞİÖŞÜ]{2,4}\d{3,4}\]')


def _kabuk_mu(baslik, liste):
    # baslik boş "DİA App …" penceresinin mi ve listede oturumu açık (ekran kodlu) bir DİA penceresi var mı
    return bool(BOS_KABUK.search(baslik or '')) and any(EKRAN_KODLU.search(b or '') for b, _ in liste)


def pencere_listesi():
    # DİA'nın görünür üst düzey pencereleri [(başlık, hwnd)], öndeki önce. Mac'teki dia.windows.name()
    p = dia_pid()
    if not p:
        return []
    # 08.12.2026: DİA'nın "Yazılım Güncellemesi" (yeni sürüm indirilsin mi) penceresi saatlerce açık kalabiliyor; cari kaydında
    # "DİA uyarı verdi" sanılıp kesim duruyordu. Kesimle ilgisi yok: hiç sayılmaz, dokunulmaz (karar kullanıcının).
    l = [(_baslik(h), h) for h in _ust_pencereler() if _pid(h) == p]
    l = [x for x in l if not (x[0] or '').startswith('Yazılım Güncellemesi')]
    if any(_kabuk_mu(b, l) for b, _ in l):
        l = [x for x in l if not _kabuk_mu(x[0], l)] + [x for x in l if _kabuk_mu(x[0], l)]
    return l


def pencere_adlari():
    return [b for b, _ in pencere_listesi()]


def sar(hwnd_ya_da_eleman):
    return UIAWrapper(UIAElementInfo(hwnd_ya_da_eleman))


def ana_pencere():
    # En büyük DİA penceresi (uyarılar küçük, ana pencere tam ekran). Boş "DİA App …" penceresi sayılmaz (04.12.2026:
    # ikisi de simge durumundayken boyları eşitti, boş pencere seçilip öne getiriliyordu)
    en, alan = None, -1
    l = pencere_listesi()
    for _, h in [x for x in l if not _kabuk_mu(x[0], l)] or l:
        r = wintypes.RECT()
        user32.GetWindowRect(h, ctypes.byref(r))
        a = (r.right - r.left) * (r.bottom - r.top)
        if a > alan:
            en, alan = h, a
    return en


def pencere(desen):
    # Başlığı desene uyan DİA penceresi (UIAWrapper) ya da None. Önce üst düzey pencereler; DİA ekranları ana pencerenin
    # içinde ayrı alt pencere olarak duruyorsa (Windows'ta MDI/sekme) onların adlarına da bakılır.
    rx = re.compile(desen) if isinstance(desen, str) else desen
    for b, h in pencere_listesi():
        if rx.search(b or ''):
            return sar(h)
    ana = ana_pencere()
    if ana:
        for c in cocuklar(sar(ana)):
            if rol(c) in ('AXWindow', 'AXGroup') and rx.search(ad(c)):
                return c
    return None


def bekle(desen, sn):
    for _ in range(int(sn * 4)):
        w = pencere(desen)
        if w:
            return w
        delay(0.25)
    hata('Pencere gelmedi: %s' % (desen if isinstance(desen, str) else desen.pattern))


# ---------- eleman bilgileri (Mac adlarıyla) ----------
ROL = {'Button': 'AXButton', 'SplitButton': 'AXButton', 'Edit': 'AXTextField', 'Document': 'AXTextField', 'Text': 'AXStaticText',
       'Group': 'AXGroup', 'Pane': 'AXGroup', 'Custom': 'AXGroup', 'Table': 'AXTable', 'DataGrid': 'AXTable', 'List': 'AXList',
       'DataItem': 'AXRow', 'ListItem': 'AXRow', 'TabItem': 'AXRadioButton', 'RadioButton': 'AXRadioButton', 'Tab': 'AXTabGroup',
       'ComboBox': 'AXComboBox', 'Image': 'AXImage', 'CheckBox': 'AXCheckBox', 'Header': 'AXColumn', 'HeaderItem': 'AXColumn',
       'Window': 'AXWindow', 'TitleBar': 'AXGroup', 'MenuBar': 'AXGroup', 'ScrollBar': 'AXScrollBar', 'Hyperlink': 'AXButton'}


def rol(c):
    try:
        return ROL.get(c.element_info.control_type, 'AX' + (c.element_info.control_type or ''))
    except Exception:
        return None


def ad(c):
    try:
        return c.element_info.name or ''
    except Exception:
        return ''


def deger(c):
    # Metin kutusunun içeriği (ValuePattern), yoksa eski MSAA değeri; yazı (Text) elemanında adı
    try:
        v = c.iface_value.CurrentValue
        if v is not None:
            return v
    except Exception:
        pass
    try:
        v = c.legacy_properties().get('Value')
        if v:
            return v
    except Exception:
        pass
    return ad(c) if rol(c) == 'AXStaticText' else ''


def aciklama(c):
    # Mac'teki AXDescription (DİA düğmelerinde "[F2] Kaydet" gibi). UIA'da HelpText ya da MSAA Description
    try:
        h = c.element_info.element.CurrentHelpText
        if h:
            return h
    except Exception:
        pass
    try:
        return c.legacy_properties().get('Description') or ''
    except Exception:
        return ''


def cocuklar(e):
    if isinstance(e, _Satir):
        return list(e.hucreler)
    try:
        return e.children()
    except Exception:
        return []


def konum(c):
    try:
        r = c.rectangle()
        return [r.left, r.top]
    except Exception:
        return None


def boyut(c):
    try:
        r = c.rectangle()
        return [r.width(), r.height()]
    except Exception:
        return None


def odaktaki():
    # Klavye odağındaki DİA elemanı (tablo hücresinin düzenleyicisi gibi; ağaçta aranamayanlar) ya da None
    try:
        el = IUIA().iuia.GetFocusedElement()
        if not el or el.CurrentProcessId != dia_pid():
            return None
        return UIAWrapper(UIAElementInfo(el))
    except Exception:
        return None


def odakta(c):
    try:
        return bool(c.has_keyboard_focus())
    except Exception:
        return False


def odakla(c):
    s(c.set_focus)


def bas(btn):
    # Mac'teki AXPress: önce Invoke, olmazsa seçim/geçiş deseni. DİA bazen tepki vermiyor; çağıran gerçek tıklamayla yedekler
    for f in (lambda: btn.invoke(), lambda: btn.select(), lambda: btn.toggle()):
        try:
            f()
            return
        except Exception:
            continue


def secili(c):
    try:
        return bool(c.is_selected())
    except Exception:
        return False


# ---------- ağaç tarama ----------
# Tablo ve satırların içine girmez (yüzlerce boş eleman var; Mac'te yavaşlığın asıl kaynağı oydu)
ICINE_GIRME = {'AXTable', 'AXColumn', 'AXRow', 'AXCell', 'AXList', 'AXImage', 'AXStaticText'}


def tara(kok, istekler):
    bulunan, kalan = {}, len(istekler)

    def f(e):
        nonlocal kalan
        for c in cocuklar(e):
            if kalan <= 0:
                return
            r = rol(c)
            for anahtar, kosul in istekler.items():
                if anahtar not in bulunan and s(kosul, c, r):
                    bulunan[anahtar] = c
                    kalan -= 1
            if r not in ICINE_GIRME:
                f(c)
    f(kok)
    return bulunan


def bul(kok, anahtar, kosul, sadece_onbellek=False):
    # Mac'te yol önbelleği vardı (yollar.json); UIA'da çocuk sırasıyla gitmek de tek tek sorgu, kazancı az: düz tarama
    if sadece_onbellek:
        return None
    return tara(kok, {anahtar: kosul}).get(anahtar)


def bul_cok(kok, kosullar, sonuc):
    kalan = {a: k for a, k in kosullar.items() if a not in sonuc}
    if kalan:
        sonuc.update(tara(kok, kalan))
    return sonuc


def hepsi(kok, kosul, icine_girme=ICINE_GIRME):
    l = []

    def f(e):
        for c in cocuklar(e):
            r = rol(c)
            if s(kosul, c, r):
                l.append(c)
            if r not in icine_girme:
                f(c)
    f(kok)
    return l


def metni(w):
    m = []

    def f(e):
        for c in cocuklar(e):
            r = rol(c)
            if r == 'AXStaticText':
                m.append(deger(c) or ad(c))
            elif r not in ICINE_GIRME:
                f(c)
    f(w)
    return re.sub(r'\s+', ' ', ' '.join(m)).strip()


def bekle_bul(kok, anahtar, kosul, sn=6):
    bas0 = time.time()
    son, yari, tazelendi = bas0 + sn, bas0 + sn / 2, False
    while True:
        e = bul(kok, anahtar, kosul)
        if e:
            return e
        if not tazelendi and time.time() > yari:
            tazelendi = True
            agac_tazele(anahtar)
            son += 1.5
            continue
        if time.time() >= son:
            return None
        delay(0.3)


def durum(w):
    # DİA durum çubuğu ("SS:DD | [kullanıcı] ..." metni)
    for c in hepsi(w, lambda c, r: r == 'AXStaticText'):
        v = deger(c)
        if re.match(r'^\d\d:\d\d \|', v or ''):
            return v
    return ''


class _Dikdortgen:
    def __init__(self, sol, ust, sag, alt):
        self.left, self.top, self.right, self.bottom = sol, ust, sag, alt

    def width(self):
        return self.right - self.left

    def height(self):
        return self.bottom - self.top


class _Satir:
    # Windows'ta DİA tablosu düz geliyor (ölçüldü 30.10.2026): satır elemanı yok; her satır bir satır başlığı (Header, 22x22)
    # ve ardından o satırın hücreleri (DataItem, çocuksuz). Bu sınıf o hücreleri Mac'teki satır gibi bir arada tutar.
    def __init__(self, hucreler):
        self.hucreler = hucreler

    def rectangle(self):
        r = [h.rectangle() for h in self.hucreler]
        return _Dikdortgen(min(x.left for x in r), min(x.top for x in r), max(x.right for x in r), max(x.bottom for x in r))


def tablo_satir_elemanlari(tablo):
    ogeler = [r for r in cocuklar(tablo) if rol(r) not in ('AXScrollBar',)]
    hucreler = [r for r in ogeler if rol(r) == 'AXRow']
    if not hucreler or any(cocuklar(h) for h in hucreler[:3]):
        return hucreler   # Mac'teki gibi satır → hücre yapısı
    satirlar, simdiki = [], None
    for r in ogeler:
        rl = rol(r)
        if rl == 'AXColumn':
            b = boyut(r)
            if b and b[0] > 0 and b[1] > 0:   # satır başlığı yeni satır başlatır; 0x0 olanlar gizli sütun başlıkları
                simdiki = []
                satirlar.append(simdiki)
        elif rl == 'AXRow':
            if simdiki is None:
                simdiki = []
                satirlar.append(simdiki)
            simdiki.append(r)
    sirali = []
    for h in satirlar:
        if not h:
            continue
        # Hücreler modeldeki sütun sırasıyla geliyor, ekrandaki sırayla değil: ekrandaki (x) sıraya diz
        k = [(konum(x) or [0, 0])[0] for x in h]
        sirali.append(_Satir([x for _, x in sorted(zip(k, h), key=lambda t: t[0])]))
    return sirali


def tablo_hucreleri(tablo):
    # Tablonun satırları ve her satırın hücre metinleri: [[hücre, ...], ...]. Mac'te rows.uiElements.name()
    satirlar = []
    for r in tablo_satir_elemanlari(tablo):
        h = cocuklar(r)
        satirlar.append([(ad(x) or deger(x) or '').strip() for x in h] if h else [(ad(r) or deger(r) or '').strip()])
    return satirlar


# ---------- ekran noktasından okuma (Mac'te AXUIElementCopyElementAtPosition) ----------
# Ağaç bayatken bile ekrandakini veriyor (Mac 22.10.2026). Windows'ta UIA ElementFromPoint.
def nokta_elemani(x, y):
    try:
        iuia = IUIA()
        el = iuia.iuia.ElementFromPoint(iuia.UIA_dll.tagPOINT(int(x), int(y)))
        if not el or el.CurrentProcessId != dia_pid():
            return None
        return UIAWrapper(UIAElementInfo(el))
    except Exception:
        return None


def nokta_degeri(x, y):
    e = nokta_elemani(x, y)
    if not e:
        return ''
    v = deger(e)
    return v if isinstance(v, str) else ''


def nokta_basligi(x, y):
    e = nokta_elemani(x, y)
    return ad(e) if e else ''


def nokta_hucresi(x, y):
    # Filtre hücresinin metni; o noktada hücre yoksa None (= okunamadı, "boş" DEĞİL)
    e = nokta_elemani(x, y)
    if not e:
        return None
    b = boyut(e)
    if not b or b[1] > 40 or rol(e) in ('AXTable', 'AXWindow'):
        return None
    return (ad(e) or deger(e) or '')


def nokta_degerleri(gruplar):
    sonuc = {}
    for g in gruplar:
        p, b = konum(g), boyut(g)
        if not p or not b:
            continue
        for y in range(p[1] + 4, p[1] + b[1], 9):
            for x in range(p[0] + 20, p[0] + b[0], 60):
                v = nokta_degeri(x, y)
                if v and v.strip():
                    sonuc[v.strip()] = 1
    return sonuc


# ---------- ekran noktaları (noktalar.json) ----------
def P(ad_):
    # Ölçülen nokta (ana pencereye göre) → ekran koordinatı
    v = AYAR.get('noktalar', {}).get(ad_)
    if v is None:
        hata('Ekran noktası ölçülmemiş: %s (kesif.py nokta %s)' % (ad_, ad_))
    h = ana_pencere()
    r = wintypes.RECT()
    if h:
        user32.GetWindowRect(h, ctypes.byref(r))
    if isinstance(v, (list, tuple)):
        return [r.left + v[0], r.top + v[1]]
    return v


def PX(ad_):
    # Yalnızca x (ana pencereye göre ölçülmüş) → ekran x'i
    v = AYAR.get('noktalar', {}).get(ad_)
    if v is None:
        hata('Ekran noktası ölçülmemiş: %s' % ad_)
    h = ana_pencere()
    r = wintypes.RECT()
    if h:
        user32.GetWindowRect(h, ctypes.byref(r))
    return [r.left + x for x in v] if isinstance(v, list) else r.left + v


def PV(ad_, varsayilan=None):
    # Ölçü değil, sabit değer (satır yüksekliği, beden sütun aralığı...)
    v = AYAR.get('noktalar', {}).get(ad_)
    return varsayilan if v is None else v


def PZ(ad_):
    # Ölçülmesi zorunlu sayı (beden penceresi içi gibi pencereye göre değerler)
    v = AYAR.get('noktalar', {}).get(ad_)
    if v is None:
        hata('Ekran ölçüsü eksik: %s (kesif.py)' % ad_)
    return v


def olculdu():
    return bool(AYAR.get('olculdu'))


# ---------- girdi (SendInput) ----------
class _KI(ctypes.Structure):
    _fields_ = [('wVk', wintypes.WORD), ('wScan', wintypes.WORD), ('dwFlags', wintypes.DWORD), ('time', wintypes.DWORD),
                ('dwExtraInfo', ctypes.c_size_t)]


class _MI(ctypes.Structure):
    _fields_ = [('dx', wintypes.LONG), ('dy', wintypes.LONG), ('mouseData', wintypes.DWORD), ('dwFlags', wintypes.DWORD),
                ('time', wintypes.DWORD), ('dwExtraInfo', ctypes.c_size_t)]


class _U(ctypes.Union):
    _fields_ = [('ki', _KI), ('mi', _MI), ('pad', ctypes.c_byte * 32)]


class _IN(ctypes.Structure):
    _fields_ = [('type', wintypes.DWORD), ('u', _U)]


def _gonder(*olaylar):
    dizi = (_IN * len(olaylar))(*olaylar)
    user32.SendInput(len(olaylar), dizi, ctypes.sizeof(_IN))


def _tus_olayi(vk=0, scan=0, bayrak=0):
    i = _IN(type=1)
    i.u.ki = _KI(vk, scan, bayrak, 0, 0)
    return i


def _fare_olayi(bayrak, veri=0):
    i = _IN(type=0)
    i.u.mi = _MI(0, 0, veri, bayrak, 0, 0)
    return i


VK = {'enter': 0x0D, 'tab': 0x09, 'backspace': 0x08, 'esc': 0x1B, 'f1': 0x70, 'f2': 0x71, 'f3': 0x72, 'f12': 0x7B,
      'ctrl': 0x11, 'shift': 0x10, 'alt': 0x12, 'a': 0x41, 'v': 0x56, 'delete': 0x2E, 'down': 0x28, 'up': 0x26, 'home': 0x24, 'end': 0x23,
      'pagedown': 0x22, 'pageup': 0x21}
# Gezinme tuşları "genişletilmiş tuş" olarak (tarama kodu + KEYEVENTF_EXTENDEDKEY) gönderilir: Qt'nin açılır listesi End'i
# bu işaret olmadan tanımadı (16.11.2026)
_GENIS = {0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2D, 0x2E}
# Mac tuş kodları (fatura.py'de Mac kodundaki sayılar korunsun diye): 36 Enter, 48 Tab, 51 Backspace, 53 Esc, 122 F1, 120 F2, 99 F3
MAC_TUS = {36: 'enter', 48: 'tab', 51: 'backspace', 53: 'esc', 122: 'f1', 120: 'f2', 99: 'f3', 111: 'f12'}

DURUM = {'durdurIstendi': False, 'kendiPencere': None}


def dia_onde():
    p = dia_pid()
    on = user32.GetForegroundWindow()
    if not p or _pid(on) != p:
        return False
    # 04.12.2026: öndeki DİA penceresi boş "DİA App …" penceresiyse (oturumu açık ana pencere varken) DİA önde sayılmaz
    return not _kabuk_mu(_baslik(on), pencere_listesi())


def _one_zorla(h):
    # 03.12.2026 (siteden başlatılan kesim "DİA öne gelmedi" diye başlamadı): bilgisayarda o an başka bir pencere öndeydi,
    # Windows arka plandaki programın odağı almasını engelledi, Alt yolu da yetmedi. Windows'un izin verdiği ikinci yol:
    # öndeki pencerenin girdi kuyruğuna geçici olarak bağlanıp DİA'yı öne almak (AttachThreadInput), bağı hemen çözmek.
    on = user32.GetForegroundWindow()
    t_on = user32.GetWindowThreadProcessId(on, None) if on else 0
    t_biz = kernel32.GetCurrentThreadId()
    bagli = bool(t_on) and t_on != t_biz and bool(user32.AttachThreadInput(t_biz, t_on, True))
    try:
        user32.BringWindowToTop(h)
        user32.SetForegroundWindow(h)
    finally:
        if bagli:
            user32.AttachThreadInput(t_biz, t_on, False)


def one():
    # Her tuş ve tıklamadan önce DİA'yı öne getirir; gelmezse durur. Kullanıcı kendi penceremizi öne aldıysa bu fatura bitince dur.
    for i in range(4):
        if dia_onde():
            return
        on = user32.GetForegroundWindow()
        if DURUM['kendiPencere'] and on == DURUM['kendiPencere']:
            DURUM['durdurIstendi'] = True
            user32.ShowWindow(on, 6)   # SW_MINIMIZE
        h = ana_pencere()
        if not h:
            hata('DİA penceresi bulunamadı. DİA açık mı?')
        if user32.IsIconic(h):
            user32.ShowWindow(h, 9)    # SW_RESTORE
        # Windows başka uygulamanın öne geçmesini engelleyebiliyor: Alt'a basılı gibi yapmak izni açar
        _gonder(_tus_olayi(VK['alt']), _tus_olayi(VK['alt'], bayrak=2))
        user32.SetForegroundWindow(h)
        delay(0.4)
        if not dia_onde():   # Alt yolu tutmadı: ikinci yol
            _one_zorla(h)
            delay(0.3)
    for _ in range(5):
        if dia_onde():
            return
        delay(0.2)
    hata("DİA öne gelmedi: Windows, DİA penceresinin öne alınmasına izin vermedi. Bilgisayarda DİA penceresine bir kez "
         "tıklayıp yeniden deneyin")


def yaz(t):
    # Unicode olarak yazar (Türkçe harfler klavye düzeninden bağımsız). Çift boşluk hiçbir zaman yazılmaz.
    one()
    t = re.sub(r' {2,}', ' ', str(t))
    for ch in t:
        k = ord(ch)
        if ch == '\n':
            _gonder(_tus_olayi(VK['enter']), _tus_olayi(VK['enter'], bayrak=2))
        else:
            _gonder(_tus_olayi(scan=k, bayrak=4), _tus_olayi(scan=k, bayrak=4 | 2))   # KEYEVENTF_UNICODE
        delay(0.035)   # 0.01'de DİA harf yutuyordu ("Erkan kuran" → "Erkan kurn", 30.10.2026)
    delay(0.2)


# ---------- pano (Windows API doğrudan, ctypes) ----------
# 13.11.2026: win32clipboard.SetClipboardData program içinde "0xc0000374" (yığın bozulması) ile çöktü — süreç tümden kapanıyor
# (04.11'deki kendiliğinden kapanma da aynı koddu). Pano işlemleri doğru tiplerle (64 bit tutamaçlar) burada yapılır; bellek
# yalnız SetClipboardData başarısız olursa serbest bırakılır (başarılıysa sahibi Windows'tur).
_k32 = ctypes.WinDLL('kernel32', use_last_error=True)
_u32 = ctypes.WinDLL('user32', use_last_error=True)
_k32.GlobalAlloc.argtypes, _k32.GlobalAlloc.restype = [ctypes.c_uint, ctypes.c_size_t], ctypes.c_void_p
_k32.GlobalLock.argtypes, _k32.GlobalLock.restype = [ctypes.c_void_p], ctypes.c_void_p
_k32.GlobalUnlock.argtypes, _k32.GlobalUnlock.restype = [ctypes.c_void_p], ctypes.c_int
_k32.GlobalFree.argtypes, _k32.GlobalFree.restype = [ctypes.c_void_p], ctypes.c_void_p
_k32.GlobalSize.argtypes, _k32.GlobalSize.restype = [ctypes.c_void_p], ctypes.c_size_t
_u32.OpenClipboard.argtypes, _u32.OpenClipboard.restype = [ctypes.c_void_p], ctypes.c_int
_u32.CloseClipboard.argtypes, _u32.CloseClipboard.restype = [], ctypes.c_int
_u32.EmptyClipboard.argtypes, _u32.EmptyClipboard.restype = [], ctypes.c_int
_u32.SetClipboardData.argtypes, _u32.SetClipboardData.restype = [ctypes.c_uint, ctypes.c_void_p], ctypes.c_void_p
_u32.GetClipboardData.argtypes, _u32.GetClipboardData.restype = [ctypes.c_uint], ctypes.c_void_p
_u32.IsClipboardFormatAvailable.argtypes, _u32.IsClipboardFormatAvailable.restype = [ctypes.c_uint], ctypes.c_int
_CF_UNICODETEXT, _GMEM_MOVEABLE = 13, 0x0002


def _pano_ac():
    for _ in range(20):
        if _u32.OpenClipboard(None):
            return True
        delay(0.05)
    return False


def _pano_oku():
    # Pano açıkken çağrılır; metin yoksa ya da okunamazsa None
    try:
        if not _u32.IsClipboardFormatAvailable(_CF_UNICODETEXT):
            return None
        h = _u32.GetClipboardData(_CF_UNICODETEXT)
        if not h:
            return None
        p = _k32.GlobalLock(h)
        if not p:
            return None
        try:
            n = _k32.GlobalSize(h) // 2
            return ctypes.wstring_at(p, n).split('\x00', 1)[0] if n else ''
        finally:
            _k32.GlobalUnlock(h)
    except Exception:
        return None


def _pano_yaz(metin):
    # Pano açıkken çağrılır; True: Windows metni teslim aldı
    veri = ctypes.create_unicode_buffer(metin)
    boy = ctypes.sizeof(veri)
    h = _k32.GlobalAlloc(_GMEM_MOVEABLE, boy)
    if not h:
        return False
    p = _k32.GlobalLock(h)
    if not p:
        _k32.GlobalFree(h)
        return False
    ctypes.memmove(p, veri, boy)
    _k32.GlobalUnlock(h)
    if not _u32.EmptyClipboard() or not _u32.SetClipboardData(_CF_UNICODETEXT, h):
        _k32.GlobalFree(h)   # yalnız teslim edilemediyse bizim
        return False
    return True


def yapistir(t):
    # Metni panodan tek seferde yapıştırır (Ctrl+V): harf harf yazmaktan hızlı, DİA harf yutamaz. Kullanıcının panodaki
    # yazısı geri konur. Pano kullanılamazsa yaz()'a düşer. Çağıran yine okuyup doğrulamalı.
    # Pano başka bir programla (Windows pano geçmişi vb.) çakışabiliyor (09.11.2026, "İşleyici geçersiz"): yazma birkaç kez
    # denenir, tutmazsa harf harf yazılır; eski yazıyı geri koymak yalnız bir kolaylık, hatası hiçbir zaman işi durdurmaz.
    t = re.sub(r' {2,}', ' ', str(t))
    eski, kondu = None, False
    for _ in range(3):
        if not _pano_ac():
            break
        try:
            if eski is None:
                eski = _pano_oku()
            kondu = _pano_yaz(t)
        except Exception:
            kondu = False
        finally:
            _u32.CloseClipboard()
        if kondu:
            break
        delay(0.2)
    if not kondu:
        return yaz(t)
    tus('v', 'ctrl')
    delay(0.3)
    try:
        if _pano_ac():
            try:
                if eski is not None:
                    _pano_yaz(eski)
                else:
                    _u32.EmptyClipboard()
            finally:
                _u32.CloseClipboard()
    except Exception:
        pass


def tus(k, mod=None):
    # k: 'enter' gibi ad ya da Mac tuş kodu (36...). mod: 'ctrl' ('command down' de ctrl sayılır)
    one()
    if isinstance(k, int):
        k = MAC_TUS.get(k, k)
    vk = VK[k] if isinstance(k, str) else k
    modlar = []
    if mod:
        for m in (mod if isinstance(mod, (list, tuple)) else [mod]):
            modlar.append(VK['ctrl'] if m in ('ctrl', 'command down') else VK['shift'] if m in ('shift', 'shift down') else VK['alt'])
    if vk in _GENIS:
        sc = user32.MapVirtualKeyW(vk, 0)
        bas_, birak = _tus_olayi(vk, sc, 1), _tus_olayi(vk, sc, 1 | 2)
    else:
        bas_, birak = _tus_olayi(vk), _tus_olayi(vk, bayrak=2)
    _gonder(*([_tus_olayi(m) for m in modlar] + [bas_, birak] + [_tus_olayi(m, bayrak=2) for m in reversed(modlar)]))
    delay(0.2)


def tus_tekrar(k, kez, ara=0.03):
    """Aynı tuşa art arda basar (02.12.2026, hız): tus() her basıştan sonra 0,2 sn bekliyordu; kalem hücresini boşaltan 15
    Backspace 3 sn sürüyordu. Pencere bir kez öne alınır, basışlar arasında kısa bekleme, sonda 0,2 sn."""
    one()
    vk = VK[k] if isinstance(k, str) else k
    if vk in _GENIS:
        sc = user32.MapVirtualKeyW(vk, 0)
        bas_, birak = _tus_olayi(vk, sc, 1), _tus_olayi(vk, sc, 1 | 2)
    else:
        bas_, birak = _tus_olayi(vk), _tus_olayi(vk, bayrak=2)
    for _ in range(kez):
        _gonder(bas_, birak)
        delay(ara)
    delay(0.2)


def tikla(x, y, kez=1):
    # Gerçek fare tıklaması (Qt'de erişilebilirlik basışı her zaman işlemiyor)
    one()
    user32.SetCursorPos(int(x), int(y))
    delay(0.03)
    for _ in range(kez or 1):
        _gonder(_fare_olayi(0x0002))
        delay(0.03)
        _gonder(_fare_olayi(0x0004))
        delay(0.06)
    delay(0.4)


def kaydir(x, y, adim):
    # adim < 0: aşağı. Bir adım ~3 satır (fare tekerleği bir çentik = 120)
    one()
    user32.SetCursorPos(int(x), int(y))
    for _ in range(abs(adim)):
        _gonder(_fare_olayi(0x0800, ctypes.c_uint32(-120 if adim < 0 else 120).value))
        delay(0.12)
    delay(0.6)


def eleman_tikla(c, dx=None, dy=None, kez=1):
    p, b = konum(c), boyut(c)
    if not p or not b:
        return False
    tikla(p[0] + (b[0] / 2 if dx is None else dx), p[1] + (b[1] / 2 if dy is None else dy), kez)
    return True


# ---------- ağacı tazeleme ----------
# Mac'te Qt erişilebilirlik ağacı ekran değişince bayatlıyordu; DİA'yı arkaya alıp yeniden öne getirmek tazeliyordu.
# Windows'ta da aynısı denenir (masaüstüne geç, DİA'yı geri getir).
TAZELEME = {'sayi': 0}


def agac_tazele(neden):
    TAZELEME['sayi'] += 1
    s(lambda: user32.SetForegroundWindow(user32.GetShellWindow()))
    for _ in range(6):
        if not dia_onde():
            break
        delay(0.15)
    one()
    delay(0.8)
    log.push('  (DİA ekran bilgisi tazelendi: %s)' % neden)


# ---------- Esc ile durdurma ----------
# Global klavye kancası yerine Esc durumu sorgulanır: GetAsyncKeyState'in düşük biti "son sorgudan beri basıldı" demek.
# Uygulamanın kendi bastığı Esc, kullanıcının "durdur"u sayılmasın: kendi Esc'imizden sonra bit temizlenir.
ESC = {'durdur': False, 'takili': False}


def esc_dinle():
    # 09.12.2026 (kullanıcı: "Esc basıldı diyor ama bilgisayara dokunan yok"): Windows'ta Esc sürekli "basılı" görünüyordu
    # (8 ölçümün 8'i; bir program basıp bırakmamış). İş başlar başlamaz "Esc ile durduruldu" oluyordu. Artık iş başlarken Esc
    # basılı görünüyorsa önce "bırakıldı" bilgisi gönderilir; yine basılıysa (tuş gerçekten takılı) bu basılı hal "durdur"
    # sayılmaz. Esc bırakılınca yeniden basılırsa durdurur.
    ESC['durdur'] = False
    ESC['takili'] = False
    if user32.GetAsyncKeyState(0x1B) & 0x8000:
        user32.keybd_event(0x1B, 0x01, 0x0002, 0)   # KEYEVENTF_KEYUP: yalnız "bırakıldı"; hiçbir pencerede işlem yapmaz
        time.sleep(0.15)
        takili = bool(user32.GetAsyncKeyState(0x1B) & 0x8000)
        ESC['takili'] = takili
        try:
            ortak.log.push("  (Esc tuşu iş başlarken basılı görünüyordu; %s)" % (
                "klavyede takılı olabilir — basılı kaldıkça durdurma sayılmaz" if takili else "bırakıldı bilgisi gönderildi"))
        except Exception:
            pass
    user32.GetAsyncKeyState(0x1B)   # "son sorgudan beri basıldı" biti temizlensin
    uyku_engelle()


def esc_birak():
    uyku_serbest()


def esc_basildi_mi():
    v = user32.GetAsyncKeyState(0x1B)
    if ESC['takili']:
        # iş başlarken takılı olan Esc: bırakılana dek sayılmaz
        if not (v & 0x8000):
            ESC['takili'] = False
        return ESC['durdur']
    if v & 0x8001:
        ESC['durdur'] = True
    return ESC['durdur']


def esc_mi():
    if esc_basildi_mi():
        raise ortak.Hata('Esc ile durduruldu', esc=True)


def kendi_esc():
    once = ESC['durdur']
    tus('esc')
    delay(0.05)
    user32.GetAsyncKeyState(0x1B)
    if not once:
        ESC['durdur'] = False


# ---------- uyku ----------
# Uzun işlerde bilgisayar uyursa ya da ekran kilitlenirse tıklamalar DİA'ya gitmez (Mac'te caffeinate)
def uyku_engelle():
    kernel32.SetThreadExecutionState(0x80000000 | 0x00000001 | 0x00000002)   # ES_CONTINUOUS | SYSTEM | DISPLAY


def uyku_serbest():
    kernel32.SetThreadExecutionState(0x80000000)


# ---------- ekran görüntüsü ----------
def bolge_koyu_sayisi(x, y, w, h, esik=0.85):
    # Bölgenin 19x19 ızgarasında koyu nokta sayısı (boş beyaz kutu 0). DİA önde olmalı (ekrandan okunur).
    try:
        from PIL import ImageGrab
        img = ImageGrab.grab(bbox=(int(x), int(y), int(x + w), int(y + h)), all_screens=True).convert('RGB')
    except Exception:
        return None
    W, H = img.size
    if not W or not H:
        return None
    koyu = 0
    for i in range(1, 20):
        for j in range(1, 20):
            r, g, b = img.getpixel((W * i // 20, H * j // 20))
            if (r + g + b) / 765 < esik:
                koyu += 1
    return koyu


def izin_eksik():
    # Windows'ta izin gerekmiyor; DİA yönetici olarak çalışıyorsa (bizim program değilse) UIA onu okuyamaz
    if not dia_pid():
        return 'DİA penceresi bulunamadı. DİA açık mı?'
    try:
        ana = sar(ana_pencere())
        cocuklar(ana)
    except Exception as e:
        return 'DİA penceresi okunamadı (%s). DİA yönetici olarak çalışıyorsa WaweFinance da yönetici olarak açılmalı.' % e
    return ''
