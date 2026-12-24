# WaweFinance for DİA: e-arşiv faturalarının (ETC) PDF'ini DİA'nın E-Arşiv Giden Kutusu'ndan alıp siparişle karşılaştırma
# (04.12.2026, kullanıcı: "dia dan bütün faturaları toplu pdf olarak e arşiv giden kutusundan otomatik olarak alalım entegratöre
# göndermeden ... dia daki pdflerdeki rakamlarla bizim sistemdeki rakamlarla karşılaştırsın"). E-arşivleri entegratöre
# kullanıcı KENDİSİ gönderiyor; bu adım hatayı gönderimden ÖNCE yakalamak için.
#
# DİA akışı (04.12.2026 gerçek denemede doğrulandı, ETC3096–3098): Favori Ekranlar → "E-Arşiv Giden Kutusu" [EFA2000]
#   Sekme "1 Gönderilecek Faturalar" (entegratöre gönderilmemiş) ya da "2 Giden Kutusu" (gönderilmiş):
#   tablonun üstündeki süzgeç satırında Fatura No hücresine numara → tek satır kalır → Fatura No hücresine TEK tık (çift tık
#   faturayı açar) → o satırın seçildiği okunur → Space (satır başlığı ">" olur) → Diğer → tam adı "P PDF Kaydet" olan öğe
#   → "E-Fatura" kaydetme penceresi: dosya adı kutusuna tam yol → Kaydet → "İndirilen PDF dosyası açılsın mı?" Hayır.
#   DİA kaydedince işareti kendisi kaldırır. Toplu seçimde DİA hepsini TEK PDF'e yazıyor; burada her fatura ayrı alınır
#   (her PDF'te tek fatura olsun, karışmasın). Sonda süzgeçler kullanıcının bıraktığı haline döner.
# ENTEGRATÖRE GÖNDER, YAZDIR, HIZLI YAZDIR, AKTARILANLARI SİL ve Diğer menüsündeki başka hiçbir öğeye ASLA basılmaz (düğmeler
# kimlik ve tam adla seçilir). Faturada hiçbir şey değişmez. Beklenmeyen bir pencere/sayı görülürse durulur.
#
# PDF'ler Masaüstü\E-Arşiv Faturalar\<Pazaryeri>\<fatura no>.pdf (+ Drive yedeği "WaweFinance Faturalar\E-Arşiv\<Pazaryeri>").
# Kurumsal "E-Ticaret Kurumsal Faturalar" klasörüne KONMAZ: o klasör pazaryerine fatura yükleme sayfasında taranıyor.
import os
import re
import time

import ortak

log = ortak.log
KLASOR = os.path.join(ortak.MASAUSTU, 'E-Arşiv Faturalar')
ALT_KLASORLER = ('Trendyol', 'Hepsiburada', 'N11', 'Pazarama', 'Koçtaş')
DOSYA = 'earsiv_pdf.json'
SURUM = 1
EN_COK = 60                     # bir seferde en çok bu kadar fatura
# 05.12.2026 (kullanıcı: "e arşivdeki faturaların tümünü karşılaştır ... daha önce yaptığımı anlayıp hali hazırda olan pdflere
# baksın"): "Tümünü karşılaştır"da bu kadar faturaya bakılır; klasörde PDF'i olanlar DİA'ya gidilmeden yeniden karşılaştırılır,
# yalnız PDF'i olmayanlar DİA'dan EN_COK'luk parçalar halinde toplu alınır.
TUMU_EN_COK = 400
PDF_BEKLE_SN = 300   # DİA'nın PDF'i yazması için en çok bekleme (09.12.2026: 150 fatura ~130 sn sürdü)
# 09.12.2026 (kullanıcı: "sayıyı bilmeden 337 yazıyor ... kaç taneyse öyle göstersin"): tam taramada Gönderilecek'te kaç
# e-arşiv olduğu tarama bitince belli olur. ILERLEME[0](bulunan, bitti_mi) her parçadan sonra çağrılır (uygulama siteye yazar).
ILERLEME = [None]
FNO = re.compile(r'^ETC\d{13}$')
SEKMELER = (('1 Gönderilecek Faturalar', 'tbl_Gonderilecekler', 'gonderilecek'), ('2 Giden Kutusu', 'tbl_Gidenler', 'giden'))
MENU_ADI = 'P PDF Kaydet'
PAZAR_YAZISI = {'Hepsiburada': 'HEPSİBURADA', 'Trendyol': 'TRENDYOL', 'N11': 'N11', 'Pazarama': 'PAZARAMA', 'Koçtaş': 'KOÇTAŞ'}
# Bu tarihten önce kesilen faturaların notunda sipariş no yoktu (karsilastir.ACIKLAMA_BASLANGIC ile aynı)
NOT_BASLANGIC = '24.11.2026'
_SIRA = {'hata': 0, 'uyari': 1, 'ok': 2, 'yok': 3}


class Dur(ortak.Hata):
    pass


# ---------------------------------------------------------------- kayıtlar
def kayitlar():
    return ortak.json_oku(ortak.yol(DOSYA)) or {}


def _kaydet(yeni):
    k = kayitlar()
    k.update(yeni)
    if len(k) > 5000:   # dosya büyümesin: en yeni 5000 sipariş kalır
        for n in sorted(k, key=lambda n: str(k[n].get('zamanS') or ''))[:len(k) - 5000]:
            k.pop(n, None)
    ortak.json_yaz(ortak.yol(DOSYA), k)


def sade(no):
    return re.sub(r'^(HB|N11|PZ|KT|T)-', '', str(no or ''))


def pazar_adi(no):
    no = str(no or '')
    return 'Hepsiburada' if no.startswith('HB-') else 'N11' if no.startswith('N11-') else 'Pazarama' if no.startswith('PZ-') else 'Koçtaş' if no.startswith('KT-') else 'Trendyol'


def hedef_yol(fno, pazar, klasor=None):
    return os.path.join(klasor or KLASOR, pazar if pazar in ALT_KLASORLER else 'Diğer', fno + '.pdf')


# ---------------------------------------------------------------- PDF okuma
def _tl(s):
    return ortak.kurus_oku(s) if s else None


# 09.12.2026: bazı stoklarda (YEN10000 eldiven) DİA "Birim" sütununu BOŞ basıyor ("… 3.00  3,00  56,94 TL"); birim zorunluyken
# satır hiç okunmuyor, "kalemler okunamadı" yanlış alarmı çıkıyordu. Birim artık isteğe bağlı (rakamla başlamaz).
_KALEM = re.compile(
    r'^\s*(\d{1,3})\s+(.+?)\s+([\d.]+,\d{2,4})(?:\s+([^\d\s%]\S*))?\s+([\d.]+,\d{2,4})\s*TL'
    r'(?:\s+%\s*([\d.]+,\d{2})\s+([\d.]+,\d{2})\s*TL)?'          # iskonto oranı ve tutarı (çoğunlukla boş)
    r'\s+%\s*([\d.]+,\d{2})\s+([\d.]+,\d{2})\s*TL'               # KDV oranı ve tutarı
    r'(?:\s+([\d.]+,\d{2})\s*TL)?\s*$', re.M)                     # mal hizmet tutarı


def _sayi(s):
    try:
        return float(str(s).replace('.', '').replace(',', '.'))
    except ValueError:
        return None


def oku(yol):
    """E-arşiv PDF'inden okunanlar. Dönüş: {'faturaNolar', 'faturaNo', 'ad', 'eposta', 'tckn', 'kalemler': [{ad, adet, birim
    (KDV hariç, kuruş), kdvOran, kdvK, tutarK}], 'malHizmetK', 'kdvK', 'odenecekK', 'siparisNo', 'pazar', 'ettn', 'tarih', 'sayfa'}
    ya da {'hata': ...}"""
    try:
        import pypdf
    except ImportError:
        return {'hata': 'PDF okuma kütüphanesi (pypdf) kurulu değil'}
    # 05.12.2026: aynı dosya (yol + boyut + değişme zamanı) bir kez okunur; doğrulamada yüzlerce PDF birkaç kez okunuyordu
    try:
        st = os.stat(yol)
        # v2: 05.12.2026 pazaryeri okuması düzeldi; eski önbellek kullanılmaz
        # v4: 09.12.2026 boş birim + Toplam İskonto okunuyor. (v3 HATALIYDI: yorum satırın sonunu yuttu, anahtar her dosyada
        # aynı 'v3|%s|%d|%d' oldu → her PDF ilk okunanın sonucunu döndürdü. v3 kayıtları kullanılmaz ve silinir.)
        anahtar = 'v4|%s|%d|%d' % (os.path.abspath(yol), st.st_size, st.st_mtime_ns)
    except OSError:
        anahtar = None
    _okunan_yukle()
    if anahtar and anahtar in _OKUNAN:
        return dict(_OKUNAN[anahtar])
    try:
        r = pypdf.PdfReader(yol)
        t = '\n'.join((p.extract_text() or '') for p in r.pages)
        sayfa = len(r.pages)
    except Exception as e:
        return {'hata': 'PDF okunamadı (%s)' % type(e).__name__}
    b = metinden(t, sayfa)
    if anahtar and not b.get('hata'):
        if len(_OKUNAN) > 3000:
            _OKUNAN.clear()
        _OKUNAN[anahtar] = b
        _OKUNAN_D['degisti'] = True
    return dict(b)


# okunan PDF'ler diskte de tutulur (uygulama yeniden açılınca da hızlı olsun); bozuksa yok sayılır
OKUNAN_DOSYA = 'earsiv_pdf_okunan.json'
_OKUNAN = {}
_OKUNAN_D = {'yuklendi': False, 'degisti': False}


def _okunan_yukle():
    if _OKUNAN_D['yuklendi']:
        return
    _OKUNAN_D['yuklendi'] = True
    try:
        v = ortak.json_oku(ortak.yol(OKUNAN_DOSYA))
        if isinstance(v, dict):
            # yalnız geçerli sürümün (v4) kayıtları; hatalı 'v3|%s|%d|%d' ve eski sürümler alınmaz
            _OKUNAN.update({k: x for k, x in v.items() if str(k).startswith('v4|')})
            if len(_OKUNAN) != len(v):
                _OKUNAN_D['degisti'] = True   # temizlenmiş hali dosyaya yazılsın
    except Exception:
        pass


def okunan_kaydet():
    if not _OKUNAN_D['degisti']:
        return
    try:
        ortak.json_yaz(ortak.yol(OKUNAN_DOSYA), _OKUNAN)
        _OKUNAN_D['degisti'] = False
    except Exception:
        pass


