# WaweFinance for DİA: Telegram'dan uygulamayı yönetme.
# 01.12.2026: /closepc, /durum. 02.12.2026 (kullanıcı: "kesimi telegramdan kontrol edelim, detaylı ve kullanması kolay olsun"):
# menü düğmeleri, sipariş çekme, bekleyenler, onaylı kesim, durdurma, ilerleme, son kesilenler.
#
# Uygulama açıkken arka planda bota gelen mesajlar okunur (getUpdates, uzun bekleme). YALNIZ kayıtlı sohbetten
# (ayarlar.json "telegramSohbet" = kullanıcının telefonu) gelen komut ve düğmeler işlenir; başkasınınki yok sayılır.
# Açılışta birikmiş eski mesajlar işlenmez. Çekme ve kesim, bilgisayardaki düğmelerin kullandığı iş sırasına konur
# ('uzak': True); uzaktan başlayan işte bilgisayarda pencere açılmaz, sorular telefona gelir.
# Kesim HER ZAMAN onay düğmesiyle başlar; onay 3 dakikada eskir; arada sipariş listesi değiştiyse kesilmez.
import datetime as dt
import json
import subprocess
import threading
import time
import uuid

import ortak

DURUM = {'calisiyor': False, 'offset': None, 'bekleyen_onay': {},
         # 02.12.2026: uygulamadaki filtrelerin aynısı (varsayılanlar da aynı: teslim edilen, faturası yok, müşteri tümü)
         'filtre': {'mus': '', 'dur': 'teslim', 'fat': 'yok'}}
API = {}   # uygulamanın verdiği işlevler (baslat)
IS_ADI = {'kes': 'fatura kesimi', 'cek': 'sipariş çekme', 'pdfAl': "e-fatura PDF'leri alınıyor",
          'kontrolDogrula': "KONTROL işaretleri DİA'dan doğrulanıyor",
          'karsilastirDia': "faturalar DİA'dan okunup siparişlerle karşılaştırılıyor",
          'karsilastirPdf': "e-arşiv PDF'leri DİA'dan alınıp siparişlerle karşılaştırılıyor",
          'diaAc': "DİA'ya giriş yapılıyor"}
# sürerken kesim başlatılmaz (03.12.2026: kontrolDogrula, sitedeki "Karşılaştır → DİA'dan oku", DİA'ya giriş eklendi;
# 04.12.2026: "PDF'ten kontrol et")
DIA_ISLERI = ('kes', 'cek', 'pdfAl', 'kontrolDogrula', 'karsilastirDia', 'karsilastirPdf', 'diaAc')
DIA_KOMUT = ('opendia', 'diaac', 'diaaç', 'dia')   # /opendia <şifre>
SIFRE_BEKLE_SN = 180
F_MUS =[('', 'Tümü'), ('bireysel', '👤 Bireysel'), ('kurumsal', '🏢 Kurumsal')]
F_DUR = [('teslim', 'Teslim edilen'), ('tasima', 'Taşımada'), ('isleme', 'İşleme alınan'), ('yeni', 'Yeni'),
         ('yeniden', 'Yeniden gönderim'), ('iptal', 'İptal / iade'), ('', 'Tümü')]
F_FAT = [('yok', 'Faturası yok'), ('var', 'Faturası var'), ('', 'Tümü')]

KOMUTLAR = [
    ('menu', 'Ana menü (düğmelerle)'),
    ('opendia', "DİA'yı aç ve şifreyi gir · ör. /opendia 12345"),
    ('cek', 'Sipariş çek · ör. /cek hb 1ay · /cek ty 01.11 15.11'),
    ('bekleyen', 'Kesilmeye hazır siparişler'),
    ('kes', 'Kes: önce kurumsal / bireysel seç (onaylı)'),
    ('sec', 'Kesilecekleri tek tek seç'),
    ('filtre', 'Müşteri, durum, fatura filtresi'),
    ('durum', 'Ne yapılıyor, kesim ilerlemesi'),
    ('durdur', 'Kesimi güvenle durdur'),
    ('son', 'Son kesilen faturalar'),
    ('yardim', 'Komutlar ve örnekler'),
    ('closepc', 'Bilgisayarı kapat'),
]
PAZAR = {'ty': 'Trendyol', 'hb': 'Hepsiburada', 'n11': 'N11', 'pz': 'Pazarama', 'kt': 'Koçtaş'}
PAZAR_ADI = {'ty': 'ty', 'trendyol': 'ty', 't': 'ty', 'hb': 'hb', 'hepsiburada': 'hb', 'hepsi': 'hb', 'h': 'hb',
             'n11': 'n11', 'n': 'n11', 'pz': 'pz', 'pazarama': 'pz', 'kt': 'kt', 'koctas': 'kt', 'koçtaş': 'kt'}
ARALIK = {'bugun': ('Bugün', 0, 0), 'dun': ('Dün', 1, 1), 'hafta': ('1 hafta', 7, 0), 'ay': ('1 ay', 30, 0)}
ARALIK_ADI = {'bugun': 'bugun', 'bugün': 'bugun', 'dun': 'dun', 'dün': 'dun', 'hafta': 'hafta', '1hafta': 'hafta',
              '7': 'hafta', 'ay': 'ay', '1ay': 'ay', '30': 'ay'}
MENU = [[('📥 Sipariş çek', 'm:cek'), ('📋 Bekleyenler', 'm:bek')],
        [('✂️ Kes', 'm:kes'), ('🔎 Filtreler', 'm:filtre')],
        [('📊 Durum', 'm:dur'), ('⏹ Durdur', 'm:stop')],
        [('🧾 Son kesilenler', 'm:son'), ('❓ Yardım', 'm:yardim')],
        [("🔐 DİA'ya giriş", 'm:dia')]]


# ---------- Telegram ----------
def _token_sohbet():
    sohbet = ortak.json_oku(ortak.yol('ayarlar.json')).get('telegramSohbet')
    token = sohbet and ortak.sifre_oku(ortak.TG_SERVIS, 'botToken')
    return token, sohbet


