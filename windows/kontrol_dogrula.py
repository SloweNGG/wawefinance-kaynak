# "KONTROL EDİLECEK" işaretli kesilmiş faturaların DİA'dan doğrulanması (03.12.2026)
# Kullanıcı: "20 aralığa kadar bu uygulamayı tam çalışır hale getirmem lazım". Kesimden sonraki doğrulama bir şeyi okuyamayınca
# (ekran geç yenilendi, sütun okunamadı…) fatura doğru kesildiği halde kayıt "KONTROL EDİLECEK" kalıyor ve "Pazaryerine fatura
# yükle" sayfasında yüklenemiyordu; işaret elle DİA'ya bakılıp kaldırılıyordu. Bu iş aynı bakışı yapar:
#   1. DİA Fatura Listesi'nde Açıklama'da sipariş numarası geçen faturalar SALT OKUNUR okunur (hiçbir şey kaydedilmez, silinmez).
#   2. TEK fatura olmalı; fatura no kayıttakiyle, genel toplam siparişle aynı olmalı; fiş no kayıtta varsa o da tutmalı.
#   3. E-faturada (STC) klasördeki PDF de siparişle karşılaştırılır (fatura no, tutar, VKN/TC, e-posta, sipariş no); VKN/TC
#      mutlaka tutmalı. PDF yoksa önce "Eksik PDF'leri al" gerekir.
# Hepsi tutarsa işaret kaldırılır (yerel kesilenler.json + Appwrite) ve neden kaldırıldığı kayda yazılır. Bir şey bile
# tutmazsa ya da okunamazsa işaret DURUR; nedeni kullanıcıya söylenir ("yanlış fatura kesmektense dur" kuralının tersi:
# yanlış faturayı "doğru" saymaktansa işaret kalsın).
import re

import ortak
import fatura as f
import trendyol_fatura as tf

FNO = re.compile(r'^(STC|ETC)\d{13}$')
EN_COK = 30


def isaretli(r):
    return bool(r) and (bool(r.get('kontrol')) or r.get('not') == 'KONTROL EDİLECEK')


def _alt(no):
    return 'Hepsiburada' if str(no).startswith('HB-') else 'N11' if str(no).startswith('N11-') else 'Pazarama' if str(no).startswith('PZ-') else 'Koçtaş' if str(no).startswith('KT-') else 'Trendyol'


def degerlendir(no, r, satirlar, o, pdf_yollari):
    """DİA'ya dokunmayan karar (sınanabilir). r: kesilenler kaydı, satirlar: Fatura Listesi'nden okunan [{sütun: değer}],
    o: sipariş (pazaryerinden), pdf_yollari: klasörde bu fatura numaralı PDF'ler. Dönüş: (tamam, açıklama, fiş no)."""
    fno = str((r or {}).get('faturaNo') or '').strip()
    if not FNO.match(fno):
        return False, 'kayıtta fatura numarası yok; DİA\'ya elle bakın', ''
    if not satirlar:
        return False, "DİA Fatura Listesi'nde açıklamasında %s geçen fatura bulunamadı; DİA'ya elle bakın" % f.siparis_no_sade(no), ''
    if len(satirlar) > 1:
        return False, "DİA Fatura Listesi'nde bu siparişin %d faturası var (%s); 1 olmalı, DİA'ya elle bakın" % (
            len(satirlar), ', '.join(str(x.get('Fatura No') or '?') for x in satirlar[:5])), ''
    x = satirlar[0]
    dfno = str(x.get('Fatura No') or '').strip()
    fis = str(x.get('Fiş No') or '').strip()
    gt = ortak.kurus_oku(x.get('Genel Toplam (TL)'))
    kod = str(x.get('Cari Kodu') or '').strip()
    if dfno != fno:
        return False, "DİA'daki fatura no %s, kayıtta %s; DİA'ya elle bakın" % (dfno or '(okunamadı)', fno), ''
    kfis = str(r.get('fis') or '').strip()
    if not fis:
        return False, "DİA'da fiş numarası okunamadı", ''
    if kfis and kfis != fis:
        return False, "DİA'daki fiş no %s, kayıtta %s; DİA'ya elle bakın" % (fis, kfis), ''
    if not o:
        return False, 'sipariş bilgisi yok (sayfada listeyi yeniden kontrol edin)', ''
    try:
        bek = ortak.beklenen_toplam_k(o)
    except Exception:
        bek = None
    if gt is None or bek is None:
        return False, 'tutar okunamadı (DİA: %s, sipariş: %s)' % (x.get('Genel Toplam (TL)') or '-', o.get('toplam') or '-'), ''
    if abs(gt - bek) > 1:
        return False, "DİA'daki genel toplam %s, sipariş %s; DİA'ya elle bakın" % (x.get('Genel Toplam (TL)'), ortak.tl(bek)), ''
    rt = ortak.kurus_oku(r.get('tutar'))
    if rt is not None and abs(rt - gt) > 1 and not o.get('esitle'):
        return False, "DİA'daki genel toplam %s, kayıtta %s; DİA'ya elle bakın" % (x.get('Genel Toplam (TL)'), r.get('tutar')), ''
    if not fno.startswith('STC'):
        return False, 'e-arşiv (ETC) faturada otomatik doğrulama yapılmıyor; DİA\'ya elle bakın', ''
    yollar = list(pdf_yollari or [])
    if not yollar:
        return False, "PDF klasörde yok: önce \"Eksik PDF'leri al\"a basın, sonra yeniden doğrulayın", ''
    if len(yollar) > 1:
        return False, "klasörde bu faturanın %d PDF'i var; fazlasını silin ya da taşıyın" % len(yollar), ''
    k = tf.kontrol_et(o, fno, yollar[0])
    bozuk = ['%s (%s)' % (a, z) for a, d, z in k if d == 'hata']
    if bozuk:
        return False, "PDF siparişle tutmuyor: %s; DİA'ya elle bakın" % ', '.join(bozuk), ''
    if not any(a == 'VKN/TC' and d == 'ok' for a, d, _z in k):
        return False, "PDF'teki VKN/TC siparişle karşılaştırılamadı (siparişte VKN/TC yok); DİA'ya elle bakın", ''
    tutan = [a for a, d, _z in k if d == 'ok']
    return True, "DİA'da tek fatura: %s · fiş %s · %s TL%s; PDF'te tutan: %s" % (
        fno, fis, x.get('Genel Toplam (TL)'), (' · cari ' + kod) if kod else '', ', '.join(tutan)), fis


