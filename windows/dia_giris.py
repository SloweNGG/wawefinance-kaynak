# WaweFinance for DİA: DİA'yı açıp giriş yapma (03.12.2026, kullanıcı: "siteden diayı açmak istiyorum oradan da dianın
# şifresini girmesini istiyorum ... telegramda /opendia 37439").
#
# DİA şifresi yetkiliden alınıyor ve 3 saatte bir değişiyor: SAKLANMAZ. Siteden ("Fatura kes → Uygulama → DİA'ya giriş")
# ya da Telegram'dan (/opendia <şifre>) gelir, yalnız bu giriş için DİA'nın şifre kutusuna tuş tuş yazılır (panoya
# konmaz). Hiçbir dosyaya, günlüğe, siteye ya da Telegram'a yazılmaz; hata metinlerinde geçmez. Telegram'daki mesaj
# okununca silinir; sitedeki istek satırı (Appwrite "komutlar") işlenince silinir.
#
# Akış: DİA (DIAApp3.exe) açık değilse başlatılır → DİA penceresinde şifre kutusu beklenir (UI Automation'da "IsPassword"
# olan metin kutusu) → kutuya tıklanır, eski içerik silinir, şifre yazılır, Enter → giriş yapılmış DİA penceresi ("DİA -
# [SİS2101] DİA" gibi ekran kodlu başlık) beklenir. DİA zaten giriş yapılmışsa şifre kullanılmaz.
# Şifre kutusu tek ve kesin bulunamazsa HİÇBİR ŞEY YAZILMAZ; ekranın yapısı (eleman türleri ve adları; kutu içerikleri
# değil) dia_giris_ekran.txt'ye yazılır.
# 03.12.2026 17:00 giriş ekranı salt okunur görüldü (DİA App 3.3.3d, pencere başlığı "DİA App 3.3.3d (win64bit)"):
# sunucu (açılır kutu) ve kullanıcı adı dolu, altında şifre kutusu (IsPassword), "Aynı Kullanıcının Bağlantısını Kes"
# seçeneği (dokunulmaz), "Bağlan" düğmesi; altta boş bir uyarı yazısı alanı. Şifreyle gerçek giriş henüz denenmedi.
import ctypes
import os
import re
import time
from ctypes import wintypes

import ortak

DIA_KLASOR = os.path.join(os.environ.get('LOCALAPPDATA') or '', 'DIAApp3-x64')
DIA_EXE_YOL = os.path.join(DIA_KLASOR, 'DIAApp3.exe')
EXE_ADI = 'diaapp3.exe'
# giriş yapılmış DİA penceresinin başlığında ekran kodu olur: "DİA - [SİS2101] DİA", "DİA - [SCF2220] Fatura Listesi"
ACIK_BASLIK = re.compile(r'\[[A-ZÇĞİÖŞÜ]{2,4}\d{3,4}\]')
ACILIS_SN = 120    # DİA başlatılınca giriş ekranının gelmesi en çok bu kadar beklenir
GIRIS_SN = 90      # Enter'dan sonra giriş yapılmış pencerenin gelmesi en çok bu kadar beklenir
EKRAN_DOSYA = 'dia_giris_ekran.txt'
# Girişten sonra ekranda çıkan YENİ yazılardan bunlar önce gösterilir (giriş ekranındaki "Aynı Kullanıcının Bağlantısını Kes"
# gibi sabit yazılar girişten önce okunup ayıklanır)
HATA_KELIME = re.compile(r'hatal|yanl[ıi]ş|geçersiz|gecersiz|başar[ıi]s[ıi]z|bulunamad|kilitlen|süresi|doğrulan|dogrulan|'
                         r'izin|yetki|engellen|zaten|bağlı|kullan[ıi]mda', re.I)

_u32 = ctypes.WinDLL('user32', use_last_error=True)
_u32.OpenInputDesktop.argtypes, _u32.OpenInputDesktop.restype = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD], ctypes.c_void_p
_u32.CloseDesktop.argtypes, _u32.CloseDesktop.restype = [ctypes.c_void_p], wintypes.BOOL
_u32.GetUserObjectInformationW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
_u32.GetUserObjectInformationW.restype = wintypes.BOOL


