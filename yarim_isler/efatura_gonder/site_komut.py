# WaweFinance for DİA: siteden (dia-fatura.appwrite.network, "Fatura kes" sekmesi) uygulamayı yönetme.
# 02.12.2026 (kullanıcı: "siteye de ekleme yapalım, optimizasyona önem vererek profesyonel bir kesim sayfası yap").
#
# Yol:  site → Appwrite "komutlar" tablosu (yalnız ekip sahibi satır ekleyebilir) → uygulama yoklar, işler, satırı siler.
#       uygulama → Appwrite "uzak" tablosu, bilgisayar başına üç satır: "durum" (küçük, sık), "liste" (siparişler,
#       yalnız liste değişince) ve "yukleme" (03.12.2026: "Fatura yükle" sayfası, yalnız istenince) → site Realtime ile
#       anında görür, kendisi hiç yoklamaz.
# Appwrite Realtime sunucu anahtarıyla çalışmadığı için uygulama komutları yoklar. Okuma kotası (ücretsiz plan ayda
# 500 bin) için yoklama uyarlamalıdır: site sayfası açıkken (son "merhaba"dan beri 150 sn) 3 sn'de bir, değilse 20 sn'de
# bir; yalnız son görülen andan sonra eklenen satırlar istenir (çoğu zaman boş döner).
# Güvenlik: eski komut işlenmez (kesim 90 sn, diğerleri 120 sn; uygulama kapalıyken bırakılan istek sonradan kesim
# başlatmaz). Kesim yalnız sitede onaylanan sipariş numaralarıyla ve o anki listede hâlâ "kesilmeye hazır" olanlar için
# başlar; biri bile hazır değilse hiç başlamaz. Kesim, bilgisayardaki ve Telegram'daki kesimle aynı iş sırasından geçer.
import datetime as dt
import hashlib
import json
import re
import threading
import time
import urllib.parse

import ortak

VT = 'fatura'
YOKLAMA_AKTIF, YOKLAMA_BOS, AKTIF_SN = 3, 20, 150
KALP_SN = 45            # site açıkken durum satırı en geç bu kadar saniyede bir tazelenir (sitede "bağlı" görünsün)
DURUM_ARALIK = 1.5      # durum satırı en sık bu aralıkla yazılır (kesim sırasında yazma sayısı düşük kalsın)
YAS_SINIRI = {'kes': 90, 'yukle': 90, 'pdfAl': 90, 'kontrolDogrula': 90, 'karsilastirDia': 90, 'karsilastirPdf': 90}
# DİA'yı kullanan işler sürerken başka DİA işi başlatılmaz (03.12.2026: kontrolDogrula, karsilastirDia eklendi;
# 04.12.2026: karsilastirPdf)
MESGUL_DIA = {'kes': 'fatura kesimi', 'cek': 'sipariş çekme', 'pdfAl': 'PDF alma', 'kontrolDogrula': 'KONTROL doğrulama',
              'karsilastirDia': "DİA'dan karşılaştırma", 'karsilastirPdf': 'e-arşiv PDF kontrolü', 'diaAc': "DİA'ya giriş",
              'efaturaGonder': "e-faturaların GİB'e gönderimi"}
GONDER_BEKLE_SN = 900   # 18.12.2026: kurumsal e-faturaların DİA'dan GİB'e gönderilmesi en çok bu kadar beklenir
YAS_VARSAYILAN = 120
YOKLAMA_VARSAYILAN_GERI = 120   # açılışta bu kadar eski istekler de okunur (yaş sınırı ayrıca uygulanır)
GUNLUK_EN_COK = 40
PAZAR = {'ty': 'Trendyol', 'hb': 'Hepsiburada', 'n11': 'N11', 'pz': 'Pazarama', 'kt': 'Koçtaş'}
F_MUS, F_DUR, F_FAT = ('', 'bireysel', 'kurumsal'), ('teslim', 'tasima', 'isleme', 'yeni', 'yeniden', 'iptal', ''), ('yok', 'var', '')

API = {}
D = {'calisiyor': False, 'ayar': None, 'acilis': '', 'son': '', 'islenen': [], 'merhaba': 0.0, 'kayma': 0.0,
     'gunluk': [], 'kirli_durum': False, 'kirli_liste': False, 'son_durum': 0.0, 'liste_ozet': '', 'liste_surum': 0,
     'bekle': 0.0, 'kosul': threading.Condition(), 'uyandir': threading.Event()}


def _simdi():
    return dt.datetime.now(dt.timezone.utc)


def _iso(t=None):
    return (t or _simdi()).isoformat(timespec='milliseconds').replace('+00:00', 'Z')


def _coz(s):
    try:
        return dt.datetime.fromisoformat(str(s).replace('Z', '+00:00'))
    except ValueError:
        return None


def _pc_kimlik():
    p = re.sub(r'[^A-Za-z0-9._-]', '_', ortak.BILGISAYAR or 'pc')
    return ('x' + p if not p[:1].isalnum() else p)[:30]


def _istek(yontem, yol, govde=None, sure=12):
    import appwrite_gonder as aw
    if D['ayar'] is None or not D['ayar'].get('anahtar'):
        D['ayar'] = dict(aw.AYAR, anahtar=aw.anahtar())
    if not D['ayar']['anahtar']:
        raise aw.BaglantiYok('Appwrite anahtarı yok')
    return aw.istek(D['ayar'], yontem, yol, govde, sure=sure)


def _tablo(t):
    return '/tablesdb/%s/tables/%s/rows' % (VT, t)


# ---------- olay günlüğü (sitede "Olay akışı") ----------
def olay(metin, tur='bilgi', istek=None, alan=None):
    # alan: 'yukle' → sitedeki "Fatura yükle" sayfasının olay akışında da görünür
    g = {'z': _iso(), 'm': str(metin)[:600], 'tur': tur}
    if istek:
        g['istek'] = str(istek)[:40]
    if alan:
        g['k'] = alan
    with D['kosul']:
        D['gunluk'] = (D['gunluk'] + [g])[-GUNLUK_EN_COK:]
    durum_kirli()


def _telegram_olay(metin):
    # ortak.telegram'a giden her kesim bildirimi (kesildi, kontrol, atlandı, bitti, uzak işteki sorular) sitede de görünür
    m = str(metin or '').strip()
    if not m or m == D.get('tg_atla'):
        return   # tg_atla: bu modül olay akışına kendisi yazdı, yalnız telefona gidiyor
    tur = 'bilgi'
    if m.startswith(('✅',)):
        tur = 'iyi'
    elif m.startswith(('⚠', '⏭')):
        tur = 'uyari'
    elif m.startswith(('⛔', '❌')) or m.startswith('ℹ️ Hata') or 'Hata:' in m[:40] \
            or 'Kesim başlamadı' in m[:80] or 'hiçbir fatura kesilmedi' in m[:120]:
        # 03.12.2026: "Kesim başlamadı" sitede gri bilgi satırı olarak kalıyordu, kesim düğmesi tepki vermiyor sanıldı
        tur = 'hata'
    olay(m, tur)


def durum_kirli():
    with D['kosul']:
        D['kirli_durum'] = True
        D['kosul'].notify()


def liste_kirli():
    with D['kosul']:
        D['kirli_liste'] = True
        D['kosul'].notify()


def _aktif():
    return time.time() - D['merhaba'] < AKTIF_SN


# ---------- uygulama → site ----------
def _siparis_satiri(o, tk):
    if o.get('kesildi'):
        kl = 'Daha önce kesildi' + (' (elle işaretli)' if o.get('elleKesildi') else '')
    else:
        kl = o.get('kilit') or ('Kurumsal sipariş: e-fatura, elle kesilmeli' if o.get('kurumsal') and not o.get('kurumsalBilgi') else '')
    hazir = bool(o.get('siparisNo')) and tk._hazir(o)
    return {'n': o.get('siparisNo') or '', 'ad': o.get('isim') or '', 't': o.get('tarih') or '', 'ep': o.get('eposta') or '',
            'il': o.get('sehir') or '', 'u': [[str(k.get('stok') or ''), str(k.get('adet') or ''), str(k.get('fiyat') or '')]
                                              for k in (o.get('kalemler') or [])[:12]],
            'tp': o.get('toplam') or '', 'kg': o.get('kargoAd') or '', 'td': o.get('tyDurum') or 'teslim',
            'ia': 1 if o.get('iade') else 0, 'fv': 1 if o.get('faturaVar') else 0, 'bt': 1 if o.get('bitti') else 0,
            'k': 1 if o.get('kurumsal') else 0, 'kb': 1 if o.get('kurumsalBilgi') else 0, 'ks': 1 if o.get('kesildi') else 0,
            'h': 1 if hazir else 0, 'kl': str(kl)[:300], 'so': '; '.join(str(x) for x in o.get('sorun') or [])[:300],
            'bi': '; '.join(str(x) for x in o.get('bilgi') or [])[:400]}


def _liste_verisi():
    import telegram_komut as tk
    s = list(API['siparisler']() or [])
    return [_siparis_satiri(o, tk) for o in s if isinstance(o, dict)]


def _durum_verisi():
    import telegram_komut as tk
    kd = API['kesimDurum']()
    kesim = None
    if kd:
        kesim = {k: kd.get(k) for k in ('sira', 'toplam', 'isim', 'kesilen', 'kontrol', 'atlanan')}
        if kd.get('baslangic'):
            kesim['baslangic'] = _iso(dt.datetime.fromtimestamp(kd['baslangic'], dt.timezone.utc))
    lb = API['listeBilgi']() or None
    return {'v': 1, 'pc': ortak.BILGISAYAR, 'zaman': _iso(_simdi() + dt.timedelta(seconds=D['kayma'])), 'acilis': D['acilis'],
            'mesgul': API['mesgul']() or '', 'durdurIstendi': bool(API.get('durduruluyor') and API['durduruluyor']()),
            'liste': dict(lb, adet=len(API['siparisler']() or []), surum=D['liste_surum']) if lb else None,
            'filtre': dict(tk.DURUM['filtre']), 'cariAc': bool(API['cariAc']()), 'kesim': kesim,
            'gunluk': list(D['gunluk']), 'yoklama': YOKLAMA_AKTIF if _aktif() else YOKLAMA_BOS, 'dia': _dia_durumu()}


def _dia_durumu():
    """03.12.2026: sitede "DİA'ya giriş" kartı için DİA açık mı, giriş ekranında mı (yalnız pencere başlıkları, ucuz)."""
    try:
        import dia_giris
        return dia_giris.durum().get('d') or ''
    except Exception:
        return ''


def _yaz(tur, veri, sure=12):
    sid = '%s-%s' % (_pc_kimlik(), {'durum': 'd', 'liste': 'l', 'yukleme': 'y', 'karsilastirma': 'k'}[tur])
    r = _istek('PUT', _tablo('uzak') + '/' + sid, {'data': {'bilgisayar': ortak.BILGISAYAR[:100], 'tur': tur, 'zaman': _iso(),
                                                            'veri': json.dumps(veri, ensure_ascii=False, separators=(',', ':'))}}, sure=sure)
    # Bilgisayarın saati Appwrite'tan farklıysa komut yaşı yanlış hesaplanmasın: sunucunun yazdığı zamanla fark bulunur
    u = _coz((r or {}).get('$updatedAt'))
    if u:
        D['kayma'] = (u - _simdi()).total_seconds()


def _gonderici():
    while True:
        with D['kosul']:
            D['kosul'].wait(timeout=5)
            liste, durum = D['kirli_liste'], D['kirli_durum']
        if time.time() < D['bekle'] or D.get('kapandi'):
            continue   # kapanırken son durum satırını kapaniyor() yazar; bu iş onu ezmesin
        try:
            if liste:
                with D['kosul']:
                    D['kirli_liste'] = False
                v = _liste_verisi()
                ozet = hashlib.sha1(json.dumps(v, ensure_ascii=False, sort_keys=True).encode('utf-8')).hexdigest()
                if ozet != D['liste_ozet']:
                    D['liste_surum'] += 1
                    _yaz('liste', {'v': 1, 'pc': ortak.BILGISAYAR, 'surum': D['liste_surum'], 'zaman': _iso(), 'siparisler': v})
                    D['liste_ozet'] = ozet
                    durum = True
            if not durum and _aktif() and time.time() - D['son_durum'] > KALP_SN:
                durum = True   # site açıkken kalp atışı
            if not durum and _aktif():
                dd = _dia_durumu()   # DİA açıldı / kapandı / giriş ekranına düştü: site hemen görsün
                if dd != D.get('dia_son'):
                    D['dia_son'] = dd
                    durum = True
            if durum:
                bekle = DURUM_ARALIK - (time.time() - D['son_durum'])
                if bekle > 0:
                    time.sleep(bekle)
                with D['kosul']:
                    D['kirli_durum'] = False
                _yaz('durum', _durum_verisi())
                D['son_durum'] = time.time()
        except Exception as e:
            # İnternet yoksa ya da tablo kurulmadıysa sessizce bekle; sonra yeniden dene (kesim hiç etkilenmez)
            D['bekle'] = time.time() + (300 if 'HTTP 404' in str(e) else 30)
            with D['kosul']:
                D['kirli_durum'] = D['kirli_durum'] or durum
                D['kirli_liste'] = D['kirli_liste'] or liste


