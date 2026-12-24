# WaweFinance for DİA (Windows): DİA'da bulunamayan Trendyol / Hepsiburada / N11 müşterisine yeni şahıs cari kart açar.
# 17.11.2026: Hepsiburada ve N11 de eklendi; tek fark Ödeme Planı (sipariş verisinde cariBilgi.odemePlani).
# Kullanıcının "DİA – Trendyol Müşterisini Cari Kart Listesine Ekleme" rehberinin (13.11.2026) otomasyonu:
#   Cari Kart Listesi → Ekle → 2 Şahıs → [SCF1101] Cari Kart Bilgileri
#   Türü Şahıs, Cari Kart Tipi Alıcı, Şube MERKEZ, Kodu: DİA'nın önerdiği 120.03.xxxxx, Ünvan BÜYÜK HARF, E-Posta, TC (yoksa 11111111111)
#   E-Fatura: E Arşiv İnternet → Gönderim: E-Posta → E-Fatura Tipi: Satış
#   1 Fatura Adresi: Adres 1 (BÜYÜK HARF), Ülke TÜRKİYE, Şehir, İlçe
#   B Diğer: Satış Elemanı ET (E TİCARET), Ödeme Planı TRENDYOL, Fiyat SATIŞ FİYATI DAHİL; başka alana dokunulmaz
#   A Kodlar: Sektörler "E" (rehberde yok; DİA zorunlu tutuyor, mevcut Trendyol carilerindeki değer)
#   Kaydet → "Bu TC kimlik no ile cari hesap sistemde mevcuttur" uyarısına Tamam → "«KOD» kodlu «Cari Kart» eklenmiştir"
# Ekran keşfi (13.11.2026, salt okuma + kaydetmeden Vazgeç):
#   - Ekle bir menü açar (pencere "DIAApp3"): "1 Kuruluş", "2 Şahıs", "Hızlı Cari Ekle"
#   - Alanların Qt kimlikleri sabit (txt_Unvan, key_CarikartKodu, txt_Eposta, txt_TcKimlikNo, cmb_EFaturaSenaryosu, cmb_GonderimSekli,
#     cmb_EFaturaTipi, txt_FaturaAdresiAdres1, cmb_OntanimliFiyat, btn_Kaydet, btn_Vazgec); Şehir/İlçe/Satış Elemanı/Ödeme Planı
#     kimliksiz ("txt_Line"), etiketlerinin (lbl_...) sağındaki kutu olarak bulunur
#   - Açılır kutunun listesi okunamıyor: kutu açılıp Aşağı + Enter ile bir sonraki seçeneğe geçilir, değer okunarak aranır.
#     Seçim kutunun genişliğini değiştirebiliyor: konum her adımda yeniden okunur
#   - Şehir/İlçe yazılanı olduğu gibi kabul ediyor. Satış Elemanı/Ödeme Planı yanlışsa durum çubuğunda "İlgili Kayıt/kayıtlar Bulunamadı"
#   - Vazgeç → "Değişiklik kaydedilmedi" ("…kaydetmeden çıkmak istediğinizden emin misiniz?") → Tamam
# Her alana yazdıktan sonra değer okunup doğrulanır; tutmazsa kart KAYDEDİLMEDEN kapatılır ve hata verilir.
import re
import time

from ortak import Hata, Kontrol, hata, log, buyuk
from dia_ekran import (delay, pencere, pencere_adlari, pencere_listesi, sar, rol, ad, deger, konum, boyut, hepsi, durum, one, bas, tikla,
                       tus, yaz, yapistir, kendi_esc, odaktaki)

R_LISTE, R_KART = r'SCF1100', r'SCF1101'
# "Bu TC kimlik no ile cari hesap sistemde mevcuttur" ve benzerleri ("aynı TC'yi kullanan cariler var"...). Pencere başlığı
# "Uyarı" olmayabiliyor (16.11.2026: tanınmadı, kesim yeni cariden sonra durdu): başlığa değil metne bakılır.
TC_UYARI = re.compile(r'(T\.?\s*C\.?|kimlik)[^.]*?(mevcut|kullan|kayıtlı|var)', re.I)


def acik_soru():
    # Ana DİA pencereleri (SCFxxxx) dışındaki ilk açık pencere ve metni: (pencere, metin) ya da (None, '')
    for bas_, h in pencere_listesi()[:4]:
        if re.search(r'SCF\d{4}|^DİA', bas_ or ''):
            continue
        w = sar(h)
        mt = ' '.join(str(ad(c) or deger(c) or '') for c in hepsi(w, lambda c, r: r == 'AXStaticText'))
        return w, re.sub(r'\s+', ' ', ((bas_ or '') + ' ' + mt)).strip()
    return None, ''


EFATURA_KAYITLI = re.compile(r'E-?Fatura sistemine kayıtlıdır', re.I)


def hayir_bas(w):
    h = next((c for c in hepsi(w, lambda c, r: r == 'AXButton') if re.search(r'Hayır|İptal|Vazgeç', ad(c) or '')), None)
    if h:
        bas(h)
    else:
        kendi_esc()


def tamam_bas(w):
    t = next((c for c in hepsi(w, lambda c, r: r == 'AXButton') if re.search(r'Tamam|OK|Evet', ad(c) or '')), None)
    if t:
        bas(t)
    else:
        one()
        tus('enter')


def kimlik(e):
    try:
        return e.element_info.automation_id or ''
    except Exception:
        return ''


def kart():
    return pencere(R_KART)


# 09.12.2026 (kullanıcı: "cari eklemeyi hızlandıralım"): yeni cari kartı ~76 sn sürüyordu; her alan aranırken kartın bütün
# ağacı baştan taranıyordu (kart başına 40'tan fazla tam tarama). cari_ekle süresince ağaç BİR KEZ taranıp hatırlanır
# (_ON). Yenilenir: sekme değişince, açılır kutuda seçim değişince, TÜRMOB sorgusundan sonra, aranan eleman bulunamayınca
# ya da hatırlanan eleman artık okunamayınca. Değerler (deger) ve konumlar (konum) her seferinde ekrandan yeniden okunur.
_ON = {'acik': False, 'liste': None, 'durum': None}


def _agac(tazele=False):
    if tazele or _ON['liste'] is None:
        w = kart()
        l = []
        if w:
            def topla(c, r):
                l.append((c, r, kimlik(c)))
                return False
            hepsi(w, topla)
        _ON['liste'], _ON['durum'] = l, None
    return _ON['liste']


def _unut():
    _ON['liste'], _ON['durum'] = None, None


def kart_durum():
    # Kartın durum çubuğu metni (fatura.durum ile aynı kural); önbellekte durum çubuğu elemanı hatırlanır
    if not _ON['acik']:
        w = kart()
        return (durum(w) or '') if w else ''
    e = _ON['durum']
    if e is not None and konum(e):   # eleman silinip yeniden çizildiyse konumu okunamaz: ağaç yeniden taranır
        v = deger(e)
        if re.match(r'^\d\d:\d\d \|', v or ''):
            return v
    for tazele in (False, True):
        for c, r, _k in _agac(tazele):
            if r == 'AXStaticText':
                v = deger(c)
                if re.match(r'^\d\d:\d\d \|', v or ''):
                    _ON['durum'] = c
                    return v
    return ''


