# WaweFinance for DİA (Windows): DİA'da fatura kesme adımları.
# kaynak_mac/dia_fatura.js içindeki doldur() / kaydet() ve yardımcılarının birebir aktarımı. Her önlemin nedeni ve tarihi
# Mac kodundaki yorumlarda; burada kısaltıldı. Ekran noktaları noktalar.json'da (ÖLÇÜLMEDİ: kesif.py ile ölçülmeli).
import re
import time

import ortak
from ortak import hata, cari_yok, s, log, buyuk, kurus_oku, tl, olc
from dia_ekran import (delay, pencere, pencere_listesi, ana_pencere, bekle, rol, ad, deger, aciklama, cocuklar, konum, boyut,
                       odakta, odaktaki, odakla, bas, secili, tara, bul, bul_cok, metni, bekle_bul, durum, tablo_hucreleri,
                       tablo_satir_elemanlari, nokta_elemani, nokta_degeri, nokta_hucresi, nokta_degerleri, P, PX, PV, PZ,
                       one, yaz, yapistir, tus, tus_tekrar, tikla, eleman_tikla, agac_tazele, hepsi, kendi_esc, sar,
                       esc_basildi_mi)

SON = {}                       # son faturanın numaraları (pencerede göstermek için)
DURUM = {'kalemlerBasladi': False}
KOD_RE = re.compile(r'^\d{3}\.\d{2}\.\d+$')


def eFatura_sorusu():
    # "E-Fatura sistemine kayıtlı değil" sorusu bazen geç geliyor; modal olduğu için açık kalırsa bütün tuşları yutar.
    # Fatura açılışında (kalemlerden önce) DİA'nın sorduğu tek Evet/Hayır sorusu budur.
    d = pencere(r'^Uyarı')
    if not d:
        return False
    mt = metni(d)
    for _ in range(6):
        if re.search(r'E-Fatura sistemine kayıtlı değil', mt):
            break
        delay(0.25)
        if not pencere(r'^Uyarı'):
            return False
        mt = metni(d)
    evet = bekle_bul(d, 'evetDugmesi', lambda c, r: r == 'AXButton' and 'Evet' in ad(c), 4)
    evet_noktasi = None
    if not re.search(r'E-Fatura sistemine kayıtlı değil', mt):
        # Metin bazen boş geliyor; düğmeler Evet + Hayır ve henüz kalem girilmediyse bu E-Fatura sorusudur
        metin_yok = not re.sub(r'Uyarı!?', '', mt).strip()
        hayir = bul(d, 'hayirDugmesi', lambda c, r: r == 'AXButton' and 'Hayır' in ad(c))
        if metin_yok and not evet and hayir and not DURUM['kalemlerBasladi']:
            hp, hb = konum(hayir), boyut(hayir)
            if hp and hb:
                evet_noktasi = [hp[0] - PV('dugmeAraligi', 7) - hb[0] / 2, hp[1] + hb[1] / 2]   # Evet, Hayır'ın hemen solunda
        if not (metin_yok and (evet or evet_noktasi) and hayir and not DURUM['kalemlerBasladi']):
            hata('Tanınmayan uyarı: ' + mt)
        log.push('  (uyarı metni okunamadı; fatura açılışındaki Evet/Hayır sorusu E-Fatura sorusu sayıldı)')
    if not evet and not evet_noktasi:
        hata('Evet düğmesi yok')
    if evet:
        bas(evet)
    else:
        tikla(*evet_noktasi)
        log.push("  (Evet düğmesi görünmüyordu; Hayır'ın solundaki Evet'e fareyle tıklandı)")
    for _ in range(12):
        if not pencere(r'^Uyarı'):
            break
        delay(0.25)
    if pencere(r'^Uyarı') and evet:   # basış işlemediyse aynı düğmeye fareyle
        eleman_tikla(evet)
        for _ in range(12):
            if not pencere(r'^Uyarı'):
                break
            delay(0.25)
    if pencere(r'^Uyarı'):
        hata('E-Fatura uyarısına Evet denemedi')
    log.push('  E-Fatura uyarısı: Evet')
    delay(0.4)
    return True


# DİA'da oturum açan kullanıcı (sağ üstteki "diadestek@tahircoskunyapi" → "diadestek"); okunamazsa ''
_DIA_KULLANICI = {'v': None}


def dia_kullanici():
    if _DIA_KULLANICI['v'] is None:
        w = pencere(r'^DİA')
        t = ''
        if w:
            for c in tara_hepsi_yazi(w):
                v = str(deger(c) or ad(c)).strip()
                if re.match(r'^[^@\s]+@\S+$', v):
                    t = v
                    break
        _DIA_KULLANICI['v'] = t.split('@')[0].lower() if t else ''
    return _DIA_KULLANICI['v']


def tara_hepsi_yazi(w):
    from dia_ekran import hepsi
    return hepsi(w, lambda c, r: r == 'AXStaticText')


def filtre_satiri_oku():
    # İsim Ünvan dışındaki filtre hücreleri: dolu olanlar ve kaç hücrenin okunabildiği
    dolu, okunan = [], 0
    y = P('unvanFiltre')[1]
    for x in PX('digerFiltreX'):
        t = nokta_hucresi(x, y)
        if t is not None:
            okunan += 1
        if t and t.strip():
            dolu.append(t.strip())
    return {'dolu': dolu, 'okunan': okunan}


def diger_filtreler():
    return filtre_satiri_oku()['dolu']


def dia_sekmeleri():
    # DİA'nın üstteki sekme adları (ör. ["Cari Kart Listesi", "Fatura"])
    w = pencere(r'^DİA')
    if not w:
        return []
    ust = (konum(w) or [0, 0])[1] + PV('sekmeAltSiniri', 90)
    adlar = []

    def kosul(c, r):
        if r == 'AXRadioButton':
            p = konum(c)
            if p and p[1] < ust and ad(c):
                adlar.append(ad(c))
        return False
    tara(w, {'x': kosul})
    return adlar


def sekmeye_gec(adi):
    # DİA'nın üstteki sekmesine tıklar (ör. "Cari Kart Listesi"); yoksa False
    w = pencere(r'^DİA') or pencere(r'SCF\d{4}|SİS\d{4}')
    if not w:
        return False
    ust = (konum(w) or [0, 0])[1] + PV('sekmeAltSiniri', 90)
    sek = next((c for c in hepsi(w, lambda c, r: r == 'AXRadioButton') if ad(c) == adi and (konum(c) or [0, 999])[1] < ust), None)
    if not sek:
        return False
    p, b = konum(sek), boyut(sek)
    tikla(p[0] + min(40, b[0] / 2), p[1] + b[1] / 2)
    delay(1.0)
    return True


def sekme_kapat(adi):
    # Sekmenin sağındaki kapatma işaretine tıklar; kapandıysa True
    w = pencere(r'^DİA')
    if not w:
        return False
    once = dia_sekmeleri().count(adi)
    if not once:
        return True
    sek = next((c for c in hepsi(w, lambda c, r: r == 'AXRadioButton') if ad(c) == adi), None)
    p, b = konum(sek), boyut(sek)
    tikla(p[0] + b[0] - PV('sekmeKapatSagdan', 10), p[1] + b[1] / 2)
    for _ in range(12):
        delay(0.25)
        if dia_sekmeleri().count(adi) < once:
            return True
    return False


def yeni_sekme():
    # Sekme şeridindeki "+" (adsız sekme düğmesi) DİA ana ekranını (SİS2101) yeni sekmede açar (23.11.2026'da denendi)
    if pencere(r'SİS2101'):
        return pencere(r'SİS2101')
    # 03.12.2026: açık kalan zararsız DİA uyarısı ("... fiş numarası kullanıldığından ... verilmiştir") "+" tıklamasını
    # engelliyordu ("DİA ana ekranı yeni sekmede açılmadı"): önce kapatılır. Zararsız olmayan uyarıya dokunulmaz.
    u = pencere(r'^Uyarı')
    if u:
        zararsiz_uyari_kapat(u)
    w = pencere(r'^DİA') or hata('DİA penceresi yok')
    ust = (konum(w) or [0, 0])[1] + PV('sekmeAltSiniri', 90)
    sekmeler = [c for c in hepsi(w, lambda c, r: r == 'AXRadioButton') if (konum(c) or [0, 999])[1] < ust]
    # 01.12.2026: E-Fatura Hazırlama ekranının kendi iç sekmeleri (1/2/3) de bu bölgeye düşüyordu; yalnız en üstteki şerit
    if sekmeler:
        en_ust = min(konum(c)[1] for c in sekmeler)
        sekmeler = [c for c in sekmeler if konum(c)[1] - en_ust < 10]
    adli = [c for c in sekmeler if ad(c)]
    sag = max((konum(c)[0] + boyut(c)[0] for c in adli), default=0)
    arti = next((c for c in sekmeler if not ad(c) and abs(konum(c)[0] - sag) < 12), None)
    if not arti:
        hata('DİA\'da yeni sekme (+) düğmesi bulunamadı')
    p, b = konum(arti), boyut(arti)
    tikla(p[0] + b[0] / 2, p[1] + b[1] / 2)
    for _ in range(24):
        delay(0.25)
        if pencere(r'SİS2101'):
            delay(0.8)
            return pencere(r'SİS2101')
    hata('DİA ana ekranı yeni sekmede açılmadı')


def favoriden_ac(adi, desen):
    # DİA ana ekranındaki Favori Ekranlar listesinden açar (çift tık); açılan pencere
    ana = pencere(r'SİS2101') or yeni_sekme()
    alt = (konum(ana) or [0, 0])[1] + PV('favoriUstSiniri', 400)
    fav = tara(ana, {'x': lambda c, r: str(ad(c) or deger(c)).strip() == adi and (konum(c) or [0, 0])[1] > alt}).get('x')
    if not fav:
        hata('DİA ana ekranındaki Favori Ekranlar\'da "%s" bulunamadı' % adi)
    fp, fs = konum(fav), boyut(fav)
    tikla(fp[0] + 40, fp[1] + fs[1] / 2, 2)
    for _ in range(40):
        w = pencere(desen)
        if w:
            return w
        delay(0.25)
    hata('"%s" açılmadı' % adi)


def cari_listesini_hazirla():
    # Kesimden önce (23.11.2026, kullanıcı isteği: "sayfayı benim açmama gerek kalmasın"): Cari Kart Listesi önde değilse
    # sekmesine geçilir, sekmesi yoksa ana ekrandaki Favori Ekranlar'dan açılır. Açık bir Fatura sekmesi varsa dokunulmaz.
    if pencere(r'SCF1100'):
        return pencere(r'SCF1100')
    if 'Fatura' in dia_sekmeleri():
        hata('DİA\'da açık kalmış bir "Fatura" sekmesi var; önce onu kontrol edip kapatın')
    if 'Cari Kart Listesi' in dia_sekmeleri() and sekmeye_gec('Cari Kart Listesi') and pencere(r'SCF1100'):
        return pencere(r'SCF1100')
    liste = favoriden_ac('Cari Kart Listesi', r'SCF1100')
    liste_hazir_bekle(liste)
    log.push("  (Cari Kart Listesi DİA ana ekranından açıldı)")
    return liste


def stc_son_numara(yil=None):
    return seri_son_numara('STC', yil)