# ---------- site → uygulama ----------
def _tarih(s):
    try:
        return dt.datetime.strptime(str(s or '').strip(), '%d.%m.%Y').date()
    except ValueError:
        return None


def _komut_cek(v, istek):
    pz = str(v.get('pazar') or '')
    if pz not in PAZAR:
        return olay('Sipariş çekilmedi: pazaryeri tanınmadı', 'hata', istek)
    bas, bit = _tarih(v.get('bas')), _tarih(v.get('bit'))
    if not bas or not bit:
        return olay('Sipariş çekilmedi: tarih anlaşılamadı (gg.aa.yyyy)', 'hata', istek)
    bas, bit = min(bas, bit), max(bas, bit)
    bit = min(bit, dt.date.today())
    if bas > bit:
        return olay('Sipariş çekilmedi: başlangıç bugünden sonra olamaz', 'hata', istek)
    if (bit - bas).days > 366:
        return olay('Sipariş çekilmedi: aralık en çok 1 yıl olabilir', 'hata', istek)
    if API['mesgul']() == 'kes':
        return olay('Sipariş çekilmedi: şu an fatura kesimi sürüyor; kesim bitince çekin', 'hata', istek)
    b, s = bas.strftime('%d.%m.%Y'), bit.strftime('%d.%m.%Y')
    API['kuyruga']({'cmd': 'cek', 'pazar': pz, 'bas': b, 'bit': s, 'uzak': True, 'kaynak': 'site', 'istek': istek})
    olay('📥 %s · %s – %s siparişleri çekiliyor…' % (PAZAR[pz], b, s), 'bilgi', istek)


def _komut_ekle(v, istek):
    """Sipariş no ile ekle (15.12.2026, kullanıcı): Hepsiburada paket listesi yalnız son ~30 günü veriyor; numarası
    yazılan eski sipariş detaydan okunup listeye eklenir. Kesim kuralları ve mükerrer kontrolleri aynıdır."""
    pz = str(v.get('pazar') or '')
    if pz not in ('hb', 'ty'):   # 23.12.2026: Trendyol da (orderNumber ile)
        return olay('Sipariş eklenmedi: sipariş no ile ekleme yalnız Hepsiburada ve Trendyol için', 'hata', istek)
    pz_ad = 'Hepsiburada' if pz == 'hb' else 'Trendyol'
    nolar = []
    for x in re.split(r'[^0-9]+', str(v.get('nolar') or '')):
        if 6 <= len(x) <= 15 and x not in nolar:
            nolar.append(x)
    if not nolar:
        return olay('Sipariş eklenmedi: sipariş numarası anlaşılamadı (yalnız rakam, örn. 4005280751)', 'hata', istek)
    if len(nolar) > 100:
        return olay('Sipariş eklenmedi: bir seferde en çok 100 sipariş', 'hata', istek)
    if API['mesgul']() == 'kes':
        return olay('Sipariş eklenmedi: şu an fatura kesimi sürüyor; kesim bitince ekleyin', 'hata', istek)
    bugun = dt.date.today().strftime('%d.%m.%Y')
    API['kuyruga']({'cmd': 'cek', 'pazar': pz, 'bas': bugun, 'bit': bugun, 'ekle': nolar, 'uzak': True, 'kaynak': 'site', 'istek': istek})
    olay('📥 %s: %d sipariş numarayla getiriliyor (%s)…' % (pz_ad, len(nolar), ', '.join(nolar[:5]) + (' …' if len(nolar) > 5 else '')), 'bilgi', istek)


def cek_bitti(siparisler, uyari='', istek=None):
    """Uygulama, siteden istenen çekme bitince çağırır (Telegram'a değil sitenin olay akışına yazar)."""
    import telegram_komut as tk
    lb = API['listeBilgi']() or {}
    yer = '%s · %s – %s' % (PAZAR.get(lb.get('pazar'), 'Trendyol'), lb.get('bas', ''), lb.get('bit', ''))
    if not siparisler:
        olay('📥 %s: bu aralıkta sipariş bulunamadı (tarihler sipariş tarihidir)' % yer, 'uyari', istek)
    else:
        hz = [o for o in siparisler if tk._hazir(o)]
        olay('📥 Çekildi: %s · %d sipariş, %d tanesi kesilmeye hazır' % (yer, len(siparisler), len(hz)), 'iyi', istek)
    if uyari:
        olay('⚠️ ' + str(uyari), 'uyari', istek)
    liste_kirli()


def _komut_filtre(v, _istek_):
    import telegram_komut as tk
    f = dict(tk.DURUM['filtre'])
    for k, gecerli in (('mus', F_MUS), ('dur', F_DUR), ('fat', F_FAT)):
        if k in v and str(v[k]) in gecerli:
            f[k] = str(v[k])
    tk.DURUM['filtre'] = f
    try:
        if API.get('filtreUygula'):
            API['filtreUygula'](dict(f))   # bilgisayardaki filtre kutuları da değişir
    except Exception:
        pass
    durum_kirli()


def _komut_kes(v, istek):
    import telegram_komut as tk
    ms = API['mesgul']()
    if ms in MESGUL_DIA:
        return olay('⛔ Kesim başlatılmadı: şu an başka bir iş sürüyor (%s)' % MESGUL_DIA[ms], 'hata', istek)
    nolar = [str(x) for x in (v.get('nolar') or []) if str(x)][:400]
    if not nolar:
        return olay('Kesim başlatılmadı: sipariş seçilmedi', 'hata', istek)
    s = API['siparisler']() or []
    yer = {o.get('siparisNo'): i for i, o in enumerate(s) if isinstance(o, dict) and o.get('siparisNo')}
    yok = [n for n in nolar if n not in yer]
    hazir_degil = [n for n in nolar if n in yer and not tk._hazir(s[yer[n]])]
    if yok or hazir_degil:
        m = '⛔ Kesim başlatılmadı: '
        if yok:
            m += '%d sipariş uygulamadaki listede yok (%s)' % (len(yok), ', '.join(yok[:5]))
        if hazir_degil:
            m += ('; ' if yok else '') + '%d sipariş artık kesilmeye hazır değil (%s)' % (len(hazir_degil), ', '.join(hazir_degil[:5]))
        olay(m + '. Listeyi yenileyip yeniden seçin.', 'hata', istek)
        liste_kirli()
        return
    sira = sorted(yer[n] for n in nolar)   # uygulamadaki liste sırasıyla
    API['kuyruga']({'cmd': 'kes', 'sira': sira, 'uzak': True, 'kaynak': 'site', 'istek': istek})
    kim = str(v.get('kim') or '').strip()[:60]
    olay('▶️ Kesim sıraya alındı: %d fatura%s. Her fatura kesildikçe burada görünür.' % (len(sira), (' (%s)' % kim) if kim else ''), 'bilgi', istek)


def k_iptal_mi():
    """05.12.2026: sitede Karşılaştır'daki DİA işi (PDF kontrolü / DİA'dan okuma) için "İptal et"e basıldı mı"""
    return bool(K['is'] in ('pdf', 'dia') and isinstance(K['dia'], dict) and K['dia'].get('iptal'))


def _komut_durdur(v, istek):
    # 05.12.2026 (kullanıcı: "iptal butonu ekle iptale tıkladığımız anda sağlam şekilde iptal etsin"): Karşılaştır'daki DİA işi
    # sürüyorsa (ya da sırada bekliyorsa) o iptal edilir: elindeki fatura / PDF kaydı biter, sonra durur; toplu PDF'te bu iş için
    # işaretlenen satırların işareti kaldırılır, süzgeç eski haline döner. DİA'da hiçbir şey silinmez, gönderilmez.
    if K['is'] in ('pdf', 'dia') and isinstance(K['dia'], dict):
        if not K['dia'].get('iptal'):
            K['dia']['iptal'] = True
            K['dia']['suan'] = 'iptal ediliyor…'
            API['durdur']()
            _k_yayinla()
            ad = K_IS_ADI.get(K['is'], 'iş')
            olay('⏹ %s iptal ediliyor: elindeki fatura bitince duracak%s' % (
                ad[:1].upper() + ad[1:], "; bu iş için DİA'da işaretlenen satırların işareti kaldırılır"
                if K['is'] == 'pdf' else ''), 'uyari', istek, 'kars')
        return
    if API['mesgul']() != 'kes':
        return olay('Durdurulacak bir iş yok', 'bilgi', istek)
    API['durdur']()
    olay('⏹ Durduruluyor: elindeki fatura bitince duracak', 'uyari', istek)


# ---------- pazaryerine fatura yükleme (03.12.2026, kullanıcı: "pazaryerlerine fatura yükleme kısmını bizim siteye de ekle") ----------
# Sitedeki "Fatura yükle" sayfası. Masaüstündeki "Pazaryerine fatura yükle" sayfasıyla aynı işler (trendyol_fatura): siparişler
# çekilir, klasördeki kurumsal e-fatura PDF'leri siparişle karşılaştırılır; sonuç "uzak" tablosundaki "yukleme" satırına yazılır.
# Yükleme sitede onaylanır (masaüstündeki onay sorusunun aynısı). Uygulama yüklemeden hemen önce listeyi yeniden kurar (PDF'ler
# yeniden okunur, kontroller yeniden yapılır, yüklenmiş olanlara bakılır); seçilenlerden biri bile artık hazır değilse ya da
# fatura numarası değişmişse hiçbiri yüklenmez. İş ayrı iş parçacığında yürür: kesimi ve DİA'yı beklemez, onlara dokunmaz.
YUKLE_PAZAR = {'ty': 'Trendyol', 'hb': 'Hepsiburada', 'n11': 'N11', 'pz': 'Pazarama', 'kt': 'Koçtaş'}   # 14.12.2026: Koçtaş · 16.12.2026: Pazarama
YUKLE_PAZARA = {'ty': "Trendyol'a", 'hb': "Hepsiburada'ya", 'n11': "N11'e", 'pz': "Pazarama'ya", 'kt': "Koçtaş'a"}
YUKLE_EN_COK = 50
YUKLE_TAZE_SN = 600   # siparişler bundan önce çekildiyse yüklemeden önce pazaryerinden yeniden çekilir
Y = {'is': '', 'kilit': threading.Lock(), 'sip': None, 'sip_zaman': 0.0, 'aralik': None, 'veri': None, 'yukleme': None, 'pdf': None,
     'dogrula': None}
IS_ADI = {'yukle': 'yükleme', 'liste': 'fatura kontrolü', 'pdf': "PDF alma", 'dogrula': 'KONTROL doğrulama'}


def _aralik(v):
    bas, bit = _tarih(v.get('bas')), _tarih(v.get('bit'))
    if not bas or not bit:
        return None, None, 'tarih anlaşılamadı (gg.aa.yyyy)'
    bas, bit = min(bas, bit), min(max(bas, bit), dt.date.today())
    if bas > bit:
        return None, None, 'başlangıç bugünden sonra olamaz'
    if (bit - bas).days > 366:
        return None, None, 'aralık en çok 1 yıl olabilir'
    return bas.strftime('%d.%m.%Y'), bit.strftime('%d.%m.%Y'), ''


def _y_satir(x):
    return {'siparisNo': x.get('siparisNo') or '', 'isim': x.get('isim') or '', 'toplam': x.get('toplam') or '',
            'tarih': x.get('tarih') or '', 'faturaNo': x.get('faturaNo') or '', 'paket': str(x.get('paket') or ''),
            'dosya': x.get('dosya') or '', 'hazir': bool(x.get('hazir')), 'neden': str(x.get('neden') or '')[:300],
            'pdfYok': bool(x.get('pdfYok')), 'kontrolVar': bool(x.get('kontrolVar')),
            'kontroller': [[str(a), str(d), str(z)[:160]] for a, d, z in (x.get('kontroller') or [])]}


def _y_yayinla(**degisen):
    """Sitedeki "Fatura yükle" sayfasının verisi (bilgisayar başına tek satır). İnternet yoksa sessizce geçer; iş sürer."""
    v = dict(Y['veri'] or {'v': 1, 'durum': 'bos', 'satirlar': [], 'bos': [], 'yuklenen': []})
    v.update(degisen)
    v.update(pc=ortak.BILGISAYAR, zaman=_iso(), yukleme=Y['yukleme'], pdf=Y['pdf'], dogrula=Y['dogrula'])
    Y['veri'] = v
    try:
        _yaz('yukleme', v)
    except Exception:
        pass