def eleman(rol_, kimlik_sonu):
    if _ON['acik']:
        for tazele in (False, True):
            c = next((c for c, r, k in _agac(tazele) if r == rol_ and k.endswith(kimlik_sonu)), None)
            if c is not None and konum(c):
                return c
        return None
    w = kart()
    return next((c for c in hepsi(w, lambda c, r: r == rol_) if kimlik(c).endswith(kimlik_sonu)), None) if w else None


def etiketli_kutu(lbl):
    # Etiketin (lbl_...) aynı hizasında, sağındaki ilk metin kutusu
    e = eleman('AXStaticText', lbl)
    if not e:
        return None
    lp, lb = konum(e), boyut(e)
    if not lp or not lb:
        return None
    if _ON['acik']:
        kutular = [c for c, r, _k in _agac() if r == 'AXTextField']
    else:
        kutular = hepsi(kart(), lambda c, r: r == 'AXTextField')
    yer = [(c, konum(c)) for c in kutular]
    adaylar = sorted(((p[0], i) for i, (c, p) in enumerate(yer) if p and abs(p[1] - lp[1]) < 6 and p[0] > lp[0] + lb[0] - 2))
    return yer[adaylar[0][1]][0] if adaylar else None


def kutu_bul(ne):
    # ne: ('id', 'txt_Unvan') ya da ('lbl', 'lbl_FaturaAdresiSehir')
    return eleman('AXTextField', ne[1]) if ne[0] == 'id' else etiketli_kutu(ne[1])


def sekme(ad_):
    if _ON['acik']:
        t = next((c for c, r, _k in _agac() if r == 'AXRadioButton' and ad(c) == ad_), None)
        if t is None or not konum(t):
            t = next((c for c, r, _k in _agac(True) if r == 'AXRadioButton' and ad(c) == ad_), None)
    else:
        w = kart()
        t = next((c for c in hepsi(w, lambda c, r: r == 'AXRadioButton') if ad(c) == ad_), None) if w else None
    if not t:
        hata('Cari kartta "%s" sekmesi bulunamadı' % ad_)
    p, b = konum(t), boyut(t)
    tikla(p[0] + b[0] / 2, p[1] + b[1] / 2)
    delay(0.5)   # 09.12.2026: 0,8 idi; alan bulunamazsa ağaç zaten yeniden taranıyor
    _unut()   # açılan sekmenin alanları ağaca yeni girer


def metin_yaz(ne, metin, adi):
    # Kutuya tıkla, eskisini seç, yapıştır (2 kez), tutmazsa harf harf; okunup doğrulanır
    for deneme in range(3):
        e = kutu_bul(ne)
        if not e:
            hata('Cari kartta "%s" alanı bulunamadı' % adi)
        p, b = konum(e), boyut(e)
        tikla(p[0] + min(30, b[0] / 2), p[1] + b[1] / 2)
        delay(0.25)   # 09.12.2026: 0,4 idi (yazılan aşağıda okunarak doğrulanıyor)
        tus('a', 'ctrl')
        (yapistir if deneme < 2 else yaz)(metin)
        # 09.12.2026: sabit 0,4 sn yerine değer gelene kadar 0,1 sn'de bir okunur (en çok ~0,8 sn)
        for _ in range(8):
            delay(0.1)
            v = str(deger(kutu_bul(ne)) or '').strip()
            if v == metin:
                return
        _unut()
        log.push('  (cari kartta %s alanında "%s" görüldü, yeniden yazılıyor)' % (adi, v))
    hata('Cari kartta %s alanına "%s" yazılamadı' % (adi, metin))


def kullanici_bulunamadi_mesaji(once):
    # Durum çubuğunda bu işten sonra gelen "İlgili Kayıt/kayıtlar Bulunamadı" (başka kullanıcının mesajı sayılmaz)
    from fatura import dia_kullanici
    d = kart_durum()
    if d == once:
        return False
    m = re.search(r'\[([^\]]*)\] İlgili Kayıt/kayıtlar Bulunamadı', d)
    benim = dia_kullanici()
    return bool(m) and (not benim or m.group(1).strip().lower() == benim)


def arama_yaz(ne, metin, adi):
    # Satış Elemanı / Ödeme Planı: yazılıp Tab; DİA kaydı bulamazsa dur
    once = kart_durum()
    metin_yaz(ne, metin, adi)
    tus('tab')
    delay(1.5)
    if kullanici_bulunamadi_mesaji(once):
        hata('Cari kartta %s "%s" DİA\'da bulunamadı' % (adi, metin))
    v = str(deger(kutu_bul(ne)) or '').strip()
    if buyuk(v) != buyuk(metin):
        hata('Cari kartta %s "%s" olmadı (alanda "%s")' % (adi, metin, v))


def combo_sec(kimlik_sonu, hedef, adi, en_alt=False):
    # 09.12.2026: seçim değişince karttaki alanlar değişebilir (E-Fatura → Gönderim / Posta Kutusu): ağaç yeniden taranır
    cb = eleman('AXComboBox', kimlik_sonu)
    if cb is not None and deger(cb) == hedef:
        return
    try:
        _combo_sec(kimlik_sonu, hedef, adi, en_alt)
    finally:
        _unut()


