# WaweFinance for DİA: kesilen faturaları siparişle karşılaştırma (03.12.2026, kullanıcı: "hem mailleri karşılaştırsın hem
# tutarları hem notları onun için bir şey ekle siteye"). Sitedeki "Fatura kes → Karşılaştır" sekmesi.
#
# Her kesilmiş sipariş için üç şey bakılır; HİÇBİR ŞEY DEĞİŞTİRİLMEZ (DİA'da kaydetme/silme yok, kayıtlara yazılmaz,
# KONTROL işareti kaldırılmaz, pazaryerine bir şey gönderilmez):
#   Tutar   : faturanın tutarı (DİA Fatura Listesi Genel Toplam, e-faturada PDF) siparişin tutarıyla aynı mı; kesimden sonra
#             siparişin tutarı değişmiş mi (kesim kaydındaki tutar).
#   E-posta : faturadaki e-posta (e-arşivde DİA Fatura Listesi'nin E-Posta sütunu, e-faturada PDF) siparişin e-postasıyla
#             aynı mı. E-arşivde (ETC) DİA faturayı bu adrese gönderir; pazaryerinde fatura görünüyorsa e-posta doğru adrese
#             ulaşmıştır. Görünmüyorsa: DİA'da "Entegratöre Gönder" bekliyor olabilir ya da e-posta yanlış.
#   Not     : faturanın açıklamasında bu siparişin numarası mı yazıyor ("Sipariş No : 4180477790"); DİA'da açıklamasında bu
#             numara geçen başka fatura var mı. E-faturada PDF'teki not da bakılır.
# İki aşama: (1) hızlı karşılaştırma DİA'ya dokunmaz (sipariş + kesim kaydı + klasördeki PDF + pazaryerindeki fatura durumu);
# (2) "DİA'dan oku" Fatura Listesi'ni SALT OKUNUR okur (yalnız süzgeç hücrelerine yazılır), sonucu karsilastir_dia.json'a
# saklar; sonraki karşılaştırmalar onu da kullanır.
# 03.12.2026 DİA denemesi: Kasım'daki faturaların Açıklama'sı BOŞ (sipariş no açıklamaya o tarihte yazılmıyordu); açıklamayla
# aranınca "yok" çıkıyordu. Bu yüzden fatura, kesim kaydındaki FATURA NO ile aranır; açıklama o satırdan okunur. Fatura
# Listesi'nde "E-Posta" sütunu var (solda, Cari/Firma'nın yanında; e-faturalarda boş).
import os
import re
import time

import ortak

DIA_DOSYA = 'karsilastir_dia.json'
DIA_SURUM = 3          # karsilastir_dia.json kaydının biçimi (1: açıklamayla arama; 2: e-posta yanlış boş okunabiliyordu)
EN_COK_DIA = 40
YENI_SAAT = 24         # e-arşiv kesildikten bu kadar saat sonra pazaryerinde hâlâ görünmüyorsa uyarılır
# 04.12.2026: 3 saatti; e-arşivler HB'ye genelde ertesi gün düşüyor (03.12 akşamı kesilen ETC3031–3040 ertesi sabah boşuna
# "Bakılmalı" çıktı, 03.12 sabahı kesilen ETC3021–3030 ertesi gün HB'de görünüyordu). Kullanıcı: "Evet, 1 gün yap".
EPOSTA_SUTUNU = 'E-Posta'   # DİA Fatura Listesi'nde faturanın e-postası (03.12.2026 DİA denemesinde görüldü)
SAG_SUTUNLAR = ['Fatura No', 'Açıklama', 'Genel Toplam (TL)', 'Fiş No', 'Cari Kodu']
# Bu tarihten önce kesilen faturalarda sipariş no açıklamaya yazılmıyordu: açıklamanın boş olması sorun sayılmaz
ACIKLAMA_BASLANGIC = '24.11.2026'
DURUMLAR = ('ok', 'hata', 'uyari', 'bekliyor', 'yok')
_SIRA = {'hata': 0, 'uyari': 1, 'bekliyor': 2, 'ok': 3, 'yok': 4}
# 04.12.2026 (kullanıcı: "dia dan tek tek okumuyacağına göre nasıl yaparız daha sağlam şekilde"): uygulama her faturayı
# Kaydet'ten hemen sonra DİA Fatura Listesi'nden okuyup doğruluyor (fatura.kayit_dogrula: açıklamasında sipariş no geçen TEK
# fatura, fatura no, fiş, Genel Toplam = beklenen, cari kodu). Bir şey tutmazsa ya da okunamazsa kayıt KONTROL EDİLECEK
# yazılır (ortak.kesildi_olarak_isaretle yalnız uygulama.pyw'de, kayit_dogrula'nın hemen ardından çağrılıyor). Bu yüzden
# KONTROL işareti olmayan, elle işaretlenmemiş, kesimle yazılmış (oturum'u olan) ve doğrulamanın günlükte ilk görüldüğü
# 01.12.2026 14:00'ten sonraki kayıtların tutarı ve notu DİA'da zaten doğrulanmıştır: DİA'dan yeniden okunması gerekmez.
# 'dogrulama' alanı olan kayıtlar (KONTROL'ü doğrula ya da elle doğrulama sonrası) da öyle. Mac'teki eski uygulama ve
# 01.12 öncesi kesimler doğrulanmamış sayılır ("DİA'dan oku" onlar için).
KESIMDE_DOGRULAMA_BASLANGIC = '01.12.2026 14:00:00'