def _y_liste_kur(pz, bas, bit, cek):
    """cek: True her zaman çeker; False yalnız elde liste yoksa / başka aralıksa / eskidiyse; None hiç çekmez.
    Dönüş: (satırlar, eşleşmeyen PDF'ler, bu pazaryerine yüklenenler)"""
    import trendyol_fatura as tf
    pz_ad = YUKLE_PAZAR[pz]
    if cek or (cek is False and (Y['sip'] is None or Y['aralik'] != (pz, bas, bit) or time.time() - Y['sip_zaman'] > YUKLE_TAZE_SN)):
        sip = ortak.trendyol_cek(bas, bit, pz) or []
        Y['sip'] = {o.get('siparisNo'): o for o in sip if isinstance(o, dict) and o.get('siparisNo')}
        Y['sip_zaman'], Y['aralik'] = time.time(), (pz, bas, bit)
    satirlar, bos, yuklenen = tf.liste(list((Y['sip'] or {}).values()), alt=pz_ad)
    kayit = tf.yuklenenler()
    yk = []
    for x in yuklenen:
        n = str(x.get('siparisNo') or '')
        if ('Hepsiburada' if n.startswith('HB-') else 'N11' if n.startswith('N11-') else 'Pazarama' if n.startswith('PZ-') else 'Koçtaş' if n.startswith('KT-') else 'Trendyol') != pz_ad:
            continue
        yk.append({'siparisNo': n, 'isim': x.get('isim') or '', 'faturaNo': x.get('faturaNo') or '', 'zaman': x.get('zaman') or '',
                   'sonuc': x.get('sonuc') or '', 'mesaj': str(x.get('mesaj') or '')[:200], 'link': (kayit.get(n) or {}).get('link') or ''})
    return satirlar, bos, yk


def _y_liste_yayinla(durum, satirlar, bos, yk, **ek):
    import trendyol_fatura as tf
    _y_yayinla(durum=durum, kontrol=_iso(), satirlar=[_y_satir(x) for x in satirlar], bos=[str(f) for f in bos][:200],
               yuklenen=yk, klasor=tf.KLASOR, **ek)


def _hata_metni(e):
    return str(e) if isinstance(e, ortak.Hata) else '%s: %s' % (type(e).__name__, e)


def _yukle_liste_is(pz, bas, bit, istek):
    pz_ad = YUKLE_PAZAR[pz]
    try:
        bos_ = {'satirlar': [], 'bos': [], 'yuklenen': []} if (Y['veri'] or {}).get('pazar') != pz else {}
        _y_yayinla(durum='hazirlaniyor', mesaj='', istek=istek, pazar=pz, bas=bas, bit=bit, **bos_)
        olay('📄 %s · %s – %s faturaları kontrol ediliyor…' % (pz_ad, bas, bit), 'bilgi', istek, 'yukle')
        satirlar, bos, yk = _y_liste_kur(pz, bas, bit, True)
        hz = [x for x in satirlar if x.get('hazir')]
        if not Y['sip']:
            mesaj = "%s'da %s – %s arasında verilen sipariş bulunamadı (tarihler sipariş tarihidir). Daha geniş bir aralık seçin." % (pz_ad, bas, bit)
        elif not satirlar:
            mesaj = "%s'da bu aralıkta faturası beklenen kurumsal sipariş yok." % pz_ad
        else:
            mesaj = ''
        _y_liste_yayinla('hazir', satirlar, bos, yk, mesaj=mesaj)
        olay('📄 Kontrol edildi: %s · %d kurumsal sipariş, %d fatura yüklemeye hazır%s' % (
            pz_ad, len(satirlar), len(hz), (' · %d eşleşmeyen PDF' % len(bos)) if bos else ''), 'iyi' if hz else 'bilgi', istek, 'yukle')
    except Exception as e:
        _y_yayinla(durum='hata', mesaj="%s'dan siparişler alınamadı: %s" % (pz_ad, _hata_metni(e)), kontrol=_iso(),
                   satirlar=[], bos=[], yuklenen=[])
        olay('❌ Faturalar kontrol edilemedi: %s' % _hata_metni(e), 'hata', istek, 'yukle')
    finally:
        Y['is'] = ''


def _komut_yukle_liste(v, istek):
    pz = str(v.get('pazar') or '')
    if pz not in YUKLE_PAZAR:
        return olay('Faturalar kontrol edilmedi: pazaryeri tanınmadı', 'hata', istek, 'yukle')
    bas, bit, h = _aralik(v)
    if h:
        return olay('Faturalar kontrol edilmedi: %s' % h, 'hata', istek, 'yukle')
    with Y['kilit']:
        if Y['is']:
            return olay('Faturalar kontrol edilmedi: şu an %s sürüyor; bitince yeniden deneyin' % (
                IS_ADI.get(Y['is'], 'başka bir iş')), 'hata', istek, 'yukle')
        Y['is'] = 'liste'
    threading.Thread(target=_yukle_liste_is, args=(pz, bas, bit, istek), daemon=True).start()