def metinden(t, sayfa=1):
    def g(rx, fl=re.M):
        m = re.search(rx, t, fl)
        return m.group(1).strip() if m else ''
    b = {'sayfa': sayfa}
    b['faturaNolar'] = sorted(set(re.findall(r'Fatura\s*No\s*:\s*([A-Z]{3}\d{13})', t)))
    b['faturaNo'] = b['faturaNolar'][0] if len(b['faturaNolar']) == 1 else ''
    b['ad'] = ' '.join(g(r'SAYIN\s*\n([^\n]+)').split())
    # ilk "E-Posta:" satıcının (bizim), ikincisi alıcının
    eps = re.findall(r'E-Posta:\s*([^\s@]+@[^\s]+)', t)
    b['eposta'] = (eps[1] if len(eps) > 1 else '').strip().lower()
    b['tckn'] = g(r'(?:TCKN|VKN)\s*:\s*(\d{10,11})(?![\s\S]*Mersis)') or ''
    alici = re.search(r'SAYIN[\s\S]*?(?:TCKN|VKN)\s*:\s*(\d{10,11})', t)
    if alici:
        b['tckn'] = alici.group(1)
    b['kalemler'] = []
    for m in _KALEM.finditer(t):
        b['kalemler'].append({'sira': int(m.group(1)), 'ad': ' '.join(m.group(2).split()), 'adet': _sayi(m.group(3)), 'birimAd': m.group(4),
                              'birimK': _tl(m.group(5)), 'iskontoK': _tl(m.group(7)), 'kdvOran': _sayi(m.group(8)),
                              'kdvK': _tl(m.group(9)), 'tutarK': _tl(m.group(10)) if m.group(10) else None})
    b['malHizmetK'] = _tl(g(r'Mal\s*Hizmet\s*Toplam\s*Tutar[ıi]\s*:\s*([\d.]+,\d{2})'))
    # 09.12.2026: indirimli faturada "Toplam İskonto" var; satır tutarları ve ödenecek tutar indirimden SONRA, "Mal Hizmet
    # Toplam" indirimden ÖNCE. Hesaba katılmayınca "kalemler tam okunamadı / KDV toplam tutmuyor" yanlış alarmı çıkıyordu.
    b['iskontoK'] = _tl(g(r'Toplam\s*[İI]skonto\s*:\s*([\d.]+,\d{2})')) or 0
    b['kdvK'] = sum(_tl(x) or 0 for x in re.findall(r'Hesaplanan\s*KDV\s*\([^)]*\)\s*:\s*([\d.]+,\d{2})', t)) or None
    b['odenecekK'] = _tl(g(r'Ödenecek\s*Tutar\s*:\s*([\d.]+,\d{2})') or g(r'Vergiler\s*Dahil\s*Toplam\s*Tutar\s*:\s*([\d.]+,\d{2})'))
    b['siparisNo'] = g(r'S[İI]PAR[İI][ŞS]\s*NO\s*:\s*(?:T-|HB-|N11-|PZ-|KT-)?(\d{6,})', re.M | re.I)
    b['pazar'] = ' '.join(g(r'S[İI]PAR[İI][ŞS]\s*NO\s*:\s*\S+\s*\n\s*([^\n]+)', re.M | re.I).split())
    # 05.12.2026: bazı notlarda pazaryeri ayrı satırda yok, sipariş no "HB-…" diye yazılmış; alttaki satır "Cari Hesap
    # Bakiyesi" okunup yanlış alarm veriyordu (ETC3015–3020). Pazaryeri adı yoksa sipariş no'nun önekinden çıkarılır.
    if not re.search(r'HEPS[İI]BURADA|TRENDYOL|N11|PAZARAMA|KO[ÇC]TA[ŞS]', ortak.buyuk(b['pazar'])):
        on = g(r'S[İI]PAR[İI][ŞS]\s*NO\s*:\s*(HB-|N11-|PZ-|KT-|T-)', re.M | re.I).upper()
        b['pazar'] = {'HB-': 'HEPSİBURADA', 'N11-': 'N11', 'PZ-': 'PAZARAMA', 'KT-': 'KOÇTAŞ', 'T-': 'TRENDYOL'}.get(on, '')
    b['ettn'] = g(r'ETTN\s*:\s*([0-9a-f-]{36})', re.M | re.I)
    b['tarih'] = g(r'Fatura\s*Tarihi\s*:\s*([\d-]{10})')
    return b


# ---------------------------------------------------------------- karşılaştırma
def _ad(s):
    return ' '.join(ortak.buyuk(re.sub(r'[.,/()\-]', ' ', str(s or ''))).split())


_GENEL = {'LTD', 'ŞTİ', 'STİ', 'LİMİTED', 'ŞİRKETİ', 'ŞİRKET', 'SANAYİ', 'SAN', 'VE', 'TİCARET', 'TİC', 'ANONİM', 'AŞ', 'A', 'Ş'}


def _kelime(s):
    return {w for w in _ad(s).split() if len(w) >= 2 and w not in _GENEL}


def _tlm(k):
    return ortak.tl(k) if k is not None else '—'


def karsilastir(b, o, k):
    """b: oku() sonucu, o: pazaryerindeki sipariş (yoksa {}), k: kesim kaydı. Dönüş: {'genel', 'ozet', 'kontroller':
    [[ad, durum, metin], ...]} durum: ok | uyari | hata | yok (bakılamadı, genel sonucu etkilemez)"""
    o, k = o or {}, k or {}
    kt = []
    fno = str(k.get('faturaNo') or '')
    if b.get('hata'):
        return {'genel': 'hata', 'ozet': b['hata'], 'kontroller': [['PDF', 'hata', b['hata']]]}
    # fatura no
    if b.get('faturaNolar') == [fno]:
        kt.append(['Fatura no', 'ok', fno])
    else:
        kt.append(['Fatura no', 'hata', "PDF'te %s, kesim kaydında %s" % (', '.join(b.get('faturaNolar') or []) or 'okunamadı', fno or '?')])
    if not o and (k.get('isim') or k.get('tutar')):
        # 05.12.2026: sipariş pazaryerinden alınamadıysa kesim kaydındaki ad ve tutarla bakılır
        kt.append(['Sipariş', 'yok', 'sipariş pazaryerinden alınamadı; kesim kaydıyla bakıldı'])
        pa, sa = _ad(b.get('ad')), _ad(k.get('isim'))
        if sa:
            kt.append(['Alıcı', 'ok', b.get('ad')] if pa and pa == sa else
                      ['Alıcı', 'uyari' if _kelime(pa) & _kelime(sa) else 'hata', '%s (kesim kaydı: %s)' % (b.get('ad') or 'okunamadı', k.get('isim'))])
        try:
            kk = _tl(k.get('tutar'))
        except Exception:
            kk = None
        if kk is not None and b.get('odenecekK') is not None:
            kt.append(['Tutar', 'ok', _tlm(kk)] if abs(b['odenecekK'] - kk) <= 1 else ['Tutar', 'hata', 'PDF %s, kesim kaydı %s' % (_tlm(b['odenecekK']), _tlm(kk))])
    elif not o:
        kt.append(['Sipariş', 'yok', 'sipariş pazaryerinden alınamadı; yalnız fatura no bakıldı'])
    else:
        no = sade(o.get('siparisNo'))
        # sipariş no (nottaki)
        if b.get('siparisNo') == no:
            kt.append(['Sipariş no', 'ok', no])
        elif b.get('siparisNo'):
            kt.append(['Sipariş no', 'hata', "PDF'teki notta %s, sipariş %s" % (b['siparisNo'], no)])
        else:
            kz, bas = ortak.kesim_zamani(k), ortak.kesim_zamani({'kesim': NOT_BASLANGIC + ' 00:00:00'})
            kt.append(['Sipariş no', 'yok' if (kz and bas and kz < bas) else 'uyari', "PDF'teki notta sipariş no yok"])
        # pazaryeri
        bek = PAZAR_YAZISI.get(pazar_adi(o.get('siparisNo')), '')
        pz = ortak.buyuk(b.get('pazar') or '')
        if not pz:
            kt.append(['Pazaryeri', 'yok', "PDF'teki notta pazaryeri yok"])
        else:
            kt.append(['Pazaryeri', 'ok', b.get('pazar')] if bek and bek in pz else ['Pazaryeri', 'hata', "PDF'te %s, sipariş %s" % (b.get('pazar'), pazar_adi(o.get('siparisNo')))])
        # alıcı
        kb = o.get('kurumsalBilgi') or {}
        if o.get('kurumsal') and (kb.get('unvan') or kb.get('vkn')):
            ok_ = _kelime(b.get('ad')) & _kelime(kb.get('unvan'))
            kt.append(['Alıcı', 'ok' if ok_ else 'uyari', '%s (sipariş: %s)' % (b.get('ad') or 'okunamadı', kb.get('unvan') or o.get('isim'))])
            vkn = re.sub(r'\D', '', str(kb.get('vkn') or ''))
            if vkn:
                kt.append(['VKN/TC', 'ok' if b.get('tckn') == vkn else 'hata', '%s (sipariş: %s)' % (b.get('tckn') or 'okunamadı', vkn)])
        else:
            pa, sa = _ad(b.get('ad')), _ad(o.get('isim'))
            if pa and pa == sa:
                kt.append(['Alıcı', 'ok', b.get('ad')])
            elif _kelime(pa) & _kelime(sa):
                kt.append(['Alıcı', 'uyari', '%s (sipariş: %s)' % (b.get('ad'), o.get('isim'))])
            else:
                kt.append(['Alıcı', 'hata', '%s (sipariş: %s)' % (b.get('ad') or 'okunamadı', o.get('isim') or '?')])
        # e-posta
        ep = str(o.get('eposta') or '').strip().lower()
        if not ep:
            kt.append(['E-posta', 'yok', 'siparişte e-posta yok (faturada %s)' % (b.get('eposta') or 'yok')])
        elif b.get('eposta') == ep:
            kt.append(['E-posta', 'ok', ep])
        else:
            kt.append(['E-posta', 'hata', "PDF'te %s, siparişte %s" % (b.get('eposta') or 'yok', ep)])
        # tutar
        try:
            bek_t = ortak.beklenen_toplam_k(o)
        except Exception:
            bek_t = None
        if bek_t is None or b.get('odenecekK') is None:
            kt.append(['Tutar', 'uyari', 'okunamadı (PDF %s, sipariş %s)' % (_tlm(b.get('odenecekK')), _tlm(bek_t))])
        elif abs(b['odenecekK'] - bek_t) <= 1:
            kt.append(['Tutar', 'ok', _tlm(bek_t)])
        else:
            kt.append(['Tutar', 'hata', 'PDF %s, sipariş %s' % (_tlm(b['odenecekK']), _tlm(bek_t))])
        kt.append(_kalem_kontrol(b, o))
    # KDV ve toplamların kendi içinde tutarlılığı
    if b.get('malHizmetK') is not None and b.get('kdvK') is not None and b.get('odenecekK') is not None:
        isk = b.get('iskontoK') or 0
        fark = abs(b['malHizmetK'] - isk + b['kdvK'] - b['odenecekK'])
        kt.append(['KDV', 'ok' if fark <= 2 else 'uyari', '%s%s + KDV %s = %s' % (
            _tlm(b['malHizmetK']), (' − iskonto %s' % _tlm(isk)) if isk else '', _tlm(b['kdvK']), _tlm(b['odenecekK']))
                   + ('' if fark <= 2 else ' (toplam tutmuyor)')])
    genel = min([d for _a, d, _m in kt if d != 'yok'] or ['ok'], key=lambda d: _SIRA.get(d, 9))
    sorun = ['%s: %s' % (a, m) for a, d, m in kt if d in ('hata', 'uyari')]
    ozet = '; '.join(sorun)[:300] if sorun else 'PDF siparişle aynı (%s)' % ', '.join(a.lower() for a, d, _m in kt if d == 'ok')
    return {'genel': genel, 'ozet': ozet, 'kontroller': kt}