def seri_son_numara(onek='STC', yil=None):
    """E-faturalı (STC) faturalarda F1 numara vermiyor (23.11.2026, kullanıcı): DİA Fatura Listesi'nde Fatura No sütunu "stc"
    ile süzülür, azalan sıralanır, en üstteki numara alınır; sıradaki fatura bunun bir fazlası. Yıl bilgisayarın tarihinden
    (2027'de STC2027…). Dönüş: ('STC2026', 301, 9). O yıla ait STC yoksa ya da liste okunamazsa durur."""
    yil = yil or time.localtime().tm_year
    seri = '%s%d' % (onek, yil)
    if FL.get('kullanildi'):
        # Sipariş kontrolü için kullandığımız sekme kaydırılmış ve Açıklama'ya süzülmüş olabilir: kapatılıp temiz açılır
        s(sekme_kapat, 'Fatura Listesi')
        FL['actik'] = FL['kullanildi'] = False
    acik_once = 'Fatura Listesi' in dia_sekmeleri()
    w = pencere(r'SCF2220')
    if not w:
        if acik_once:
            sekmeye_gec('Fatura Listesi')
            w = pencere(r'SCF2220')
        if not w:
            w = favoriden_ac('Fatura Listesi', r'SCF2220')
    try:
        tb = []
        for _ in range(24):
            tb = sorted(hepsi(w, lambda c, r: r == 'AXTable'), key=lambda t: t.rectangle().height())
            if len(tb) >= 2 and tablo_hucreleri(tb[-1]):
                break
            delay(0.5)
        if len(tb) < 2:
            hata('Fatura Listesi tabloları okunamadı')
        filtre, sonuc = tb[0], tb[-1]
        sr = sonuc.rectangle()
        fn = next((c for c in hepsi(sonuc, lambda c, r: r == 'AXColumn') if kolon_adi(c) == 'Fatura No'), None)
        if not fn:
            hata('Fatura Listesi\'nde "Fatura No" sütunu bulunamadı')
        p, b = konum(fn), boyut(fn)
        x = min(p[0] + b[0] // 2, sr.right - 25)
        if x < p[0] + 5:
            hata('Fatura Listesi\'nde "Fatura No" sütunu ekranda görünmüyor (listeyi sağa kaydırın)')
        satir = tablo_satir_elemanlari(filtre)
        fy = (konum(cocuklar(satir[0])[0]) or [0, 0])[1] + 8 if satir and cocuklar(satir[0]) else (konum(filtre) or [0, 0])[1] + 8

        def nolar():
            return [x_ for h in tablo_hucreleri(sonuc) for x_ in h if re.match(r'^[A-Z]{3}\d{13}$', x_ or '')]
        # 1) süzgeç: Fatura No hücresine "stc"
        for deneme in range(3):
            tikla(x, fy, 2)
            delay(0.8)
            e = odaktaki()
            if e and rol(e) == 'AXTextField' and abs((konum(e) or [0, 0])[0] - p[0]) < 15:
                break
        else:
            hata('Fatura Listesi\'nde Fatura No süzgecine girilemedi')
        tus('a', 'ctrl')
        yapistir(onek.lower())
        delay(0.3)
        tus('enter')
        ns = []
        for _ in range(24):
            delay(0.5)
            ns = nolar()
            if ns and all(n.startswith(onek) for n in ns):
                break
        if not ns or not all(n.startswith(onek) for n in ns):
            hata('Fatura Listesi "%s" ile süzülemedi (görülen: %s)' % (onek.lower(), ', '.join(ns[:3])))
        # 2) sıralama: başlığa tıkla → "Azalan (Z-A)"
        tikla(x, p[1] + b[1] / 2)
        azalan = None
        for _ in range(12):
            delay(0.25)
            for _b, h in pencere_listesi():
                azalan = next((c for c in hepsi(sar(h), lambda c, r: r == 'AXMenuItem') if (ad(c) or '') == 'Azalan (Z-A)'), None)
                if azalan:
                    break
            if azalan:
                break
        if not azalan:
            hata('Fatura No sütununda "Azalan (Z-A)" sıralaması bulunamadı')
        bas(azalan)
        ns = []
        for _ in range(16):
            delay(0.5)
            ns = nolar()
            if ns and ns[0] == max(ns):
                break
        if not ns or ns[0] != max(ns):
            hata('Fatura Listesi azalan sıralanamadı')
        bu_yil = [n for n in ns if n.startswith(seri)]
        if not bu_yil:
            hata('Fatura Listesi\'nde %d yılına ait %s faturası yok (en üstte %s). Yılın ilk %s faturasını DİA\'da elle kesin' % (yil, onek, ns[0], onek))
        en = max(bu_yil)
        log.push('  (Fatura Listesi: son %s faturası %s)' % (onek, en))
        sp = _no_parca(en)
        return sp
    finally:
        if not acik_once:
            # 01.12.2026 (hız): sekme kapatılmaz; hemen ardından ön kontrol aynı sekmeyi kullanır (kapatıp Favori
            # Ekranlar'dan yeniden açmak yavaştı). Kesim sonunda fl_kapat kapatır.
            FL['actik'] = True
        FL['kullanildi'] = True


# ---------- Fatura Listesi: sipariş numarasıyla arama ve kayıt doğrulama (24.11.2026, kullanıcı isteği) ----------
# Keşif (24.11.2026, salt okuma): Fatura Listesi (SCF2220) 1600 px genişlikte yalnız Fatura No'ya kadar görünüyor; Açıklama,
# Genel Toplam (TL), Cari Kodu sağda. Yatay kaydırma çubuğu ağaçta yok, tekerlek işlemiyor; bir satırın hücresine TEK tıklayıp
# sağ ok tuşuna basınca görünüm kayıyor. Sütun başlıklarının (AXColumn) konumu kaymıyor (sanal), süzgeç satırının hücreleri
# kayıyor: sütun adları hücrelere konum farkı eşleştirilerek bulunur. Açıklama süzgeci "içerir" gibi çalışıyor ("LH" →
# SLH, İLHAN). Satır hücreleri süzgeç hücreleriyle aynı sırada.
FL = {'actik': False}


def siparis_no_sade(no):
    # Pazaryeri öneki olmadan sipariş numarası (HB-4180477790 → 4180477790). Fatura Listesi Açıklama süzgeci "içerir"
    # gibi çalıştığı için öneksiz numara hem eski ("Sipariş No: HB-…", "T-…") hem yeni notları bulur (02.12.2026).
    return re.sub(r'^(HB|N11|PZ|KT|T)-', '', str(no or ''))


def aciklama_metni(o):
    # 02.12.2026 kullanıcı kararı: 1. açıklama kutusu "Sipariş No : 4180477790" (öneksiz), 2. kutu pazaryeri adı.
    # Fatura Listesi yalnız 1. kutuyu gösteriyor; kesilmiş mi / doğrulama kontrolleri buna bakar, bu yüzden numara 1. kutuda.
    return 'Sipariş No : %s' % siparis_no_sade(o['siparisNo'])


def pazaryeri_metni(o):
    no = str(o.get('siparisNo') or '')
    return 'HEPSİBURADA' if no.startswith('HB-') else 'N11' if no.startswith('N11-') else 'PAZARAMA' if no.startswith('PZ-') else 'KOÇTAŞ' if no.startswith('KT-') else 'TRENDYOL'


_ACIKLAMA = {}


def aciklama_yaz(fat, metin, alan='txt_Aciklama1'):
    # Fatura ekranının altındaki Açıklama satırı (txt_Aciklama1 / txt_Aciklama2); yazılıp geri okunur
    # 09.12.2026 (hız): kutu her okumada bütün fatura ekranı taranarak aranıyordu (açıklama adımı ~5,6 sn). Bir taramada
    # iki açıklama kutusu da bulunup hatırlanır (_ACIKLAMA); konumu okunamazsa (ekran yenilendi) yeniden aranır.
    def kutu(tazele=False):
        c = _ACIKLAMA.get(alan)
        if not tazele and c is not None and konum(c):
            return c
        _ACIKLAMA.clear()
        for c in hepsi(pencere(r'SCF2201') or fat, lambda c, r: r == 'AXTextField'):
            k = str(getattr(c.element_info, 'automation_id', '') or '')
            for a in ('txt_Aciklama1', 'txt_Aciklama2'):
                if k.endswith(a):
                    _ACIKLAMA.setdefault(a, c)
        return _ACIKLAMA.get(alan)
    uyari = ''

    def tutar_mi(v):
        # 30.11.2026: DİA bu alana yazılanı BÜYÜK HARFE çeviriyor ("Sipariş No" → "SİPARİŞ NO"); harf büyüklüğü önemsiz
        return buyuk(str(v or '')) == buyuk(metin)
    for deneme in range(3):
        k = kutu() or hata('Fatura ekranında Açıklama alanı (%s) bulunamadı' % alan)
        if tutar_mi(deger(k)):
            break
        p, b = konum(k), boyut(k)
        tikla(p[0] + min(40, b[0] / 2), p[1] + b[1] / 2)
        delay(0.4)
        u = pencere(r'^Uyarı')
        if u:   # tıklama bir uyarı açtıysa (ör. kalem satırı eksik) yazılmaz: metni hataya eklenir
            uyari = metni(u) or 'Uyarı'
            if zararsiz_uyari_kapat(u) is None:
                hata('Fatura Açıklama alanına tıklanınca DİA uyardı: %s' % uyari)
            continue
        if not odakta(k):
            odakla(k)
            delay(0.3)
        tus('a', 'ctrl')
        (yapistir if deneme < 2 else yaz)(metin)
        delay(0.5)
        if tutar_mi(deger(kutu())):
            break
        agac_tazele('Açıklama alanı')
        if tutar_mi(deger(kutu(True))):
            break
        try:   # tanı (30.11.2026): yazı nereye gitti
            od = odaktaki()
            log.push('  (Açıklama okunamadı: alanda %r; imleç %s %r)' % (
                deger(kutu()), str(getattr(od.element_info, 'automation_id', '') or '').split('.')[-1] if od else '-', deger(od) if od else ''))
        except Exception:
            pass
    else:
        hata('Fatura Açıklama alanına "%s" yazılamadı%s' % (metin, (' (DİA: %s)' % uyari) if uyari else ''))
    log.push('  Açıklama%s: %s' % ('' if alan.endswith('1') else ' 2', metin))


def fl_ac(temizle=True):
    # Fatura Listesi sekmesi: varsa geçilir, yoksa Favori Ekranlar'dan açılır (kesim sonunda fl_kapat ile kapanır).
    # temizle=False (02.12.2026, toplu ön kontrolde 2. siparişten sonra): süzgeçler zaten temiz, yalnız Açıklama'ya yazılıyor
    w = pencere(r'SCF2220')
    if not w and 'Fatura Listesi' in dia_sekmeleri():
        sekmeye_gec('Fatura Listesi')
        w = pencere(r'SCF2220')
    if not w:
        w = favoriden_ac('Fatura Listesi', r'SCF2220')
        FL['actik'] = True
    FL['kullanildi'] = True
    for _ in range(24):
        tb = _fl_tablolar(w)
        if len(tb) >= 2:
            if temizle:
                _fl_suzgecleri_temizle(w)
            return w
        delay(0.5)
    hata('Fatura Listesi tabloları okunamadı')


def _fl_suzgecleri_temizle(w):
    # Süzgeç satırının solundaki kırmızı çöp kutusu bütün süzgeçleri siler. 24.11.2026: kullanıcının açık bıraktığı sekmede
    # Cari/Firma süzgecinde "Mehmet Yalçı" vardı; sipariş aramasıyla birleşip var olan fatura "yok" okundu. Her kullanımda
    # temizlenir ve süzgeç hücrelerinin boş olduğu görülür; görülmezse durur (yanlış "fatura yok" kararı verilmesin).
    for deneme in range(3):
        filtre = _fl_tablolar(w)[0]   # yalnız süzgeç tablosu gerekiyor (harita okumak yavaş)
        r = filtre.rectangle()
        tikla(r.left + 10, (r.top + r.bottom) // 2)
        delay(1.0)
        for i in range(10):
            if i in (3, 7):
                agac_tazele('Fatura Listesi süzgeçleri')
            fs = tablo_satir_elemanlari(_fl_tablolar(w)[0])
            dolu = [str(ad(c) or deger(c) or '').strip() for c in (cocuklar(fs[0]) if fs else [])]
            dolu = [x for x in dolu if x]
            if fs and not dolu:
                delay(0.8)
                return
            delay(0.3)
    hata('Fatura Listesi süzgeçleri temizlenemedi (%s)' % ', '.join(dolu[:3]))


def fl_kapat():
    if FL['actik']:
        FL['actik'] = False
        s(sekme_kapat, 'Fatura Listesi')


def cari_listesine_don():
    if pencere(r'SCF1100'):
        return
    sekmeye_gec('Cari Kart Listesi')
    for _ in range(16):
        if pencere(r'SCF1100'):
            return
        delay(0.25)
    hata('Cari Kart Listesi\'ne dönülemedi')


def _fl_tablolar(w):
    try:
        return sorted(hepsi(w, lambda c, r: r == 'AXTable'), key=lambda t: t.rectangle().height())
    except Exception:
        return []


def _fl_harita(w):
    # (süzgeç tablosu, sonuç tablosu, [sütun adı her görünür hücre için], [süzgeç hücresi x], süzgeç y)
    tb = _fl_tablolar(w)
    if len(tb) < 2:
        hata('Fatura Listesi tabloları okunamadı')
    filtre, sonuc = tb[0], tb[-1]
    fs = tablo_satir_elemanlari(filtre)
    hucre = cocuklar(fs[0]) if fs else []
    fx = [konum(c)[0] for c in hucre if konum(c)]
    if not fx:
        hata('Fatura Listesi süzgeç satırı okunamadı')
    fy = konum(hucre[0])[1] + 8
    for yenile in (False, True):
        kol = _fl_kolonlar(sonuc, yenile)
        for k in range(len(kol)):
            kay = kol[k][1] - fx[0]
            if k + len(fx) <= len(kol) and all(abs(kol[k + i][1] - kay - fx[i]) <= 3 for i in range(len(fx))):
                return filtre, sonuc, [kol[k + i][0] for i in range(len(fx))], fx, fy
    hata('Fatura Listesi sütunları eşleştirilemedi')


def kolon_adi(c):
    """Sütun başlığının adı, sıralama oku olmadan. 09.12.2026 (kullanıcı: "fatura no sütunu bulunamadı"): STC numarası
    okunurken Fatura No azalan sıralanınca DİA başlığı "▼Fatura No" gösteriyor; aynı oturumdaki sonraki kurumsal kesimde
    "Fatura No" bulunamıyordu."""
    return re.sub(r'^[\s▲▼△▽↑↓]+|[\s▲▼△▽↑↓]+$', '', str(ad(c) or ''))


def _fl_kolonlar(sonuc, yenile=False):
    # Sütun adları ve (kaymayan, sanal) konumları. ~200 sütunu okumak 3 sn sürüyor (30.11.2026 ölçümü) ve kesim boyunca
    # değişmiyor: bir kez okunup saklanır; eşleşmezse (kullanıcı sütunları değiştirdiyse) yeniden okunur.
    if yenile or not FL.get('kolon'):
        FL['kolon'] = sorted(((kolon_adi(c), konum(c)[0]) for c in hepsi(sonuc, lambda c, r: r == 'AXColumn')
                              if kolon_adi(c) and konum(c) and boyut(c) and boyut(c)[0] > 0), key=lambda x: x[1])
        if not FL['kolon']:
            hata('Fatura Listesi sütunları okunamadı')
    return FL['kolon']


def _fl_sutunlari_goster(w, gerekli):
    """Gerekli sütunların hepsi görünene kadar kaydırır. 30.11.2026: önceden her turda son hücreden 5 sütun sağa gidiliyordu;
    aranan sütunlar aşılıp liste hep daha sağa kayıyor, her turda ekran bilgisi baştan okunuyordu (kesim çok uzadı).
    Şimdi sütun sırasından kaç adım gerektiği hesaplanır: en sağdaki gerekli sütuna tek seferde gidilir (sola gerekiyorsa
    önce Home). Görünüm, odaklanan sütun sağ kenara gelecek kadar kayar; soldaki gerekli sütunlar görünür kalır."""
    sirali = None
    for adim in range(4):
        h = _fl_harita(w)
        gorunen = h[2]
        if all(g in gorunen for g in gerekli):
            return h
        satirlar = tablo_satir_elemanlari(h[1])
        hucre = cocuklar(satirlar[0]) if satirlar else []
        if not hucre:
            hata('Fatura Listesi\'nde kaydırmak için satır yok (%s görünmüyor)' % ', '.join(gerekli))
        if sirali is None:
            sirali = [a for a, _x in _fl_kolonlar(h[1])]
        sira = {}
        for i, a in enumerate(sirali):
            sira.setdefault(a, i)
        if any(g not in sira for g in gerekli):
            hata('Fatura Listesi\'nde sütun yok: %s' % ', '.join(g for g in gerekli if g not in sira))
        hedef_sol, hedef_sag = min(sira[g] for g in gerekli), max(sira[g] for g in gerekli)
        ilk, son = sira.get(gorunen[0], 0), sira.get(gorunen[-1], 0)
        if hedef_sol < ilk:
            c = hucre[0]
            p, b = konum(c), boyut(c)
            tikla(p[0] + min(10, b[0] / 2), p[1] + b[1] / 2)   # TEK tık: yalnız seçer (çift tık faturayı açar)
            tus('home')
        else:
            c = hucre[min(len(hucre), len(gorunen)) - 1]
            p, b = konum(c), boyut(c)
            tikla(p[0] + min(10, b[0] / 2), p[1] + b[1] / 2)
            for _ in range(max(1, hedef_sag - son)):
                tus(0x27)   # sağ ok
        delay(0.5)
        agac_tazele('Fatura Listesi kaydırıldı')
    hata('Fatura Listesi\'nde %s sütunu görünür yapılamadı' % ', '.join(gerekli))


def _fl_suz(w, sutun, metin):
    filtre, sonuc, adlar, fx, fy = _fl_harita(w)
    i = adlar.index(sutun)
    x = fx[i] + 20
    for deneme in range(3):
        tikla(x, fy, 2)
        delay(0.8)
        e = odaktaki()
        if e and rol(e) == 'AXTextField' and abs((konum(e) or [0, 0])[0] - fx[i]) < 25:
            break
    else:
        hata('Fatura Listesi\'nde %s süzgecine girilemedi' % sutun)
    tus('a', 'ctrl')
    if metin:
        yapistir(metin)
    else:
        tus('backspace')
    delay(0.3)
    tus('enter')
    delay(0.5)
    # Süzgeç hücresinde yazanı geri oku (yanlış hücreye yazıldıysa boş sonuç "fatura yok" sanılmasın)
    v = ''
    h = (filtre, sonuc, adlar, fx, fy)   # sütun haritası her turda baştan okunmaz (30.11.2026, hız); tazelenince yeniden
    for deneme in range(12):
        if deneme in (4, 8):
            agac_tazele('Fatura Listesi süzgeci')   # 24.11.2026: hücredeki yazı ağaçta geç görünüyordu
            h = _fl_harita(w)
        j = h[2].index(sutun) if sutun in h[2] else -1
        fs = tablo_satir_elemanlari(h[0])
        hc = cocuklar(fs[0]) if fs else []
        v = str((ad(hc[j]) or deger(hc[j]) or '') if 0 <= j < len(hc) else '').strip()
        if v.lower() == str(metin or '').strip().lower():
            return
        delay(0.3)
    hata('Fatura Listesi %s süzgecinde "%s" görülmedi ("%s" var)' % (sutun, metin, v))


def _fl_satirlar(w, sutun, metin):
    # Süzgeç sonucu: [{sütun adı: değer}] (metin içeren satırlar). Liste boşsa []. Süzgeç tutmadıysa (eski satırlar) hata.
    t0, tazelendi = time.time(), False
    filtre, sonuc, adlar, fx, fy = _fl_harita(w)   # 30.11.2026 (hız): harita yalnız başta ve tazelemeden sonra okunur
    while True:
        satir = [dict(zip(adlar, h)) for h in tablo_hucreleri(sonuc) if any(h)]
        # Boş sonuç ancak ekran bilgisi TAZELENDİKTEN sonra (en az 4 sn) kabul edilir (24.11.2026: liste geç yenilenince
        # var olan fatura "yok" okunmuştu — kesimden önceki kontrolde bu ikinci faturaya yol açardı)
        if not satir and time.time() - t0 > 4 and tazelendi:
            return []
        if not satir and time.time() - t0 > 1.5 and not tazelendi:
            tazelendi = True
            agac_tazele('Fatura Listesi süzgeç sonucu (boş)')
            filtre, sonuc, adlar, fx, fy = _fl_harita(w)
            continue
        if satir and all(metin in str(x.get(sutun) or '') for x in satir):
            return satir
        if time.time() - t0 > 4 and not tazelendi:
            tazelendi = True
            agac_tazele('Fatura Listesi süzgeç sonucu')
            filtre, sonuc, adlar, fx, fy = _fl_harita(w)
            continue
        if time.time() - t0 > 9:
            hata('Fatura Listesi %s süzgeci "%s" uygulanamadı (listede başka satırlar duruyor)' % (sutun, metin))
        delay(0.4)


def siparis_faturalari(o, don=True, temizle=True):
    """Fatura Listesi'nde Açıklama süzgeciyle bu siparişin numarası aranır. Dönüş: bulunan satırlar ([{sütun: değer}]).
    Bitince Cari Kart Listesi'ne dönülür. temizle=False: süzgeçler silinmez (toplu ön kontrolde 2. siparişten sonra)."""
    # 02.12.2026: öneksiz numarayla aranır (yeni not "Sipariş No : 4180477790", eski "Sipariş No: HB-4180477790" ikisini de bulur)
    no = siparis_no_sade(o.get('siparisNo'))
    if not no:
        return []
    try:
        w = fl_ac(temizle)
        _fl_sutunlari_goster(w, ['Açıklama', 'Genel Toplam (TL)', 'Fatura No', 'Fiş No', 'Cari Kodu'])
        _fl_suz(w, 'Açıklama', no)
        return _fl_satirlar(w, 'Açıklama', no)
    finally:
        if don:
            cari_listesine_don()


class _ListeBos(ortak.Hata):
    # Kayıttan hemen sonra Fatura Listesi'nde bu siparişin faturası hiç görünmedi (DİA listeyi geç yeniliyor olabilir)
    pass


def kayit_dogrula(o, son):
    """Kaydettikten sonra (24.11.2026, kullanıcı isteği): Fatura Listesi'nde Açıklama'da sipariş numarası geçen fatura okunur;
    fiş no, fatura no (seri), genel toplam, cari kodu ve ünvan beklenenle karşılaştırılır. Durum çubuğundan okunamayan fiş
    no listeden tamamlanır; DİA numarayı ekrandakinden farklı kaydettiyse kayıt DİA'nınkiyle düzeltilir. Dönüş: sorunlar
    listesi (boşsa her şey tuttu). son (fatura.SON) güncellenir.

    04.12.2026 (kullanıcı onayı "Evet, kesim bitince"): DİA yavaşken okuma bir kez daha denenir. Suat YILDIRMAZ
    ETC2026000003043 doğru kesildiği halde Açıklama süzgeci 9 sn içinde uygulanmadığı için KONTROL EDİLECEK olmuştu.
    Yalnız okuma hata verdiyse ya da liste bu siparişin faturasını hiç göstermediyse denenir; okunan bir uyuşmazlık
    (tutar, fiş, cari, 2 fatura...) yeniden denenmez, eskisi gibi hemen KONTROL EDİLECEK. İkinci deneme son'un ilk
    denemeden önceki haliyle başlar (ilk denemenin düzeltmeleri bir sorunu gizlemesin). İkinci de olmazsa eskisi gibi."""
    once = dict(son)
    try:
        return _kayit_dogrula_bir(o, son)
    except Exception as e:
        if (isinstance(e, ortak.Hata) and e.durdur) or s(esc_basildi_mi):
            raise
        neden = str(e) if isinstance(e, ortak.Hata) else '%s: %s' % (type(e).__name__, e)
    log.push('  (kayıt doğrulama ilk denemede olmadı: %s — DİA yavaş olabilir; 3 sn sonra bir kez daha okunacak)' % neden)
    ilk = dict(son)
    delay(3)
    agac_tazele('kayıt doğrulama, 2. deneme')
    son.clear()
    son.update(once)
    try:
        sorun = _kayit_dogrula_bir(o, son)
    except _ListeBos as e:
        s(cari_listesine_don)
        return [str(e)]
    except Exception:
        # İkinci deneme de okuyamadı: ilk denemenin DİA'dan okuduğu numara düzeltmeleri kayıtta kalsın
        for a in ('faturaNo', 'faturaNoEkran', 'fis'):
            if ilk.get(a) and ilk.get(a) != once.get(a) and son.get(a) == once.get(a):
                son[a] = ilk[a]
        raise
    log.push('  (kayıt doğrulama 2. denemede okundu)')
    return sorun


def _kayit_dogrula_bir(o, son):
    sorun = []
    satir = siparis_faturalari(o, don=False)
    if not satir:
        raise _ListeBos('Fatura Listesi\'nde açıklamasında %s geçen 0 fatura var (1 olmalı)' % o['siparisNo'])
    if len(satir) != 1:
        cari_listesine_don()
        return ['Fatura Listesi\'nde açıklamasında %s geçen %d fatura var (1 olmalı)' % (o['siparisNo'], len(satir))]
    x = satir[0]
    fno, fis = str(x.get('Fatura No') or '').strip(), str(x.get('Fiş No') or '').strip()
    gt, kod = kurus_oku(x.get('Genel Toplam (TL)')), str(x.get('Cari Kodu') or '').strip()
    beklenen_no = str(son.get('faturaNo') or '')
    if fno != beklenen_no:
        sorun.append('fatura no DİA\'da %s, ekranda %s idi' % (fno or '(boş)', beklenen_no or '(boş)'))
        if fno:
            son['faturaNoEkran'] = beklenen_no
            son['faturaNo'] = fno
    seri = 'STC' if ((o.get('kurumsalBilgi') or {}).get('eFatura')) else 'ETC'
    if fno[:3] != seri:
        sorun.append('seri %s, beklenen %s' % (fno[:3] or '(boş)', seri))
    if not son.get('fis'):
        if fis:
            son['fis'] = fis
            log.push('  (fiş no Fatura Listesi\'nden: %s)' % fis)
        else:
            sorun.append('fiş no okunamadı')
    elif fis and fis != son['fis']:
        sorun.append('fiş no DİA\'da %s, durum çubuğunda %s' % (fis, son['fis']))
    bk = ortak.beklenen_toplam_k(o)
    if bk is not None and (gt is None or abs(gt - bk) > 1):
        sorun.append('genel toplam %s, beklenen %s' % (x.get('Genel Toplam (TL)') or '(okunamadı)', tl(bk)))
    if son.get('cariKodu') and kod != son['cariKodu']:
        sorun.append('cari kodu %s, beklenen %s' % (kod or '(boş)', son['cariKodu']))
    # 02.12.2026 (hız): cari kodu beklenenle tutuyorsa ünvan turu yapılmaz. Bu tur listeyi baştan süzüp sola kaydırıyordu
    # (~12–18 sn) ve ünvan 7 doğrulamanın 5'inde zaten okunamıyordu; cari kodu kartı tek başına belirliyor.
    if son.get('cariKodu') and kod == son['cariKodu']:
        cari_listesine_don()
        log.push('  Kayıt doğrulama (Fatura Listesi): %s · fiş %s · %s · %s%s' % (
            fno, fis or '-', x.get('Genel Toplam (TL)') or '-', kod or '-', (' — SORUN: ' + '; '.join(sorun)) if sorun else ' — tuttu'))
        return sorun
    # Ünvan: Fatura Listesi'nin solundaki Cari/Firma sütunu (Home ile)
    try:
        w = fl_ac()
        _fl_sutunlari_goster(w, ['Cari/Firma', 'Fatura No'])
        # 01.12.2026 (AST Bilgi): fl_ac süzgeçleri temizliyor; Fatura No süzgecine yazılmadan bütün liste okunuyor ve
        # "süzgeç uygulanamadı" deniyordu (fatura doğru kesildiği halde KONTROL EDİLECEK). Önce süzülür.
        if fno:
            _fl_suz(w, 'Fatura No', fno)
        sol = _fl_satirlar(w, 'Fatura No', fno) if fno else []
        unvan = str((sol[0] if sol else {}).get('Cari/Firma') or '').strip()
        if fno and not unvan:   # 30.11.2026: sola dönünce satır bir kez eski haliyle okundu; tazeleyip yeniden
            agac_tazele('Fatura Listesi ünvan')
            sol = _fl_satirlar(w, 'Fatura No', fno)
            unvan = str((sol[0] if sol else {}).get('Cari/Firma') or '').strip()
        # 01.12.2026 (HAYATİ ÇELİK STC2026000000324): fatura doğru kesildiği halde Cari/Firma hücresi boş okundu ve
        # KONTROL EDİLECEK dendi. Cari kodu beklenenle tutuyorsa okunamayan ünvan sorun sayılmaz (yalnız not);
        # ünvan okunup FARKLI çıkarsa ya da cari kodu da tutmuyorsa eskisi gibi sorun.
        kod_tuttu = bool(son.get('cariKodu')) and kod == son['cariKodu']
        if not unvan and kod_tuttu:
            log.push('  (ünvan Fatura Listesi\'nden okunamadı; cari kodu %s tuttuğu için sorun sayılmadı)' % kod)
        elif son.get('unvan') and buyuk(unvan) != buyuk(son['unvan']):
            sorun.append('ünvan "%s", beklenen "%s"' % (unvan or '(okunamadı)', son['unvan']))
        elif not unvan:
            sorun.append('ünvan okunamadı')
    finally:
        cari_listesine_don()
    log.push('  Kayıt doğrulama (Fatura Listesi): %s · fiş %s · %s · %s%s' % (
        fno, fis or '-', x.get('Genel Toplam (TL)') or '-', kod or '-', (' — SORUN: ' + '; '.join(sorun)) if sorun else ' — tuttu'))
    return sorun


def liste_hazir_bekle(liste):
    # Liste yeni açılınca filtre tablosu hücrelerinin konumları bir süre 0,0 geliyor: yerleşmesini bekle
    for _ in range(20):
        ok = []

        def kosul(c, r):
            if r == 'AXTable' and (boyut(c) or [0, 0])[1] < 40:
                satir = tablo_satir_elemanlari(c)
                h = cocuklar(satir[0]) if satir else []
                px = konum(h[0]) if h else None
                ok.append(bool(px and px[0] > 0))
            return False
        tara(liste, {'x': kosul})
        if any(ok):
            break
        delay(0.3)
    delay(0.5)


def listeyi_yeniden_ac():
    # Sonuç tablosu ağaçtan tamamen düştüyse: sekmeyi kapatıp DİA ana ekranındaki Favori Ekranlar'dan yeniden aç
    w = pencere(r'^DİA') or hata('DİA penceresi yok')
    sekmeler = dia_sekmeleri()
    if 'Fatura' in sekmeler:
        hata("DİA'da açık bir Fatura sekmesi var; Cari Kart Listesi yeniden açılmadı. Fatura sekmesini kontrol edip kapatın")
    liste_once = sekmeler.count('Cari Kart Listesi')
    sek = tara(w, {'x': lambda c, r: r == 'AXRadioButton' and ad(c) == 'Cari Kart Listesi'}).get('x')
    if sek:
        p, b = konum(sek), boyut(sek)
        if not p or not b:
            hata('Cari Kart Listesi sekmesinin yeri okunamadı')
        tikla(p[0] + b[0] - PV('sekmeKapatSagdan', 10), p[1] + b[1] / 2)   # sekmenin sağındaki kapatma işareti
        liste_sonra = liste_once
        for _ in range(8):
            if liste_sonra < liste_once:
                break
            delay(0.3)
            liste_sonra = dia_sekmeleri().count('Cari Kart Listesi')
        if liste_sonra >= liste_once:
            hata('Cari Kart Listesi sekmesi kapatılamadı')
        kalan = pencere(r'SCF1100') if liste_sonra > 0 else None
        if kalan:
            liste_hazir_bekle(kalan)
            log.push('  (Cari Kart Listesi okunamıyordu; sekmesi kapatıldı, açık olan diğer liste sekmesi kullanılıyor)')
            return kalan
    ana = None
    for _ in range(12):
        ana = pencere(r'SİS2101')
        if ana:
            break
        delay(0.25)
    if not ana:
        hata("DİA ana ekranı gelmedi; Cari Kart Listesi'ni elle açın")
    alt = (konum(ana) or [0, 0])[1] + PV('favoriUstSiniri', 400)
    fav = tara(ana, {'x': lambda c, r: str(ad(c) or deger(c)).strip() == 'Cari Kart Listesi' and (konum(c) or [0, 0])[1] > alt}).get('x')
    if not fav:
        hata('DİA ana ekranındaki Favori Ekranlar\'da "Cari Kart Listesi" bulunamadı; elle açın')
    fp, fs = konum(fav), boyut(fav)
    tikla(fp[0] + 40, fp[1] + fs[1] / 2, 2)
    liste = None
    for _ in range(24):
        liste = pencere(r'SCF1100')
        if liste:
            break
        delay(0.25)
    if not liste:
        hata('Cari Kart Listesi yeniden açılmadı')
    liste_hazir_bekle(liste)
    log.push("  (Cari Kart Listesi DİA'da okunamıyordu; sekme kapatılıp yeniden açıldı)")
    return liste


def fatura_ekranini_kapat():
    # Fatura ekranını KAYDETMEDEN kapatır (Vazgeç → "Değişiklik kaydedilmedi" → Tamam). Yalnız Fatura No alınmadan önce.
    fat = pencere(r'SCF2201')
    if not fat:
        return
    v = tara(fat, {'v': lambda c, r: r == 'AXButton' and 'Vazgeç' in ad(c)}).get('v')
    if v:
        bas(v)
    else:
        one()
        tus('f3')   # Vazgeç kısayolu
    d = None
    for _ in range(16):
        d = pencere(r'Değişiklik kaydedilmedi')
        if d:
            break
        delay(0.25)
    if d:
        t = tara(d, {'t': lambda c, r: r == 'AXButton' and ad(c).strip() == 'Tamam'}).get('t')
        if t:
            bas(t)
        else:
            one()
            tus('enter')
    for _ in range(16):
        if not pencere(r'SCF2201'):
            break
        delay(0.25)
    if pencere(r'SCF2201'):
        hata("Fatura ekranı kapatılamadı; DİA'da Vazgeç'e elle basın")
    delay(0.6)


def g_toplam_oku(fat):
    # Fatura ekranındaki "G. Toplam" değeri: etiketin sağındaki ilk alan; önce ekran noktasından, olmazsa aynı satırdaki alandan
    et = bul(fat, 'gToplamEtiket', lambda c, r: r == 'AXStaticText' and re.match(r'^G\.\s*Toplam$', str(ad(c) or deger(c)).strip(), re.I))
    if not et:
        return ''
    p, b = konum(et), boyut(et)
    if not p or not b:
        return ''
    for dx in range(25, 86, 20):
        v = str(nokta_degeri(p[0] + b[0] + dx, p[1] + b[1] / 2)).strip()
        # 1.000 TL üstünde DİA binlik ayırıcı olarak boşluk yazıyor ("3 447,50")
        if re.match(r'^-?\d[\d.\s  ]*,\d{2}$', v):
            return v
    aday, ax = None, 1e9

    def kosul(c, r):
        nonlocal aday, ax
        if r == 'AXTextField':
            q = konum(c)
            if q and abs(q[1] - p[1]) < 8 and p[0] < q[0] < ax:
                ax, aday = q[0], c
        return False
    tara(fat, {'x': kosul})
    return str(deger(aday)).strip() if aday else ''


FILTRE_COP_DENENDI = True


def liste_yuklenmesini_bekle():
    for _ in range(24):
        delay(0.25)
        h = nokta_hucresi(*P('ilkCariSatiri'))
        if h and h.strip():
            break
    delay(1)


def filtreleri_temizle(agac_kontrol=None):
    # Filtre satırının solundaki kırmızı çöp kutusu tüm filtreleri temizler
    if not FILTRE_COP_DENENDI:
        return False
    tikla(*P('filtreTemizle'))
    for _ in range(16):
        delay(0.25)
        un = nokta_hucresi(*P('unvanFiltre'))
        fs = filtre_satiri_oku()
        if un is None and not fs['okunan']:
            continue
        if not fs['dolu'] and not (un or '').strip():
            log.push('  (filtreler çöp kutusuyla temizlendi)')
            liste_yuklenmesini_bekle()
            return True
    agacta = (s(agac_kontrol) or '') if agac_kontrol else ''
    if agacta:
        return False
    log.push('  (filtreler çöp kutusuyla temizlendi; ekrandan doğrulanamadı)')
    liste_yuklenmesini_bekle()
    return True


# Seçilen carinin kodu ve listedeki ünvanı (kayıttan sonra Fatura Listesi'yle karşılaştırılır, 24.11.2026)
SECIM = {}
# Kuru deneme (24.11.2026): doldur() kurumsal tür kararını verince Fatura No'ya geçmeden durur (numara alınmaz, kaydedilmez)
KURU = [False]
KURU_SONUC = {}
# Cari Kart Listesi'nde Vergi Numarası / TC Kimlik No süzgecine yazıldı mı (sonraki siparişten önce temizlenir)
VKN_FILTRE = [False]


def satir_unvani(h):
    # Cari Kart Listesi satırında ünvan, cari kodundan hemen sonraki hücre (sütunlar: Tür, Cari Kodu, Ünvan, ...)
    h = [str(x or '').strip() for x in (h or [])]
    i = next((j for j, x in enumerate(h) if KOD_RE.match(x)), -1)
    return h[i + 1] if 0 <= i < len(h) - 1 and not KOD_RE.match(h[i + 1]) else ''


def vkn_ile_sec(o, tablolar, cari_filtresi):
    """Kurumsal sipariş (24.11.2026, kullanıcı kuralı): cari önce Vergi Numarası (10 hane) ya da TC Kimlik No (11 hane; sonra
    Vergi Numarası da) süzgeciyle aranır. Numarası tam tutan kart(lar)dan en yüksek kodlu seçilir (süzgeç açık kalır, satır
    seçili). Bulunamazsa süzgeç temizlenir, None döner: isim/e-posta aramasına geçilir. Dönüş: (kod, sıra, hücreler)."""
    from dia_ekran import hepsi
    kb = o.get('kurumsalBilgi') or {}
    no = re.sub(r'\D', '', str(kb.get('vkn') or ''))
    if len(no) not in (10, 11) or not tablolar or not tablolar[0]:
        return None
    sutunlar = ['Vergi Numarası'] if len(no) == 10 else ['TC Kimlik No', 'Vergi Numarası']
    ilk_satir, satir_yuk = P('ilkCariSatiri'), PZ('satirYuksekligi')

    def kodu(h):
        return next((x for x in h if KOD_RE.match(str(x or '').strip())), '')
    for sutun in sutunlar:
        x = None
        for c in hepsi(tablolar[0], lambda c, r: r == 'AXColumn'):
            if (ad(c) or '').strip() == sutun:
                p, b = konum(c), boyut(c)
                if p and b and b[0] > 20:   # aynı adlı gizli (genişliği 0) sütun da var
                    x = p[0] + min(b[0] // 2, 40)
                    break
        r = tablolar[0].rectangle()
        if not x or x > r.right - 10:
            log.push('  (Cari Kart Listesi\'nde "%s" sütunu görünmüyor; bu sütunla aranamadı)' % sutun)
            continue
        if not filtreleri_temizle(cari_filtresi):
            log.push('  (VKN/TC ile aramak için filtreler temizlenemedi)')
            return None
        VKN_FILTRE[0] = True
        tikla(x, P('unvanFiltre')[1], kez=2)
        delay(0.8)
        yapistir(no)
        delay(0.3)
        tus('enter')
        hs, t0 = [], time.time()
        while time.time() - t0 < 6:
            delay(0.4)
            hs = tablo_hucreleri(tablolar[0])
            if any(no in [str(v or '').strip() for v in h] for h in hs):
                delay(0.4)
                hs = tablo_hucreleri(tablolar[0])
                break
        adaylar = [i for i, h in enumerate(hs) if no in [str(v or '').strip() for v in h] and kodu(h)]
        if adaylar:
            adaylar.sort(key=lambda i: [-int(p_) for p_ in kodu(hs[i]).split('.')])
            sira = adaylar[0]
            tikla(ilk_satir[0], ilk_satir[1] + sira * satir_yuk)
            delay(0.5)
            log.push('  Cari: %s (%s %s ile bulundu%s)' % (kodu(hs[sira]), sutun, no,
                                                          ', %d karttan en yüksek kodlu' % len(adaylar) if len(adaylar) > 1 else ''))
            return kodu(hs[sira]), sira, hs
        log.push('  (%s %s ile cari bulunamadı)' % (sutun, no))
    if VKN_FILTRE[0]:
        if filtreleri_temizle(cari_filtresi):
            VKN_FILTRE[0] = False
    return None


def _satir_hucreleri(tablo):
    # Tablonun ilk satırının hücreleri: [(ad, konum)]
    satir = tablo_satir_elemanlari(tablo) if tablo else []
    if not satir:
        return []
    return [(ad(h) or deger(h) or '', konum(h)) for h in cocuklar(satir[0])]


KALEM_TABLO = {}


# Bu kesimde e-postayla arandığı halde kart çıkmayan e-postalar (tekrar denemelerde yeniden aranmaz). Kesim başında ve
# o e-postaya yeni cari açılınca silinir (uygulama.pyw).
EPOSTA_YOK = set()

# "Her zaman yeni cari aç" (18.11.2026, kullanıcı kararı): "Cari yoksa aç" modu açıkken, sipariş e-postasıyla eşleşen cari
# yoksa isimle var olan ESKİ cariye KESİLMEZ (başka pazaryerinden açılmış olabilir → yanlış e-posta/hesap). Onun yerine
# cari yok sayılır, yeni cari açılır; açılan cari sonra e-postayla bulunur. uygulama.pyw kesim başında cari_ac'a göre ayarlar.
YENI_CARI_MODU = [False]

# Fatura numarası sıra kontrolü (19.11.2026, kullanıcı isteği: e-Arşiv numaralarında boşluk/geri gitme olmasın).
# 'son': bu kesimde en son KAYDEDİLEN faturanın (seri, numara, hane) bilgisi; kesim başında uygulama.pyw sıfırlar.
# stc / etc: DİA Fatura Listesi'ndeki son numara (seri, numara, hane); kesim başında okunur, her kayıtta güncellenir
NUMARA = {'son': None, 'stc': None, 'etc': None}


def _no_parca(no):
    # "ETC2026000002954" → ('ETC2026', 2954, 9)
    m = re.match(r'^([A-Z]{3}\d{4})(\d+)$', str(no or '').strip())
    return (m.group(1), int(m.group(2)), len(m.group(2))) if m else (None, None, 0)


def _no_yaz(seri, n, hane):
    return '%s%s' % (seri, str(n).zfill(hane))


def numara_kaydedildi(no):
    seri, n, hane = _no_parca(no)
    if seri:
        NUMARA['son'] = (seri, n, hane)
        if seri[:3] in ('STC', 'ETC'):
            NUMARA[seri[:3].lower()] = (seri, n, hane)


def numara_sirasi_kontrol(no):
    """Kaydetmeden önce: DİA'nın verdiği numara sırayı bozuyorsa kesim durur (hiçbir şey kaydedilmemişken).
    Aynı kesimde: bir önceki kaydedilenin tam 1 fazlası olmalı. Kesimin ilk faturasında: kayıtlardaki en büyük
    numaradan küçük olamaz; büyükse (aradan numara atlanmışsa) durulmaz, not düşülür (DİA'da elle kesilmiş olabilir)."""
    seri, n, hane = _no_parca(no)
    if not seri:
        return
    son = NUMARA.get('son')
    if son and son[0] == seri:
        beklenen = son[1] + 1
        if n != beklenen:
            raise ortak.Hata('Fatura numarası sırası bozuk: bu kesimde son kaydedilen %s, DİA şimdi %s verdi (beklenen %s). '
                             'Fatura kaydedilmedi; DİA\'da fatura numaralarını kontrol edin' % (
                                 _no_yaz(seri, son[1], son[2]), no, _no_yaz(seri, beklenen, hane)), durdur=True)
        return
    # Kesimde bu serinin ilk faturası. 23.11.2026: DİA'nın kendi Fatura Listesi esas alınır (kesim başında okunur).
    # Bizim kayıtlarımız yanlış olabiliyor: DİA silinen faturaların boşalan numarasını sonraki kayda verebiliyor
    # (Mustafa Şen/Murat Er: ekranda 2955/2956, DİA'da boşluklara kaydedildi) → kayıtlara göre "geri gidiyor" yanlış alarmdı.
    # Yalnız STC'de: ETC listesinde başka bir sıra da var (ETC2026000009458), listenin en büyüğü bizim sıramız değil
    liste = NUMARA.get('stc') if seri.startswith('STC') else None
    if liste and liste[0] == seri:
        beklenen = liste[1] + 1
        if n < beklenen:
            raise ortak.Hata('Fatura numarası geriye gidiyor: DİA Fatura Listesi\'ndeki son %s faturası %s, DİA şimdi %s verdi. '
                             'Fatura kaydedilmedi; DİA\'da son faturaları kontrol edin' % (seri[:3], _no_yaz(seri, liste[1], liste[2]), no), durdur=True)
        if n > beklenen:
            log.push('  (not: Fatura Listesi\'ndeki son numara %s, DİA %s verdi; arada %d numara var — başka kullanıcı kesmiş olabilir)' % (
                _no_yaz(seri, liste[1], liste[2]), no, n - beklenen))
        return
    # Liste okunamadıysa kayıtlarımıza göre yalnız not düşülür (durdurmaz: kayıtlar DİA'dan farklı olabiliyor)
    kayitli = [p[1] for p in (_no_parca(x.get('faturaNo')) for x in ortak.kesilenler().values()) if p[0] == seri]
    if not kayitli:
        return
    en_buyuk = max(kayitli)
    if n <= en_buyuk:
        log.push('  (not: kayıtlardaki en büyük numara %s, DİA %s verdi; DİA Fatura Listesi\'nden kontrol edin)' % (_no_yaz(seri, en_buyuk, hane), no))
    if n > en_buyuk + 1:
        log.push('  (not: kayıtlardaki son numara %s, DİA %s verdi; aradaki %d numara bu programla kesilmemiş — '
                 'DİA\'da elle kesilmiş olabilir)' % (_no_yaz(seri, en_buyuk, hane), no, n - en_buyuk - 1))


def kalem_satirlari(fat):
    # Fatura ekranındaki kalem tablosunun satır metinleri (Kodu hücresinin bulunduğu tablo); okunamazsa [].
    # Tablo fatura başına bir kez aranır (tüm pencereyi her ürünte taramak DİA'ya çok sorgu demek).
    try:
        kx, ky = P('kalemKodu')
        t = KALEM_TABLO.get('t') if KALEM_TABLO.get('fat') is fat else None
        if t is None:
            for c in hepsi(fat, lambda c, r: r == 'AXTable'):
                r = c.rectangle()
                if r.left <= kx <= r.right and r.top <= ky <= r.bottom:
                    t = c
                    break
            KALEM_TABLO.clear()
            KALEM_TABLO.update(fat=fat, t=t)
        if t is not None:
            return tablo_hucreleri(t)
    except Exception:
        KALEM_TABLO.clear()
    return []


def kalem_hucresi(fat, j, desen, yedek_dx):
    # Kalem tablosunda j. satırın, başlığı desene uyan sütununun ortası (x, y). Başlık okunamazsa Kodu hücresinden
    # ölçülmüş uzaklık (30.10.2026 ölçümü: Kodu 91–171, Miktar 171–241, Ana Birim Fiyatı 241–311).
    kx, ky = P('kalemKodu')
    x = None
    try:
        kalem_satirlari(fat)
        t = KALEM_TABLO.get('t')
        for c in (cocuklar(t) if t is not None else []):
            for h in [c] + cocuklar(c):
                if re.search(desen, ad(h) or ''):
                    p, b = konum(h), boyut(h)
                    if p and b and b[0] > 20:
                        x = p[0] + b[0] // 2
                        break
            if x:
                break
    except Exception:
        x = None
    return (x or kx + yedek_dx), ky + j * PZ('satirYuksekligi')


def hucreyi_bosalt():
    # Kalem hücresinin düzenleyicisinde Ctrl+A tümünü seçmiyor; "0,000" dururken yazılan "1" reddediliyordu
    # (Windows, 30.10.2026). Sona gidip silmek çalışıyor.
    tus('end')
    # 02.12.2026 (hız): 15 Backspace tek tek 0,2 sn beklemeyle 3 sn sürüyordu (ürün başı 2 hücre = 6,4 sn); şimdi ~0,7 sn.
    # Hücrede eski yazı kalırsa sonraki "hücrede … yazıyor, yeniden yazılıyor" denetimi yakalar.
    tus_tekrar('backspace', 15)


def alanda(e, alan):
    p = konum(e) if e else None
    return bool(p) and bool(alan) and alan[0] <= p[0] <= alan[2] and alan[1] <= p[1] <= alan[3]


def kodu_hucresine_gec(fat, x, y):
    # Fatura ekranı açıldıktan kısa süre sonra DİA imleci kendiliğinden alttaki İndirim & Masraflar tablosuna taşıyor;
    # o anda yapılan tıklama da imleci oraya bırakıyor ve kod İndirim satırının Tür kutusuna yazılıyordu (12.11.2026,
    # shaimaa mosa). Tıkladıktan sonra imleç kalem tablosunda mı bakılır, değilse beklenip yeniden tıklanır.
    alan = kalem_alani(fat)
    for deneme in range(5):
        tikla(x, y)
        delay(0.6)
        e = odaktaki()
        if not alan or alanda(e, alan):
            return
        log.push('  (imleç ürün satırına gelmedi: %s "%s"; yeniden tıklanıyor)' % (rol(e) if e else '-', (ad(e) or deger(e) or '') if e else ''))
        delay(0.5 + 0.4 * deneme)
    hata('İmleç ürün kodu hücresine getirilemedi; kod yazılmadı')


def stok_yaz(kod, fat=None, x=None, y=None):
    # Kodu hücresinde ilk tuş düzenleyiciyi açıyor; hemen ardından gelen harf yutulabiliyor ("YKV20151" → "YV20151",
    # Windows 30.10.2026). İlk harften sonra bekle, kalanı yapıştır; Tab'dan önce düzenleyicideki kodu oku; tutmazsa sil, yeniden yaz.
    # fat/x/y verilirse: ilk harften sonra düzenleyici kalem tablosunda açılmadıysa (imleç İndirim tablosuna kaçtıysa)
    # Esc ile çıkılır, Kodu hücresine yeniden tıklanıp baştan yazılır.
    alan = kalem_alani(fat) if fat is not None else None
    for deneme in range(3):
        yaz(kod[:1])
        delay(0.6)
        e = odaktaki()
        if not alan or not e or alanda(e, alan):
            break
        log.push('  (kodun ilk harfi ürün satırı dışında bir alana gitti: "%s"; geri alınıp yeniden yazılıyor)' % (deger(e) or ad(e) or ''))
        kendi_esc()   # tus('esc') kullanıcının Esc'si sayılıp kesimi durduruyordu
        delay(0.6)
        kodu_hucresine_gec(fat, x, y)
    else:
        hata('%s kodu ürün satırına yazılamadı (imleç başka alana gidiyor)' % kod)
    yapistir(kod[1:])
    for _ in range(2):
        delay(0.3)
        e = odaktaki()
        v = str(deger(e) if e else '').strip()
        if not e or rol(e) != 'AXTextField' or v.upper() == kod.upper():
            return   # okunamıyorsa eski davranış: DİA'nın "bulunamadı" uyarısı yine yakalar
        log.push('  (Kodu hücresinde "%s" yazıyor, "%s" yeniden yazılıyor)' % (v, kod))
        hucreyi_bosalt()
        yaz(kod)
    v = str(deger(odaktaki()) or '').strip()
    if v.upper() != kod.upper():
        hata('Kodu hücresine "%s" yazılamadı (hücrede "%s")' % (kod, v))


def kalem_alani(fat):
    # Kalem tablosunun ekrandaki dikdörtgeni (sol, üst, sağ, alt) ya da None
    try:
        kalem_satirlari(fat)
        t = KALEM_TABLO.get('t')
        r = t.rectangle() if t is not None else None
        return (r.left, r.top, r.right, r.bottom) if r else None
    except Exception:
        return None


def sayi_yaz(metin, kurtar=None, alan=None):
    # Miktar/fiyat hücresi: rakam yutulabiliyor ("299,87" → "299,7" → 299,70; Windows 30.10.2026).
    # Hücreyi boşalt, yaz, Tab'dan önce düzenleyicideki sayıyı oku; tutmazsa yeniden yaz.
    # Binlik ayırıcı boşluk olarak gelebiliyor: "1 381,97000" (Windows 03.11.2026) → tüm boşluk türleri ve noktalar atılır
    def sayi(v):
        try:
            return round(float(re.sub(r'[\s  .]', '', str(v)).replace(',', '.')), 4)
        except ValueError:
            return None

    def oku():
        e = odaktaki()
        if not e or rol(e) != 'AXTextField':
            return None
        return str(deger(e) or '').strip()

    hedef = sayi(metin)
    if alan:
        # İmleç kalem tablosunun içindeki bir sayı düzenleyicisinde olmalı. 12.11.2026 (Cavlazoğlu): Tab imleci alttaki
        # İndirim & Masraflar tablosunun Değer hücresine götürdü; orası da sayı hücresi olduğu için miktar "1" oraya yazıldı.
        def dogru_yerde():
            e = odaktaki()
            if not e or rol(e) != 'AXTextField':
                return False
            p = konum(e)
            v_ = str(deger(e) or '').strip()
            return bool(p) and alan[0] <= p[0] <= alan[2] and alan[1] <= p[1] <= alan[3] and (v_ == '' or sayi(v_) is not None)

        def odak_tarifi():
            e = odaktaki()
            return '%s "%s"' % (rol(e), str(deger(e) or ad(e) or '')) if e else 'hiçbir alan'
        for _ in range(6):
            if dogru_yerde():
                break
            delay(0.3)
        else:
            if not kurtar:
                hata('İmleç ürün satırında değil (odakta %s); "%s" yazılmadı' % (odak_tarifi(), metin))
            for deneme in range(3):
                log.push('  (imleç ürün satırında değil: %s; %s için hücreye çift tıklanıyor)' % (odak_tarifi(), metin))
                kurtar()
                delay(0.8 + 0.4 * deneme)
                if dogru_yerde():
                    break
            else:
                hata('İmleç ürün satırındaki hücreye getirilemedi (odakta %s); "%s" yazılmadı' % (odak_tarifi(), metin))
    # Odak sayı hücresinde değilse ("İndirim" gibi bir yazı okunuyorsa) biraz bekle; hâlâ öyleyse yanlış yere yazmadan dur
    v = oku()
    for _ in range(6):
        if v is None or v == '' or sayi(v) is not None:
            break
        delay(0.3)
        v = oku()
    if v and sayi(v) is None and kurtar:
        # Tab bazen kalem tablosundan çıkıp alttaki İndirim & Masraflar tablosuna gidiyor (09.11.2026, Muhammed Eren İşler):
        # hiçbir şey yazmadan doğru hücreye çift tıklanır; açılan düzenleyicide sayı görülmezse yine durulur
        log.push('  (imleç "%s" alanına kaçtı, %s için hücreye tıklanıyor)' % (v, metin))
        kurtar()
        delay(0.8)
        v = oku()
        if v is None or v == '' or sayi(v) is None:
            hata('Odak sayı hücresine getirilemedi (odaktaki alanda "%s" var); "%s" yazılmadı' % (v, metin))
    if v and sayi(v) is None:
        hata('Odak sayı hücresinde değil (odaktaki alanda "%s" var); "%s" yazılmadı' % (v, metin))
    for i in range(3):
        hucreyi_bosalt()
        yaz(metin)   # sayı düzenleyicisi Ctrl+V'yi kabul etmiyor (denendi 30.10.2026); sayılar kısa, harf harf yazılır
        delay(0.3)
        v = oku()
        if v is None:
            return   # okunamıyorsa eski davranış: G. Toplam kontrolü yine yakalar
        if sayi(v) == hedef:
            return
        log.push('  (hücrede "%s" yazıyor, "%s" yeniden yazılıyor)' % (v, metin))
    hata('Hücreye "%s" yazılamadı (hücrede "%s")' % (metin, v))


def doldur(o):
    DURUM['kalemlerBasladi'] = False
    o['isim'] = re.sub(r'\s+', ' ', str(o.get('isim') or '')).strip()   # çift boşluklu isimler tek boşlukla aranır
    # Sipariş kesim sırasında STC'ye dönmüş olabilir (yeni cari açılırken DİA "e-fatura kayıtlı" dedi, 23.11.2026) ve kesim
    # başında STC numarası okunmamış olabilir: faturayı açmadan önce Fatura Listesi'nden okunur, Cari Kart Listesi'ne dönülür
    if (o.get('kurumsalBilgi') or {}).get('eFatura') and not NUMARA.get('stc'):
        NUMARA['stc'] = stc_son_numara()
        cari_listesini_hazirla()
    # 1) Cari Kart Listesi'nde Ünvan filtresiyle ara
    kalan_uyari = pencere(r'^Uyarı')
    if kalan_uyari and zararsiz_uyari_kapat(kalan_uyari) is None:
        hata("DİA'da açık bir uyarı var: " + metni(kalan_uyari))
    liste = pencere(r'SCF1100') or hata('Cari Kart Listesi (SCF1100) açık değil')
    liste_yenilendi = [False]
    liste_ref = [liste]

    def tablolari_bul():
        # [sonuç tablosu, filtre satırı tablosu]; boya göre ayırt edilir (sırası değişebiliyor)
        tb = []
        grup = bul(liste_ref[0], 'listeGrubu', lambda c, r: r == 'AXGroup' and ad(c) == 'Cari Kart Listesi')
        if grup:
            tb = [c for c in cocuklar(grup) if rol(c) == 'AXTable']
        if len(tb) < 2:
            from dia_ekran import hepsi
            tb = hepsi(liste_ref[0], lambda c, r: r == 'AXTable')
        if len(tb) < 2:
            b0 = (boyut(tb[0]) or [0, 0])[1] if tb else 0
            return [tb[0], None] if b0 > 100 else []
        boy = [(boyut(c) or [0, 0])[1] for c in tb]
        sonuc = max(range(len(tb)), key=lambda i: boy[i])
        filtre = min(range(len(tb)), key=lambda i: boy[i])
        return tb if sonuc == filtre else [tb[sonuc], tb[filtre]]

    tablolar, tablo_son, taze_tablo = [], time.time() + 3, False
    while True:
        tablolar = tablolari_bul()
        if len(tablolar) >= 2 and tablolar[1]:
            break
        if len(tablolar) >= 2 and time.time() > tablo_son - 1.5:
            break
        if time.time() < tablo_son:
            delay(0.4)
            continue
        if not taze_tablo:
            taze_tablo = True
            agac_tazele('cari listesi tabloları')
            tablo_son = time.time() + 2
            continue
        if liste_yenilendi[0]:
            break
        liste_yenilendi[0] = True
        liste_ref[0] = listeyi_yeniden_ac()
        tablo_son = time.time() + 3
    if not tablolar:
        hata("Cari Kart Listesi'nin sonuç tablosu okunamadı (DİA ekranı tazelendiği halde). DİA'da Cari Kart Listesi açık ve önde mi, kontrol edin")
    if not tablolar[1]:
        log.push('  (filtre satırı DİA\'da okunamadı; cari yalnızca sonuç tablosundan doğrulandı)')

    cari_x = PX('cariFiltreX')

    def cari_filtresi():   # Cari sütununun filtre hücresindeki metin (yoksa '')
        for a, k in _satir_hucreleri(tablolar[1]):
            if k and cari_x[0] <= k[0] <= cari_x[1] and str(a or '').strip():
                return str(a).strip()
        return ''
    # "Cari" sütununun filtre hücresi doluysa arama sonuç vermez (hücre KONUMUNA göre bulunur)
    cf = cari_filtresi() if tablolar[1] else ''
    if cf and not filtreleri_temizle(cari_filtresi):
        hata('Cari sütununun filtresinde "%s" yazıyor, önce silinmeli' % cf)
    kalan_filtre = diger_filtreler()
    if kalan_filtre and not filtreleri_temizle(cari_filtresi):
        hata('Cari Kart Listesi filtresinde "%s" yazıyor, önce silinmeli' % '", "'.join(kalan_filtre))
    if VKN_FILTRE[0]:   # önceki siparişte Vergi Numarası / TC süzgecine yazıldı: o sütun diger_filtreler'de olmayabilir
        if not filtreleri_temizle(cari_filtresi):
            hata('Cari Kart Listesi\'ndeki Vergi Numarası / TC süzgeci temizlenemedi')
        VKN_FILTRE[0] = False

    unvan_deneme = [0]

    def unvana_yaz():
        # Çift tık düzenleyiciyi doğrudan İsim Ünvan hücresinde açar ve eski yazıyı seçili getirir (yerine yazılır)
        delay(0.5)
        tikla(*P('unvanFiltre'), kez=2)
        delay(0.8)
        (yapistir if unvan_deneme[0] < 2 else yaz)(o['isim'])   # önce yapıştır; iki kez tutmazsa harf harf
        unvan_deneme[0] += 1
        delay(0.3)
        tus('enter')

    def unvan_duzenleyicisi():
        e = nokta_elemani(*P('unvanFiltre'))
        if not e or rol(e) != 'AXTextField':
            return None
        return deger(e) or ''

    hedef = buyuk(o['isim'])
    ep = str(o.get('eposta') or '').lower().strip()
    ilk_satir, satir_yuk = P('ilkCariSatiri'), PZ('satirYuksekligi')

    def isimle_sec():
        # İsim Ünvan filtresiyle arama, e-posta / isim / isim+şehir eşleştirmesi (24.11.2026'ya kadar tek yol buydu)
        nonlocal tablolar
        hedef = buyuk(o['isim'])
        # 04.12.2026 (kullanıcı: "direk e-postadan aratsa olur, eğer yoksa yeni cari"): "Cari yoksa aç" açıkken kart yalnız
        # e-postayla seçildiği için (isimle eşleşen eski cariye kesilmez) İsim Ünvan araması yapılmaz, doğrudan E-Posta
        # sütununda aranır. E-postayla ARANAMAZSA (filtre temizlenemedi, sütun bulunamadı) bu sipariş eskisi gibi isimle
        # aranır (epostaOnceOlmadi). Yeni cari açıldıktan sonraki arama (cariEklendi) eskisi gibi isimle.
        # Yalnız Hepsiburada (04.12.2026 gerçek DİA'da denendi: HB e-postasıyla kart 9 sn'de bulundu; Trendyol'un "+"lı
        # e-postasıyla var olan kart BULUNAMADI → Trendyol ve N11 eskisi gibi önce isimle)
        eposta_once = bool(YENI_CARI_MODU[0] and str(o.get('eposta') or '').strip() and not o.get('cariEklendi')
                           and not o.get('epostaOnceOlmadi') and str(o.get('siparisNo') or '').startswith('HB-')
                           and '+' not in str(o.get('eposta') or ''))
        if not eposta_once:
            unvana_yaz()
        unvan_x = PX('unvanFiltreX')

        def filtre_oku():
            m = ''
            for a, k in _satir_hucreleri(tablolar[1]):
                if k and abs(k[0] - unvan_x) < 6:
                    m = str(a or '')
            return m
        unvan_filtre_metni = ''
        for _ in range(0 if eposta_once else 6):
            unvan_filtre_metni = filtre_oku() if tablolar[1] else ''
            if buyuk(unvan_filtre_metni) == hedef:
                break
            delay(0.25)

        def ekrandaki_filtre():
            # sorun: 'diger' başka filtre hücresinde yazı var, 'satir' isimde satır sonu, 'baska' başka metin, 'bos' boş görünüyor
            u, c = None, ''
            for _ in range(12):
                u = nokta_hucresi(*P('unvanFiltre'))
                c = ', '.join(diger_filtreler())
                if c or (u is not None and buyuk(u) == hedef and not re.search(r'[\r\n]', u)):
                    break
                delay(0.25)
            ed = unvan_duzenleyicisi()
            sorun = ''
            if c:
                sorun = 'diger'
            elif (ed is not None and re.search(r'[\r\n]', ed)) or (u and re.search(r'[\r\n]', u)):
                sorun = 'satir'
            elif u and u.strip() and buyuk(u) != hedef:
                sorun = 'baska'
            elif u is not None and not u.strip():
                sorun = 'bos'
            return {'unvan': u, 'cari': c, 'sorun': sorun}
        ef, bos_tekrar = ({'unvan': '', 'cari': '', 'sorun': ''} if eposta_once else ekrandaki_filtre()), 0
        for _ in range(3):
            if not ef['sorun']:
                break
            if ef['sorun'] == 'bos' and bos_tekrar >= 1:
                break
            log.push('  (filtre: %s — İsim Ünvan %r%s; %syeniden yazılıyor)' % (
                ef['sorun'], ef['unvan'], ', diğer filtreler %r' % ef['cari'] if ef['cari'] else '', 'temizlenip ' if ef['sorun'] == 'diger' else ''))
            if ef['sorun'] == 'diger' and not filtreleri_temizle(cari_filtresi):
                hata('Filtreler temizlenemedi (diğer filtreler %r)' % ef['cari'])
            if ef['sorun'] == 'bos':
                bos_tekrar += 1
            unvana_yaz()
            ef = ekrandaki_filtre()
        if ef['sorun'] in ('diger', 'satir', 'baska'):
            hata('İsim Ünvan filtresine "%s" doğru yazılamadı (filtrede %r%s)' % (o['isim'], ef['unvan'], ', diğer filtrelerde "%s"' % ef['cari'] if ef['cari'] else ''))
        if ef['sorun'] == 'bos':
            log.push('  (İsim Ünvan ekranda boş görünüyor; arama sonucuna bakılacak)')
        if ef['unvan'] is None:
            log.push('  (filtre ekrandan okunamadı)')
        unvan_filtre_metni = ''   # karar ekrandan verildi

        # Arama sonucu gelene kadar yokla (DİA bazen 4 sn'den geç getiriyor; en çok ~12 sn)
        def hucre_oku():
            return tablo_hucreleri(tablolar[0]) if tablolar and tablolar[0] else []
        ep = str(o.get('eposta') or '').lower().strip()

        def eposta_satirlari(hs):
            r = []
            if ep and len(hs) < 50:
                for i, h in enumerate(hs):
                    if any(str(x).lower().strip() == ep for x in h):
                        r.append(i)
            return r

        def eslesen_var(hs):
            return bool(hs) and len(hs) < 50 and (len(eposta_satirlari(hs)) > 0 or any(any(buyuk(x) == hedef for x in h) for h in hs))

        def aramanin_sonucu(hs, aranan):
            # Liste bu aramanın sonucunu mu gösteriyor? Her satırda aranan metin geçiyorsa evet (eski listeden kalma satırlar sayılmaz)
            return bool(hs) and len(hs) < 50 and all(any(aranan in buyuk(x) for x in h) for h in hs if any(h))

        def sonuc_bekle(tamam_mi, aranan, bos_sn):
            # 16.11.2026 (hız): eşleşen çıkınca ya da liste bu aramanın satırlarını gösterip 3 okumadır değişmiyorsa hemen biter;
            # liste boşsa en çok bos_sn bekler (önce hep 12 sn bekleniyordu). Eski listeden kalma satırlarda beklemeye devam eder.
            # Tablonun tamamını okumak ~0,3 sn; önce yalnız ilk satırın hücresine bakılır (çok hızlı), boşsa tam okuma atlanır
            hs, once, ayni, t0, tam = [], None, 0, time.time(), 0.0
            while True:
                ilk = nokta_hucresi(*P('ilkCariSatiri'))
                if not (ilk or '').strip() and time.time() - t0 <= bos_sn and time.time() - tam < 1.0:
                    delay(0.2)
                    continue
                tam = time.time()
                hs = hucre_oku()
                if tamam_mi(hs):
                    return hs
                imza = repr(hs)
                ayni = ayni + 1 if (imza == once and aramanin_sonucu(hs, aranan)) else 0
                once = imza
                if ayni >= 3 or time.time() - t0 > (12 if hs else bos_sn):
                    return hs
                delay(0.25)
        if eposta_once:
            hucreler = []   # isimle aranmadı; aşağıda doğrudan e-postayla aranır
        else:
            hucreler = sonuc_bekle(eslesen_var, hedef, 4)
            delay(0.4)   # liste son halini alsın (aynı isimli ikinci kart geç gelebilir)
            son = hucre_oku()
            if eslesen_var(son) or not eslesen_var(hucreler):
                hucreler = son
            if not eslesen_var(hucreler) and not aramanin_sonucu(hucreler, hedef):
                agac_tazele('cari arama sonucu')
                for _ in range(8):
                    if eslesen_var(hucreler):
                        break
                    delay(0.25)
                    hucreler = hucre_oku()
            if not eslesen_var(hucreler) and not liste_yenilendi[0] and not tablolari_bul():
                liste_yenilendi[0] = True
                liste_ref[0] = listeyi_yeniden_ac()
                tablolar = tablolari_bul()
                if not tablolar:
                    hata('Cari Kart Listesi yeniden açıldığı halde sonuç tablosu okunamadı')
                unvana_yaz()
                hucreler = []
                for _ in range(48):
                    if eslesen_var(hucreler):
                        break
                    delay(0.25)
                    hucreler = hucre_oku()
                delay(0.4)
                son2 = hucre_oku()
                if eslesen_var(son2) or not eslesen_var(hucreler):
                    hucreler = son2
        ilk_satir, satir_yuk = P('ilkCariSatiri'), PZ('satirYuksekligi')

        def satira_tikla(i):
            tikla(ilk_satir[0], ilk_satir[1] + i * satir_yuk)
            delay(0.5)
        # DİA bazı satırların hücrelerini satır seçilene kadar boş gösteriyor: içi boş/kodsuz satırlara tıklayıp yeniden oku
        acma_gerek = not eposta_satirlari(hucreler) if ep else not eslesen_var(hucreler)
        if acma_gerek and hucreler and len(hucreler) < 50:
            for bs in range(len(hucreler)):
                if any(hucreler[bs]) and any(KOD_RE.match(x) for x in hucreler[bs]):
                    continue
                satira_tikla(bs)
                hucreler = hucre_oku()
                if bs >= len(hucreler):
                    break
            if (eposta_satirlari(hucreler) if ep else eslesen_var(hucreler)):
                log.push("  (cari satırı DİA'da gizliydi, seçilerek okundu)")

        # İsimle eşleşen kart çıkmadıysa E-Posta sütununun filtresiyle ara. Önceden e-posta yalnız isim aramasının sonuçları
        # içinde aranıyordu; fatura adresindeki ad karttakinden farklıysa (12.11.2026: Trendyol'da fatura adı "Ferda Ümür",
        # DİA kartı "ÖZLEM CAM ÜMÜR", e-posta aynı) kart hiç bulunamıyordu.
        def eposta_ile_ara(ilk=False):
            if ep in EPOSTA_YOK:   # bu kesimde bu e-postayla zaten arandı ve kart çıkmadı (tekrar denemelerde atlanır, hız)
                log.push('  (e-posta bu kesimde zaten arandı, kart yoktu)')
                return None
            if not filtreleri_temizle(cari_filtresi):
                log.push('  (e-postayla aramak için filtreler temizlenemedi)')
                return None
            x = None
            try:
                for c in cocuklar(tablolar[0]):
                    for h in [c] + cocuklar(c):
                        if re.match(r'^E-?Posta$', (ad(h) or '').strip(), re.I):
                            p, b = konum(h), boyut(h)
                            if p and b and b[0] > 20:
                                x = p[0] + b[0] // 2
                                break
                    if x:
                        break
            except Exception:
                x = None
            if not x:
                log.push('  (E-Posta sütunu bulunamadı, e-postayla aranamadı)')
                return None
            y = P('unvanFiltre')[1]
            tikla(x, y, kez=2)
            delay(0.8)
            # 04.12.2026: DİA'nın E-Posta süzgeci "+" içeren adresle (Trendyol: pf+xxxx@trendyolmail.com) var olan kartı
            # bulamadı (Berke Kutlu 120.03.01634). Bu yüzden doğrudan e-posta araması yalnız Hepsiburada'da (eposta_once).
            arama = ep
            yapistir(arama)
            delay(0.3)
            tus('enter')
            delay(0.25)
            hs = sonuc_bekle(lambda h: bool(eposta_satirlari(h)), buyuk(arama), 4)
            delay(0.4)
            hs2 = hucre_oku()
            if eposta_satirlari(hs2):
                hs = hs2
            if not eposta_satirlari(hs):
                # 04.12.2026: "kart yok" demeden önce DİA ekran bilgisi bir kez tazelenip yeniden okunur (eski kalmış ekran
                # bilgisi yüzünden kart varken aynı e-postayla ikinci cari açılmasın)
                agac_tazele('cari e-posta sonucu')
                for _ in range(8):
                    hs2 = hucre_oku()
                    if eposta_satirlari(hs2):
                        hs = hs2
                        break
                    delay(0.25)
            n = len(eposta_satirlari(hs))
            if not n:
                EPOSTA_YOK.add(ep)
            log.push(('  (doğrudan e-postayla arandı: %d kart' if ilk else '  (isimle kart çıkmadı; e-postayla arandı: %d kart') % n +
                     ('; süzgece "%s" yazıldı' % arama if arama != ep else '') + ('; listede %d satır)' % len(hs) if len(hs) != n else ')'))
            return hs
        if eposta_once:
            if ep in EPOSTA_YOK:
                log.push('  (e-posta bu kesimde zaten arandı, kart yoktu)')
                hucreler = []
            else:
                hs = eposta_ile_ara(ilk=True)
                if hs is None:
                    # E-postayla aranamadı: bu sipariş bir sonraki denemede eskisi gibi isimle aranır
                    o['epostaOnceOlmadi'] = True
                    cari_yok('Cari "%s" e-postayla aranamadı; isimle yeniden aranacak' % o['isim'])
                hucreler = hs if eposta_satirlari(hs) else []
        elif ep and not eposta_satirlari(hucreler) and not any(any(buyuk(x) == hedef for x in h) for h in hucreler):
            hs = eposta_ile_ara()
            if hs is not None and eposta_satirlari(hs):
                hucreler = hs

        # Sıra (kullanıcı kararı 20.10.2026): 1) pazaryeri e-postası  2) isim  3) isim + şehir
        def kodu(h):
            return next((x for x in h if KOD_RE.match(x)), '')

        def kod_anahtari(k):   # en yüksek kod önce
            return [-int(p) for p in k.split('.')] if k else [0]
        # Yeni cari modunda isimle eski cariye kesilmez; AMA bu siparişe zaten yeni cari açıldıysa (cariEklendi) onu bulmak için
        # isim eşleştirmesi gerekir (e-postasız siparişlerde tek yol). Açılan cari en yüksek kodlu olacağından doğru seçilir.
        isimle_kes = (not YENI_CARI_MODU[0]) or bool(o.get('cariEklendi'))
        yedek_sira, yedek_neden = -1, ''
        ep_s = eposta_satirlari(hucreler)
        if ep_s:
            ep_s.sort(key=lambda i: kod_anahtari(kodu(hucreler[i])))
            yedek_sira = ep_s[0]
            yedek_neden = 'e-posta eşleşti' + (', %d aynı e-postalı karttan en yüksek kodlu' % len(ep_s) if len(ep_s) > 1 else '')
        elif isimle_kes and not any(any(buyuk(x) == hedef for x in h) for h in hucreler) and hucreler and len(hucreler) < 50:
            if o.get('sehir'):
                kelimeler = [k for k in hedef.split(' ') if k]
                sehir = buyuk(o['sehir'])
                sh_s = []
                for i, h in enumerate(hucreler):
                    ic = [buyuk(x) for x in h]
                    ad_uyar = any(all((' %s ' % k) in (' %s ' % x) for k in kelimeler) for x in ic)
                    if ad_uyar and sehir in ic:
                        sh_s.append(i)
                if len(sh_s) == 1:
                    yedek_sira, yedek_neden = sh_s[0], 'isim + şehir (%s) eşleşti' % o['sehir']
        secilen_kod, secilen_sira = '', 0
        eslesen = len([h for h in hucreler if any(buyuk(x) == hedef for x in h)])
        if yedek_sira >= 0:
            ykod = kodu(hucreler[yedek_sira])
            secilen_sira = yedek_sira
            satira_tikla(yedek_sira)
            log.push('  Cari: %s (%s)' % (ykod, yedek_neden))
            secilen_kod = ykod
        elif o.get('cari'):
            sira = next((i for i, h in enumerate(hucreler) if o['cari'] in h), -1)
            if sira < 0:
                hata('Cari kodu %s arama sonuçlarında yok (%d satır)' % (o['cari'], len(hucreler)))
            secilen_sira = sira
            satira_tikla(sira)
            log.push('  Cari: %s (%d. satır)' % (o['cari'], sira + 1))
            secilen_kod = o['cari']
        elif not isimle_kes:
            # E-posta ile eşleşen cari çıkmadı; isimle var olan eski cariye kesmek yerine yeni cari açılır (kullanıcı kararı 18.11.2026)
            cari_yok('Cari "%s" e-postayla bulunamadı; isimle eşleşen eski cariye kesilmez (yeni cari açılacak)' % o['isim'])
        elif len(hucreler) > 1:
            # Aynı isimde birden fazla cari kart: ünvanı tam eşleşenler arasından cari kodu en yüksek olan (kullanıcı kuralı 19.10.2026)
            adaylar = [{'i': i, 'kod': kodu(h)} for i, h in enumerate(hucreler) if any(buyuk(x) == hedef for x in h) and kodu(h)]
            if not adaylar:
                cari_yok('Cari aramasında %d satır çıktı ama hiçbirinin ünvanı "%s" ile tam eşleşmiyor' % (len(hucreler), o['isim']))
            adaylar.sort(key=lambda a: kod_anahtari(a['kod']))
            secilen_sira = adaylar[0]['i']
            satira_tikla(secilen_sira)
            log.push('  Cari: %s (%d aynı isimli karttan en yüksek kodlu)' % (adaylar[0]['kod'], len(adaylar)))
            secilen_kod = adaylar[0]['kod']
        elif eslesen != 1:
            cari_yok('Cari DİA\'da yok: "%s" ile eşleşen kart bulunamadı%s. Cariyi DİA\'ya aktarıp yeniden deneyin' % (
                o['isim'], ' (e-posta %s de yok)' % o['eposta'] if o.get('eposta') else ''))
        else:
            secilen_kod = kodu(hucreler[0])
        return secilen_kod, secilen_sira, hucreler

    secim = vkn_ile_sec(o, tablolar, cari_filtresi) if (o.get('kurumsalBilgi') or {}).get('vkn') else None
    if secim:
        secilen_kod, secilen_sira, hucreler = secim
    else:
        secilen_kod, secilen_sira, hucreler = isimle_sec()
    SECIM.clear()
    SECIM.update({'cariKodu': secilen_kod, 'unvan': satir_unvani(hucreler[secilen_sira]) if hucreler and secilen_sira < len(hucreler) else ''})

    olc('cari')
    fat, e = None, {}
    sorulduMu = False
    for acma in range(2):
        # 2) Fatura > Satış > Perakende Satış. Satır seçimi tutmadıysa DİA "Seçili kayıt yok" der: Tamam, yeniden seç, yeniden aç
        fatura_acildi = False
        for fa in range(3):
            if fatura_acildi:
                break
            if fa > 0:
                tikla(ilk_satir[0], ilk_satir[1] + secilen_sira * satir_yuk)
                delay(0.8)
            tikla(*P('faturaBtn'))
            delay(0.6)
            tikla(*P('satis'))
            delay(0.6)
            tikla(*P('perakende'))
            for _ in range(40):
                if pencere(r'SCF2201'):
                    fatura_acildi = True
                    break
                hp = pencere(r'^Hata')
                if hp:
                    hm = metni(hp)
                    if 'Seçili kayıt yok' not in hm:
                        hata('DİA hatası: ' + hm)
                    h_tamam = bekle_bul(hp, 'hataTamam', lambda c, r: r == 'AXButton' and 'Tamam' in ad(c), 2)
                    if h_tamam:
                        bas(h_tamam)
                    else:
                        tus('enter')
                    for _ in range(8):
                        if not pencere(r'^Hata'):
                            break
                        delay(0.25)
                    log.push('  (cari satırı seçili değildi, yeniden seçildi)')
                    break
                delay(0.25)
        if not fatura_acildi:
            hata('Fatura ekranı açılmadı (cari satırı seçilemedi ya da menü açılmadı)')
        delay(0.5)
        olc('fatura-ekranı')
        # 3) "E-Fatura sistemine kayıtlı değil" uyarısı → Evet (geç gelebilir; her adımda yeniden bakılıyor)
        sorulduMu = False
        for _ in range(10):
            sorulduMu = eFatura_sorusu()
            if sorulduMu:
                break
            delay(0.3)
        olc('evet')
        # 4) Gereken alanlar (cari dolana kadar bekle)
        fat = pencere(r'SCF2201')
        e = {}
        alan_son = time.time() + (12 if acma == 0 else 25)
        kosul = {
            # Doğru cari açıldı mı: seçilen cari kodu biliniyorsa Hesap Kodu (cari kodu biçimindeki alan), bilinmiyorsa ünvan
            'unvan': lambda c, r: r == 'AXTextField' and (KOD_RE.match(str(deger(c)).strip()) if secilen_kod else buyuk(str(deger(c))) == hedef),
            'faturaNo': lambda c, r: r == 'AXTextField' and ad(c) == 'Fatura No',
            'diger': lambda c, r: r == 'AXRadioButton' and re.match(r'^3 Di', ad(c)),
        }
        grup_kosul = {
            'faturaEfGrubu': lambda c, r: r == 'AXGroup' and ad(c) == 'E-Fatura & E-Arşiv',
            'faturaCariGrubu': lambda c, r: r == 'AXGroup' and ad(c) == 'Cari Hesap Bilgileri',
        }
        hazir, gorulen_kod, cari_kaniti, gr, alan_tazelendi, alan_bas = False, '', '', {}, False, time.time()
        while True:
            if eFatura_sorusu():
                sorulduMu = True
            bul_cok(fat, kosul, e)
            if e.get('unvan') and secilen_kod:
                gorulen_kod = str(deger(e['unvan'])).strip()
            if e.get('unvan') and (not secilen_kod or gorulen_kod == secilen_kod):
                cari_kaniti = 'ağaç'
            elif secilen_kod and e.get('faturaNo') and e.get('diger'):
                bul_cok(fat, grup_kosul, gr)
                nd = nokta_degerleri([g for g in (gr.get('faturaEfGrubu'), gr.get('faturaCariGrubu')) if g])
                if secilen_kod in nd:
                    cari_kaniti = 'ekran: hesap kodu'
                elif ep and any(v.lower() == ep for v in nd):
                    cari_kaniti = 'ekran: e-posta ' + ep
            hazir = bool(cari_kaniti and e.get('faturaNo') and e.get('diger'))
            if hazir or time.time() >= alan_son:
                break
            if not alan_tazelendi and time.time() - alan_bas > 6:
                alan_tazelendi = True
                agac_tazele('fatura ekranı alanları')
                e, gr = {}, {}
                continue
            delay(0.4)
        yanlis_cari = not cari_kaniti and secilen_kod and gorulen_kod and gorulen_kod != secilen_kod
        if acma == 0 and not yanlis_cari and not hazir:
            # Alanlar okunamadı (cari YANLIŞ değil, görünmüyor): kaydetmeden kapatıp yeniden aç; Fatura No alınmadı, numara harcanmaz
            log.push("  (fatura ekranı DİA'da okunamıyordu%s; kaydetmeden kapatılıp yeniden açılıyor)" % ('' if e.get('faturaNo') else ': Fatura No'))
            fatura_ekranini_kapat()
            continue
        if not cari_kaniti:
            if secilen_kod and gorulen_kod and gorulen_kod != secilen_kod:
                hata('Fatura ekranında Hesap Kodu %s, beklenen %s (yanlış cari açılmış olabilir)' % (gorulen_kod, secilen_kod))
            hata('Fatura ekranında Hesap Kodu okunamadı (beklenen %s)' % secilen_kod if secilen_kod else 'Fatura ekranında ünvan "%s" görünmedi' % hedef)
        if cari_kaniti != 'ağaç':
            log.push('  Cari doğrulama: %s (DİA alanları ekran bilgisinde bayattı)' % cari_kaniti)
        for k in ('faturaNo', 'diger'):
            if not e.get(k):
                hata('Fatura ekranında bulunamadı: ' + k)
        break

    for _ in range(6):
        if sorulduMu:
            break
        sorulduMu = eFatura_sorusu()
        if not sorulduMu:
            delay(0.25)
    # Kurumsal (23.11.2026, Demaz Sigorta): Trendyol'un e-fatura bilgisi eksik gelebiliyor (panelde "Evet", API'de alan yok).
    # Asıl kaynak DİA: e-fatura kayıtlı OLMAYAN cari için fatura açılınca "E-Fatura sistemine kayıtlı değil" sorusu gelir.
    # Soru gelmediyse cari e-faturalıdır (STC), geldiyse e-arşivdir (ETC). Trendyol'la çelişirse siparişin türü DİA'ya göre
    # düzeltilir; fatura KAYDEDİLMEDEN kapatılıp yeniden açılır (Fatura No henüz alınmadı, numara harcanmaz).
    kb = o.get('kurumsalBilgi')
    if kb:
        for _ in range(8):   # geç gelen soruyu kaçırmamak için kurumsalda biraz daha beklenir
            if sorulduMu:
                break
            delay(0.25)
            sorulduMu = eFatura_sorusu()
        dia_efatura = not sorulduMu
        # Tür çelişki kuralı (24.11.2026, kullanıcı): Trendyol true/false diyor ve DİA'daki cari kartı tersini gösteriyorsa
        # KESİLMEZ, KONTROL EDİLECEK (fatura kaydedilmeden kapatılır). Trendyol bilgi vermediyse (null) DİA esas alınır.
        ty = kb.get('tyEFatura') if 'tyEFatura' in kb else (True if kb.get('eFatura') else None)   # eski listede alan yok
        if ty is not None and ty != dia_efatura:
            raise ortak.Kontrol('Trendyol "%s" diyor ama DİA\'daki cari kartı (%s) %s' % (
                'e-fatura mükellefi' if ty else 'e-fatura mükellefi değil', SECIM.get('cariKodu') or 'seçilen cari',
                'e-arşiv (E-Fatura sistemine kayıtlı değil)' if not dia_efatura else 'e-fatura kayıtlı'))
        if KURU[0]:
            KURU_SONUC.update({'cariKodu': SECIM.get('cariKodu'), 'unvan': SECIM.get('unvan'), 'diaEFatura': dia_efatura, 'tyEFatura': ty,
                               'seri': 'STC' if dia_efatura else 'ETC'})
            raise ortak.Hata('KURU DENEME: tür kararı verildi, fatura kaydedilmeden kapatılacak')
        if dia_efatura != bool(kb.get('eFatura')):
            kb['eFatura'] = dia_efatura
            log.push('  (DİA bu cariyi %s gösteriyor; Trendyol bilgisi düzeltildi, fatura %s kesilecek)' % (
                'e-fatura kayıtlı' if dia_efatura else 'e-arşiv', 'STC' if dia_efatura else 'ETC'))
            hata('Fatura türü DİA\'ya göre düzeltildi (%s); fatura kaydedilmeden kapatılıp yeniden açılacak' % ('STC' if dia_efatura else 'ETC'))
    olc('alan-tarama')

    # 5) Fatura No: sil, E, F1 (F1'e iki kez basma: numara atlar)
    for fd in range(4):
        eFatura_sorusu()
        if fd == 0:
            odakla(e['faturaNo'])
        else:
            eleman_tikla(e['faturaNo'])
        delay(0.4)
        tus('a', 'ctrl')
        tus('backspace')
        delay(0.3)
        if not deger(e['faturaNo']):
            break
    if deger(e['faturaNo']):
        ac = pencere(r'^Uyarı')
        hata('Fatura No temizlenemedi' + (' (açık uyarı: %s)' % metni(ac) if ac else ''))
    eFatura_sorusu()
    kb = o.get('kurumsalBilgi') or {}
    if kb.get('eFatura'):
        # E-fatura mükellefi (STC, 23.11.2026): F1 STC numarası vermiyor; kesim başında Fatura Listesi'nden okunan son
        # numaranın bir fazlası elle yazılır, alandan geri okunup doğrulanır
        if not NUMARA.get('stc'):
            hata('STC fatura numarası bilinmiyor (Fatura Listesi kesim başında okunamadı)')
        seri, n_, hane = NUMARA['stc']
        if seri != 'STC%d' % time.localtime().tm_year:
            hata('STC serisi %s, bu yıl %d: yıl değişmiş, kesimi yeniden başlatın' % (seri, time.localtime().tm_year))
        no = _no_yaz(seri, n_ + 1, hane)
        for sd in range(3):
            tus('a', 'ctrl')
            tus('backspace')
            delay(0.2)
            (yapistir if sd < 2 else yaz)(no)
            delay(0.5)
            if str(deger(e['faturaNo']) or '').strip().upper() == no:
                break
            eleman_tikla(e['faturaNo'])
            delay(0.4)
        else:
            hata('Fatura No alanına %s yazılamadı (alanda %r)' % (no, str(deger(e['faturaNo']) or '')))
        log.push('  Fatura No: %s (STC: Fatura Listesi\'ndeki sonuncunun bir fazlası)' % no)
        SON.clear()
        SON['faturaNo'] = no
        SON.update(SECIM)
        numara_sirasi_kontrol(no)
        olc('fatura-no')
        return _kalemler_ve_sonrasi(o, fat, e, satir_yuk)
    # "E" yutulursa F1 başka seri veriyor (Windows'ta HTC geldi, 30.10.2026): F1'den önce alanda "E" olduğunu gör
    for ey in range(3):
        yaz('E')
        delay(0.4)
        if str(deger(e['faturaNo']) or '').strip().upper() == 'E':
            break
        tus('a', 'ctrl')
        tus('backspace')
        delay(0.3)
    else:
        hata('Fatura No alanına "E" yazılamadı (alanda %r)' % str(deger(e['faturaNo']) or ''))
    tus('f1')
    no = ''
    for _ in range(32):
        if re.match(r'^ETC\d+$', no):
            break
        delay(0.25)
        no = str(deger(e['faturaNo']) or '')
    if not re.match(r'^ETC\d+$', no):
        hata('Fatura No beklenen biçimde değil: ' + no)
    # Kayıtta numara ekrandakinden farklı olabiliyor: DİA kayıt anında yarıda kalan faturaların boşta kalan numarasını
    # kullanıyor (04.11.2026: Nesli Gülay ekranda 2668 aldı, DİA'ya 2652 olarak kaydedildi; 06.11'de F1 yine 2668 verdi).
    # Aynı numarayı iki faturaya DİA zaten vermez; bu yüzden eşleşme durdurmaz, yalnız günlüğe not düşülür.
    for sn, x in ortak.kesilenler().items():
        if x.get('faturaNo') == no:
            log.push('  (not: %s bizim kayıtta %s faturasında görünüyor; DİA o faturayı başka numarayla kaydetmiş olabilir)' % (no, x.get('isim')))
            break
    log.push('  Fatura No: ' + no)
    SON.clear()
    SON['faturaNo'] = no
    SON.update(SECIM)
    numara_sirasi_kontrol(no)   # sıra bozuksa burada durur (henüz hiçbir şey kaydedilmedi)
    olc('fatura-no')
    return _kalemler_ve_sonrasi(o, fat, e, satir_yuk)


def _kalemler_ve_sonrasi(o, fat, e, satir_yuk):
    # doldur()'un Fatura No'dan sonraki bölümü (ETC ve STC ortak)

    # 6) Kalemler: kod → (beden) → miktar → fiyat. Yeni satır: önceki satırın Döviz hücresi + iki kez Enter.
    for j, k in enumerate(o['kalemler']):
        eFatura_sorusu()
        DURUM['kalemlerBasladi'] = True
        if j == 0:
            kod_xy = P('kalemKodu')
            kodu_hucresine_gec(fat, *kod_xy)
        else:
            # Windows'ta Döviz hücresinde Enter yeni satır açmıyor, sağdaki sütuna geçiyor: ikinci ürün kodu ilk satırın
            # başka sütununa yazıldı (03.11.2026). Yeni satırın Kodu hücresine doğrudan tıklanır; satır yoksa
            # önceki satırın Kodu hücresinden Aşağı ok ile açılır. Satır görülmezse yazmadan durur.
            kk = P('kalemKodu')
            if len(kalem_satirlari(fat)) <= j:
                tikla(kk[0], kk[1] + (j - 1) * satir_yuk)
                delay(0.5)
                tus('down')
                delay(0.8)
            if 0 < len(kalem_satirlari(fat)) <= j:
                hata('Ürün %d için DİA\'da yeni kalem satırı açılamadı' % (j + 1))
            kod_xy = (kk[0], kk[1] + j * satir_yuk)
            kodu_hucresine_gec(fat, *kod_xy)
        saat_once = time.localtime()
        stok_yaz(k['stok'], fat, *kod_xy)
        tus('tab')
        # 09.12.2026 (hız, kullanıcı: "fatura kısmını da kısalt"): sabit 1,6 sn yerine en az 0,6 sn, sonra kod satıra girene
        # ya da beden penceresi açılana kadar (en çok ~1,6 sn). Kod satıra girmezse (DİA tanımadı) eskisi gibi süre dolar.
        delay(0.6)
        kod_girdi = False
        for _ in range(5):
            if pencere(r'SCF2010'):
                break
            ks_ = kalem_satirlari(fat)
            if len(ks_) > j and k['stok'].upper() in [x.upper() for x in ks_[j][:3]]:
                kod_girdi = True
                break
            delay(0.2)
        # DİA kodu tanımazsa durum çubuğuna "İlgili Kayıt/kayıtlar Bulunamadı" yazar (başka kullanıcının mesajıysa yok say)
        dc = re.search(r'(\d\d):(\d\d) \| \[([^\]]*)\] İlgili Kayıt/kayıtlar Bulunamadı', durum(fat) or '')
        benim = dia_kullanici()
        if dc and benim and dc.group(3).strip().lower() != benim:
            dc = None
        if dc:
            dk = int(dc.group(1)) * 60 + int(dc.group(2))
            simdi = saat_once.tm_hour * 60 + saat_once.tm_min
            if dk >= simdi:
                ortak.bilinmeyen_stok_kaydet(k['stok'], o)
                hata('DİA "%s" stok kodunu bulamadı. Doğru DİA kodunu bana yazın, çeviri listesine ekleyeyim' % k['stok'])
        varyant = None
        for _ in range(8 if k['beden'] is not None else 2):
            varyant = pencere(r'SCF2010')
            if varyant:
                break
            delay(0.4)
        if varyant and k['beden'] is None:
            hata(k['stok'] + ' bedenli bir ürün; siparişe "Beden:" satırı ekleyin')
        if not varyant and k['beden'] is not None:
            hata(k['stok'] + ' için beden penceresi açılmadı; beden gerekmiyorsa "Beden:" satırını silin')
        if varyant:
            vp = konum(varyant)
            tikla(vp[0] + PZ('bedenIlkSutun') + k['beden'] * PZ('bedenSutunAraligi'), vp[1] + PZ('bedenSatir'))
            yaz(k['adet'])
            tus('tab')
            delay(0.6)
            ekle = bekle_bul(varyant, 'ekleDugmesi', lambda c, r: r == 'AXButton' and (aciklama(c) == '[F2] Ekle' or ad(c) == 'Ekle'), 4)
            if ekle:
                one()
                bas(ekle)
            else:
                if not pencere(r'SCF2010'):
                    hata("Beden penceresi kapandı, Ekle'ye basılamadı")
                one()
                odakla(varyant)
                tus('f2')
                log.push('  (beden penceresinde Ekle görünmedi, F2 ile eklendi)')
            delay(1.5)
            if pencere(r'SCF2010'):
                hata('Beden penceresi kapanmadı')
            tus('tab')
            delay(0.6)   # Miktar otomatik doldu, fiyata geç
        else:
            # Kod satıra girdi mi? (12.11.2026: kod kayboldu, imleç İndirim tablosuna gitti.) Girmediyse hiçbir şey yazmadan dur.
            ks = kalem_satirlari(fat)
            if len(ks) > j and k['stok'].upper() not in [x.upper() for x in ks[j][:3]]:
                delay(1.0)
                ks = kalem_satirlari(fat)
                if len(ks) > j and k['stok'].upper() not in [x.upper() for x in ks[j][:3]]:
                    hata('%s kodu %d. ürün satırına girmedi (satırda: %s); miktar yazılmadı' % (
                        k['stok'], j + 1, ', '.join(x for x in ks[j][:4] if x) or 'boş'))
            sayi_yaz(k['adet'], lambda: tikla(*kalem_hucresi(fat, j, r'^Miktar$', 75), kez=2), kalem_alani(fat))
            tus('tab')
            delay(0.6)
        sayi_yaz(k['fiyatGiris'], lambda: tikla(*kalem_hucresi(fat, j, r'Birim Fiyat', 145), kez=2), kalem_alani(fat))
        tus('tab')
        delay(0.8)   # 09.12.2026: 1,6 idi; toplam aşağıda G. Toplam doğrulamasında 0,4 sn'de bir okunarak bekleniyor
        # Ürün kendi satırına girdi mi? (satır okunamıyorsa geç: G. Toplam kontrolü yine yakalar)
        ks = kalem_satirlari(fat)
        if len(ks) > j and k['stok'].upper() not in [x.upper() for x in ks[j][:3]]:
            hata('%s %d. kalem satırına girmedi (satırda: %s)' % (k['stok'], j + 1, ', '.join(x for x in ks[j][:4] if x) or 'boş'))
        log.push('  Ürün %d: %s%s %s x %s' % (j + 1, k['stok'], ' (%s)' % k['bedenAd'] if k.get('bedenAd') else '', k['adet'], k['fiyat']))

    ortak.ilerleme_adim(4)   # sitede "Ürünler girildi"

    # 7) Faturalanacak tutar verildiyse: İndirim satırı → Türü "G.Toplamı Eşitle", Değer = faturalanacak tutar.
    # Bedenli üründen sonra alt sekme "Varyant"a geçiyor: önce "İndirim & Masraflar"ı aç.
    def indirim_sekmesi_ac():
        sk = bekle_bul(fat, 'indirimSekmesi', lambda c, r: r == 'AXRadioButton' and re.search(r'İndirim.*Masraf', ad(c) or '', re.I), 4)
        if not sk:
            log.push('  (İndirim & Masraflar sekmesi bulunamadı)')
            return
        one()
        bas(sk)
        delay(0.6)
        if not secili(sk):
            eleman_tikla(sk)
            delay(0.6)

    def esitle_uygula():
        indirim_sekmesi_ac()
        tikla(*P('indirimTuru'))
        delay(0.4)
        tikla(*P('indirimTuru'), kez=2)
        delay(0.9)                          # çift tık listeyi açar
        tikla(*P('gToplamiEsitle'))
        delay(0.9)                          # listenin 6. seçeneği; odak Değer'e geçer
        yaz(o['esitleGiris'])
        tus('tab')
        delay(1.5)
        tikla(*P('indirimDovizTL'))
        delay(0.8)                          # Tab'dan sonra açılan Döviz listesinde TL
    if o.get('esitle'):
        esitle_uygula()
        log.push('  G.Toplamı Eşitle: ' + o['esitle'])

    # 7b) KAYDETMEDEN ÖNCE G. Toplam'ı doğrula. Eşitlenen siparişte tam, diğerlerinde ±1 kuruş. Tutmazsa KAYDETMEDEN dur.
    beklenen_k = ortak.beklenen_toplam_k(o)
    gt = {'metin': '', 'k': None}

    def gt_tutuyor():
        for _ in range(8):
            gt['metin'] = g_toplam_oku(fat)
            gt['k'] = kurus_oku(gt['metin'])
            if gt['k'] is not None and abs(gt['k'] - beklenen_k) <= (0 if o.get('esitle') else 1):
                return True
            delay(0.4)
        return False
    gt_ok = beklenen_k is None or gt_tutuyor()
    if not gt_ok and gt['k'] is None:
        agac_tazele('G. Toplam okunamadı')
        gt_ok = gt_tutuyor()
    if not gt_ok:
        if o.get('esitle'):
            log.push('  (G. Toplam %s, beklenen %s: eşitle yeniden uygulanıyor)' % (gt['metin'] or 'okunamadı', tl(beklenen_k)))
            esitle_uygula()
        if not o.get('esitle') or not gt_tutuyor():
            hata("Fatura KAYDEDİLMEDİ: DİA'da G. Toplam %s, olması gereken %s. DİA ekranında tutarı/indirimi düzeltip Kaydet'e elle basın ya da Vazgeç deyin" % (
                gt['metin'] or '(okunamadı)', tl(beklenen_k)))
    if beklenen_k is not None:
        log.push('  G. Toplam doğrulandı: ' + gt['metin'])
    eFatura_sorusu()
    olc('kalemler')

    # 8) 3 Diğer: kargo + gönderim tarihi. Kargo Bilgileri bölümü ancak bu sekmeye geçince oluşuyor.
    kargo_grubu, kf = [None], [None]
    kargo_alan = P('kargoAlani')        # Kargo Firması alanının sol üst köşesi (ekran)
    kargo_deger_noktasi = P('kargoDegerNoktasi')

    def kargo_alani():
        # Windows'ta metin kutusu doğrudan grubun içinde değil, bir alt grupta (lup_KargoFirma → txt_Line; ölçüldü 30.10.2026)
        from dia_ekran import hepsi
        for c in hepsi(kargo_grubu[0], lambda c, r: r == 'AXTextField'):
            p = konum(c)
            if p and abs(p[0] - kargo_alan[0]) < 6 and abs(p[1] - kargo_alan[1]) < 6:
                return c
        return None
    for k in range(8):
        if kf[0]:
            break
        if k == 0:
            one()
            bas(e['diger'])
        elif k in (2, 6):
            tikla(*P('digerSekme'))
        elif k == 4:
            agac_tazele('kargo bölümü')
        delay(0.5 if k == 0 else 0.8)   # 09.12.2026: ilk bakış 0,8 idi; bulunamazsa döngü eskisi gibi bekler
        kargo_grubu[0] = bul(fat, 'kargoGrubu', lambda c, r: r == 'AXGroup' and ad(c) == 'Kargo Bilgileri')
        if kargo_grubu[0]:
            kf[0] = kargo_alani()
    if not kargo_grubu[0]:
        hata('3 Diğer sekmesinde Kargo Bilgileri bulunamadı')
    if not kf[0]:
        hata('Kargo Firması alanı yok')
    kf_odak = False
    for ko in range(3):
        if kf_odak:
            break
        if ko == 0:
            odakla(kf[0])
        else:
            kp, ks = konum(kf[0]), boyut(kf[0])
            if kp and ks:
                tikla(kp[0] + ks[0] / 2 - 20, kp[1] + ks[1] / 2)
        delay(0.4)
        kf_odak = odakta(kf[0])
    if not kf_odak:
        hata('İmleç Kargo Firması alanına girmedi')
    # Harf yutulabiliyor ("hepsi" → "HPSİ" → DİA bulamadı, 30.10.2026): yapıştır, Enter'dan önce alandaki yazıyı doğrula
    for kd in range(3):
        if kd:
            hucreyi_bosalt()
        (yapistir if kd == 0 else yaz)(o['kargo'])
        delay(0.3)
        kv = str(deger(kf[0]) or '').strip()
        if buyuk(kv) == buyuk(o['kargo']):
            break
        log.push('  (Kargo alanında "%s" yazıyor, "%s" yeniden yazılıyor)' % (kv, o['kargo']))
    else:
        hata('Kargo alanına "%s" yazılamadı (alanda "%s")' % (o['kargo'], kv))
    tus('enter')
    # DİA önce yazılan harfi gösterip sonra tam ada tamamlıyor: tam adı bekle; ağaçtan ve ekran noktasından okunur
    kargo_beklenen = buyuk(o['kargoAd']).split(' ')[0]

    def kargo_tutuyor(v):
        return kargo_beklenen in buyuk(str(v or ''))
    kargo = ['']

    def kargo_oku(sn):
        for _ in range(int(sn * 4)):
            adaylar = [deger(kf[0]), nokta_degeri(*kargo_deger_noktasi)]
            kargo[0] = next((a for a in adaylar if kargo_tutuyor(a)), None) or adaylar[0] or adaylar[1] or ''
            if kargo_tutuyor(kargo[0]):
                return True
            delay(0.25)
        return False
    # 02.12.2026 (hız): önceden 3 sn bekleniyor, ağaç tazelenip 3 sn daha bekleniyor, sonra Tab'a basılıyordu. Kayıtta 158
    # durumun hepsinde tam adı Tab getirmişti (tazeleme hiç işe yaramamış): şimdi 1 sn sonra Tab, gerekirse tazeleme sonda
    kargo_tamam = kargo_oku(1)
    if not kargo_tamam and odakta(kf[0]):
        tus('tab')
        delay(0.6)
        kargo_tamam = kargo_oku(2)
    if not kargo_tamam:
        log.push('  (kargo alanı "%s" gösteriyor; ekran bilgisi tazeleniyor)' % kargo[0])
        agac_tazele('kargo değeri')
        kargo_grubu[0] = bul(fat, 'kargoGrubu', lambda c, r: r == 'AXGroup' and ad(c) == 'Kargo Bilgileri') or kargo_grubu[0]
        kf[0] = kargo_alani() or kf[0]
        kargo_tamam = kargo_oku(3)
    delay(0.3)
    if not kargo_tamam:
        hata('Kargo firması "%s" geldi, beklenen %s' % (kargo[0], o['kargoAd']))
    log.push('  Kargo: ' + str(kargo[0]))
    # Kargodan sonra odak her zaman Gönderim Tarihi'ne geçmiyor: alana doğrudan tıkla
    # Tıklama imleci tarihin ortasına koyabiliyor ("26.10.2026" → "06.10.2026", 30.10.2026): Home + yaz + okuyarak doğrula
    # Bir kez "30.10.3010" kaldı (03.11.2026): imleç yıl bölümündeyken yazılmış. Yeniden denemelerde alanın sol ucuna
    # (gün bölümüne) tıklanır. 04.11.2026: yavaş yazılan "02.11.2026" → "02.11.0211" oldu: gün 2 rakamla dolunca alan
    # kendiliğinden aya geçiyor, ardından yazılan "." bir bölüm daha atlatıp ayı yıla yazdırıyor. Bu yüzden yeniden
    # Yıl "0211" gibi geçersiz olunca alan hiçbir yazıyı kabul etmiyor, Tab ile de çıkılmıyor. Denendi (04.11.2026):
    # önce yıl bölümüne (alanın solundan 72 px) tıklayıp yılı yazmak, sonra Home ile gün+ayı rakamla yazmak düzeltiyor.
    gt = ''
    for deneme in range(3):
        nx, ny = P('gonderimTarihi')
        r = None
        if deneme:
            ge = nokta_elemani(nx, ny)
            try:
                r = ge.rectangle() if ge else None
                if not (r and 100 < r.width() < 400 and r.height() < 60):
                    r = None
            except Exception:
                r = None
        if r:
            gun, ay, yil = o['tarih'].split('.')
            tikla(r.left + 72, (r.top + r.bottom) // 2)   # yıl bölümü
            delay(0.4)
            yaz(yil)
            delay(0.3)
            tus('home')
            yaz(gun + ay)
        else:
            tikla(nx, ny)
            delay(0.4)
            tus('home')
            yaz(o['tarih'])
        tus('tab')
        delay(0.8)
        gt = nokta_degeri(*P('gonderimTarihi'))
        if gt.startswith(o['tarih']):
            break
        log.push('  (Gönderim Tarihi "%s" görüldü, yeniden yazılıyor)' % gt)
    else:
        hata('Gönderim Tarihi %s yazılamadı (alanda "%s" var)' % (o['tarih'], gt))
    olc('kargo-tarih')

    # 9) Açıklama: sipariş numarası (24.11.2026, kullanıcı kararı). Kesimden önce ve sonra Fatura Listesi'nin Açıklama
    # süzgeciyle bu numaraya bakılır. 30.11.2026: kalemlerden hemen sonra yazılınca (imleç kalem tablosundayken) DİA
    # "Bu malzemenin varyant bilgilerini girmelisiniz!" deyip alana girmedi; kargo ve tarihten SONRA yazılır.
    if o.get('siparisNo'):
        aciklama_yaz(fat, aciklama_metni(o))
        # 2. kutu: pazaryeri adı (02.12.2026). Yalnız bilgi amaçlı; yazılamazsa fatura durmaz, kayda not düşülür
        try:
            aciklama_yaz(fat, pazaryeri_metni(o), 'txt_Aciklama2')
        except ortak.Hata as e:
            log.push('  (2. açıklama kutusuna pazaryeri yazılamadı, devam ediliyor: %s)' % e)
        olc('açıklama')


def dugme(w, aciklama_):
    # DİA düğmeleri açıklamasıyla ("[F2] Kaydet") bulunur; Windows'ta açıklama gelmezse adının sonu ("Kaydet")
    kisa = re.sub(r'^\[[^\]]+\]\s*', '', aciklama_)
    return bekle_bul(w, 'dugme:' + aciklama_, lambda c, r: r == 'AXButton' and (aciklama(c) == aciklama_ or ad(c).strip() in (aciklama_, kisa)), 3)


# Kayıttan sonra gelen ve kaydı bozmayan DİA uyarıları
EKSI_STOK = re.compile(r'Eksi\s*Stok|eksiye\s+düşmüştür', re.I)
ZARARSIZ_UYARI = re.compile(r'fiş numarası kullanıldığından\s*(\d+)\s*fiş numarası verilmiştir|Fatura Kaydedilmiştir|mükerrer belge no kaydedildi', re.I)


def _uyari_metni(d):
    return re.sub(r'\s*Uyarı!?$', '', re.sub(r'^Uyarı!?\s*', '', metni(d)))


def zararsiz_uyari_kapat(d):
    mt = _uyari_metni(d)
    if not ZARARSIZ_UYARI.search(mt):
        return None
    t = bekle_bul(d, 'tamamDugmesi', lambda c, r: r == 'AXButton' and ad(c).strip() == 'Tamam', 3)
    if t:
        bas(t)
    else:
        one()
        tus('enter')
    for _ in range(12):
        if not pencere(r'^Uyarı'):
            break
        delay(0.25)
    log.push('  Uyarı: ' + mt)
    yeni = ZARARSIZ_UYARI.search(mt)
    if yeni and yeni.group(1):
        SON['fis'] = yeni.group(1)
    return mt


def _diyalog_var():
    # Mac'te AXDialog alt rolü: ana pencere dışında bir DİA penceresi (uyarı, soru)
    ana = ana_pencere()
    return any(h != ana and not re.search(r'SCF\d{4}', b or '') for b, h in pencere_listesi())


def dia_hatasi_kontrol():
    # DİA kaydı reddedince "Uyarı" değil "Hata" başlıklı pencere açıyor ("TC kimlik numarası hatalı...", Windows 30.10.2026).
    # Pencereye dokunmadan, sebebini yazarak dur.
    h = pencere(r'^Hata\b')
    if not h:
        return
    mt = re.sub(r'\s+', ' ', re.sub(r'^Hata\s*|\s*Tamam\s*$', '', metni(h) or '')).strip()
    ipucu = ''
    if re.search(r'TC kimlik', mt, re.I):
        ipucu = " Müşterinin DİA cari kartındaki TC Kimlik No alanını düzeltin (bilinmiyorsa 11111111111), sonra bu faturada Kaydet'e elle basın"
    hata('Fatura KAYDEDİLMEDİ, DİA hata verdi: "%s".%s' % (mt or 'metin okunamadı', ipucu))


def kaydetmeden_temizle():
    # Kaydet'e basılmadan duran bir faturayı KAYDETMEDEN kapatıp Cari Kart Listesi'ne döner (hata olunca Vazgeç → yeniden dene,
    # 12.11.2026). Yalnız tanıdığı pencereleri kapatır (beden penceresi, E-Fatura sorusu, zararsız uyarı); tanımadığı bir
    # soru/uyarı açıksa dokunmaz, False döner (çağıran eskisi gibi durur). Dönüş: liste temiz ve önde mi
    for _ in range(8):
        v = pencere(r'SCF2010')
        if v:
            one()
            odakla(v)
            kendi_esc()
            delay(0.8)
            continue
        u = pencere(r'^Uyarı')
        if u:
            if zararsiz_uyari_kapat(u) is not None or (re.search(r'E-Fatura sistemine kayıtlı değil', metni(u) or '') and eFatura_sorusu()):
                delay(0.5)
                continue
            return False
        if _diyalog_var():
            return False
        break
    if pencere(r'SCF2201'):
        fatura_ekranini_kapat()
    for _ in range(16):
        if pencere(r'SCF1100') and not pencere(r'SCF2201') and not _diyalog_var():
            break
        delay(0.25)
    return bool(pencere(r'SCF1100')) and not pencere(r'SCF2201') and not _diyalog_var() and 'Fatura' not in dia_sekmeleri()


def kaydet():
    log_basi = len(log)
    fat = pencere(r'SCF2201') or hata('Fatura ekranı açık değil')
    k = dugme(fat, '[F2] Kaydet')
    # Buradan sonra fatura DİA'ya kaydolmuş olabilir: hata olursa otomatik Vazgeç/yeniden deneme YAPILMAZ (mükerrer fatura riski)
    SON['kaydaBasildi'] = True
    if k:
        one()
        bas(k)
    else:
        # Düğme şeridi bazen ekran bilgisinden düşüyor: DİA'nın kendi kısayolu F2 (Kaydet)
        if not pencere(r'SCF2201'):
            hata("Fatura ekranı kapandı, Kaydet'e basılamadı")
        one()
        odakla(fat)
        tus('f2')
        log.push('  (fatura ekranında Kaydet düğmesi görünmedi, F2 ile kaydedildi)')
    # Kaydet'ten sonra ödeme ekranı, bir uyarı ya da doğrudan liste gelebilir. 6 sn'de bir şey olmazsa gerçek tıklama, 10 sn'de F2
    od, uyari_var, listeye_dondu = None, False, False
    for w8 in range(80):
        if od or uyari_var or listeye_dondu:
            break
        delay(0.25)
        od = pencere(r'SCF4200')
        uyari_var = _diyalog_var()
        listeye_dondu = not pencere(r'SCF2201') and bool(pencere(r'SCF1100'))
        if od or uyari_var or listeye_dondu or not pencere(r'SCF2201'):
            continue
        if w8 == 24 and k:
            log.push("  (Kaydet'e basılınca bir şey olmadı; düğmeye fareyle tıklandı)")
            eleman_tikla(k)
        if w8 == 40 and k:
            log.push('  (Kaydet hâlâ çalışmadı; F2 denendi)')
            one()
            odakla(fat)
            tus('f2')
    olc('kaydet-ödeme-ekranı')

    def odeme_ekranini_kaydet(od):
        delay(0.6)
        k2 = dugme(od, '[F2] Kaydet')

        def kapandi(sn):
            for _ in range(int(sn * 4)):
                if not pencere(r'SCF4200') or pencere(r'^(Uyarı|Hata\b)'):
                    return True
                delay(0.25)
            return False
        yollar = []
        if k2:
            yollar.append(('düğme', lambda: (one(), bas(k2))))
            yollar.append(('fare tıklaması', lambda: eleman_tikla(k2)))
        yollar.append(('F2', lambda: (one(), odakla(od), tus('f2'))))
        for i, (adi, f) in enumerate(yollar):
            if not pencere(r'SCF4200'):
                if i == 0:
                    log.push("  (ödeme ekranı Kaydet'e basılmadan kapandı; kayıt onayına bakılacak)")
                return
            f()
            if kapandi(5):
                if i > 0 or not k2:
                    log.push('  (ödeme ekranında Kaydet %s ile çalıştı)' % adi)
                return
        hata("Ödeme ekranında Kaydet çalışmadı (düğme, fare ve F2 denendi); DİA ekranında Kaydet'e elle basın")
    if od:
        odeme_ekranini_kaydet(od)
    elif not uyari_var and not listeye_dondu:
        hata("Kaydet'e basıldı ama DİA 20 sn içinde ne ödeme ekranını ne de bir uyarı gösterdi")
    else:
        # Kaydet'ten hemen sonra görülen pencere geçici olabilir: bir Uyarı ya da listeye dönüş yoksa ödeme ekranını ~6 sn daha bekle
        for _ in range(24):
            od = pencere(r'SCF4200')
            if od:
                break
            if pencere(r'^(Uyarı|Hata\b)') or (not pencere(r'SCF2201') and pencere(r'SCF1100')):
                break
            delay(0.25)
        if od:
            log.push('  (ödeme ekranı geç geldi)')
            odeme_ekranini_kaydet(od)
        else:
            log.push('  (ödeme ekranı gelmedi%s)' % (', uyarı var' if uyari_var else ', doğrudan listeye dönüldü'))
    for _ in range(10):
        d = None
        for uy in range(6):
            dia_hatasi_kontrol()
            d = pencere(r'^Uyarı')
            if d:
                break
            if pencere(r'SCF1100') and not pencere(r'SCF2201|SCF4200') and uy >= 2:
                break
            delay(0.25)
        if not d:
            break
        mt = _uyari_metni(d)
        if EKSI_STOK.search(mt):
            # 30.11.2026 (kullanıcı kararı): "Eksi Stok: Depo için stok/varyant eksiye düşmüştür!" kesimi durdurmaz; onaylanır
            # (Tamam/Evet), fatura kaydı sürer, uyarı kesim sonunda bilgi olarak gösterilir (kırmızı hata değil)
            b = None
            for _ in range(12):
                b = next((c for c in hepsi(d, lambda c, r: r == 'AXButton')
                          if re.sub(r'[&\s]', '', ad(c) or '') in ('Tamam', 'Evet', 'OK', 'Devam', 'DevamEt')), None)
                if b:
                    break
                delay(0.25)
            one()
            if b:
                bas(b)
            else:
                odakla(d)
                tus('enter')
            delay(0.8)
            u = pencere(r'^Uyarı')
            if u and mt[:30] in (metni(u) or ''):
                if b:
                    eleman_tikla(b)
                    delay(0.8)
                u = pencere(r'^Uyarı')
                if u and mt[:30] in (metni(u) or ''):
                    hata('Eksi stok uyarısı kapanmadı: ' + mt)
            kisa = re.sub(r'^.*?\]\s*\*?\s*', '', mt).strip()
            SON.setdefault('uyarilar', []).append(kisa)
            log.push('  Uyarı (onaylandı, kesim sürüyor): ' + kisa)
            continue
        t = bekle_bul(d, 'tamamDugmesi', lambda c, r: r == 'AXButton' and ad(c).strip() == 'Tamam', 3)
        if re.search(r'hata|başarısız|kaydedilemedi', mt, re.I):
            hata('Hata uyarısı: ' + mt)
        if not t:
            if not ZARARSIZ_UYARI.search(mt):
                hata('DİA bir soru sordu, otomatik cevaplanmadı: ' + mt)
            one()
            tus('enter')
            delay(0.7)
            u = pencere(r'^Uyarı')
            if u and mt[:30] in metni(u):
                hata('Uyarı kapanmadı: ' + mt)
            log.push('  Uyarı (Enter ile): ' + mt)
            continue
        bas(t)
        delay(0.7)
        u = pencere(r'^Uyarı')
        if u and mt[:30] in metni(u):   # basış işlemediyse fareyle
            eleman_tikla(t)
            delay(0.7)
        log.push('  Uyarı: ' + mt)
    olc('uyarılar')
    dia_hatasi_kontrol()
    od_gec = pencere(r'SCF4200')
    if od_gec and not pencere(r'^Uyarı'):
        log.push('  (ödeme ekranı uyarılardan sonra açık: kaydediliyor)')
        odeme_ekranini_kaydet(od_gec)
    # Listeye dönüşü beklerken DİA'nın "Hata" penceresine de bak (yoksa anlamsız "Pencere gelmedi: SCF1100" ile dururdu)
    liste = None
    for _ in range(40):
        dia_hatasi_kontrol()
        liste = pencere(r'SCF1100')
        if liste:
            break
        delay(0.25)
    if not liste:
        hata("Kaydet'ten sonra DİA Cari Kart Listesi'ne dönmedi; DİA ekranında faturanın kaydedilip kaydedilmediğini kontrol edin")
    delay(0.4)
    # Kayıt onayı: 1) durum çubuğu "«fişno» fiş nolu «Fatura» eklenmiştir" 2) uyarılarda "Fatura Kaydedilmiştir"
    # 3) fatura ve ödeme ekranlarının hatasız kapanması
    # Durum çubuğu başka kullanıcının kaydını da gösterir ("[MEŞİN] «...» fiş nolu..."): yalnız kendi kullanıcımızınki sayılır
    onay = ''
    benim = dia_kullanici()
    for _ in range(16):
        m = re.search(r'\[([^\]]*)\] («\d+» fiş nolu «Fatura» eklenmiştir)', durum(liste) or '')
        onay = m.group(2) if m and (not benim or m.group(1).strip().lower() == benim) else ''
        if onay:
            break
        gec = pencere(r'^Uyarı')
        if gec:
            if zararsiz_uyari_kapat(gec) is None:
                break
            continue
        delay(0.25)
    uyarida_kayit = any('Fatura Kaydedilmiştir' in l for l in log[log_basi:])
    ekranlar_kapandi = not pencere(r'SCF2201|SCF4200|^Uyarı') and bool(pencere(r'SCF1100'))
    if not onay and not uyarida_kayit and not ekranlar_kapandi:
        hata("Kayıt onayı görülmedi; DİA'da faturanın kaydedilip kaydedilmediğini kontrol edin")
    log.push('  ' + (onay or ('Fatura kaydedildi (DİA uyarısından)' if uyarida_kayit else
                              'Fatura kaydedildi (fatura ekranı hatasız kapandı; durum çubuğunda başka kullanıcının mesajı vardı)')))
    # 03.12.2026: başka kullanıcı aynı anda fiş açınca DİA, durum çubuğundaki onaydan sonra da "Ekranda bulunan X fiş
    # numarası kullanıldığından Y fiş numarası verilmiştir" uyarısını açık bırakıyordu. Açık kalınca Fatura Listesi
    # doğrulaması yeni sekme açamadı; doğru kesilmiş 3 fatura KONTROL EDİLECEK'e düştü, PDF'leri de alınmadı.
    # Zararsız uyarı burada kapatılır (zararsız olmayana dokunulmaz; o, doğrulamada ve sonraki faturada yakalanır).
    for _ in range(6):
        gec = pencere(r'^Uyarı')
        if gec:
            if zararsiz_uyari_kapat(gec) is None:
                break
            continue
        delay(0.25)
    m = re.search(r'«(\d+)»', onay)
    SON['fis'] = (m.group(1) if m else '') or SON.get('fis') or ''