def isaret_kaldir(no, fis, aciklama):
    """Kesilenler kaydından KONTROL işaretini kaldırır (önce Appwrite sırasına, sonra yerel dosyaya; ortak.kesildi_olarak_isaretle
    ile aynı sıra). Eski sorun metni doğrulama notunda kalır. Dönüş: kaldırıldı mı."""
    k = ortak.kesilenler()   # yazmadan hemen önce yeniden okunur
    r = dict(k.get(no) or {})
    if not isaretli(r):
        return False
    eski = str(r.get('sorun') or '').strip()
    for a in ('not', 'kontrol', 'sorun'):
        r.pop(a, None)
    if fis and not r.get('fis'):
        r['fis'] = fis
    r['dogrulama'] = ('%s: %s%s' % (ortak.tr_zaman(), aciklama, (' (önceki sorun: %s)' % eski[:200]) if eski else ''))[:600]
    ortak.appwrite_kesilen(no, r)
    k[no] = r
    ortak.json_yaz(ortak.yol('kesilenler.json'), k)
    return True


def _temizle():
    # Fatura Listesi'nde bıraktığımız süzgeç silinir; sekmeyi biz açtıysak kapatılır (kullanıcı açık bıraktıysa açık kalır)
    try:
        w = f.pencere(r'SCF2220')
        if w:
            f._fl_suzgecleri_temizle(w)
    except Exception as e:
        ortak.log.push("  (Fatura Listesi süzgeci temizlenemedi: %s)" % e)
    try:
        f.fl_kapat()
    except Exception as e:
        ortak.log.push("  (Fatura Listesi kapatılamadı: %s)" % e)


def dogrula(nolar, siparisler, durmali=lambda: False, bildir=None):
    """nolar: sipariş numaraları; siparisler: {sipariş no: sipariş}. Dönüş: {sipariş no: (işaret kaldırıldı mı, açıklama)}.
    bildir(no, None) her sipariş başlarken, bildir(no, (tamam, açıklama)) bitince çağrılır."""
    bildir = bildir or (lambda n, x: None)
    sonuc = {}
    k = ortak.kesilenler()
    hedef = []
    for no in nolar:
        r = k.get(no)
        if not r:
            sonuc[no] = (False, 'kesilen faturalar kaydında yok')
        elif not isaretli(r):
            sonuc[no] = (False, 'KONTROL işareti zaten yok (listeyi yeniden kontrol edin)')
        else:
            hedef.append(no)
    haritalar = {}
    temiz = True   # ilk aramada (ve bir hatadan sonra) Fatura Listesi süzgeçleri baştan silinir
    kullanildi = False
    try:
        for i, no in enumerate(hedef):
            if durmali():
                for n in hedef[i:]:
                    sonuc[n] = (False, 'durduruldu, denenmedi')
                break
            bildir(no, None)
            r = k[no]
            o = (siparisler or {}).get(no)
            ortak.log.push('KONTROL doğrulama: %s · %s · %s' % (r.get('isim') or '', no, r.get('faturaNo') or '-'))
            try:
                kullanildi = True
                satirlar = f.siparis_faturalari({'siparisNo': no}, don=False, temizle=temiz)
                temiz = False
                alt = _alt(no)
                if alt not in haritalar:
                    haritalar[alt] = tf.klasor_tara(alt)[0]
                fno = str(r.get('faturaNo') or '')
                tamam, aciklama, fis = degerlendir(no, r, satirlar, o, haritalar[alt].get(fno))
                if tamam:
                    if isaret_kaldir(no, fis, aciklama):
                        ortak.log.push('  ✓ KONTROL işareti kaldırıldı: ' + aciklama)
                    else:
                        tamam, aciklama = False, 'işaret bu arada değişti; yazılmadı (listeyi yeniden kontrol edin)'
                if not tamam:
                    ortak.log.push('  ✗ İşaret kaldı: ' + aciklama)
                sonuc[no] = (tamam, aciklama)
            except Exception as e:
                if getattr(e, 'esc', False) or durmali():
                    sonuc[no] = (False, 'durduruldu')
                    for n in hedef[i + 1:]:
                        sonuc[n] = (False, 'durduruldu, denenmedi')
                    ortak.log.push('  Esc ile durduruldu')
                    bildir(no, sonuc[no])
                    break
                temiz = True
                m = str(e) if isinstance(e, ortak.Hata) else '%s: %s' % (type(e).__name__, e)
                sonuc[no] = (False, "DİA'dan okunamadı: %s" % m[:200])
                ortak.log.push('  ✗ ' + sonuc[no][1])
            bildir(no, sonuc[no])
    finally:
        if kullanildi:
            _temizle()
        for n, (tamam, aciklama) in sonuc.items():   # sayfada işaret kalan satırın nedeninde görünsün
            if tamam:
                tf.DOGRULAMA.pop(n, None)
            else:
                tf.DOGRULAMA[n] = '%s — %s' % (ortak.tr_zaman()[11:16], aciklama)
    return sonuc
