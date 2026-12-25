# WaweFinance for DİA: kesimden sonra kurumsal e-faturaların (STC) PDF'ini DİA'dan kaydeder (01.12.2026, kullanıcı isteği:
# "2. adımı da ekle"). Kullanıcının öğrettiği elle akışın aynısı (01.12.2026 AST Bilgi STC2026000000323'te adım adım denendi):
#   Favori Ekranlar → "E-Fatura Giden Kutusu" → [EFA1030] E-Fatura Hazırlama
#   1 Gönderilecek Faturalar: YALNIZ bu kesimde kesilen faturalar (fatura no ile) TEK tık + Space → E-Fatura Oluştur
#     → "N kayıt fatura imzalanmadan E-Fatura'ya dönüştürülsün mü?" (N = seçtiğimiz sayı ise) Evet
#   2 E-Fatura Taslakları: her fatura için satıra TEK tık + Space → Diğer → "PDF Kaydet" → kaydetme penceresinde dosya adı
#     kutusuna tam yol (Masaüstü\E-Ticaret Kurumsal Faturalar\<Pazaryeri>\<fatura no>.pdf) → Kaydet
#     → "İndirilen PDF dosyası açılsın mı?" Hayır → işaret Space ile geri kaldırılır
#   3 Giden Kutusu (03.12.2026, "Eksik PDF'leri al" düğmesi; akış 01.12.2026'da 315/316/319/321'de elle denendi): GİB'e
#     zaten gönderilmiş fatura 1'de ve 2'de yoktur. Fatura No süzgecine numara yazılır → tek satır kalınca TEK tık + Space
#     → Diğer → tam adı "P PDF Kaydet" olan öğe (yanındaki "Seçili Faturaları Arşivle"ye dokunulmaz) → aynı kaydetme adımı.
#     Sonda süzgeç silinir.
# YAZDIR, HIZLI YAZDIR, TASLAKLARI SİL, ARŞİVLE, TEKRAR ZARFLA VE GÖNDER, AKTARILANLARI SİL'e ASLA dokunulmaz (düğmeler kimlikle
# seçilir). E-FATURA GÖNDER'e YALNIZ gonder() basar (18.12.2026, kullanıcı kararı: "yüklediğimiz zaman e-fatura gönder tuşuna
# bassın"; yalnız kurumsal STC, sitede yüklemeden hemen önce). E-arşivde Entegratöre Gönder'e hiçbir zaman basılmaz. Beklenmeyen bir pencere/sayı görülürse durulur; hiçbir şey
# zorlanmaz.
import os
import re
import time

import dia_ekran as d
import fatura as f
import ortak
import trendyol_fatura as tf

log = ortak.log
TASLAK_TABLO = 'tab_Taslaklar.tbl_Taslaklar.lqTableView'
GIDEN_TABLO = 'tab_Gonderilenler.tbl_Gonderilen_FaturaBazinda.lqTableView'
FNO = re.compile(r'^[A-Z]{3}\d{13}$')


class Dur(ortak.Hata):
    pass


def _pencere():
    w = d.pencere(r'EFA1030')
    if w:
        return w
    if 'E-Fatura Hazırlama' in f.dia_sekmeleri() and f.sekmeye_gec('E-Fatura Hazırlama'):
        w = d.pencere(r'EFA1030')
        if w:
            return w
    w = f.favoriden_ac('E-Fatura Giden Kutusu', r'EFA1030')
    log.push("  (E-Fatura Hazırlama, DİA ana ekranındaki Favori Ekranlar'dan açıldı)")
    return w


def _aid(c):
    return str(getattr(c.element_info, 'automation_id', '') or '')


def _bul(w, son_ek, en_az_boy=0, gorunur=False):
    for c in w.descendants():
        if _aid(c).endswith(son_ek) and c.element_info.rectangle.height() >= en_az_boy \
                and (not gorunur or c.element_info.rectangle.width() > 0):
            return c
    return None


def _gorulen(tb):
    # Tablodaki fatura numaraları
    return {x for h in f.tablo_hucreleri(tb) for x in h if FNO.match(x or '')}