def yaz(metin, dugmeler=None):
    """Kullanıcıya mesaj. dugmeler: [[(yazı, veri), ...], ...] satır satır."""
    token, sohbet = _token_sohbet()
    if not token:
        return
    v = {'chat_id': sohbet, 'text': str(metin)[:3900], 'disable_web_page_preview': 'true'}
    if dugmeler:
        v['reply_markup'] = json.dumps({'inline_keyboard': [[{'text': a, 'callback_data': d} for a, d in satir] for satir in dugmeler]})
    try:
        ortak._tg_istek(token, 'sendMessage', v)
    except Exception:
        pass


def duzenle(mesaj_id, metin, dugmeler=None):
    """Düğmeli mesajı yerinde günceller (filtre seçerken yeni mesaj yığılmasın); olmazsa yeni mesaj atar."""
    token, sohbet = _token_sohbet()
    if not token:
        return
    v = {'chat_id': sohbet, 'message_id': mesaj_id, 'text': str(metin)[:3900]}
    if dugmeler:
        v['reply_markup'] = json.dumps({'inline_keyboard': [[{'text': a, 'callback_data': d} for a, d in satir] for satir in dugmeler]})
    try:
        ortak._tg_istek(token, 'editMessageText', v)
    except Exception:
        yaz(metin, dugmeler)


def _cevapla(token, cb_id, metin=''):
    try:
        ortak._tg_istek(token, 'answerCallbackQuery', {'callback_query_id': cb_id, 'text': metin})
    except Exception:
        pass


def _komutlari_tanit(token):
    # Telegram'da "/" yazınca çıkan komut listesi
    try:
        ortak._tg_istek(token, 'setMyCommands', {'commands': json.dumps([{'command': k, 'description': a} for k, a in KOMUTLAR])})
    except Exception:
        pass


# ---------- sipariş listesi yardımcıları ----------
def _gorunur(o):
    # arayuz.html gorunur() ile aynı (arama kutusu hariç)
    f = DURUM['filtre']
    if f['fat'] == 'yok' and o.get('faturaVar') and not o.get('bitti'):
        return False
    if f['fat'] == 'var' and not o.get('faturaVar') and not o.get('bitti'):
        return False
    td = o.get('tyDurum') or 'teslim'
    if f['dur'] and td != f['dur'] and not (f['dur'] == 'teslim' and o.get('iade')):
        return False
    if f['mus'] == 'kurumsal' and not o.get('kurumsal'):
        return False
    if f['mus'] == 'bireysel' and o.get('kurumsal'):
        return False
    return True


def _filtre_ekrana():
    # 02.12.2026 (kullanıcı): Telegram'da seçilen filtre uygulamanın ekranındaki filtre kutularına da yansır
    try:
        if API.get('filtreUygula'):
            API['filtreUygula'](dict(DURUM['filtre']))
    except Exception:
        pass
    try:   # sitedeki "Fatura kes" sayfasının filtre kutuları da (02.12.2026)
        import site_komut
        site_komut.durum_kirli()
    except Exception:
        pass


def _filtre_yazi():
    f = DURUM['filtre']
    return '🔎 %s · %s · %s' % (dict(F_DUR)[f['dur']] if f['dur'] else 'Tüm durumlar', dict(F_FAT)[f['fat']] if f['fat'] else 'Fatura: tümü',
                                'Müşteri: tümü' if not f['mus'] else dict(F_MUS)[f['mus']])


def _filtre_menu(mesaj_id=None):
    f = DURUM['filtre']

    def d(grup, liste, sutun):
        satirlar, satir = [], []
        for k, a in liste:
            satir.append((('✓ ' if f[grup] == k else '') + a, 'f:%s:%s' % (grup, k)))
            if len(satir) == sutun:
                satirlar.append(satir)
                satir = []
        return satirlar + ([satir] if satir else [])
    s = API['siparisler']() or []
    metin = ('🔎 FİLTRELER\n\nMüşteri, durum ve fatura seç; liste ve kesim bu filtreye göre yapılır.\n\nŞu an: %s\nEşleşen: %d sipariş' % (
        _filtre_yazi(), len([o for o in s if _gorunur(o)])))
    dugmeler = ([[('— MÜŞTERİ —', 'f:x')]] + d('mus', F_MUS, 3) + [[('— DURUM —', 'f:x')]] + d('dur', F_DUR, 2) +
                [[('— FATURA —', 'f:x')]] + d('fat', F_FAT, 3) + [[('✅ Listeyi göster', 'm:bek'), ('✂️ Kes', 'm:kes')]])
    if mesaj_id:
        duzenle(mesaj_id, metin, dugmeler)
    else:
        yaz(metin, dugmeler)


def _kilitli(o):
    # arayuz.html kilitNedeni() ile aynı
    return bool(o.get('kesildi') or o.get('kilit') or (o.get('kurumsal') and not o.get('kurumsalBilgi')))


def _hazir(o):
    # arayuz.html hazirMi() ile aynı + kilitli değil + bu oturumda kesilmemiş
    if _kilitli(o) or o.get('bitti'):
        return False
    if o.get('sorun'):
        return False
    if [b for b in (o.get('bilgi') or []) if not str(b).startswith('Kurumsal: ')]:
        return False
    return o.get('uygun') is not False or bool(o.get('kurumsalBilgi'))


def _neden(o):
    if o.get('kesildi'):
        return 'daha önce kesildi'
    k = str(o.get('kilit') or '')
    if k:
        return k.split(':')[0][:40]
    if o.get('sorun'):
        return 'sorun: ' + str(o['sorun'][0])[:30]
    b = [x for x in (o.get('bilgi') or []) if not str(x).startswith('Kurumsal: ')]
    return str(b[0])[:40] if b else 'hazır değil'


def _satir(o, i=None):
    tur = '🏢' if o.get('kurumsalBilgi') else '👤'
    return '%s%s %s · %s ₺ · %s' % (('%d. ' % i) if i else '', tur, str(o.get('isim') or '')[:32], o.get('toplam') or '', o.get('siparisNo') or '')


def _liste_baslik():
    b = API['listeBilgi']() or {}
    if not b:
        return ''
    return '%s · %s – %s (çekilme %s)' % (PAZAR.get(b.get('pazar'), 'Trendyol'), b.get('bas'), b.get('bit'), b.get('zaman', ''))