def _combo_sec(kimlik_sonu, hedef, adi, en_alt=False):
    # en_alt: hedef listenin son seçeneği (E-Fatura → "E Arşiv İnternet"): liste açılıp End + Enter ile doğrudan seçilir
    # (16.11.2026, kullanıcı isteği: tek tek gezmesin); tutmazsa tek tek gezmeye düşer
    cb = eleman('AXComboBox', kimlik_sonu)
    if not cb:
        hata('Cari kartta "%s" kutusu bulunamadı' % adi)
    gorulen = [deger(cb)]
    if gorulen[0] == hedef:
        return
    if en_alt:
        # Bir önceki metin kutusu odaktayken ilk tıklama listeyi açmayabiliyor (End o kutuya gidiyordu): liste açılana kadar tıkla
        # 08.12.2026 (kullanıcı: "birkaç kere boş seçiyor, sonra tek tek buluyor"): liste görünür görünmez End'e basılıyordu;
        # klavye odağı listeye geçmeden End boşa gidiyor, Enter en üstteki BOŞ satırı seçiyordu. Artık liste açılınca kısa
        # beklenir, End'den sonra odaktaki satır okunur: hedef değilse Enter'a basılmaz, liste Esc ile kapatılıp yeniden denenir.
        # Odaktaki satır okunamıyorsa (UIA vermezse) eski davranış: Enter.
        def liste_acik():
            return any(not re.search(r'SCF\d{4}|^DİA', bas_ or '') for bas_, _h in pencere_listesi()[:3])
        # 08.12.2026 (3., DİA'da denendi, kullanıcı izniyle, kart kaydedilmedi): E-Fatura listesi en çok 10 satır gösteriyor,
        # "E Arşiv İnternet" görünen alanın altında (seçenekler: -, E Fatura Temel/Ticari/HKS/Kamu/Enerji/Tıbbi/Yatırım
        # Teşvik/İDİS, E Arşiv Normal, E Arşiv İnternet). Fareyle açılan listede End işlemiyor; UIA ile kapalı kutuya odak da
        # verilemiyor. Liste UIA "Expand" ile açılınca End + Enter "E Arşiv İnternet"i seçiyor (4 denemede 4: boştan ve doludan).
        # Harfle arama "E Arşiv Normal"e gidiyor: kullanılmaz. Önce bu yol, tutmazsa aşağıdaki eski yollar.
        for deneme in range(3):
            cb = eleman('AXComboBox', kimlik_sonu)
            if not cb:
                delay(0.5)
                continue
            try:
                one()
                cb.expand()
            except Exception:
                delay(0.5)
                continue
            delay(0.8)
            tus('end')
            delay(0.4)
            tus('enter')
            delay(0.6)
            v = deger(eleman('AXComboBox', kimlik_sonu))
            if v == hedef:
                return
            log.push('  (cari kartta %s: açıp End sonrası "%s" çıktı, yeniden deneniyor)' % (adi, v))
        v = gorulen[0]
        for deneme in range(3):
            cb = eleman('AXComboBox', kimlik_sonu)
            if not cb or not konum(cb) or not boyut(cb):
                delay(0.5)
                continue
            p, b = konum(cb), boyut(cb)
            tikla(p[0] + b[0] - 8, p[1] + b[1] / 2)
            acildi = False
            for _ in range(8):
                delay(0.2)
                if liste_acik():
                    acildi = True
                    break
            if not acildi:
                continue
            delay(0.4)   # odak listeye geçsin
            tus('end')
            satir = ''
            for _ in range(6):
                delay(0.15)
                o = odaktaki()
                satir = str((ad(o) if o else '') or '').strip()
                if satir == hedef:
                    break
            if satir and satir != hedef:
                log.push('  (cari kartta %s: End sonrası "%s" seçili, Enter basılmadı, yeniden deneniyor)' % (adi, satir))
                if liste_acik():
                    kendi_esc()
                delay(0.5)
                continue
            tus('enter')
            delay(0.6)
            v = deger(eleman('AXComboBox', kimlik_sonu))
            if v == hedef:
                return
        log.push('  (cari kartta %s: en alttaki seçenek "%s" çıktı, tek tek aranıyor)' % (adi, v))
        gorulen.append(v)
    # 08.12.2026: bir "aşağı" basışı tutmayınca değer aynı kalıyor, "listenin sonu" sanılıp HKS'de duruluyordu (E Arşiv
    # İnternet daha aşağıda). Aynı değer art arda 3 kez gelmeden liste bitti sayılmaz.
    for tur in range(2):
        ayni = 0
        for adim in range(30):
            cb = eleman('AXComboBox', kimlik_sonu)
            if not cb or not konum(cb) or not boyut(cb):   # 08.12.2026: kutu bir an okunamayınca TypeError veriyordu
                delay(0.5)
                continue
            p, b = konum(cb), boyut(cb)
            tikla(p[0] + b[0] - 8, p[1] + b[1] / 2)
            delay(0.6)
            tus('home' if tur == 1 and adim == 0 else 'down')
            delay(0.25)
            tus('enter')
            delay(0.5)
            v = deger(eleman('AXComboBox', kimlik_sonu))
            if v == hedef:
                return
            if v == gorulen[-1] and not (tur == 1 and adim == 0):
                ayni += 1
                if ayni >= 3:
                    break   # listenin sonu: ikinci turda baştan
                continue
            ayni = 0
            gorulen.append(v)
    hata('Cari kartta %s kutusunda "%s" seçilemedi (görülenler: %s)' % (adi, hedef, ', '.join(str(x) for x in dict.fromkeys(gorulen))))


def ucretli_sorguya_hayir():
    # VKN/TC sorgusu TÜRMOB/GİB üzerinden ÜCRETLİ ("0.5 e-Fatura kontör"): böyle bir soru açılırsa her zaman Hayır
    for _ in range(4):
        w_, mt = acik_soru()
        if w_ is None or not re.search(r'kontör|ücretlendir|TÜRMOB', mt, re.I):
            return
        h = next((c for c in hepsi(w_, lambda c, r: r == 'AXButton') if 'Hayır' in (ad(c) or '')), None)
        if h:
            bas(h)
        else:
            kendi_esc()
        log.push('  (ücretli VKN/TC sorgusu sorusuna Hayır denildi)')
        delay(0.8)


TURMOB_SORU = re.compile(r'TÜRMOB|kontör|ücretlendir', re.I)


def turmob_sorgula(kurulus, numara):
    """Kurumsal yeni cari (24.11.2026, kullanıcı kararı): Vergi Numarası / TC yanındaki TÜRMOB sorgu düğmesine (btn_TnbVKN /
    btn_TnbTCKN) basılır, "her TÜRMOB sorgunuz 1 e-Fatura kontör olarak ücretlendirilecektir" sorusuna Evet denir. DİA kartı
    sorgu sonucuyla doldurur (24.11.2026 denendi, Technica: Ünvan MEHMET YALÇIN, Vergi No, Vergi Dairesi ESKİŞEHİR VERGİ DAİRESİ
    BAŞKANLIĞI, Adres 1-2, Şehir, İlçe). Sorgu hata verirse (Erdal 17: "HATA OLUŞTU … Mükellefin Faaliyet Durumu: Terk") ya da
    alanlar boş kalırsa Kontrol atılır (kart çağıranda kaydedilmeden kapatılır). Dönüş: dolan alanlar."""
    w = kart() or hata('Cari Kart ekranı açık değil')
    ad_sonu = 'btn_TnbVKN' if kurulus else 'btn_TnbTCKN'
    dug = eleman('AXButton', ad_sonu)
    if not dug:
        raise Kontrol('TÜRMOB sorgu düğmesi (%s) bulunamadı; cari elle açılmalı' % ad_sonu)
    w_, mt = acik_soru()
    if w_ is None or not TURMOB_SORU.search(mt):
        one()
        bas(dug)
    soru = None
    for _ in range(40):
        delay(0.25)
        w_, mt = acik_soru()
        if w_ is not None and TURMOB_SORU.search(mt):
            soru = w_
            break
    if soru is None:
        raise Kontrol('TÜRMOB sorgusunun onay sorusu gelmedi (%s)' % (mt[:120] if mt else 'pencere yok'))
    evet = next((c for c in hepsi(soru, lambda c, r: r == 'AXButton') if 'Evet' in (ad(c) or '')), None)
    if not evet:
        hayir_bas(soru)
        raise Kontrol('TÜRMOB sorusunda Evet düğmesi bulunamadı')
    bas(evet)
    log.push('  (TÜRMOB sorgusu yapıldı: %s %s — 1 kontör)' % ('VKN' if kurulus else 'TC', numara))
    hata_metni = ''
    q = {}
    # 02.12.2026 (Mustafa Furkan Keskineğe HB-4337380012, sitedeki kesim 3-4 dk "takıldı"): bekleme tur sayısıyla değil saatle
    # sınırlı (en çok TURMOB_BEKLE_SN); alanlar kartın TEK taramasıyla okunur (önceden tur başına 8 tam tarama). TÜRMOB yalnız
    # vergi dairesini boş bırakırsa diğerleri dolduktan TURMOB_VD_BEKLE_SN sonra devam edilir (vergi dairesi pazaryerinden seçilir).
    bas_ = time.monotonic()
    vd_bos = None
    while time.monotonic() - bas_ < TURMOB_BEKLE_SN:
        delay(0.25)
        w_, mt = acik_soru()
        if w_ is not None and mt and mt not in ('Uyarı',) and not TURMOB_SORU.search(mt) and not re.match(r'^DIAApp', mt):
            hata_metni = re.sub(r'\s+', ' ', mt)
            t = next((c for c in hepsi(w_, lambda c, r: r == 'AXButton') if re.search(r'Tamam|OK', ad(c) or '')), None)
            if t:
                bas(t)
            else:
                kendi_esc()
            delay(0.8)
            break
        if time.monotonic() - bas_ < 2:
            continue
        q = turmob_alanlari()
        if q['unvan'] and q['vergiDairesi'] and q['il']:
            delay(0.8)   # kalan alanlar da dolsun
            break
        if q['unvan'] and q['il'] and q['ilce']:
            vd_bos = vd_bos or time.monotonic()
            if time.monotonic() - vd_bos >= TURMOB_VD_BEKLE_SN:
                break
        else:
            vd_bos = None
    q = turmob_alanlari()
    if hata_metni:
        m = re.sub(r'^.*?\]\s*', '', hata_metni) if ']' in hata_metni else hata_metni
        raise Kontrol('TÜRMOB sorgusu: %s' % m[:200])
    eksik = turmob_eksikleri(q, kurulus)
    # 02.12.2026 (kullanıcı kararı, Mustafa Furkan Keskineğe HB-4337380012): TÜRMOB firmayı bulup yalnız vergi dairesini boş
    # bırakabiliyor. O zaman Kontrol atılmaz; vergi dairesi çağıranda pazaryerinin verdiğinden DİA listesinden seçilir.
    if eksik and eksik != ['vergi dairesi']:
        raise Kontrol('TÜRMOB sorgusu sonuç döndürmedi (boş: %s)' % ', '.join(eksik))
    log.push('  TÜRMOB: %s · VKN %s · %s · %s/%s' % (q['unvan'], q['vkn'] or '-', q['vergiDairesi'] or '(vergi dairesi boş)', q['il'], q['ilce']))
    return q


