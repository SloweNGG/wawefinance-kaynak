# WaweFinance for DİA (Windows): uygulama penceresi ve komutlar.
# Pencere: pywebview (Edge WebView2) içinde arayuz.html (Mac'teki PENCERE_HTML'in aynısı; yalnızca köprü değişti:
# sayfa gonder(m) → window.pywebview.api.mesaj(m); program → sayfa: window.evaluate_js). Komutlar Mac'teki pencereAdimIc()
# ile aynı; sırayla tek bir iş parçacığında işlenir (kesim sürerken gelen mesajlar sırada bekler, "durdur" hemen işlenir).
# Sorular: Windows ileti kutusu (MessageBox); metin girişi küçük bir Tk penceresi.
import ctypes
import json
import os
import queue
import re
import sys
import threading
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Program kendiliğinden kapanırsa (04.11.2026: pythonw.exe "heap corruption" ile düştü) hangi satırda olduğunu yazsın
try:
    import faulthandler
    _cokme_klasor = os.path.join(os.environ.get('APPDATA', ''), 'DIA Fatura')
    os.makedirs(_cokme_klasor, exist_ok=True)
    # Dosya hiç küçülmüyordu (19.11.2026: 15 MB): 2 MB'ı geçince yalnız son 300 KB'ı kalır
    try:
        _cy = os.path.join(_cokme_klasor, 'cokme.txt')
        if os.path.getsize(_cy) > 2 * 1024 * 1024:
            with open(_cy, 'rb') as _f:
                _f.seek(-300 * 1024, 2)
                _kuyruk = _f.read()
            with open(_cy, 'wb') as _f:
                _f.write(b'(eski kayitlar silindi)\n' + _kuyruk)
    except OSError:
        pass
    _cokme_dosya = open(os.path.join(_cokme_klasor, 'cokme.txt'), 'a', encoding='utf-8')
    _cokme_dosya.write('\n=== açılış %s ===\n' % time.strftime('%d.%m.%Y %H:%M:%S'))
    _cokme_dosya.flush()
    faulthandler.enable(_cokme_dosya, all_threads=True)
except Exception:
    pass

import ortak                                  # noqa: E402
from ortak import log, s                       # noqa: E402

BASLIK = 'WaweFinance for DİA'


# ---------- sorular ----------
def _mb(metin, baslik, bayrak):
    return ctypes.windll.user32.MessageBoxW(UI['hwnd'] or 0, metin, baslik, bayrak | 0x40000 | 0x10000)   # TOPMOST | SETFOREGROUND


def bilgi_ver(metin, baslik='DİA Fatura'):
    # 02.12.2026: Telegram'dan başlatılan işte (UI['uzak']) bilgisayarda pencere açılmaz (kimse Tamam'a basmaz, iş
    # sırası kilitlenirdi); mesaj telefona gider
    if UI.get('uzak'):
        ortak.telegram('ℹ️ %s\n%s' % (baslik, metin))
        return
    _mb(metin, baslik, 0x40)


def onay(metin, baslik='DİA Fatura', evet_hayir=False):
    # Tamam/İptal (ya da Evet/Hayır); Windows düğme adlarını kendi diliyle yazar
    if UI.get('uzak'):
        # Uzaktan işte bilgisayarda soru sorulamaz: güvenli taraf "Hayır"; ne sorulduğu telefona yazılır
        ortak.telegram('⚠️ Bilgisayarda onay isteyen bir soru çıktı; uzaktan yapıldığı için "Hayır" sayıldı:\n\n%s' % str(metin)[:1500])
        return False
    return _mb(metin, baslik, (0x4 if evet_hayir else 0x1) | 0x20 | 0x100) in (1, 6)   # varsayılan ikinci düğme (İptal/Hayır)


def uc_secenek(metin, baslik):
    # Evet / Hayır / İptal → 'evet' | 'hayir' | None
    r = _mb(metin, baslik, 0x3 | 0x20)
    return {6: 'evet', 7: 'hayir'}.get(r)