def sifre_gecerli(sifre):
    """Siteden / Telegram'dan gelen şifre biçimce kabul edilebilir mi (içeriğe bakılmaz)."""
    s_ = str(sifre or '')
    return bool(s_.strip()) and len(s_) <= 64 and not any(ch in s_ for ch in '\r\n\t\x00')


def _gizle(metin, sifre):
    """Kullanıcıya giden metinde şifre (yanlışlıkla) geçmesin."""
    m = str(metin or '')
    return m.replace(sifre, '•••') if sifre else m


def ekran_kilitli():
    """Windows ekranı kilitliyse (ya da bir Windows onay penceresi açıksa) tuş ve tıklamalar DİA'ya gitmez."""
    try:
        h = _u32.OpenInputDesktop(0, False, 0x0100)   # DESKTOP_SWITCHDESKTOP
        if not h:
            return True
        try:
            b = ctypes.create_unicode_buffer(256)
            n = wintypes.DWORD()
            if _u32.GetUserObjectInformationW(h, 2, b, ctypes.sizeof(b), ctypes.byref(n)):   # UOI_NAME
                return b.value.lower() != 'default'
            return False
        finally:
            _u32.CloseDesktop(h)
    except Exception:
        return False


def _pencereler():
    """DİA'nın (DIAApp3.exe) görünür üst düzey pencereleri: [(pid, hwnd, başlık)], öndeki önce."""
    import dia_ekran as de
    l = []
    for h in de._ust_pencereler():
        p = de._pid(h)
        if de._exe(p) == EXE_ADI:
            l.append((p, h, de._baslik(h)))
    return l


def durum():
    """{'d': 'acik' | 'giris' | 'kapali', 'baslik': ana pencerenin başlığı}. Ucuz (yalnız pencere başlıkları): site durum
    satırına her yazışta eklenir. 'giris': DİA açık ama giriş yapılmış pencere yok (giriş ekranında ya da açılıyor)."""
    try:
        l = _pencereler()
    except Exception:
        return {'d': '', 'baslik': ''}
    if not l:
        return {'d': 'kapali', 'baslik': ''}
    acik = [b for _p, _h, b in l if ACIK_BASLIK.search(b or '')]
    if acik:
        return {'d': 'acik', 'baslik': acik[0][:80]}
    return {'d': 'giris', 'baslik': (l[0][2] or '')[:80]}


def _sifre_mi(c):
    try:
        return bool(c.element_info.element.CurrentIsPassword)
    except Exception:
        return False


def _sifre_kutulari(pid):
    """DİA pencerelerindeki görünür, etkin şifre kutuları: [(eleman, hwnd)]."""
    import dia_ekran as de
    l = []
    for p, h, _b in _pencereler():
        if p != pid:
            continue
        try:
            w = de.sar(h)
            for c in de.hepsi(w, lambda c, r: r == 'AXTextField' and _sifre_mi(c)):
                try:
                    if c.is_visible() and c.is_enabled() and (de.boyut(c) or [0, 0])[0] > 0:
                        l.append((c, h))
                except Exception:
                    l.append((c, h))
        except Exception:
            continue
    return l


def _yazilar(pid, en_cok=40):
    """DİA pencerelerindeki görünür yazılar (etiketler, uyarılar). Metin kutularının içeriği okunmaz."""
    import dia_ekran as de
    m = []
    for p, h, b in _pencereler():
        if p != pid:
            continue
        try:
            for c in de.hepsi(de.sar(h), lambda c, r: r == 'AXStaticText'):
                t = de.ad(c).strip()
                if t and t not in m:
                    m.append(t)
                if len(m) >= en_cok:
                    return m
        except Exception:
            continue
    return m