def kesimde_dogrulandi(k):
    """Kesim kaydının tutarı ve açıklaması kayıttan hemen sonra DİA'da doğrulanmış mı (yukarıdaki kural)."""
    k = k or {}
    if k.get('kontrol') or k.get('not') == 'KONTROL EDİLECEK':
        return False
    if k.get('dogrulama'):
        return True
    if k.get('elle') or not k.get('oturum'):
        return False
    kz = ortak.kesim_zamani(k)
    bas = ortak.kesim_zamani({'kesim': KESIMDE_DOGRULAMA_BASLANGIC})
    return bool(kz and bas and kz >= bas)


def sade(no):
    return re.sub(r'^(HB|N11|PZ|KT|T)-', '', str(no or ''))


def pazar_adi(no):
    no = str(no or '')
    return 'Hepsiburada' if no.startswith('HB-') else 'N11' if no.startswith('N11-') else 'Pazarama' if no.startswith('PZ-') else 'Koçtaş' if no.startswith('KT-') else 'Trendyol'


def dia_kayitlari():
    return ortak.json_oku(ortak.yol(DIA_DOSYA)) or {}


def _dia_kaydet(no, veri):
    k = dia_kayitlari()
    k[no] = veri
    # dosya büyümesin: en yeni 3000 sipariş kalır
    if len(k) > 3000:
        for n in sorted(k, key=lambda n: _zd(k[n].get('zaman')))[:len(k) - 3000]:
            k.pop(n, None)
    ortak.json_yaz(ortak.yol(DIA_DOSYA), k)


def _zd(metin):
    """"03.12.2026 14:23:24" → sıralama için saniye (okunamazsa 0)"""
    z = ortak.kesim_zamani({'kesim': metin or ''})
    return z.timestamp() if z else 0


def _tl(k):
    return ortak.tl(k) if k is not None else '—'


def _ep(x):
    return str(x or '').strip().lower()


def _tutar(o, k, pdf, dia_satir, kd=False):
    bek = None
    try:
        bek = ortak.beklenen_toplam_k(o)
    except Exception:
        pass
    if bek is None:
        return 'uyari', 'siparişin tutarı okunamadı'
    kaynak = []
    if dia_satir is not None:
        kaynak.append(('DİA', ortak.kurus_oku(dia_satir.get('Genel Toplam (TL)'))))
    if pdf and pdf.get('tutarK') is not None:
        kaynak.append(('PDF', pdf['tutarK']))
    farkli = [(a, v) for a, v in kaynak if v is None or abs(v - bek) > 1]
    if farkli:
        return 'hata', '; '.join('%s %s' % (a, _tl(v) if v is not None else 'okunamadı') for a, v in farkli) + ' · sipariş %s' % _tl(bek)
    kt = ortak.kurus_oku((k or {}).get('tutar'))
    if kt is not None and abs(kt - bek) > 1 and not o.get('esitle'):
        return 'uyari', 'sipariş tutarı kesimden sonra değişmiş: kesimde %s, şimdi %s' % (_tl(kt), _tl(bek))
    if kaynak:
        return 'ok', '%s %s = sipariş' % (' ve '.join(a for a, _v in kaynak), _tl(bek))
    if kd:
        return 'ok', "kayıttan hemen sonra DİA'da doğrulandı: %s = sipariş" % _tl(bek)
    return 'bekliyor', "kesimde %s = sipariş; faturadaki tutar DİA'dan okunmadı" % _tl(kt if kt is not None else bek)