TURMOB_BEKLE_SN = 25      # TÜRMOB sonucunun karta dolması için en uzun bekleme
TURMOB_VD_BEKLE_SN = 3    # ünvan/şehir/ilçe doldu, vergi dairesi boş: bu kadar daha beklenir


def turmob_alanlari():
    # TÜRMOB'un doldurduğu alanlar, Cari Kart'ın tek taramasıyla (eleman/etiketli_kutu ile aynı kural: kimliği bu adla biten ilk
    # eleman; etiketli alan = etiketin hizasında, sağındaki ilk metin kutusu)
    q = {'unvan': '', 'vkn': '', 'vergiDairesi': '', 'il': '', 'ilce': ''}
    w = kart()
    if not w:
        return q
    kutular, bul = [], {}
    adlar = ('txt_Unvan', 'txt_VergiNumarasi', 'lbl_VergiDairesi', 'lbl_FaturaAdresiSehir', 'lbl_FaturaAdresiIlce')

    def topla(c, r):
        if r == 'AXTextField':
            kutular.append(c)
        if r in ('AXTextField', 'AXStaticText'):
            k = kimlik(c)
            for a in adlar:
                if k.endswith(a) and (r == 'AXStaticText') == a.startswith('lbl_'):
                    bul.setdefault(a, c)
        return False
    hepsi(w, topla)
    yer = [(c, konum(c)) for c in kutular]

    def etiketli(a):
        e = bul.get(a)
        lp, lb = (konum(e), boyut(e)) if e else (None, None)
        if not lp or not lb:
            return ''
        aday = sorted((p[0], i) for i, (c, p) in enumerate(yer) if p and abs(p[1] - lp[1]) < 6 and p[0] > lp[0] + lb[0] - 2)
        return str(deger(yer[aday[0][1]][0]) or '').strip() if aday else ''
    q['unvan'] = str(deger(bul['txt_Unvan']) or '').strip() if 'txt_Unvan' in bul else ''
    q['vkn'] = re.sub(r'\D', '', str(deger(bul['txt_VergiNumarasi']) or '')) if 'txt_VergiNumarasi' in bul else ''
    q['vergiDairesi'] = etiketli('lbl_VergiDairesi')
    q['il'] = etiketli('lbl_FaturaAdresiSehir')
    q['ilce'] = etiketli('lbl_FaturaAdresiIlce')
    return q


def turmob_eksikleri(q, kurulus):
    eksik = [a for a, v in (('ünvan', q['unvan']), ('vergi dairesi', q['vergiDairesi']), ('şehir', q['il']), ('ilçe', q['ilce'])) if not v]
    if kurulus and not q['vkn']:
        eksik.append('vergi numarası')
    return eksik


def turmob_vergi_dairesi_tamamla(q, kb, pazar_ad):
    """TÜRMOB vergi dairesini boş bıraktıysa pazaryerinin verdiği vergi dairesi DİA'nın listesinden seçilir (vergi_dairesi_yaz:
    seçilen ad aranan adla başlamalı). Pazaryeri vermediyse ya da DİA'da bulunamazsa Kontrol: kart kaydedilmez, kesilmez."""
    if q.get('vergiDairesi'):
        return q
    vd = ' '.join(str((kb or {}).get('vergiDairesi') or '').split())
    if not vd:
        raise Kontrol('TÜRMOB vergi dairesini boş bıraktı, %s da vergi dairesi vermedi' % pazar_ad)
    try:
        secilen = vergi_dairesi_yaz(vd, q.get('il') or '')
    except Hata as e:
        raise Kontrol('TÜRMOB vergi dairesini boş bıraktı; %s\'daki "%s" DİA\'da seçilemedi (%s)' % (pazar_ad, vd, e))
    log.push('  (TÜRMOB vergi dairesini boş bıraktı; %s\'daki "%s" seçildi: %s)' % (pazar_ad, vd, secilen))
    q['vergiDairesi'] = secilen
    return q


def tur_karari(ty, dia, dia_ad):
    """Kurumsal fatura türü (24.11.2026, kullanıcı kuralı). ty: Trendyol isEInvoiceAvailable (True/False/None), dia: DİA'ya göre
    e-fatura mükellefi mi. Çelişkide Kontrol (kesilmez); Trendyol bilgi vermediyse DİA esas. Dönüş: e-fatura mı (STC)."""
    if ty is True and not dia:
        raise Kontrol('Trendyol "e-fatura mükellefi" diyor ama %s yok' % dia_ad)
    if ty is False and dia:
        raise Kontrol('Trendyol "e-fatura mükellefi değil" diyor ama %s var' % dia_ad)
    if ty is None:
        log.push('  (Trendyol e-fatura bilgisi vermedi; DİA\'ya göre %s)' % ('e-fatura mükellefi → STC' if dia else 'e-fatura mükellefi değil → ETC'))
    return bool(dia)