def _kalem_kontrol(b, o):
    kal = b.get('kalemler') or []
    sk = o.get('kalemler') or []
    if not kal:
        return ['Kalemler', 'uyari', "PDF'teki kalemler okunamadı"]
    # okunan kalemlerin toplamı faturanın mal hizmet toplamını tutuyor mu (eksik okunduysa adetlere güvenilmez)
    top = sum((x.get('tutarK') if x.get('tutarK') is not None else round((x.get('birimK') or 0) * (x.get('adet') or 0))) for x in kal)
    isk = b.get('iskontoK') or 0
    if b.get('malHizmetK') is not None and abs(top - b['malHizmetK']) > 2 * len(kal) and not (isk and abs(top - (b['malHizmetK'] - isk)) <= 2 * len(kal)):
        return ['Kalemler', 'uyari', "PDF'teki kalemler tam okunamadı (%d kalem, %s; fatura %s)" % (len(kal), _tlm(top), _tlm(b['malHizmetK']))]
    p_adet = sum(x.get('adet') or 0 for x in kal)
    s_adet = 0.0
    for x in sk:
        try:
            s_adet += float(str(x.get('adet')).replace(',', '.'))
        except (TypeError, ValueError):
            return ['Kalemler', 'uyari', 'siparişin adetleri okunamadı']
    metin = ', '.join('%s × %s' % (('%g' % x['adet']).replace('.', ','), x['ad'][:40]) for x in kal[:6]) + (' …' if len(kal) > 6 else '')
    if sk and abs(p_adet - s_adet) > 0.001:
        return ['Kalemler', 'hata', 'PDF\'te toplam %s adet, siparişte %s adet (%s)' % (('%g' % p_adet).replace('.', ','), ('%g' % s_adet).replace('.', ','), metin)]
    # KDV dahil birim fiyatlar (sipariş fiyatı sonradan eşitlendiyse bakılmaz: tutar zaten eşit)
    # indirimli faturada birim fiyat indirimden önceki fiyat: karşılaştırılmaz (ödenecek tutar ayrıca siparişle karşılaştırıldı)
    if sk and not o.get('esitle') and not isk:
        pdf_fiyat = [(x.get('adet'), round((x.get('birimK') or 0) * (1 + (x.get('kdvOran') or 0) / 100.0))) for x in kal]
        eslesmeyen = []
        for x in sk:
            try:
                adet = float(str(x.get('adet')).replace(',', '.'))
                fiyat = ortak.kurus_oku(x.get('fiyat'))
            except (TypeError, ValueError):
                fiyat = None
            if fiyat is None:
                continue
            i = next((i for i, (a, f) in enumerate(pdf_fiyat) if a is not None and abs(a - adet) < 0.001 and abs(f - fiyat) <= 2), None)
            if i is None:
                eslesmeyen.append('%s (%s)' % (x.get('stok') or '?', _tlm(fiyat)))
            else:
                pdf_fiyat.pop(i)
        if eslesmeyen:
            return ['Kalemler', 'uyari', 'birim fiyatı PDF\'tekiyle tutmayan kalem: %s (%s)' % (', '.join(eslesmeyen[:4]), metin)]
    return ['Kalemler', 'ok', metin]


# ---------------------------------------------------------------- DİA (E-Arşiv Giden Kutusu)
def _aid(c):
    return str(getattr(c.element_info, 'automation_id', '') or '')


# Hız (04.12.2026 ölçümü: fatura başına ~30 sn): pencerenin bütün öğelerini taramak (~630 öğe, 0,5 sn) yerine öğe türüyle
# aranır (0,1 sn); "ekran bilgisini tazele" (DİA'yı arkaya alıp geri getirmek, ~1,2 sn) her adımda değil, yalnız okunan
# beklenen hale birkaç denemede gelmezse yapılır.
def _ara(w, tur, kosul):
    """w içinde türü tur olan ve kosul(c) doğru olan ilk öğe; türle bulunamazsa bütün öğelere bakılır."""
    try:
        c = next((c for c in w.descendants(control_type=tur) if kosul(c)), None)
        if c is not None:
            return c
    except Exception:
        pass
    return next((c for c in w.descendants() if kosul(c)), None)


def _bekle(kosul, sn=2.0, neden='', ara=0.25):
    """kosul() doğru dönene dek bekler (ekran bilgisi tazelenmeden); süre dolarsa bir kez tazeleyip son kez bakar.
    Dönüş: kosul()'un son değeri."""
    import dia_ekran as d
    son = time.time() + sn
    while True:
        try:
            v = kosul()
        except ortak.Hata:
            v = None
        if v:
            return v
        if time.time() >= son:
            break
        time.sleep(ara)
    d.agac_tazele(neden or 'bekleme')
    return kosul()


def _pencere():
    import dia_ekran as d
    import fatura as f
    w = d.pencere(r'EFA2000')
    if w:
        return w
    if 'E-Arşiv Giden Kutusu' in f.dia_sekmeleri() and f.sekmeye_gec('E-Arşiv Giden Kutusu'):
        f.delay(1.5)
        w = d.pencere(r'EFA2000')
        if w:
            return w
    w = f.favoriden_ac('E-Arşiv Giden Kutusu', r'EFA2000')
    log.push("  (E-Arşiv Giden Kutusu, DİA ana ekranındaki Favori Ekranlar'dan açıldı)")
    return w


def _sekme_ogesi(w, adi):
    return _ara(w, 'TabItem', lambda c: c.element_info.control_type == 'TabItem' and (c.element_info.name or '') == adi)


def _secili_mi(c):
    try:
        return bool(c.iface_selection_item.CurrentIsSelected)
    except Exception:
        return None