def _eposta(o, k, pdf, dia, simdi):
    ep = _ep(o.get('eposta'))
    fno = str((k or {}).get('faturaNo') or '')
    fatura = []
    if dia and dia.get('eposta'):
        fatura.append(('DİA', _ep(dia['eposta'])))
    if pdf and pdf.get('eposta'):
        fatura.append(('PDF', _ep(pdf['eposta'])))
    if not ep:
        if fatura:
            return 'yok', 'siparişte e-posta yok (faturada %s)' % fatura[0][1]
        return 'yok', 'siparişte e-posta yok'
    farkli = [(a, v) for a, v in fatura if v != ep]
    if farkli and fno.startswith('STC'):
        # 23.12.2026 (Labcal STC371 "e-posta uyuşmuyor"): e-fatura alıcıya GİB üzerinden gider, e-postaya değil. Aynı firmanın
        # ikinci siparişinde cari VKN ile bulunur, kartta ilk siparişin e-postası kalır: fark hata sayılmaz.
        return 'ok', "e-fatura GİB üzerinden gider; faturadaki e-posta (%s) siparişinkinden farklı, sorun değil" % farkli[0][1]
    if farkli:
        return 'hata', "%s faturada %s, siparişte %s" % ("DİA'daki" if farkli[0][0] == 'DİA' else "PDF'teki", farkli[0][1], ep)
    if fatura:
        return 'ok', 'faturada da %s (%s)' % (ep, ' ve '.join(a for a, _v in fatura))
    if fno.startswith('ETC') and dia and dia.get('eposta') == '':
        # DİA'da e-arşivin e-postası boş okundu: pazaryerinde görünüyorsa sorun yok, görünmüyorsa bakılmalı
        if o.get('faturaVar'):
            return 'ok', "%s'da fatura görünüyor (DİA'da faturanın e-postası boş okundu)" % pazar_adi(o.get('siparisNo'))
        return 'uyari', "DİA'da faturanın e-postası boş; %s'da da fatura görünmüyor (siparişte %s)" % (pazar_adi(o.get('siparisNo')), ep)
    if fno.startswith('ETC'):
        if o.get('faturaVar'):
            return 'ok', '%s\'da fatura görünüyor: e-arşiv siparişin e-postasına ulaşmış' % pazar_adi(o.get('siparisNo'))
        kz = ortak.kesim_zamani(k or {})
        if kz and simdi and (simdi - kz).total_seconds() < YENI_SAAT * 3600:
            return 'bekliyor', 'yeni kesildi (%d saatten az); e-arşivin %s siparişine düşmesi bekleniyor' % (
                YENI_SAAT, pazar_adi(o.get('siparisNo')))
        return 'uyari', ("%s'da fatura görünmüyor: DİA'da \"Entegratöre Gönder\" bekliyor olabilir ya da faturadaki e-posta "
                         "siparişinkinden farklı (%s)" % (pazar_adi(o.get('siparisNo')), ep))
    if fno.startswith('STC'):
        # e-fatura alıcıya GİB üzerinden gider (e-postaya değil); pazaryerinde görünmesi yüklendiğini gösterir (04.12.2026)
        if o.get('faturaVar'):
            return 'ok', "e-fatura (GİB üzerinden gider); %s'da fatura görünüyor" % pazar_adi(o.get('siparisNo'))
        return 'bekliyor', "e-faturanın PDF'i klasörde yok; \"Fatura yükle\"deki \"Eksik PDF'leri al\" ile alınınca bakılır"
    return 'bekliyor', 'faturadaki e-posta okunmadı'