def vergi_dairesi_yaz(vd, il=''):
    # Vergi Dairesi arama kutusu: ad yazılıp Tab; DİA "KARESİ VERGİ DAİRESİ" gibi tam adı getirir (23.11.2026'da denendi:
    # Karesi, Fatih, Ziyapaşa, Köse bulundu; Finike, Isparta bulunamadı). Bulunamazsa kart kaydedilmez.
    # 23.11.2026: "TİRE" tek başına bulunamadı (TİREBOLU gibi birden çok eşleşme olabilir). Trendyol'daki ad sadeleştirilir
    # ("Balçova VD" → BALÇOVA), sonra sırayla "<AD> VERGİ DAİRESİ", "<AD>", "<AD> MAL MÜDÜRLÜĞÜ" denenir. Gelen tam ad
    # aranan adla BAŞLAMALI (TİRE ararken TİREBOLU kabul edilmez).
    once = kart_durum()
    ad_ = buyuk(vd)
    ad_ = re.sub(r'\b(VERGİ\s+DAİRESİ\s*MÜDÜRLÜĞÜ|VERGİ\s+DAİRESİ|MAL\s+MÜDÜRLÜĞÜ|V\.\s*D\.?|VD\.?)\s*$', '', ad_).strip(' .-')
    ad_ = ' '.join(ad_.split()) or buyuk(vd)
    # "Konya beyşehir" gibi başında il adı olanlarda ilsiz hali de denenir (BEYŞEHİR)
    koklar = [ad_]
    if il and len(ad_.split()) > 1 and ad_.split()[0] == buyuk(il):
        koklar.append(' '.join(ad_.split()[1:]))
    denenecek = list(dict.fromkeys(a for k in koklar for a in (k + ' VERGİ DAİRESİ', k, k + ' MAL MÜDÜRLÜĞÜ')))
    kok_of = {a: k for k in reversed(koklar) for a in (k + ' VERGİ DAİRESİ', k, k + ' MAL MÜDÜRLÜĞÜ')}
    for aranan in denenecek:
        e = etiketli_kutu('lbl_VergiDairesi') or hata('Cari kartta Vergi Dairesi alanı bulunamadı')
        p, b = konum(e), boyut(e)
        tikla(p[0] + min(30, b[0] / 2), p[1] + b[1] / 2)
        delay(0.4)
        tus('a', 'ctrl')
        yapistir(aranan)
        delay(0.4)
        tus('tab')
        delay(1.8)
        # Birden çok eşleşmede DİA seçim listesi açabiliyor (pencere "DIAApp3"): seçim yapılmaz, Esc ile kapatılır
        w_, mt = acik_soru()
        if w_ is not None and re.match(r'^DIAApp', mt or ''):
            kendi_esc()
            delay(0.6)
        v = str(deger(etiketli_kutu('lbl_VergiDairesi')) or '').strip()
        if v and re.match(re.escape(kok_of[aranan]) + r'(\s|$)', buyuk(v)):
            if aranan != denenecek[0]:
                log.push('  (vergi dairesi "%s" olarak bulundu: %s)' % (aranan, v))
            return v
    hata('Vergi dairesi "%s" DİA\'da bulunamadı (denenen: %s)%s; bu firmanın carisini elle açın' % (
        vd, ', '.join(denenecek), ' (İlgili Kayıt Bulunamadı)' if kullanici_bulunamadi_mesaji(once) else ''))


def posta_kutusu_sec(zorunlu=True):
    # zorunlu=False: hiç seçenek yoksa '' döner (firma DİA'nın e-fatura listesinde yok); birden çok seçenek yine hata
    # "E Fatura Temel" seçilince Posta Kutusu (urn:mail:…) DİA'nın kendi e-fatura kullanıcı listesinden gelir (ücretsiz;
    # 23.11.2026'da Değirmenci Hafriyat ve Baki Arslan için denendi: tek seçenek). Tek seçenek değilse kart kaydedilmez.
    gorulen = []
    for adim in range(6):
        cb = eleman('AXComboBox', 'cmb_EFaturaPK') or hata('Cari kartta e-fatura Posta Kutusu alanı bulunamadı')
        p, b = konum(cb), boyut(cb)
        tikla(p[0] + b[0] - 8, p[1] + b[1] / 2)
        delay(0.6)
        tus('down')
        delay(0.25)
        tus('enter')
        delay(0.5)
        v = str(deger(eleman('AXComboBox', 'cmb_EFaturaPK')) or '').strip()
        if gorulen and v == gorulen[-1]:
            break
        gorulen.append(v)
    secenek = [x for x in dict.fromkeys(gorulen) if x.lower().startswith('urn:mail:')]
    if not secenek and not zorunlu:
        return ''
    if len(secenek) != 1:
        hata('E-fatura posta kutusu belirlenemedi (seçenekler: %s); bu firmanın carisini elle açın' % (', '.join(dict.fromkeys(gorulen)) or 'yok'))
    son = str(deger(eleman('AXComboBox', 'cmb_EFaturaPK')) or '').strip()
    if son != secenek[0]:
        hata('E-fatura posta kutusu seçilemedi (alanda "%s")' % son)
    log.push('  (e-fatura posta kutusu: %s)' % son)
    return son


def kaydetmeden_kapat():
    if not kart():
        return True
    v = eleman('AXButton', 'btn_Vazgec')
    one()
    if v:
        bas(v)
    else:
        kendi_esc()
    for _ in range(16):
        q = pencere(r'Değişiklik kaydedilmedi')
        if q:
            t = next((c for c in hepsi(q, lambda c, r: r == 'AXButton') if (ad(c) or '').strip() == 'Tamam'), None)
            if t:
                bas(t)
            else:
                tus('enter')
        if not kart():
            break
        delay(0.25)
    delay(0.8)
    return not kart()


def adres_metni(cb):
    # Rehberdeki örnek gibi: "<MAHALLE> <ADRES> <İLÇE>/<İL> TÜRKİYE <POSTA KODU>"
    parca = [cb.get('adres') or '', '%s/%s' % (cb.get('ilce') or '', cb.get('il') or ''), 'TÜRKİYE', cb.get('postaKodu') or '']
    return buyuk(' '.join(x for x in parca if x and x != '/'))


def eksik_bilgi(o):
    cb = o.get('cariBilgi') or {}
    kb = o.get('kurumsalBilgi') or {}
    eksik = [ad_ for ad_, v in (('ad-soyad', o.get('isim')), ('e-posta', o.get('eposta')), ('adres', cb.get('adres')), ('il', cb.get('il')),
                                ('ilçe', cb.get('ilce')), ('TC', cb.get('tc') if not kb else 'var')) if not str(v or '').strip()]
    if kb:
        vkn = re.sub(r'\D', '', str(kb.get('vkn') or ''))
        if not kb.get('unvan'):
            eksik.append('firma adı')
        if len(vkn) not in (10, 11):
            eksik.append('VKN/TC (10 ya da 11 hane)')
        if len(vkn) == 10 and not kb.get('vergiDairesi'):
            eksik.append('vergi dairesi')
    if not cb:
        return 'siparişte fatura adresi bilgisi yok (listeyi yeniden çekin)'
    return ', '.join(eksik)


def cari_ekle(o, kaydet=True):
    """o: Trendyol siparişi (isim, eposta, cariBilgi). Dönüş: eklenen cari kodu. Hata olursa kart KAYDEDİLMEDEN kapatılır.
    kaydet=False: deneme — bütün alanlar doldurulup kontrol edilir, sonra kaydetmeden kapatılır (dönüş: okunan alanlar)."""
    # 09.12.2026: kart ağacı önbelleği yalnız bu iş süresince açık; adım süreleri günlüğe yazılır (hangi adım yavaş görülsün)
    _ON.update(acik=True, liste=None, durum=None)
    SURE.clear()
    SURE['_'] = time.monotonic()
    try:
        return _cari_ekle(o, kaydet)
    finally:
        _ON.update(acik=False, liste=None, durum=None)
        if len(SURE) > 1:
            adim('kaydet' if kaydet else 'son')
            log.push('  (cari kartı süre: %.0f sn  [%s])' % (sum(v for k, v in SURE.items() if k != '_'),
                                                         ', '.join('%s %.1f' % (k, v) for k, v in SURE.items() if k != '_')))