def _yukle_is(pz, bas, bit, secim, kim, istek):
    import trendyol_fatura as tf
    pz_ad = YUKLE_PAZAR[pz]
    onceki = Y['yukleme']
    try:
        Y['yukleme'] = {'toplam': len(secim), 'sira': 0, 'suan': '', 'suanAd': '', 'nolar': [n for n, _f in secim], 'sonuc': {},
                        'kim': kim, 'istek': istek, 'baslangic': _iso(), 'bitis': '', 'ozet': ''}
        _y_yayinla(durum='yukleniyor', istek=istek)
        olay("📤 %d fatura %s yükleniyor: PDF'ler yeniden kontrol ediliyor…%s" % (len(secim), YUKLE_PAZARA[pz], (' (%s)' % kim) if kim else ''),
             'bilgi', istek, 'yukle')
        # Yüklemeden hemen önce liste yeniden kurulur: PDF'ler yeniden okunur, kesilen/yüklenen kayıtlarına yeniden bakılır
        satirlar, bos, yk = _y_liste_kur(pz, bas, bit, False)
        m = {x['siparisNo']: x for x in satirlar}
        sorun = []
        for n, fno in secim:
            x = m.get(n)
            if not x:
                sorun.append('%s: listede yok (faturası pazaryerinde görünüyor ya da sipariş iptal)' % n)
            elif x.get('faturaNo') != fno:
                sorun.append('%s: fatura no değişti (%s → %s)' % (x.get('isim') or n, fno, x.get('faturaNo') or 'yok'))
            elif not x.get('hazir'):
                sorun.append('%s: %s' % (x.get('isim') or n, x.get('neden') or 'artık hazır değil'))
        if sorun:
            Y['yukleme'] = onceki
            _y_liste_yayinla('hazir', satirlar, bos, yk)
            olay('⛔ Hiçbir fatura yüklenmedi: seçilenlerden %d tanesi artık yüklemeye hazır değil. Listeye bakıp yeniden seçin.\n%s' % (
                len(sorun), '\n'.join(sorun[:8])), 'hata', istek, 'yukle')
            return
        hazir = [m[n] for n, _f in secim]
        _y_liste_yayinla('yukleniyor', satirlar, bos, yk)
        say = {'yuklendi': 0, 'zatenVar': 0, 'hata': 0}
        # 18.12.2026 (kullanıcı: "yüklediğimiz zaman e-fatura gönder tuşuna bassın"): kurumsal e-faturalar (STC) yüklemeden
        # hemen önce DİA'dan GİB'e gönderilir. Gönderildiği Giden Kutusu'nda görülmeyen fatura pazaryerine YÜKLENMEZ.
        # İş, uygulamanın iş sırasından geçer (kesimle aynı anda DİA'ya dokunmaz); e-arşivler (ETC) gönderilmez.
        stc = [h['faturaNo'] for h in hazir if str(h.get('faturaNo') or '').startswith('STC')]
        gonderim = {}
        if stc:
            Y['yukleme'].update(suan='', suanAd="DİA'da GİB'e gönderiliyor (%d e-fatura)" % len(stc))
            _y_yayinla()
            olay("📨 %d kurumsal e-fatura DİA'dan GİB'e gönderiliyor (E-Fatura Gönder), sonra %s yüklenecek…" % (len(stc), YUKLE_PAZARA[pz]),
                 'bilgi', None, 'yukle')
            is_ = {'cmd': 'efaturaGonder', 'nolar': stc, 'uzak': True, 'kaynak': 'site', 'istek': istek, 'bitti': threading.Event()}
            API['kuyruga'](is_)
            if not is_['bitti'].wait(GONDER_BEKLE_SN):
                gonderim = {n: (False, "GİB'e gönderim %d dakikada bitmedi; DİA'da bakın" % (GONDER_BEKLE_SN // 60)) for n in stc}
            else:
                gonderim = is_.get('sonuc') or {}
                if is_.get('hata'):
                    gonderim = {n: (False, is_['hata']) for n in stc}
            gitti = [n for n in stc if (gonderim.get(n) or (False,))[0]]
            olay('📨 GİB gönderimi: %d / %d e-fatura gönderildi%s' % (len(gitti), len(stc), '' if len(gitti) == len(stc) else
                 ' — gönderilmeyenler yüklenmeyecek'), 'iyi' if len(gitti) == len(stc) else 'uyari', None, 'yukle')
        for i, h in enumerate(hazir, 1):
            if D.get('kapandi'):
                break   # pencere kapanıyor: sıradakine geçilmez
            Y['yukleme'].update(sira=i, suan=h['siparisNo'], suanAd=h.get('isim') or '')
            _y_yayinla()
            g_ = gonderim.get(h['faturaNo']) if str(h.get('faturaNo') or '').startswith('STC') else (True, '')
            try:
                if not g_ or not g_[0]:
                    durum_, mesaj = 'hata', "GİB'e gönderilmediği için yüklenmedi: %s" % ((g_ or (False, 'sonuç gelmedi'))[1])
                else:
                    durum_, mesaj = tf.pazaryerine_yukle(h)
            except Exception as e:
                durum_, mesaj = 'hata', _hata_metni(e)
            durum_ = durum_ if durum_ in say else 'hata'
            say[durum_] += 1
            Y['yukleme']['sonuc'][h['siparisNo']] = {'d': durum_, 'm': str(mesaj)[:200]}
            ortak.log.push('%s fatura yükleme (siteden%s): %s · %s · paket %s · %s — %s' % (
                pz_ad, ', ' + kim if kim else '', h['isim'], h['faturaNo'], h['paket'], h['dosya'], mesaj))
            if durum_ in ('yuklendi', 'zatenVar') and (Y['sip'] or {}).get(h['siparisNo']):
                Y['sip'][h['siparisNo']]['faturaVar'] = True
            simge, ad, tur = {'yuklendi': ('📤', 'Yüklendi', 'iyi'), 'zatenVar': ('ℹ️', 'Zaten vardı', 'bilgi')}.get(durum_, ('❌', 'Yüklenemedi', 'hata'))
            # istek eklenmez: her fatura için ayrı bildirim balonu çıkmasın (hata yine balon olur; sonuç akışta ve tabloda)
            olay('%s %s · %s · %s: %s' % (simge, ad, h['isim'], h['faturaNo'], mesaj), tur, None, 'yukle')
        try:
            ortak.log.yaz()
        except Exception:
            pass
        ozet = '%d yüklendi%s%s' % (say['yuklendi'], ', %d zaten vardı' % say['zatenVar'] if say['zatenVar'] else '',
                                    ', %d yüklenemedi' % say['hata'] if say['hata'] else '')
        Y['yukleme'].update(suan='', suanAd='', bitis=_iso(), ozet=ozet)
        bildirim = '🏁 Fatura yükleme bitti (%s, siteden): %s' % (pz_ad, ozet)
        olay(bildirim, 'uyari' if say['hata'] else 'iyi', istek, 'yukle')
        D['tg_atla'] = bildirim   # telefona da gitsin; sitenin olay akışına ikinci kez yazılmasın
        try:
            ortak.telegram(bildirim)
        finally:
            D['tg_atla'] = None
        satirlar, bos, yk = _y_liste_kur(pz, bas, bit, None)   # yüklenenler listeden düşer, "Yüklenenler"e geçer
        _y_liste_yayinla('hazir', satirlar, bos, yk)
    except Exception as e:
        olay('❌ Yükleme yarıda kesildi: %s' % _hata_metni(e), 'hata', istek, 'yukle')
        if Y['yukleme'] and Y['yukleme'] is not onceki:
            Y['yukleme'].update(suan='', suanAd='', bitis=_iso(), ozet=Y['yukleme'].get('ozet') or 'yarıda kesildi')
        _y_yayinla(durum='hazir' if (Y['veri'] or {}).get('satirlar') else 'hata', mesaj='Yükleme yarıda kesildi: %s' % _hata_metni(e))
    finally:
        Y['is'] = ''


def _komut_yukle(v, istek):
    pz = str(v.get('pazar') or '')
    if pz not in YUKLE_PAZAR:
        return olay('⛔ Yüklenmedi: pazaryeri tanınmadı', 'hata', istek, 'yukle')
    bas, bit, h = _aralik(v)
    if h:
        return olay('⛔ Yüklenmedi: %s' % h, 'hata', istek, 'yukle')
    ham = v.get('secim') if isinstance(v.get('secim'), list) else []
    secim = [(str(x[0]), str(x[1])) for x in ham
             if isinstance(x, (list, tuple)) and len(x) == 2 and str(x[0]) and re.match(r'^[A-Z]{3}\d{13}$', str(x[1]))]
    if not secim:
        return olay('⛔ Yüklenmedi: fatura seçilmedi', 'hata', istek, 'yukle')
    if len(secim) != len(ham) or len({n for n, _f in secim}) != len(secim):
        return olay('⛔ Yüklenmedi: seçim anlaşılamadı; sayfayı yenileyip yeniden seçin', 'hata', istek, 'yukle')
    if len(secim) > YUKLE_EN_COK:
        return olay('⛔ Yüklenmedi: bir seferde en çok %d fatura yüklenir' % YUKLE_EN_COK, 'hata', istek, 'yukle')
    with Y['kilit']:
        if Y['is']:
            return olay('⛔ Yüklenmedi: şu an %s sürüyor; bitince yeniden deneyin' % (
                IS_ADI.get(Y['is'], 'başka bir iş')), 'hata', istek, 'yukle')
        Y['is'] = 'yukle'
    kim = str(v.get('kim') or '').strip()[:60]
    threading.Thread(target=_yukle_is, args=(pz, bas, bit, secim, kim, istek), daemon=True).start()


# ---------- eksik e-fatura PDF'lerini DİA'dan alma (03.12.2026, "Fatura yükle" sayfasındaki "Eksik PDF'leri al") ----------
# Site fatura numaralarını gönderir; iş uygulamanın iş sırasına girer (kesimle aynı anda DİA'ya dokunmaz: uygulama.pdf_al_isi).
# İlerleme ve sonuç "yukleme" satırının "pdf" alanında; bitince liste yeniden kurulur (PDF'i gelen satırlar "Hazır" olur).
# Hiçbir şey yüklenmez; yükleme yine ayrıca onaylanır.
PDF_AL_EN_COK = 30


def _komut_pdf_al(v, istek):
    pz = str(v.get('pazar') or '')
    if pz not in YUKLE_PAZAR:
        return olay("⛔ PDF'ler alınmadı: pazaryeri tanınmadı", 'hata', istek, 'yukle')
    bas, bit, h = _aralik(v)
    if h:
        return olay("⛔ PDF'ler alınmadı: %s" % h, 'hata', istek, 'yukle')
    ham = v.get('nolar') if isinstance(v.get('nolar'), list) else []
    nolar = []
    for x in ham:
        x = str(x).strip().upper()
        if re.match(r'^STC\d{13}$', x) and x not in nolar:
            nolar.append(x)
    if not nolar or len(nolar) != len(ham):
        return olay("⛔ PDF'ler alınmadı: fatura seçimi anlaşılamadı; sayfayı yenileyip yeniden deneyin", 'hata', istek, 'yukle')
    if len(nolar) > PDF_AL_EN_COK:
        return olay("⛔ PDF'ler alınmadı: bir seferde en çok %d fatura" % PDF_AL_EN_COK, 'hata', istek, 'yukle')
    ms = API['mesgul']()
    if ms in MESGUL_DIA:
        return olay("⛔ PDF'ler alınmadı: şu an %s sürüyor; bitince yeniden deneyin" % MESGUL_DIA[ms], 'hata', istek, 'yukle')
    with Y['kilit']:
        if Y['is']:
            return olay("⛔ PDF'ler alınmadı: şu an %s sürüyor; bitince yeniden deneyin" % IS_ADI.get(Y['is'], 'başka bir iş'),
                        'hata', istek, 'yukle')
        Y['is'] = 'pdf'
    kim = str(v.get('kim') or '').strip()[:60]
    Y['pdf'] = {'toplam': len(nolar), 'sira': 0, 'suan': '', 'nolar': nolar, 'sonuc': {}, 'kim': kim, 'istek': istek,
                'baslangic': _iso(), 'bitis': '', 'ozet': ''}
    _y_yayinla(durum='pdf', istek=istek)
    API['kuyruga']({'cmd': 'pdfAl', 'nolar': nolar, 'pazar': pz, 'bas': bas, 'bit': bit, 'kim': kim, 'uzak': True,
                    'kaynak': 'site', 'istek': istek})
    olay("📄 %d faturanın PDF'i DİA'dan alınacak…%s" % (len(nolar), (' (%s)' % kim) if kim else ''), 'bilgi', istek, 'yukle')


def pdf_al_ilerle(n, x):
    """uygulama.pdf_al_isi her fatura başlarken (x None) ve bitince ((ok, yol/neden)) çağırır."""
    p = Y['pdf']
    if not p:
        return
    if x is None:
        p.update(suan=n, sira=(p['nolar'].index(n) + 1) if n in p['nolar'] else p.get('sira', 0))
    else:
        p['sonuc'][n] = {'d': 'tamam' if x[0] else 'hata', 'm': '' if x[0] else str(x[1])[:200]}
    _y_yayinla()


def pdf_al_bitti(m, sonuc, hata=''):
    """uygulama.pdf_al_isi bitince (ya da başlamadan vazgeçince) çağırır: sonuç olay akışına ve telefona, liste yenilenir."""
    istek, pz, bas, bit = m.get('istek'), m.get('pazar'), m.get('bas'), m.get('bit')
    m['_bildirildi'] = True
    try:
        tamam = [n for n, (ok_, _y) in sonuc.items() if ok_]
        olmayan = [(n, y_) for n, (ok_, y_) in sonuc.items() if not ok_]
        if Y['pdf'] is not None:
            for n, (ok_, y_) in sonuc.items():
                Y['pdf']['sonuc'][n] = {'d': 'tamam' if ok_ else 'hata', 'm': '' if ok_ else str(y_)[:200]}
            ozet = '%d alındı%s' % (len(tamam), ', %d alınamadı' % len(olmayan) if olmayan else '') if sonuc else (hata or 'başlamadı')
            Y['pdf'].update(suan='', bitis=_iso(), ozet=ozet[:300])
        if not sonuc:
            olay('⛔ ' + (hata or "PDF'ler alınmadı"), 'hata', istek, 'yukle')
        else:
            bildirim = "🏁 E-fatura PDF'leri: %d alındı%s" % (len(tamam), ', %d alınamadı' % len(olmayan) if olmayan else '')
            ayrinti = ['%s: %s' % (n, str(y_)[:160]) for n, y_ in olmayan[:8]] + ([hata] if hata else [])
            olay(bildirim + ('\n' + '\n'.join(ayrinti) if ayrinti else ''), 'uyari' if olmayan or hata else 'iyi', istek, 'yukle')
            D['tg_atla'] = bildirim   # telefona da gitsin; sitenin olay akışına ikinci kez yazılmasın
            try:
                ortak.telegram(bildirim + ('\n' + '\n'.join(ayrinti) if ayrinti else ''))
            finally:
                D['tg_atla'] = None
        if pz in YUKLE_PAZAR and bas and bit:
            try:   # PDF'i gelen satırlar "Hazır" olsun
                satirlar, bos, yk = _y_liste_kur(pz, bas, bit, False)
                _y_liste_yayinla('hazir', satirlar, bos, yk)
            except Exception as e:
                _y_yayinla(durum='hazir' if (Y['veri'] or {}).get('satirlar') else 'hata',
                           mesaj='PDF alındı ama liste yenilenemedi: %s. "Faturaları kontrol et"e basın.' % _hata_metni(e))
        else:
            _y_yayinla(durum='hazir' if (Y['veri'] or {}).get('satirlar') else 'bos')
    finally:
        Y['is'] = ''


# ---------- KONTROL EDİLECEK işaretini DİA'dan doğrulama (03.12.2026, "Fatura yükle" sayfasındaki "KONTROL'ü doğrula") ----------
# Site sipariş numaralarını gönderir; iş uygulamanın iş sırasına girer (kesimle aynı anda DİA'ya dokunmaz:
# uygulama.kontrol_dogrula_isi → kontrol_dogrula.py). DİA Fatura Listesi salt okunur okunur; hepsi tutarsa işaret kalkar.
# İlerleme ve sonuç "yukleme" satırının "dogrula" alanında; bitince liste yeniden kurulur (işareti kalkan satır "Hazır" olur).
# Hiçbir şey yüklenmez.
DOGRULA_EN_COK = 30


def _komut_kontrol_dogrula(v, istek):
    pz = str(v.get('pazar') or '')
    if pz not in YUKLE_PAZAR:
        return olay('⛔ Doğrulanmadı: pazaryeri tanınmadı', 'hata', istek, 'yukle')
    bas, bit, h = _aralik(v)
    if h:
        return olay('⛔ Doğrulanmadı: %s' % h, 'hata', istek, 'yukle')
    ham = v.get('nolar') if isinstance(v.get('nolar'), list) else []
    nolar = []
    for x in ham:
        x = str(x).strip()
        if re.match(r'^(HB-|N11-|PZ-|KT-)?\d{5,20}$', x) and x not in nolar:
            nolar.append(x)
    if not nolar or len(nolar) != len(ham):
        return olay('⛔ Doğrulanmadı: sipariş seçimi anlaşılamadı; sayfayı yenileyip yeniden deneyin', 'hata', istek, 'yukle')
    if len(nolar) > DOGRULA_EN_COK:
        return olay('⛔ Doğrulanmadı: bir seferde en çok %d fatura' % DOGRULA_EN_COK, 'hata', istek, 'yukle')
    ms = API['mesgul']()
    if ms in MESGUL_DIA:
        return olay('⛔ Doğrulanmadı: şu an %s sürüyor; bitince yeniden deneyin' % MESGUL_DIA[ms], 'hata', istek, 'yukle')
    with Y['kilit']:
        if Y['is']:
            return olay('⛔ Doğrulanmadı: şu an %s sürüyor; bitince yeniden deneyin' % IS_ADI.get(Y['is'], 'başka bir iş'),
                        'hata', istek, 'yukle')
        Y['is'] = 'dogrula'
    kim = str(v.get('kim') or '').strip()[:60]
    Y['dogrula'] = {'toplam': len(nolar), 'sira': 0, 'suan': '', 'nolar': nolar, 'sonuc': {}, 'kim': kim, 'istek': istek,
                    'baslangic': _iso(), 'bitis': '', 'ozet': ''}
    _y_yayinla(durum='dogrula', istek=istek)
    olay("🔎 %d faturanın KONTROL işareti DİA'dan doğrulanacak…%s" % (len(nolar), (' (%s)' % kim) if kim else ''), 'bilgi', istek, 'yukle')
    threading.Thread(target=_dogrula_sirala, args=(pz, bas, bit, nolar, kim, istek), daemon=True).start()


def _dogrula_sirala(pz, bas, bit, nolar, kim, istek):
    # Sipariş bilgisi (PDF karşılaştırması için) son kurulan listeden; liste başka aralıksa ya da eskidiyse pazaryerinden
    # yeniden çekilir (ayrı iş parçacığında: sitenin istek okuması beklemesin)
    try:
        if Y['sip'] is None or Y['aralik'] != (pz, bas, bit) or time.time() - Y['sip_zaman'] > YUKLE_TAZE_SN:
            _y_liste_kur(pz, bas, bit, True)
        sip = {n: dict(Y['sip'][n]) for n in nolar if (Y['sip'] or {}).get(n)}
    except Exception as e:
        kontrol_dogrula_bitti({'istek': istek}, {},   # pazar verilmez: liste yeniden çekilmeye çalışılmasın
                              'Doğrulanmadı: siparişler %s\'dan alınamadı: %s' % (YUKLE_PAZAR[pz], _hata_metni(e)))
        return
    API['kuyruga']({'cmd': 'kontrolDogrula', 'nolar': nolar, 'sip': sip, 'pazar': pz, 'bas': bas, 'bit': bit, 'kim': kim,
                    'uzak': True, 'kaynak': 'site', 'istek': istek})


def kontrol_dogrula_ilerle(n, x):
    """uygulama.kontrol_dogrula_isi her sipariş başlarken (x None) ve bitince ((tamam, açıklama)) çağırır."""
    p = Y['dogrula']
    if not p:
        return
    if x is None:
        p.update(suan=n, sira=(p['nolar'].index(n) + 1) if n in p['nolar'] else p.get('sira', 0))
    else:
        p['sonuc'][n] = {'d': 'tamam' if x[0] else 'hata', 'm': str(x[1])[:220]}
    _y_yayinla()


def kontrol_dogrula_bitti(m, sonuc, hata=''):
    """uygulama.kontrol_dogrula_isi bitince (ya da başlamadan vazgeçince) çağırır: sonuç olay akışına ve telefona, liste yenilenir."""
    istek, pz, bas, bit = m.get('istek'), m.get('pazar'), m.get('bas'), m.get('bit')
    m['_bildirildi'] = True
    try:
        tamam = [n for n, (ok_, _y) in sonuc.items() if ok_]
        kalan = [(n, y_) for n, (ok_, y_) in sonuc.items() if not ok_]
        if Y['dogrula'] is not None:
            for n, (ok_, y_) in sonuc.items():
                Y['dogrula']['sonuc'][n] = {'d': 'tamam' if ok_ else 'hata', 'm': str(y_)[:220]}
            ozet = '%d işaret kaldırıldı%s' % (len(tamam), ', %d işaret kaldı' % len(kalan) if kalan else '') if sonuc else (hata or 'başlamadı')
            Y['dogrula'].update(suan='', bitis=_iso(), ozet=ozet[:300])
        if not sonuc:
            olay('⛔ ' + (hata or 'Doğrulanmadı'), 'hata', istek, 'yukle')
        else:
            bildirim = '🏁 KONTROL doğrulama: %d işaret kaldırıldı%s' % (len(tamam), ', %d işaret kaldı' % len(kalan) if kalan else '')
            ayrinti = ['%s: %s' % (n, str(y_)[:180]) for n, y_ in kalan[:8]] + ([hata] if hata else [])
            olay(bildirim + ('\n' + '\n'.join(ayrinti) if ayrinti else ''), 'uyari' if kalan or hata else 'iyi', istek, 'yukle')
            D['tg_atla'] = bildirim   # telefona da gitsin; sitenin olay akışına ikinci kez yazılmasın
            try:
                ortak.telegram(bildirim + ('\n' + '\n'.join(ayrinti) if ayrinti else ''))
            finally:
                D['tg_atla'] = None
        if pz in YUKLE_PAZAR and bas and bit:
            try:   # işareti kalkan satırlar "Hazır" olsun
                satirlar, bos, yk = _y_liste_kur(pz, bas, bit, False)
                _y_liste_yayinla('hazir', satirlar, bos, yk)
            except Exception as e:
                _y_yayinla(durum='hazir' if (Y['veri'] or {}).get('satirlar') else 'hata',
                           mesaj='Doğrulandı ama liste yenilenemedi: %s. "Faturaları kontrol et"e basın.' % _hata_metni(e))
        else:
            _y_yayinla(durum='hazir' if (Y['veri'] or {}).get('satirlar') else 'bos')
    finally:
        Y['is'] = ''


# ---------- faturaları siparişle karşılaştırma (03.12.2026, kullanıcı: "hem mailleri karşılaştırsın hem tutarları hem notları
# onun için bir şey ekle siteye") ----------
# Sitedeki "Fatura kes → Karşılaştır" sekmesi. "Karşılaştır" DİA'ya dokunmaz (karsilastir.liste): siparişler çekilir; kesim
# kaydı, klasördeki PDF ve pazaryerindeki fatura durumuyla karşılaştırılır. "DİA'dan oku" uygulamanın iş sırasına girer
# (kesimle aynı anda DİA'ya dokunmaz: uygulama.karsilastir_dia_isi): Fatura Listesi SALT OKUNUR okunur, tutar ve açıklama
# oradan alınır. Sonuç "uzak" tablosundaki "karsilastirma" satırında. Hiçbir şey değiştirilmez, gönderilmez.
KARS_PAZAR = {'ty': 'Trendyol', 'hb': 'Hepsiburada', 'n11': 'N11', 'pz': 'Pazarama', 'kt': 'Koçtaş'}
KARS_EN_COK_SATIR = 400
K = {'is': '', 'kilit': threading.Lock(), 'sip': None, 'sip_zaman': 0.0, 'aralik': None, 'veri': None, 'dia': None}
K_IS_ADI = {'liste': 'karşılaştırma', 'dia': "DİA'dan okuma", 'pdf': 'e-arşiv PDF kontrolü'}


def _k_satir(x):
    def d(a):
        v = x.get(a) or ['yok', '']
        return [str(v[0]), str(v[1])[:200]]
    return {'n': x.get('siparisNo') or '', 'ad': x.get('isim') or '', 't': x.get('tarih') or '', 'tp': x.get('toplam') or '',
            'f': x.get('faturaNo') or '', 'ks': x.get('kesim') or '', 'kr': 1 if x.get('kurumsal') else 0,
            'fv': 1 if x.get('faturaVar') else 0, 'kt': 1 if x.get('kontrol') else 0, 'dia': x.get('dia') or '',
            'pdf': x.get('pdf') or '', 'tu': d('tutar'), 'ep': d('eposta'), 'no': d('not'), 'g': x.get('genel') or 'yok',
            'nd': str(x.get('neden') or '')[:200],
            'kd': 1 if x.get('kd') else 0,   # 04.12.2026: kayıttan hemen sonra DİA'da doğrulandı (karsilastir.kesimde_dogrulandi)
            # 04.12.2026 e-arşiv PDF'i (karsilastir._earsiv): pk ok|uyari|hata|alinamadi, pko özet, pkd kontroller (yalnız
            # sorunlularda; site büyümesin), pkz zaman, pks gonderilecek|giden, pki geçici kutudaki PDF'in kimliği
            'pk': x.get('pk') or '', 'pko': str(x.get('pko') or '')[:300], 'pkz': x.get('pkz') or '', 'pks': x.get('pkSekme') or '',
            'pki': x.get('pkId') or '',
            'pkd': [[str(a), str(d_), str(m)[:160]] for a, d_, m in (x.get('pkd') or [])][:12] if x.get('pk') in ('uyari', 'hata') else []}


def _k_yayinla(**degisen):
    """Sitedeki "Karşılaştır" sekmesinin verisi (bilgisayar başına tek satır). İnternet yoksa sessizce geçer; Appwrite yazmayı
    REDDEDERSE (HTTP 4xx) olay akışına hata yazılır (aynı hata bir kez). 04.12.2026: 'tur' sütunu 10 harfti, "karsilastirma"
    sığmıyordu; sekme hiç dolmadı ve hata hiçbir yerde görünmedi."""
    v = dict(K['veri'] or {'v': 1, 'durum': 'bos', 'satirlar': [], 'ozet': {}})
    v.update(degisen)
    v.update(pc=ortak.BILGISAYAR, zaman=_iso(), dia=K['dia'])
    K['veri'] = v
    try:
        _yaz('karsilastirma', v)
        K['yazHata'] = ''
    except Exception as e:
        m = str(e)
        if m.startswith('HTTP 4') and m[:80] != K.get('yazHata'):
            K['yazHata'] = m[:80]
            try:
                olay('⚠️ Karşılaştırma sonucu siteye yazılamadı (%s). Karşılaştır sekmesi güncellenmiyor.' % m[:200], 'hata', None, 'kars')
            except Exception:
                pass


def _k_liste_kur(pz, bas, bit, cek):
    """cek: True her zaman çeker; None yalnız elde liste yoksa ya da başka aralıksa (DİA'dan okuduktan sonra siparişler
    yeniden çekilmez; okuma uzun sürse de). Dönüş: (satırlar, özet)"""
    import karsilastir as kr
    k_siparisler(pz, bas, bit, cek)
    return kr.liste(list((K['sip'] or {}).values()), KARS_PAZAR[pz])


def k_siparisler(pz, bas, bit, cek=None):
    """Karşılaştır sekmesinin siparişleri {sipariş no: sipariş} (elde bu aralığınki yoksa ya da cek ise pazaryerinden çekilir).
    uygulama.karsilastir_pdf_isi de kullanır."""
    if pz not in KARS_PAZAR:
        raise ortak.Hata('pazaryeri tanınmadı')
    if cek or K['sip'] is None or K['aralik'] != (pz, bas, bit):
        sip = ortak.trendyol_cek(bas, bit, pz) or []
        K['sip'] = {o.get('siparisNo'): o for o in sip if isinstance(o, dict) and o.get('siparisNo')}
        K['sip_zaman'], K['aralik'] = time.time(), (pz, bas, bit)
    return K['sip'] or {}


def _k_liste_yayinla(durum, satirlar, ozet, **ek):
    _k_yayinla(durum=durum, kontrol=_iso(), satirlar=[_k_satir(x) for x in satirlar[:KARS_EN_COK_SATIR]], ozet=ozet,
               kesik=max(0, len(satirlar) - KARS_EN_COK_SATIR), **ek)


def _k_ozet_metni(ozet):
    sorun = (ozet.get('hata') or 0) + (ozet.get('uyari') or 0)
    return '%d fatura · %s%s%s%s' % (ozet.get('toplam') or 0, ('%d sorunlu' % sorun) if sorun else 'sorun yok',
                                     (" · %d tanesi kesimde DİA'da doğrulanmış" % ozet['kesimdeDogrulanan']) if ozet.get('kesimdeDogrulanan') else '',
                                     (" · %d tanesi DİA'dan okunmadı" % ozet['diaOkunmamis']) if ozet.get('diaOkunmamis') else '',
                                     (" · %d e-arşivin PDF'i kontrol edildi" % ozet['pdfKontrol']) if ozet.get('pdfKontrol') else '')


def _kars_is(pz, bas, bit, istek):
    pz_ad = KARS_PAZAR[pz]
    try:
        bos_ = {'satirlar': [], 'ozet': {}} if (K['veri'] or {}).get('pazar') != pz else {}
        _k_yayinla(durum='hazirlaniyor', mesaj='', istek=istek, pazar=pz, bas=bas, bit=bit, **bos_)
        olay('🧾 %s · %s – %s faturaları siparişlerle karşılaştırılıyor…' % (pz_ad, bas, bit), 'bilgi', istek, 'kars')
        satirlar, ozet = _k_liste_kur(pz, bas, bit, True)
        if not K['sip']:
            mesaj = "%s'da %s – %s arasında verilen sipariş bulunamadı (tarihler sipariş tarihidir). Daha geniş bir aralık seçin." % (pz_ad, bas, bit)
        elif not satirlar:
            mesaj = "%s'da bu aralıktaki siparişlerin hiçbiri bu uygulamayla kesilmemiş." % pz_ad
        else:
            mesaj = ''
        _k_liste_yayinla('hazir', satirlar, ozet, mesaj=mesaj)
        sorun = (ozet.get('hata') or 0) + (ozet.get('uyari') or 0)
        olay('🧾 Karşılaştırıldı: %s · %s' % (pz_ad, _k_ozet_metni(ozet)), 'uyari' if sorun else 'iyi', istek, 'kars')
    except Exception as e:
        _k_yayinla(durum='hata', mesaj="Karşılaştırılamadı: %s" % _hata_metni(e), kontrol=_iso(), satirlar=[], ozet={})
        olay('❌ Faturalar karşılaştırılamadı: %s' % _hata_metni(e), 'hata', istek, 'kars')
    finally:
        K['is'] = ''


def _komut_karsilastir(v, istek):
    pz = str(v.get('pazar') or '')
    if pz not in KARS_PAZAR:
        return olay('Karşılaştırılmadı: pazaryeri tanınmadı', 'hata', istek, 'kars')
    bas, bit, h = _aralik(v)
    if h:
        return olay('Karşılaştırılmadı: %s' % h, 'hata', istek, 'kars')
    with K['kilit']:
        if K['is']:
            return olay('Karşılaştırılmadı: şu an %s sürüyor; bitince yeniden deneyin' % K_IS_ADI.get(K['is'], 'başka bir iş'),
                        'hata', istek, 'kars')
        K['is'] = 'liste'
    threading.Thread(target=_kars_is, args=(pz, bas, bit, istek), daemon=True).start()


def _komut_karsilastir_dia(v, istek):
    import karsilastir as kr
    pz = str(v.get('pazar') or '')
    if pz not in KARS_PAZAR:
        return olay("⛔ DİA'dan okunmadı: pazaryeri tanınmadı", 'hata', istek, 'kars')
    bas, bit, h = _aralik(v)
    if h:
        return olay("⛔ DİA'dan okunmadı: %s" % h, 'hata', istek, 'kars')
    ham = v.get('nolar') if isinstance(v.get('nolar'), list) else []
    nolar = []
    for x in ham:
        x = str(x).strip()
        if re.match(r'^(HB-|N11-|PZ-|KT-)?\d{5,20}$', x) and x not in nolar:
            nolar.append(x)
    if not nolar or len(nolar) != len(ham):
        return olay("⛔ DİA'dan okunmadı: fatura seçimi anlaşılamadı; sayfayı yenileyip yeniden deneyin", 'hata', istek, 'kars')
    if len(nolar) > kr.EN_COK_DIA:
        return olay("⛔ DİA'dan okunmadı: bir seferde en çok %d fatura" % kr.EN_COK_DIA, 'hata', istek, 'kars')
    ms = API['mesgul']()
    if ms in MESGUL_DIA:
        return olay("⛔ DİA'dan okunmadı: şu an %s sürüyor; bitince yeniden deneyin" % MESGUL_DIA[ms], 'hata', istek, 'kars')
    with K['kilit']:
        if K['is']:
            return olay("⛔ DİA'dan okunmadı: şu an %s sürüyor; bitince yeniden deneyin" % K_IS_ADI.get(K['is'], 'başka bir iş'),
                        'hata', istek, 'kars')
        K['is'] = 'dia'
    kim = str(v.get('kim') or '').strip()[:60]
    K['dia'] = {'toplam': len(nolar), 'sira': 0, 'suan': '', 'nolar': nolar, 'sonuc': {}, 'kim': kim, 'istek': istek,
                'baslangic': _iso(), 'bitis': '', 'ozet': ''}
    _k_yayinla(durum='dia', istek=istek)
    olay("🔎 %d faturanın tutarı, açıklaması ve e-postası DİA'dan okunacak…%s" % (len(nolar), (' (%s)' % kim) if kim else ''), 'bilgi', istek, 'kars')
    API['kuyruga']({'cmd': 'karsilastirDia', 'nolar': nolar, 'pazar': pz, 'bas': bas, 'bit': bit, 'kim': kim, 'uzak': True,
                    'kaynak': 'site', 'istek': istek})


def kars_dia_ilerle(n, x, asama=''):
    """uygulama.karsilastir_dia_isi her sipariş başlarken (x None) ve bitince (karsilastir.dia_oku kaydı) çağırır.
    asama: 'eposta' e-arşivlerin e-postası (1. geçiş; sıra yalnız e-arşivler arasında), '' tutar ve açıklama (2. geçiş)."""
    p = K['dia']
    if not p:
        return
    if x is None:
        if asama == 'eposta':
            ep = p.setdefault('epNolar', [])
            if n not in ep:
                ep.append(n)
            p.update(suan=n, asama='eposta', sira=len(ep))
        else:
            p.update(suan=n, asama='', sira=(p['nolar'].index(n) + 1) if n in p['nolar'] else p.get('sira', 0))
    else:
        p['sonuc'][n] = {'d': 'hata' if x.get('hata') else 'tamam', 'm': str(x.get('hata') or '')[:200]}
    _k_yayinla()


def kars_dia_bitti(m, sonuc, hata=''):
    """uygulama.karsilastir_dia_isi bitince (ya da başlamadan vazgeçince) çağırır: liste DİA'dan okunanlarla yeniden kurulur,
    sonuç olay akışına ve telefona."""
    istek, pz, bas, bit = m.get('istek'), m.get('pazar'), m.get('bas'), m.get('bit')
    m['_bildirildi'] = True
    try:
        okunan = [n for n, x in sonuc.items() if not x.get('hata')]
        okunamayan = [(n, x.get('hata')) for n, x in sonuc.items() if x.get('hata')]
        if K['dia'] is not None:
            for n, x in sonuc.items():
                K['dia']['sonuc'][n] = {'d': 'hata' if x.get('hata') else 'tamam', 'm': str(x.get('hata') or '')[:200]}
            oz = '%d okundu%s' % (len(okunan), ', %d okunamadı' % len(okunamayan) if okunamayan else '') if sonuc else (hata or 'başlamadı')
            K['dia'].update(suan='', bitis=_iso(), ozet=oz[:300])
        if not sonuc:
            olay('⛔ ' + (hata or "DİA'dan okunmadı"), 'hata', istek, 'kars')
            _k_yayinla(durum='hazir' if (K['veri'] or {}).get('satirlar') else 'bos')
            return
        satirlar, ozet = _k_liste_kur(pz, bas, bit, None) if pz in KARS_PAZAR and bas and bit else ([], {})
        _k_liste_yayinla('hazir', satirlar, ozet, **({'pazar': pz, 'bas': bas, 'bit': bit} if pz in KARS_PAZAR and bas and bit else {}))
        n_ = set(sonuc)
        sorunlu = [x for x in satirlar if x.get('siparisNo') in n_ and x.get('genel') in ('hata', 'uyari')]
        bildirim = "🏁 Karşılaştırma (DİA'dan): %d fatura okundu%s · %s" % (
            len(okunan), ', %d okunamadı' % len(okunamayan) if okunamayan else '',
            ('%d sorunlu' % len(sorunlu)) if sorunlu else 'okunanlarda sorun yok')
        ayrinti = ['%s · %s: %s' % (x.get('faturaNo') or '-', str(x.get('isim') or '')[:30], '; '.join(
            x[a][1] for a in ('tutar', 'eposta', 'not') if x[a][0] in ('hata', 'uyari'))[:200]) for x in sorunlu[:8]]
        ayrinti += ['%s: okunamadı — %s' % (n, str(h_)[:160]) for n, h_ in okunamayan[:5]] + ([hata] if hata else [])
        olay(bildirim + ('\n' + '\n'.join(ayrinti) if ayrinti else ''), 'uyari' if sorunlu or okunamayan or hata else 'iyi', istek, 'kars')
        D['tg_atla'] = bildirim   # telefona da gitsin; sitenin olay akışına ikinci kez yazılmasın
        try:
            ortak.telegram(bildirim + ('\n' + '\n'.join(ayrinti) if ayrinti else ''))
        finally:
            D['tg_atla'] = None
    except Exception as e:
        olay("❌ DİA'dan okundu ama liste yenilenemedi: %s. \"Karşılaştır\"a yeniden basın." % _hata_metni(e), 'hata', istek, 'kars')
        _k_yayinla(durum='hazir' if (K['veri'] or {}).get('satirlar') else 'hata')
    finally:
        K['is'] = ''


# ---------- e-arşiv PDF'lerini DİA'dan alıp siparişle karşılaştırma (04.12.2026, kullanıcı: "dia dan bütün faturaları toplu
# pdf olarak e arşiv giden kutusundan otomatik olarak alalım entegratöre göndermeden ... karşılaştırsın") ----------
# Sitedeki "PDF'ten kontrol et" düğmesi. Uygulamanın iş sırasına girer (uygulama.karsilastir_pdf_isi; kesimle aynı anda DİA'ya
# dokunmaz). DİA'da E-Arşiv Giden Kutusu'nda yalnız süzgece yazılır, satır işaretlenir, Diğer → PDF Kaydet; ENTEGRATÖRE
# GÖNDERİLMEZ, hiçbir fatura değişmez (earsiv_pdf). İlerleme "DİA'dan oku" ile aynı yerde (K['dia'], tur 'pdf').
DOGRULA_GUN = 30


def _komut_earsiv_dogrula(v, istek):
    """05.12.2026 (kullanıcı: "kullanımı kolay ve hızlı olsun"): sitede tek düğme "E-arşivleri doğrula". Pazaryeri ve tarih
    seçilmez: son DOGRULA_GUN günde kesilen bütün e-arşivler (üç pazaryeri). Klasörde PDF'i olanlar DİA'ya gidilmeden, olmayanlar
    DİA'dan toplu alınıp karşılaştırılır (uygulama.karsilastir_pdf_isi, m['dogrula'])."""
    try:
        gun = min(max(int(v.get('gun') or DOGRULA_GUN), 1), 90)
    except (TypeError, ValueError):
        gun = DOGRULA_GUN
    ms = API['mesgul']()
    if ms in MESGUL_DIA:
        return olay("⛔ Doğrulanmadı: şu an %s sürüyor; bitince yeniden deneyin" % MESGUL_DIA[ms], 'hata', istek, 'kars')
    with K['kilit']:
        if K['is']:
            return olay("⛔ Doğrulanmadı: şu an %s sürüyor; bitince yeniden deneyin" % K_IS_ADI.get(K['is'], 'başka bir iş'), 'hata', istek, 'kars')
        K['is'] = 'pdf'
    kim = str(v.get('kim') or '').strip()[:60]
    K['dia'] = {'tur': 'pdf', 'dogrula': True, 'toplam': 0, 'sira': 0, 'suan': 'hazırlanıyor', 'nolar': [], 'sonuc': {}, 'kim': kim,
                'istek': istek, 'baslangic': _iso(), 'bitis': '', 'ozet': '', 'baslayan': [], 'yontem': 'toplu'}
    yontem = 'tek' if str(v.get('yontem') or '') == 'tek' else 'toplu'   # 05.12.2026: sitede Toplu / Tek tek seçimi
    K['dia']['yontem'] = yontem
    _k_yayinla(durum='dia', istek=istek)
    pz = str(v.get('pazar') or '')   # 05.12.2026 (kullanıcı: "pazaryeri seçebilelim"): '' = hepsi; ty / hb / n11
    pz = pz if pz in KARS_PAZAR else ''
    # 05.12.2026: "Nereye bakılsın" (gonderilecek / giden / '' ikisi) ve müşteri (bireysel / kurumsal / '' hepsi)
    sekme = str(v.get('sekme') or '') if str(v.get('sekme') or '') in ('gonderilecek', 'giden') else ''
    musteri = str(v.get('musteri') or '') if str(v.get('musteri') or '') in ('bireysel', 'kurumsal') else ''
    yenile = bool(v.get('yenile')) and sekme == 'gonderilecek'   # 05.12.2026: Gönderilecek'tekiler DİA'dan yeniden
    ek = ', '.join(x for x in [KARS_PAZAR.get(pz, ''), {'gonderilecek': 'yalnız Gönderilecek Faturalar', 'giden': 'yalnız Giden Kutusu'}.get(sekme, ''), musteri] if x)
    if yenile:
        olay("🔎 Gönderilecek Faturalar'daki e-arşivlerin PDF'i DİA'dan YENİDEN toplu alınıp doğrulanıyor%s (entegratöre gönderilmez)…%s" % (
            (' (%s)' % ek) if ek else '', (' (%s)' % kim) if kim else ''), 'bilgi', istek, 'kars')
    else:
        olay("🔎 Son %d günde kesilen e-arşivler doğrulanıyor%s (PDF'i olanlar klasörden, olmayanlar DİA'dan %s; entegratöre "
             "gönderilmez)…%s" % (gun, (' (%s)' % ek) if ek else '', 'toplu' if yontem == 'toplu' else 'tek tek',
                                  (' (%s)' % kim) if kim else ''), 'bilgi', istek, 'kars')
    API['kuyruga']({'cmd': 'karsilastirPdf', 'dogrula': True, 'tumu': True, 'gun': gun, 'nolar': [], 'kim': kim, 'uzak': True,
                    'kaynak': 'site', 'istek': istek, 'yontem': yontem, 'pazar': pz, 'sekme': sekme, 'musteri': musteri,
                    'yenile': yenile})


def k_dia_suan(metin, toplam=None, nolar=None):
    """Doğrulamada sitedeki ilerleme yazısı (siparişler alınırken vb.)"""
    p = K['dia']
    if not isinstance(p, dict):
        return
    p['suan'] = str(metin)[:120]
    if toplam is not None:
        p['toplam'] = toplam
    if nolar is not None:
        p['nolar'] = nolar
    _k_yayinla()


def dogrula_bitti(m, yeni, hata='', nolar=None, uyari=''):
    """uygulama.karsilastir_pdf_isi (m['dogrula']) bitince çağırır: sade özet sitedeki K['veri']['dogrula']'ya yazılır."""
    import earsiv_pdf as ep
    istek = m.get('istek')
    m['_bildirildi'] = True
    try:
        nolar = nolar or []
        oz = ep.dogrula_ozeti(nolar, ortak.kesilenler()) if nolar else {'toplam': 0, 'sorunsuz': 0, 'sorunlu': [], 'alinamadi': [], 'bakilmadi': 0}
        oz.update(zaman=_iso(), gun=m.get('gun') or DOGRULA_GUN, hata=str(hata or '')[:300], uyari=str(uyari or '')[:300],
                  pazar=m.get('pazar') if m.get('pazar') in KARS_PAZAR else '', sekme=m.get('sekme') or '', musteri=m.get('musteri') or '',
                  yenile=bool(m.get('yenile')))
        ns, na = len(oz['sorunlu']), len(oz['alinamadi'])
        if not nolar:
            cumle = hata or 'Son %s günde bu uygulamayla kesilmiş e-arşiv yok' % oz['gun']
        else:
            cumle = '%d e-arşiv: %d sorunsuz%s%s%s' % (oz['toplam'], oz['sorunsuz'], ', %d tanesine bakılmalı' % ns if ns else '',
                                                     ', %d PDF alınamadı' % na if na else '', ', %d bakılamadı' % oz['bakilmadi'] if oz['bakilmadi'] else '')
        if K['dia'] is not None:
            K['dia'].update(suan='', bitis=_iso(), ozet=cumle[:300])
        _k_yayinla(durum='hazir' if (K['veri'] or {}).get('satirlar') else 'bos', dogrula=oz)
        # 23.12.2026 (kullanıcı: "pdfler alındıktan sonra otomatik listeyi yenilesin"): alttaki Karşılaştır listesi de yeni PDF
        # sonuçlarıyla yeniden kurulur (önceden yalnız üstteki özet değişiyordu, liste eski kalıyordu)
        v_ = K['veri'] or {}
        if nolar and v_.get('satirlar') and v_.get('pazar') in KARS_PAZAR and v_.get('bas') and v_.get('bit'):
            try:
                st_, oz_ = _k_liste_kur(v_['pazar'], v_['bas'], v_['bit'], None)
                _k_liste_yayinla('hazir', st_, oz_, pazar=v_['pazar'], bas=v_['bas'], bit=v_['bit'])
            except Exception as e_:
                olay('⚠️ Doğrulandı ama alttaki liste yenilenemedi: %s. "Karşılaştır"a basın.' % _hata_metni(e_), 'uyari', istek, 'kars')
        bildirim = '🔎 E-ARŞİV DOĞRULAMA: ' + cumle + ''.join('\n   – %s %s: %s' % (x['f'], x['ad'], x['oz'][:140]) for x in oz['sorunlu'][:10]) + \
            ('\n' + hata if hata and nolar else '')
        olay(bildirim, 'uyari' if ns or na or hata else 'iyi', istek, 'kars')
        D['tg_atla'] = bildirim.strip()
        try:
            ortak.telegram(bildirim)
        finally:
            D['tg_atla'] = None
    except Exception as e:
        olay("❌ Doğrulama sonucu yazılamadı: %s" % _hata_metni(e), 'hata', istek, 'kars')
        _k_yayinla(durum='hazir' if (K['veri'] or {}).get('satirlar') else 'bos')
    finally:
        K['is'] = ''


def _komut_karsilastir_pdf(v, istek):
    import earsiv_pdf as ep
    if v.get('dogrula'):
        return _komut_earsiv_dogrula(v, istek)
    pz = str(v.get('pazar') or '')
    if pz not in KARS_PAZAR:
        return olay("⛔ PDF'ler alınmadı: pazaryeri tanınmadı", 'hata', istek, 'kars')
    bas, bit, h = _aralik(v)
    if h:
        return olay("⛔ PDF'ler alınmadı: %s" % h, 'hata', istek, 'kars')
    ham = v.get('nolar') if isinstance(v.get('nolar'), list) else []
    nolar = []
    for x in ham:
        x = str(x).strip()
        if re.match(r'^(HB-|N11-|PZ-|KT-)?\d{5,20}$', x) and x not in nolar:
            nolar.append(x)
    if not nolar or len(nolar) != len(ham):
        return olay("⛔ PDF'ler alınmadı: fatura seçimi anlaşılamadı; sayfayı yenileyip yeniden deneyin", 'hata', istek, 'kars')
    tumu = bool(v.get('tumu'))   # 05.12.2026: "E-arşivin tümünü karşılaştır" (klasördeki PDF'ler yeniden alınmaz)
    sinir = ep.TUMU_EN_COK if tumu else ep.EN_COK
    if len(nolar) > sinir:
        return olay("⛔ PDF'ler alınmadı: bir seferde en çok %d fatura" % sinir, 'hata', istek, 'kars')
    ms = API['mesgul']()
    if ms in MESGUL_DIA:
        return olay("⛔ PDF'ler alınmadı: şu an %s sürüyor; bitince yeniden deneyin" % MESGUL_DIA[ms], 'hata', istek, 'kars')
    with K['kilit']:
        if K['is']:
            return olay("⛔ PDF'ler alınmadı: şu an %s sürüyor; bitince yeniden deneyin" % K_IS_ADI.get(K['is'], 'başka bir iş'),
                        'hata', istek, 'kars')
        K['is'] = 'pdf'
    kim = str(v.get('kim') or '').strip()[:60]
    tekrar = bool(v.get('tekrar')) and len(nolar) <= 20   # 23.12.2026 "Tekrar kontrol et": PDF DİA'dan yeniden alınır
    yontem = 'tek' if tekrar or str(v.get('yontem') or '') == 'tek' else 'toplu'
    K['dia'] = {'tur': 'pdf', 'toplam': len(nolar), 'sira': 0, 'suan': '', 'nolar': nolar, 'sonuc': {}, 'kim': kim, 'istek': istek,
                'baslangic': _iso(), 'bitis': '', 'ozet': '', 'baslayan': [], 'yontem': yontem}
    _k_yayinla(durum='dia', istek=istek)
    if tekrar:
        olay("🔁 %s yeniden kontrol ediliyor: PDF DİA'dan yeniden alınıp siparişle karşılaştırılacak (entegratöre gönderilmez)…%s" % (
            ', '.join(nolar), (' (%s)' % kim) if kim else ''), 'bilgi', istek, 'kars')
    elif tumu:
        olay("📄 %d e-arşivin tümü kesim kaydıyla ve siparişle karşılaştırılacak: PDF'i daha önce alınanlar yeniden alınmaz, "
             "yalnız eksikler DİA'dan toplu alınır (entegratöre gönderilmez)…%s" % (len(nolar), (' (%s)' % kim) if kim else ''),
             'bilgi', istek, 'kars')
    else:
        olay("📄 %d e-arşivin PDF'i DİA'nın E-Arşiv Giden Kutusu'ndan %s alınıp siparişle karşılaştırılacak (entegratöre "
             "gönderilmez)…%s" % (len(nolar), 'TOPLU (tek PDF)' if yontem == 'toplu' else 'TEK TEK', (' (%s)' % kim) if kim else ''),
             'bilgi', istek, 'kars')
    API['kuyruga']({'cmd': 'karsilastirPdf', 'nolar': nolar, 'pazar': pz, 'bas': bas, 'bit': bit, 'kim': kim, 'uzak': True,
                    'kaynak': 'site', 'istek': istek, 'yontem': yontem, 'tumu': tumu and not tekrar, 'tekrar': tekrar})


def _komut_karsilastir_pdf_getir(v, istek):
    """Sitede "PDF'i siteye getir": alınmış bir e-arşiv PDF'i geçici tabloya konur (24 saat), satıra kimliği yazılır. DİA'ya
    dokunmaz (dosya Masaüstü'nden ya da Drive'dan okunur); iş sırasına girmez."""
    no = str(v.get('no') or '').strip()
    if not re.match(r'^(HB-|N11-|PZ-|KT-)?\d{5,20}$', no):
        return olay("⛔ PDF siteye konmadı: sipariş anlaşılamadı", 'hata', istek, 'kars')

    def is_():
        import earsiv_pdf as ep
        try:
            h = ep.siteye_koy([no]).get(no)
            if h:
                return olay("⛔ PDF siteye konmadı (%s): %s" % (no, h), 'hata', istek, 'kars')
            fno = str((ep.kayitlari().get(no) or {}).get('faturaNo') or '')
            for x in (K['veri'] or {}).get('satirlar') or []:
                if x.get('n') == no:
                    x['pki'] = fno
            _k_yayinla()
            olay("📄 %s PDF'i sitede açılabilir (%s; 24 saat sonra siteden silinir)" % (fno, no), 'iyi', istek, 'kars')
        except Exception as e:
            olay("❌ PDF siteye konamadı (%s): %s" % (no, _hata_metni(e)), 'hata', istek, 'kars')
    threading.Thread(target=is_, daemon=True).start()


def kars_pdf_ilerle(n, x):
    """earsiv_pdf.kontrol_et her fatura başlarken (x None) ve PDF'i alınınca/alınamayınca (pdf_al sonucu) çağırır."""
    p = K['dia']
    if not p or p.get('tur') != 'pdf':
        return
    if x is None:
        b = p.setdefault('baslayan', [])
        if n not in b:
            b.append(n)
        p.update(suan=n, sira=len(b))
    else:
        p['sonuc'][n] = {'d': 'tamam' if x.get('ok') else 'hata', 'm': str(x.get('neden') or '')[:200]}
        if x.get('g'):   # 23.12.2026: PDF alınır alınmaz yapılan karşılaştırmanın sonucu (sitede canlı)
            p['sonuc'][n].update(g=str(x['g']), o=str(x.get('oz') or '')[:240])
    _k_yayinla()


def kars_pdf_bitti(m, yeni, hata=''):
    """uygulama.karsilastir_pdf_isi bitince (ya da başlamadan vazgeçince) çağırır. yeni: earsiv_pdf.kontrol_et sonucu."""
    import earsiv_pdf as ep
    istek, pz, bas, bit = m.get('istek'), m.get('pazar'), m.get('bas'), m.get('bit')
    m['_bildirildi'] = True
    try:
        yeni = yeni or {}
        alinamayan = [n for n, x in yeni.items() if x.get('hata')]
        if K['dia'] is not None:
            for n, x in yeni.items():
                K['dia']['sonuc'][n] = {'d': 'hata' if x.get('hata') else 'tamam', 'm': str(x.get('hata') or '')[:200]}
            oz = ("%d PDF alındı%s" % (len(yeni) - len(alinamayan), ', %d alınamadı' % len(alinamayan) if alinamayan else '')) if yeni else (hata or 'başlamadı')
            K['dia'].update(suan='', bitis=_iso(), ozet=oz[:300])
        if not yeni:
            olay('⛔ ' + (hata or "E-arşiv PDF'leri alınmadı"), 'hata', istek, 'kars')
            _k_yayinla(durum='hazir' if (K['veri'] or {}).get('satirlar') else 'bos')
            return
        satirlar, ozet = _k_liste_kur(pz, bas, bit, None) if pz in KARS_PAZAR and bas and bit else ([], {})
        # 23.12.2026 "Tekrar kontrol et": üstteki "E-arşivleri doğrula" sonucunda bu faturalar yeni sonuca göre güncellenir
        dg_ = (K['veri'] or {}).get('dogrula')
        if m.get('tekrar') and isinstance(dg_, dict):
            try:
                kes_ = ortak.kesilenler()
                for n_ in yeni:
                    eski_ = [x for x in (dg_.get('sorunlu') or []) + (dg_.get('alinamadi') or []) if x.get('n') == n_]
                    dg_['sorunlu'] = [x for x in dg_.get('sorunlu') or [] if x.get('n') != n_]
                    dg_['alinamadi'] = [x for x in dg_.get('alinamadi') or [] if x.get('n') != n_]
                    yo_ = ep.dogrula_ozeti([n_], kes_)
                    dg_['sorunlu'] += yo_['sorunlu']
                    dg_['alinamadi'] += yo_['alinamadi']
                    simdi_sorun = bool(yo_['sorunlu'] or yo_['alinamadi'])
                    if eski_ and not simdi_sorun:
                        dg_['sorunsuz'] = (dg_.get('sorunsuz') or 0) + 1
                    elif not eski_ and simdi_sorun and dg_.get('sorunsuz'):
                        dg_['sorunsuz'] -= 1
            except Exception:
                pass
        _k_liste_yayinla('hazir', satirlar, ozet, **({'pazar': pz, 'bas': bas, 'bit': bit} if pz in KARS_PAZAR and bas and bit else {}))
        oz_ = ep.ozet_metni(yeni)
        if hata:   # 05.12.2026: iş yarıda kaldıysa (iptal vb.) "Entegratöre Gönder'e basabilirsiniz" denmez
            oz_ = '\n'.join(l for l in oz_.split('\n') if 'Entegratöre Gönder' not in l)
        bildirim = '📄 ' + oz_ + ('\n' + hata if hata else '')
        sorunlu = alinamayan or any((x.get('sonuc') or {}).get('genel') in ('hata', 'uyari') for x in yeni.values())
        olay(bildirim, 'uyari' if sorunlu or hata else 'iyi', istek, 'kars')
        D['tg_atla'] = bildirim.strip()   # telefona da gitsin; sitenin olay akışına ikinci kez yazılmasın
        try:
            ortak.telegram(bildirim)
        finally:
            D['tg_atla'] = None
    except Exception as e:
        olay("❌ PDF'ler alındı ama liste yenilenemedi: %s. \"Karşılaştır\"a yeniden basın." % _hata_metni(e), 'hata', istek, 'kars')
        _k_yayinla(durum='hazir' if (K['veri'] or {}).get('satirlar') else 'hata')
    finally:
        K['is'] = ''


# ---------- DİA'ya giriş (03.12.2026) ----------
# Kullanıcı: "siteden diayı açmak istiyorum oradan da dianın şifresini girmesini istiyorum". Şifre yetkiliden alınıyor,
# 3 saatte bir değişiyor: saklanmaz. İstek satırı (içinde şifre var) işlenir işlenmez silinir (_yokla); uygulama kapalıyken
# gönderilip hiç işlenmeyecek olanlar açılışta silinir (_eski_sifreleri_sil). Şifre olay akışına, günlüğe yazılmaz.
def _komut_dia_ac(v, istek):
    import dia_giris
    sifre = str(v.pop('sifre', '') or '').strip()
    if not dia_giris.sifre_gecerli(sifre):
        return olay("⛔ DİA'ya giriş yapılmadı: şifre anlaşılamadı (boş ya da çok uzun)", 'hata', istek)
    ms = API['mesgul']()
    if ms in MESGUL_DIA:
        return olay("⛔ DİA'ya giriş yapılmadı: şu an %s sürüyor; bitince yeniden deneyin" % MESGUL_DIA[ms], 'hata', istek)
    kim = str(v.get('kim') or '').strip()[:60]
    olay("🔐 DİA'ya giriş isteği alındı%s: DİA açılıp şifre giriliyor…" % ((' (%s)' % kim) if kim else ''), 'bilgi', istek)
    API['kuyruga']({'cmd': 'diaAc', 'sifre': sifre, 'kim': kim, 'uzak': True, 'kaynak': 'site', 'istek': istek})


def _eski_sifreleri_sil():
    """Açılışta bir kez: uygulama kapalıyken gönderilmiş, artık işlenmeyecek "DİA'ya giriş" istekleri (içinde şifre var)
    Appwrite'ta kalmasın."""
    q = [{'method': 'lessThan', 'attribute': '$createdAt', 'values': [D['son']]},
         {'method': 'orderDesc', 'attribute': '$createdAt'}, {'method': 'limit', 'values': [100]}]
    yol = _tablo('komutlar') + '?' + urllib.parse.urlencode([('queries[]', json.dumps(x)) for x in q] + [('total', 'false')])
    for r in _istek('GET', yol).get('rows', []):
        if str((r.get('data', r)).get('komut') or '') == 'diaAc':
            try:
                _istek('DELETE', _tablo('komutlar') + '/' + r['$id'])
            except Exception:
                pass


KOMUT = {'cek': _komut_cek, 'ekle': _komut_ekle, 'filtre': _komut_filtre, 'kes': _komut_kes, 'durdur': _komut_durdur,
         'yukleListe': _komut_yukle_liste, 'yukle': _komut_yukle, 'pdfAl': _komut_pdf_al,
         'kontrolDogrula': _komut_kontrol_dogrula, 'karsilastir': _komut_karsilastir, 'karsilastirDia': _komut_karsilastir_dia,
         'karsilastirPdf': _komut_karsilastir_pdf, 'karsilastirPdfGetir': _komut_karsilastir_pdf_getir, 'diaAc': _komut_dia_ac}


def _isle(r):
    v = r.get('data', r)
    k = str(v.get('komut') or '')
    try:
        veri = json.loads(v.get('veri') or '{}')
    except ValueError:
        veri = {}
    istek = str(veri.get('istek') or r.get('$id') or '')[:40]
    if k == 'merhaba':
        D['merhaba'] = time.time()
        durum_kirli()
        if not D['liste_ozet']:
            liste_kirli()
        return
    yaratildi = _coz(r.get('$createdAt'))
    yas = (_simdi() + dt.timedelta(seconds=D['kayma']) - yaratildi).total_seconds() if yaratildi else 9e9
    if yas > YAS_SINIRI.get(k, YAS_VARSAYILAN):
        return olay('Eski istek yok sayıldı (%s, %d sn önce gönderilmiş; uygulama o sırada kapalıydı ya da internet yoktu)' % (
            k or '?', int(yas)), 'uyari', istek)
    D['merhaba'] = time.time()
    f = KOMUT.get(k)
    if not f:
        return olay('Tanınmayan istek: %s' % k, 'hata', istek)
    f(veri, istek)


def _yokla():
    if D.get('kapandi'):
        return   # pencere kapandı: yeni istek alınmaz
    q = [{'method': 'greaterThanEqual', 'attribute': '$createdAt', 'values': [D['son']]},
         {'method': 'orderAsc', 'attribute': '$createdAt'}, {'method': 'limit', 'values': [25]}]
    yol = _tablo('komutlar') + '?' + urllib.parse.urlencode([('queries[]', json.dumps(x)) for x in q] + [('total', 'false')])
    for r in _istek('GET', yol).get('rows', []):
        rid = r.get('$id')
        if rid in D['islenen']:
            continue
        v = r.get('data', r)
        hedef = str(v.get('bilgisayar') or '')
        if hedef and hedef != ortak.BILGISAYAR:
            # başka bilgisayarın komutu: o işler; 10 dakikadır duruyorsa (o bilgisayar kapalı) temizlenir
            y = _coz(r.get('$createdAt'))
            if y and (_simdi() - y).total_seconds() > 600:
                try:
                    _istek('DELETE', _tablo('komutlar') + '/' + rid)
                except Exception:
                    pass
            continue
        D['islenen'] = (D['islenen'] + [rid])[-200:]
        if str(r.get('$createdAt') or '') > D['son']:
            D['son'] = str(r['$createdAt'])
        try:
            _isle(r)
        except Exception as e:
            olay('İstek işlenemedi: %s' % e, 'hata')
        try:
            _istek('DELETE', _tablo('komutlar') + '/' + rid)
        except Exception:
            pass


def _yoklayici():
    try:
        _eski_sifreleri_sil()
    except Exception:
        pass
    while True:
        try:
            _yokla()
            ara = YOKLAMA_AKTIF if _aktif() else YOKLAMA_BOS
        except Exception as e:
            ara = 300 if 'HTTP 404' in str(e) else 30   # tablo yok (kurulmadı) ya da internet yok
        # 04.12.2026: sitedeki geçici e-arşiv PDF kopyaları 24 saatte silinir (saatte bir bakılır; uygulama kapalıyken
        # dolanlar açılışta silinir)
        if time.time() - D.get('pdfTemizlik', 0.0) > 3600:
            D['pdfTemizlik'] = time.time()
            try:
                import earsiv_pdf
                earsiv_pdf.gecici_temizle()
            except Exception:
                pass
        D['uyandir'].wait(ara)
        D['uyandir'].clear()


def kapaniyor():
    """Uygulama penceresi kapanınca çağrılır (02.12.2026, kullanıcı: uygulamayı kapattım ama sitede hâlâ "Bağlı" ve "kesiliyor"
    görünüyor). Kesim sürüyorduysa durdurulur, elindeki ve sıradaki siparişler sitede "kesilmedi" olur; durum satırına
    "kapali" yazılır, site hemen "Uygulama kapalı" der. İnternet yoksa birkaç saniyede vazgeçilir (site sinyal gelmeyince
    zaten "yanıt yok" der)."""
    if not D['calisiyor']:
        return
    D['kapandi'] = True
    kesimde = API['mesgul']() == 'kes'
    n = 0
    if kesimde:
        try:
            API['durdur']()   # sıradaki siparişe geçilmesin (süreç birazdan biter)
        except Exception:
            pass
        try:
            n = ortak.ilerleme_kapanis('Uygulama kapatıldı; bu sipariş kesilmedi', API['siparisler']() or [], sure=5)
        except Exception:
            pass
    yukleniyor = Y['is'] == 'yukle'   # 03.12.2026: siteden fatura yükleme sürüyorduysa sıradakiler yüklenmez
    olay('🔴 Uygulama kapatıldı (%s)%s%s' % (ortak.BILGISAYAR, ' — kesim yarıda kaldı, %d sipariş kesilmedi' % n if kesimde else '',
                                            ' — fatura yükleme yarıda kaldı' if yukleniyor else ''),
         'uyari' if kesimde or yukleniyor else 'bilgi', alan='yukle' if yukleniyor else None)
    try:
        v = _durum_verisi()
        v.update(mesgul='', kesim=None, durdurIstendi=False, kapali=True, kapanis=_iso())
        _yaz('durum', v, sure=5)
    except Exception:
        pass


def yarim_kesim_kapat(dene=40):
    """16.12.2026 (internet kesildi, uygulama kapandı; sitede siparişler "Sırada" kaldı, yeniden açınca da düzelmedi): açılışta bu
    bilgisayarın ÖNCEKİ oturumlarından kalan "sırada"/"kesiliyor" satırları "kesilmedi" yapılır. Bağlantı yoksa aralıklarla denenir."""
    n = 0
    for _ in range(dene):
        try:
            q = '&'.join('queries[]=' + urllib.parse.quote(json.dumps(x)) for x in (
                {'method': 'orderDesc', 'attribute': '$updatedAt'}, {'method': 'limit', 'values': [100]}))
            r = _istek('GET', _tablo('ilerleme') + '?' + q, sure=20)
            for x in r.get('rows') or []:
                v = x.get('data', x)
                if v.get('durum') not in ('sirada', 'calisiyor') or v.get('bilgisayar') != ortak.BILGISAYAR:
                    continue
                if v.get('oturum') == ortak.ILERLEME['oturum'] or str(x.get('$updatedAt') or '') >= str(D['acilis'])[:19]:
                    continue   # bu açılışta başlamış kesime dokunulmaz
                _istek('PATCH', _tablo('ilerleme') + '/' + x['$id'], {'data': {
                    'durum': 'kesilmedi', 'mesaj': 'Yarım kaldı: uygulama ya da internet kesildi' + ('; bu sipariş kesilmedi' if v['durum'] == 'sirada' else '. Yeniden kesmeden önce DİA Fatura Listesi\'ne bakın')}}, sure=20)
                n += 1
            break
        except Exception:
            if D.get('kapandi'):
                return n
            time.sleep(15)
    if n:
        olay('⚠️ Yarım kalan kesimden %d sipariş sitede "sırada" görünüyordu, "kesilmedi" yapıldı.' % n, 'uyari')
    return n


def _yarim_isi_kapat():
    """05.12.2026: uygulama Karşılaştır'daki DİA işi sürerken kapandıysa sitedeki satır "sürüyor" kalıyordu (bitti bilgisi hiç
    yazılmadı). Açılışta öyle kalmış satır "yarıda kaldı" diye bitmiş sayılır."""
    try:
        r = _istek('GET', _tablo('uzak') + '/' + _pc_kimlik() + '-k')
        v = json.loads(((r or {}).get('data', r) or {}).get('veri') or '{}')
    except Exception:
        return
    # 05.12.2026: açılışta K['veri'] boştu; sonraki ilk yazma listenin pazaryeri/tarihini siliyordu → sitede "pazaryeri tanınmadı"
    if K['veri'] is None and isinstance(v, dict) and v.get('satirlar'):
        K['veri'] = v
    if v.get('durum') != 'dia' or K['is']:
        return
    di = v.get('dia') if isinstance(v.get('dia'), dict) else {}
    if di and not di.get('bitis'):
        di.update(suan='', bitis=_iso(), ozet='yarıda kaldı: uygulama iş sürerken kapandı')
    v.update(durum='hazir' if v.get('satirlar') else 'bos', dia=di or None, zaman=_iso())
    try:
        _yaz('karsilastirma', v)
    except Exception:
        return
    olay('⚠️ Önceki %s yarıda kalmıştı (uygulama iş sürerken kapandı); sitede bitmiş sayıldı.' % (
        K_IS_ADI.get('pdf' if di.get('tur') == 'pdf' else 'dia')), 'uyari', None, 'kars')


def baslat(api):
    """Uygulama açılınca çağırır. api: telegram_komut.baslat ile aynı işlevler. Appwrite anahtarı yoksa hiçbir şey yapmaz."""
    if D['calisiyor']:
        return
    API.update(api)
    try:
        import appwrite_gonder as aw
        if not aw.anahtar():
            return
    except Exception:
        return
    D['calisiyor'] = True
    D['acilis'] = _iso()
    # Açılmadan hemen önce gönderilen istekler de (yaş sınırı içindeyse) işlensin
    D['son'] = _iso(_simdi() - dt.timedelta(seconds=YOKLAMA_VARSAYILAN_GERI))
    if _telegram_olay not in ortak.BILDIRIM_DINLEYICI:
        ortak.BILDIRIM_DINLEYICI.append(_telegram_olay)
    olay('🟢 Uygulama açıldı (%s)' % ortak.BILGISAYAR, 'bilgi')
    liste_kirli()   # önceki oturumdan kalan liste sitede görünmesin
    threading.Thread(target=_yarim_isi_kapat, daemon=True).start()
    threading.Thread(target=yarim_kesim_kapat, daemon=True).start()
    threading.Thread(target=_gonderici, daemon=True).start()
    threading.Thread(target=_yoklayici, daemon=True).start()