def _not(o, k, pdf, dia, kd=False):
    no, fno = sade(o.get('siparisNo')), str((k or {}).get('faturaNo') or '')
    if dia is not None and not dia.get('hata'):
        x = dia.get('satir')
        if not x:
            return 'hata', "DİA Fatura Listesi'nde %s numaralı fatura yok" % (fno or '?')
        ac = str(x.get('Açıklama') or '').strip()
        baska = [a for a in (dia.get('ayni') or []) if a and a != fno]
        if baska:
            return 'hata', "DİA'da açıklamasında %s geçen başka fatura da var: %s" % (no, ', '.join(baska[:5]))
        if pdf and pdf.get('siparisNo') and pdf['siparisNo'] != no:
            return 'hata', "PDF'teki notta sipariş no %s, beklenen %s" % (pdf['siparisNo'], no)
        if not ac:
            kz, bas = ortak.kesim_zamani(k or {}), ortak.kesim_zamani({'kesim': ACIKLAMA_BASLANGIC + ' 00:00:00'})
            if kz and bas and kz < bas:
                return 'yok', 'açıklama boş (%s öncesi kesimlerde sipariş no açıklamaya yazılmıyordu)' % ACIKLAMA_BASLANGIC
            return 'uyari', "DİA'da faturanın açıklaması boş: sipariş no %s yazılmamış" % no
        if not re.search(r'(?<!\d)%s(?!\d)' % re.escape(no), ac):
            return 'hata', 'açıklamada bu siparişin numarası yok: %s' % ac
        return 'ok', 'açıklama: %s' % ac + (" · PDF'teki not da tutuyor" if pdf and pdf.get('siparisNo') == no else '')
    if pdf and pdf.get('siparisNo'):
        if pdf['siparisNo'] != no:
            return 'hata', "PDF'teki notta sipariş no %s, beklenen %s" % (pdf['siparisNo'], no)
        return 'ok', "PDF'teki notta sipariş no %s%s" % (no, " · kayıttan hemen sonra DİA'da da doğrulandı" if kd else " (DİA'dan okunmadı)")
    if kd:
        return 'ok', "kayıttan hemen sonra DİA'da doğrulandı: açıklamada sipariş no %s, bu numarayla tek fatura" % no
    return 'bekliyor', "açıklama DİA'dan okunmadı"


def _dia_satiri(dia, fno):
    """DİA okumasından bu faturanın satırı (Fatura No ile bulunan); okunmadıysa ya da yoksa None."""
    if not dia or dia.get('hata'):
        return None
    x = dia.get('satir')
    return x if x and str(x.get('Fatura No') or '').strip() == fno else None


def degerlendir(o, k, pdf=None, dia=None, simdi=None):
    """o: pazaryerinden sipariş, k: kesim kaydı, pdf: trendyol_fatura.pdf_bilgi, dia: karsilastir_dia.json satırı.
    Dönüş: {'tutar': [durum, metin], 'eposta': [...], 'not': [...], 'genel': durum}"""
    fno = str((k or {}).get('faturaNo') or '')
    ds = _dia_satiri(dia, fno)
    if pdf and pdf.get('hata'):
        pdf = None
    if pdf and pdf.get('faturaNo') and pdf['faturaNo'] != fno:
        pdf = None
    kd = kesimde_dogrulandi(k)
    t = _tutar(o, k, pdf, ds, kd)
    e = _eposta(o, k, pdf, dia if ds is not None else None, simdi)
    n = _not(o, k, pdf, dia, kd)
    if dia and dia.get('hata'):
        n = ('bekliyor', "DİA'dan okunamadı: %s" % str(dia['hata'])[:160]) if n[0] == 'bekliyor' else n
    genel = min((t[0], e[0], n[0]), key=lambda d: _SIRA.get(d, 9))
    return {'tutar': list(t), 'eposta': list(e), 'not': list(n), 'genel': genel, 'kd': kd}