def dugmeli_soru(metin, baslik, dugmeler, vazgec='Vazgeç'):
    # Düğmelerinde kendi yazımız olan soru penceresi. dugmeler: [(yazı, değer), ...] → seçilen değer; Vazgeç/Esc/kapatma → None
    import tkinter as tk
    sonuc = {'v': None}
    kok = tk.Tk()
    kok.title(baslik)
    kok.attributes('-topmost', True)
    kok.resizable(False, False)
    tk.Label(kok, text=metin, justify='left', wraplength=560, font=('Segoe UI', 10)).pack(padx=16, pady=(16, 8), anchor='w')
    satir = tk.Frame(kok)
    satir.pack(padx=16, pady=(4, 14), anchor='e')

    def sec(v):
        sonuc['v'] = v
        kok.destroy()
    ilk = None
    for yazi, deger in dugmeler:
        b = tk.Button(satir, text=yazi, padx=12, pady=4, font=('Segoe UI', 10), command=lambda d=deger: sec(d))
        b.pack(side='left', padx=4)
        ilk = ilk or b
    tk.Button(satir, text=vazgec, padx=12, pady=4, font=('Segoe UI', 10), command=kok.destroy).pack(side='left', padx=4)
    kok.bind('<Escape>', lambda _: kok.destroy())
    kok.update_idletasks()
    kok.geometry('+%d+%d' % ((kok.winfo_screenwidth() - kok.winfo_width()) // 2, (kok.winfo_screenheight() - kok.winfo_height()) // 3))
    kok.lift()
    kok.focus_force()
    if ilk:
        ilk.focus_set()
    kok.mainloop()
    return sonuc['v']


def girdi(baslik, metin, varsayilan='', gizli=False, cok_satir=False):
    # Küçük Tk penceresi (kendi iş parçacığında açılır, kapanınca değer döner). Vazgeç → None
    import tkinter as tk
    sonuc = {'v': None}
    kok = tk.Tk()
    kok.title(baslik)
    kok.attributes('-topmost', True)
    kok.resizable(False, False)
    tk.Label(kok, text=metin, justify='left', wraplength=520).pack(padx=14, pady=(14, 6), anchor='w')
    if cok_satir:
        alan = tk.Text(kok, width=70, height=16, font=('Consolas', 10))
        alan.insert('1.0', varsayilan)
        alan.pack(padx=14)

        def deger_al():
            return alan.get('1.0', 'end')
    else:
        alan = tk.Entry(kok, width=60, show='•' if gizli else '')
        alan.insert(0, varsayilan)
        alan.pack(padx=14, fill='x')

        def deger_al():
            return alan.get()
    alan.focus_set()
    satir = tk.Frame(kok)
    satir.pack(padx=14, pady=12, anchor='e')

    def tamam(_=None):
        sonuc['v'] = deger_al()
        kok.destroy()
    tk.Button(satir, text='Vazgeç', width=10, command=kok.destroy).pack(side='left', padx=4)
    tk.Button(satir, text='Tamam', width=10, command=tamam).pack(side='left', padx=4)
    if not cok_satir:
        kok.bind('<Return>', tamam)
    kok.bind('<Escape>', lambda _: kok.destroy())
    kok.update_idletasks()
    kok.geometry('+%d+%d' % ((kok.winfo_screenwidth() - kok.winfo_width()) // 2, (kok.winfo_screenheight() - kok.winfo_height()) // 3))
    kok.mainloop()
    return sonuc['v']


def dosya_sec(baslik, turler):
    import tkinter as tk
    from tkinter import filedialog
    kok = tk.Tk()
    kok.withdraw()
    kok.attributes('-topmost', True)
    y = filedialog.askopenfilename(title=baslik, filetypes=turler, parent=kok)
    kok.destroy()
    return y or None


# ---------- pencere ----------
UI = {'win': None, 'hwnd': None, 'siparisler': [], 'durdur': False, 'kuyruk': queue.Queue(), 'kesimOturumu': ''}


# 24.11.2026: Uygulama açıkken program dosyaları güncellendi; kesimde sonradan yüklenen cari.py yeni, bellekteki ortak.py
# eskiydi → "cannot import name 'Kontrol'". Açılıştan sonra .py dosyası değiştiyse kesim başlamaz, yeniden açılması istenir.
def _kod_zamani():
    try:
        return max(os.path.getmtime(os.path.join(ortak.PROGRAM, f)) for f in os.listdir(ortak.PROGRAM) if f.endswith(('.py', '.pyw')))
    except Exception:
        return 0


ACILIS_KOD_ZAMANI = _kod_zamani()


def ui_js(kod):
    try:
        UI['win'].evaluate_js(kod)
    except Exception:
        pass


def j(x):
    return json.dumps(x, ensure_ascii=False)


def pencere_gizle():
    s(UI['win'].minimize)
    time.sleep(0.4)


def pencere_goster():
    s(UI['win'].restore)
    s(UI['win'].show)
    if UI['hwnd']:
        ctypes.windll.user32.SetForegroundWindow(UI['hwnd'])


class Api:
    def mesaj(self, m):
        if isinstance(m, dict) and m.get('cmd') == 'durdur':   # kesim sürerken de hemen işlensin
            UI['durdur'] = True
            return
        if isinstance(m, dict) and m.get('cmd') == 'filtre':
            # 02.12.2026: ekrandaki filtre (müşteri / durum / fatura) Telegram'la eş zamanlı; iş sırasına girmeden hemen
            try:
                import telegram_komut
                telegram_komut.DURUM['filtre'] = {'mus': str(m.get('mus') or ''), 'dur': str(m.get('dur') or ''),
                                                  'fat': str(m.get('fat') or '')}
                _site_bildir(False)   # sitedeki filtre kutuları da değişsin
            except Exception:
                pass
            return
        UI['kuyruk'].put(m)


# ---------- pazaryeri ayarları (şifreler) ----------
def pazar_ayarlari(pazar):
    p = ortak.PAZAR_AYAR.get(pazar) or ortak.PAZAR_AYAR['ty']
    degerler = {}
    for alan in p['alanlar']:
        var = bool(ortak.sifre_oku(p['servis'], alan['hesap']))
        v = girdi(p['ad'] + ' ayarları', alan['baslik'] + ('\n\n(Kayıtlı bir değer var; değiştirmek istemiyorsanız boş bırakın.)' if var else ''),
                  gizli=alan['gizli'])
        if v is None:
            return
        degerler[alan['hesap']] = v.strip()
    kayit = 0
    for h, v in degerler.items():
        if v:
            try:
                ortak.sifre_yaz(p['servis'], h, v)
            except Exception as e:
                bilgi_ver("Kimlik Bilgisi Yöneticisi'ne kaydedilemedi: %s (%s)" % (h, e))
                return
            kayit += 1
    if pazar == 'tg':   # 01.12.2026: bot anahtarından sonra sohbet bulunur, telefona deneme mesajı gider
        ok_, m_ = ortak.telegram_baglan()
        bilgi_ver(('✅ ' if ok_ else '⚠ ') + m_, 'Telegram bildirimleri')
        return
    bilgi_ver(p['ad'] + " bilgileri Windows Kimlik Bilgisi Yöneticisi'ne kaydedildi." if kayit else 'Değişiklik yapılmadı.')
    # Appwrite anahtarı için ayrı düğme yok (arayüz Mac'tekinin aynısı): eksikse pazaryeri ayarlarından sonra sorulur
    if pazar not in ('aw', 'gh') and not ortak.sifre_oku(ortak.AW_SERVIS, 'anahtar'):
        pazar_ayarlari('aw')


# ---------- güncelleme (24.12.2026) ----------
def guncelle_dugmesi():
    import guncelle
    if not guncelle.exe_mi():
        bilgi_ver('Güncelleme yalnız EXE sürümünde çalışır (şu an kaynaktan açık).', 'Güncelleme')
        return
    if not ortak.sifre_oku(ortak.GH_SERVIS, 'anahtar'):
        pazar_ayarlari('gh')
        if not ortak.sifre_oku(ortak.GH_SERVIS, 'anahtar'):
            return
    try:
        v = guncelle.son_surum()
    except ortak.Hata as e:
        if onay('%s\n\nGitHub anahtarını yeniden girmek ister misiniz?' % e, 'Güncelleme', True):
            pazar_ayarlari('gh')
        return
    if not guncelle.yeni_mi(v['surum']):
        bilgi_ver('Program güncel (sürüm %s).' % guncelle.SURUM, 'Güncelleme')
        return
    if not onay('Yeni sürüm var: %s (sizdeki %s)\n\n%s\n\nİndirilip kurulsun mu? Program kapanıp yeniden açılır; kayıtlarınız ve ayarlarınız silinmez.'
                % (v['surum'], guncelle.SURUM, v['not']), 'Güncelleme', True):
        return
    ui_js('guncellemeIniyor(0)')
    try:
        guncelle.hazirla(v, lambda y: ui_js('guncellemeIniyor(%d)' % y))
    except Exception:
        ui_js('guncellemeIniyor(-1);guncellemeVar(%s)' % j(v['surum']))
        raise
    if not UI['kuyruk'].empty():
        ui_js('guncellemeIniyor(-1);guncellemeVar(%s)' % j(v['surum']))
        bilgi_ver('Bu sırada yeni bir iş geldi; güncelleme yapılmadı. İş bitince yeniden deneyin.', 'Güncelleme')
        return
    guncelle.degistir_baslat(v['surum'])
    UI['win'].destroy()


def guncelleme_yokla():
    import guncelle
    v = guncelle.bosta_yokla()
    if v:
        ui_js('guncellemeVar(%s)' % j(v))
        ortak.telegram('🔄 WaweFinance için yeni sürüm var: %s. Programda "Güncelle"ye basın.' % v)


# ---------- sipariş listesi işlemleri ----------
def elle_kesildi_isaretle(o):
    r = girdi('Elle kesildi', '%s · %s %s\n\nBu sipariş "DİA\'da elle kesildi" olarak işaretlenecek; uygulama bir daha kesmeyecek.'
              '\n\nFatura No (isteğe bağlı, örn. ETC2026000001234):' % (o['isim'], o.get('pazarAd') or 'Trendyol', o['siparisNo']))
    if r is None:
        return None
    fno = re.sub(r'\s+', '', r.upper())
    if fno and not re.match(r'^[A-Z0-9]{3}\d{13}$', fno):
        bilgi_ver('Fatura No biçimi tanınmadı: %s\nÖrnek: ETC2026000001234. İsterseniz boş bırakabilirsiniz.' % fno)
        return None
    h = ortak.elle_kesildi_yaz(o, fno)
    if h:
        bilgi_ver(h)
        return None
    return '✓ Elle kesildi' + (': ' + fno if fno else '')


def elle_isareti_kaldir(o):
    kayit = ortak.kesilenler().get(o['siparisNo'])
    if kayit and not kayit.get('elle'):
        bilgi_ver('Bu sipariş uygulama tarafından kesildi (%s); işareti kaldırılamaz.' % (kayit.get('faturaNo') or ''))
        return False
    if not onay('%s · %s\n\n"Elle kesildi" işareti kaldırılsın mı? Kaldırılırsa uygulama bu siparişi yeniden kesebilir.' % (o['isim'], o['siparisNo']),
                'Elle kesildi'):
        return False
    ortak.kayit_kaldir(o, 'elle işareti kaldırıldı', arsivle=False)
    return True


def kesim_kilidini_ac(o):
    kayit = ortak.kesilenler().get(o['siparisNo'])
    if not kayit:
        o['kesildi'] = False
        o['elleKesildi'] = False
        return True
    if not onay('%s · %s %s\nFatura: %s%s%s%s\n\nKilit açılırsa bu sipariş hiç kesilmemiş gibi olur ve uygulama yeniden kesebilir.'
                "\n\nÖnce DİA'daki yanlış faturayı silin ya da iptal edin; yoksa aynı sipariş için iki fatura olur.\n\nKilit açılsın mı?" % (
                    o['isim'], o.get('pazarAd') or 'Trendyol', o['siparisNo'], kayit.get('faturaNo') or '(numara yok)',
                    ' · fiş ' + kayit['fis'] if kayit.get('fis') else '', ' · elle işaretli' if kayit.get('elle') else '',
                    '\nKesim: ' + kayit['kesim'] if kayit.get('kesim') else '') +
                ("\n\n⚠️ KONTROL EDİLECEK: Kaydet'e basıldıktan sonra sorun çıkmıştı%s. Önce DİA'da bu siparişin faturası kayıtlı mı bakın; "
                 'KAYITLIYSA kilidi açmayın.' % (': ' + kayit['sorun'] if kayit.get('sorun') else '') if kayit.get('kontrol') or kayit.get('not') == 'KONTROL EDİLECEK' else ''),
                'Kesim kilidi'):
        return False
    ortak.kayit_kaldir(o, 'kilit açıldı', arsivle=True)
    o['bilgi'] = [b for b in (o.get('bilgi') or []) if not b.startswith('Daha önce kesildi')]
    return True


def bilinmeyen_stok_kaldir(o):
    if not onay("%s\n\n%s stok kodu DİA'da tanımlandı mı?\n\nKilit kaldırılırsa uygulama bu kodlu siparişleri kesmeyi dener; "
                'DİA kodu yine tanımazsa kesim bu siparişte durur.' % (o['isim'], ', '.join(o['stokYok'])), 'Stok kodu'):
        return False
    ortak.bilinmeyen_stok_kaldir(o)
    return True


def metinden_siparisler():
    r = girdi('DİA Fatura', 'Siparişleri yapıştırın (isim, stok kodu, fiyat, adet, kargo, tarih).', cok_satir=True)
    if not r or not r.strip():
        return []
    yeni = ortak.coz(r)
    for i, o in enumerate(yeni):
        t = ortak.kurusa(o['esitle']) if o.get('esitle') else sum(int(round(ortak.kurusa(k['fiyat']) * int(k['adet']))) for k in o['kalemler'])
        o.update({'id': 'm%d%d' % (int(time.time() * 1000), i), 'siparisNo': '', 'toplam': ortak.tl(t), 'sorun': [], 'bilgi': [], 'secili': True})
    return yeni


# ---------- fatura kesimi ----------
def cari_acilabilir(o):
    # Yeni cari açma: Trendyol, Hepsiburada ve N11 (17.11.2026'dan beri üçü de); adres bilgisi çekildiyse
    no = str((o or {}).get('siparisNo') or '')
    return bool(no) and bool((o or {}).get('cariBilgi'))


def bos_aramalari_atla(o, mesaj, yeni_cari_acilir, vknli, eposta_yok):
    """04.12.2026 (hız; kullanıcı: "carisi olmayan bireysellerin carilerini ararken çok oyalanıyor"; yeni carili sipariş
    ortalama 3 dk, carisi olan 46 sn). "Cari yoksa aç" açıkken kart yalnız e-postayla seçilir (isimle eşleşen eski cariye
    kesilmez, 18.11.2026). E-posta araması bu kesimde yapılıp hiç kart çıkmadıysa (fatura.EPOSTA_YOK) aynı adla bir daha
    aramak ve siparişteki diğer adlarla aramak sonucu değiştirmez: o aramalarda e-posta araması zaten tekrarlanmıyor, isimle
    bulunan karta da kesilmiyor (her biri ~30 sn). True dönerse bu aramalar atlanır, doğrudan yeni cari açılır.
    Eskisi gibi aranır: e-posta araması yapılamadıysa (filtre temizlenemedi, sütun bulunamadı), siparişte e-posta yoksa,
    kurumsalsa (VKN yolu ayrı), yeni cari açılamayacaksa ya da yeni cari zaten açıldıysa."""
    o = o or {}
    ep = str(o.get('eposta') or '').lower().strip()
    return bool(yeni_cari_acilir and not vknli and ep and ep in eposta_yok and not o.get('cariEklendi')
                and 'e-postayla bulunamadı' in str(mesaj or ''))


# ---------- yarıda kalan kayıt izi (04.12.2026) ----------
# Kullanıcı kararı 04.12.2026 ("bu açıklamayı neden ilk bakıyor"): kesimin başında HER siparişin numarası Fatura Listesi'nin
# Açıklama'sında aranıyordu (~7 sn/sipariş, 56 siparişte ~6,5 dk; 24.11'den beri bir kez bile fatura bulmadı). Uygulamanın
# kestiği her sipariş zaten kesilenlere yazılıyor; Açıklama araması yalnız "Kaydet'e basıldı ama kayıt yazılamadan uygulama
# kapandı" durumunu yakalar. Bu yüzden Kaydet'ten hemen önce siparişe iz bırakılır, iz YALNIZ "kesildi" diye kaydedilince
# silinir. Sonraki kesimde Açıklama'ya yalnız izi kalan siparişlerde bakılır. İz dosyası okunamazsa hepsine bakılır.
IZ_DOSYA = 'kaydet_izleri.json'


def kayit_izleri():
    # {siparisNo: {...}}; dosya yoksa {}; dosya var ama okunamıyorsa None (o zaman bütün siparişlerin Açıklama'sına bakılır)
    p = ortak.yol(IZ_DOSYA)
    if not os.path.exists(p):
        return {}
    for _ in range(3):
        try:
            with open(p, encoding='utf-8') as f:
                v = json.load(f)
            return v if isinstance(v, dict) else None
        except Exception:
            time.sleep(0.3)
    return None


def kayit_izi_yaz(o):
    # Kaydet'e basmadan hemen önce. Yazılamazsa hata yükselir ve Kaydet'e basılmaz (sipariş yeniden denenir)
    iz = kayit_izleri()
    if iz is None:
        iz = {}   # okunamayan dosyanın yerine yazılır; bir sonraki kesim bu sefer de hepsine bakmış olacak (yukarıdaki kural)
    iz[o['siparisNo']] = {'isim': o.get('isim'), 'zaman': ortak.tr_zaman()}
    ortak.json_yaz(ortak.yol(IZ_DOSYA), iz)


def kayit_izi_sil(o):
    # Yalnız sipariş "kesildi" diye kesilenlere yazıldıktan sonra
    try:
        iz = kayit_izleri()
        if iz and o.get('siparisNo') in iz:
            del iz[o['siparisNo']]
            ortak.json_yaz(ortak.yol(IZ_DOSYA), iz)
    except Exception as e:
        log.push("  (kayıt izi silinemedi: %s — sonraki kesimde bu siparişin Açıklama'sına bir kez bakılır)" % e)


def pencere_kes(siparisler, sira):
    if _kod_zamani() > ACILIS_KOD_ZAMANI + 1:
        bilgi_ver('Uygulama açıldıktan sonra programın dosyaları güncellendi. Hiçbir fatura kesilmedi.\n\n'
                  'Uygulamayı kapatıp yeniden açın, sonra siparişleri yeniden çekip kesin.')
        return
    import dia_ekran
    import fatura
    # Önce Appwrite'taki kesilenler yerel dosyaya eklenir; Appwrite'a ulaşılamazsa yerel dosyayla devam edilir; o da boşsa kesilmez
    bulut = ortak.appwrite_esitle()
    if not bulut['tamam'] and not ortak.kesilenler_var():
        bilgi_ver("Kesilen faturalar listesi bu bilgisayarda yok ve Appwrite'a ulaşılamadı (internet bağlantısı yok olabilir)."
                  "\n\nHangi siparişlerin daha önce kesildiği bilinmeden kesim yapılmaz. İnternet gelince tekrar deneyin.")
        return
    # Eşitleme yapılamadıysa (internet yok ya da Appwrite aylık okuma kotası doldu) başka bilgisayarda kesilenler bilinmez:
    # aynı siparişe ikinci fatura kesilebilir. Sessizce devam edilmez, açık onay istenir; varsayılan düğme İptal (16.11.2026).
    if not bulut['tamam']:
        log.push("Appwrite eşitlemesi yapılamadı: %s" % (bulut.get('hata') or 'bağlantı yok'))
        if not onay("DİKKAT: Kesilen faturalar Appwrite'tan alınamadı (%s).\n\nBaşka bir bilgisayarda (ya da sitede elle) kesilen faturalar "
                    "bu bilgisayarda bilinmiyor. Devam ederseniz AYNI SİPARİŞE İKİNCİ FATURA kesilebilir.\n\nYalnızca bu bilgisayardan "
                    "kesim yapıldığından eminseniz devam edin. Emin değilseniz İptal deyip internet bağlantısını kontrol edin."
                    "\n\nYine de devam edilsin mi?" % (bulut.get('hata') or 'internet bağlantısı ya da Appwrite kotası'), 'Eşitleme yapılamadı'):
            return
    kesilen_k = ortak.kesilenler()
    kontrol_k = {n: x for n, x in ortak.kontrol_listesi().items() if x.get('kalici') or not x.get('acildi')}

    def kilitli(o):
        # Kurumsal: Trendyol (23.11.2026), Hepsiburada (01.12.2026) ve N11'de (07.12.2026) firma bilgisi tamsa kesilir
        kurumsal_kilitli = bool(o and o.get('kurumsal') and not o.get('kurumsalBilgi'))
        return bool(o and (kurumsal_kilitli or o.get('kilit') or o.get('kesildi') or (o.get('siparisNo') and o['siparisNo'] in kesilen_k)
                           or (o.get('siparisNo') and o['siparisNo'] in kontrol_k)))
    kilitli_sayi = len([i for i in sira if kilitli(siparisler[i] if i < len(siparisler) else None)])
    sira = [i for i in sira if i < len(siparisler) and siparisler[i] and not kilitli(siparisler[i])]
    if not sira:
        if kilitli_sayi:
            bilgi_ver('Seçilenlerin hepsi kilitli (kurumsal, iade/talep açılmış ya da daha önce kesilmiş). Bunlar uygulamayla kesilmez.')
        return
    if not dia_ekran.olculdu():
        bilgi_ver("Bu bilgisayarda DİA ekran noktaları henüz ölçülmedi (noktalar.json). Fatura kesilmez.\n\n"
                  "Kurulumu yapan kişi kesif.py ile ölçmeli (WINDOWS_TASIMA.md, 8. bölüm).")
        return
    liste = ['• ' + ortak.ozet_satiri(siparisler[i]) for i in sira[:15]]
    if len(sira) > 15:
        liste.append('… ve %d sipariş daha' % (len(sira) - 15))
    # DİA oturumu süreli ("Diadestek 37 dakika sonra kapanacak"): kesim bitmeden kapanacaksa önceden söyle.
    # Bu tarama DİA ağacında dolaşıyor; DİA'da büyük bir liste açıkken pywinauto bazen kilitleniyordu (resim ekleme
    # çökmeleriyle aynı kök) ve onay penceresi hiç çıkmıyordu. Ayrı iş parçacığında, 4 sn sınırla yapılır:
    # takılırsa uyarı atlanır ama onay her zaman gösterilir (18.11.2026, kullanıcı: "Kes'e basınca kasıyor, onay çıkmıyor").
    oturum_uyari = ''
    _oturum = {'t': ''}

    def _oturum_tara():
        try:
            dw = dia_ekran.pencere(r'^DİA')
            _oturum['t'] = next((dia_ekran.deger(c) for c in dia_ekran.hepsi(dw, lambda c, r: r == 'AXStaticText')
                                 if 'sonra kapanacak' in (dia_ekran.deger(c) or '')), '') if dw else ''
        except Exception:
            pass
    try:
        th = threading.Thread(target=_oturum_tara, daemon=True)
        th.start()
        th.join(4)
        if th.is_alive():
            log.push('  (DİA oturum süresi taraması 4 sn içinde bitmedi, atlandı)')
        m = re.search(r'(?:(\d+)\s*saat\s*)?(\d+)\s*dakika sonra kapanacak', _oturum['t'] or '')
        if m:
            kalan = int(m.group(1) or 0) * 60 + int(m.group(2))
            gerek = -(-len(sira) * 40 // 60) + 3
            if kalan < gerek:
                oturum_uyari = '\n\n⚠️ DİA oturumu %d dk sonra kapanacak; bu kesim yaklaşık %d dk sürer. Önce DİA oturumunu yenileyin ya da daha az sipariş seçin.' % (kalan, gerek)
    except Exception:
        pass
    # Appwrite'ın reddettiği kesilen kayıtları (19.11.2026): öbür bilgisayar ve site bunları kesilmemiş sanıyor
    aw_hatali = ortak.appwrite_hatali()
    if aw_hatali:
        log.push("Appwrite'a gönderilemeyen %d kayıt var (appwrite_hatali): %s" % (len(aw_hatali), ', '.join(aw_hatali[:10])))
        oturum_uyari += ("\n\n⚠️ Appwrite'a gönderilemeyen %d kesilen kaydı var (%s%s). Bu bilgisayarda kilitliler ama sitede ve öbür "
                         'bilgisayarda kesilmemiş görünürler.' % (len(aw_hatali), ', '.join(aw_hatali[:5]), ' …' if len(aw_hatali) > 5 else ''))
    stc_sayi = len([i for i in sira if (siparisler[i].get('kurumsalBilgi') or {}).get('eFatura')])
    kurumsal_sayi = len([i for i in sira if siparisler[i].get('kurumsalBilgi')])
    if kurumsal_sayi:
        oturum_uyari += ('\n\nKurumsal %d sipariş var%s.' % (kurumsal_sayi, (": %d tanesi e-fatura (STC); numara DİA Fatura Listesi'ndeki son STC "
                                                                         "numarasından devam eder" % stc_sayi) if stc_sayi else ' (e-arşiv, ETC)'))
    onay_metni = ('%d fatura kesilecek:\n\n%s%s\n\nDİA\'da Cari Kart Listesi açık değilse program açar. Bitene kadar bilgisayara dokunmayın.'
                  "\n\nDurdurmak için Esc'ye basın: elindeki fatura bitince durur." % (len(sira), '\n'.join(liste), oturum_uyari))
    # "Cari yoksa aç" modu (13.11.2026, kullanıcı isteği): ana ekrandaki "Cari yoksa aç: Açık/Kapalı" düğmesiyle açılıp kapatılır
    # (tercih "cariAc"); yalnız Trendyol siparişlerinde çalışır
    ty_var = any(cari_acilabilir(siparisler[i]) for i in sira)
    cari_ac = ty_var and bool(ortak.tercihler().get('cariAc'))
    if ty_var:
        onay_metni += ('\n\nCari yoksa aç: %s' % ("AÇIK — cari DİA'da hiçbir adla ve e-postayla bulunamazsa yeni şahıs cari açılır, fatura ona kesilir "
                                                  '(Trendyol, Hepsiburada, N11, Pazarama, Koçtaş)' if cari_ac else 'KAPALI — cari bulunamazsa sipariş atlanır'))
    # Telegram'dan başlatılan kesim telefonda "Evet, kes" ile onaylandı (telegram_komut._kes_onay); burada yeniden sorulmaz
    if not UI.get('uzak') and not onay(onay_metni + '\n\nKesilsin mi?'):
        return
    izin = dia_ekran.izin_eksik()
    if izin:
        bilgi_ver(izin)
        return
    if not dia_ekran.pencere(r'^DİA'):
        bilgi_ver("DİA açık değil. DİA'yı açıp tekrar deneyin.")
        return
    if 'Fatura' in fatura.dia_sekmeleri():
        bilgi_ver('DİA\'da açık kalmış bir "Fatura" sekmesi var. O sekmeye geçip faturayı kontrol edin: kaydedilmemiş yarım bir faturaysa '
                  "Vazgeç ile kapatın (kaydetmeyin).\n\nKesim, DİA'da yalnızca Cari Kart Listesi açıkken başlar.")
        return
    UI['durdur'] = False
    dia_ekran.DURUM['durdurIstendi'] = False
    log.sifirla(canli=True)
    UI['kesimOturumu'] = time.strftime('%Y-%m-%dT%H:%M:%S')
    pencere_gizle()
    dia_ekran.esc_dinle()
    fatura.NUMARA['son'] = None   # numara sıra kontrolü: bu kesimde henüz kaydedilen yok
    fatura.NUMARA['stc'] = None
    fatura.NUMARA['etc'] = None
    fatura.FL.update({'actik': False, 'kullanildi': False})
    # DİA hazırlığı (23.11.2026): Fatura Listesi'nden son STC (e-faturalı sipariş varsa) ve son ETC numarası okunur; numara
    # kontrolü bizim kayıtlara değil DİA'nın kendi listesine göre yapılır. Sonra Cari Kart Listesi önde değilse program açar.
    # STC okunamazsa hiçbir fatura kesilmez; ETC okunamazsa kontrol kayıtlara göre (yalnız not) yapılır.
    try:
        if stc_sayi:
            fatura.NUMARA['stc'] = fatura.stc_son_numara()
        # ETC için Fatura Listesi OKUNMAZ (23.11.2026): listede başka bir ETC sırası var (ETC2026000009458), en büyük ETC
        # bizim sıramız değil; kontrol "geriye gidiyor" diye yanlış durduruyordu. ETC numarasını F1 ile DİA veriyor.
        fatura.cari_listesini_hazirla()
    except Exception as e:
        dia_ekran.esc_birak()
        yol_ = log.yaz()
        log.canli = False
        pencere_goster()
        bilgi_ver('Kesim başlamadı, hiçbir fatura kesilmedi:\n\n%s\n\nKayıt: %s' % (e if isinstance(e, ortak.Hata) else '%s: %s' % (type(e).__name__, e), yol_))
        return
    ui_js('basla()')
    kesilen, duran, atlanan, yeniden, ustuste_yeniden, yeni_cariler = 0, None, [], [], [0], []
    belirsiz = []     # (isim, neden) — Kaydet'ten sonra sorun çıktı, kilitlenip atlandı, kesim sürdü (23.12.2026)
    kontroller = []   # (isim, neden, kesildi mi) — tur sonu özetinde gösterilir (24.11.2026)
    uyarilar = []     # (isim, uyarı) — onaylanıp geçilen DİA uyarıları, ör. eksi stok (30.11.2026)
    stc_pdf = []      # (fatura no, pazaryeri) — kesimden sonra PDF'i DİA'dan kaydedilecek e-faturalar (01.12.2026)
    etc_pdf = []      # sipariş no — kesimden sonra PDF'i E-Arşiv Giden Kutusu'ndan alınıp siparişle karşılaştırılacak e-arşivler (04.12.2026)

    def kontrole_al(o, i, neden):
        # Kaydet'e basılmadan çıkan KONTROL: açık DİA ekranları kaydedilmeden kapatılır, sipariş kontrol.json'a yazılır
        import cari
        try:
            if cari.kart():
                cari.kaydetmeden_kapat()
            if dia_ekran.pencere(r'SCF2201|SCF2010') or dia_ekran.pencere(r'^Uyarı'):
                fatura.kaydetmeden_temizle()
            fatura.cari_listesine_don()
        except Exception as e5:
            log.push('  (KONTROL sonrası DİA ekranı kapatılırken: %s)' % e5)
        try:
            ortak.kontrol_ekle(o, neden)
        except Exception as e6:
            log.push('  (kontrol.json yazılamadı: %s)' % e6)
        kontroller.append((o['isim'], neden, False))
        ortak.telegram('⚠️ KONTROL EDİLECEK (kesilmedi)\n%s · %s\n%s' % (o['isim'], o.get('siparisNo') or '', neden[:300]))
        o['kilit'] = 'KONTROL EDİLECEK: ' + neden
        o['kontrolNedeni'] = neden
        ortak.ilerleme_bitir('atlandi', 'KONTROL EDİLECEK · ' + neden)
        log.push('  KONTROL EDİLECEK (kesilmedi): ' + neden)
        ui_js('durum(%d,"warn",%s)' % (i, j('KONTROL EDİLECEK (kesilmedi): ' + neden)))
    fatura.EPOSTA_YOK.clear()
    # "Cari yoksa aç" açıkken: e-postayla eşleşmeyen siparişi isimle var olan eski cariye kesme, yeni cari aç (kullanıcı kararı 18.11.2026)
    fatura.YENI_CARI_MODU[0] = cari_ac
    for i in sira:
        siparisler[i].pop('ikinciArama', None)
        siparisler[i].pop('kesimDenemesi', None)
        siparisler[i].pop('yenidenKesilecek', None)
        siparisler[i].pop('denenenIsimler', None)
        siparisler[i].pop('aramaIsmi', None)
        siparisler[i].pop('cariEklendi', None)
        siparisler[i].pop('turDuzeltildi', None)
        siparisler[i].pop('yetkiliAranmaz', None)
        siparisler[i].pop('digerAdAranmaz', None)
        siparisler[i].pop('epostaOnceOlmadi', None)
        siparisler[i].pop('tBas', None)
        siparisler[i].pop('onKontrol', None)   # her Kes'te Fatura Listesi'ne yeniden bakılır (liste yeniden çekilmese de)
    # Sitedeki canlı bar: bu kesimin bütün siparişleri önce "Sırada"
    ortak.ILERLEME['oturum'] = UI['kesimOturumu']
    ortak.ILERLEME['son'] = {}
    for i in sira:
        ortak.ilerleme(siparisler[i], 0, 'sirada')
    n = 0
    kesim_bas = time.time()

    def durmali():
        return UI['durdur'] or dia_ekran.DURUM['durdurIstendi'] or dia_ekran.esc_basildi_mi()
    # Ön kontrol toplu (01.12.2026, kullanıcı: "önceden kesilmiş mi bakarken çok oyalanıyor"): her sipariş için Fatura
    # Listesi'ne gidip Cari Kart Listesi'ne dönmek yerine kesimin başında hepsine tek seferde bakılır. Fatura bulunmayanlar
    # işaretlenir; fatura bulunan ya da bakılamayan sipariş işaretlenmez, kesim sırasında eskisi gibi tek başına bakılır
    # (bulunduysa orada KONTROL EDİLECEK olur). Kural değişmedi, yalnız sırası.
    # 04.12.2026 (kullanıcı kararı): Açıklama'ya yalnız yarıda kalmış (kayıt izi kalan) siparişlerde bakılır (kayit_izleri)
    izler = kayit_izleri()
    if izler is None:
        log.push("  (yarıda kalan kayıt dosyası okunamadı; bütün siparişlerin Açıklama'sına bakılacak)")
    else:
        for i in sira:
            if siparisler[i].get('siparisNo') and siparisler[i]['siparisNo'] not in izler:
                siparisler[i]['onKontrol'] = True
        yarim = [siparisler[i]['siparisNo'] for i in sira if siparisler[i].get('siparisNo') and not siparisler[i].get('onKontrol')]
        log.push("  (Açıklama kontrolü: %s)" % ("yarıda kalmış kesim yok, bakılmadı" if not yarim else
                                                "yalnız yarıda kalmış %d siparişe bakılacak: %s" % (len(yarim), ', '.join(yarim))))
    on_bak = [i for i in sira if siparisler[i].get('siparisNo') and not siparisler[i].get('onKontrol')]
    if len(on_bak) > 1:
        log.push("Ön kontrol: %d siparişin numarası Fatura Listesi'nde aranıyor" % len(on_bak))
        temiz_ = True   # 02.12.2026 (hız): süzgeçler yalnız ilk siparişte silinir; sonrakilerde yalnız Açıklama'ya yazılır
        for i in on_bak:
            if durmali():
                break
            o_ = siparisler[i]
            try:
                var_ = fatura.siparis_faturalari(o_, don=False, temizle=temiz_)
                temiz_ = False
            except Exception as e_:
                log.push('  (%s: ön kontrol yapılamadı, kesimde yeniden bakılacak — %s)' % (o_['siparisNo'], e_))
                continue
            if var_:
                log.push('  %s: Fatura Listesi\'nde bu numarayla fatura var, kesimde KONTROL EDİLECEK' % o_['siparisNo'])
            else:
                o_['onKontrol'] = True
        try:
            fatura.cari_listesine_don()
        except Exception as e_:
            log.push("  (ön kontrolden sonra Cari Kart Listesi'ne dönülemedi: %s)" % e_)
        log.push('  (ön kontrol bitti: %d siparişte fatura yok)' % len([i for i in on_bak if siparisler[i].get('onKontrol')]))
    while n < len(sira):
        i = sira[n]
        o, t0 = siparisler[i], time.time()
        o.setdefault('tBas', t0)   # siparişin ilk denemesinin başı (yeniden denemelerde değişmez; toplam süre için)
        # Telegram /durum için ilerleme (02.12.2026)
        UI['kesimDurum'] = {'sira': n + 1, 'toplam': len(sira), 'isim': o.get('isim'), 'kesilen': kesilen,
                            'kontrol': len(kontroller), 'atlanan': len(atlanan), 'baslangic': kesim_bas}
        _site_bildir(False)
        ui_js('durum(%d,"calisiyor","Kesiliyor…")' % i)
        log.push('%d/%d %s%s' % (n + 1, len(sira), ortak.ozet_satiri(o), ' · %s %s' % (o.get('pazarAd') or 'Trendyol', o['siparisNo']) if o.get('siparisNo') else ''))
        try:
            fatura.SON.clear()
            ortak.olc_basla()
            ortak.ilerleme_basla(o)
            # Kesmeden önce (24.11.2026, kullanıcı isteği): DİA Fatura Listesi'nde açıklamasında bu sipariş numarası geçen
            # fatura var mı? Varsa kesilmez, KONTROL EDİLECEK. Sipariş başına bir kez (yeniden denemelerde tekrarlanmaz).
            if o.get('siparisNo') and not o.get('onKontrol'):
                var = fatura.siparis_faturalari(o)
                o['onKontrol'] = True
                if var:
                    raise ortak.Kontrol("DİA'da açıklamasında bu sipariş numarası geçen fatura var: %s" % ', '.join(
                        str(x.get('Fatura No') or '?') for x in var))
                log.push("  (Fatura Listesi: bu sipariş numarasıyla fatura yok)")
            # Cari siparişteki başka bir adla aranıyorsa yalnız arama o adla yapılır; kayıtlar siparişin kendi adıyla kalır
            fatura.doldur(dict(o, isim=o['aramaIsmi']) if o.get('aramaIsmi') else o)
            if o.get('siparisNo'):
                kayit_izi_yaz(o)   # Kaydet'ten önce iz (yazılamazsa Kaydet'e basılmaz); "kesildi" kaydından sonra silinir
            fatura.kaydet()
            ortak.olc('kayıt-onayı')
            # Kayıttan sonra DİA'daki faturayı Fatura Listesi'nden oku (24.11.2026): tutmayan varsa KONTROL EDİLECEK
            try:
                dogrulama = fatura.kayit_dogrula(o, fatura.SON)
            except Exception as e7:
                dogrulama = ["Fatura Listesi'nden doğrulanamadı: %s" % (e7 if isinstance(e7, ortak.Hata) else '%s: %s' % (type(e7).__name__, e7))]
                log.push('  ' + dogrulama[0])
                ortak.s(fatura.cari_listesine_don)
            ortak.kesildi_olarak_isaretle(o, fatura.SON, UI['kesimOturumu'], kontrol=dogrulama)
            kayit_izi_sil(o)
            if dogrulama:
                kontroller.append((o['isim'], '; '.join(dogrulama), True))
            elif str(fatura.SON.get('faturaNo') or '').startswith('STC') and o.get('kurumsalBilgi'):   # 07.12.2026: N11 de
                # Doğrulamada tutan kurumsal e-fatura: PDF'i kesim sonunda DİA'dan kaydedilir (pazaryerine yükleme için)
                stc_pdf.append((fatura.SON['faturaNo'], o.get('pazarAd') or 'Trendyol'))
            if str(fatura.SON.get('faturaNo') or '').startswith('ETC') and o.get('siparisNo'):
                etc_pdf.append(o['siparisNo'])
            fatura.numara_kaydedildi(fatura.SON.get('faturaNo'))
            ortak.ilerleme_bitir('kesildi', fatura.SON.get('faturaNo') or '')
            o['kesildi'] = True
            kesilen += 1
            ustuste_yeniden[0] = 0
            toplam_ = time.time() - o.get('tBas', t0)
            log.push('  süre: %d sn  [%s]%s' % (round(time.time() - t0), ', '.join(ortak.OLCUM['adimlar']),
                                               ' · siparişin toplamı %d sn' % round(toplam_) if toplam_ - (time.time() - t0) > 1 else ''))
            yc = o.get('cariEklendi') if o.get('cariEklendi') not in (None, '?') else ''
            for uy_ in fatura.SON.get('uyarilar') or []:   # eksi stok gibi onaylanan DİA uyarıları (30.11.2026): bilgi olarak
                uyarilar.append((o['isim'], uy_))
            ortak.telegram('%s %s\n%s · %s ₺\n%s%s%s' % (
                '⚠️ KESİLDİ, KONTROL EDİLECEK' if dogrulama else '✅ Kesildi', fatura.SON.get('faturaNo') or '',
                o['isim'], o.get('toplam') or '', o.get('pazarAd') or 'Trendyol', ' ' + o['siparisNo'] if o.get('siparisNo') else '',
                ('\n' + '; '.join(dogrulama)[:300]) if dogrulama else (' · yeni cari ' + yc if yc else '')))
            ui_js('durum(%d,"ok",%s)' % (i, j(   # "ok": pencerede bitti sayılır, yeniden seçilmez (doğrulama sorunu olsa da kesildi)
                ('⚠ KONTROL EDİLECEK · ' if dogrulama else '✓ ') + (fatura.SON.get('faturaNo') or '') +
                (' · fiş ' + fatura.SON['fis'] if fatura.SON.get('fis') else '') + (' · yeni cari ' + yc if yc else '') +
                (' · ' + '; '.join(dogrulama) if dogrulama else '') +
                (' · ℹ ' + '; '.join(fatura.SON.get('uyarilar') or []) if fatura.SON.get('uyarilar') else ''))))
        except Exception as err:
            atlanabilir = isinstance(err, ortak.Hata) and err.atlanabilir
            mesaj = str(err) if isinstance(err, ortak.Hata) else '%s: %s' % (type(err).__name__, err)
            if isinstance(err, ortak.Kontrol) and not fatura.SON.get('kaydaBasildi'):
                kontrole_al(o, i, mesaj)
                n += 1
                if durmali():
                    break
                continue
            # Kurumsal (VKN'li) siparişte cari VKN/TC süzgeciyle aranır; bulunamadıysa aynı aramayı bir daha yapmak ve
            # firmanın yetkilisinin adıyla (ör. "Timur Tolun") şahıs cari aramak yanlış ve yavaş (01.12.2026, AST Bilgi:
            # VKN üç kez arandı, yetkili adıyla ararken çöktü). Doğrudan yeni cari (TÜRMOB) adımına geçilir.
            vknli = bool((o.get('kurumsalBilgi') or {}).get('vkn'))
            # Yeni cari açıldıktan sonraki aramada ikinci arama hakkı korunur (DİA listesi yeni kartı geç gösterebilir)
            if atlanabilir and vknli and not o.get('ikinciArama') and not o.get('cariEklendi'):
                o['ikinciArama'] = True
                o['yetkiliAranmaz'] = True
                log.push('  (kurumsal: VKN/TC ile cari yok; ikinci arama ve yetkili adıyla arama yapılmaz)')
            # E-postayla kart çıkmadı ve "Cari yoksa aç" açık: ikinci arama ve diğer adlarla arama boşuna (bos_aramalari_atla)
            if atlanabilir and not o.get('digerAdAranmaz') and bos_aramalari_atla(o, mesaj, cari_ac and cari_acilabilir(o),
                                                                                  vknli, fatura.EPOSTA_YOK):
                o['ikinciArama'] = True
                o['digerAdAranmaz'] = True
                log.push('  (e-postayla kart çıkmadı, "Cari yoksa aç" açık: aynı adla ve diğer adlarla yeniden aranmıyor)')
            if atlanabilir and not dia_ekran.pencere(r'SCF2201') and not o.get('ikinciArama'):
                # Cari bulunamadı ama arama bir aksilikten bozulmuş olabilir: atlamadan önce bir kez baştan ara
                o['ikinciArama'] = True
                log.push('  (%s…: cari bir kez daha aranıyor)' % mesaj[:60])
                if durmali():
                    ui_js('durum(%d,"warn","Durduruldu (cari ikinci kez aranmadı)")' % i)
                    break
                continue
            # Cari bu adla (ve e-postayla) bulunamadı: siparişteki diğer adlarla (sipariş veren, teslimat adresindeki kişi) dene
            # (12.11.2026, kullanıcı isteği). Hepsi bitince atlanır.
            denenen = o.setdefault('denenenIsimler', [])
            kalan_isim = [] if o.get('yetkiliAranmaz') or o.get('digerAdAranmaz') else [x for x in o.get('digerIsimler') or [] if x not in denenen]
            if atlanabilir and not dia_ekran.pencere(r'SCF2201') and kalan_isim:
                denenen.append(kalan_isim[0])
                o['aramaIsmi'] = kalan_isim[0]
                log.push('  (cari "%s" adıyla bulunamadı; siparişteki diğer adla aranıyor: "%s")' % (o['isim'], kalan_isim[0]))
                if durmali():
                    ui_js('durum(%d,"warn","Durduruldu (cari diğer adla aranmadı)")' % i)
                    break
                continue
            # Hiçbir adla/e-postayla bulunamadı: Trendyol siparişiyse DİA'da yeni şahıs cari aç (kullanıcının rehberi, 13.11.2026),
            # sonra aynı siparişi yeniden dene. Kaydet'ten önce takılırsa kart kaydedilmeden kapanır ve sipariş atlanır;
            # Kaydet'ten sonra takılırsa (kart kaydolmuş olabilir) kesim durur.
            cari_durdu = False
            if atlanabilir and not dia_ekran.pencere(r'SCF2201') and cari_ac and cari_acilabilir(o) and not o.get('cariEklendi'):
                import cari
                o['cariEklendi'] = '?'
                log.push('  (cari hiçbir adla ve e-postayla bulunamadı; DİA\'da yeni cari açılıyor — arama %d sn sürdü)' % round(
                    time.time() - o.get('tBas', t0)))
                t_kart = time.time()
                ui_js('durum(%d,"calisiyor","Cari bulunamadı, DİA\'da yeni cari açılıyor…")' % i)
                ortak.ilerleme(o, 1, 'calisiyor', "Cari bulunamadı, DİA'da yeni cari açılıyor")   # sitede canlı
                try:
                    kod = cari.cari_ekle(o)
                    o['cariEklendi'] = kod
                    o.pop('aramaIsmi', None)
                    yeni_cariler.append('%s (%s)' % (o['isim'], kod))
                    ortak.ilerleme(o, 1, 'calisiyor')   # sitede "Yeni cari: KOD" (ortak.ilerleme ekler)
                    ui_js('durum(%d,"calisiyor",%s)' % (i, j('Yeni cari açıldı: %s — fatura kesiliyor…' % kod)))
                    # Ek doğrulama (16.11.2026, kullanıcı isteği): listedeki filtre/isim silinir, liste yenilenir; sipariş yeniden
                    # denenirken isim filtreye baştan yazılır. Bulunamazsa bir kez daha aranır (ikinci arama hakkı yenilenir).
                    o.pop('ikinciArama', None)
                    fatura.EPOSTA_YOK.discard(str(o.get('eposta') or '').lower().strip())
                    try:
                        fatura.filtreleri_temizle()
                    except Exception:
                        pass
                    log.push('  (yeni cari %s açıldı — kart %d sn; filtre silinip isim yeniden aranacak, sonra fatura kesilecek)' % (
                        kod, round(time.time() - t_kart)))
                    log.yaz()
                    if durmali():
                        break
                    continue
                except Exception as e3:
                    m3 = str(e3) if isinstance(e3, ortak.Hata) else '%s: %s' % (type(e3).__name__, e3)
                    if isinstance(e3, ortak.Kontrol):
                        # TÜRMOB boş/hata ya da Trendyol–DİA tür çelişkisi (24.11.2026): kart kaydedilmeden kapatıldı, kesilmez
                        kontrole_al(o, i, 'Yeni cari açılmadı: ' + m3)
                        n += 1
                        if durmali():
                            break
                        continue
                    log.push('  YENİ CARİ AÇILAMADI: ' + m3)
                    mesaj += ' — yeni cari de açılamadı: ' + m3
                    cari_durdu = bool(cari.kart())
            elif atlanabilir and o.get('cariEklendi') and o['cariEklendi'] != '?':
                mesaj += ' — yeni açılan cari (%s) aramada bulunamadı' % o['cariEklendi']
            if atlanabilir and not dia_ekran.pencere(r'SCF2201') and not cari_durdu:
                if denenen:
                    mesaj += ' (diğer adlarla da arandı: %s)' % ', '.join(denenen)
                ortak.ilerleme_bitir('atlandi', mesaj)
                log.push('  ATLANDI: ' + mesaj)
                ortak.telegram('⏭ Atlandı\n%s · %s\n%s' % (o['isim'], o.get('siparisNo') or '', mesaj[:300]))
                ui_js('durum(%d,"warn",%s)' % (i, j('Atlandı: ' + mesaj)))
                atlanan.append(o['isim'])
                n += 1
                if durmali():
                    break
                continue
            if not isinstance(err, ortak.Hata):
                log.push('  ' + traceback.format_exc().strip().replace('\n', '\n  '))
            # Kaydet'e basılmadan çıkan sorun (12.11.2026): durmadan Vazgeç, bir kez daha dene; yine olmazsa siparişi
            # "yeniden kesilecek" diye işaretleyip sıradakine geç. Kaydet'e basıldıysa (fatura kaydolmuş olabilir) ya da
            # Esc'ye basıldıysa eskisi gibi durulur. DİA ekranı otomatik kapatılamazsa da durulur.
            esc_var = (isinstance(err, ortak.Hata) and err.esc) or dia_ekran.ESC['durdur']
            kesin_dur = isinstance(err, ortak.Hata) and getattr(err, 'durdur', False)
            if kesin_dur and not fatura.SON.get('kaydaBasildi'):
                # Numara sırası bozuk (19.11.2026): yeniden deneme yok; açık fatura KAYDEDİLMEDEN kapatılır ve kesim durur
                try:
                    if fatura.kaydetmeden_temizle():
                        log.push('  DİA ekranı kaydedilmeden kapatıldı (Vazgeç)')
                        mesaj += ' — açık fatura kaydedilmeden kapatıldı'
                except Exception as e2:
                    log.push('  (DİA ekranı kapatılırken: %s)' % e2)
            if not fatura.SON.get('kaydaBasildi') and not esc_var and not cari_durdu and not kesin_dur:
                deneme = o.get('kesimDenemesi', 0) + 1
                if mesaj.startswith('Fatura türü DİA\'ya göre düzeltildi') and not o.get('turDuzeltildi'):
                    o['turDuzeltildi'] = True   # tür düzeltmesi bir hata sayılmaz: deneme hakkı yemez (bir kez)
                    deneme -= 1
                o['kesimDenemesi'] = deneme
                log.push('  SORUN (%d. deneme): %s' % (deneme, mesaj))
                temiz = False
                try:
                    temiz = fatura.kaydetmeden_temizle()
                except Exception as e2:
                    log.push('  (DİA ekranı kapatılırken: %s)' % e2)
                if temiz:
                    log.push('  DİA ekranı kaydedilmeden kapatıldı (Vazgeç)')
                    if deneme < 2:
                        ui_js('durum(%d,"calisiyor",%s)' % (i, j('Sorun çıktı, yeniden deneniyor… (' + mesaj[:80] + ')')))
                        log.yaz()
                        if durmali():
                            ortak.ilerleme_bitir('atlandi', 'Yeniden kesilecek · ' + mesaj)
                            o['yenidenKesilecek'] = True
                            yeniden.append(o['isim'])
                            ui_js('durum(%d,"warn",%s)' % (i, j('Yeniden kesilecek: ' + mesaj)))
                            break
                        continue
                    o['yenidenKesilecek'] = True
                    ortak.ilerleme_bitir('atlandi', 'Yeniden kesilecek · ' + mesaj)
                    log.push('  YENİDEN KESİLECEK (2 denemede olmadı): ' + mesaj)
                    ui_js('durum(%d,"warn",%s)' % (i, j('Yeniden kesilecek (2 denemede olmadı): ' + mesaj)))
                    yeniden.append(o['isim'])
                    log.yaz()
                    n += 1
                    ustuste_yeniden[0] += 1
                    if ustuste_yeniden[0] >= 10:
                        # Art arda 10 sipariş olmadıysa sorun siparişlerde değil DİA'da (23.12.2026: 3'ten 10'a çıktı, kullanıcı
                        # "kesim durmasın" dedi; 10 art arda başarısızlıkta DİA'nın kendisi bozuktur, listeyi boşa dolaşmadan durulur)
                        log.push('  DURDU: art arda 10 sipariş kesilemedi; DİA ekranını kontrol edin')
                        duran = {'isim': '%s (art arda 10 sipariş kesilemedi, son sorun: %s)' % (o['isim'], mesaj)}
                        break
                    if durmali():
                        break
                    continue
                log.push('  (DİA ekranı otomatik kapatılamadı)')
            if fatura.SON.get('kaydaBasildi'):
                # Kaydet'e basıldıktan sonra durdu (19.11.2026): fatura DİA'ya kaydolmuş olabilir. Sipariş kesilenlere
                # "KONTROL EDİLECEK" diye yazılır ki bir sonraki kesimde aynı siparişe ikinci fatura kesilmesin.
                try:
                    if ortak.kontrol_kilidi_yaz(o, fatura.SON, UI['kesimOturumu'], mesaj):
                        o['kesildi'] = True
                        log.push('  Sipariş "KONTROL EDİLECEK" diye kilitlendi (fatura DİA\'ya kaydolmuş olabilir)')
                        mesaj += (" — sipariş kilitlendi: DİA'da fatura KAYDOLDUYSA bir şey yapmayın; KAYDOLMADIYSA listede "
                                  'kilidi açıp yeniden kesin')
                except Exception as e4:
                    log.push('  (kontrol kilidi yazılamadı: %s)' % e4)
                    mesaj += (' — DİKKAT: sipariş kilitlenemedi (%s). DİA\'da kontrol etmeden bu siparişi YENİDEN KESMEYİN; '
                              'fatura kaydolduysa "Elle kesildi" işaretleyin' % e4)
            # 23.12.2026 (kullanıcı: "sorun olduğu zaman o faturayı atlasın, kesmeden sonraki faturaya geçsin; ne olursa olsun
            # kesim durmasın"): Esc/Durdur ve numara sırası hatası (sonraki her fatura da yanlış numara alırdı) dışında DİA
            # ekranı (cari kartı, fatura ekranı, tanıdık uyarılar) kaydetmeden kapatılır; temizlenirse sipariş atlanır ve
            # sıradakine geçilir. Kaydet'e basıldıysa sipariş yukarıda KONTROL diye kilitlendi (ikinci fatura kesilmez).
            # Tanınmayan bir DİA penceresi kapatılamazsa, yanlış ekrana yazmamak için yine durulur.
            # Kaydet'e basılıp kilit YAZILAMADIYSA atlanmaz: sonraki kesimde aynı siparişe ikinci fatura kesilebilirdi
            if not esc_var and not kesin_dur and not durmali() and (not fatura.SON.get('kaydaBasildi') or o.get('kesildi')):
                temiz = False
                try:
                    import cari
                    if cari.kart():
                        cari.kaydetmeden_kapat()
                    temiz = fatura.kaydetmeden_temizle()
                    if temiz:
                        fatura.cari_listesine_don()
                except Exception as e8:
                    log.push('  (siparişi atlamak için DİA ekranı kapatılırken: %s)' % e8)
                    temiz = False
                if temiz:
                    if fatura.SON.get('kaydaBasildi'):
                        belirsiz.append((o['isim'], mesaj))
                        etiket = 'Atlandı, KONTROL EDİLECEK (fatura kaydolmuş olabilir)'
                    else:
                        o['yenidenKesilecek'] = True
                        yeniden.append(o['isim'])
                        etiket = 'Atlandı, yeniden kesilecek'
                    ortak.ilerleme_bitir('atlandi', etiket + ' · ' + mesaj)
                    log.push('  ATLANDI (kesim sürüyor): ' + mesaj)
                    ortak.telegram('⏭ %s\n%s · %s\n%s' % (etiket, o['isim'], o.get('siparisNo') or '', mesaj[:300]))
                    ui_js('durum(%d,"warn",%s)' % (i, j(etiket + ': ' + mesaj)))
                    log.yaz()
                    n += 1
                    if durmali():
                        break
                    continue
                log.push('  (DİA ekranı otomatik kapatılamadı; yanlış ekrana yazmamak için kesim durduruluyor)')
            esc_sonrasi =" (Esc'ye basılmıştı; Esc DİA ekranını da etkilemiş olabilir)" if dia_ekran.ESC['durdur'] else ''
            ortak.ilerleme_bitir('durdu', mesaj)
            log.push('  DURDU: ' + mesaj + esc_sonrasi)
            ui_js('durum(%d,"err",%s)' % (i, j('Durdu: ' + mesaj + esc_sonrasi + ' — DİA ekranı olduğu gibi bırakıldı')))
            duran = o
            break
        log.yaz()
        n += 1
        if durmali():
            break
    # Sipariş kontrolü için açılan Fatura Listesi sekmesi kapatılır (kullanıcının kendi açtığına dokunulmaz)
    try:
        if not dia_ekran.pencere(r'SCF2201|SCF1101'):
            fatura.fl_kapat()
    except Exception:
        pass
    # E-fatura PDF'leri (01.12.2026, kullanıcı isteği): kesilen STC faturalar E-Fatura Hazırlama'da taslağa çevrilip PDF'i
    # Masaüstü\E-Ticaret Kurumsal Faturalar\<Pazaryeri> klasörüne kaydedilir. GİB'e gönderim kullanıcıda kalır.
    pdf_sonuc = {}
    if stc_pdf and not duran and not durmali() and not dia_ekran.pencere(r'SCF2201|SCF1101'):
        try:
            import efatura
            log.push("E-fatura PDF'leri kaydediliyor (%d fatura)" % len(stc_pdf))
            pdf_sonuc = efatura.pdf_kaydet(stc_pdf, durmali)
        except Exception as e:
            log.push('  E-fatura PDF adımı çalışmadı: %s' % e)
            pdf_sonuc = {n: (False, str(e)) for n, _p in stc_pdf}
    # E-arşiv PDF kontrolü (04.12.2026, kullanıcı: "dia dan bütün faturaları toplu pdf olarak e arşiv giden kutusundan otomatik
    # olarak alalım entegratöre göndermeden ... karşılaştırsın"): kesilen ETC'lerin PDF'i E-Arşiv Giden Kutusu'ndan alınır,
    # siparişle karşılaştırılır (earsiv_pdf). Entegratöre gönderim kullanıcıda kalır. Esc ile durdurulabilir.
    earsiv_sonuc = {}
    if etc_pdf and not duran and not durmali() and not dia_ekran.pencere(r'SCF2201|SCF1101'):
        try:
            import earsiv_pdf
            log.push("E-arşiv PDF'leri alınıp siparişle karşılaştırılıyor (%d fatura)" % len(etc_pdf))
            sd_ = {o_.get('siparisNo'): o_ for o_ in siparisler if isinstance(o_, dict) and o_.get('siparisNo')}
            earsiv_sonuc = earsiv_pdf.kontrol_et(etc_pdf, ortak.kesilenler(), sd_, durmali)
        except Exception as e:
            log.push('  E-arşiv PDF adımı çalışmadı: %s' % (e if isinstance(e, ortak.Hata) else '%s: %s' % (type(e).__name__, e)))
    dia_ekran.esc_birak()
    # Durdurulunca sırada kalanlar sitede "Kesilmedi" olsun (sonsuza dek "Sırada" görünmesin)
    if ortak.ILERLEME['o'] is not None:
        ortak.ilerleme_bitir('kesilmedi')
    for i in sira:
        if ortak.ILERLEME['son'].get(siparisler[i].get('siparisNo')) == 'sirada':
            ortak.ilerleme(siparisler[i], 0, 'kesilmedi')
    yarida = n < len(sira) and not duran   # önceden "- 1" vardı: tek sipariş kalmışken durdurulunca "durduruldu" yazılmıyordu
    if dia_ekran.ESC['durdur'] and yarida:
        log.push('Esc ile durduruldu')
    yol = log.yaz()
    log.canli = False
    pencere_goster()
    ui_js('bitti()')
    atlanan_metin = ("\n\nCarisi DİA'da olmadığı için atlanan %d sipariş: %s%s\nBu carileri DİA'ya aktardıktan sonra listeyi yeniden çekip kesebilirsiniz." % (
        len(atlanan), ', '.join(atlanan[:10]), ' …' if len(atlanan) > 10 else '')) if atlanan else ''
    if yeni_cariler:
        atlanan_metin += '\n\nDİA\'da yeni cari açılan %d müşteri: %s' % (len(yeni_cariler), ', '.join(yeni_cariler[:10]) + (' …' if len(yeni_cariler) > 10 else ''))
    if yeniden:
        atlanan_metin +=('\n\nSorun çıktığı için kesilemeyen %d sipariş (DİA ekranı kaydedilmeden kapatıldı, fatura kesilmedi): %s%s\n'
                          'Listede "Yeniden kesilecek" yazıyor ve seçili duruyor; Kes ile yeniden kesebilirsiniz.') % (
            len(yeniden), ', '.join(yeniden[:10]), ' …' if len(yeniden) > 10 else '')
    if duran:
        son = '\n\nDuran sipariş: %s\nDİA ekranını kontrol edip faturayı elle tamamlayın ya da Vazgeç deyin.' % duran['isim']
    elif yarida:
        son = '\n\n%s durduruldu.' % ('Esc ile' if dia_ekran.ESC['durdur'] else 'İsteğiniz üzerine')
    else:
        son = ''
    # Tur sonu özeti (24.11.2026, kullanıcı isteği): kaç fatura kesildi, kaçı KONTROL EDİLECEK ve neden
    kesilip_kontrol = [k for k in kontroller if k[2]]
    kesilmeyen_kontrol = [k for k in kontroller if not k[2]]
    ozet = 'ÖZET\n• Kesilen fatura: %d%s\n• KONTROL EDİLECEK: %d%s' % (
        kesilen, (' (%d tanesi kayıttan sonraki doğrulamada tutmadı)' % len(kesilip_kontrol)) if kesilip_kontrol else '',
        len(kontroller), '' if kontroller else ' (yok)')
    for isim_, neden_, kesildi_ in kontroller[:15]:
        ozet += '\n   – %s: %s%s' % (isim_, 'KESİLDİ, doğrulama: ' if kesildi_ else 'kesilmedi — ', neden_[:160])
    if len(kontroller) > 15:
        ozet += '\n   … ve %d sipariş daha (kayıt dosyasında)' % (len(kontroller) - 15)
    if kesilmeyen_kontrol:
        ozet += '\n   Kesilmeyenler listede "KONTROL EDİLECEK" kilitli; elle baktıktan sonra sağ tıkla kilidi kaldırabilirsiniz.'
    if kesilip_kontrol:
        ozet += '\n   Kesilenleri DİA\'da kontrol edin (fatura no, tutar, ünvan).'
    if belirsiz:
        ozet += ('\n\n⚠️ KAYDET\'TEN SONRA SORUN ÇIKIP ATLANAN: %d (kesim durmadı)' % len(belirsiz))
        for isim_, neden_ in belirsiz[:15]:
            ozet += '\n   – %s: %s' % (isim_, neden_[:200])
        ozet += ('\n   DİA\'da bu siparişlerin faturası kayıtlı mı bakın. Kayıtlıysa bir şey yapmayın; değilse listede sağ tıklayıp '
                 'kilidi açın ve yeniden kesin.')
    if uyarilar:
        ozet += '\n\nBİLGİ — DİA uyarıları (onaylandı, faturalar kesildi):'
        for isim_, uy_ in uyarilar[:15]:
            ozet += '\n   – %s: %s' % (isim_, uy_[:160])
        if len(uyarilar) > 15:
            ozet += '\n   … ve %d uyarı daha (kayıt dosyasında)' % (len(uyarilar) - 15)
    if pdf_sonuc:
        tamam_ = [n for n, (ok_, _y) in pdf_sonuc.items() if ok_]
        olmayan_ = [(n, y_) for n, (ok_, y_) in pdf_sonuc.items() if not ok_]
        ozet += '\n\nE-FATURA PDF: %d kaydedildi%s' % (len(tamam_), (' (%s)' % ', '.join(tamam_)) if tamam_ else '')
        for n_, y_ in olmayan_:
            ozet += '\n   – %s: KAYDEDİLEMEDİ — %s' % (n_, str(y_)[:160])
        if olmayan_:
            ozet += ('\n   Kaydedilemeyenleri "Pazaryerine fatura yükle" sayfasındaki (ya da sitedeki "Fatura yükle"deki) '
                     '"Eksik PDF\'leri al" düğmesiyle alın.')
        ozet += ("\n   Sırada: DİA'da E-Fatura Gönder (GİB), sonra uygulamada \"Pazaryerine fatura yükle\".")
    if earsiv_sonuc:
        try:
            import earsiv_pdf
            ozet += '\n\n' + earsiv_pdf.ozet_metni(earsiv_sonuc)
        except Exception:
            pass
    elif etc_pdf:
        ozet += ("\n\nE-ARŞİV PDF: alınmadı (kesim durdu, Esc'ye basıldı ya da DİA'da açık fatura ekranı vardı). Entegratöre "
                 "göndermeden önce sitede Fatura kes → Karşılaştır → \"PDF'ten kontrol et\" ile bakabilirsiniz.")
    log.push(ozet)
    log.yaz()
    UI['kesimDurum'] = None
    _site_bildir(True)
    ortak.telegram('🏁 Kesim bitti\n' + ozet.replace('ÖZET\n', '')[:2500] + (son.replace('\n\n', '\n') if son else '') +
                   (atlanan_metin.replace('\n\n', '\n')[:800] if UI.get('uzak') else ''))
    if not UI.get('uzak'):   # uzaktan kesimde özet zaten telefona gitti
        bilgi_ver('%s%s%s\n\nKayıt: %s' % (ozet, atlanan_metin, son, yol))


# ---------- kurumsal faturaları Trendyol'a yükleme (30.11.2026) ----------
# Pencerede ayrı bir sayfa ("Trendyol'a fatura yükle"): Trendyol'da faturası beklenen kurumsal siparişler, klasördeki PDF'in
# siparişle karşılaştırılması (fatura no, tutar, VKN/TC, e-posta, sipariş no, ünvan) ve yükleme düğmeleri.
def trendyol_fatura_sayfasi(mesaj='', pazar=None, bas=None, bit=None, _no=None):
    # 30.11.2026: sayfa ana listeye bağlı değil (liste çekilmemiş ya da tarih aralığı dar olabiliyordu): son 60 günün
    # siparişleri her açılışta / "Yeniden kontrol et"te ayrıca çekilir.
    # 01.12.2026 (kullanıcı): ikisini birlikte çekmek yavaştı; sayfada Trendyol / Hepsiburada seçilir, yalnız o çekilir.
    # Seçim UI['tyPazar']'da kalır (yüklemeden sonra sayfa aynı pazaryeriyle yenilenir).
    import datetime as dt
    import trendyol_fatura as tf
    if pazar in ('ty', 'hb', 'n11'):   # 07.12.2026: N11
        UI['tyPazar'] = pazar
    pz_ = UI.get('tyPazar') or 'ty'
    pz_ad = {'hb': 'Hepsiburada', 'n11': 'N11', 'pz': 'Pazarama', 'kt': 'Koçtaş'}.get(pz_, 'Trendyol')
    # 01.12.2026 (kullanıcı): tarih aralığı sayfadan girilir (sipariş tarihi); girilmediyse son seçilen, o da yoksa son 60 gün
    def _gecerli(t):
        try:
            return dt.datetime.strptime(str(t or ''), '%d.%m.%Y').date()
        except ValueError:
            return None
    if _gecerli(bas) and _gecerli(bit):
        UI['tyAralik'] = (bas, bit)
    bugun = dt.date.today()
    a_, b_ = UI.get('tyAralik') or ((bugun - dt.timedelta(days=60)).strftime('%d.%m.%Y'), bugun.strftime('%d.%m.%Y'))

    def guncel():   # bu arada yeni bir istek geldiyse eski sonuç ekrana basılmaz
        return _no is None or _no == UI.get('tyIstekNo')
    ui_js('tyFaturaGoster(%s)' % j({'satirlar': [], 'bos': [], 'klasor': tf.KLASOR, 'siparisVar': True, 'yukleniyor': True, 'pazar': pz_,
                                    'bas': a_, 'bit': b_,
                                    'mesaj': (mesaj + '\n\n' if mesaj else '') + "%s'dan %s – %s siparişleri alınıyor…" % (pz_ad, a_, b_)}))
    sip = []
    try:
        sip = ortak.trendyol_cek(a_, b_, pz_)
    except Exception as e:
        mesaj = '\n'.join([m for m in (mesaj,) if m] + ["%s'dan siparişler alınamadı: %s" % (pz_ad, e)])
    if not guncel():
        return
    if not sip:
        mesaj = mesaj or ("%s'da %s – %s arasında verilen sipariş bulunamadı (tarihler SİPARİŞ tarihidir). Daha geniş bir "
                          "aralık seçin, ör. 1 ay." % (pz_ad, a_, b_))
        ui_js('tyFaturaGoster(%s)' % j({'satirlar': [], 'bos': [], 'klasor': tf.KLASOR, 'siparisVar': True, 'mesaj': mesaj, 'pazar': pz_,
                                        'bas': a_, 'bit': b_}))
        return
    satirlar, bos, yuklenen = tf.liste(sip, alt=pz_ad)
    if not guncel():
        return
    UI['tySiparis'] = {o.get('siparisNo'): o for o in sip}
    UI['tyFatura'] = {x['siparisNo']: x for x in satirlar}
    ui_js('tyFaturaGoster(%s)' % j({'satirlar': [{k: v for k, v in x.items() if k != 'pdf'} for x in satirlar], 'bos': bos, 'bas': a_, 'bit': b_,
                                    'yuklenen': [x for x in yuklenen if (x.get('pazar') or ('Hepsiburada' if str(x.get('siparisNo') or '').startswith('HB-') else 'N11' if str(x.get('siparisNo') or '').startswith('N11-') else 'Pazarama' if str(x.get('siparisNo') or '').startswith('PZ-') else 'Koçtaş' if str(x.get('siparisNo') or '').startswith('KT-') else 'Trendyol')) == pz_ad],
                                    'klasor': tf.KLASOR, 'siparisVar': True, 'mesaj': mesaj, 'pazar': pz_}))


def trendyol_faturalarini_yukle(nolar):
    import trendyol_fatura as tf
    tum = UI.get('tyFatura') or {}
    hazir = [tum[n] for n in nolar if n in tum and tum[n].get('hazir')]
    if not hazir:
        trendyol_fatura_sayfasi('Yüklenecek hazır fatura yok.')
        return
    # Yüklemeden hemen önce PDF yeniden kontrol edilir (sayfa açıkken dosya değişmiş olabilir)
    sip = dict(UI.get('tySiparis') or {})
    for h in list(hazir):
        k = tf.kontrol_et(sip.get(h['siparisNo']) or {}, h['faturaNo'], h['pdf'])
        if any(d == 'hata' for _a, d, _x in k):
            hazir.remove(h)
    if not hazir:
        trendyol_fatura_sayfasi('PDF\'ler yeniden kontrol edilince tutmadı; yüklenmedi.')
        return
    liste_ = '\n'.join('   • %s · %s · %s · %s ₺ · %s' % (h.get('pazar') or 'Trendyol', h['faturaNo'], h['isim'], h['toplam'], h['dosya'])
                       for h in hazir)
    hb_var = any(h.get('pazar') == 'Hepsiburada' for h in hazir)
    if not onay('%d kurumsal faturanın PDF\'i pazaryerine yüklenecek ve müşteriye gönderilecek:\n\n%s\n\n%sBu faturaları DİA\'da GİB\'e '
                'gönderdiniz mi? Yükleme geri alınamaz.\n\nYüklensin mi?' % (
                    len(hazir), liste_, ("Hepsiburada faturalarının PDF'i Appwrite'a konur, linki Hepsiburada'ya gönderilir "
                                         "(link kalıcıdır, silinmez).\n\n" if hb_var else '')), 'Pazaryerine fatura yükleme'):
        return
    sonuc = []
    for h in hazir:
        durum_, mesaj = tf.pazaryerine_yukle(h)
        log.push('%s fatura yükleme: %s · %s · paket %s · %s — %s' % (h.get('pazar') or 'Trendyol', h['isim'], h['faturaNo'], h['paket'],
                                                                     h['dosya'], mesaj))
        if durum_ in ('yuklendi', 'zatenVar') and sip.get(h['siparisNo']):
            sip[h['siparisNo']]['faturaVar'] = True
        sonuc.append('%s %s · %s: %s' % ('✓' if durum_ == 'yuklendi' else '•' if durum_ == 'zatenVar' else '✗', h['faturaNo'], h['isim'], mesaj))
    log.yaz()
    trendyol_fatura_sayfasi('\n'.join(sonuc))


# ---------- eksik e-fatura PDF'lerini DİA'dan alma (03.12.2026) ----------
# Kullanıcı: "20 aralığa kadar bu uygulamayı tam çalışır hale getirmem lazım … pdf sisteminde sıkıntılar mı var". Kesimden
# sonraki PDF adımı bir faturayı alamadıysa (DİA meşguldü, sipariş KONTROL EDİLECEK oldu, fatura önce GİB'e gönderildi) PDF
# artık elle değil "Pazaryerine fatura yükle" sayfasındaki (ve sitedeki) "Eksik PDF'leri al" düğmesiyle alınır. Yalnız
# kesilenler kaydındaki STC faturalar. İş sırasından geçer (kesimle aynı anda DİA'ya dokunmaz). Hiçbir şey yüklenmez.
PDF_AL_EN_COK = 30


def pdf_ozeti(sonuc, hata=''):
    tamam = [n for n, (ok_, _y) in sonuc.items() if ok_]
    olmayan = [(n, y_) for n, (ok_, y_) in sonuc.items() if not ok_]
    m = "E-fatura PDF'leri: %d kaydedildi%s" % (len(tamam), (' (%s)' % ', '.join(tamam)) if tamam else '')
    for n, y_ in olmayan:
        m += '\n   – %s: ALINAMADI — %s' % (n, str(y_)[:200])
    if hata:
        m += '\n' + hata
    return m


def pdf_al_isi(m):
    site = m.get('kaynak') == 'site'
    nolar = []
    for x in m.get('nolar') or []:
        x = str(x).strip().upper()
        if re.match(r'^STC\d{13}$', x) and x not in nolar:
            nolar.append(x)

    def bitti(sonuc, hata=''):
        if site:
            try:
                import site_komut
                site_komut.pdf_al_bitti(m, sonuc, hata)
            except Exception:
                pass
            return
        mesaj_ = pdf_ozeti(sonuc, hata) if sonuc else hata
        UI['tyIstekNo'] = UI.get('tyIstekNo', 0) + 1
        no_ = UI['tyIstekNo']

        def sayfa_():
            try:
                trendyol_fatura_sayfasi(mesaj_, _no=no_)
            except Exception as e_:
                ui_js('tyFaturaGoster(%s)' % j({'satirlar': [], 'bos': [], 'siparisVar': True, 'pazar': UI.get('tyPazar') or 'ty',
                                                'mesaj': mesaj_ + '\n\nListe yenilenemedi: %s' % e_}))
        threading.Thread(target=sayfa_, daemon=True).start()
    if not nolar:
        return bitti({}, "PDF'i alınacak fatura seçilmedi")
    if len(nolar) > PDF_AL_EN_COK:
        return bitti({}, "Bir seferde en çok %d faturanın PDF'i alınır" % PDF_AL_EN_COK)
    if _kod_zamani() > ACILIS_KOD_ZAMANI + 1:
        return bitti({}, "PDF'ler alınmadı: uygulama açıldıktan sonra programın dosyaları güncellendi. Uygulamayı kapatıp yeniden açın.")
    pazar = {}
    for sip, k in ortak.kesilenler().items():
        fno = str((k or {}).get('faturaNo') or '')
        if fno in nolar:
            sip = str(sip)
            pazar[fno] = 'Hepsiburada' if sip.startswith('HB-') else 'N11' if sip.startswith('N11-') else 'Pazarama' if sip.startswith('PZ-') else 'Koçtaş' if sip.startswith('KT-') else 'Trendyol'
    yok = [n for n in nolar if n not in pazar]
    if yok:
        return bitti({}, "PDF'ler alınmadı: kesilen faturalar kaydında olmayan fatura no (%s). Listeyi yeniden kontrol edin." % ', '.join(yok[:5]))
    faturalar = [(n, pazar[n]) for n in nolar]
    import dia_ekran
    import efatura
    import fatura
    izin = dia_ekran.izin_eksik()
    if izin:
        return bitti({}, "PDF'ler alınmadı: " + izin)
    if not dia_ekran.pencere(r'^DİA'):
        return bitti({}, "PDF'ler alınmadı: DİA açık değil. DİA'yı açıp yeniden deneyin.")
    if 'Fatura' in fatura.dia_sekmeleri() or dia_ekran.pencere(r'SCF2201|SCF1101'):
        return bitti({}, "PDF'ler alınmadı: DİA'da açık bir fatura ekranı var. Önce onu kapatın (kaydedilmemiş yarım faturaysa Vazgeç).")
    if not UI.get('uzak') and not onay("%d e-faturanın PDF'i DİA'dan alınacak:\n\n%s\n\nDİA'da E-Fatura Hazırlama ekranı kullanılır: "
                                       "Gönderilecek Faturalar'dakiler taslağa çevrilir (imzalanmadan), GİB'e gönderilmiş olanlar Giden "
                                       "Kutusu'ndan alınır. Hiçbir şey GİB'e gönderilmez, pazaryerine yüklenmez.\n\nBitene kadar bilgisayara "
                                       "dokunmayın. Durdurmak için Esc'ye basın.\n\nBaşlasın mı?" % (
                                           len(faturalar), '\n'.join('   • %s · %s' % (n, p) for n, p in faturalar)), "Eksik PDF'leri al"):
        ui_js('tyPdfIptal()')   # sayfadaki düğme geri gelsin
        return
    UI['durdur'] = False
    dia_ekran.DURUM['durdurIstendi'] = False
    log.sifirla(canli=True)
    pencere_gizle()
    dia_ekran.esc_dinle()

    def durmali():
        return UI['durdur'] or dia_ekran.DURUM['durdurIstendi'] or dia_ekran.esc_basildi_mi()

    def bildir(n, x):
        if site:
            try:
                import site_komut
                site_komut.pdf_al_ilerle(n, x)
            except Exception:
                pass
    sonuc, hata = {}, ''
    try:
        log.push("Eksik e-fatura PDF'leri DİA'dan alınıyor (%d fatura%s): %s" % (
            len(faturalar), ', siteden' + (' · ' + str(m.get('kim'))[:60] if m.get('kim') else '') if site else '', ', '.join(nolar)))
        sonuc = efatura.pdf_kaydet(faturalar, durmali, bildir)
    except Exception as e:
        hata = str(e) if isinstance(e, ortak.Hata) else '%s: %s' % (type(e).__name__, e)
        log.push("  E-fatura PDF alma çalışmadı: " + hata)
    finally:
        dia_ekran.esc_birak()
    if dia_ekran.ESC['durdur']:
        log.push('Esc ile durduruldu')
    log.push('EKSİK PDF ALMA — ' + pdf_ozeti(sonuc, hata))
    s(log.yaz)
    log.canli = False
    pencere_goster()
    bitti(sonuc, hata)


# ---------- KONTROL EDİLECEK işaretini DİA'dan doğrulama (03.12.2026) ----------
# "Pazaryerine fatura yükle" sayfasındaki (ve sitedeki) "KONTROL'ü doğrula" düğmesi. Kesimden sonraki doğrulama bir şeyi
# okuyamadığı için "KONTROL EDİLECEK" kalan e-faturalar DİA Fatura Listesi'nden SALT OKUNUR okunur, PDF'le birlikte siparişle
# karşılaştırılır; hepsi tutarsa işaret kaldırılır (kontrol_dogrula.py). DİA'da hiçbir şey kaydedilmez, silinmez, gönderilmez.
# İş sırasından geçer (kesimle aynı anda DİA'ya dokunmaz).
def dogrula_ozeti(sonuc, hata=''):
    tamam = [n for n, (ok_, _y) in sonuc.items() if ok_]
    kalan = [(n, y_) for n, (ok_, y_) in sonuc.items() if not ok_]
    m = 'KONTROL doğrulama: %d faturanın işareti kaldırıldı%s' % (len(tamam), (' (%s)' % ', '.join(tamam)) if tamam else '')
    for n, y_ in kalan:
        m += '\n   – %s: işaret KALDI — %s' % (n, str(y_)[:220])
    if hata:
        m += '\n' + hata
    return m


def kontrol_dogrula_isi(m):
    import kontrol_dogrula as kd
    site = m.get('kaynak') == 'site'
    nolar = []
    for x in m.get('nolar') or []:
        x = str(x).strip()
        if re.match(r'^(HB-|N11-|PZ-|KT-)?\d{5,20}$', x) and x not in nolar:
            nolar.append(x)

    def bitti(sonuc, hata=''):
        if site:
            try:
                import site_komut
                site_komut.kontrol_dogrula_bitti(m, sonuc, hata)
            except Exception:
                pass
            return
        mesaj_ = dogrula_ozeti(sonuc, hata) if sonuc else hata
        UI['tyIstekNo'] = UI.get('tyIstekNo', 0) + 1
        no_ = UI['tyIstekNo']

        def sayfa_():
            try:
                trendyol_fatura_sayfasi(mesaj_, _no=no_)
            except Exception as e_:
                ui_js('tyFaturaGoster(%s)' % j({'satirlar': [], 'bos': [], 'siparisVar': True, 'pazar': UI.get('tyPazar') or 'ty',
                                                'mesaj': mesaj_ + '\n\nListe yenilenemedi: %s' % e_}))
        threading.Thread(target=sayfa_, daemon=True).start()
    if not nolar or len(nolar) != len(m.get('nolar') or []):
        return bitti({}, 'Doğrulanacak fatura seçimi anlaşılamadı; listeyi yeniden kontrol edin')
    if len(nolar) > kd.EN_COK:
        return bitti({}, 'Bir seferde en çok %d fatura doğrulanır' % kd.EN_COK)
    if _kod_zamani() > ACILIS_KOD_ZAMANI + 1:
        return bitti({}, "Doğrulanmadı: uygulama açıldıktan sonra programın dosyaları güncellendi. Uygulamayı kapatıp yeniden açın.")
    sip = m.get('sip') if isinstance(m.get('sip'), dict) else (UI.get('tySiparis') or {})
    kes = ortak.kesilenler()
    yok = [n for n in nolar if not kd.isaretli(kes.get(n))]
    if yok:
        return bitti({}, 'Doğrulanmadı: KONTROL işareti olmayan sipariş (%s). Listeyi yeniden kontrol edin.' % ', '.join(yok[:5]))
    import dia_ekran
    import fatura
    izin = dia_ekran.izin_eksik()
    if izin:
        return bitti({}, 'Doğrulanmadı: ' + izin)
    if not dia_ekran.pencere(r'^DİA'):
        return bitti({}, "Doğrulanmadı: DİA açık değil. DİA'yı açıp yeniden deneyin.")
    if 'Fatura' in fatura.dia_sekmeleri() or dia_ekran.pencere(r'SCF2201|SCF1101'):
        return bitti({}, "Doğrulanmadı: DİA'da açık bir fatura ekranı var. Önce onu kapatın (kaydedilmemiş yarım faturaysa Vazgeç).")
    liste_ = '\n'.join('   • %s · %s · %s' % (kes[n].get('faturaNo') or '-', kes[n].get('isim') or '', n) for n in nolar)
    if not UI.get('uzak') and not onay("%d faturanın KONTROL EDİLECEK işareti DİA'dan doğrulanacak:\n\n%s\n\nDİA Fatura Listesi'nde "
                                       "sipariş numarasıyla SALT OKUNUR bakılır (hiçbir şey kaydedilmez, silinmez). Tek fatura varsa ve fatura "
                                       "no, fiş, tutar ile klasördeki PDF (VKN/TC, tutar, sipariş no) siparişle tutuyorsa işaret kaldırılır; "
                                       "fatura yüklemeye hazır olur. Bir şey bile tutmazsa işaret kalır.\n\nBitene kadar bilgisayara "
                                       "dokunmayın. Durdurmak için Esc'ye basın.\n\nBaşlasın mı?" % (len(nolar), liste_), "KONTROL'ü doğrula"):
        ui_js('tyDogrulaIptal()')   # sayfadaki düğme geri gelsin
        return
    UI['durdur'] = False
    dia_ekran.DURUM['durdurIstendi'] = False
    log.sifirla(canli=True)
    pencere_gizle()
    dia_ekran.esc_dinle()

    def durmali():
        return UI['durdur'] or dia_ekran.DURUM['durdurIstendi'] or dia_ekran.esc_basildi_mi()

    def bildir(n, x):
        if site:
            try:
                import site_komut
                site_komut.kontrol_dogrula_ilerle(n, x)
            except Exception:
                pass
    sonuc, hata = {}, ''
    try:
        log.push("KONTROL EDİLECEK işaretleri DİA'dan doğrulanıyor (%d fatura%s): %s" % (
            len(nolar), ', siteden' + (' · ' + str(m.get('kim'))[:60] if m.get('kim') else '') if site else '', ', '.join(nolar)))
        sonuc = kd.dogrula(nolar, sip, durmali, bildir)
    except Exception as e:
        hata = str(e) if isinstance(e, ortak.Hata) else '%s: %s' % (type(e).__name__, e)
        log.push('  KONTROL doğrulama çalışmadı: ' + hata)
    finally:
        dia_ekran.esc_birak()
    if dia_ekran.ESC['durdur']:
        log.push('Esc ile durduruldu')
    log.push(dogrula_ozeti(sonuc, hata))
    s(log.yaz)
    log.canli = False
    pencere_goster()
    tamam = [n for n, (ok_, _y) in sonuc.items() if ok_]
    if tamam and not site:   # siteden istendiyse bildirim site_komut.kontrol_dogrula_bitti'den gider
        ortak.telegram("✅ KONTROL işareti kaldırıldı (DİA'dan doğrulandı): %s" % ', '.join(
            '%s · %s' % (kes[n].get('faturaNo') or '-', kes[n].get('isim') or n) for n in tamam if n in kes)[:1500])
    bitti(sonuc, hata)


# ---------- DİA'yı uzaktan açıp giriş yapma (03.12.2026) ----------
# Kullanıcı: "siteden diayı açmak istiyorum oradan da dianın şifresini girmesini istiyorum ... telegramda /opendia 37439".
# Şifre yetkiliden alınıyor, 3 saatte bir değişiyor: saklanmaz (dia_giris). İş sırasından geçer: kesim, PDF alma vb.
# sürerken DİA'ya dokunmaz. Sonuç telefona ve sitenin olay akışına gider; şifre hiçbir mesajda geçmez.
def dia_ac_isi(m):
    import dia_giris
    import dia_ekran
    sifre = m.pop('sifre', '')   # iş kaydında kalmasın
    kaynak = {'site': 'siteden', 'telegram': "Telegram'dan"}.get(m.get('kaynak'), '')
    kim = str(m.get('kim') or '')[:60]
    log.push("DİA'ya giriş isteği (%s%s)" % (kaynak or 'uzaktan', (' · ' + kim) if kim else ''))
    UI['durdur'] = False
    dia_ekran.DURUM['durdurIstendi'] = False
    pencere_gizle()
    dia_ekran.esc_dinle()

    def bildir(metin):
        ortak.telegram('🔐 ' + metin)
    try:
        tamam, mesaj = dia_giris.ac(sifre, bildir, lambda: UI['durdur'] or dia_ekran.esc_basildi_mi())
    finally:
        sifre = None
        dia_ekran.esc_birak()
    log.push('  %s %s' % ('✓' if tamam else '✗', mesaj))
    ortak.telegram(('✅ ' if tamam else "❌ DİA'ya giriş yapılamadı: ") + mesaj)


# ---------- faturaları DİA'dan okuyup siparişle karşılaştırma (03.12.2026) ----------
# Sitedeki "Fatura kes → Karşılaştır" sekmesinin "DİA'dan oku" düğmesi (kullanıcı: "hem mailleri karşılaştırsın hem tutarları
# hem notları"). DİA Fatura Listesi'nde her siparişin numarası açıklamada aranır, bulunan faturaların tutarı/açıklaması/fatura
# no'su SALT OKUNUR okunur (karsilastir.dia_oku; kontrol_dogrula ile aynı yol). DİA'da hiçbir şey kaydedilmez, silinmez,
# gönderilmez; kesim kayıtlarına ve KONTROL işaretlerine dokunulmaz. İş sırasından geçer (kesimle aynı anda DİA'ya dokunmaz).
def karsilastir_dia_isi(m):
    import karsilastir as kr
    import site_komut

    def bitti(sonuc, hata=''):
        # Sonuç ayrı iş parçacığında yayınlanır: liste kurulurken iş sırası (ör. sıradaki kesim) beklemesin
        m['_bildirildi'] = True
        threading.Thread(target=site_komut.kars_dia_bitti, args=(m, sonuc, hata), daemon=True).start()
    nolar = []
    for x in m.get('nolar') or []:
        x = str(x).strip()
        if re.match(r'^(HB-|N11-|PZ-|KT-)?\d{5,20}$', x) and x not in nolar:
            nolar.append(x)
    if not nolar or len(nolar) != len(m.get('nolar') or []):
        return bitti({}, "DİA'dan okunacak fatura seçimi anlaşılamadı; yeniden karşılaştırın")
    if len(nolar) > kr.EN_COK_DIA:
        return bitti({}, "Bir seferde en çok %d fatura DİA'dan okunur" % kr.EN_COK_DIA)
    if _kod_zamani() > ACILIS_KOD_ZAMANI + 1:
        return bitti({}, "DİA'dan okunmadı: uygulama açıldıktan sonra programın dosyaları güncellendi. Uygulamayı kapatıp yeniden açın.")
    kes = ortak.kesilenler()
    yok = [n for n in nolar if not str((kes.get(n) or {}).get('faturaNo') or '')]
    if yok:
        return bitti({}, "DİA'dan okunmadı: kesim kaydında fatura no'su olmayan sipariş (%s). Yeniden karşılaştırın." % ', '.join(yok[:5]))
    import dia_ekran
    import fatura
    izin = dia_ekran.izin_eksik()
    if izin:
        return bitti({}, "DİA'dan okunmadı: " + izin)
    if not dia_ekran.pencere(r'^DİA'):
        return bitti({}, "DİA'dan okunmadı: DİA açık değil. DİA'yı açıp yeniden deneyin.")
    if 'Fatura' in fatura.dia_sekmeleri() or dia_ekran.pencere(r'SCF2201|SCF1101'):
        return bitti({}, "DİA'dan okunmadı: DİA'da açık bir fatura ekranı var. Önce onu kapatın (kaydedilmemiş yarım faturaysa Vazgeç).")
    UI['durdur'] = False
    dia_ekran.DURUM['durdurIstendi'] = False
    if site_komut.k_iptal_mi():   # 05.12.2026: sırada beklerken sitede "İptal et"e basıldı
        return bitti({}, "DİA'dan okuma iptal edildi (başlamadan)")
    log.sifirla(canli=True)
    pencere_gizle()
    dia_ekran.esc_dinle()

    def durmali():
        return UI['durdur'] or dia_ekran.DURUM['durdurIstendi'] or dia_ekran.esc_basildi_mi() or site_komut.k_iptal_mi()

    def bildir(n, x, asama=''):
        try:
            site_komut.kars_dia_ilerle(n, x, asama)
        except Exception:
            pass
    sonuc, hata = {}, ''
    try:
        log.push("Faturalar DİA'dan okunup siparişle karşılaştırılıyor (%d fatura, siteden%s): %s" % (
            len(nolar), (' · ' + str(m.get('kim'))[:60]) if m.get('kim') else '', ', '.join(nolar)))
        sonuc = kr.dia_oku(nolar, kes, durmali, bildir)
    except Exception as e:
        hata = str(e) if isinstance(e, ortak.Hata) else '%s: %s' % (type(e).__name__, e)
        log.push("  DİA'dan okuma çalışmadı: " + hata)
    finally:
        dia_ekran.esc_birak()
    if dia_ekran.ESC['durdur']:
        log.push('Esc ile durduruldu')
    okunan = [n for n, x in sonuc.items() if not x.get('hata')]
    log.push("DİA'dan okuma bitti: %d okundu, %d okunamadı%s" % (len(okunan), len(sonuc) - len(okunan), ('\n' + hata) if hata else ''))
    s(log.yaz)
    log.canli = False
    pencere_goster()
    bitti(sonuc, hata)


# ---------- e-arşiv PDF'lerini DİA'dan alıp siparişle karşılaştırma (04.12.2026) ----------
# Sitedeki "Fatura kes → Karşılaştır → PDF'ten kontrol et" (kesim sonunda da kendiliğinden çalışır). E-Arşiv Giden Kutusu'nda
# yalnız süzgece yazılır, fatura satırı işaretlenir, Diğer → PDF Kaydet. ENTEGRATÖRE GÖNDERİLMEZ, YAZDIRILMAZ; hiçbir fatura
# değişmez (earsiv_pdf). İş sırasından geçer (kesimle aynı anda DİA'ya dokunmaz).
def karsilastir_pdf_isi(m):
    import earsiv_pdf
    import site_komut

    # 05.12.2026 sitede "E-arşivleri doğrula" (dogrula): pazaryeri/tarih seçilmez; son N günde kesilen bütün e-arşivler
    dogrula = bool(m.get('dogrula'))
    dg = {'nolar': [], 'uyari': ''}

    def bitti(yeni, hata=''):
        m['_bildirildi'] = True
        if dogrula:
            threading.Thread(target=site_komut.dogrula_bitti, args=(m, yeni, hata, dg['nolar'], dg['uyari']), daemon=True).start()
        else:
            threading.Thread(target=site_komut.kars_pdf_bitti, args=(m, yeni, hata), daemon=True).start()
    if dogrula:
        try:
            gun = min(max(int(m.get('gun') or 30), 1), 90)
        except (TypeError, ValueError):
            gun = 30
        m['gun'] = gun
        try:
            # 05.12.2026: sitede pazaryeri seçildiyse yalnız o
            m['nolar'] = earsiv_pdf.son_kesilenler(ortak.kesilenler(), gun, site_komut.KARS_PAZAR.get(m.get('pazar') or '', ''))
        except Exception as e:
            return bitti({}, 'Kesim kayıtları okunamadı: %s' % e)
        if not m['nolar']:
            return bitti({}, '')
        m['tumu'] = True
    nolar = []
    for x in m.get('nolar') or []:
        x = str(x).strip()
        if re.match(r'^(HB-|N11-|PZ-|KT-)?\d{5,20}$', x) and x not in nolar:
            nolar.append(x)
    if not nolar or len(nolar) != len(m.get('nolar') or []):
        return bitti({}, "PDF'i alınacak fatura seçimi anlaşılamadı; yeniden karşılaştırın")
    # 05.12.2026 "E-arşivin tümünü karşılaştır" (tumu): klasörde PDF'i olanlar DİA'ya gidilmeden yeniden karşılaştırılır
    tumu = bool(m.get('tumu'))
    sinir = earsiv_pdf.TUMU_EN_COK if tumu else earsiv_pdf.EN_COK
    if len(nolar) > sinir:
        return bitti({}, "Bir seferde en çok %d e-arşivin PDF'i alınır" % sinir)
    if _kod_zamani() > ACILIS_KOD_ZAMANI + 1:
        return bitti({}, "PDF'ler alınmadı: uygulama açıldıktan sonra programın dosyaları güncellendi. Uygulamayı kapatıp yeniden açın.")
    kes = ortak.kesilenler()
    etc = [n for n in nolar if earsiv_pdf.FNO.match(str((kes.get(n) or {}).get('faturaNo') or ''))]
    if not etc:
        return bitti({}, "PDF'ler alınmadı: seçilenlerin hiçbiri bu uygulamayla kesilmiş e-arşiv (ETC) değil")
    dg['nolar'] = etc
    # 05.12.2026 "PDF'leri DİA'dan yeniden al" (yalnız Gönderilecek ile): DİA hep gerekir, eski PDF kullanılmaz
    tazele = bool(dogrula and m.get('yenile') and m.get('sekme') == 'gonderilecek')
    if dogrula:
        try:
            # 09.12.2026: yeniden almada kaç e-arşiv olduğu Gönderilecek taranınca belli olur; o zamana dek toplam yazılmaz
            site_komut.k_dia_suan('e-arşivler sayıldı' if not tazele else 'hazırlanıyor', toplam=0 if tazele else len(etc), nolar=etc)
        except Exception:
            pass
    import dia_ekran
    import fatura
    # tümünde hepsinin PDF'i klasörde varsa DİA hiç gerekmez (DİA kapalıyken de çalışır)
    pdfsiz = etc if tazele else [n for n in etc if not earsiv_pdf.var_olan_mi(str(kes[n]['faturaNo']), earsiv_pdf.pazar_adi(n))] if tumu else etc
    dia_gerek = bool(pdfsiz)
    if dia_gerek:
        izin = dia_ekran.izin_eksik()
        engel = ("PDF'ler alınmadı: " + izin) if izin else \
            "PDF'ler alınmadı: DİA açık değil. DİA'yı açıp yeniden deneyin." if not dia_ekran.pencere(r'^DİA') else \
            "PDF'ler alınmadı: DİA'da açık bir fatura ekranı var. Önce onu kapatın (kaydedilmemiş yarım faturaysa Vazgeç)." \
            if ('Fatura' in fatura.dia_sekmeleri() or dia_ekran.pencere(r'SCF2201|SCF1101')) else ''
        if engel and dogrula and len(pdfsiz) < len(etc):
            # doğrulamada DİA kullanılamıyorsa PDF'i olanlara yine bakılır; olmayanlar "bakılamadı" kalır
            dg['uyari'] = "%d faturanın PDF'i yok ve alınamadı (%s)" % (len(pdfsiz), engel.replace("PDF'ler alınmadı: ", ''))
            etc = [n for n in etc if n not in pdfsiz]
            dia_gerek = False
        elif engel:
            return bitti({}, engel)
    if dogrula:
        # her pazaryerinin siparişleri (yalnız e-arşivi olanlar); alınamayan pazaryerinde kesim kaydıyla karşılaştırılır
        import datetime as _dt
        sd, uy = {}, []
        bas_ = (_dt.date.today() - _dt.timedelta(days=m['gun'] + 3)).strftime('%d.%m.%Y')
        bit_ = _dt.date.today().strftime('%d.%m.%Y')
        for pz_, adi_ in site_komut.KARS_PAZAR.items():
            if not any(earsiv_pdf.pazar_adi(n) == adi_ for n in etc):
                continue
            if site_komut.k_iptal_mi():
                return bitti({}, "E-arşiv doğrulama iptal edildi (başlamadan)")
            try:
                site_komut.k_dia_suan('%s siparişleri alınıyor' % adi_)
                for o_ in ortak.trendyol_cek(bas_, bit_, pz_) or []:
                    if isinstance(o_, dict) and o_.get('siparisNo'):
                        sd[o_['siparisNo']] = o_
            except Exception as e:
                uy.append('%s siparişleri alınamadı (%s); kesim kaydıyla bakıldı' % (adi_, e if isinstance(e, ortak.Hata) else type(e).__name__))
        dg['uyari'] = '; '.join([x for x in [dg['uyari']] + uy if x])
        # 05.12.2026 (kullanıcı: "bireysel kurumsal olarak da seçebilelim"): sipariş kurumsal mı; sipariş yoksa PDF'teki
        # vergi no 10 haneyse kurumsal (bilinmeyen bireysel sayılır)
        if m.get('musteri') in ('bireysel', 'kurumsal'):
            _ek = earsiv_pdf.kayitlar()

            def _kurumsal_mi(n):
                if sd.get(n):
                    return bool(sd[n].get('kurumsal'))
                return len(re.sub(r'\D', '', str(((_ek.get(n) or {}).get('bilgi') or {}).get('tckn') or ''))) == 10
            istenen_k = m['musteri'] == 'kurumsal'
            etc = [n for n in etc if _kurumsal_mi(n) == istenen_k]
            dg['nolar'] = list(etc)
            if not etc:
                return bitti({}, 'Son %d günde kesilen %s e-arşiv yok' % (m['gun'], m['musteri']))
            site_komut.k_dia_suan('%d %s e-arşiv' % (len(etc), m['musteri']) if not tazele else 'hazırlanıyor',
                                  toplam=0 if tazele else len(etc), nolar=etc)
        try:
            site_komut.k_dia_suan("PDF'ler karşılaştırılıyor" if not dia_gerek else "DİA hazırlanıyor")
        except Exception:
            pass
    else:
        try:
            sd = site_komut.k_siparisler(m.get('pazar'), m.get('bas'), m.get('bit'))
        except Exception as e:
            return bitti({}, "PDF'ler alınmadı: siparişler pazaryerinden alınamadı (%s)" % (e if isinstance(e, ortak.Hata) else type(e).__name__))
    UI['durdur'] = False
    dia_ekran.DURUM['durdurIstendi'] = False
    if site_komut.k_iptal_mi():   # 05.12.2026: sırada beklerken sitede "İptal et"e basıldı
        return bitti({}, "E-arşiv PDF kontrolü iptal edildi (başlamadan)")
    log.sifirla(canli=True)
    pencere_gizle()
    dia_ekran.esc_dinle()

    def durmali():
        return UI['durdur'] or dia_ekran.DURUM['durdurIstendi'] or dia_ekran.esc_basildi_mi() or site_komut.k_iptal_mi()

    def bildir(n, x):
        try:
            site_komut.kars_pdf_ilerle(n, x)
        except Exception:
            pass
    yeni, hata = {}, ''
    try:
        log.push("E-arşiv PDF'leri alınıp siparişle karşılaştırılıyor (%d fatura, siteden%s): %s" % (
            len(etc), (' · ' + str(m.get('kim'))[:60]) if m.get('kim') else '', ', '.join(etc)))
        # 05.12.2026 sitede "Nereye bakılsın": gonderilecek (1. sekme) / giden (2. sekme) / ikisi
        sekmeler_ = (0,) if m.get('sekme') == 'gonderilecek' else (1,) if m.get('sekme') == 'giden' else (0, 1)
        disari = []
        earsiv_pdf.SON_HATA[0] = ''
        # 09.12.2026 (kullanıcı: "sayıyı bilmeden 337 yazıyor"): yeniden almada Gönderilecek'te kaç e-arşiv olduğu taranınca
        # belli olur; o zamana kadar sitede toplam gösterilmez (0), tarama bitince bulunan sayı yazılır
        if tazele:
            site_komut.k_dia_suan("Gönderilecek Faturalar taranıyor", toplam=0)
            earsiv_pdf.ILERLEME[0] = lambda n, bitti_: site_komut.k_dia_suan(
                ("Gönderilecek'te %d e-arşiv bulundu" if bitti_ else "%d e-arşiv bulundu, taranıyor") % n, toplam=n if bitti_ else 0)
        try:
            yeni = earsiv_pdf.kontrol_et(etc, kes, sd or {}, durmali, bildir, yontem='tek' if m.get('yontem') == 'tek' else 'toplu',
                                         var_olan=tumu, sekmeler=sekmeler_, disari=disari, tam_tarama=tazele,
                                       yenile=bool(m.get('tekrar')))
        finally:
            earsiv_pdf.ILERLEME[0] = None
        if tazele:
            # yeniden almada sonuca yalnız bu sefer gerçekten alınıp bakılanlar girer; tarama yarıda kaldıysa iş hatayla biter
            dg['nolar'] = [n for n in dg['nolar'] if n in yeni]
            if earsiv_pdf.SON_HATA[0]:
                hata = "Gönderilecek Faturalar taranamadı: %s. DİA'da E-Arşiv Giden Kutusu'nda satır başında \">\" işareti " \
                       "kaldıysa Space ile kaldırın, sonra yeniden deneyin." % earsiv_pdf.SON_HATA[0]
        if dogrula and disari:   # seçilen sekmede olmayanlar sonuca sayılmaz
            dg['nolar'] = [n for n in dg['nolar'] if n not in set(disari)]
            dg['uyari'] = '; '.join(x for x in [dg['uyari'], ("Gönderilecek Faturalar'daki %d e-arşivin PDF'i DİA'dan yeniden alındı" % len(dg['nolar']))
                                                if tazele else '%d fatura seçilen sekmede olmadığı için sayılmadı' % len(disari)] if x)
    except Exception as e:
        hata = str(e) if isinstance(e, ortak.Hata) else '%s: %s' % (type(e).__name__, e)
        log.push("  E-arşiv PDF kontrolü çalışmadı: " + hata)
    finally:
        dia_ekran.esc_birak()
    if dia_ekran.ESC['durdur']:
        log.push('Esc ile durduruldu')
        hata = hata or 'Esc ile durduruldu'
    elif site_komut.k_iptal_mi():
        log.push('Siteden iptal edildi')
        hata = 'Siteden iptal edildi' + (' (%d fatura kontrol edildi)' % len(yeni) if yeni else '')
    log.push(earsiv_pdf.ozet_metni(yeni) or "E-arşiv PDF kontrolü: hiçbir PDF alınmadı")
    s(log.yaz)
    log.canli = False
    pencere_goster()
    bitti(yeni, hata)


# ---------- resim ekleme ----------
def resim_ekrani_goster(ozet=None):
    ui_js('resimEkrani(%s)' % j(ortak.resim_ekran_verisi(ozet)))


def resim_dosyasi_sec():
    y = dosya_sec('Stok kartlarına eklenecek resmi seçin', [('Resim', '*.jpg *.jpeg *.png')])
    if not y:
        return None
    y = os.path.normpath(y)
    t = ortak.tercihler()
    t['resimYolu'] = y
    s(ortak.json_yaz, ortak.yol('ayarlar.json'), t)
    return y


def resim_ekle_baslat():
    import dia_ekran
    import resim
    yol_ = ortak.tercihler().get('resimYolu')
    if not yol_ or not os.path.exists(yol_):   # Mac'ten gelen ayarlar.json'daki yol bu bilgisayarda yok
        yol_ = resim_dosyasi_sec()
    if not yol_:
        resim_ekrani_goster()
        return
    izin = dia_ekran.izin_eksik()
    if izin:
        bilgi_ver(izin, 'Resim ekle')
        return
    if not resim.onde(resim.R_LISTE):
        bilgi_ver("DİA'da önde Stok-Malzeme Listesi (SCF2300) açık değil. Listeyi açıp filtreleyin, sonra tekrar deneyin.", 'Resim ekle')
        return
    grup = s(resim.r_grup_adi) or 'Filtresiz liste'
    kelimeler = resim.r_filtre_kelimeleri(grup)
    if not kelimeler:   # filtresiz listede bütün resimsiz kartlara aynı resim gider: başlatılmaz
        bilgi_ver("Listede isim filtresi yok. Filtresiz listede bütün resimsiz kartlara bu resim eklenirdi.\n\nDİA'da listeyi ürün adıyla "
                  'filtreleyin (ör. İNOX İMBUS CİVATA), sonra tekrar başlatın.', 'Resim ekle')
        return
    c = dugmeli_soru('Grup: %s\nResim: %s\n\nListedeki Resim Sayısı boş olan bütün stok kartlarına bu resim eklenecek; resmi olanlara dokunulmaz. '
                     'Adında "%s" geçmeyen kartlar atlanır.\n\n'
                     'Önce liste baştan sona kaydırılıp resimsiz kartlar not edilir, sonra her biri sırayla bulunup resmi eklenir. '
                     'Yarıda kalırsa yeniden başlatın: resmi eklenmiş kartlar atlanır, kaldığı yerden devam eder.\n\n'
                     'Bitene kadar bilgisayara dokunmayın. Durdurmak için Esc tuşuna basın.' % (
                         grup, os.path.basename(yol_), ' '.join(kelimeler)), 'Resim ekle',
                     [('Başlat', 'evet')])
    if not c:
        return
    UI['durdur'] = False
    dia_ekran.DURUM['durdurIstendi'] = False
    log.sifirla(canli=False)
    pencere_gizle()
    dia_ekran.esc_dinle()
    try:
        ozet = resim.resim_ekle(yol_, grup, kelimeler, c == 'hayir',
                                lambda: UI['durdur'] or dia_ekran.DURUM['durdurIstendi'] or dia_ekran.esc_basildi_mi())
    finally:
        dia_ekran.esc_birak()
    pencere_goster()
    resim_ekrani_goster(ozet)


# ---------- komutlar ----------
def komut(m):
    cmd = m.get('cmd')
    if cmd == 'cek':
        try:
            ortak.appwrite_esitle()   # çekme betikleri "daha önce kesildi" işaretini kesilenler.json'dan okur
            ortak.s(ortak.sirket_kelimeleri)   # ayarlar.json'a varsayılan şirket kelimeleri yazılsın (trendyol_cek okur)
            ekle = m.get('ekle') or None
            gelen = ortak.trendyol_cek(m['bas'], m['bit'], m.get('pazar'), ekle=ekle, bekleyen=True)
            ortak.bilinmeyen_stok_isaretle(gelen)
            lb_ = UI.get('listeBilgi') or {}
            if ekle and (lb_.get('pazar') or 'ty') == (m.get('pazar') or 'ty'):
                # Sipariş no ile ekleme (15.12.2026): eklenenler mevcut listeye katılır; listede olan aynı sipariş yenilenir
                yeni_ = {o.get('id') for o in gelen}
                gelen = [o for o in UI['siparisler'] if o.get('id') not in yeni_] + gelen
                m = dict(m, bas=lb_.get('bas') or m['bas'], bit=lb_.get('bit') or m['bit'])
            # Çekme sürerken sıraya girmiş "kes" istekleri eski listenin sıra numaralarını taşır: at
            kalan = []
            while not UI['kuyruk'].empty():
                x = UI['kuyruk'].get_nowait()
                if x.get('cmd') != 'kes':
                    kalan.append(x)
            for x in kalan:
                UI['kuyruk'].put(x)
            UI['siparisler'] = gelen
            UI['listeBilgi'] = {'pazar': m.get('pazar') or 'ty', 'bas': m['bas'], 'bit': m['bit'], 'zaman': time.strftime('%H:%M')}
            ui_js('yukle(%s)' % j(gelen))
            p_ad = {'hb': 'Hepsiburada', 'n11': 'N11', 'pz': 'Pazarama', 'kt': 'Koçtaş'}.get(m.get('pazar'), 'Trendyol')
            if ortak.CEKIM_UYARI[0]:
                log.push(ortak.CEKIM_UYARI[0])
            if m.get('uzak'):   # Telegram'dan istendi: özet ve uyarı telefona (02.12.2026)
                # Ekrandaki pazaryeri ve tarih kutuları da çekilen aralığa ayarlanır (yoksa liste ile kutular farklı görünüyordu)
                ui_js('uzakListe(%s)' % j({'pazar': m.get('pazar') or 'ty', 'bas': m['bas'], 'bit': m['bit']}))
                if m.get('kaynak') == 'site':   # siteden istendi: sonuç sitenin olay akışına
                    import site_komut
                    site_komut.cek_bitti(gelen, ortak.CEKIM_UYARI[0], m.get('istek'))
                    return
                import telegram_komut
                telegram_komut.cek_bitti(gelen, ortak.CEKIM_UYARI[0])
                return
            if ortak.CEKIM_UYARI[0]:
                bilgi_ver(ortak.CEKIM_UYARI[0], 'Eksik sipariş')
            if not gelen:
                bilgi_ver("%s – %s arasında %s'da sipariş bulunamadı.%s" % (m['bas'], m['bit'], p_ad,
                          '\n\nHepsiburada yalnızca son 1 ayda teslim edilen / kargoya verilen paketleri veriyor.' if m.get('pazar') == 'hb' else ''))
        finally:
            ui_js('cekildi()')
    elif cmd in ('stokKilit', 'kilitAc', 'elle', 'geriAl', 'kontrolKilit'):
        i = m.get('i')
        o = UI['siparisler'][i] if isinstance(i, int) and i < len(UI['siparisler']) else None
        if not o or o.get('siparisNo') != m.get('no'):
            return
        if cmd == 'kontrolKilit':
            if o.get('kontrolNedeni') and onay('%s · %s\n\nKONTROL EDİLECEK: %s\n\nSiparişe elle baktınız ve uygulamanın kesmesi doğru mu? '
                                               'Kilit kaldırılırsa uygulama bu siparişi keser (kesim sırasındaki kontroller yine çalışır).' % (
                                                   o['isim'], o['siparisNo'], o['kontrolNedeni']), 'KONTROL kilidi'):
                if ortak.kontrol_kaldir(o['siparisNo']) or o['kontrolNedeni'].startswith('bireysel siparişte'):
                    if not ortak.kontrol_listesi().get(o['siparisNo']):
                        ortak.kontrol_ekle(o, o['kontrolNedeni'])
                        ortak.kontrol_kaldir(o['siparisNo'])
                    if (o.get('kilit') or '').startswith('KONTROL EDİLECEK'):
                        o['kilit'] = ''
                    o['kontrolNedeni'] = ''
                    o['bilgi'] = [b for b in (o.get('bilgi') or []) if not b.startswith('KONTROL EDİLECEK')]
                    ui_js('kontrolKilidiKalkti(%d)' % i)
        elif cmd == 'stokKilit':
            if o.get('stokYok') and bilinmeyen_stok_kaldir(o):
                ui_js('stokKilidiKalkti(%d)' % i)
        elif cmd == 'kilitAc':
            if kesim_kilidini_ac(o):
                ui_js('isaretKaldirildi(%d)' % i)
        elif cmd == 'elle':
            em = elle_kesildi_isaretle(o)
            if em:
                ui_js('elleIsaretlendi(%d,%s)' % (i, j(em)))
        elif elle_isareti_kaldir(o):
            ui_js('isaretKaldirildi(%d)' % i)
    elif cmd == 'tyFaturaSayfa':
        # 02.12.2026: sayfa "alınıyor…"da takılı kaldı (ortak iş sırasında başka işi bekliyordu). Ayrı iş parçacığında
        # çalışır; üst üste basılırsa yalnız son isteğin sonucu gösterilir; hata sayfada yazar (arkada kalan pencere yok).
        UI['tyIstekNo'] = UI.get('tyIstekNo', 0) + 1
        no_ = UI['tyIstekNo']

        def is_():
            try:
                trendyol_fatura_sayfasi(pazar=m.get('pazar'), bas=m.get('bas'), bit=m.get('bit'), _no=no_)
            except Exception as e_:
                if no_ == UI.get('tyIstekNo'):
                    ui_js('tyFaturaGoster(%s)' % j({'satirlar': [], 'bos': [], 'siparisVar': True, 'pazar': UI.get('tyPazar') or 'ty',
                                                    'mesaj': 'Siparişler alınamadı: %s' % (e_ if isinstance(e_, ortak.Hata) else '%s: %s' % (type(e_).__name__, e_))}))
        threading.Thread(target=is_, daemon=True).start()
    elif cmd == 'tyFaturaYukle':
        trendyol_faturalarini_yukle([str(x) for x in (m.get('nolar') or [])])
    elif cmd == 'pdfAl':
        try:
            pdf_al_isi(m)
        finally:   # siteden istendiyse sayfa "PDF alınıyor"da kalmasın (beklenmeyen hata olsa da)
            if m.get('kaynak') == 'site' and not m.get('_bildirildi'):
                import site_komut
                s(site_komut.pdf_al_bitti, m, {}, "PDF alma yarıda kesildi (beklenmeyen hata; DİA Fatura Kayıtları'na bakın)")
    elif cmd == 'kontrolDogrula':
        try:
            kontrol_dogrula_isi(m)
        finally:   # siteden istendiyse sayfa "doğrulanıyor"da kalmasın (beklenmeyen hata olsa da)
            if m.get('kaynak') == 'site' and not m.get('_bildirildi'):
                import site_komut
                s(site_komut.kontrol_dogrula_bitti, m, {}, "KONTROL doğrulama yarıda kesildi (beklenmeyen hata; DİA Fatura Kayıtları'na bakın)")
    elif cmd == 'karsilastirDia':
        try:
            karsilastir_dia_isi(m)
        finally:   # sayfa "DİA'dan okunuyor"da kalmasın (beklenmeyen hata olsa da)
            if not m.get('_bildirildi'):
                import site_komut
                m['_bildirildi'] = True
                s(site_komut.kars_dia_bitti, m, {}, "DİA'dan okuma yarıda kesildi (beklenmeyen hata; DİA Fatura Kayıtları'na bakın)")
    elif cmd == 'karsilastirPdf':
        try:
            karsilastir_pdf_isi(m)
        finally:   # sayfa "PDF'ler alınıyor"da kalmasın (beklenmeyen hata olsa da)
            if not m.get('_bildirildi'):
                import site_komut
                m['_bildirildi'] = True
                s(site_komut.kars_pdf_bitti, m, {}, "E-arşiv PDF kontrolü yarıda kesildi (beklenmeyen hata; DİA Fatura Kayıtları'na bakın)")
    elif cmd == 'diaAc':
        dia_ac_isi(m)
    elif cmd == 'tyFaturaKlasor':
        import trendyol_fatura as tf
        os.makedirs(tf.KLASOR, exist_ok=True)
        os.startfile(tf.KLASOR)
    elif cmd == 'kontrolAyarlari':
        ui_js('kontrolAyarlariGoster(%s)' % j(ortak.kontrol_ayarlari()))
    elif cmd == 'kontrolAyarKaydet':
        v = ortak.kontrol_ayari_kaydet(m.get('acik') is True, m.get('kelimeler') or [])
        ui_js('kontrolAyarlariGoster(%s,%s)' % (j(v), j('Kaydedildi. Listedeki siparişlere uygulanması için siparişleri yeniden çekin.')))
    elif cmd == 'kontrolKaldirNo':
        no = str(m.get('no') or '')
        x = ortak.kontrol_listesi().get(no) or {}
        if x and not x.get('kalici') and onay('%s · %s\n\nKONTROL EDİLECEK: %s\n\nKilit kaldırılsın mı? Kaldırılırsa uygulama bu siparişi '
                                             'kesebilir (kesim sırasındaki kontroller yine çalışır).' % (x.get('isim') or '', no, x.get('neden') or ''),
                                             'KONTROL kilidi'):
            ortak.kontrol_kaldir(no)
            for i, o in enumerate(UI['siparisler']):
                if o.get('siparisNo') == no and o.get('kontrolNedeni'):
                    if (o.get('kilit') or '').startswith('KONTROL EDİLECEK'):
                        o['kilit'] = ''
                    o['kontrolNedeni'] = ''
                    ui_js('kontrolKilidiKalkti(%d)' % i)
        ui_js('kontrolAyarlariGoster(%s)' % j(ortak.kontrol_ayarlari()))
    elif cmd == 'ceviriler':
        cv = ortak.json_oku(ortak.yol('eslestirme.json'))
        ui_js('cevirileriGoster(%s)' % j({'stok': cv.get('stok') or {}, 'barkod': cv.get('barkod') or {}}))
    elif cmd == 'resim':
        resim_ekle_baslat()
    elif cmd == 'resimEkrani':
        resim_ekrani_goster()
    elif cmd == 'resimDegistir':
        resim_dosyasi_sec()
        resim_ekrani_goster()
    elif cmd == 'yazdirEkrani':
        ui_js('yazdirEkrani(%s,"")' % j(ortak.yazdirma_verisi(UI['siparisler'])))
    elif cmd == 'yazdir':
        ym = ''
        try:
            ym = ortak.rapor_islemi(m)
        finally:   # hata olsa da düğmeler geri gelsin
            ui_js('yazdirEkrani(%s,%s)' % (j(ortak.yazdirma_verisi(UI['siparisler'])), j(ym)))
    elif cmd == 'yazdirKlasor':
        os.makedirs(ortak.RAPOR_KOK, exist_ok=True)
        os.startfile(ortak.RAPOR_KOK)
    elif cmd == 'tercih':
        ortak.tercih_kaydet(m.get('anahtar'), m.get('deger'))
    elif cmd == 'ayar':
        pazar_ayarlari(m.get('pazar'))
    elif cmd == 'guncelle':
        guncelle_dugmesi()
    elif cmd == 'excel':
        bilgi_ver('Excel şablonu henüz tanımlı değil. Şimdilik "Metin yapıştır" ile devam edin.')
    elif cmd == 'metin':
        yeni = metinden_siparisler()
        ortak.bilinmeyen_stok_isaretle(yeni)
        UI['siparisler'] = UI['siparisler'] + yeni
        if yeni:
            ui_js('yukle(%s,true)' % j(yeni))
    elif cmd == 'kes':
        pencere_kes(UI['siparisler'], [int(x) for x in m.get('sira') or []])


def isci():
    # Açılışta: silinmiş/eksik kesilenler.json Appwrite'tan tamamlanır. Sonra mesajlar sırayla; boşta dakikada bir Appwrite sırası.
    s(ortak.appwrite_hatali_yeniden_dene)   # daha önce reddedilip ayrılmış kayıtlar her açılışta bir kez daha denenir
    s(ortak.appwrite_esitle)
    while True:
        try:
            m = UI['kuyruk'].get(timeout=1)
        except queue.Empty:
            s(ortak.appwrite_sira_kontrol)
            s(guncelleme_yokla)
            continue
        UI['mesgul'] = m.get('cmd')   # Telegram /durum ve /closepc (kesim sürerken kapatılmaz) için
        UI['uzak'] = bool(m.get('uzak'))   # Telegram'dan / siteden geldiyse bilgisayarda pencere açılmaz (bilgi_ver / onay)
        _site_bildir(False)
        try:
            komut(m)
        except ortak.Hata as e:
            bilgi_ver('Hata: %s' % e)
        except Exception as e:
            s(ortak.Gunluk.yaz, log)
            bilgi_ver('Hata: %s: %s\n\n%s' % (type(e).__name__, e, traceback.format_exc()[-1500:]))
        UI['mesgul'] = None
        UI['uzak'] = False
        _site_bildir(True)


def _site_bildir(liste):
    # Sitedeki "Fatura kes" sayfası: iş başladı/bitti (durum) ve liste değiştiyse (liste; aynıysa yazılmaz)
    try:
        import site_komut
        site_komut.durum_kirli()
        if liste:
            site_komut.liste_kirli()
    except Exception:
        pass


def basladi():
    UI['hwnd'] = ctypes.windll.user32.FindWindowW(None, BASLIK) or None
    try:
        import dia_ekran
        dia_ekran.DURUM['kendiPencere'] = UI['hwnd']
    except Exception:
        pass   # pywinauto yoksa yalnızca DİA'ya dokunmayan işler çalışır; kesimde hata verir
    threading.Thread(target=isci, daemon=True).start()
    try:
        import guncelle
        guncelle.acildi()
    except Exception:
        pass
    try:   # Telegram komutları (01.12.2026, 02.12.2026 kesim kontrolü) — yalnız kayıtlı sohbetten
        import telegram_komut
        import dia_ekran as de_

        def durdur_():
            UI['durdur'] = True
            de_.DURUM['durdurIstendi'] = True
        UI['uzakApi'] = {'mesgul': lambda: UI.get('mesgul'), 'kuyruga': UI['kuyruk'].put,
                         'siparisler': lambda: UI.get('siparisler') or [], 'listeBilgi': lambda: UI.get('listeBilgi'),
                         'kesimDurum': lambda: UI.get('kesimDurum'), 'durdur': durdur_,
                         'durduruluyor': lambda: bool(UI.get('durdur')) and UI.get('mesgul') == 'kes',
                         'cariAc': lambda: bool(ortak.tercihler().get('cariAc')),
                         # Telegram'da / sitede filtre değişince ekrandaki filtre kutuları da değişir (02.12.2026)
                         'filtreUygula': lambda f: ui_js('uzakFiltre(%s)' % j(f))}
        telegram_komut.baslat(UI['uzakApi'])
    except Exception:
        pass
    try:   # Siteden yönetme (02.12.2026): "Fatura kes" sekmesi — Appwrite üzerinden; anahtar yoksa çalışmaz
        import site_komut
        if UI.get('uzakApi'):
            site_komut.baslat(UI['uzakApi'])
    except Exception:
        pass


def tek_kopya():
    # Program iki kez açılırsa ikisi aynı siparişi kesebilir ve birbirinin kesilenler kaydını ezebilir (19.11.2026)
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    k32.CreateMutexW.restype = ctypes.c_void_p
    k32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
    UI['mutex'] = k32.CreateMutexW(None, False, 'Local\\WaweFinanceDIA_TekKopya')
    if ctypes.get_last_error() == 183:   # ERROR_ALREADY_EXISTS
        w = ctypes.windll.user32.FindWindowW(None, BASLIK)
        if w:
            ctypes.windll.user32.ShowWindow(w, 9)   # SW_RESTORE
            ctypes.windll.user32.SetForegroundWindow(w)
        else:
            _mb('WaweFinance for DİA zaten açık.', BASLIK, 0x40)
        return False
    return True


def main():
    if not tek_kopya():
        return
    import webview
    UI['win'] = webview.create_window(BASLIK, html=ortak.pencere_html(), js_api=Api(), width=1180, height=720, min_size=(900, 560))
    webview.start(basladi)
    # Pencere kapandı (02.12.2026): sitede "Bağlı · kesiliyor" kalmasın; durum "kapalı", yarım kalan siparişler "kesilmedi"
    try:
        import site_komut
        site_komut.kapaniyor()
    except Exception:
        pass


if __name__ == '__main__':
    main()