SURE = {}


def adim(ad_):
    # Önceki adımdan bu yana geçen süre ad_ adına eklenir
    t = time.monotonic()
    SURE[ad_] = SURE.get(ad_, 0) + t - SURE.get('_', t)
    SURE['_'] = t


def _cari_ekle(o, kaydet=True):
    eksik = eksik_bilgi(o)
    if eksik:
        hata('Yeni cari açılamadı, eksik bilgi: ' + eksik)
    cb = o['cariBilgi']
    unvan, eposta, tc = buyuk(o['isim']), str(o['eposta']).strip(), re.sub(r'\D', '', cb['tc'])
    # Kurumsal (yalnız Trendyol, 23.11.2026, kullanıcı kuralları): VKN 11 hane → TC'dir, "2 Şahıs" kartı, TC alanına yazılır;
    # 10 hane → "1 Kuruluş" kartı, Vergi Numarası + Vergi Dairesi. E-fatura mükellefi → "E Fatura Temel" + DİA'nın kendi
    # listesinden gelen posta kutusu (urn:mail:…; tek seçenek olmalı); değilse eskisi gibi "E Arşiv İnternet" + E-Posta.
    # Vergi Numarası yanındaki sorgu düğmesine BASILMAZ: TÜRMOB/GİB sorgusu ücretli (0,5 kontör, 23.11.2026'da görüldü).
    kb = o.get('kurumsalBilgi') or {}
    kurulus = False
    vkn, vergi_dairesi, efatura = '', '', False
    no_ = str(o.get('siparisNo') or '')
    pazar_ad = 'Hepsiburada' if no_.startswith('HB-') else 'N11' if no_.startswith('N11-') else 'Pazarama' if no_.startswith('PZ-') else 'Koçtaş' if no_.startswith('KT-') else 'Trendyol'
    if kb:
        # 01.12.2026: Hepsiburada kurumsalı da açılır (aynı kurallar); 07.12.2026: N11 de (kullanıcı: "farkı kalmasın")
        if (o.get('pazar') or 'ty') not in ('ty', 'hb', 'n11', 'pz', 'kt'):   # 11.12.2026: Pazarama, Koçtaş
            hata('Kurumsal cari yalnız Trendyol, Hepsiburada, N11, Pazarama ve Koçtaş siparişlerinde açılır')
        unvan = buyuk(' '.join(str(kb['unvan']).split()))
        vkn = re.sub(r'\D', '', str(kb['vkn']))
        kurulus = len(vkn) == 10
        if not kurulus:
            tc = vkn
        vergi_dairesi = buyuk(' '.join(str(kb.get('vergiDairesi') or '').split()))
        efatura = bool(kb.get('eFatura'))
    tur_adi = 'Kuruluş' if kurulus else 'Şahıs'
    il, ilce, adres = buyuk(cb['il']), buyuk(cb['ilce']), adres_metni(cb)
    # Ödeme Planı platforma göre (17.11.2026: mevcut kartlarda Trendyol "TRENDYOL", Hepsiburada "HEPSİBURADA", N11 "N11")
    odeme_plani = cb.get('odemePlani') or 'TRENDYOL'
    if odeme_plani not in ('TRENDYOL', 'HEPSİBURADA', 'N11', 'PAZARAMA', 'KOÇTAŞ'):   # 11.12.2026: Koçtaş   # 11.12.2026: Pazarama (kullanıcı: DİA'da "PAZARAMA")
        hata('Yeni cari açılamadı: tanınmayan ödeme planı "%s"' % odeme_plani)
    if not kurulus and len(tc) != 11:
        hata('Yeni cari açılamadı: TC 11 haneli değil')
    liste = pencere(R_LISTE) or hata('Yeni cari için Cari Kart Listesi açık olmalı')
    if kart():
        hata('DİA\'da açık bir Cari Kart Bilgileri ekranı var; önce onu kapatın')
    # 1) Ekle → 2 Şahıs (kurumsal 10 haneli VKN: 1 Kuruluş)
    ekle = next((c for c in hepsi(liste, lambda c, r: r == 'AXButton') if (ad(c) or '').strip() == 'Ekle'), None)
    if not ekle:
        hata('Cari Kart Listesi\'nde Ekle düğmesi bulunamadı')
    # 23.11.2026: Ekle menüsünün öğeleri menü kapandıktan sonra da ağaçta eski konumlarıyla kalabiliyor; menü açılmadan eski
    # konuma tıklanıp kart açılmıyordu. Kart açılmazsa menü kapatılıp Ekle'ye fareyle yeniden basılır (en çok 3 kez).
    ep, eb = konum(ekle), boyut(ekle)
    for deneme in range(3):
        one()
        if deneme == 0:
            bas(ekle)
        else:
            tikla(ep[0] + eb[0] / 2, ep[1] + eb[1] / 2)
        delay(0.3)   # 09.12.2026: 0,8 idi; menü aşağıda 0,25 sn'de bir aranıyor
        menu = None
        for _ in range(12):
            for bas_, h in pencere_listesi()[:4]:
                ogeler = [c for c in hepsi(sar(h), lambda c, r: r == 'AXMenuItem') if re.search(tur_adi + '$', ad(c) or '')]
                if ogeler:
                    menu = ogeler[0]
            if menu:
                break
            delay(0.25)
        if not menu:
            continue
        p, b = konum(menu), boyut(menu)
        tikla(p[0] + b[0] / 2, p[1] + b[1] / 2)
        for _ in range(32):
            if kart():
                break
            delay(0.25)
        if kart():
            break
        kendi_esc()
        delay(0.5)
    if not kart():
        hata('Cari Kart Bilgileri (SCF1101) ekranı açılmadı (Ekle → %s)' % tur_adi)
    # 09.12.2026: sabit 1,5 sn yerine Türü kutusu ve önerilen cari kodu görünene kadar (en az 0,5, en çok ~2 sn)
    delay(0.5)
    for _ in range(6):
        if str(deger(eleman('AXTextField', 'key_CarikartKodu')) or '').strip() and eleman('AXComboBox', 'cmb_CariKayitTuru'):
            break
        _unut()
        delay(0.25)
    adim('kart-açılışı')
    try:
        # 2) Üst bilgiler
        combo_sec('cmb_CariKayitTuru', tur_adi, 'Türü')
        combo_sec('cmb_CarikartTipi', 'Alıcı', 'Cari Kart Tipi')
        combo_sec('cmb_Sube', 'MERKEZ', 'Şube')
        adim('üst-kutular')
        kod = str(deger(eleman('AXTextField', 'key_CarikartKodu')) or '').strip()
        if not re.match(r'^120\.03\.\d+$', kod):
            hata('Cari kodu beklenen 120.03.xxxxx biçiminde değil (DİA "%s" önerdi)' % kod)
        q = {}
        if kb:
            # Kurumsal (24.11.2026, kullanıcı kararı): numara yazılır, DİA'nın TÜRMOB sorgusu ÇALIŞTIRILIR (sorgu başına 1 e-Fatura
            # kontör). Ünvan, vergi numarası, vergi dairesi ve adres sorgudan gelir; Trendyol'daki "company" kullanılmaz.
            # Sorgu hata verir ya da boş dönerse kart kaydedilmeden kapatılır, sipariş KONTROL EDİLECEK olur.
            metin_yaz(('id', 'txt_VergiNumarasi' if kurulus else 'txt_TcKimlikNo'), vkn if kurulus else tc,
                      'Vergi Numarası' if kurulus else 'TC Kimlik No')
            tus('tab')
            delay(1.0)
            q = turmob_sorgula(kurulus, vkn if kurulus else tc)
            _unut()   # sorgu kartı doldurdu
            adim('türmob')
            if kurulus and q['vkn'] != vkn:
                raise Kontrol('TÜRMOB sorgusunun vergi numarası (%s) %s\'daki VKN ile (%s) aynı değil' % (q['vkn'], pazar_ad, vkn))
            q = turmob_vergi_dairesi_tamamla(q, kb, pazar_ad)
            if buyuk(q['unvan']) != unvan:
                log.push('  (ünvan TÜRMOB\'dan: "%s"; %s\'da yazılan: "%s")' % (q['unvan'], pazar_ad, unvan))
            unvan, il, ilce = q['unvan'], q['il'], q['ilce']
            metin_yaz(('id', 'txt_Eposta'), eposta, 'E-Posta')
        else:
            metin_yaz(('id', 'txt_Unvan'), unvan, 'Ünvan')
            metin_yaz(('id', 'txt_Eposta'), eposta, 'E-Posta')
            metin_yaz(('id', 'txt_TcKimlikNo'), tc, 'TC Kimlik No')
            ucretli_sorguya_hayir()   # bireyselde ücretli sorgu ASLA: soru açılırsa Hayır
        adim('ünvan-eposta-tc')
        pk = ''
        if kb:
            # Kurumsalda e-fatura bilgisi DİA'nın kendi e-fatura kullanıcı listesinden, TÜRMOB sorgusundan SONRA okunur
            # (24.11.2026 denendi: Erdal 17'de liste sorgudan önce de sonra da boş — mükellef "Terk"; Technica'da ikisinde de
            # urn:mail:defaultpk@outlook.com.tr). Trendyol ile çelişirse kesilmez (kullanıcı kuralı, 24.11.2026):
            #   Trendyol true + DİA listesi boş → KONTROL EDİLECEK;  Trendyol false + DİA listesi dolu → KONTROL EDİLECEK
            #   Trendyol bilgi yok (null) → DİA esas alınır, günlüğe yazılır;  ikisi aynı → kesilir
            combo_sec('cmb_EFaturaSenaryosu', 'E Fatura Temel', 'E-Fatura')
            delay(1.0)
            pk = posta_kutusu_sec(zorunlu=False)
            dia_efatura = bool(pk)
            efatura = tur_karari(kb.get('tyEFatura'), dia_efatura, 'DİA\'nın e-fatura (GİB) listesinde posta kutusu')
            kb['eFatura'] = efatura   # fatura serisi de buna göre (siparişin kendisi değişir)
        if efatura:
            pass
        elif kb:
            combo_sec('cmb_EFaturaSenaryosu', 'E Arşiv İnternet', 'E-Fatura', en_alt=True)
            combo_sec('cmb_GonderimSekli', 'E-Posta', 'Gönderim')
        else:
            combo_sec('cmb_EFaturaSenaryosu', 'E Arşiv İnternet', 'E-Fatura', en_alt=True)
            combo_sec('cmb_GonderimSekli', 'E-Posta', 'Gönderim')
        combo_sec('cmb_EFaturaTipi', 'Satış', 'E-Fatura Tipi')
        adim('e-fatura')
        # 3) 1 Fatura Adresi (kurumsalda adres TÜRMOB'dan geldi: dokunulmaz, yalnız okunur)
        sekme('1 Fatura Adresi')
        if q:
            adres = str(deger(eleman('AXTextField', 'txt_FaturaAdresiAdres1')) or '').strip()
            if not adres:
                raise Kontrol('TÜRMOB sorgusu adres getirmedi')
        else:
            metin_yaz(('id', 'txt_FaturaAdresiAdres1'), adres, 'Adres 1')
        ulke = str(deger(etiketli_kutu('lbl_FaturaAdresiUlke')) or '').strip()
        if buyuk(ulke) != 'TÜRKİYE':
            hata('Cari kartta Ülke "TÜRKİYE" değil ("%s")' % ulke)
        if not q:
            metin_yaz(('lbl', 'lbl_FaturaAdresiSehir'), il, 'Şehir')
            metin_yaz(('lbl', 'lbl_FaturaAdresiIlce'), ilce, 'İlçe')
        # A Kodlar → Sektörler zorunlu (DİA kaydı "Sektörler bilgisi girilmelidir" diye reddetti, 13.11.2026); mevcut Trendyol
        # carilerinde (ÖZLEM CAM ÜMÜR, AYGÜL AKDENİZ) "E". Gizli sekmedeki alanlar okunamadığı için burada doğrulanır.
        adim('adres')
        sekme('A Kodlar')
        arama_yaz(('lbl', 'lbl_Sektorler'), 'E', 'Sektörler')
        adim('sektör')
        # 4) B Diğer (son kontrol bu sekme açıkken yapılır)
        sekme('B Diğer')
        arama_yaz(('lbl', 'lbl_SatisElemani'), 'ET', 'Satış Elemanı')
        arama_yaz(('lbl', 'lbl_OdemePlani'), odeme_plani, 'Ödeme Planı')
        combo_sec('cmb_OntanimliFiyat', 'SATIŞ FİYATI DAHİL', 'Fiyat')
        adim('b-diğer')
        # Kaydetmeden önce hepsini yeniden oku (09.12.2026: önbellekten; tutmayan alan çıkarsa ağaç baştan taranıp bir kez
        # daha okunur, yine tutmazsa eskisi gibi kaydedilmez)
        yanlis = son_kontrol(unvan, eposta, kod, tur_adi, efatura, kurulus, vkn, tc, q, pk, adres, il, ilce, odeme_plani)
        if len(yanlis) > 1:   # '_' dışında anahtar: tutmayan alan var
            _unut()
            yanlis = son_kontrol(unvan, eposta, kod, tur_adi, efatura, kurulus, vkn, tc, q, pk, adres, il, ilce, odeme_plani)
        kontrol = yanlis.pop('_')
        adim('son-kontrol')
        if yanlis:
            hata('Cari kart kaydedilmeden önceki kontrolde tutmayan alanlar: ' + ', '.join(yanlis.values()))
        if not kaydet:
            sonuc = {k: v[0] for k, v in kontrol.items()}
            log.push('  (deneme: cari kartı dolduruldu, kaydedilmeden kapatılıyor)')
            kaydetmeden_kapat()
            return sonuc
    except Exception:   # 19.11.2026: önceden yalnız Hata; TypeError gibi beklenmeyen hatada yarım kart açık kalıyordu
        try:
            kapandi = kaydetmeden_kapat()
        except Exception:
            kapandi = False
        log.push('  (yeni cari kartı kaydedilmeden kapatıldı%s)' % ('' if kapandi else ' — KAPANMADI, DİA\'ya bakın'))
        raise
    return _kaydet(kod, unvan, il, ilce)