def _ekrani_yaz(pid, neden):
    """Giriş ekranı tanınmadıysa yapısı dosyaya (sonra düzeltmek için). Yalnız tür ve ad; metin kutularının içeriği YAZILMAZ."""
    import dia_ekran as de
    satir = ['%s · %s' % (ortak.tr_zaman(), neden)]

    def f(e, d):
        if d > 9 or len(satir) > 600:
            return
        for c in de.cocuklar(e):
            r = de.rol(c)
            try:
                ek = ' [şifre kutusu]' if r == 'AXTextField' and _sifre_mi(c) else ''
                kimlik = c.element_info.automation_id or ''
            except Exception:
                ek, kimlik = '', ''
            satir.append('%s%s "%s"%s%s %s' % ('  ' * d, r, de.ad(c)[:80], (' id=' + kimlik[:40]) if kimlik else '', ek,
                                              de.konum(c) or ''))
            if r not in ('AXTable', 'AXList', 'AXRow'):
                f(c, d + 1)
    try:
        for p, h, b in _pencereler():
            if pid and p != pid:
                continue
            satir.append('PENCERE "%s"' % b)
            f(de.sar(h), 1)
    except Exception as e:
        satir.append('(ekran okunamadı: %s)' % e)
    try:
        with open(ortak.yol(EKRAN_DOSYA), 'w', encoding='utf-8') as d_:
            d_.write('\n'.join(satir))
    except Exception:
        pass


def _yaz_tam(metin):
    """Şifreyi olduğu gibi (boşluklar dahil) tuş tuş yazar; pano kullanılmaz."""
    import dia_ekran as de
    de.one()
    for ch in metin:
        k = ord(ch)
        de._gonder(de._tus_olayi(scan=k, bayrak=4), de._tus_olayi(scan=k, bayrak=4 | 2))   # KEYEVENTF_UNICODE
        time.sleep(0.04)
    time.sleep(0.2)


def _dia_pid():
    l = _pencereler()
    acik = [p for p, _h, b in l if ACIK_BASLIK.search(b or '')]
    return (acik or [p for p, _h, _b in l] or [None])[0]