def _sekme(adi):
    """Sekmeyi seçer (zaten seçiliyse dokunmaz). Dönüş: pencere."""
    import dia_ekran as d
    def secili():
        s = _sekme_ogesi(_pencere(), adi)
        if not s:
            raise Dur('E-Arşiv Giden Kutusu\'nda "%s" sekmesi bulunamadı' % adi)
        return _secili_mi(s) is True
    for deneme in range(3):
        w = _pencere()
        s = _sekme_ogesi(w, adi)
        if not s:
            raise Dur('E-Arşiv Giden Kutusu\'nda "%s" sekmesi bulunamadı' % adi)
        if _secili_mi(s) is True:
            return w
        r = s.element_info.rectangle
        d.tikla((r.left + r.right) // 2, (r.top + r.bottom) // 2)
        if _bekle(secili, 2.5, adi):
            return _pencere()
    raise Dur('"%s" sekmesi açılmadı' % adi)


def _tablo(w, tablo, suzgec=False):
    import dia_ekran as d
    son = '%s.%s' % (tablo, 'lqTableFilter' if suzgec else 'lqTableView')
    for i in range(16):
        t = _ara(w, 'Table', lambda c: _aid(c).endswith(son) and c.element_info.rectangle.width() > 0
                 and c.element_info.rectangle.height() >= (15 if suzgec else 100))
        if t:
            return t
        if i == 5:
            d.agac_tazele('tablo')
            w = _pencere()
        time.sleep(0.5)
    raise Dur('E-Arşiv Giden Kutusu tablosu okunamadı (%s)' % son)


def _fno_sutunu(tb):
    import dia_ekran as d
    # 09.12.2026: sıralanmış sütunun başlığı "▼Fatura No" olabiliyor; ok yok sayılır
    kol = next((c for c in d.cocuklar(tb) if d.rol(c) == 'AXColumn' and re.sub(r'[\s▲▼△▽↑↓]+', ' ', d.ad(c) or '').strip() == 'Fatura No'
                and (d.boyut(c) or [0, 0])[0] > 0), None)
    if not kol:
        raise Dur('"Fatura No" sütunu görünmüyor')
    r = kol.element_info.rectangle
    return r.left, r.right


def _suzgec_hucresi(w, tablo):
    import dia_ekran as d
    sol, sag = _fno_sutunu(_tablo(w, tablo))
    st = _tablo(w, tablo, True)
    x = (sol + sag) // 2
    h = next((c for c in d.cocuklar(st) if d.rol(c) == 'AXRow' and c.element_info.rectangle.left <= x <= c.element_info.rectangle.right), None)
    if not h:
        raise Dur('Fatura No süzgeç hücresi bulunamadı')
    return h


def _suzgec_oku(w, tablo):
    import dia_ekran as d
    h = _suzgec_hucresi(w, tablo)
    return str(d.ad(h) or d.deger(h) or '').strip()


def _suzgec_yaz(tablo, metin):
    import dia_ekran as d
    istenen = str(metin or '').lower()
    # 05.12.2026: bazen hücre ilk tıkta düzenlemeye girmiyor ya da başına fazladan harf geliyordu ("üETC…", Giden Kutusu'nda
    # boş kaldı): 3 kez denenir; her denemede hücre temizlenip yeniden yazılır
    for deneme in range(3):
        w = _pencere()
        h = _suzgec_hucresi(w, tablo)
        r = h.element_info.rectangle
        d.tikla((r.left + r.right) // 2, (r.top + r.bottom) // 2, kez=2)
        d.delay(0.5 + 0.3 * deneme)
        d.tus('a', 'ctrl')
        d.tus('delete')
        if metin:
            d.yapistir(metin)
        d.delay(0.2 + 0.2 * deneme)
        d.tus('enter')
        if _bekle(lambda: _suzgec_oku(_pencere(), tablo).lower() == istenen, 2.0 + deneme, 'süzgeç'):
            return
    raise Dur('Fatura No süzgecine "%s" yazılamadı (okunan: "%s")' % (metin, _suzgec_oku(_pencere(), tablo)))


def _satirlar(tb):
    """[{'baslik': satır başlığı, 'hucre': [hücreler], 'metin': [hücre metinleri]}] (görünen satırlar)"""
    import dia_ekran as d
    l, s = [], None
    for c in d.cocuklar(tb):
        r = d.rol(c)
        if r == 'AXColumn':
            b = d.boyut(c) or [0, 0]
            if 0 < b[0] < 80 and b[1] > 0:   # satır başlığı (dar); sütun başlıkları geniş
                s = {'baslik': c, 'hucre': [], 'metin': []}
                l.append(s)
        elif r == 'AXRow' and s is not None:
            s['hucre'].append(c)
            s['metin'].append(str(d.ad(c) or d.deger(c) or '').strip())
    return [x for x in l if any(x['metin'])]


def _isaretli(s):
    import dia_ekran as d
    return (d.ad(s['baslik']) or '').strip() == '>'


def _satir_bul(tablo, fno, tazele=True):
    # tazele=False: ekran bilgisi az önce tazelendiyse (süzgeçten hemen sonra) yeniden tazelenmez (her tazeleme ~1 sn)
    import dia_ekran as d
    if tazele:
        d.agac_tazele('satır')
    w = _pencere()
    tb = _tablo(w, tablo)
    st = _satirlar(tb)
    return w, tb, [s for s in st if fno in s['metin']], st


def _isaretle(tablo, fno, once=None):
    """Süzgeçte tek kalan satırı işaretler (TEK tık + doğrula + Space). Zaten işaretliyse Space'e basılmaz.
    once: az önce okunan _satir_bul sonucu (yeniden okunmaz)."""
    import dia_ekran as d
    w, tb, bul, hepsi = once or _satir_bul(tablo, fno)
    if len(bul) != 1:
        raise Dur('%s için tabloda %d satır var (1 olmalı)' % (fno, len(bul)))
    diger_isaretli = [s for s in hepsi if _isaretli(s) and fno not in s['metin']]
    if diger_isaretli:
        raise Dur('tabloda başka işaretli satır var; PDF alınmadı')
    s = bul[0]
    if _isaretli(s):
        return
    h = next(c for c, m in zip(s['hucre'], s['metin']) if m == fno)
    tr, hr = tb.element_info.rectangle, h.element_info.rectangle
    x, y = (hr.left + hr.right) // 2, (hr.top + hr.bottom) // 2
    if not (tr.left < x < tr.right and tr.top + 18 < y < tr.bottom):
        raise Dur('%s hücresi tablonun görünen alanında değil' % fno)
    d.tikla(x, y)

    def tek():
        bul_ = _satir_bul(tablo, fno, tazele=False)[2]
        return bul_[0] if len(bul_) == 1 else None

    def secili():
        s_ = tek()
        return bool(s_ and s_['hucre'] and all(_secili_mi(c) for c in s_['hucre'][:3]))

    def isaretli():
        s_ = tek()
        return bool(s_ and _isaretli(s_))
    if not _bekle(secili, 1.5, 'satır seçimi'):
        raise Dur('%s satırına tıklandı ama seçili görünmüyor; Space basılmadı' % fno)
    d.tus(0x20)   # Space (dia_ekran.tus('space') değil: 0x20 sanal tuş kodu)
    if not _bekle(isaretli, 1.5, 'satır işareti'):
        raise Dur('%s satırı işaretlenemedi' % fno)


def _menu_ogeleri():
    import dia_ekran as d
    l = []
    for _b, h in d.pencere_listesi():
        for c in d.hepsi(d.sar(h), lambda c, r: r == 'AXMenuItem'):
            a = (d.ad(c) or '').strip()
            if a and a != 'Sistem':
                l.append((a, c))
    return l


def _dugme(pw, adi):
    return _ara(pw, 'Button', lambda c: c.element_info.control_type == 'Button'
                and (c.element_info.name or '').replace('&', '').strip() == adi)


def _tikla_orta(c):
    import dia_ekran as d
    r = c.element_info.rectangle
    d.tikla((r.left + r.right) // 2, (r.top + r.bottom) // 2)


def _pdf_kaydet(hedef):
    """İşaretli satır(lar)ın PDF'i: Diğer → "P PDF Kaydet" → hedef. Beklenmeyen durumda Dur (pencere açık kalabilir)."""
    import dia_ekran as d
    w = _pencere()
    dg = _ara(w, 'Button', lambda c: _aid(c).endswith('efa2000.frm_Islemler.bmn_Diger') and c.element_info.rectangle.width() > 0)
    if not dg or (dg.element_info.name or '').strip() != 'Diğer':
        raise Dur('"Diğer" düğmesi bulunamadı')
    once = set(h for _b, h in d.pencere_listesi())
    _tikla_orta(dg)
    ogeler = []
    for _ in range(16):
        d.delay(0.4)
        ogeler = _menu_ogeleri()
        if ogeler:
            break
    pdf = [(a, c) for a, c in ogeler if a == MENU_ADI]
    if len(pdf) != 1:
        _tikla_orta(dg)   # menü kapansın (Esc basılmaz: kesimin Esc dinleyicisi kullanıcı basışı sanabilir)
        raise Dur('"Diğer" menüsünde "%s" bulunamadı (menü: %s)' % (MENU_ADI, ', '.join(a for a, _c in ogeler) or 'boş'))
    a, c = pdf[0]
    r = c.element_info.rectangle
    x, y = r.left + min(40, (r.right - r.left) // 2), (r.top + r.bottom) // 2
    e = d.nokta_elemani(x, y)
    if e is not None and (d.ad(e) or '').strip() not in ('', MENU_ADI):
        _tikla_orta(dg)
        raise Dur('menüde tıklanacak yerde başka öğe var (%s); basılmadı' % d.ad(e))
    d.tikla(x, y)
    pw = None
    for _ in range(40):
        d.delay(0.5)
        pw = d.pencere(r'^E-Fatura$')
        if pw:
            break
    if not pw:
        raise Dur('PDF kaydetme penceresi açılmadı')
    d.delay(0.6)
    kutu = _ara(pw, 'Edit', lambda c: _aid(c).endswith('QFileDialog.fileNameEdit'))
    kaydet = _dugme(pw, 'Kaydet')
    if not kutu or not kaydet:
        raise Dur('kaydetme penceresinde dosya adı kutusu ya da Kaydet yok')
    _tikla_orta(kutu)
    d.delay(0.3)
    d.tus('a', 'ctrl')
    d.yapistir(hedef)
    d.delay(0.5)
    if os.path.normcase(str(d.deger(kutu) or '').strip()) != os.path.normcase(hedef):
        v = _dugme(pw, 'Vazgeç')
        if v:
            _tikla_orta(v)
        raise Dur('dosya yolu kaydetme penceresine yazılamadı')
    _tikla_orta(kaydet)
    # 09.12.2026: 150 faturalık toplu PDF'i DİA ~130 sn'de yazdı (9,9 MB); 90+10 sn beklenip "PDF oluşmadı" denmişti, dosya
    # sonradan geldi. Bekleme 300 sn: dosya erken gelirse erken çıkılır, yavaşta boşuna hata verilmez.
    t0 = time.time()
    while time.time() - t0 < PDF_BEKLE_SN:
        d.delay(0.5)
        u = d.pencere(r'^Uyarı')
        if u:
            m = d.metni(u) or ''
            if 'açılsın' in m:
                h = _dugme(u, 'Hayır')
                if not h:
                    raise Dur('"açılsın mı?" sorusunda Hayır düğmesi yok')
                _tikla_orta(h)
                d.delay(0.8)
                break
            raise Dur('PDF kaydederken DİA uyardı: %s' % m[:200])
        if os.path.isfile(hedef) and os.path.getsize(hedef) > 0 and not d.pencere(r'^E-Fatura$') and time.time() - t0 > 3:
            break
    for _ in range(20):
        if os.path.isfile(hedef) and os.path.getsize(hedef) > 0:
            return
        d.delay(0.5)
    raise Dur('PDF dosyası oluşmadı: %s' % hedef)


def _acik_pencere():
    import dia_ekran as d
    return d.pencere(r'^E-Fatura$') or d.pencere(r'^Uyarı')


def _bir_fatura(tablo, fno, hedef):
    """Süzgeçte fatura no → işaretle → PDF. Dönüş: True (alındı) / False (bu sekmede yok)."""
    _suzgec_yaz(tablo, fno)
    # süzgeç uygulanınca tabloda yalnız bu fatura kalır; DİA satırları yeniden getirirken tablo bir an eski/boş görünebilir.
    # 0 satır "bu sekmede yok" demek, ama ancak bekleme ve tazelemeden sonra.
    son = {}

    def suzuldu():
        son['x'] = _satir_bul(tablo, fno, tazele=False)
        st = son['x'][3]
        return len(st) == 1 and fno in st[0]['metin']
    _bekle(suzuldu, 2.0, 'süzülen satır')
    once = son.get('x') or _satir_bul(tablo, fno, tazele=False)
    if not once[2]:
        return False
    gecici = hedef[:-4] + '.alınıyor.pdf'
    try:
        if os.path.exists(gecici):
            os.remove(gecici)
    except OSError:
        pass
    _isaretle(tablo, fno, once)
    _pdf_kaydet(gecici)
    b = oku(gecici)
    if b.get('hata') or b.get('faturaNolar') != [fno]:
        yanlis = hedef[:-4] + '.YANLIS-ICERIK.pdf.txt'
        try:
            os.replace(gecici, yanlis)
        except OSError:
            pass
        raise Dur("kaydedilen PDF'in içinde %s çıktı (%s beklendi); dosya kullanılmadı" % (
            ', '.join(b.get('faturaNolar') or []) or b.get('hata') or 'fatura no yok', fno))
    os.replace(gecici, hedef)
    return True


# ---------------------------------------------------------------- toplu alma
# 04.12.2026 kullanıcı: "toplu olarak pdf i alsın ... sonra toplu olan pdf i okusun" + "hem toplu olsun hem şuanki tek tek alma
# dursun ... siteden seçebilelim". Toplu: "1 Gönderilecek Faturalar"da Fatura No süzgeci boşaltılır, satırlar baştan sona
# aşağı okla gezilir, istenen faturaların satırına Space basılır (elle yapılan gibi), sonra TEK "PDF Kaydet" ile hepsi bir PDF'e
# alınır; sayfalar fatura no'ya göre ayrı PDF'lere bölünür. Bulunamayan / alınamayan faturalar tek tek yönteme (süzgeçle,
# iki sekme) kalır. Toplu PDF (_toplu klasöründe) bölündükten sonra silinir; bölünemezse incelemek için kalır.
YONTEMLER = ('toplu', 'tek')
TOPLU_EN_COK_SATIR = 400        # "1 Gönderilecek Faturalar"da en çok bu kadar satır gezilir
TOPLU_PARCA = 150               # tam taramada bir PDF'e en çok bu kadar fatura
SON_HATA = ['']                 # pdf_al'ı durduran son hata (uygulama sitede gösterir)
_FNO_METIN = re.compile(r'Fatura\s*No\s*:\s*([A-Z]{3}\d{13})')


def _satir_fno(s):
    return next((m for m in s['metin'] if FNO.match(m)), '')


def _secili_satir(tablo):
    tb = _tablo(_pencere(), tablo)
    sec = [s for s in _satirlar(tb) if s['hucre'] and all(_secili_mi(c) for c in s['hucre'][:3])]
    return sec[0] if len(sec) == 1 else None


def _isaretli_mi(tablo, fno):
    tb = _tablo(_pencere(), tablo)
    return any(_satir_fno(s) == fno and _isaretli(s) for s in _satirlar(tb))


def _toplu_isaretle(tablo, istenen, durmali, haber, en_cok=None):
    """Tabloyu baştan sona gezip istenen satırları işaretler. Dönüş: (işaretlenen set, görülen set, sona gelindi mi)"""
    import dia_ekran as d
    tb = _tablo(_pencere(), tablo)
    st = _satirlar(tb)
    if not st:
        return set(), set(), True
    # 05.12.2026: tablo aşağı kaymışsa ilk satır ekranda olmuyordu ("ilk satır tablonun görünen alanında değil" → tek teke
    # düşüyordu). Görünen İLK satıra tıklanır; ardından Ctrl+Home + aşağı + yukarı ile en üste gidilir.
    tr = tb.element_info.rectangle
    nokta = None
    for s0 in st:
        f0 = _satir_fno(s0)
        if not f0:
            continue
        hr = next(c for c, m in zip(s0['hucre'], s0['metin']) if m == f0).element_info.rectangle
        x, y = (hr.left + hr.right) // 2, (hr.top + hr.bottom) // 2
        if tr.left < x < tr.right and tr.top + 18 < y < tr.bottom - 4:
            nokta = (x, y)
            break
    if not nokta:
        raise Dur('tabloda görünen satır bulunamadı')
    d.tikla(*nokta)
    if not _bekle(lambda: _secili_satir(tablo), 1.5, 'ilk satır'):
        raise Dur('ilk satıra tıklandı ama seçili görünmüyor')
    # En üst satıra: Ctrl+Home DİA'nın tablosunda imleci taşıyor ama SEÇİMİ taşımıyor (05.12.2026 gerçek denemede seçili satır
    # ekrandan çıktı, "seçili satır okunamadı"); ardından düz aşağı + yukarı ok seçimi imlecin satırına getirir. Space hep
    # imlecin satırına basıldığı için seçili (okunan) satırla imleç aynı olmalı.
    d.tus('home', 'ctrl')
    d.delay(0.3)
    d.tus('down')
    d.delay(0.2)
    d.tus('up')
    d.delay(0.3)
    # 18.12.2026 (124 satırlık listede "en üst satıra gelinemedi (seçili satır okunamadı)" ile iş durdu): uzun listede DİA
    # Ctrl+Home'dan sonra seçimi 1,5 sn'de gösteremedi; ardından ekran tazelemesi odağı da kaçırdı. Artık tazelemesiz 4 sn
    # beklenir; yine okunamazsa Ctrl+Home'a güvenilmez: görünen ilk satıra yeniden tıklanır ve en üste aşağıdaki yukarı-ok
    # döngüsüyle çıkılır (o döngü en üstü zaten kendisi doğruluyor).
    def _secili_fno():
        try:
            x = _secili_satir(tablo)
        except ortak.Hata:
            return None
        return x if x and _satir_fno(x) else None
    son_ = time.time() + 4.0
    ilk_ok = _secili_fno()
    while not ilk_ok and time.time() < son_:
        time.sleep(0.15)
        ilk_ok = _secili_fno()
    if not ilk_ok:
        log.push('  toplu: Ctrl+Home sonrası seçili satır okunamadı; görünen ilk satıra tıklanıp yukarı okla en üste çıkılacak')
        tb2 = _tablo(_pencere(), tablo)
        tr2 = tb2.element_info.rectangle
        nokta2 = None
        for s0 in sorted(_satirlar(tb2), key=lambda s_: s_['baslik'].element_info.rectangle.top):
            f0 = _satir_fno(s0)
            if not f0:
                continue
            hr = next(c for c, m in zip(s0['hucre'], s0['metin']) if m == f0).element_info.rectangle
            x, y = (hr.left + hr.right) // 2, (hr.top + hr.bottom) // 2
            if tr2.left < x < tr2.right and tr2.top + 18 < y < tr2.bottom - 4:
                nokta2 = (x, y)
                break
        if not nokta2:
            raise Dur('en üst satıra gelinemedi (tabloda görünen satır yok)')
        d.tikla(*nokta2)
        son_ = time.time() + 3.0
        ilk_ok = _secili_fno()
        while not ilk_ok and time.time() < son_:
            time.sleep(0.15)
            ilk_ok = _secili_fno()
        if not ilk_ok:
            raise Dur('en üst satıra gelinemedi (seçili satır okunamadı)')
    # 05.12.2026 (kullanıcı: "listenin en başından başlamıyor ortasından space ile seçmeye başlıyor"): Ctrl+Home her zaman en
    # üste götürmüyor. Yukarı okla, seçili satır artık değişmeyene dek çıkılır: o satır gerçekten en üsttür. (Atlanan üst
    # satırlar "bu sekmede yok" sayılıyordu.)
    # 05.12.2026 14:48: burada _bekle kullanılınca süre dolunca "ekran bilgisi tazeleme" pencereyi bir an masaüstüne verip
    # geri alıyor, DİA'da odak tablodan çıkıyordu → ilk Space satırı işaretlemedi ("ETC3098 satırı işaretlenemedi").
    # Qt ağacı zaten canlı: tazelemesiz beklenir, en üste gelince o satıra yeniden TIKLANIR (odak + seçim + imleç aynı satır).
    def _sessiz(kosul, sn):
        son = time.time() + sn
        while True:
            try:
                v = kosul()
            except ortak.Hata:
                v = None
            if v or time.time() >= son:
                return v
            time.sleep(0.1)
    # 09.12.2026 (kullanıcı: "toplu başka yerden, alakasız bir yerden başlıyor"): yukarı oktan sonra seçim 0,6 sn içinde
    # değişmeyince "en üstteyiz" deniyordu; DİA uzun listede kaydırırken yavaş kalınca liste ORTASINDA duruluyordu. Artık
    # seçim değişmezse 1,5 sn daha beklenir ve en üst ancak art arda 2 kez değişmeyince kabul edilir; sonra seçili satırın
    # tablonun görünen İLK satırı olduğu da denetlenir (değilse yukarı çıkmaya devam; olmazsa iş durur, ortadan başlanmaz).
    def _ust_satir_mi(x):
        try:
            tb0 = _tablo(_pencere(), tablo)
            st_ = _satirlar(tb0)
            ilk = min(st_, key=lambda s_: s_['baslik'].element_info.rectangle.top)
            if not (bool(x) and _satir_fno(ilk) == _satir_fno(x)):
                return False
        except Exception:
            return False
        try:   # kaydırma çubuğu okunabiliyorsa en üstte olmalı (okunamazsa yalnız yukarıdaki denetim)
            yuzde = tb0.iface_scroll.CurrentVerticalScrollPercent
            if yuzde is not None and yuzde > 0.5:
                return False
        except Exception:
            pass
        return True
    ust = None
    for _tur in range(3):
        kalan_sabit = 0
        for _yukari in range(TOPLU_EN_COK_SATIR):
            if durmali():
                raise Dur('durduruldu')
            once_f = _satir_fno(_secili_satir(tablo) or {'metin': []})
            d.tus('up')
            degisti = lambda: (lambda x: bool(x) and _satir_fno(x) != once_f)(_secili_satir(tablo))
            if _sessiz(degisti, 0.6) or _sessiz(degisti, 1.5):
                kalan_sabit = 0
                continue
            kalan_sabit += 1
            if kalan_sabit >= 2:
                break
        else:
            raise Dur('tablonun en üstüne çıkılamadı')
        ust = _sessiz(lambda: (lambda x: x if x and _satir_fno(x) else None)(_secili_satir(tablo)), 1.5)
        if ust and _ust_satir_mi(ust):
            break
        log.push('  toplu: seçili satır (%s) tablonun en üstü değil, yukarı çıkılmaya devam ediliyor' % _satir_fno(ust or {'metin': []}))
    else:
        raise Dur('tablonun en üstüne çıkılamadı (seçili satır en üstte görünmüyor)')
    if not ust:
        raise Dur('en üst satıra gelinemedi (seçili satır okunamadı)')
    f_ust = _satir_fno(ust)
    hr = next(c for c, m in zip(ust['hucre'], ust['metin']) if m == f_ust).element_info.rectangle
    d.tikla((hr.left + hr.right) // 2, (hr.top + hr.bottom) // 2)
    if not _sessiz(lambda: (lambda x: bool(x) and _satir_fno(x) == f_ust)(_secili_satir(tablo)), 1.5):
        raise Dur('en üst satıra (%s) tıklandı ama seçili görünmüyor' % f_ust)
    d.delay(0.2)
    log.push('  toplu: tablonun en üstünden başlanıyor (%s)' % f_ust)
    isaretlenen, gorulen, bizim, sona = set(), set(), set(), False
    t0 = time.time()
    # 05.12.2026 (kullanıcı: "bu toplu seçimi daha hızlı yapabilir mi ... yanlış yapmadan"): her bekleme turu tabloyu TEK kez
    # okur (bütün görünen satırlar + seçili satır) ve o okuma birden çok iş görür: "sonraki satıra geçildi mi" okuması bir sonraki
    # satırın kendisidir; Space'ten sonraki okuma hem işareti hem seçimin aşağı kayıp kaymadığını söyler. Tablo öğesi bir kez
    # bulunur (pencere/tablo her okumada yeniden aranmaz). Doğrulamaların hiçbiri kalkmadı: işaret yine okunarak doğrulanır,
    # PDF bölünürken her sayfanın fatura no'su yine denetlenir.
    tb_ = {'tb': tb}

    def oku():
        try:
            st_ = _satirlar(tb_['tb'])
        except Exception:
            tb_['tb'] = _tablo(_pencere(), tablo)
            st_ = _satirlar(tb_['tb'])
        sec = [x for x in st_ if x['hucre'] and all(_secili_mi(c) for c in x['hucre'][:3])]
        return st_, (sec[0] if len(sec) == 1 else None)

    def bekle_oku(kosul, sn):
        son_, v = time.time() + sn, None
        while True:
            try:
                v = oku()
            except ortak.Hata:
                v = None
            if v and kosul(*v):
                return v
            if time.time() >= son_:
                return None
            time.sleep(0.08)
    try:
        r = bekle_oku(lambda st_, sec: sec is not None, 2.0)   # tazelemesiz: odak tablodan çıkmasın
        for _adim in range(TOPLU_EN_COK_SATIR):
            if durmali():
                raise Dur('durduruldu')
            s = r and r[1]
            if not s:
                raise Dur('seçili satır okunamadı')
            fno = _satir_fno(s)
            gorulen.add(fno)
            if fno in istenen and fno not in isaretlenen:
                haber(fno)
                if not _isaretli(s):
                    d.tus(0x20)   # Space
                    bizim.add(fno)
                    r = bekle_oku(lambda st_, sec: any(_satir_fno(x) == fno and _isaretli(x) for x in st_), 2.5)
                    if not r:
                        raise Dur('%s satırı işaretlenemedi' % fno)
                isaretlenen.add(fno)
                if isaretlenen >= istenen or (en_cok and len(isaretlenen) >= en_cok):
                    break
                if r and r[1] and _satir_fno(r[1]) and _satir_fno(r[1]) != fno:
                    continue      # Space satırı kendisi aşağı indirdi: r[1] zaten sonraki satır
            d.tus('down')
            r = bekle_oku(lambda st_, sec: sec is not None and bool(_satir_fno(sec)) and _satir_fno(sec) != fno, 1.5)
            if not r:
                sona = True       # aşağı ok satırı değiştirmedi: son satır
                break
        if durmali():             # işaretleme bitti ama PDF kaydedilmeden iptal edildi
            raise Dur('durduruldu')
        log.push('  toplu: %d satır gezildi, %d işaretlendi · %.0f sn' % (len(gorulen), len(isaretlenen), time.time() - t0))
    except Dur:
        # 05.12.2026: iptal ya da beklenmeyen durum: bu işin koyduğu işaretler kalmasın (önceden işaretli olanlara dokunulmaz)
        _isaret_kaldir(tablo, bizim)
        raise
    return isaretlenen, gorulen, sona


def _isaret_kaldir(tablo, fnolar):
    """Bu işin işaretlediği satırların işaretini kaldırır (süzgeçle tek tek; Space işareti açıp kapar). Kaldırılamayanı günlüğe yazar."""
    import dia_ekran as d
    if not fnolar:
        return
    if _acik_pencere():
        log.push("  (DİA'da açık pencere var; şu satırların işareti elle kaldırılmalı: %s)" % ', '.join(sorted(fnolar)))
        return
    kalan = []
    for fno in sorted(fnolar):
        try:
            _suzgec_yaz(tablo, fno)
            son = {}

            def tek():
                son['x'] = _satir_bul(tablo, fno, tazele=False)
                return len(son['x'][2]) == 1 and len(son['x'][3]) == 1
            if not _bekle(tek, 2.0, 'süzülen satır'):
                kalan.append(fno)
                continue
            s = son['x'][2][0]
            if not _isaretli(s):
                continue
            h = next(c for c, m in zip(s['hucre'], s['metin']) if m == fno)
            r = h.element_info.rectangle
            d.tikla((r.left + r.right) // 2, (r.top + r.bottom) // 2)
            if not _bekle(lambda: (lambda x: bool(x and _satir_fno(x) == fno))(_secili_satir(tablo)), 1.5, 'satır seçimi'):
                kalan.append(fno)
                continue
            d.tus(0x20)
            if not _bekle(lambda: not _isaretli_mi(tablo, fno), 1.5, 'işaret kalktı mı'):
                kalan.append(fno)
        except Exception:
            kalan.append(fno)
    if kalan:
        log.push("  (DİA'da şu satırların işareti kaldırılamadı, elle kaldırın: %s)" % ', '.join(kalan))
    else:
        log.push("  (bu iş için DİA'da işaretlenen %d satırın işareti kaldırıldı)" % len(fnolar))


def _bol(yol, istenen, hedefler):
    """Toplu PDF'i fatura no'ya göre böler. Dönüş: ({fatura no: yol}, {fatura no: hata}, istenmeyen fatura nolar)"""
    import pypdf
    r = pypdf.PdfReader(yol)
    gruplar = []
    for i, p in enumerate(r.pages):
        nolar = sorted(set(_FNO_METIN.findall(p.extract_text() or '')))
        if len(nolar) == 1 and gruplar and gruplar[-1][0] == nolar[0]:
            gruplar[-1][1].append(i)
        elif len(nolar) == 1:
            gruplar.append((nolar[0], [i]))
        elif not nolar and gruplar:
            gruplar[-1][1].append(i)   # devam sayfası
        else:
            raise Dur("toplu PDF'in %d. sayfasında fatura no okunamadı" % (i + 1))
    alinan, hata, fazla = {}, {}, []
    sayi = {}
    for fno, _s in gruplar:
        sayi[fno] = sayi.get(fno, 0) + 1
    for fno, sayfalar in gruplar:
        if fno not in istenen:
            fazla.append(fno)
            continue
        if sayi[fno] > 1:
            hata[fno] = "toplu PDF'te bu fatura %d yerde çıktı" % sayi[fno]
            continue
        hedef = hedefler[fno]
        gecici = hedef[:-4] + '.alınıyor.pdf'
        w = pypdf.PdfWriter()
        for i in sayfalar:
            w.add_page(r.pages[i])
        with open(gecici, 'wb') as f:
            w.write(f)
        b = oku(gecici)
        if b.get('hata') or b.get('faturaNolar') != [fno]:
            hata[fno] = "bölünen PDF'in içinde %s çıktı" % (', '.join(b.get('faturaNolar') or []) or b.get('hata') or 'fatura no yok')
            try:
                os.remove(gecici)
            except OSError:
                pass
            continue
        os.replace(gecici, hedef)
        alinan[fno] = hedef
    return alinan, hata, fazla


def _toplu(tablo, istenen, hedefler, klasor, durmali, haber, en_cok=None):
    """Dönüş: ({fatura no: yol}, {fatura no: hata}, görülen set, sona gelindi mi)"""
    isaretlenen, gorulen, sona = _toplu_isaretle(tablo, istenen, durmali, haber, en_cok)
    if not isaretlenen:
        return {}, {}, gorulen, sona
    log.push('  toplu: %d fatura işaretlendi, tek PDF olarak kaydediliyor…' % len(isaretlenen))
    kl = os.path.join(klasor or KLASOR, '_toplu')
    os.makedirs(kl, exist_ok=True)
    yol = os.path.join(kl, 'EARSIV_%s.pdf' % time.strftime('%Y%m%d_%H%M%S'))
    t1 = time.time()
    _pdf_kaydet(yol)
    # DİA büyük dosyayı yazmayı bitirsin: okunabilene dek bekle
    son, okundu = time.time() + 30, None
    while time.time() < son:
        try:
            import pypdf
            n = len(pypdf.PdfReader(yol).pages)
            if n >= len(isaretlenen):
                okundu = n
                break
        except Exception:
            pass
        time.sleep(0.5)
    if not okundu:
        raise Dur("toplu PDF okunamadı ya da eksik (%s)" % yol)
    # 05.12.2026: DİA kaydettikten sonra işaretleri kendisi kaldırıyor; kalırsa (Giden Kutusu'nda denenmemişti) bu iş kaldırır.
    # Süzgeçle gizlenen işaretli satırlar da PDF'e giriyor (ETC3038 olayı), o yüzden işaret bırakılmaz.
    t2 = time.time()
    # 05.12.2026 hız: önceden her fatura için tablo ayrı okunuyordu (68 fatura = 68 okuma); şimdi her turda tek okuma
    def isaretli_kalan():
        return {_satir_fno(x) for x in _satirlar(_tablo(_pencere(), tablo)) if _satir_fno(x) in isaretlenen and _isaretli(x)}
    try:
        if not _bekle(lambda: not isaretli_kalan(), 3.0, 'işaretler kalktı mı'):
            _isaret_kaldir(tablo, isaretli_kalan())
    except Exception as e:
        log.push('  (işaret kontrolü yapılamadı: %s)' % e)
    alinan, hata, fazla = _bol(yol, isaretlenen, hedefler)
    if fazla:
        log.push("  (toplu PDF'te istenmeyen %d fatura da vardı, kullanılmadı: %s)" % (len(fazla), ', '.join(fazla[:8])))
    if not hata and len(alinan) == len(isaretlenen):
        try:
            os.remove(yol)
        except OSError:
            pass
    else:
        log.push('  (toplu PDF incelemek için bırakıldı: %s)' % yol)
    log.push('  toplu: %d sayfa → %d fatura ayrıldı · PDF kaydı %.0f sn, bölme %.0f sn' % (okundu, len(alinan), t2 - t1, time.time() - t2))
    return alinan, hata, gorulen, sona


def var_olan_mi(fno, pazar, klasor=None):
    """Bu faturanın PDF'i klasörde var ve içinde yalnız bu fatura mı (DİA'ya dokunmaz)"""
    y = hedef_yol(fno, pazar, klasor)
    try:
        return os.path.isfile(y) and oku(y).get('faturaNolar') == [fno]
    except Exception:
        return False


def pdf_al(faturalar, durmali=lambda: False, bildir=None, klasor=None, yenile=False, yontem='tek', var_olan=False, sekmeler=(0, 1),
           tam_tarama=False):
    """faturalar: [(fatura no, pazaryeri adı[, 'giden'])] (yalnız ETC; üçüncüsü "büyük ihtimalle gönderilmiş" tahmini: önce
    Giden Kutusu'na bakılır). Dönüş: {fatura no: {'ok': bool, 'yol' | 'neden', 'sekme'}}.
    Gönderilmiş (2 Giden Kutusu) faturanın PDF'i klasörde varsa yeniden alınmaz; gönderilmemişinki her seferinde yeniden alınır
    (fatura DİA'da düzeltilmiş olabilir). bildir(fno, None) başlarken, bildir(fno, sonuç) bitince."""
    def haber(n, x=None):
        if bildir:
            try:
                bildir(n, x)
            except Exception:
                pass
    sonuc = {}
    tahmin = {str(x[0]): (x[2] if len(x) > 2 else '') for x in faturalar}
    faturalar = [(x[0], x[1]) for x in faturalar if FNO.match(str(x[0] or ''))]
    if not faturalar:
        return sonuc
    eski = kayitlar()
    eski_sekme = {str(x.get('faturaNo')): x.get('sekme') for x in eski.values()}
    hedefler = {}
    for n, p in faturalar:
        hedefler[n] = hedef_yol(n, p, klasor)
        os.makedirs(os.path.dirname(hedefler[n]), exist_ok=True)
    # 05.12.2026 (kullanıcı: "gönderilecek faturalar ve giden faturalara bakacağını belirleyebilelim yada ikisini de"):
    # sekmeler = bakılacak sekmeler (0: Gönderilecek, 1: Giden Kutusu). Seçilmeyen sekmedeki fatura 'sekme_disi' olur.
    sekmeler = tuple(i for i in (0, 1) if i in (sekmeler or (0, 1))) or (0, 1)
    izinli_kod = {SEKMELER[i][2] for i in sekmeler}
    kalan = []
    for n, _p in faturalar:
        # var_olan (05.12.2026, "Tümünü karşılaştır"): gönderilmemiş olsa da klasördeki PDF kullanılır
        if not yenile and (var_olan or eski_sekme.get(n) == 'giden') and os.path.isfile(hedefler[n]) and (oku(hedefler[n]).get('faturaNolar') == [n]):
            if len(sekmeler) < 2 and eski_sekme.get(n) and eski_sekme.get(n) not in izinli_kod:
                sonuc[n] = {'ok': False, 'neden': 'sekme_disi'}
                continue
            sonuc[n] = {'ok': True, 'yol': hedefler[n], 'sekme': eski_sekme.get(n) or '', 'eski': True}
            if not var_olan:   # yüzlercesinde site her biri için ayrı yazılmasın
                haber(n, sonuc[n])
        else:
            kalan.append(n)
    if not kalan:
        return sonuc
    log.push("E-arşiv PDF (%s): %d fatura E-Arşiv Giden Kutusu'ndan alınacak (%s)" % (
        'toplu' if yontem == 'toplu' else 'tek tek', len(kalan), ', '.join(kalan[:12]) + (' …' if len(kalan) > 12 else '')))
    ilk_suzgec, durdu = {}, False
    # Sekme sırası: gönderilmemiş sayılanlar önce "1 Gönderilecek"te, gönderilmiş sayılanlar önce "2 Giden Kutusu"nda aranır;
    # bulunamayan öbür sekmeye geçer (her sekmeye bir kez bakılır)
    bakildi = {n: {i for i in (0, 1) if i not in sekmeler} for n in kalan}   # seçilmeyen sekmeye bakılmış sayılır

    def _ilk_sekme(n):
        p = 1 if tahmin.get(n) == 'giden' else 0
        return p if p not in bakildi[n] else 1 - p
    bekleyen = {0: [n for n in kalan if _ilk_sekme(n) == 0], 1: [n for n in kalan if _ilk_sekme(n) == 1]}
    try:
        if tam_tarama:
            # 05.12.2026 (kullanıcı: "giden kutusunda 68 fatura var ... tekrar baktırmak istiyorum ... sadece bunları"):
            # "1 Gönderilecek Faturalar" süzgeçsiz BAŞTAN SONA gezilir; orada görünen (istenen listesindeki) her e-arşiv
            # işaretlenir, TOPLU_PARCA'lık tek PDF'lerle yeniden alınır. Orada görünmeyen fatura gönderilmiştir: 'sekme_disi'.
            # Tek tek yönteme düşülmez (yüzlerce faturada saatler sürerdi); tarama olmazsa iş hatayla biter.
            adi, tablo, sekme_kodu = SEKMELER[0]
            w = _sekme(adi)
            ilk_suzgec.setdefault(tablo, (adi, _suzgec_oku(w, tablo)))
            # kullanıcı (05.12.2026): "başka e-arşiv faturanın pdf ini almaması için fatura no kısmına etc yaz"
            if _suzgec_oku(w, tablo).upper() != 'ETC':
                _suzgec_yaz(tablo, 'ETC')
            _bekle(lambda: (lambda st: bool(st) and all(_satir_fno(s).startswith('ETC') for s in st if _satir_fno(s)))(
                _satirlar(_tablo(_pencere(), tablo))), 3.0, 'süzgeç uygulandı')
            gorulen_tum, kal = set(), set(kalan)
            for _gec in range(20):
                if not kal or durmali():
                    break
                alinan, hatali, gorulen, sona = _toplu(tablo, kal, hedefler, klasor, durmali, haber, en_cok=TOPLU_PARCA)
                gorulen_tum |= gorulen
                for n, y in alinan.items():
                    sonuc[n] = {'ok': True, 'yol': y, 'sekme': sekme_kodu}
                    haber(n, sonuc[n])
                for n, h in hatali.items():
                    sonuc[n] = {'ok': False, 'neden': h, 'sekme': sekme_kodu}
                    log.push('  ✗ %s (toplu): %s' % (n, h))
                    haber(n, sonuc[n])
                kal = {n for n in kal if n not in sonuc}
                if sona:   # tablonun sonuna gelindi: kalanlardan görünmeyenler bu sekmede yok
                    kal = {n for n in kal if n in gorulen_tum}
                if ILERLEME[0]:
                    try:
                        ILERLEME[0](len(gorulen_tum & set(kalan)), bool(sona))
                    except Exception:
                        pass
                if not alinan and not hatali:
                    break
            log.push("  Gönderilecek Faturalar tarandı: %d e-arşiv bulundu, %d PDF yeniden alındı" % (
                len(gorulen_tum & set(kalan)), sum(1 for n in kalan if (sonuc.get(n) or {}).get('ok'))))
            for n in kalan:
                if n not in sonuc:
                    sonuc[n] = {'ok': False, 'neden': 'sekme_disi' if n not in gorulen_tum else 'durduruldu' if durmali() else 'alınamadı'}
            return sonuc
        if yontem == 'toplu':
            # 05.12.2026 (kullanıcı: "tek tek yapıyor ... toplu şekilde yapsın"): toplu artık İKİ sekmede de. Süzgece fatura
            # no'nun son iki hanesi atılmış hali yazılır (DİA süzgeci "içerir": ETC20260000029 → 2900–2999, en çok 100 satır);
            # o gruptaki istenenler işaretlenip TEK PDF'e alınır. Önce her fatura tahmin edilen sekmede, sonra öbüründe aranır.
            # Toplu olmayan / bulunamayan grup tek tek yönteme kalır.
            for gecis in (0, 1):
                for i in (0, 1):
                    if durmali():
                        break
                    liste = [n for n in kalan if n not in sonuc and i not in bakildi[n]
                             and (((tahmin.get(n) == 'giden') == (i == 1)) == (gecis == 0))]
                    if not liste:
                        continue
                    adi, tablo, sekme_kodu = SEKMELER[i]
                    try:
                        w = _sekme(adi)
                        ilk_suzgec.setdefault(tablo, (adi, _suzgec_oku(w, tablo)))
                        gruplar = {}
                        for n in liste:
                            gruplar.setdefault(n[:-2], []).append(n)
                        for on in sorted(gruplar, reverse=True):
                            grup = sorted(gruplar[on], reverse=True)
                            for j in range(0, len(grup), EN_COK):
                                if durmali():
                                    raise Dur('durduruldu')
                                parca = set(grup[j:j + EN_COK])
                                _suzgec_yaz(tablo, on)
                                _bekle(lambda: (lambda st: bool(st) and all(_satir_fno(s).startswith(on) for s in st if _satir_fno(s)))(
                                    _satirlar(_tablo(_pencere(), tablo))), 3.0, 'süzgeç uygulandı')
                                try:
                                    alinan, hatali, gorulen, sona = _toplu(tablo, parca, hedefler, klasor, durmali, haber)
                                except Dur as e:
                                    if _acik_pencere() or str(e) == 'durduruldu':
                                        raise
                                    log.push('  Toplu (%s, %s…) olmadı: %s — bunlar tek tek denenecek' % (adi, on, e))
                                    continue
                                for n, y in alinan.items():
                                    sonuc[n] = {'ok': True, 'yol': y, 'sekme': sekme_kodu}
                                    log.push('  ✓ %s PDF (toplu, %s) → %s' % (n, adi, y))
                                    haber(n, sonuc[n])
                                for n, h in hatali.items():
                                    log.push('  ✗ %s (toplu): %s — tek tek denenecek' % (n, h))
                                if sona:   # grup sonuna kadar gezildi: görünmeyen bu sekmede yok
                                    for n in parca:
                                        if n not in gorulen:
                                            bakildi[n].add(i)
                    except Dur as e:
                        log.push('  Toplu alma durdu (%s): %s — kalanlar tek tek alınacak' % (adi, e))
                        if _acik_pencere() or str(e) == 'durduruldu':
                            raise
            kal = [n for n in kalan if n not in sonuc]
            bekleyen = {0: [n for n in kal if 0 not in bakildi[n]], 1: [n for n in kal if 0 in bakildi[n] and 1 not in bakildi[n]]}
        if durmali():
            durdu = True
        for i in (0, 1, 0):
            liste, bekleyen[i] = [n for n in bekleyen[i] if n not in sonuc], []
            if not liste or durdu:
                continue
            adi, tablo, sekme_kodu = SEKMELER[i]
            w = _sekme(adi)
            ilk_suzgec.setdefault(tablo, (adi, _suzgec_oku(w, tablo)))
            for n in liste:
                if durmali():
                    durdu = True
                    break
                haber(n)
                bakildi[n].add(i)
                try:
                    if _bir_fatura(tablo, n, hedefler[n]):
                        sonuc[n] = {'ok': True, 'yol': hedefler[n], 'sekme': sekme_kodu}
                        log.push('  ✓ %s PDF (%s) → %s' % (n, adi, hedefler[n]))
                        haber(n, sonuc[n])
                    elif 1 - i not in bakildi[n]:
                        bekleyen[1 - i].append(n)
                except Dur as e:
                    sonuc[n] = {'ok': False, 'neden': str(e), 'sekme': sekme_kodu}
                    log.push('  ✗ %s: %s' % (n, e))
                    haber(n, sonuc[n])
                    if _acik_pencere():
                        durdu = True   # açık kalan pencere var: devam edilmez, hiçbir şeye basılmaz
                        raise Dur('DİA\'da beklenmeyen bir pencere açık kaldı (%s); PDF alma durduruldu' % e)
        for n in kalan:
            if n not in sonuc and len(bakildi[n]) == 2:
                if len(sekmeler) < 2:   # yalnız bir sekmeye bakıldı: orada yoksa öbür sekmededir, sonuca sayılmaz
                    sonuc[n] = {'ok': False, 'neden': 'sekme_disi'}
                    continue
                sonuc[n] = {'ok': False, 'neden': "E-Arşiv Giden Kutusu'nda bulunamadı (Gönderilecek Faturalar'da ve Giden Kutusu'nda yok; "
                                                  "arşivlendiyse görünmez)"}
                haber(n, sonuc[n])
    except Exception as e:
        neden = str(e) if isinstance(e, ortak.Hata) else '%s: %s' % (type(e).__name__, e)
        log.push('  E-arşiv PDF adımı durdu: ' + neden)
        SON_HATA[0] = neden
        for n, _p in faturalar:
            if n not in sonuc:
                # 05.12.2026: tam taramada tek bir hata 180 faturayı "alınamadı" yapıyordu: kayda yazılmaz (denenmedi),
                # iş hatayla biter (SON_HATA)
                sonuc[n] = {'ok': False, 'neden': 'denenmedi' if tam_tarama else neden}
    finally:
        # süzgeçler kullanıcının bıraktığı haline, ilk sekmeye dönülür (açık pencere varsa hiçbir şeye dokunulmaz)
        if ilk_suzgec and not _acik_pencere():
            try:
                for tablo, (adi, metin) in reversed(list(ilk_suzgec.items())):
                    _sekme(adi)
                    if _suzgec_oku(_pencere(), tablo).lower() != metin.lower():
                        _suzgec_yaz(tablo, metin)
                _sekme(SEKMELER[0][0])
            except Exception as e:
                log.push('  (E-Arşiv Giden Kutusu süzgeci eski haline getirilemedi: %s)' % e)
    for n, _p in faturalar:
        if n not in sonuc:
            sonuc[n] = {'ok': False, 'neden': 'durduruldu' if durmali() else 'denenmedi'}
    return sonuc


# ---------------------------------------------------------------- sitede görmek için geçici kopya
# Kullanıcı kararı (04.12.2026): PDF sitede hızlıca görülebilsin diye Appwrite'a konur, en çok 1 gün durur, sonra silinir;
# kalıcı kopya Masaüstü + Drive'da. Siparişle AYNI çıkanlar konmaz; yalnız sorunlu çıkanlar (ve sitede istenince). İkinci
# dosya kutusu ücretsiz planda açılamadığı için PDF, yalnız Yönetici ve Kesimci'nin okuyabildiği "gecici_pdf" tablosunda
# (base64) durur. Pazaryeri linkleri olan "faturalar" kutusuna HİÇBİR ZAMAN dokunulmaz.
GECICI_TABLO = 'gecici_pdf'
GECICI_SAAT = 24
GECICI_EN_BUYUK = 3 * 1024 * 1024
_GECICI = {'yok': 0.0}   # tablo yoksa (kurulmamışsa) bir saat yeniden denenmez


def _aw():
    import appwrite_gonder as aw
    ay = dict(aw.AYAR, anahtar=aw.anahtar())
    if not ay['anahtar']:
        raise ortak.Hata('Appwrite anahtarı bu bilgisayarda yok')
    return aw, ay


def _gecici_yol(ay, ek=''):
    return '/tablesdb/%s/tables/%s/rows%s' % (ay['veritabaniId'], GECICI_TABLO, ek)


def gecici_yukle(no, fno, yol):
    """PDF'i geçici tabloya koyar (satır kimliği = fatura no; varsa üstüne yazılır). Dönüş: {'id', 'bitis'} ya da hata."""
    import base64
    if time.time() - _GECICI['yok'] < 3600:
        raise ortak.Hata("Appwrite'ta geçici PDF tablosu yok")
    # 14.12.2026: bağlantı hatasından sonra 5 dk denenmez (her PDF 60 sn bekletiyordu)
    if time.time() - _GECICI.get('baglanti', 0.0) < 300 or not ortak.appwrite_erisilebilir():
        _GECICI['baglanti'] = time.time()
        raise ortak.Hata("Appwrite'a ulaşılamıyor (internet yok); PDF siteye konmadı")
    if not FNO.match(str(fno or '')):
        raise ortak.Hata('Fatura numarası beklenen biçimde değil: %s' % fno)
    aw, ay = _aw()
    with open(yol, 'rb') as f:
        veri = f.read()
    if not veri.startswith(b'%PDF') or len(veri) > GECICI_EN_BUYUK:
        raise ortak.Hata('PDF dosyası beklenen gibi değil (%d bayt)' % len(veri))
    govde = {'data': {'fatura': fno, 'siparis': str(no or '')[:40], 'bilgisayar': ortak.BILGISAYAR[:128],
                      'veri': base64.b64encode(veri).decode('ascii')}}
    try:
        aw.istek(ay, 'PUT', _gecici_yol(ay, '/' + fno), govde, sure=60)
    except ValueError as e:
        if 'HTTP 404' in str(e):
            _GECICI['yok'] = time.time()
            raise ortak.Hata("Appwrite'ta geçici PDF tablosu yok (gecici_pdf kurulmamış)")
        raise ortak.Hata('Appwrite: %s' % str(e)[:200])
    except aw.BaglantiYok as e:
        if not str(e).startswith('HTTP '):
            _GECICI['baglanti'] = time.time()
        raise ortak.Hata("Appwrite'a yazılamadı: %s" % str(e)[:200])
    return {'id': fno, 'bitis': time.time() + GECICI_SAAT * 3600 - 300}


def gecici_temizle():
    """Geçici tablodaki 24 saatten eski PDF'leri siler (kendi yazdıklarımızı; tabloda başka bir şey yok). Dönüş: silinen sayısı.
    Tablo yoksa ya da internet yoksa sessizce 0."""
    import datetime as _dt
    import json as _json
    import urllib.parse
    if time.time() - _GECICI['yok'] < 3600 or time.time() - _GECICI.get('baglanti', 0.0) < 300 or not ortak.appwrite_erisilebilir():
        return 0
    try:
        aw, ay = _aw()
    except ortak.Hata:
        return 0
    sinir = (_dt.datetime.now(_dt.timezone.utc) - _dt.timedelta(hours=GECICI_SAAT)).strftime('%Y-%m-%dT%H:%M:%S.000+00:00')
    q = [{'method': 'lessThan', 'attribute': '$updatedAt', 'values': [sinir]}, {'method': 'select', 'values': ['$id', 'fatura']},
         {'method': 'limit', 'values': [100]}]
    yol = _gecici_yol(ay) + '?' + urllib.parse.urlencode([('queries[]', _json.dumps(x)) for x in q] + [('total', 'false')])
    try:
        satirlar = aw.istek(ay, 'GET', yol, None).get('rows', [])
    except ValueError as e:
        if 'HTTP 404' in str(e):
            _GECICI['yok'] = time.time()
        return 0
    except Exception:
        return 0
    sil = 0
    for r in satirlar:
        rid = str(r.get('$id') or '')
        if not FNO.match(rid):
            continue   # yalnız bizim koyduklarımız (kimlik = e-arşiv fatura no)
        try:
            aw.istek(ay, 'DELETE', _gecici_yol(ay, '/' + rid), None)
            sil += 1
        except Exception:
            pass
    if sil:
        log.push('  (sitedeki geçici e-arşiv PDF kopyalarından %d tanesi 24 saat dolduğu için silindi)' % sil)
    return sil


def drive_yedekle(yol, fno, pazar):
    try:
        import trendyol_fatura as tf
        return tf.drive_yedekle(yol, fno, os.path.join('E-Arşiv', pazar if pazar in ALT_KLASORLER else 'Diğer'))
    except Exception:
        return ''


# 16.12.2026 (ETC2026000003389): Kaydet'e basılıp yanıt gelmeyen sipariş KONTROL EDİLECEK diye kilitlendi, fatura DİA'ya
# kaydolmadı; DİA aynı numarayı sonraki siparişe verdi. Numara iki siparişte görününce PDF yanlış siparişle karşılaştırılıp
# "Tutmuyor" deniyor, numaranın gerçek sahibi ise hiç karşılaştırılmıyordu.
def numara_sahibi(no, kes):
    """Kilitli (KONTROL, fiş no'suz) siparişin fatura numarası, kaydı doğrulanmış (fiş no'lu) başka siparişteyse o
    siparişin no'su; değilse ''. Yalnız okur."""
    r = (kes or {}).get(no) or {}
    fno = str(r.get('faturaNo') or '')
    if not fno or r.get('fis') or not (r.get('kontrol') or r.get('not') == 'KONTROL EDİLECEK'):
        return ''
    l = [n for n, x in kes.items() if n != no and (x or {}).get('faturaNo') == fno and x.get('fis')
         and not (x.get('kontrol') or x.get('not') == 'KONTROL EDİLECEK')]
    return l[0] if len(l) == 1 else ''


def kaydolmadi_sonucu(no, kes):
    """numara_sahibi doluysa karsilastir() biçiminde sonuç, değilse None. DİA faturayı başka numarayla da kaydetmiş
    olabilir (04.11.2026 Nesli Gülay); bu yüzden "önce DİA'da bakın" denir, kilit kendiliğinden AÇILMAZ."""
    s = numara_sahibi(no, kes)
    if not s:
        return None
    m = "Fatura DİA'ya kaydolmamış görünüyor; numarası %s faturasına verildi (%s). DİA'da sipariş no ile bakın, yoksa kilidi açıp yeniden kesin" % (
        str(kes[s].get('isim') or '?')[:30], s)
    return {'genel': 'hata', 'ozet': m, 'kontroller': [['Kayıt', 'hata', m]]}


# ---------------------------------------------------------------- hepsi bir arada
def kontrol_et(nolar, kes, siparisler, durmali=lambda: False, bildir=None, klasor=None, yontem='tek', var_olan=False,
               sekmeler=(0, 1), disari=None, tam_tarama=False, yenile=False):
    """disari (liste verilirse): seçilen sekmede olmadığı için sayılmayan sipariş no'ları buna eklenir (05.12.2026)"""
    """nolar: sipariş numaraları (kesim kaydında ETC fatura no'su olan). siparisler: {sipariş no: sipariş}.
    PDF'ler DİA'dan alınır, okunur, siparişle karşılaştırılır, earsiv_pdf.json'a yazılır.
    Dönüş: {sipariş no: kayıt} kayıt: {'faturaNo', 'zaman', 'sekme', 'dosya', 'bilgi', 'sonuc'} ya da {'faturaNo', 'hata'}"""
    import datetime as _dt
    fno_no, faturalar, kaydolmayan = {}, [], {}
    simdi = _dt.datetime.now()
    for no in nolar:
        fno = str((kes.get(no) or {}).get('faturaNo') or '')
        if FNO.match(fno):
            ks = kaydolmadi_sonucu(no, kes)
            if ks:   # numara başka siparişin: PDF'i bu siparişle karşılaştırılmaz
                kaydolmayan[no] = {'v': SURUM, 'faturaNo': fno, 'zaman': ortak.tr_zaman(),
                                   'zamanS': time.strftime('%Y-%m-%d %H:%M:%S'), 'sekme': '', 'sonuc': ks}
                continue
            fno_no[fno] = no
            kz = ortak.kesim_zamani(kes.get(no) or {})
            # 2 günden eski kesilen büyük ihtimalle entegratöre gönderilmiştir: önce Giden Kutusu'na bakılır (yalnız sıra)
            faturalar.append((fno, pazar_adi(no), 'giden' if kz and (simdi - kz).days >= 2 else ''))

    def bildir_(fno, x):
        if bildir:
            no_ = fno_no.get(fno, fno)
            # 23.12.2026 (kullanıcı: "canlı olarak pdf'in geldiği görüntülensin"): PDF alınır alınmaz siparişle karşılaştırılır,
            # sonuç siteye hemen gider (iş sonunda yine hepsi baştan karşılaştırılıp kaydedilir)
            if x and x.get('ok') and x.get('yol'):
                try:
                    s_ = karsilastir(oku(x['yol']), (siparisler or {}).get(no_) or {}, kes.get(no_) or {})
                    x = dict(x, g=s_.get('genel') or '', oz=str(s_.get('ozet') or '')[:240])
                except Exception:
                    pass
            bildir(no_, x)
    yontem = yontem if yontem in YONTEMLER else 'tek'
    if tam_tarama:   # 05.12.2026: Gönderilecek'tekilerin hepsi DİA'dan yeniden (klasördeki eski PDF kullanılmaz)
        al = pdf_al(faturalar, durmali, bildir_, klasor, yenile=True, yontem='toplu', sekmeler=(0,), tam_tarama=True)
    elif not var_olan:
        # yenile (23.12.2026 sitede "Tekrar kontrol et"): klasörde PDF'i olsa da DİA'dan yeniden alınır
        al = pdf_al(faturalar, durmali, bildir_, klasor, yenile=bool(yenile), yontem=yontem, sekmeler=sekmeler)
    else:
        # "Tümünü karşılaştır": klasörde PDF'i olanlar DİA'ya gidilmeden; olmayanlar EN_COK'luk parçalarla DİA'dan
        hazir = [x for x in faturalar if var_olan_mi(x[0], x[1], klasor)]
        eksik = [x for x in faturalar if x not in hazir]
        log.push("E-arşiv tümü: %d faturanın PDF'i klasörde var (DİA'ya gidilmez), %d fatura DİA'dan alınacak" % (len(hazir), len(eksik)))
        al = pdf_al(hazir, durmali, bildir_, klasor, yontem=yontem, var_olan=True, sekmeler=sekmeler) if hazir else {}
        for i in range(0, len(eksik), EN_COK):
            if durmali():
                break
            al.update(pdf_al(eksik[i:i + EN_COK], durmali, bildir_, klasor, yontem=yontem, sekmeler=sekmeler))
    eski_k = kayitlar()
    yeni = dict(kaydolmayan)
    for fno, x in al.items():
        no = fno_no.get(fno)
        if not no:
            continue
        if not x.get('ok') and x.get('neden') == 'sekme_disi':
            if disari is not None:
                disari.append(no)
            continue
        if not x.get('ok') and str(x.get('neden') or '') in ('durduruldu', 'denenmedi'):
            continue   # 05.12.2026: iptal edilen işte sıra gelmeyenler "alınamadı" diye yazılmaz
        kayit = {'v': SURUM, 'faturaNo': fno, 'zaman': ortak.tr_zaman(), 'zamanS': time.strftime('%Y-%m-%d %H:%M:%S'), 'sekme': x.get('sekme') or ''}
        if not x.get('ok'):
            kayit['hata'] = str(x.get('neden') or 'alınamadı')[:300]
        else:
            b = oku(x['yol'])
            kayit['dosya'] = x['yol']
            kayit['bilgi'] = b
            kayit['sonuc'] = karsilastir(b, (siparisler or {}).get(no) or {}, kes.get(no) or {})
            if not x.get('eski'):
                y = drive_yedekle(x['yol'], fno, pazar_adi(no))
                if y:
                    kayit['yedek'] = y
            elif (eski_k.get(no) or {}).get('yedek'):
                kayit['yedek'] = eski_k[no]['yedek']   # yeniden kullanılan PDF'in Drive yedeği kaydından düşmesin
            # sorunlu çıkan PDF sitede görülebilsin (24 saat); aynı çıkan konmaz
            if kayit['sonuc'].get('genel') in ('hata', 'uyari'):
                try:
                    kayit['yukleme'] = gecici_yukle(no, fno, x['yol'])
                except Exception as e:
                    kayit['yuklemeHata'] = str(e)[:200]
        yeni[no] = kayit
    if yeni:
        _kaydet(yeni)
    okunan_kaydet()
    try:
        gecici_temizle()
    except Exception:
        pass
    return yeni


def siteye_koy(nolar):
    """Sitede "PDF'i getir" (sorunsuz çıkanlar için, istenince): kayıttaki PDF geçici tabloya konur. Dosya Masaüstü'nde yoksa
    Drive yedeğinden alınır. DİA'ya dokunmaz. Dönüş: {sipariş no: '' (kondu) | hata metni}"""
    k = kayitlar()
    sonuc, yeni = {}, {}
    for no in nolar:
        r = k.get(no)
        if not r or not r.get('faturaNo') or r.get('hata'):
            sonuc[no] = "bu faturanın PDF'i alınmamış"
            continue
        yol = next((y for y in (r.get('dosya'), r.get('yedek')) if y and os.path.isfile(y)), None)
        if not yol:
            sonuc[no] = "PDF bilgisayarda (Masaüstü\\E-Arşiv Faturalar) ve Drive'da bulunamadı"
            continue
        try:
            r = dict(r, yukleme=gecici_yukle(no, r['faturaNo'], yol))
            r.pop('yuklemeHata', None)
            yeni[no] = r
            sonuc[no] = ''
        except Exception as e:
            sonuc[no] = str(e)[:200]
    if yeni:
        _kaydet(yeni)
    return sonuc


def son_kesilenler(kes, gun, pazar=''):
    """Son `gun` günde bu uygulamayla kesilmiş e-arşivlerin sipariş no'ları, en yeni önce (en çok TUMU_EN_COK).
    pazar: 'Trendyol' / 'Hepsiburada' / 'N11' verilirse yalnız o (sınırdan önce süzülür)"""
    import datetime as _dt
    sinir = _dt.datetime.now() - _dt.timedelta(days=gun)
    l = []
    for no, x in (kes or {}).items():
        kz = ortak.kesim_zamani(x or {})
        if pazar and pazar_adi(no) != pazar:
            continue
        if kz and kz >= sinir and FNO.match(str((x or {}).get('faturaNo') or '')) and re.match(r'^(HB-|N11-|PZ-|KT-)?\d{5,20}$', str(no)):
            l.append((kz, no))
    l.sort(reverse=True)
    return [no for _kz, no in l][:TUMU_EN_COK]


def dogrula_ozeti(nolar, kes):
    """Sitedeki "E-arşivleri doğrula" sonucu (05.12.2026): kayıttaki son PDF sonuçlarından sade özet. DİA'ya dokunmaz."""
    k = kayitlar()
    oz = {'toplam': len(nolar), 'sorunsuz': 0, 'sorunlu': [], 'alinamadi': [], 'bakilmadi': 0}
    for no in nolar:
        x, fno = k.get(no) or {}, str((kes.get(no) or {}).get('faturaNo') or '')
        satir = {'n': no, 'f': fno, 'ad': str((kes.get(no) or {}).get('isim') or '')[:60], 'pz': pazar_adi(no)}
        if not x or str(x.get('faturaNo') or '') != fno:
            oz['bakilmadi'] += 1
        elif x.get('hata'):
            oz['alinamadi'].append(dict(satir, oz=str(x['hata'])[:200]))
        elif (x.get('sonuc') or {}).get('genel') in ('hata', 'uyari'):
            oz['sorunlu'].append(dict(satir, oz=str(x['sonuc'].get('ozet') or '')[:240], g=x['sonuc']['genel']))
        else:
            oz['sorunsuz'] += 1
    oz['sorunlu'] = oz['sorunlu'][:100]
    oz['alinamadi'] = oz['alinamadi'][:50]
    return oz


def ozet_metni(yeni):
    """Kesim sonu / Telegram için kısa özet."""
    if not yeni:
        return ''
    ok = [n for n, x in yeni.items() if (x.get('sonuc') or {}).get('genel') == 'ok']
    sorun = [(n, x) for n, x in yeni.items() if (x.get('sonuc') or {}).get('genel') in ('hata', 'uyari')]
    alinamayan = [(n, x) for n, x in yeni.items() if x.get('hata')]
    m = 'E-ARŞİV PDF: %d fatura · %d tanesi siparişle aynı' % (len(yeni), len(ok))
    for n, x in sorun[:12]:
        m += '\n   – %s %s: %s' % (x.get('faturaNo'), n, (x.get('sonuc') or {}).get('ozet', '')[:200])
    for n, x in alinamayan[:8]:
        m += '\n   – %s %s: PDF ALINAMADI — %s' % (x.get('faturaNo'), n, x['hata'][:140])
    if not sorun and not alinamayan:
        m += "\n   DİA'da E-Arşiv Giden Kutusu → Entegratöre Gönder'e basabilirsiniz."
    else:
        m += "\n   Sorunlu olanları göndermeden önce DİA'da kontrol edin (sitede Fatura kes → Karşılaştır)."
    return m