def son_kontrol(unvan, eposta, kod, tur_adi, efatura, kurulus, vkn, tc, q, pk, adres, il, ilce, odeme_plani):
    # Dönüş: {'_': kontrol, alan: 'alan ("okunan")', ...} — '_' dışında anahtar varsa tutmayan alan var
    if True:
        kontrol = {'Ünvan': (deger(eleman('AXTextField', 'txt_Unvan')), unvan), 'E-Posta': (deger(eleman('AXTextField', 'txt_Eposta')), eposta),
                   'Kodu': (deger(eleman('AXTextField', 'key_CarikartKodu')), kod),
                   'Türü': (deger(eleman('AXComboBox', 'cmb_CariKayitTuru')), tur_adi), 'Tipi': (deger(eleman('AXComboBox', 'cmb_CarikartTipi')), 'Alıcı'),
                   'E-Fatura': (deger(eleman('AXComboBox', 'cmb_EFaturaSenaryosu')), 'E Fatura Temel' if efatura else 'E Arşiv İnternet'),
                   'E-Fatura Tipi': (deger(eleman('AXComboBox', 'cmb_EFaturaTipi')), 'Satış'),
                   'Fiyat': (deger(eleman('AXComboBox', 'cmb_OntanimliFiyat')), 'SATIŞ FİYATI DAHİL'),
                   'Satış Elemanı': (deger(etiketli_kutu('lbl_SatisElemani')), 'ET'), 'Ödeme Planı': (deger(etiketli_kutu('lbl_OdemePlani')), odeme_plani)}
        if kurulus:
            kontrol['Vergi Numarası'] = (deger(eleman('AXTextField', 'txt_VergiNumarasi')), vkn)
        else:
            kontrol['TC'] = (deger(eleman('AXTextField', 'txt_TcKimlikNo')), tc)
        if q:
            kontrol['Vergi Dairesi'] = (deger(etiketli_kutu('lbl_VergiDairesi')), q['vergiDairesi'])
        if efatura:
            kontrol['Posta Kutusu'] = (deger(eleman('AXComboBox', 'cmb_EFaturaPK')), pk)
        else:
            kontrol['Gönderim'] = (deger(eleman('AXComboBox', 'cmb_GonderimSekli')), 'E-Posta')
        kontrol['Adres 1'] = (deger(eleman('AXTextField', 'txt_FaturaAdresiAdres1')), adres)
        kontrol['Şehir'] = (deger(etiketli_kutu('lbl_FaturaAdresiSehir')), il)
        kontrol['İlçe'] = (deger(etiketli_kutu('lbl_FaturaAdresiIlce')), ilce)
        sonuc = {k: '%s ("%s")' % (k, v[0]) for k, v in kontrol.items() if str(v[0] or '').strip() != v[1]}
        sonuc['_'] = kontrol
        return sonuc


