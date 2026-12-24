# WaweFinance for DİA (Windows): DİA'nın ekranını tanıma ve ekran noktalarını ölçme aracı. DİA'ya HİÇBİR ŞEY yazmaz,
# tıklamaz: yalnızca okur ve fare imlecinin yerini kaydeder.
#
#   python kesif.py pencereler          DİA'nın açık pencerelerini (başlık, boyut) listeler
#   python kesif.py agac [desen]        öndeki (ya da başlığı desene uyan) DİA penceresinin bütün elemanlarını
#                                       Masaüstü\dia_agac_<saat>.txt dosyasına döker (rol, ad, değer, açıklama, konum)
#   python kesif.py nokta <ad>          fareyi DİA'da ölçülecek yere götürün, F8'e basın: nokta kaydedilir
#   python kesif.py filtreler           Cari Kart Listesi açıkken filtre satırı hücrelerini okur (digerFiltreX)
#   python kesif.py satir               ilk ve ikinci cari satırını ölçer (ilkCariSatiri, satirYuksekligi)
#   python kesif.py beden               beden penceresi açıkken 7/S ve 8/M hücrelerini ölçer
#   python kesif.py eksik               ölçülmemiş noktaları listeler
#   python kesif.py olculdu             hepsi ölçüldüyse uygulamanın fatura kesmesine izin verir
#
# Ölçülenler %APPDATA%\DIA Fatura\noktalar.json'a yazılır. Değerler DİA ana penceresinin sol üst köşesine göre.
import ctypes
import os
import sys
import time
from ctypes import wintypes

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ortak          # noqa: E402
import dia_ekran as d  # noqa: E402

user32 = ctypes.windll.user32
ZORUNLU = ['unvanFiltre', 'unvanFiltreX', 'cariFiltreX', 'digerFiltreX', 'filtreTemizle', 'ilkCariSatiri', 'satirYuksekligi',
           'faturaBtn', 'satis', 'perakende', 'kalemKodu', 'kalemDoviz', 'digerSekme', 'indirimTuru', 'gToplamiEsitle',
           'indirimDovizTL', 'gonderimTarihi', 'kargoAlani', 'kargoDegerNoktasi', 'bedenIlkSutun', 'bedenSutunAraligi', 'bedenSatir']


def olculen():
    return ortak.json_oku(ortak.yol('noktalar.json'))


def kaydet(degerler):
    v = olculen()
    v.setdefault('noktalar', {}).update(degerler)
    ortak.json_yaz(ortak.yol('noktalar.json'), v)
    for k, x in degerler.items():
        print('  kaydedildi: %s = %s' % (k, x))


def ana_kose():
    h = d.ana_pencere()
    if not h:
        sys.exit('DİA penceresi bulunamadı. DİA açık mı?')
    r = wintypes.RECT()
    user32.GetWindowRect(h, ctypes.byref(r))
    return r.left, r.top


def f8_bekle(soru):
    print(soru)
    print('  Fareyi oraya götürün ve F8\'e basın (vazgeçmek için Ctrl+C).')
    user32.GetAsyncKeyState(0x77)
    while True:
        if user32.GetAsyncKeyState(0x77) & 0x8000:
            p = wintypes.POINT()
            user32.GetCursorPos(ctypes.byref(p))
            while user32.GetAsyncKeyState(0x77) & 0x8000:
                time.sleep(0.05)
            return p.x, p.y
        time.sleep(0.03)


def eleman_bilgisi(x, y):
    e = d.nokta_elemani(x, y)
    if not e:
        return None, 'o noktada DİA elemanı okunamadı'
    r = e.rectangle()
    return e, '%s ad=%r değer=%r konum=(%d,%d) boyut=%dx%d' % (d.rol(e), d.ad(e), d.deger(e), r.left, r.top, r.width(), r.height())


def kmt_pencereler():
    for b, h in d.pencere_listesi():
        r = wintypes.RECT()
        user32.GetWindowRect(h, ctypes.byref(r))
        print('%-70s %dx%d @ (%d,%d)' % (b, r.right - r.left, r.bottom - r.top, r.left, r.top))
    if not d.pencere_listesi():
        print('DİA penceresi bulunamadı.')


def kmt_agac(desen=None):
    w = d.pencere(desen) if desen else (d.sar(d.pencere_listesi()[0][1]) if d.pencere_listesi() else None)
    if not w:
        sys.exit('Pencere bulunamadı.')
    ax, ay = ana_kose()
    satirlar = []

    def f(e, yol, derinlik):
        for i, c in enumerate(d.cocuklar(e)):
            try:
                r = c.rectangle()
                kon = '(%d,%d %dx%d)' % (r.left - ax, r.top - ay, r.width(), r.height())
            except Exception:
                kon = '?'
            ct = c.element_info.control_type
            satirlar.append('%s%s %s/%s ad=%r değer=%r açıklama=%r kimlik=%r %s' % (
                '  ' * derinlik, '.'.join(map(str, yol + [i])), d.rol(c), ct, d.ad(c), str(d.deger(c))[:60], d.aciklama(c),
                getattr(c.element_info, 'automation_id', ''), kon))
            if derinlik < 14 and (d.rol(c) not in ('AXRow',) or derinlik < 10):
                f(c, yol + [i], derinlik + 1)
    print('Taranıyor (büyük tablolarda birkaç dakika sürebilir)…')
    f(w, [], 0)
    yol = os.path.join(ortak.MASAUSTU, 'dia_agac_%s.txt' % time.strftime('%Y%m%d_%H%M%S'))
    with open(yol, 'w', encoding='utf-8') as fh:
        fh.write('Pencere: %s\nKonumlar DİA ana penceresinin sol üst köşesine göre.\n\n' % d.ad(w) + '\n'.join(satirlar))
    print('%d eleman yazıldı: %s' % (len(satirlar), yol))


