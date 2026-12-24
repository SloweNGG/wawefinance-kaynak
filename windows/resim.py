# WaweFinance for DİA (Windows): stok kartlarına toplu resim ekleme.
# kaynak_mac/dia_fatura.js "stok kartlarına toplu resim ekleme" bölümünün aktarımı (nedenler ve tarihler orada).
# Kullanıcı DİA'da Stok-Malzeme Listesi'ni (SCF2300) açıp filtreler. Uygulama tabloyu okur, Resim Sayısı boş olan
# sıradaki satırı bulur ve ona tıklar: Değiştir → kartın Stok Kodu beklenen kod mu → adı filtreyle uyuyor mu → Resim kutusu
# → Resim Listeleme ekranında sayaç "0 / 0" ise ilk kareye çift tık → dosya penceresinde yol → Kaydet → resim kartta
# görünüyor mu → kartta Kaydet.
# Mac'te elemanlar sabit sırayla (uiElements[28]...) bulunuyordu; burada adla bulunur (Windows'taki sıra bilinmiyor).
import os
import re
import time

import ortak
from ortak import hata, s, log
from dia_ekran import (delay, pencere, pencere_adlari, pencere_listesi, sar, rol, ad, deger, cocuklar, konum, boyut, bas, tara, hepsi, durum,
                       tablo_satir_elemanlari, one, yaz, yapistir, odaktaki, tus, tikla, kaydir, eleman_tikla, esc_mi, kendi_esc,
                       bolge_koyu_sayisi, PV)

R_LISTE = r'SCF2300'          # Stok-Malzeme Listesi
R_KART = r'SCF2101'           # Stok Kart Bilgileri
R_RESIM = r'S[İI]S5700'       # Resim Listeleme Ekranı
R_DOSYA = r'Resim Dosyasını Seçiniz|Aç$|^Open$'   # dosya seçme penceresi (Windows'ta başlığı "Aç" olabilir)


def on_pencere():
    a = pencere_adlari()
    return a[0] if a else ''


def onde(desen):
    return bool(re.search(desen, on_pencere()))


def r_bekle(desen, sn):   # desene uyan pencere en öne gelene kadar bekler
    for _ in range(int(sn * 5)):
        if onde(desen):
            return True
        delay(0.2)
    return False


def r_govde():
    # Öndeki DİA penceresi (başlığı arama deseni olarak kullanılmaz: "[SCF2101]" köşeli parantezli)
    l = pencere_listesi()
    return sar(l[0][1]) if l else None


def r_dugme_bul(adi):
    g = r_govde()
    return tara(g, {'d': lambda c, r: r == 'AXButton' and (ad(c).strip() == adi or re.sub(r'^\[[^\]]+\]\s*', '', ad(c)).strip() == adi)}).get('d') if g else None


def r_dugme(adi):
    b = r_dugme_bul(adi)
    if not b:
        hata('"%s" düğmesi bulunamadı (%s)' % (adi, on_pencere()))
    bas(b)


def r_kaydet():
    # Kaydet bazen ekran bilgisinden düşüyor: yanındaki düğmeye göre konumundan gerçek tıklama
    for _ in range(10):
        b = r_dugme_bul('Kaydet')
        if b:
            bas(b)
            return
        delay(0.3)
    for komsu_ad in ('Görünüm Değiştir', 'Kaydet & Yeni'):
        k = r_dugme_bul(komsu_ad)
        if k:
            p, z = konum(k), boyut(k)
            tikla(p[0] - PV('kaydetKomsuAralik', 2) - PV('kaydetGenislik', 96) / 2, p[1] + z[1] / 2)
            return
    hata('"Kaydet" düğmesi bulunamadı (%s)' % on_pencere())


def r_sayac_oku():
    # Resim Listeleme ekranındaki "n / m" sayacı ve onu taşıyan 6 karelik alan
    g = r_govde()
    if not g:
        return None
    for grup in hepsi(g, lambda c, r: r == 'AXGroup'):
        for c in cocuklar(grup):
            v = str(deger(c) or ad(c) or '')
            if re.match(r'^\d+ / \d+$', v):
                return {'sayac': v, 'g': grup}
    return None


def r_durum_bekle(desen, sn):
    for _ in range(int(sn * 5)):
        g = r_govde()
        if g and re.search(desen, durum(g) or ''):
            return True
        delay(0.2)
    return False