def liste_ozeti(siparisler):
    # Durum sayıları seçili filtreye göre (uygulamadaki liste gibi); toplam da gösterilir
    s = [o for o in siparisler if _gorunur(o)]
    hz = [o for o in s if _hazir(o)]
    kes = [o for o in s if o.get('kesildi')]
    kont = [o for o in s if str(o.get('kilit') or '').startswith('KONTROL')]
    diger = [o for o in s if o not in hz and o not in kes and o not in kont]
    return ('%s\nFiltreye uyan %d / toplam %d sipariş\n✅ Kesilmeye hazır: %d (🏢 kurumsal %d · 👤 bireysel %d)\n'
            '🧾 Daha önce kesilmiş: %d\n⚠️ Kontrol edilecek: %d\n🔒 Kilitli / hazır değil: %d' % (
                _filtre_yazi(), len(s), len(siparisler), len(hz), len([o for o in hz if o.get('kurumsalBilgi')]),
                len([o for o in hz if not o.get('kurumsalBilgi')]), len(kes), len(kont), len(diger)))


def cek_bitti(siparisler, uyari=''):
    """Uygulama, uzaktan istenen çekme bitince çağırır."""
    if not siparisler:
        yaz('📥 %s\nBu aralıkta sipariş bulunamadı (tarihler SİPARİŞ tarihidir; daha geniş aralık deneyin).%s' % (
            _liste_baslik(), ('\n⚠️ ' + uyari) if uyari else ''), [[('📥 Yeniden çek', 'm:cek'), ('🏠 Menü', 'm:menu')]])
        return
    yaz('📥 Çekildi: %s\n\n%s%s' % (_liste_baslik(), liste_ozeti(siparisler), ('\n\n⚠️ ' + uyari) if uyari else ''),
        [[('📋 Bekleyenler', 'm:bek'), ('✂️ Kes', 'm:kes')], [('🔎 Filtreler', 'm:filtre'), ('🏠 Menü', 'm:menu')]])


# ---------- komutlar ----------
def _menu():
    b = _liste_baslik()
    yaz('WaweFinance · ne yapmak istersin?' + ('\n\nEkrandaki liste: ' + b if b else '\n\nHenüz sipariş çekilmedi.'), MENU)


def _yardim():
    yaz('KOMUTLAR\n\n'
        '/menu — düğmeli ana menü\n'
        "/opendia 12345 — DİA'yı aç (kapalıysa) ve şifreyi gir. Mesajın okununca silinir, şifre saklanmaz.\n"
        '   yalnız /opendia yazarsan şifreyi ayrı mesajla ister\n'
        '/cek — sipariş çek. Düğmelerle seçebilir ya da yazabilirsin:\n'
        '   /cek hb 1ay · /cek ty hafta · /cek n11 bugun\n'
        '   belirli tarih: /cek hb 01.11.2026 15.11.2026 · /cek ty 01.11 15.11\n'
        '   pazaryeri: ty, hb, n11, pz, kt · aralık: bugun, dun, hafta, 1ay\n'
        '/bekleyen — kesilmeye hazır siparişler ve kilitlilerin nedenleri\n'
        '/kes — önce kurumsal / bireysel ve kaç tane seçersin, sonra liste ve onay düğmesi gelir\n'
        '   /kes kurumsal · /kes bireysel 3 · /kes 5\n'
        '/sec — kesilecekleri tek tek seç (dokundukça ☑️), sonra "Seçilenleri kes"\n'
        '/filtre — müşteri (bireysel / kurumsal), durum (teslim, taşımada, iptal-iade…) ve fatura (yok / var) seç\n'
        '   /filtre kurumsal teslim yok · /filtre tumu (hepsini sıfırla)\n'
        '/durum — ne yapılıyor, kesimde kaçıncı fatura\n'
        '/durdur — kesimi güvenle durdur (elindeki fatura bitince)\n'
        '/son — son kesilen 10 fatura\n'
        '/closepc — bilgisayarı kapat (kesim sürerken kapatmaz)\n\n'
        'Kurallar: kilitli ve "kontrol edilecek" siparişler kesilmez. GİB\'e gönderme ve pazaryerine yükleme '
        'bilgisayardan yapılır. Bilgisayar açık, Windows ekranı kilitsiz ve DİA açık olmalı.', [[('🏠 Menü', 'm:menu')]])


def _cek_sor():
    yaz('📥 Hangi pazaryeri?', [[('Trendyol', 'c:ty'), ('Hepsiburada', 'c:hb'), ('N11', 'c:n11'), ('Pazarama', 'c:pz'), ('Koçtaş', 'c:kt')], [('🏠 Menü', 'm:menu')]])


def _aralik_sor(pz):
    yaz('📥 %s · hangi aralık? (sipariş tarihi)' % PAZAR[pz],
        [[('Bugün', 'c:%s:bugun' % pz), ('Dün', 'c:%s:dun' % pz)], [('1 hafta', 'c:%s:hafta' % pz), ('1 ay', 'c:%s:ay' % pz)],
         [('📅 Tarih aralığı yaz', 'c:%s:tarih' % pz)]])


def _tarih_sor(pz):
    # 02.12.2026 (kullanıcı): belirli tarih aralığı. Sıradaki düz mesaj (5 dk içinde) tarih aralığı olarak okunur
    DURUM['tarih_bekle'] = {'pz': pz, 'zaman': time.time()}
    yaz('📅 %s · tarih aralığını yaz (sipariş tarihi):\n\n01.11.2026 15.11.2026\n01.11 15.11   (yıl yazmazsan bu yıl)\n'
        '15.11   (tek gün)\n\nYa da doğrudan: /cek %s 01.11 15.11' % (PAZAR[pz], pz), [[('✖️ Vazgeç', 'm:menu')]])