def _earsiv(x, r, o, k, fno):
    """E-arşiv PDF'i (04.12.2026, earsiv_pdf: DİA'nın E-Arşiv Giden Kutusu'ndan alınan PDF siparişle karşılaştırılır).
    r: earsiv_pdf.json kaydı. Satıra 'pk' (ok | uyari | hata | alinamadi), 'pko' (özet), 'pkd' (kontroller), 'pkz' (zaman),
    'pkSekme' (gonderilecek: entegratöre gönderilmemiş | giden) yazılır. Karşılaştırma her seferinde saklanan PDF bilgisi ile
    siparişin ŞİMDİKİ hali arasında yeniden yapılır. Dönüş: degerlendir'e verilecek pdf bilgisi (tutar, e-posta, not) ya da None."""
    import earsiv_pdf as ep
    if not r or r.get('v') != ep.SURUM or r.get('faturaNo') != fno:
        return None
    x['pkz'] = r.get('zaman') or ''
    x['pkSekme'] = r.get('sekme') or ''
    b = r.get('bilgi') or {}
    if r.get('hata') or not b or b.get('hata'):
        x['pk'], x['pko'] = 'alinamadi', str(r.get('hata') or b.get('hata') or 'alınamadı')[:300]
        return None
    s = ep.karsilastir(b, o, k)
    x['pk'], x['pko'], x['pkd'] = s['genel'], s['ozet'], s['kontroller']
    x['pdf'] = os.path.basename(r.get('dosya') or '') or x.get('pdf') or ''
    y = r.get('yukleme') or {}   # geçici Appwrite kutusundaki kopya (earsiv_pdf.gecici_yukle; 24 saat durur)
    if y.get('id') and (y.get('bitis') or 0) > time.time():
        x['pkId'] = y['id']
    return {'faturaNo': b.get('faturaNo'), 'tutarK': b.get('odenecekK'), 'eposta': b.get('eposta'), 'siparisNo': b.get('siparisNo')}