def _kaydet(kod, unvan, il, ilce):
    # 5) Kaydet. Buradan sonra kart kaydolmuş olabilir: hata olursa ekran olduğu gibi bırakılır
    k = eleman('AXButton', 'btn_Kaydet') or hata('Cari kartta Kaydet düğmesi bulunamadı')
    # Durum çubuğunda önceki bir "kodlu «Cari Kart» eklenmiştir" mesajı kalmış olabilir (19.11.2026): Kaydet'ten önceki metin
    # not edilir; aynı metin yeni kayıt onayı sayılmaz (kod öneriyle aynıysa sayılır)
    try:
        durum_once = durum(pencere(R_LISTE)) or ''
    except Exception:
        durum_once = ''
    one()
    bas(k)
    eklendi = None
    # Uyarı çıkar çıkmaz yakalanır (16.11.2026, kullanıcı isteği: Tamam'a beklemeden bassın): 0,1 sn'de bir bakılır
    t_son = time.time() + 20
    while time.time() < t_son:
        delay(0.1)
        w_, mt = acik_soru()
        if w_ is not None:
            if re.match(r'^Hata', mt):
                hata('Yeni cari KAYDEDİLMEDİ, DİA hata verdi: "%s" (Cari Kart ekranı açık bırakıldı)' % mt)
            if TC_UYARI.search(mt):
                tamam_bas(w_)
                log.push('  (cari kayıtta TC uyarısına Tamam denildi: "%s")' % mt[:120])
                delay(0.2)
                continue
            if not mt or mt == 'Uyarı':
                continue   # metin henüz gelmedi
            if EFATURA_KAYITLI.search(mt):
                # 23.11.2026 (Demaz Sigorta): Trendyol'un verisinde e-fatura bilgisi yoktu ama firma GİB'de e-fatura kayıtlı;
                # DİA kayıtta "E-Arşiv ile devam etmek istediğinize emin misiniz?" diye sordu. Hayır denir, kart E Fatura Temel
                # + posta kutusuna çevrilip yeniden kaydedilir; fatura da STC kesilir. Bireyselde kart kaydedilmeden kapatılır.
                # Kayıttan önce DİA'nın e-fatura listesine bakıldığı için (yukarıda) normalde gelmez. Gelirse: Hayır, kart
                # kaydedilmeden kapatılır, sipariş atlanır (kartı soru açıkken çevirmek denendi, çalışmadı: 23.11.2026)
                hayir_bas(w_)
                delay(0.8)
                try:
                    kapandi = kaydetmeden_kapat()
                except Exception:
                    kapandi = False
                hata('DİA bu müşteriyi e-fatura kayıtlı gösteriyor ama posta kutusu seçilemedi; yeni cari kaydedilmedi%s. Cariyi DİA\'da elle açın' % (
                    '' if kapandi else ' (Cari Kart ekranı KAPANMADI, DİA\'ya bakın)'))
            hata('Yeni cari kaydedilirken DİA uyarı verdi: "%s" (Cari Kart ekranı açık bırakıldı)' % mt)
        if not kart():
            # 15.12.2026 (Akın Mazı): TC uyarısı açılırken kart penceresi görünmez oluyor; durum çubuğunda bir önceki
            # carinin "eklenmiştir" mesajı (DİA'nın önerdiği kodla aynı) yeni kayıt sanıldı, uyarı açık kaldı, kesim durdu.
            # Artık: soru penceresi açıksa beklenir ve yalnız DEĞİŞEN durum çubuğu metni yeni kayıt sayılır.
            w2_, _m2 = acik_soru()
            if w2_ is not None:
                continue
            dm = durum(pencere(R_LISTE)) or ''
            m = re.search(r'«([\d.]+)» kodlu «Cari Kart» eklenmiştir', dm)
            if m and dm != durum_once:
                eklendi = m.group(1)
                break
    if not eklendi:
        if kart():
            hata('Yeni cari kaydedilemedi: Cari Kart ekranı kapanmadı (açık bırakıldı)')
        hata('Yeni cari kaydının onayı ("kodlu «Cari Kart» eklenmiştir") görülmedi; Cari Kart Listesi\'nde %s / %s kontrol edin' % (kod, unvan))
    # Kayıttan sonra geç gelen TC uyarısı açık kalmasın (15.12.2026)
    t2 = time.time() + 1.0
    while time.time() < t2:
        delay(0.1)
        w_, mt = acik_soru()
        if w_ is not None and TC_UYARI.search(mt or ''):
            tamam_bas(w_)
            log.push('  (kayıttan sonra gelen TC uyarısına Tamam denildi: "%s")' % mt[:120])
            break
    log.push('  YENİ CARİ: %s · %s · %s/%s' % (eklendi, unvan, il, ilce))
    return eklendi