def _tarihler(arglar):
    """'01.11.2026', '01.11', '01.11.2026-15.11.2026' gibi ifadelerden tarihler (date) listesi."""
    import re
    bulunan = []
    for a in arglar:
        for p in re.split(r'[-–—/,]+(?=\d{1,2}\.\d{1,2})', a):
            m = re.fullmatch(r'(\d{1,2})\.(\d{1,2})(?:\.(\d{2,4}))?', p.strip())
            if not m:
                continue
            g, a_, y = int(m.group(1)), int(m.group(2)), m.group(3)
            y = int(y) + (2000 if y and len(y) == 2 else 0) if y else dt.date.today().year
            try:
                bulunan.append(dt.date(y, a_, g))
            except ValueError:
                bulunan.append(None)   # 31.02 gibi geçersiz tarih: sessizce atlanmaz, kullanıcıya söylenir
    return bulunan


def _cek_tarih(pz, tarihler):
    if not tarihler or None in tarihler:
        yaz('Tarihi anlayamadım%s. Örnek: 01.11.2026 15.11.2026 ya da 01.11 15.11' % (' (geçersiz bir gün var)' if None in tarihler else ''),
            [[('📅 Yeniden dene', 'c:%s:tarih' % pz)]])
        return
    bas, bit = min(tarihler[:2]), max(tarihler[:2])
    if bit > dt.date.today():
        bit = dt.date.today()
    if bas > bit:
        yaz('Başlangıç tarihi bugünden sonra olamaz.', [[('📅 Yeniden dene', 'c:%s:tarih' % pz)]])
        return
    if (bit - bas).days > 366:
        yaz('Aralık en çok 1 yıl olabilir.', [[('📅 Yeniden dene', 'c:%s:tarih' % pz)]])
        return
    _cek_baslat(pz, bas.strftime('%d.%m.%Y'), bit.strftime('%d.%m.%Y'), 'özel aralık')


def _cek(pz, ar):
    ad, geri, son = ARALIK[ar]
    bugun = dt.date.today()
    _cek_baslat(pz, (bugun - dt.timedelta(days=geri)).strftime('%d.%m.%Y'), (bugun - dt.timedelta(days=son)).strftime('%d.%m.%Y'), ad)


def _cek_baslat(pz, bas, bit, ad):
    DURUM.pop('tarih_bekle', None)
    if API['mesgul']() == 'kes':
        yaz('⛔ Şu an fatura kesimi sürüyor; kesim bitince çekebilirsin.', [[('📊 Durum', 'm:dur')]])
        return
    API['kuyruga']({'cmd': 'cek', 'pazar': pz, 'bas': bas, 'bit': bit, 'uzak': True})
    yaz('📥 %s · %s (%s – %s) çekiliyor… Bitince haber vereceğim.' % (PAZAR[pz], ad, bas, bit))


def _bekleyen():
    s = API['siparisler']() or []
    if not s:
        yaz('Ekranda sipariş listesi yok. Önce çek:', [[('📥 Sipariş çek', 'm:cek')]])
        return
    sf = [o for o in s if _gorunur(o)]
    hz = [o for o in sf if _hazir(o)]
    m = '📋 %s\n\n%s' % (_liste_baslik(), liste_ozeti(s))
    for baslik, grup in (('🏢 KURUMSAL · KESİLMEYE HAZIR', [o for o in hz if o.get('kurumsalBilgi')]),
                         ('👤 BİREYSEL · KESİLMEYE HAZIR', [o for o in hz if not o.get('kurumsalBilgi')])):
        if grup:
            m += '\n\n%s (%d)\n' % (baslik, len(grup)) + '\n'.join(_satir(o, i) for i, o in enumerate(grup[:20], 1))
            if len(grup) > 20:
                m += '\n… ve %d tane daha' % (len(grup) - 20)
    neden = {}
    for o in sf:
        if not _hazir(o) and not o.get('kesildi'):
            neden[_neden(o)] = neden.get(_neden(o), 0) + 1
    if neden:
        m += '\n\nKESİLMEYENLER (neden · adet)\n' + '\n'.join('• %s · %d' % (n, a) for n, a in sorted(neden.items(), key=lambda x: -x[1])[:8])
    yaz(m, [[('✂️ Kes', 'm:kes'), ('☑️ Tek tek seç', 'm:sec')], [('🔎 Filtreler', 'm:filtre'), ('📥 Yeniden çek', 'm:cek')],
            [('🏠 Menü', 'm:menu')]])


def _hazirlar(tur='hepsi'):
    s = API['siparisler']() or []
    hz = [(i, o) for i, o in enumerate(s) if _gorunur(o) and _hazir(o)]
    if tur == 'kurumsal':
        hz = [(i, o) for i, o in hz if o.get('kurumsalBilgi')]
    elif tur == 'bireysel':
        hz = [(i, o) for i, o in hz if not o.get('kurumsalBilgi')]
    return hz


def _kes_sec():
    # 02.12.2026 (kullanıcı): "bireysel mi kurumsal mı seçtirsin, hepsini birden yapıyor"
    if not (API['siparisler']() or []):
        yaz('Ekranda sipariş listesi yok. Önce çek:', [[('📥 Sipariş çek', 'm:cek')]])
        return
    kur, bir = len(_hazirlar('kurumsal')), len(_hazirlar('bireysel'))
    m = '✂️ NE KESİLSİN?\n\n%s\n%s\n\nKesilmeye hazır: 🏢 kurumsal %d · 👤 bireysel %d' % (_liste_baslik(), _filtre_yazi(), kur, bir)
    d = []
    if kur:
        d.append([('🏢 Kurumsalların hepsi (%d)' % kur, 'k:kurumsal:h')] + ([('🏢 Yalnız 1', 'k:kurumsal:1')] if kur > 1 else []))
    if bir:
        d.append([('👤 Bireysellerin hepsi (%d)' % bir, 'k:bireysel:h')] + ([('👤 Yalnız 1', 'k:bireysel:1')] if bir > 1 else []))
        if bir > 5:
            d.append([('👤 İlk 5 bireysel', 'k:bireysel:5'), ('👤 İlk 10 bireysel', 'k:bireysel:10')])
    if kur and bir:
        d.append([('✂️ Hepsi birden (%d)' % (kur + bir), 'k:hepsi:h')])
    if not d:
        m += '\n\nBu filtreyle kesilmeye hazır sipariş yok.'
    else:
        d.append([('☑️ Tek tek seç', 'm:sec')])
    d.append([('🔎 Filtreler', 'm:filtre'), ('📋 Listeyi gör', 'm:bek')])
    yaz(m, d)