def liste(siparisler, alt=None):
    """Karşılaştırma satırları (kesilmiş siparişler) ve özet. alt: 'Trendyol' | 'Hepsiburada' | 'N11' (PDF klasörü için)."""
    import datetime as _dt
    import earsiv_pdf as ep
    import trendyol_fatura as tf
    kes = ortak.kesilenler()
    dia_k = dia_kayitlari()
    try:
        ep_k = ep.kayitlar()   # 05.12.2026: 'kayitlari' yazılmıştı; hata yutulup PDF sonuçları sitede hiç görünmüyordu
    except Exception:
        ep_k = {}
    try:
        harita, _oku = tf.klasor_tara(alt)
    except Exception:
        harita = {}
    simdi = _dt.datetime.now()
    satirlar, kesilmemis, elle = [], 0, 0
    for o in siparisler or []:
        no = str((o or {}).get('siparisNo') or '')
        if not no:
            continue
        k = kes.get(no)
        if not k:
            if not o.get('faturaVar') and o.get('tyDurum') in (None, 'teslim'):
                kesilmemis += 1
            continue
        fno = str(k.get('faturaNo') or '')
        x = {'siparisNo': no, 'isim': o.get('isim') or k.get('isim') or '', 'tarih': o.get('tarih') or k.get('tarih') or '',
             'toplam': o.get('toplam') or '', 'faturaNo': fno, 'kesim': k.get('kesim') or '', 'siparisEposta': _ep(o.get('eposta')),
             'kurumsal': bool(o.get('kurumsal')), 'faturaVar': bool(o.get('faturaVar')), 'kontrol': bool(k.get('kontrol') or k.get('not') == 'KONTROL EDİLECEK'),
             'dia': '', 'pdf': ''}
        if not re.match(r'^(STC|ETC)\d{13}$', fno):
            elle += 1
            x.update(tutar=['yok', ''], eposta=['yok', ''], **{'not': ['yok', '']})
            x['genel'] = 'yok'
            x['neden'] = 'elle kesildi olarak işaretli (fatura no kayıtta yok); DİA\'ya elle bakın' if k.get('elle') else 'kesim kaydında fatura no yok'
            satirlar.append(x)
            continue
        yollar = harita.get(fno) or []
        pdf = tf.pdf_bilgi(yollar[0]) if len(yollar) == 1 else None
        if pdf and not pdf.get('hata'):
            x['pdf'] = os.path.basename(yollar[0])
        if fno.startswith('ETC'):
            try:
                pdf = _earsiv(x, ep_k.get(no), o, k, fno) or pdf
            except Exception as e:
                x['pk'], x['pko'] = 'alinamadi', "PDF bilgisi okunamadı (%s)" % type(e).__name__
        ks = ep.kaydolmadi_sonucu(no, kes)   # 16.12.2026: numara başka siparişe verilmiş, PDF bu siparişin değil
        if ks:
            for a in ('pkId', 'pkz', 'pkSekme'):
                x.pop(a, None)
            pdf, x['pdf'] = None, ''
            x['pk'], x['pko'], x['pkd'] = ks['genel'], ks['ozet'], ks['kontroller']
        dia = dia_k.get(no)
        if dia and dia.get('v') != DIA_SURUM:
            dia = None   # eski biçim (açıklamayla aranmıştı): okunmamış sayılır
        if dia:
            x['dia'] = dia.get('zaman') or ''
            if dia.get('faturaNo') and dia['faturaNo'] != fno:
                dia = None   # fatura sonradan yeniden kesildi: eski okuma sayılmaz
                x['dia'] = ''
        x.update(degerlendir(o, k, pdf, dia, simdi))
        if x.get('pk') in ('ok', 'uyari', 'hata'):
            # e-arşiv PDF'inin kendi kontrolleri (alıcı, kalemler, pazaryeri, KDV) de genel sonuca katılır
            x['genel'] = min((x['genel'], x['pk']), key=lambda d: _SIRA.get(d, 9))
        satirlar.append(x)
    # sorunlular önce; her grupta en son kesilen önce
    satirlar.sort(key=lambda x: (_SIRA.get(x['genel'], 9), -_zd(x.get('kesim'))))
    ozet = {'toplam': len(satirlar), 'kesilmemis': kesilmemis, 'elle': elle}
    for d in DURUMLAR:
        ozet[d] = sum(1 for x in satirlar if x['genel'] == d)
    for alan in ('tutar', 'eposta', 'not'):
        ozet[alan + 'Hata'] = sum(1 for x in satirlar if x[alan][0] in ('hata', 'uyari'))
    # kayıttan hemen sonra DİA'da doğrulananlar (kd) "DİA'dan okunmadı" sayılmaz: yeniden okunmaları gerekmez
    ozet['diaOkunmamis'] = sum(1 for x in satirlar if not x['dia'] and not x.get('kd') and x['genel'] != 'yok')
    ozet['kesimdeDogrulanan'] = sum(1 for x in satirlar if x.get('kd') and not x['dia'])
    # e-arşiv PDF kontrolü (04.12.2026)
    etc = [x for x in satirlar if str(x.get('faturaNo') or '').startswith('ETC')]
    ozet['pdfKontrol'] = sum(1 for x in etc if x.get('pk') in ('ok', 'uyari', 'hata'))
    ozet['pdfSorun'] = sum(1 for x in etc if x.get('pk') in ('uyari', 'hata'))
    ozet['pdfAlinamadi'] = sum(1 for x in etc if x.get('pk') == 'alinamadi')
    ozet['pdfYok'] = sum(1 for x in etc if not x.get('pk'))
    return satirlar, ozet


# ---------- DİA'dan okuma (SALT OKUNUR; uygulamanın iş sırasından: kesimle aynı anda çalışmaz) ----------
# Fatura Listesi'nde yalnız süzgeç hücrelerine yazılır (kesimdeki kayıt doğrulamayla aynı yol); hiçbir fatura açılmaz,
# kaydedilmez, silinmez, gönderilmez. Bitince süzgeçler silinir, liste kapatılır (kontrol_dogrula._temizle).
# İki geçiş (her fatura için sağa-sola kaymamak için):
#   1. sol görünüm (Cari/Firma, E-Posta, Fatura No): yalnız e-arşivler (e-faturalarda bu sütun boş). Liste açılınca
#      zaten soldadır; kaydırılmadan okunur.
#   2. sağ görünüm (Fatura No, Açıklama, Genel Toplam): her fatura Fatura No süzgeciyle; açıklamasında sipariş no varsa
#      Açıklama süzgeciyle aynı numaralı başka fatura var mı da bakılır.
# 03.12.2026: önceden e-posta 2. geçişteydi (sağdan Home ile sola dönülüp okunuyordu); ETC3024'ün DİA'da dolu olan e-postası
# boş okundu. Liste açılır açılmaz soldayken okuyan denemeler (aynı faturalar) doğru okuyordu: sıra bu yüzden değişti.
# Ayrıca satırda E-Posta sütunu hiç yoksa (görünmüyorsa) artık "boş" sayılmaz; yeniden gösterilip okunur, olmazsa hata.
EP_SUTUNLAR = ['Cari/Firma', EPOSTA_SUTUNU, 'Fatura No']