def r_hata_kapat():
    d = pencere(r'^Hata')
    b = tara(d, {'t': lambda c, r: r == 'AXButton' and 'Tamam' in ad(c)}).get('t') if d else None
    if b:
        bas(b)
    else:
        tus('enter')
    for _ in range(15):
        if not onde(r'^Hata'):
            break
        delay(0.2)
    delay(0.4)


# ---- liste tablosu ----
def r_malzemeler():
    w = pencere(R_LISTE)
    return tara(w, {'m': lambda c, r: ad(c) == 'Malzemeler'}).get('m') if w else None


def r_tablolar():
    # [sonuç tablosu, filtre satırı tablosu] (boya göre)
    m = r_malzemeler() or pencere(R_LISTE)
    tb = hepsi(m, lambda c, r: r == 'AXTable') if m else []
    if not tb:
        return None, None
    boy = [(boyut(c) or [0, 0])[1] for c in tb]
    sonuc = tb[max(range(len(tb)), key=lambda i: boy[i])]
    filtre = tb[min(range(len(tb)), key=lambda i: boy[i])] if len(tb) > 1 else None
    return sonuc, filtre


def r_filtre_metinleri():
    _, f = r_tablolar()
    satir = tablo_satir_elemanlari(f) if f else []
    return [ad(h) or deger(h) for h in cocuklar(satir[0])] if satir else []


def r_grup_adi():
    # Filtre satırına yazılan metin (ör. "İNOX İMBUS CİVATA HB"): raporda grup adı. "0" gibi sayı filtreleri grup adı değil.
    n = [x for x in r_filtre_metinleri() if x and str(x).strip() and not re.match(r'^[\d.,\s<>=-]+$', str(x))]
    return ' · '.join(re.sub(r'\s+', ' ', str(x)).strip().replace('i', 'İ').upper() for x in n) or 'Filtresiz liste'


def r_sayi_filtresi_var():
    # Filtre satırında sayı filtresi var mı (ör. Resim Sayısı'na "0"): resim eklenen satır listeden düşer
    return any(x and re.match(r'^[\d.,\s<>=-]+$', str(x)) and re.search(r'\d', str(x)) for x in r_filtre_metinleri())


# Sütunlar konumla eşlenir: başlık satırında "Resim Sayısı" ve "Kart Kodu"/"Stok Kodu" başlıklarının x'i.
# Mac'te en soldaki sütun Resim Sayısı, ikincisi Kart Kodu idi; başlık okunamazsa bu sıra kullanılır.
def _sutun_x(tablo):
    x = {}
    for c in cocuklar(tablo):
        if rol(c) == 'AXColumn':
            for h in [c] + cocuklar(c):
                a = ad(h).strip()
                p = konum(h)
                if p and re.match(r'^Resim Say', a):
                    x['resim'] = p[0]
                if p and re.match(r'^(Kart|Stok) Kodu$', a):
                    x['kod'] = p[0]
                if p and p[0] > 0 and re.match(r'^(Açıklama|Stok Adı|Adı)$', a):   # ürün adı sütunu
                    x['ad'] = p[0]
    return x


def r_tablo_oku():
    t, _ = r_tablolar()
    if not t:
        hata('Stok-Malzeme Listesi tablosu okunamadı')
    tp, ts = konum(t), boyut(t)
    sx = _sutun_x(t)
    ust, alt = tp[1] + 2, tp[1] + ts[1] - 24
    satirlar = []
    for i, r in enumerate(tablo_satir_elemanlari(t)):
        rp = konum(r)
        y = rp[1] if rp and rp[1] > 0 else None
        h = [(konum(c), ad(c) or deger(c) or '') for c in cocuklar(r)]
        h = sorted([x for x in h if x[0]], key=lambda x: x[0][0])
        if y is None and h:
            y = h[0][0][1]
        kayit = {'i': i, 'kod': None, 'resim': '', 'y': y, 'gorunur': y is not None and ust <= y <= alt}
        if sx.get('resim') is not None and sx.get('kod') is not None:
            for p, v in h:
                if abs(p[0] - sx['resim']) < 8:
                    kayit['resim'] = v
                if abs(p[0] - sx['kod']) < 8:
                    kayit['kod'] = v or None
        elif len(h) > 1:
            kayit['resim'], kayit['kod'] = h[0][1], h[1][1] or None
        kayit['bos'] = bool(h) and not kayit['kod'] and all(not v for _, v in h)
        satirlar.append(kayit)
    return {'satirlar': satirlar, 'tp': tp, 'ts': ts}