def _tikla_orta(c, kez=1):
    r = c.element_info.rectangle
    f.tikla((r.left + r.right) // 2, (r.top + r.bottom) // 2, kez)


def _dia_bekle(sure):
    # DİA meşgulken (ör. faturaları taslağa çevirirken) Windows onu "yanıt vermiyor" sayar; yanıt verene kadar beklenir.
    # Dönüş: DİA yanıt veriyor mu
    t0 = time.time()
    while True:
        h = d.ana_pencere()
        if not h or not d.user32.IsHungAppWindow(h):
            return True
        if time.time() - t0 >= sure:
            return False
        f.delay(1.0)


def _sekme_bul(w, adi):
    return next((c for c in w.descendants() if c.element_info.control_type == 'TabItem' and (c.element_info.name or '') == adi), None)


def _secili(s):
    # Sekme seçili mi: True / False / None (okunamadı)
    try:
        return bool(s.iface_selection_item.CurrentIsSelected)
    except Exception:
        return None


def _sekme(w, adi, deneme_sayisi=4):
    # 03.12.2026: 3 fatura birlikte taslağa çevrilirken DİA meşguldü, "2 E-Fatura Taslakları"na tek tık boşa gitti ve PDF
    # adımı durdu. Artık tıklamadan sonra sekmenin gerçekten seçildiği okunur; seçilmediyse DİA'nın yanıt vermesi
    # beklenip yeniden tıklanır (sekme başlığına tıklamak zararsız). Seçim okunamıyorsa eskisi gibi tek tıkla yetinilir.
    for deneme in range(1, deneme_sayisi + 1):
        _dia_bekle(60)
        s = _sekme_bul(w, adi)
        if not s:
            raise Dur('E-Fatura Hazırlama\'da "%s" sekmesi bulunamadı' % adi)
        _tikla_orta(s)
        f.delay(2.0)
        f.agac_tazele(adi)
        s = _sekme_bul(w, adi)
        if s is not None and _secili(s) is not False:
            return
        if deneme < deneme_sayisi:
            log.push('  ("%s" sekmesi açılmadı; DİA meşgul olabilir, yeniden tıklanıyor)' % adi)
            f.delay(3.0)
    acik = [b for b in d.pencere_adlari() if 'EFA1030' not in b]
    raise Dur('"%s" sekmesi %d denemede açılmadı%s' % (adi, deneme_sayisi, (' (DİA\'da açık pencere: %s)' % ', '.join(acik)) if acik else ''))


def _tablo(w, son_ek, sn=10):
    for _ in range(int(sn * 2)):
        t = _bul(w, son_ek, 100)
        if t:
            return t
        f.delay(0.5)
    raise Dur('E-Fatura Hazırlama tablosu okunamadı (%s)' % son_ek)


def _ekrani_yenile(sekme):
    # 01.12.2026: Space ile konan işaret bir sonraki PDF'e taşındı (316.pdf'e 321'in faturası yazıldı). Her faturadan önce
    # E-Fatura Hazırlama kapatılıp yeniden açılır: işaretler (ve Giden Kutusu süzgeci) sıfırlanır.
    if 'E-Fatura Hazırlama' in f.dia_sekmeleri():
        f.sekme_kapat('E-Fatura Hazırlama')
        f.delay(1.0)
    w = _pencere()
    _sekme(w, sekme)
    return w


def _satir_isaretle(tb, fno):
    # Fatura no hücresine TEK tık (çift tık faturayı açar) + Space. Dönüş: True / bulunamadıysa False
    satirlar = f.tablo_satir_elemanlari(tb)
    for s in satirlar:
        h = next((c for c in d.cocuklar(s) if (d.ad(c) or d.deger(c) or '').strip() == fno), None)
        if h:
            p, b = d.konum(h), d.boyut(h)
            f.tikla(p[0] + b[0] // 2, p[1] + b[1] // 2)
            f.delay(0.6)
            f.tus(0x20)   # Space
            f.delay(0.8)
            return True
    return False


def _uyari_bekle(sure=60):
    t0 = time.time()
    while time.time() - t0 < sure:
        u = d.pencere(r'^Uyarı')
        if u:
            return u, f.metni(u) or ''
        f.delay(0.5)
    return None, ''


def _dugme(pw, adi):
    return next((c for c in pw.descendants() if c.element_info.control_type == 'Button'
                 and (c.element_info.name or '').replace('&', '').strip() == adi), None)


def _uyariya_bas(u, adi):
    b = _dugme(u, adi)
    if not b:
        raise Dur('Uyarı penceresinde "%s" düğmesi yok' % adi)
    _tikla_orta(b)
    f.delay(1.0)


def _olustur(w, nolar):
    """Sekme 1'de verilen faturaları işaretleyip E-Fatura Oluştur. Dönüş: taslağa çevrilen fatura nolar."""
    _sekme(w, '1 Gönderilecek Faturalar')
    tb = _tablo(w, 'tab_FaturaOlustur.tbl_Faturalar.lqTableView')
    gorulen = _gorulen(tb)
    secilen = []
    for fno in nolar:
        if fno not in gorulen:
            log.push('  (%s Gönderilecek Faturalar\'da yok: taslağı zaten oluşmuş ya da gönderilmiş olabilir)' % fno)
            continue
        if not _satir_isaretle(tb, fno):
            raise Dur('%s satırı seçilemedi' % fno)
        secilen.append(fno)
    if not secilen:
        return []
    _tikla_orta(_bul(w, 'btn_EFaturaOlustur') or (_ for _ in ()).throw(Dur('"E-Fatura Oluştur" düğmesi bulunamadı')))
    u, m = _uyari_bekle(20)
    if not u:
        raise Dur('"E-Fatura Oluştur"dan sonra DİA soru sormadı')
    sayi = re.search(r'(\d+)\s*kayıt', m)
    if 'imzalanmadan' not in m or not sayi or int(sayi.group(1)) != len(secilen):
        try:
            _uyariya_bas(u, 'Hayır')
        except Exception:
            pass
        raise Dur('DİA beklenmeyen bir şey sordu (seçilen %d fatura): %s — Hayır denildi' % (len(secilen), m[:160]))
    _uyariya_bas(u, 'Evet')
    log.push('  (E-Fatura Oluştur: %d fatura taslağa çevriliyor)' % len(secilen))
    # 03.12.2026: DİA çevirmeyi bitirmeden sekmeye tıklamak boşa gidiyordu; fatura sayısına göre beklenir, DİA meşgulse
    # yanıt verene kadar (en çok 2 dk) beklenir
    f.delay(2.0 + 1.0 * len(secilen))
    if not _dia_bekle(120):
        log.push('  (DİA 2 dakikadır meşgul; Taslaklar sekmesi yine de denenecek)')
    return secilen


def _pdf_menusu(tam=None):
    # tam: menü öğesinin tam adı (Giden Kutusu'nda "P PDF Kaydet"; hemen üstünde "Arşivle" öğeleri var)
    for _ in range(16):
        f.delay(0.4)
        for _b, h in d.pencere_listesi():
            for c in d.hepsi(d.sar(h), lambda c, r: r == 'AXMenuItem'):
                a = (d.ad(c) or '').strip()
                if (a == tam) if tam else ('PDF Kaydet' in a):
                    return c
    return None


def _bir_pdf(w, tb, fno, hedef, diger='bmn_TaslakDiger', menu_adi=None):
    # diger: "Diğer" düğmesinin kimliği (Taslaklar: bmn_TaslakDiger, Giden Kutusu: bmn_Diger, görünür olanı)
    if not _satir_isaretle(tb, fno):
        raise Dur('%s satırı tabloda bulunamadı' % fno)
    try:
        dg = _bul(w, diger, gorunur=diger != 'bmn_TaslakDiger') or (_ for _ in ()).throw(Dur('"Diğer" düğmesi bulunamadı'))
        _tikla_orta(dg)
        oge = _pdf_menusu(menu_adi)
        if not oge:   # Esc basılmaz: kesimin "Esc ile durdur" dinleyicisi kullanıcı basışı sanabilir
            raise Dur('"Diğer" menüsünde "%s" bulunamadı' % (menu_adi or 'PDF Kaydet'))
        p, b = d.konum(oge), d.boyut(oge)
        f.tikla(p[0] + min(40, b[0] // 2), p[1] + b[1] // 2)
        pw = None
        for _ in range(30):
            f.delay(0.5)
            pw = d.pencere(r'^E-Fatura$')
            if pw:
                break
        if not pw:
            raise Dur('PDF kaydetme penceresi açılmadı')
        f.delay(0.8)
        kutu = _bul(pw, 'fileNameEdit') or (_ for _ in ()).throw(Dur('kaydetme penceresinde dosya adı kutusu yok'))
        _tikla_orta(kutu)
        f.delay(0.3)
        f.tus('a', 'ctrl')
        f.yapistir(hedef)
        f.delay(0.5)
        if os.path.normcase(str(d.deger(kutu) or '').strip()) != os.path.normcase(hedef):
            _tikla_orta(_dugme(pw, 'Vazgeç'))
            raise Dur('dosya yolu kaydetme penceresine yazılamadı')
        _tikla_orta(_dugme(pw, 'Kaydet') or (_ for _ in ()).throw(Dur('"Kaydet" düğmesi yok')))
        t0 = time.time()
        while time.time() - t0 < 60:
            f.delay(0.5)
            u = d.pencere(r'^Uyarı')
            if u:
                m = f.metni(u) or ''
                if 'açılsın' in m:
                    _uyariya_bas(u, 'Hayır')
                    break
                raise Dur('PDF kaydederken DİA uyardı: %s' % m[:160])
        for _ in range(20):
            if os.path.exists(hedef) and os.path.getsize(hedef) > 0:
                break
            f.delay(0.5)
        else:
            raise Dur('PDF dosyası oluşmadı: %s' % hedef)
    finally:
        # 01.12.2026: Space ile işareti geri kaldırmak tutmadı (316.pdf'e 321'in faturası yazıldı). Sıradaki PDF'ten önce
        # ekran kapatılıp yeniden açılır (_ekrani_yenile); burada bir şey yapılmaz.
        pass


def _dogrula(n, hedef):
    """Kaydedilen PDF'in içi okunur. İçinde başka fatura olan PDF klasörde kalmaz (yanlışlıkla yüklenmesin): adı değiştirilir.
    Dönüş: (True, yol) | (False, neden)"""
    b = tf.pdf_bilgi(hedef)
    if b.get('faturaNo') != n or len(b.get('faturaNolar') or []) > 1 or len(b.get('vknler') or []) > 1:
        try:
            os.replace(hedef, hedef[:-4] + '.YANLIS-ICERIK-%s.pdf.txt' % (b.get('faturaNo') or 'okunamadi'))
        except OSError:
            pass
        return False, 'kaydedilen PDF\'in içinde fatura no %s çıktı — dosya klasörden çıkarıldı' % (b.get('faturaNo') or 'okunamadı')
    log.push('  PDF: %s → %s' % (n, hedef))
    return True, hedef


def _suzgec_yaz(w, metin):
    # Giden Kutusu'nda "Fatura No" sütununun üstündeki süzgeç hücresine yazar (boş metin: süzgeci siler)
    tb = _tablo(w, GIDEN_TABLO)
    # 09.12.2026: sıralanmış sütunun başlığı "▼Fatura No" olabiliyor; ok yok sayılır
    kol = next((c for c in d.hepsi(tb, lambda c, r: r == 'AXColumn') if re.sub(r'[\s▲▼△▽↑↓]+', ' ', d.ad(c) or '').strip() == 'Fatura No'
                and c.element_info.rectangle.width() > 0), None)
    if not kol:
        raise Dur('Giden Kutusu\'nda "Fatura No" sütunu görünmüyor')
    r = kol.element_info.rectangle
    f.tikla((r.left + r.right) // 2, r.top - 12, kez=2)
    f.delay(0.8)
    f.tus('a', 'ctrl')
    if metin:
        f.yapistir(metin)
    else:
        f.tus('backspace')
    f.delay(0.3)
    f.tus('enter')
    f.delay(1.5)


def _giden_pdf(n, hedef):
    """Giden Kutusu'ndan tek faturanın PDF'i. Dönüş: (True, yol) | (False, neden). Beklenmeyen durumda Dur."""
    w = _ekrani_yenile('3 Giden Kutusu')
    _tablo(w, GIDEN_TABLO)
    _suzgec_yaz(w, n)
    hs = []
    for _ in range(16):
        hs = [h for h in f.tablo_hucreleri(_tablo(w, GIDEN_TABLO)) if any(h)]
        if hs and all(n in h for h in hs):
            break
        f.delay(0.5)
        f.agac_tazele('süzgeç')
    if not hs:
        return False, "DİA'da bulunamadı (Gönderilecek Faturalar, Taslaklar ve Giden Kutusu'nda yok; arşivlendiyse görünmez)"
    if len(hs) != 1 or n not in hs[0]:
        return False, 'Giden Kutusu süzgecinde tek satır kalmadı (%d satır); PDF alınmadı' % len(hs)
    _bir_pdf(w, _tablo(w, GIDEN_TABLO), n, hedef, diger='bmn_Diger', menu_adi='P PDF Kaydet')
    return _dogrula(n, hedef)


# ---------------------------------------------------------------- GİB'e gönderim (18.12.2026)
# Akış: 1'dekiler taslağa çevrilir (_olustur, PDF adımıyla aynı) → 2 E-Fatura Taslakları'nda YALNIZ bu faturalar işaretlenir →
# "E-Fatura Gönder" → DİA'nın sorusunda sayı işaretlenenle aynıysa Evet (değilse Hayır, durulur) → her fatura 3 Giden Kutusu'nda
# aranır; orada görünen "gönderildi" sayılır. 1'de ve 2'de olmayıp Giden Kutusu'nda olan zaten gönderilmiştir. Beklenmeyen her
# pencerede durulur, pencereye dokunulmaz.
GONDER_ADLARI = ('E-Fatura Gönder', 'E-FATURA GÖNDER', 'E-Fatura Gönder (F7)')


def _gonder_dugmesi(w):
    """Taslaklar sekmesindeki "E-Fatura Gönder" düğmesi (adı tam tutmalı; "Tekrar Zarfla ve Gönder" vb. alınmaz)."""
    for c in w.descendants():
        if c.element_info.control_type != 'Button' or c.element_info.rectangle.width() <= 0:
            continue
        ad_ = ' '.join((c.element_info.name or '').replace('&', '').split())
        if ad_.lower() in {x.lower() for x in GONDER_ADLARI}:
            return c
    return None


def _gidende_mi(n):
    w = _ekrani_yenile('3 Giden Kutusu')
    _tablo(w, GIDEN_TABLO)
    _suzgec_yaz(w, n)
    for _ in range(12):
        hs = [h for h in f.tablo_hucreleri(_tablo(w, GIDEN_TABLO)) if any(h)]
        if hs and all(n in h for h in hs):
            return True
        f.delay(0.5)
        f.agac_tazele('süzgeç')
    return False


def gonder(nolar, durmali=lambda: False):
    """STC faturaları GİB'e gönderir. Dönüş: {fatura no: (True, 'gönderildi' | 'zaten gönderilmiş') | (False, neden)}"""
    nolar = [n for n in nolar if re.match(r'^STC\d{13}$', str(n))]
    sonuc, suzgec = {}, False
    if not nolar:
        return sonuc
    log.push("E-Fatura Gönder (GİB): %d fatura (%s)" % (len(nolar), ', '.join(nolar)))
    try:
        w = _pencere()
        secilen = _olustur(w, nolar)
        _sekme(w, '2 E-Fatura Taslakları')
        gorulen, t0 = set(), time.time()
        while time.time() - t0 < 120:
            if durmali():
                raise Dur('durduruldu')
            try:
                gorulen = _gorulen(_tablo(w, TASLAK_TABLO))
            except Dur:
                _sekme(w, '2 E-Fatura Taslakları')
                continue
            if all(n in gorulen for n in secilen):
                break
            f.delay(3)
            f.agac_tazele('taslaklar')
        taslak = [n for n in nolar if n in gorulen]
        for n in nolar:
            if n not in taslak:
                suzgec = True
                sonuc[n] = (True, 'zaten gönderilmiş (Giden Kutusu\'nda)') if _gidende_mi(n) else \
                    (False, "DİA'da Gönderilecek, Taslaklar ve Giden Kutusu'nda bulunamadı")
        if taslak:
            if durmali():
                raise Dur('durduruldu')
            w = _ekrani_yenile('2 E-Fatura Taslakları')   # başka işaret kalmasın
            tb = _tablo(w, TASLAK_TABLO)
            for n in taslak:
                if not _satir_isaretle(tb, n):
                    raise Dur('%s Taslaklar\'da işaretlenemedi; hiçbir fatura gönderilmedi' % n)
            b = _gonder_dugmesi(w)
            if not b:
                raise Dur('"E-Fatura Gönder" düğmesi bulunamadı; hiçbir fatura gönderilmedi')
            log.push('  (E-Fatura Gönder\'e basılıyor: %s)' % ', '.join(taslak))
            _tikla_orta(b)
            u, m = _uyari_bekle(30)
            if not u:   # soru gelmedi: gönderilip gönderilmediğine aşağıda Giden Kutusu'ndan bakılır
                log.push("  (E-Fatura Gönder'den sonra DİA soru sormadı; Giden Kutusu'na bakılacak)")
            else:
                sayilar = [int(x) for x in re.findall(r'(\d+)\s*(?:adet|kayıt|fatura)', m, re.I)]
                if not re.search(r'g[öo]nder', m, re.I) or sayilar != [len(taslak)]:
                    try:
                        _uyariya_bas(u, 'Hayır')
                    except Exception:
                        pass
                    raise Dur('DİA beklenmeyen bir şey sordu (işaretlenen %d fatura): %s — Hayır denildi, gönderilmedi' % (len(taslak), m[:200]))
                log.push('  DİA sordu: %s → Evet' % ' '.join(m.split())[:200])
                _uyariya_bas(u, 'Evet')
            # Gönderimden sonra gelen bilgi pencereleri: yalnız Tamam düğmeli ve hata içermeyenler kapatılır
            t1 = time.time()
            while time.time() - t1 < 180:
                f.delay(1.0)
                _dia_bekle(120)
                u = d.pencere(r'^(Uyarı|Bilgi|Hata\b)')
                if not u:
                    if time.time() - t1 > 8:
                        break
                    continue
                m = ' '.join((f.metni(u) or '').split())
                if re.search(r'hata|başarısız|gönderilemedi|reddedildi|bulunamadı', m, re.I) or not _dugme(u, 'Tamam'):
                    raise Dur('Gönderimden sonra DİA şunu gösterdi (pencere açık bırakıldı): %s' % m[:220])
                log.push('  DİA: %s → Tamam' % m[:200])
                _uyariya_bas(u, 'Tamam')
            for n in taslak:
                suzgec = True
                sonuc[n] = (True, 'gönderildi (Giden Kutusu\'nda görüldü)') if _gidende_mi(n) else \
                    (False, "Gönder'e basıldı ama fatura Giden Kutusu'nda görünmedi; DİA'da bakın")
    except Exception as e:
        neden = str(e) if isinstance(e, ortak.Hata) else '%s: %s' % (type(e).__name__, e)
        log.push('  E-Fatura Gönder adımı durdu: ' + neden)
        for n in nolar:
            sonuc.setdefault(n, (False, neden))
    finally:
        if suzgec and not d.pencere(r'^(E-Fatura|Uyarı|Bilgi|Hata\b)'):
            try:
                w_ = d.pencere(r'EFA1030')
                if w_:
                    _suzgec_yaz(w_, '')
            except Exception as e:
                log.push('  (Giden Kutusu süzgeci silinemedi: %s)' % e)
    for n, (ok_, m_) in sonuc.items():
        log.push('  %s %s: %s' % ('✓' if ok_ else '✗', n, m_))
    return sonuc


def pdf_kaydet(faturalar, durmali=lambda: False, bildir=None):
    """faturalar: [(fatura no, pazaryeri adı 'Trendyol'/'Hepsiburada')]. Dönüş: {fatura no: (True, yol) | (False, neden)}
    bildir(fatura no, None) her fatura başlarken, bildir(fatura no, (ok, yol/neden)) bitince çağrılır (ilerleme için)."""
    def haber(n, x=None):
        if bildir:
            try:
                bildir(n, x)
            except Exception:
                pass
    sonuc = {}
    faturalar = [(n, p) for n, p in faturalar if str(n).startswith('STC') and p in tf.ALT_KLASORLER]
    if not faturalar:
        return sonuc
    tf.klasorleri_hazirla()
    hedefler = {n: os.path.join(tf.KLASOR, p, n + '.pdf') for n, p in faturalar}
    yapilacak = []
    for n, _p in faturalar:
        if os.path.exists(hedefler[n]):
            sonuc[n] = (True, hedefler[n])
            log.push('  (%s PDF\'i klasörde zaten var)' % n)
            haber(n, sonuc[n])
        else:
            yapilacak.append(n)
    if not yapilacak:
        return sonuc
    log.push('E-Fatura PDF: %d fatura (%s)' % (len(yapilacak), ', '.join(yapilacak)))
    giden, suzgec = [], False
    try:
        w = _pencere()
        secilen = _olustur(w, yapilacak)
        _sekme(w, '2 E-Fatura Taslakları')
        tb, t0, gorulen = None, time.time(), set()
        while time.time() - t0 < 120:   # taslağa dönüşme ~1 dk sürebiliyor
            if durmali():
                raise Dur('durduruldu')
            try:
                tb = _tablo(w, TASLAK_TABLO)
            except Dur:
                # 03.12.2026: tablo görünmedi diye adım bırakılmaz; 2 dakika dolana kadar sekme yeniden açılıp bakılır
                tb = None
                log.push('  (Taslaklar tablosu henüz görünmedi; sekme yeniden açılıyor)')
                _sekme(w, '2 E-Fatura Taslakları')
                continue
            gorulen = _gorulen(tb)
            # Bekleme yalnız şimdi taslağa çevrilenler için; 1'de olmayanlar ya zaten taslaktır ya Giden Kutusu'ndadır
            if all(n in gorulen for n in secilen):
                break
            f.delay(3)
            f.agac_tazele('taslaklar')
        if tb is None:
            raise Dur('E-Fatura Hazırlama tablosu okunamadı (Taslaklar, 2 dakika beklendi)')
        taslak = [n for n in yapilacak if n in gorulen]
        giden = [n for n in yapilacak if n not in gorulen and n not in secilen]
        for n in yapilacak:
            if n in secilen and n not in gorulen:
                sonuc[n] = (False, 'Taslaklar\'da görünmedi')
                haber(n, sonuc[n])
        acik_kaldi = False
        for sira_, n in enumerate(taslak):
            if durmali():
                sonuc.setdefault(n, (False, 'durduruldu'))
                continue
            haber(n)
            if sira_ > 0:   # önceki faturanın işareti kalmasın: ekran kapatılıp yeniden açılır
                w = _ekrani_yenile('2 E-Fatura Taslakları')
                tb = _tablo(w, TASLAK_TABLO)
            if n not in _gorulen(tb):
                sonuc[n] = (False, 'Taslaklar\'da görünmedi')
                haber(n, sonuc[n])
                continue
            try:
                _bir_pdf(w, tb, n, hedefler[n])
                sonuc[n] = _dogrula(n, hedefler[n])
                haber(n, sonuc[n])
                if not sonuc[n][0]:
                    acik_kaldi = True
                    break
            except Dur as e:
                sonuc[n] = (False, str(e))
                log.push('  PDF %s: %s' % (n, e))
                haber(n, sonuc[n])
                if d.pencere(r'^E-Fatura$') or d.pencere(r'^Uyarı'):
                    acik_kaldi = True
                    break   # açık kalan pencere var: devam edilmez
        if giden and not acik_kaldi:
            log.push("  (%d fatura Gönderilecek Faturalar'da ve Taslaklar'da yok; Giden Kutusu'nda aranıyor: %s)" % (len(giden), ', '.join(giden)))
            for n in giden:
                if durmali():
                    sonuc.setdefault(n, (False, 'durduruldu'))
                    continue
                haber(n)
                try:
                    suzgec = True
                    sonuc[n] = _giden_pdf(n, hedefler[n])
                    if not sonuc[n][0]:
                        log.push('  PDF %s: %s' % (n, sonuc[n][1]))
                    haber(n, sonuc[n])
                    if not sonuc[n][0] and 'klasörden çıkarıldı' in sonuc[n][1]:
                        break   # PDF'e başka fatura yazıldı: sıradakilere geçilmez
                except Dur as e:
                    sonuc[n] = (False, str(e))
                    log.push('  PDF %s: %s' % (n, e))
                    haber(n, sonuc[n])
                    if d.pencere(r'^E-Fatura$') or d.pencere(r'^Uyarı'):
                        break
        for n in yapilacak:
            if n not in sonuc:
                sonuc[n] = (False, 'durduruldu' if durmali() else 'önceki faturada sorun çıktığı için denenmedi')
    except Exception as e:
        neden = str(e) if isinstance(e, ortak.Hata) else '%s: %s' % (type(e).__name__, e)
        log.push('  E-Fatura PDF adımı durdu: ' + neden)
        for n in yapilacak:
            sonuc.setdefault(n, (False, neden))
    finally:
        if suzgec and not d.pencere(r'^E-Fatura$') and not d.pencere(r'^Uyarı'):
            try:   # Giden Kutusu süzgeci açık kalmasın (kullanıcı ekranı açınca bütün faturaları görsün)
                w_ = d.pencere(r'EFA1030')
                if w_:
                    _suzgec_yaz(w_, '')
            except Exception as e:
                log.push('  (Giden Kutusu süzgeci silinemedi: %s)' % e)
    return sonuc