def _isle(hata_, durmali):
    """Okuma sırasında hata: Esc/durdurma mı (True), yoksa bu faturaya özgü hata mı (False)."""
    return bool(getattr(hata_, 'esc', False) or durmali())


def _hata_metni(e):
    return str(e) if isinstance(e, ortak.Hata) else '%s: %s' % (type(e).__name__, e)


def _fatura_satiri(f, w, fno):
    """Süzgeçteki Fatura No ile tam tutan satırlar."""
    f._fl_suz(w, 'Fatura No', fno)
    return [x for x in f._fl_satirlar(w, 'Fatura No', fno) if str(x.get('Fatura No') or '').strip() == fno]


def _eposta_satiri(f, w, fno):
    """Sol görünümde faturanın e-postası ve carisi: {'eposta', 'cari'}; Fatura Listesi'nde yoksa None (2. geçiş "yok" der).
    Satırda E-Posta sütunu yoksa (görünmüyorsa) boş sayılmaz: sütunlar yeniden gösterilir; olmazsa hata."""
    for deneme in range(3):
        st = _fatura_satiri(f, w, fno)
        if not st:
            return None
        if EPOSTA_SUTUNU not in st[0]:
            f._fl_sutunlari_goster(w, EP_SUTUNLAR)
            continue
        ep = _ep(st[0].get(EPOSTA_SUTUNU))
        if ep or deneme:
            return {'eposta': ep, 'cari': str(st[0].get('Cari/Firma') or '').strip()}
        f.agac_tazele('Fatura Listesi e-posta')   # boş göründü: ekran bilgisi tazelenip bir kez daha okunur
    ortak.hata("Fatura Listesi'nde E-Posta sütunu görünür yapılamadı")