def r_kaydir(adim):
    t, _ = r_tablolar()
    p, b = konum(t), boyut(t)
    kaydir(p[0] + b[0] / 2, p[1] + b[1] / 2, adim)


def resim_var(r):
    v = str(r.get('resim') or '').replace(',', '.')
    try:
        return bool(v) and float(v) > 0
    except ValueError:
        return False


def r_siradakini_sec(ilerleme, islenen):
    # Sıradaki resimsiz satırı bulur, gerekirse kaydırır, tıklayıp seçer. {i, kod} ya da None (listenin sonu)
    ayni, once_gorunen = 0, ''
    for deneme in range(80):
        esc_mi()
        t = s(r_tablo_oku)
        S = t['satirlar'] if t else []
        hedef, bilinmeyen = None, None
        # Kayıttan sonra DİA listeyi yeniliyor; o sırada tablo boş/yarım okunur (28.10.2026)
        if len(S) <= ilerleme['bas']:
            delay(0.6)
            if deneme < 8:
                continue
            return None
        for i in range(ilerleme['bas'], len(S)):
            r = S[i]
            if r['bos'] or (r['kod'] and (islenen.get(r['kod']) or resim_var(r))):
                ilerleme['bas'] = i + 1
                continue
            if not r['kod']:
                bilinmeyen = i
                break
            hedef = r
            break
        if hedef and hedef['gorunur']:
            tikla(t['tp'][0] + PV('listeTiklamaX', 300), hedef['y'] + PV('listeSatirOrtasi', 11))
            return {'i': hedef['i'], 'kod': hedef['kod']}
        gorunen = [r['i'] for r in S if r['gorunur']]
        if not hedef and bilinmeyen is None:
            return None
        ilk = gorunen[0] if gorunen else 0
        son = gorunen[-1] if gorunen else 0
        aranan = hedef['i'] if hedef else bilinmeyen
        imza = ','.join(map(str, gorunen))
        if imza == once_gorunen:
            ayni += 1
            if ayni >= 5:
                return None
            delay(0.6)
        else:
            ayni = 0
        once_gorunen = imza
        if aranan > son:
            r_kaydir(-min(10, -(-(aranan - son) // 3) + 1))
        elif aranan < ilk:
            r_kaydir(min(10, -(-(ilk - aranan) // 3) + 1))
        else:
            delay(0.5)
    hata('Sıradaki satıra kaydırılamadı')


# ---- önce bütün listeyi tara, sonra kartları koduyla bul (05.11.2026) ----
# Windows'ta DİA tabloda yalnız ekrandaki ~28 satırı veriyor; aşağıdakiler kaydırmadan görünmüyor. Bu yüzden önce liste
# baştan sona kaydırılıp bütün kodlar sırayla okunur, sonra her resimsiz kart koduyla aranıp gerekirse ona kaydırılır.
def r_gorunenler():
    t = s(r_tablo_oku)
    return t, ([r for r in t['satirlar'] if r['gorunur'] and r['kod']] if t else [])


def r_listeyi_tara():
    # [(kod, resim_var)] — listedeki sırayla
    one()
    r_kaydir(40)
    delay(0.5)
    sira, resimli = [], {}
    once, ayni = None, 0
    for _ in range(500):
        esc_mi()
        t, G = r_gorunenler()
        for r in (t['satirlar'] if t else []):
            k = r['kod']
            if not k:
                continue
            if k not in resimli:
                sira.append(k)
            resimli[k] = resim_var(r)
        imza = ','.join(r['kod'] for r in G)
        if imza == once:
            ayni += 1
            if ayni >= 2:
                break
        else:
            ayni = 0
        once = imza
        r_kaydir(-6)
    return [(k, resimli[k]) for k in sira]


def r_kodu_sec(kod, sira_no):
    # Kodu listede bulur (gerekirse kaydırır), liste durulunca satırına tıklar. 'secildi' | 'resimli' | None (listede yok)
    hedef = sira_no.get(kod, 0)
    once, ayni = None, 0
    for _ in range(80):
        esc_mi()
        t, G = r_gorunenler()
        if not t:
            delay(0.6)
            continue
        r = next((x for x in G if x['kod'] == kod), None)
        if r:
            if resim_var(r):
                return 'resimli'
            # Kayıttan sonra DİA listeyi yenileyip kaydırabiliyor: satırın yeri iki okumada aynı olmalı
            delay(0.7)
            t2, G2 = r_gorunenler()
            r2 = next((x for x in G2 if x['kod'] == kod), None)
            if not r2 or r2['y'] != r['y']:
                continue
            tikla(t2['tp'][0] + PV('listeTiklamaX', 300), r2['y'] + PV('listeSatirOrtasi', 11))
            delay(0.4)
            return 'secildi'
        bilinen = [sira_no[x['kod']] for x in G if x['kod'] in sira_no]
        imza = ','.join(x['kod'] for x in G)
        if imza == once:
            ayni += 1
            if ayni >= 3:
                return None
            delay(0.6)
        else:
            ayni = 0
        once = imza
        if not bilinen or hedef > max(bilinen):
            r_kaydir(-4)
        elif hedef < min(bilinen):
            r_kaydir(4)
        else:
            return None   # sırası ekrandaki aralıkta ama satır yok: listeden düşmüş (ör. Resim Sayısı 0 filtresi)
    return None


# ---- tek kart ----
def r_karti_ac():
    for _ in range(3):
        if onde(r'^Hata'):
            r_hata_kapat()
        r_dugme('Değiştir')
        for _ in range(50):
            if onde(R_KART):
                return True
            if onde(r'^Hata'):
                break
            delay(0.2)
        if not onde(r'^Hata'):
            break
        r_hata_kapat()   # "Seçili kayıt yok": satır seçimi tutmamış, çağıran yeniden seçer
        return False
    hata('Stok kartı açılmadı')


def r_isim_filtreleri():
    # Filtre satırında yalnız ad sütunlarına yazılmış metinler: Kart Kodu ve Resim Sayısı sütunlarındakiler sayılmaz
    # (11.11.2026: Kart Kodu'na "CM", Adı'na "inox civata" yazıldı; "CM" kart adında aranınca hiçbir kart uymadı).
    t, f = r_tablolar()
    satir = tablo_satir_elemanlari(f) if f else []
    if not satir:
        return None
    # 18.11.2026: Adı'na "POP PERÇİN", Grup Kodu Açıklama'ya "BAĞ" yazıldı; "BAĞ" kart adında aranınca hiçbir kart uymadı.
    # Ürün adı (Açıklama) sütunu bulunursa yalnız onun filtresi sayılır; diğer sütunların filtresini DİA zaten uyguluyor.
    sx = _sutun_x(t) if t else {}
    disla = [x for x in (sx.get('kod'), sx.get('resim')) if x is not None]
    metinler = []
    for h in cocuklar(satir[0]):
        v = str(ad(h) or deger(h) or '').strip()
        p = konum(h)
        if not v or re.match(r'^[\d.,\s<>=-]+$', v):
            continue
        if sx.get('ad') is not None:
            if p and abs(p[0] - sx['ad']) < 8:
                metinler.append(v)
            continue
        if p and any(abs(p[0] - x) < 8 for x in disla):
            continue
        metinler.append(v)
    return metinler


def r_filtre_kelimeleri(grup):
    if not grup or grup == 'Filtresiz liste':
        return []
    isim = s(r_isim_filtreleri)
    kaynak = ' '.join(isim) if isim is not None else ' '.join(grup.split(' · '))
    return [k for k in re.split(r'\s+', _tr_buyuk(re.sub(r'[%*?]', ' ', kaynak))) if k and not re.match(r'^[\d.,<>=-]+$', k)]


def _tr_buyuk(v):
    return str(v).replace('i', 'İ').replace('ı', 'I').upper()


def r_isim_uyar(kelimeler):
    # Açık stok kartının metin alanlarından biri bütün kelimeleri içeriyor mu (adı "Açıklama" alanında; alan adına güvenilmez)
    g = r_govde()
    degerler = [_tr_buyuk(deger(c)) for c in hepsi(g, lambda c, r: r == 'AXTextField')] if g else []
    return any(all(k in v for k in kelimeler) for v in degerler if v)


def r_stok_kodu():
    g = r_govde()
    if not g:
        return ''
    e = tara(g, {'k': lambda c, r: r == 'AXTextField' and ad(c) == 'Stok Kodu'}).get('k')
    if e:
        return deger(e) or ''
    # Adsız alan: "Stok Kodu" yazısının sağındaki ilk metin kutusu
    et = tara(g, {'e': lambda c, r: r == 'AXStaticText' and (ad(c) or deger(c)).strip() == 'Stok Kodu'}).get('e')
    p = konum(et) if et else None
    if not p:
        return ''
    aday, ax = None, 1e9
    for c in hepsi(g, lambda c, r: r == 'AXTextField'):
        q = konum(c)
        if q and abs(q[1] - p[1]) < 8 and p[0] < q[0] < ax:
            aday, ax = c, q[0]
    return deger(aday) if aday else ''


def r_resim_kutusu():
    # Kart ekranındaki Resim kutusu: "Resim" yazısı ve altındaki resim elemanı
    g = r_govde()
    if not g:
        return None, None
    etiket = tara(g, {'e': lambda c, r: r == 'AXStaticText' and (ad(c) or deger(c)).strip() == 'Resim'}).get('e')
    # Yalnız "Resim" yazısının altındaki resim elemanı: Windows'ta pencerenin sol altında başka bir AXImage (simge) de var (05.11.2026)
    e = konum(etiket) if etiket else None
    eb = boyut(etiket) if etiket else None
    kutu = None
    if e and eb:
        for c in hepsi(g, lambda c, r: r == 'AXImage'):
            p, z = konum(c), boyut(c)
            if p and z and z[0] > 80 and z[1] > 80 and e[1] <= p[1] <= e[1] + 60 and p[0] < e[0] + eb[0] and p[0] + z[0] > e[0]:
                kutu = c
                break
    return etiket, kutu


def r_resim_gorunuyor(etiket, kutu):
    # Resim kutusunda resim görünüyor mu (Mac 28.10.2026): boş kutu düz beyaz, resimli kutuda 361 örnekten ~90 koyu
    p, z = (konum(kutu), boyut(kutu)) if kutu else (None, None)
    if not p or not z:
        e = konum(etiket) if etiket else None
        if not e:
            return None
        p, z = [e[0], e[1] + PV('resimKutusuUst', 17)], PV('resimKutusuBoyut', [200, 273])
    one()
    koyu = bolge_koyu_sayisi(p[0] + 8, p[1] + 8, z[0] - 16, z[1] - 16)
    return None if koyu is None else koyu >= 5


def r_resim_bekle(etiket, kutu, sn):
    for _ in range(int(sn * 2)):
        g = r_resim_gorunuyor(etiket, kutu)
        if g is not False:
            return g
        delay(0.5)
    return False


def _dosya_kutusu():
    o = odaktaki()
    try:
        return str(o.get_value() if o else '') or ''
    except Exception:
        try:
            return o.window_text() or ''
        except Exception:
            return ''


def r_dosya_sec(yol_):
    # Windows dosya penceresi: tam yolu panodan tek seferde yapıştırır (harf harf yazmak harf kaçırmaya açık, 05.11.2026),
    # kutuda yolun aynısı var mı okur; tutmazsa bir kez daha yapıştırır, yine tutmazsa harf harf yazar. Sonra Enter.
    one()
    for deneme in range(3):
        tus('a', 'ctrl')
        delay(0.2)
        if deneme < 2:
            yapistir(yol_)
        else:
            yaz(yol_)
        delay(0.4)
        v = _dosya_kutusu()
        if not v or v.strip() == yol_:   # okunamıyorsa (boş) yapıştırılana güvenilir; Enter sonrası pencere kapanmazsa çağıran yakalar
            break
        log.push('Dosya yolu kutuda farklı çıktı ("%s"), yeniden yapıştırılıyor' % v)
    # Yol yapıştırılınca Windows yol öneri listesi açılıyor; Enter o listeye gidip dosya penceresi açık kalabiliyordu
    # (11.11.2026, "dosya seçilemedi"). Pencerenin "Aç" düğmesine (kimliği 1) doğrudan basılır; bulunamazsa Enter.
    delay(0.3)
    b = _ac_dugmesi()
    if b:
        bas(b)
    else:
        tus('enter')
    delay(1.5)


def _ac_dugmesi():
    d = pencere(r'Resim Dosyasını Seçiniz') or pencere(r'^Aç$') or pencere(r'^Open$')
    if not d:
        return None
    adaylar = hepsi(d, lambda c, r: r == 'AXButton' and (ad(c) or '').replace('&', '') in ('Aç', 'Open'))
    for c in adaylar:
        try:
            if c.element_info.automation_id == '1':
                return c
        except Exception:
            pass
    return adaylar[0] if adaylar else None


def karta_resim_ekle(beklenen, yol_, kelimeler):
    esc_mi()
    if not r_karti_ac():
        return {'tekrar': True}
    delay(0.8)
    kod = ''
    for _ in range(15):
        kod = r_stok_kodu()
        if kod:
            break
        delay(0.3)
    if kod != beklenen:   # tıklama başka satıra denk geldi: hiçbir şeye dokunmadan çık, yeniden seçilsin
        r_dugme('Vazgeç')
        r_bekle(R_LISTE, 10)
        return {'tekrar': True, 'kod': kod}
    if kelimeler and not r_isim_uyar(kelimeler):
        r_dugme('Vazgeç')
        r_bekle(R_LISTE, 10)
        return {'kod': kod, 'eklendi': False, 'isimUymuyor': True, 'mesaj': 'atlandı (isim filtreyle uyuşmuyor)'}
    etiket, kutu = r_resim_kutusu()
    if kutu:
        def kutu_tikla():
            eleman_tikla(kutu)
    else:
        p = konum(etiket) if etiket else None
        b = boyut(etiket) if etiket else None
        if not p or not b:
            hata(kod + ': Resim kutusu bulunamadı')

        def kutu_tikla():
            tikla(p[0] + b[0] / 2, p[1] + PV('resimKutusuTiklama', 130))
    kutu_tikla()
    if not r_bekle(R_RESIM, 6):
        kutu_tikla()
        if not r_bekle(R_RESIM, 8):
            hata(kod + ': Resim ekranı açılmadı')
    # Sayaç ("0 / 0") ekran açıldıktan biraz sonra geliyor; okunamazsa tablodaki "Resim Sayısı boş" bilgisine güven
    sy = None
    for _ in range(20):
        delay(0.3)
        sy = r_sayac_oku()
        if sy:
            break
    if sy and sy['sayac'] != '0 / 0':   # kartta gerçekten resim var
        r_dugme('Vazgeç')
        r_bekle(R_KART, 10)
        delay(0.5)
        r_dugme('Vazgeç')
        r_bekle(R_LISTE, 10)
        return {'kod': kod, 'eklendi': False, 'mesaj': 'atlandı (zaten resim var: %s)' % sy['sayac']}
    alan = sy['g'] if sy else None
    gp, gs = (konum(alan), boyut(alan)) if alan else (None, None)
    if not gp or not gs:
        w = r_govde()
        gp, gs = konum(w), boyut(w)
        gp = [gp[0] + PV('resimAlaniSol', 66), gp[1] + PV('resimAlaniUst', 153)]
        gs = PV('resimAlaniBoyut', [1633, 667])
    tikla(gp[0] + gs[0] / 6, gp[1] + gs[1] / 4, 2)   # ilk kareye çift tık
    if not r_bekle(R_DOSYA, 8):
        hata(kod + ': dosya seçme penceresi açılmadı')
    delay(0.6)
    esc_mi()
    r_dosya_sec(yol_)
    if onde(R_DOSYA):
        tus('enter')
    for _ in range(25):
        if not onde(R_DOSYA):
            break
        delay(0.2)
    if onde(R_DOSYA):
        kendi_esc()
        delay(0.5)
        kendi_esc()
        hata('%s: dosya seçilemedi (%s)' % (kod, yol_))
    # Yüklendi: sayaç "1 / 1"; sayaç okunamıyorsa Boyut alanında "1260 x 1296" gibi bir değer
    yuklendi = False
    for _ in range(30):
        sy2 = r_sayac_oku()
        if sy2:
            yuklendi = sy2['sayac'] == '1 / 1'
        else:
            g = r_govde()
            yuklendi = bool(g) and any(re.match(r'^\d+ x \d+$', str(deger(c) or '')) for c in hepsi(g, lambda c, r: r == 'AXTextField'))
        if yuklendi:
            break
        delay(0.3)
    if not yuklendi:
        hata(kod + ': resim yüklenmedi (Resim ekranı açık bırakıldı, kaydedilmedi)')
    esc_mi()
    r_kaydet()
    if not r_bekle(R_KART, 10):
        hata(kod + ': Resim ekranı kaydedilip kapanmadı')
    onay = r_durum_bekle(r'Resimler başarıyla güncellenmiştir', 5)
    # Kartı kaydetmeden önce resim kutuda görünmeli; görünmezse kaydetmeden çıkılır, kart yeniden denenir
    etiket, kutu = r_resim_kutusu()
    gorunur = r_resim_bekle(etiket, kutu, 12)
    if gorunur is False:
        hata(kod + ': resim kartta görünmedi, kart kaydedilmedi')
    if gorunur is None and not onay and not r_durum_bekle(r'Resimler başarıyla güncellenmiştir', 8):
        hata(kod + ': resim kaydı onaylanmadı, kart kaydedilmedi')
    delay(0.8)
    r_kaydet()
    if not r_bekle(R_LISTE, 12):
        hata(kod + ': stok kartı kaydedilip kapanmadı')
    ok = r_durum_bekle('«' + re.escape(kod) + '» kodlu «Stok Kartı» değiştirilmiştir', 6)
    return {'kod': kod, 'eklendi': True, 'mesaj': 'resim eklendi' if ok else 'resim eklendi (durum çubuğu onayı görülmedi)'}


def r_listeye_don():
    # Bir kartta takılınca kaydetmeden listeye döner. Tanımadığı bir pencere çıkarsa dokunmaz, False döner.
    for _ in range(8):
        w = on_pencere()
        if re.search(R_LISTE, w):
            return True
        if re.search(r'^Hata', w):
            r_hata_kapat()
        elif re.search(R_DOSYA, w):
            kendi_esc()
            delay(0.8)
        elif re.search(R_RESIM, w):
            s(r_dugme, 'Vazgeç')
            r_bekle(R_KART, 6)
            delay(0.5)
        elif re.search(R_KART, w):
            s(r_dugme, 'Vazgeç')
            r_bekle(R_LISTE, 8)
            delay(0.5)
        else:
            return False
    return onde(R_LISTE)


def resim_ekle(yol_, grup, kelimeler, ustten, durdur_mu):
    # Döngü (Mac'teki resimEkleBaslat'ın DİA kısmı). durdur_mu(): kullanıcı durdurdu mu. Dönüş: özet sözlüğü
    # ustten: eski mod seçimi; yeni düzende (önce bütün listeyi tara) kullanılmıyor, uyumluluk için duruyor
    log.push('Resim ekleme: %s · %s' % (grup, yol_))
    yapilan = atlanan = tekrar = 0
    islenen = {}
    durdu_mesaj, durduruldu, esc_ile, son_kod = '', False, False, ''
    kontrol_turu, kart_hata, hatali_kartlar, ustuste_hata, isim_uymayan = False, {}, [], 0, 0
    try:
        # Önce bütün liste kaydırılarak okunur; resimsiz kartlar sırayla, koduyla bulunarak işlenir. Resmi olanlar atlandığı için
        # yarıda kalan bir iş yeniden başlatılınca kendiliğinden kaldığı yerden devam eder. Sonda liste bir kez daha taranır.
        kalan, sira_no = [], {}
        while True:
            if not kalan:
                log.push(('Kontrol: liste baştan sona yeniden taranıyor' if kontrol_turu else 'Liste baştan sona taranıyor'))
                liste = r_listeyi_tara()
                sira_no = {k: i for i, (k, _) in enumerate(liste)}
                kalan = [k for k, v in liste if not v and not islenen.get(k)]
                log.push('Listede %d kart var, %d tanesi resimsiz%s' % (len(liste), len(kalan), '' if kalan else ' — eklenecek kart kalmadı'))
                log.yaz()
                if not kalan:
                    break
                kontrol_turu = True
            kod = kalan[0]
            durum_ = r_kodu_sec(kod, sira_no)
            if durum_ != 'secildi':
                kalan.pop(0)
                islenen[kod] = True
                log.push('%s %s: %s' % (time.strftime('%H:%M:%S'), kod, 'zaten resim var, atlandı' if durum_ == 'resimli' else 'listede bulunamadı, atlandı'))
                continue
            sec = {'kod': kod}
            try:
                r = karta_resim_ekle(sec['kod'], yol_, kelimeler)
            except ortak.Hata as e:
                if e.esc:
                    raise
                log.push('%s %s: hata, yeniden denenecek (%s)' % (time.strftime('%H:%M:%S'), sec['kod'], e))
                log.yaz()
                ustuste_hata += 1
                if ustuste_hata >= 3:
                    hata('3 kartta üst üste hata: %s' % e)
                delay(1)
                if not r_listeye_don():
                    hata('%s — listeye dönülemedi (%s)' % (e, on_pencere()))
                kart_hata[kod] = kart_hata.get(kod, 0) + 1
                if kart_hata[kod] >= 2:
                    islenen[kod] = True
                    hatali_kartlar.append(kod)
                    kalan.pop(0)
                tekrar = 0
                delay(1.5)
                continue
            if r.get('tekrar'):   # seçim tutmadı ya da başka satır açıldı: liste durulsun, aynı kart yeniden seçilir
                tekrar += 1
                delay(1.5)
                if tekrar > 3:
                    kart_hata[kod] = kart_hata.get(kod, 0) + 1
                    if kart_hata[kod] >= 2:
                        islenen[kod] = True
                        hatali_kartlar.append(kod)
                        kalan.pop(0)
                    log.push('%s satırı seçilemedi%s%s' % (kod, ' (açılan kart: %s)' % r['kod'] if r.get('kod') else '',
                                                            ', atlandı' if islenen.get(kod) else ', yeniden denenecek'))
                    tekrar = 0
                continue
            ustuste_hata = 0
            tekrar = 0
            if kalan and kalan[0] == kod:
                kalan.pop(0)
            islenen[kod] = True
            son_kod = r['kod']
            log.push('%s %s: %s' % (time.strftime('%H:%M:%S'), r['kod'], r['mesaj']))
            log.yaz()
            if r.get('eklendi'):
                yapilan += 1
                ortak.resim_rapora_ekle(grup, r['kod'], os.path.basename(yol_))
            else:
                atlanan += 1
            if r.get('isimUymuyor'):
                isim_uymayan += 1
                if isim_uymayan >= 3 and not yapilan:
                    hata('İlk 3 kartın adı filtreyle uyuşmadı ("%s"). Filtreyi ürün adı sütununa yazdığınızdan emin olun' % ' '.join(kelimeler))
            if durdur_mu():
                durduruldu = True
                break
    except ortak.Hata as e:
        if e.esc:
            durduruldu = esc_ile = True
            log.push('Esc ile durduruldu')
        else:
            durdu_mesaj = str(e)
            log.push('DURDU: %s' % e)
    except Exception as e:   # beklenmeyen (UIA) hata: yine de raporla
        durdu_mesaj = '%s: %s' % (type(e).__name__, e)
        log.push('DURDU: ' + durdu_mesaj)
    if hatali_kartlar:
        log.push('Eklenemeyen kartlar (elle bakın): ' + ', '.join(hatali_kartlar))
    log.push('Bitti: %d karta resim eklendi%s' % (yapilan, ', %d kart atlandı' % atlanan if atlanan else ''))
    log.yaz()
    if durdu_mesaj:
        d = 'Durdu: %s — DİA ekranını kontrol edin, sonra yeniden başlatabilirsiniz.' % durdu_mesaj
    elif durduruldu:
        d = ('Esc ile durduruldu' if esc_ile else 'İsteğiniz üzerine durduruldu') + (' (son tamamlanan kart: %s)' % son_kod if son_kod else '') + \
            ". DİA'da açık kalan bir ekran varsa kontrol edin."
    else:
        d = 'Tamamlandı.'
    if hatali_kartlar:
        d += ' Eklenemeyen kartlar (elle bakın): ' + ', '.join(hatali_kartlar)
    return {'grup': grup, 'eklenen': yapilan, 'atlanan': atlanan, 'durum': d}