SAYFA = 12   # tek tek seçme listesinde bir sayfadaki sipariş


def _secim_ekrani(mesaj_id=None, sayfa=None):
    """02.12.2026 (kullanıcı: "programda tikleyebiliyoruz, istediğimizi seçebilelim"): kesilmeye hazır siparişler düğme
    olarak; dokundukça ☑️ / ⬜. Seçim sipariş numarasıyla tutulur (liste yeniden çekilse de karışmaz)."""
    hz = _hazirlar('hepsi')
    nolar = {o.get('siparisNo') for _i, o in hz}
    DURUM['secim'] = {n for n in DURUM.get('secim', set()) if n in nolar}
    if sayfa is not None:
        DURUM['sayfa'] = sayfa
    toplam_sayfa = max(1, -(-len(hz) // SAYFA))
    s_ = min(max(0, DURUM.get('sayfa', 0)), toplam_sayfa - 1)
    DURUM['sayfa'] = s_
    sec = DURUM['secim']
    m = '☑️ KESİLECEKLERİ SEÇ\n%s\n%s\n\nDokundukça seçilir / kaldırılır. Seçili: %d / %d%s' % (
        _liste_baslik(), _filtre_yazi(), len(sec), len(hz), ('  ·  sayfa %d/%d' % (s_ + 1, toplam_sayfa)) if toplam_sayfa > 1 else '')
    if not hz:
        m += '\n\nBu filtreyle kesilmeye hazır sipariş yok.'
    d = []
    for i, o in hz[s_ * SAYFA:(s_ + 1) * SAYFA]:
        no = o.get('siparisNo')
        d.append([('%s %s %s · %s ₺' % ('☑️' if no in sec else '⬜', '🏢' if o.get('kurumsalBilgi') else '👤',
                                         str(o.get('isim') or '')[:24], o.get('toplam') or ''), 's:' + no)])
    gez = []
    if s_ > 0:
        gez.append(('◀️ Önceki', 'sp:%d' % (s_ - 1)))
    if s_ < toplam_sayfa - 1:
        gez.append(('Sonraki ▶️', 'sp:%d' % (s_ + 1)))
    if gez:
        d.append(gez)
    if hz:
        d.append([('Bu sayfayı seç', 'sa:sayfa'), ('Tümünü seç', 'sa:tum'), ('Temizle', 'sa:yok')])
        d.append([('✂️ Seçilenleri kes (%d)' % len(sec), 'sk')])
    d.append([('🔎 Filtreler', 'm:filtre'), ('🏠 Menü', 'm:menu')])
    if mesaj_id:
        duzenle(mesaj_id, m, d)
    else:
        yaz(m, d)


def _secim_degistir(veri, mesaj_id):
    sec = DURUM.setdefault('secim', set())
    hz = _hazirlar('hepsi')
    if veri.startswith('s:'):
        no = veri[2:]
        sec.symmetric_difference_update({no})
    elif veri == 'sa:tum':
        sec.update(o.get('siparisNo') for _i, o in hz)
    elif veri == 'sa:yok':
        sec.clear()
    elif veri == 'sa:sayfa':
        s_ = DURUM.get('sayfa', 0)
        sec.update(o.get('siparisNo') for _i, o in hz[s_ * SAYFA:(s_ + 1) * SAYFA])
    _secim_ekrani(mesaj_id)


def _kes_hazirla(tur, adet='h', secili=None):
    if API['mesgul']() in DIA_ISLERI:
        yaz('⛔ Şu an başka bir iş sürüyor (%s). Bitince yeniden dene.' % IS_ADI.get(API['mesgul'](), API['mesgul']()), [[('📊 Durum', 'm:dur')]])
        return
    hz = _hazirlar(tur)
    if secili is not None:   # tek tek seçilenler (liste sırasıyla)
        hz = [(i, o) for i, o in hz if o.get('siparisNo') in secili]
    elif str(adet).isdigit():
        hz = hz[:int(adet)]
    if not hz:
        yaz('Bu seçimle kesilmeye hazır sipariş yok.', [[('✂️ Kes', 'm:kes'), ('🔎 Filtreler', 'm:filtre')]])
        return
    kimlik = uuid.uuid4().hex[:8]
    DURUM['bekleyen_onay'] = {kimlik: {'sira': [i for i, _o in hz], 'nolar': [o.get('siparisNo') for _i, o in hz],
                                       'zaman': time.time()}}
    kur = len([1 for _i, o in hz if o.get('kurumsalBilgi')])
    cari_ac = API['cariAc']()
    m = '✂️ %d fatura kesilecek (%s · %s):\n%s\n\n%s' % (
        len(hz), 'tek tek seçilenler' if secili is not None else
        {'kurumsal': '🏢 kurumsal', 'bireysel': '👤 bireysel'}.get(tur, 'kurumsal + bireysel'), _liste_baslik(), _filtre_yazi(),
        '\n'.join(_satir(o, n) for n, (_i, o) in enumerate(hz[:25], 1)))
    if len(hz) > 25:
        m += '\n… ve %d tane daha' % (len(hz) - 25)
    m += '\n\nCari yoksa aç: %s' % ('AÇIK (yeni müşteriye cari açılır)' if cari_ac else 'KAPALI (carisi olmayan atlanır)')
    if kur:
        m += '\n🏢 Kurumsal %d: yeni cari gerekirse TÜRMOB 1 kontör harcar' % kur
    m += '\n⏱ Tahmini süre: ~%d dk' % max(1, round(len(hz) * 1.6 + 1))
    m += '\n\nBilgisayar ve DİA açık, ekran kilitsiz olmalı. Onay 3 dakika geçerli.'
    yaz(m, [[('✅ Evet, kes', 'ko:' + kimlik), ('✖️ Vazgeç', 'kv:' + kimlik)]])


def _kes_onay(kimlik):
    b = DURUM['bekleyen_onay'].get(kimlik)
    if not b:
        yaz('Bu onay geçersiz (daha yenisi var ya da kullanıldı). /kes ile yeniden başla.')
        return
    DURUM['bekleyen_onay'] = {}
    if time.time() - b['zaman'] > 180:
        yaz('Onay eskidi (3 dakikadan fazla geçti). /kes ile yeniden başla.', [[('✂️ Kes', 'm:kes')]])
        return
    if API['mesgul']() in DIA_ISLERI:
        yaz('⛔ Şu an başka bir iş sürüyor (%s). Kesim başlatılmadı.' % IS_ADI.get(API['mesgul'](), API['mesgul']()))
        return
    s = API['siparisler']() or []
    if any(i >= len(s) or s[i].get('siparisNo') != no for i, no in zip(b['sira'], b['nolar'])):
        yaz('Sipariş listesi bu arada değişti; kesim başlatılmadı. /bekleyen ile yeniden bak.', [[('📋 Bekleyenler', 'm:bek')]])
        return
    API['kuyruga']({'cmd': 'kes', 'sira': b['sira'], 'uzak': True})
    yaz('▶️ Kesim sıraya alındı: %d fatura. Her fatura kesildikçe buraya yazacağım.\nDurdurmak için /durdur.' % len(b['sira']),
        [[('📊 Durum', 'm:dur'), ('⏹ Durdur', 'm:stop')]])


def _durum():
    ms = API['mesgul']()
    if ms == 'kes':
        d = API['kesimDurum']() or {}
        gecen = int((time.time() - d.get('baslangic', time.time())) / 60)
        yaz('✂️ Kesim sürüyor: %s/%s\nŞu an: %s\n✅ Kesilen: %s · ⚠️ Kontrol: %s · ⏭ Atlanan: %s\n⏱ Geçen: %d dk' % (
            d.get('sira', '?'), d.get('toplam', '?'), d.get('isim', '?'), d.get('kesilen', 0), d.get('kontrol', 0),
            d.get('atlanan', 0), gecen), [[('⏹ Durdur', 'm:stop'), ('🔄 Yenile', 'm:dur')]])
        return
    if ms == 'cek':
        yaz('📥 Siparişler çekiliyor…', [[('🔄 Yenile', 'm:dur')]])
        return
    if ms == 'pdfAl':   # 03.12.2026: "Eksik PDF'leri al" (DİA kullanılıyor)
        yaz("📄 E-fatura PDF'leri DİA'dan alınıyor…", [[('🔄 Yenile', 'm:dur')]])
        return
    if ms == 'kontrolDogrula':   # 03.12.2026: "KONTROL'ü doğrula" (DİA Fatura Listesi kullanılıyor)
        yaz("🔎 KONTROL işaretleri DİA'dan doğrulanıyor…", [[('🔄 Yenile', 'm:dur')]])
        return
    if ms == 'karsilastirDia':   # 03.12.2026: sitedeki "Karşılaştır → DİA'dan oku" (DİA Fatura Listesi salt okunur)
        yaz("🧾 Faturalar DİA'dan okunup siparişlerle karşılaştırılıyor…", [[('🔄 Yenile', 'm:dur')]])
        return
    if ms == 'karsilastirPdf':   # 04.12.2026: sitedeki "Karşılaştır → PDF'ten kontrol et" (E-Arşiv Giden Kutusu, gönderilmez)
        yaz("📄 E-arşiv PDF'leri DİA'dan alınıp siparişlerle karşılaştırılıyor…", [[('🔄 Yenile', 'm:dur')]])
        return
    if ms == 'diaAc':   # 03.12.2026: /opendia ya da sitedeki "DİA'ya giriş"
        yaz("🔐 DİA açılıyor / giriş yapılıyor…", [[('🔄 Yenile', 'm:dur')]])
        return
    s = API['siparisler']() or []
    yaz('🟢 Uygulama açık, boşta.%s%s' % (_dia_satiri(), ('\n\n📋 ' + _liste_baslik() + '\n' + liste_ozeti(s)) if s else '\n\nEkranda sipariş listesi yok.'),
        MENU)


def _dia_satiri():
    try:
        import dia_giris
        d = dia_giris.durum().get('d')
    except Exception:
        return ''
    return {'acik': '\n🟢 DİA açık, giriş yapılmış.', 'giris': "\n🟡 DİA açık ama giriş yapılmamış: /opendia <şifre>",
            'kapali': "\n⚪️ DİA kapalı: /opendia <şifre> ile açılır."}.get(d, '')


# ---------- DİA'ya giriş (03.12.2026) ----------
# Kullanıcı: "telegramda öyle /opendia 37439 bu şekilde". Şifre yetkiliden alınıyor, 3 saatte bir değişiyor: saklanmaz.
# Şifreli mesaj okunur okunmaz sohbetten silinir (bot özel sohbette gelen mesajı silebilir); şifre hiçbir mesajda,
# günlükte geçmez. Mesaj küçük harfe çevrilmeden okunur (_isle her şeyi küçültüyor).
def _mesaj_sil(mesaj_id):
    token, sohbet = _token_sohbet()
    if not token or not mesaj_id:
        return False
    try:
        return bool(ortak._tg_istek(token, 'deleteMessage', {'chat_id': sohbet, 'message_id': mesaj_id}).get('ok'))
    except Exception:
        return False


def _dia_sor():
    DURUM.pop('tarih_bekle', None)
    DURUM['sifre_bekle'] = time.time()
    yaz("🔐 DİA şifresini yaz (yalnız şifre). Mesajın okununca silinir, şifre saklanmaz. %d dk içinde yazılmazsa vazgeçilir."
        % (SIFRE_BEKLE_SN // 60))


def _dia_ac(sifre, silindi):
    import dia_giris
    sifre = (sifre or '').strip()
    not_ = '' if silindi else ' (mesajını silemedim; sohbetten elle silebilirsin)'
    if not dia_giris.sifre_gecerli(sifre):
        yaz('⛔ Şifre anlaşılamadı (boş ya da çok uzun)%s.' % not_)
        return
    ms = API['mesgul']()
    if ms in DIA_ISLERI:
        yaz("⛔ DİA şu an kullanılıyor (%s); giriş yapılmadı. Bitince yeniden dene%s." % (IS_ADI.get(ms, ms), not_))
        return
    API['kuyruga']({'cmd': 'diaAc', 'sifre': sifre, 'uzak': True, 'kaynak': 'telegram'})
    yaz("🔐 Şifre alındı%s. DİA açılıp giriş yapılıyor; sonuç buraya gelecek." % (', mesajın silindi' if silindi else not_))


def _sifre_mesaji(metin, mesaj_id):
    """/opendia <şifre> ya da "şifreyi yaz" dendikten sonraki düz mesaj: işlenir, True döner (_isle'ye gitmez)."""
    metin = str(metin or '').strip()
    p = metin.split(None, 1)
    bas = p[0].split('@')[0].lstrip('/').lower() if p and p[0].startswith('/') else ''
    if bas in DIA_KOMUT:
        DURUM.pop('sifre_bekle', None)
        if len(p) < 2:
            _dia_sor()
            return True
        _dia_ac(p[1], _mesaj_sil(mesaj_id))
        return True
    sb = DURUM.get('sifre_bekle')
    if sb and metin:
        DURUM.pop('sifre_bekle', None)
        if metin.startswith('/'):
            return False   # başka komut: şifre beklemekten vazgeçilir
        if time.time() - sb < SIFRE_BEKLE_SN:
            _dia_ac(metin, _mesaj_sil(mesaj_id))
        else:   # süre geçti; yine de şifre olabilir: sohbette kalmasın
            sil = _mesaj_sil(mesaj_id)
            yaz("⌛ Şifre bekleme süresi dolmuştu; DİA'ya giriş yapılmadı%s. Yeniden: /opendia <şifre>" % (
                ', mesajın silindi' if sil else ''))
        return True
    return False


def _durdur():
    if API['mesgul']() != 'kes':
        yaz('Şu an süren bir kesim yok.', [[('📊 Durum', 'm:dur')]])
        return
    API['durdur']()
    yaz('⏹ Durduruluyor: elindeki fatura bitince duracak. Özet buraya gelecek.')


def _son():
    k = ortak.kesilenler()
    l = sorted(((ortak.kesim_zamani(x) or dt.datetime.min, n, x) for n, x in k.items()), key=lambda a: a[0], reverse=True)[:10]
    if not l:
        yaz('Henüz kesilen fatura yok.')
        return
    yaz('🧾 SON KESİLEN 10 FATURA\n\n' + '\n'.join('%s · %s · %s · %s ₺%s' % (
        z.strftime('%d.%m %H:%M') if z != dt.datetime.min else '?', x.get('faturaNo') or '-', str(x.get('isim') or '')[:26],
        x.get('tutar') or '', ' · ⚠️' if x.get('kontrol') else '') for z, n, x in l), [[('🏠 Menü', 'm:menu')]])


def _closepc():
    # 01.12.2026 kullanıcı: "direk kapatsın" — onay sorulmaz; yalnız fatura kesimi sürerken kapatılmaz
    if API['mesgul']() in ('kes', 'pdfAl', 'kontrolDogrula', 'karsilastirDia', 'karsilastirPdf', 'diaAc'):   # 03.12.2026: PDF alınırken / doğrularken de DİA kullanılıyor
        yaz('⛔ Şu an %s; bilgisayar kapatılmadı. Bitince yeniden deneyin.' % (
            'fatura kesimi sürüyor' if API['mesgul']() == 'kes' else IS_ADI.get(API['mesgul'](), 'DİA kullanılıyor')))
        return
    yaz('🔌 Bilgisayar kapatılıyor.')
    ortak.log.push('Telegram: /closepc ile bilgisayar kapatıldı')
    try:
        ortak.log.yaz()
    except Exception:
        pass
    r = subprocess.run(['shutdown', '/s', '/f', '/t', '0'], stdin=subprocess.DEVNULL, capture_output=True, creationflags=0x08000000)
    if r.returncode != 0:
        yaz('Kapatılamadı: %s' % (r.stderr or r.stdout or b'').decode('utf-8', 'replace')[:200])


def _isle(metin):
    p = (metin or '').strip().lower().replace('ı', 'i').split()
    if not p:
        return
    # "Tarih aralığı yaz" dendiyse sıradaki düz mesaj tarih aralığıdır (5 dk)
    tb = DURUM.get('tarih_bekle')
    if tb and not p[0].startswith('/'):
        if time.time() - tb['zaman'] < 300:
            _cek_tarih(tb['pz'], _tarihler(p))
            return
        DURUM.pop('tarih_bekle', None)
    k, arg = p[0].split('@')[0].lstrip('/'), p[1:]
    if k in ('start', 'menu', 'menü'):
        _menu()
    elif k in ('yardim', 'help'):
        _yardim()
    elif k == 'cek':
        pz = next((PAZAR_ADI[a] for a in arg if a in PAZAR_ADI), None)
        ar = next((ARALIK_ADI[a] for a in arg if a in ARALIK_ADI), None)
        tarihler = _tarihler(arg)
        if pz and tarihler:
            _cek_tarih(pz, tarihler)
        elif pz and ar:
            _cek(pz, ar)
        elif pz:
            _aralik_sor(pz)
        else:
            _cek_sor()
    elif k in ('bekleyen', 'bekleyenler', 'hazir'):
        _bekleyen()
    elif k == 'kes':
        # /kes · /kes kurumsal · /kes bireysel 3 · /kes 3 · /kes hepsi
        tur = next((a for a in arg if a in ('kurumsal', 'bireysel')), None)
        adet = next((a for a in arg if a.isdigit()), 'h')
        if tur or adet != 'h' or any(a in ('hepsi', 'tum', 'tumu') for a in arg):
            _kes_hazirla(tur or 'hepsi', adet)
        else:
            _kes_sec()
    elif k in ('sec', 'secim'):
        _secim_ekrani()
    elif k == 'filtre':
        f = DURUM['filtre']
        for a in arg:   # /filtre kurumsal teslim yok · /filtre tumu
            if a in ('kurumsal', 'bireysel'):
                f['mus'] = a
            elif a in dict(F_DUR) and a:
                f['dur'] = a
            elif a in ('faturasiyok', 'yok'):
                f['fat'] = 'yok'
            elif a in ('faturasivar', 'var'):
                f['fat'] = 'var'
            elif a in ('tumu', 'hepsi', 'sifirla'):
                f.update({'mus': '', 'dur': '', 'fat': ''})
        if arg:
            _filtre_ekrana()
        _filtre_menu()
    elif k == 'durum':
        _durum()
    elif k in ('durdur', 'stop', 'dur'):
        _durdur()
    elif k in ('son', 'kesilenler'):
        _son()
    elif k == 'closepc':
        _closepc()
    elif k == 'iptal':
        r = subprocess.run(['shutdown', '/a'], stdin=subprocess.DEVNULL, capture_output=True, creationflags=0x08000000)
        yaz('✅ Kapatma iptal edildi.' if r.returncode == 0 else 'Bekleyen bir kapatma yok.')
    else:
        yaz('Bu komutu tanımıyorum.', [[('🏠 Menü', 'm:menu'), ('❓ Yardım', 'm:yardim')]])


def _dugme(veri, mesaj_id=None):
    if veri != 'm:dia':
        DURUM.pop('sifre_bekle', None)   # başka düğmeye basıldı: sıradaki düz mesaj şifre sayılmasın (ör. tarih)
    if veri.startswith('m:'):
        {'menu': _menu, 'cek': _cek_sor, 'bek': _bekleyen, 'kes': _kes_sec, 'dur': _durum, 'son': _son,
         'stop': _durdur, 'yardim': _yardim, 'filtre': _filtre_menu, 'sec': _secim_ekrani, 'dia': _dia_sor}.get(veri[2:], _menu)()
    elif veri.startswith('s:') or veri.startswith('sa:'):
        _secim_degistir(veri, mesaj_id)
    elif veri.startswith('sp:') and veri[3:].isdigit():
        _secim_ekrani(mesaj_id, int(veri[3:]))
    elif veri == 'sk':
        sec = set(DURUM.get('secim') or ())
        if not sec:
            yaz('Henüz sipariş seçmedin.', [[('☑️ Seç', 'm:sec')]])
        else:
            _kes_hazirla('hepsi', secili=sec)
    elif veri.startswith('f:'):
        p = veri.split(':')
        if len(p) == 3 and p[1] in ('mus', 'dur', 'fat'):
            DURUM['filtre'][p[1]] = p[2]
            _filtre_ekrana()
            _filtre_menu(mesaj_id)   # aynı mesaj güncellenir
    elif veri.startswith('c:'):
        p = veri.split(':')
        if len(p) == 2 and p[1] in PAZAR:
            _aralik_sor(p[1])
        elif len(p) == 3 and p[1] in PAZAR and p[2] == 'tarih':
            _tarih_sor(p[1])
        elif len(p) == 3 and p[1] in PAZAR and p[2] in ARALIK:
            _cek(p[1], p[2])
    elif veri.startswith('k:'):
        p = veri.split(':')   # k:<hepsi|kurumsal|bireysel>:<h|adet>
        _kes_hazirla(p[1] if len(p) > 1 else 'hepsi', p[2] if len(p) > 2 else 'h')
    elif veri.startswith('ko:'):
        _kes_onay(veri[3:])
    elif veri.startswith('kv:'):
        DURUM['bekleyen_onay'] = {}
        yaz('Tamam, kesim başlatılmadı.', [[('🏠 Menü', 'm:menu')]])


def _dongu():
    tanitildi = False
    while True:
        token, sohbet = _token_sohbet()
        if not token:
            time.sleep(60)   # Telegram ayarlanmamış: dakikada bir yeniden bakılır
            continue
        if not tanitildi:
            _komutlari_tanit(token)
            tanitildi = True
        try:
            v = {'timeout': 25, 'allowed_updates': json.dumps(['message', 'callback_query'])}
            if DURUM['offset'] is None:
                # Açılışta birikmiş eski mesajlar işlenmez (dün yazılmış bir komut bugün çalışmasın)
                eski = ortak._tg_istek(token, 'getUpdates', {'timeout': 0}).get('result') or []
                DURUM['offset'] = (eski[-1]['update_id'] + 1) if eski else 0
                # 03.12.2026: uygulama kapalıyken yazılmış /opendia <şifre> mesajları işlenmez ama sohbette de kalmasın
                for u in eski:
                    m = u.get('message') or {}
                    t = str(m.get('text') or '').strip().split(None, 1)
                    if str((m.get('chat') or {}).get('id')) == str(sohbet) and len(t) == 2 and \
                            t[0].split('@')[0].lstrip('/').lower() in DIA_KOMUT and t[0].startswith('/'):
                        _mesaj_sil(m.get('message_id'))
            v['offset'] = DURUM['offset']
            r = ortak._tg_istek(token, 'getUpdates', v, sure=40)
            for u in r.get('result') or []:
                DURUM['offset'] = u['update_id'] + 1
                try:
                    if u.get('callback_query'):
                        cb = u['callback_query']
                        if str(((cb.get('message') or {}).get('chat') or {}).get('id')) == str(sohbet):
                            _cevapla(token, cb['id'])
                            _dugme(str(cb.get('data') or ''), (cb.get('message') or {}).get('message_id'))
                    elif u.get('message'):
                        m = u['message']
                        if str((m.get('chat') or {}).get('id')) == str(sohbet):
                            if not _sifre_mesaji(m.get('text'), m.get('message_id')):
                                _isle(m.get('text'))
                except Exception as e:
                    yaz('⚠️ Komut işlenirken hata: %s' % str(e)[:200])
        except Exception:
            time.sleep(15)   # internet / Telegram yoksa bekleyip yeniden dener


def baslat(api):
    """api: {'mesgul', 'kuyruga', 'siparisler', 'listeBilgi', 'kesimDurum', 'durdur', 'cariAc'} işlevleri."""
    if DURUM['calisiyor']:
        return
    API.update(api)
    DURUM['calisiyor'] = True
    threading.Thread(target=_dongu, daemon=True).start()