def dia_oku(nolar, kes, durmali=lambda: False, bildir=None):
    """nolar: sipariş numaraları (kesim kaydında fatura no'su olan). Dönüş: {sipariş no: kayıt}.
    bildir(no, None, 'eposta') e-postası okunurken (1. geçiş, yalnız e-arşivler); bildir(no, None) ve bildir(no, kayıt)
    2. geçişte (tutar ve açıklama) başlarken ve bitince."""
    import fatura as f
    import kontrol_dogrula as kd
    bildir = bildir or (lambda n, x, a='': None)
    sonuc, w, suzgec, kullanildi = {}, None, '', False

    def ac_ve_goster(sutunlar):
        nonlocal w, suzgec, kullanildi
        kullanildi = True
        if w is None:
            w = f.fl_ac(True)   # süzgeçler temizlenir
            suzgec = ''
        f._fl_sutunlari_goster(w, sutunlar)

    def suzgec_bosalt():
        nonlocal suzgec
        if suzgec:
            f._fl_suz(w, suzgec, '')
            suzgec = ''
    try:
        # ---- 1. geçiş: e-arşivlerin e-postası (liste açılınca zaten solda) ----
        ep_no = [n for n in nolar if str((kes.get(n) or {}).get('faturaNo') or '').startswith('ETC')]
        epostalar, durdu = {}, False
        if ep_no:
            ortak.log.push("Karşılaştırma (DİA): e-postalar okunuyor (%d e-arşiv)" % len(ep_no))
        for no in ep_no:
            if durmali():
                durdu = True
                break
            bildir(no, None, 'eposta')
            fno = str(kes[no].get('faturaNo'))
            try:
                ac_ve_goster(EP_SUTUNLAR)
                ep = _eposta_satiri(f, w, fno)
                suzgec = 'Fatura No'
                if ep is not None:
                    epostalar[no] = ep
                ortak.log.push('  %s · %s · e-posta: %s' % (fno, (ep or {}).get('cari') or '-',
                               "Fatura Listesi'nde yok" if ep is None else ep['eposta'] or '(boş)'))
            except Exception as e:
                if _isle(e, durmali):
                    ortak.log.push('  Esc ile durduruldu (e-postalar)')
                    durdu = True
                    break
                epostalar[no] = {'epostaHata': _hata_metni(e)[:160]}
                ortak.log.push('  ✗ %s e-postası okunamadı: %s' % (fno, epostalar[no]['epostaHata']))
                w, suzgec = None, ''   # liste bir sonrakinde baştan açılır, süzgeçler temizlenir
        # 2. geçiş listeyi baştan alır: süzgeçler temizlenir, sağa kaydırılır (önceden hep böyle doğru okunuyordu)
        w, suzgec = None, ''
        # ---- 2. geçiş: tutar ve açıklama ----
        for i, no in enumerate(nolar):
            if durdu or durmali():
                for n in nolar[i:]:
                    sonuc[n] = {'zaman': ortak.tr_zaman(), 'hata': 'durduruldu, okunmadı', 'atlandi': True}
                break
            bildir(no, None)
            r = kes.get(no) or {}
            fno, sno = str(r.get('faturaNo') or ''), sade(no)
            ortak.log.push('Karşılaştırma (DİA): %s · %s · %s' % (r.get('isim') or '', no, fno or '-'))
            kayit = {'v': DIA_SURUM, 'zaman': ortak.tr_zaman(), 'faturaNo': fno}
            try:
                if not fno:
                    ortak.hata('kesim kaydında fatura no yok')
                ac_ve_goster(SAG_SUTUNLAR)
                if suzgec and suzgec != 'Fatura No':
                    suzgec_bosalt()
                st = _fatura_satiri(f, w, fno)
                suzgec = 'Fatura No'
                kayit['satir'] = {a: str(st[0].get(a) or '').strip() for a in SAG_SUTUNLAR} if st else None
                if st and no in epostalar:
                    kayit.update(epostalar[no])   # 1. geçişte okunan e-posta ve cari (ya da epostaHata)
                ac = (kayit['satir'] or {}).get('Açıklama') or ''
                if st and re.search(r'(?<!\d)%s(?!\d)' % re.escape(sno), ac):
                    suzgec_bosalt()
                    f._fl_suz(w, 'Açıklama', sno)
                    suzgec = 'Açıklama'
                    kayit['ayni'] = sorted({str(x.get('Fatura No') or '').strip() for x in f._fl_satirlar(w, 'Açıklama', sno)} - {''})
                ortak.log.push('  %s' % ('%s · %s · açıklama: %s%s' % (fno, kayit['satir'].get('Genel Toplam (TL)') or '-', ac or '(boş)',
                               (' · aynı numaralı: ' + ', '.join(kayit['ayni'])) if len(kayit.get('ayni') or []) > 1 else '')
                               if kayit['satir'] else "Fatura Listesi'nde bu fatura no yok"))
            except Exception as e:
                if _isle(e, durmali):
                    sonuc[no] = {'zaman': ortak.tr_zaman(), 'hata': 'durduruldu', 'atlandi': True}
                    for n in nolar[i + 1:]:
                        sonuc[n] = {'zaman': ortak.tr_zaman(), 'hata': 'durduruldu, okunmadı', 'atlandi': True}
                    ortak.log.push('  Esc ile durduruldu')
                    bildir(no, sonuc[no])
                    break
                kayit = {'v': DIA_SURUM, 'zaman': ortak.tr_zaman(), 'faturaNo': fno, 'hata': _hata_metni(e)[:200]}
                ortak.log.push('  ✗ okunamadı: ' + kayit['hata'])
                w, suzgec = None, ''   # liste bir sonrakinde baştan açılır, süzgeçler temizlenir
            _dia_kaydet(no, kayit)
            sonuc[no] = kayit
            bildir(no, kayit)
    finally:
        if kullanildi:
            kd._temizle()
    return sonuc