def ac(sifre, bildir=None, durmali=lambda: False):
    """DİA'yı açar (kapalıysa) ve şifreyi girer. Dönüş: (tamam, mesaj). Mesajda şifre hiçbir zaman geçmez.
    bildir(metin): ara bilgi (ör. "DİA başlatılıyor")."""
    import dia_ekran as de
    bildir = bildir or (lambda m: None)
    sifre = str(sifre or '').strip()
    if not sifre_gecerli(sifre):
        return False, 'şifre anlaşılamadı (boş, çok uzun ya da satır sonu var)'
    try:
        if ekran_kilitli():
            return False, ("Windows ekranı kilitli (ya da bir Windows onay penceresi açık): DİA'ya yazılamaz. "
                           "Bilgisayarda Windows oturumunu açın, sonra yeniden deneyin.")
        pid = _dia_pid()
        baslatildi = False
        if not pid:
            if not os.path.exists(DIA_EXE_YOL):
                return False, 'DİA programı bulunamadı (%s)' % DIA_EXE_YOL
            bildir('DİA kapalıydı, başlatılıyor; giriş ekranı bekleniyor…')
            ortak.log.push('DİA başlatılıyor: %s' % DIA_EXE_YOL)
            os.startfile(DIA_EXE_YOL, cwd=DIA_KLASOR)
            baslatildi = True
        # şifre kutusu beklenir. Ekran kodlu başlık tek başına "giriş yapılmış" sayılmaz: oturum süresi dolunca giriş
        # penceresi ana pencerenin üstünde açılıyor olabilir; önce şifre kutusu aranır.
        t0, kutular = time.time(), []
        while time.time() - t0 < ACILIS_SN:
            if durmali():
                return False, 'durduruldu; şifre girilmedi'
            pid = _dia_pid()
            if pid:
                kutular = _sifre_kutulari(pid)
                if kutular:
                    break
                d = durum()
                if d['d'] == 'acik':
                    return True, ('DİA %s ve giriş yapılmış (%s); şifre kullanılmadı.' % (
                        'açıldı' if baslatildi else 'zaten açık', d['baslik']))
            time.sleep(2)
        if len(kutular) != 1:
            _ekrani_yaz(pid, 'şifre kutusu %s' % ('bulunamadı' if not kutular else '%d tane bulundu' % len(kutular)))
            if not pid:
                return False, 'DİA %d sn içinde açılmadı; şifre girilmedi' % ACILIS_SN
            return False, ("DİA'nın giriş ekranında şifre kutusu %s; şifre girilmedi. Ekranın yapısı %s dosyasına "
                           "kaydedildi. Bu sefer bilgisayarda elle girin." % (
                               'bulunamadı' if not kutular else 'birden çok (%d)' % len(kutular), EKRAN_DOSYA))
        kutu, h = kutular[0]
        w = de.sar(h)
        # Sunucu ve kullanıcı adı DİA'da hatırlanıyor (03.12.2026'da ikisi de doluydu); biri boşsa şifre yazılmaz
        bos = [c for c in de.hepsi(w, lambda c, r: r == 'AXTextField' and not _sifre_mi(c)) if not str(de.deger(c) or '').strip()]
        if bos:
            return False, ("DİA'nın giriş ekranında sunucu ya da kullanıcı adı kutusu boş; şifre girilmedi. Bilgisayarda bir kez "
                           "elle girin (DİA sonra hatırlar).")
        bagla = [c for c in de.hepsi(w, lambda c, r: r == 'AXButton' and de.ad(c).strip() == 'Bağlan')]
        once = set(_yazilar(pid))   # girişten önceki yazılar: sonra çıkan yeni yazı DİA'nın uyarısıdır
        # one() DİA'yı süreçten bulsun (giriş penceresinin başlığı "DİA" ile başlamıyor: "DİA App 3.3.3d (win64bit)")
        de.DIA['pid'] = pid
        ortak.log.push("DİA giriş ekranı bulundu; şifre kutusuna yazılıyor (şifre günlüğe yazılmaz)")
        if not de.eleman_tikla(kutu):
            de.odakla(kutu)
        de.tus('a', 'ctrl')
        de.tus('backspace')
        _yaz_tam(sifre)
        sifre = None   # bundan sonra gerekmez
        if not (bagla and de.eleman_tikla(bagla[0])):
            de.tus('enter')
        # sonuç beklenir
        # sonuç: şifre kutusu gitmiş VE giriş yapılmış (ekran kodlu) pencere var
        t0, son_yazi = time.time(), []
        while time.time() - t0 < GIRIS_SN:
            time.sleep(2)
            p_ = _dia_pid()
            if not p_:
                return False, "DİA kapandı (şifreden sonra DİA penceresi kalmadı); bilgisayarda bakın"
            kutu_var = bool(_sifre_kutulari(p_))
            d = durum()
            if not kutu_var and d['d'] == 'acik':
                ortak.log.push("DİA'ya giriş yapıldı: %s" % d['baslik'])
                return True, "DİA'ya giriş yapıldı (%s)." % d['baslik']
            if kutu_var and time.time() - t0 > 4:
                yeni = [t for t in _yazilar(p_) if t not in once]
                son_yazi = [t for t in yeni if HATA_KELIME.search(t)] or yeni
                if son_yazi and time.time() - t0 > 8:
                    break
        _ekrani_yaz(_dia_pid(), 'girişten sonra ana pencere gelmedi')
        if son_yazi:
            return False, "DİA girişi kabul etmedi: %s" % ' · '.join(son_yazi[:3])[:300]
        return False, ("DİA'ya giriş yapıldığı %d sn içinde görülmedi (ekranda giriş yapılmış DİA penceresi yok). "
                       "Bilgisayarda bakın." % GIRIS_SN)
    except ortak.Hata as e:
        return False, _gizle(str(e), sifre)
    except Exception as e:
        return False, _gizle('%s: %s' % (type(e).__name__, e), sifre)