def kmt_nokta(ad_):
    x, y = f8_bekle('"%s" ölçülecek.' % ad_)
    ax, ay = ana_kose()
    e, bilgi = eleman_bilgisi(x, y)
    print('  ' + bilgi)
    if ad_ == 'unvanFiltre':
        kaydet({'unvanFiltre': [x - ax, y - ay]})
        if e:
            kaydet({'unvanFiltreX': e.rectangle().left - ax})
    elif ad_ == 'cariFiltreX':
        if not e:
            sys.exit('Hücre okunamadı, yeniden deneyin.')
        r = e.rectangle()
        kaydet({'cariFiltreX': [r.left - ax - 5, r.right - ax]})
    elif ad_ == 'kargoAlani':
        if not e:
            sys.exit('Alan okunamadı, yeniden deneyin.')
        r = e.rectangle()
        kaydet({'kargoAlani': [r.left - ax, r.top - ay], 'kargoDegerNoktasi': [x - ax, y - ay]})
    else:
        kaydet({ad_: [x - ax, y - ay]})


def kmt_filtreler():
    liste = d.pencere(r'SCF1100')
    if not liste:
        sys.exit('Cari Kart Listesi (SCF1100) açık değil.')
    ux = d.AYAR['noktalar'].get('unvanFiltreX')
    if ux is None:
        sys.exit('Önce: python kesif.py nokta unvanFiltre')
    ax, ay = ana_kose()
    tablolar = d.hepsi(liste, lambda c, r: r == 'AXTable')
    if not tablolar:
        sys.exit('Liste tabloları okunamadı (python kesif.py agac SCF1100 ile bakın).')
    filtre = min(tablolar, key=lambda t: (d.boyut(t) or [0, 9999])[1])
    satir = d.tablo_satir_elemanlari(filtre)
    if not satir:
        sys.exit('Filtre satırı okunamadı.')
    xler = []
    for h in d.cocuklar(satir[0]):
        r = h.rectangle()
        if r.width() > 0 and abs(r.left - ax - ux) >= 6:
            xler.append(r.left - ax + r.width() // 2)
    kaydet({'digerFiltreX': sorted(xler)})


def kmt_satir():
    x1, y1 = f8_bekle('Cari Kart Listesi\'nde en az iki sonuç çıkacak bir arama yapın. İLK satırın ortası:')
    x2, y2 = f8_bekle('İKİNCİ satırın ortası (aynı sütunda):')
    ax, ay = ana_kose()
    kaydet({'ilkCariSatiri': [x1 - ax, y1 - ay], 'satirYuksekligi': y2 - y1})


def kmt_beden():
    v = d.pencere(r'SCF2010')
    if not v:
        sys.exit('Beden penceresi (SCF2010 Varyant Miktar Girişi) açık değil. Bedenli bir ürünü faturaya yazınca açılır (kaydetmeyin).')
    vp = d.konum(v)
    x1, y1 = f8_bekle('Beden satırında "7 / S" sütununun hücresi:')
    x2, _ = f8_bekle('Aynı satırda "8 / M" sütununun hücresi:')
    kaydet({'bedenIlkSutun': x1 - vp[0], 'bedenSutunAraligi': x2 - x1, 'bedenSatir': y1 - vp[1]})


def kmt_eksik():
    n = dict(d.AYAR.get('noktalar') or {})
    eksik = [k for k in ZORUNLU if n.get(k) is None]
    aciklama = d.AYAR.get('olculecek') or {}
    if not eksik:
        print('Hepsi ölçülmüş. Son adım: python kesif.py olculdu')
    for k in eksik:
        print('- %s: %s' % (k, aciklama.get(k) or aciklama.get('beden', '')))
    return eksik


def kmt_olculdu():
    if kmt_eksik():
        sys.exit('Eksik ölçü var; uygulama fatura kesmeye açılmadı.')
    v = olculen()
    v['olculdu'] = True
    ortak.json_yaz(ortak.yol('noktalar.json'), v)
    print('Tamam: uygulama artık fatura kesebilir. İlk kesimi tek siparişle, DİA\'yı izleyerek yapın.')


if __name__ == '__main__':
    a = sys.argv[1:]
    if not a:
        print(__doc__ or open(__file__, encoding='utf-8').read().split('import')[0])
        sys.exit()
    k = a[0]
    if k == 'pencereler':
        kmt_pencereler()
    elif k == 'agac':
        kmt_agac(a[1] if len(a) > 1 else None)
    elif k == 'nokta' and len(a) > 1:
        kmt_nokta(a[1])
    elif k == 'filtreler':
        kmt_filtreler()
    elif k == 'satir':
        kmt_satir()
    elif k == 'beden':
        kmt_beden()
    elif k == 'eksik':
        kmt_eksik()
    elif k == 'olculdu':
        kmt_olculdu()
    else:
        print('Bilinmeyen komut. python kesif.py (komutların listesi için)')
