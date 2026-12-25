# WaweFinance for DİA: Windows'a taşıma rehberi

Bu dosya, Windows bilgisayardaki Claude Code oturumunun işe başlayacağı yerdir. Mac'teki uygulama
16–22 Ekim 2026 arasında yazıldı ve canlı kullanıldı; paket 30.10.2026'da güncellendi.
**Önce 7. bölümü oku:** 22 Ekim'den sonra eklenenler (N11, Appwrite eşitlemesi, site, resim ekleme düzeltmeleri) orada.
Karar (28.10.2026): uygulama Windows'a **aynı yöntemle** (DİA'nın ekranını otomatik kullanarak) taşınacak; DİA web servisi
(API) yolu konuşuldu, şimdilik seçilmedi. Aşağıda **ne yaptığı**, **DİA'da öğrenilen her tuhaflık**
ve **Windows'ta nasıl kurulacağı** var.

**30.10.2026: Windows sürümü yazıldı, `windows\` klasöründe (8. bölüm).** Mac'te yazıldı, Windows'ta hiç çalıştırılmadı.
DİA'ya dokunmayan kısımlar Mac'te gerçek kayıtlarla denendi. DİA'yı kullanan kısım ilk kurulumda ölçüm ve düzeltme isteyecek.

Windows'taki Claude'a ilk mesaj olarak şunu yazın:
> "Masaüstündeki WaweFinance Windows Paketi klasöründeki WINDOWS_TASIMA.md dosyasını oku. Windows sürümü windows klasöründe hazır; 8. bölümden başla."

---

## 0. Kullanıcının kuralları (Mac'te de geçerliydi, aynen uyulacak)

- **Türkçe konuş**, sade anlat. Kullanıcı teknik ayrıntı değil sonuç ister.
- **DİA'ya haber vermeden dokunma.** DİA'da tıklayan ya da yazan her denemeden önce ne yapılacağını söyle ve onay al.
  Sadece okuyan kontroller (ekran görüntüsü, erişilebilirlik okuma) serbest.
- **Yazıcıya asla bir şey gönderme.** Yazdırmayı kullanıcı kendisi yapar. Testlerde sadece PDF dosyası üret.
- **API şifrelerini** (Trendyol satıcı ID / API key / secret, Hepsiburada merchantId / servis anahtarı / kullanıcı adı)
  hiçbir dosyaya yazma, ekrana basma. Windows Kimlik Bilgisi Yöneticisi'nde (`keyring`) dursun, kullanıcı uygulamadan girsin.
- **Faturaları Trendyol'a/Hepsiburada'ya yükleme.** E-arşivi kullanıcı DİA'dan gönderiyor.
- **Kurumsal (e-fatura) siparişler** ve **iade/talep açılmış** siparişler kilitli: uygulama kesmez.
- E-Fatura sorusuna ("Bu cari E-Fatura sistemine kayıtlı değil…") **her zaman Evet**.
- Aynı isimde birden fazla cari kart varsa **en yüksek cari kodlu** olan seçilir. Önce e-posta eşleşmesi aranır.
- Yanlış fatura kesmektense **dur**: G. Toplam tutmazsa, cari emin değilse, tanınmayan soru gelirse kaydetmeden dur.

## 1. Uygulama ne yapıyor

1. **Sipariş çek:** Trendyol, Hepsiburada ve N11 API'sinden teslim edilen siparişleri çeker
   (`kaynak_mac/trendyol_cek.py`, `kaynak_mac/hepsiburada_cek.py`, `kaynak_mac/n11_cek.py`, saf Python). Liste penceresinde gösterir.
   Filtreler: durum, faturası var/yok, bireysel/kurumsal. Kesilenler kilitli.
2. **Kes:** Seçilen siparişler için DİA'da (DIAApp3, Qt) sırayla şunları yapar:
   1. Cari Kart Listesi (SCF1100): İsim Ünvan filtresine adı yaz, Enter. Sonuçlardan e-postası eşleşen satırı seç.
   2. Sol panel **Fatura → 2 Satış → 1 Perakende Satış (2)** → fatura ekranı (SCF2201).
   3. E-Fatura sorusu → **Evet**.
   4. Fatura No alanını temizle, `E` yaz, **F1** → DİA sıradaki ETC2026… numarasını verir. **F1'e iki kez basma** (numara atlar).
   5. Kalemler: Kodu hücresi → stok kodu, Tab, miktar, Tab, birim fiyat (virgüllü), Tab.
      - Bedenli ürünlerde "[SCF2010] Varyant Miktar Girişi" açılır: beden sütununa adet, sonra Ekle.
      - Çok ürünlüde yeni satır için önceki satırın Döviz hücresine tıklayıp iki kez Enter.
      - Gerekirse **İndirim & Masraflar** sekmesinde "G.Toplamı Eşitle".
   6. **G. Toplam'ı doğrula** (Trendyol/HB tutarıyla). Tutmazsa KAYDETMEDEN dur.
   7. **3 Diğer** sekmesi → Kargo Firması:
      - Trendyol Express: `t` + Enter.
      - Aras: `ar` + Enter.
      - HepsiJET: `hepsi` + Enter.
      - Sürat: `sür` + Enter.

      Sonra Gönderim Tarihi'ne sipariş tarihini yaz.
   8. **Kaydet** → ödeme ekranı (SCF4200) → **Kaydet** → bilgi uyarılarına **Tamam**. Kayıt onayı durum çubuğundaki
      "«fiş no» fiş nolu «Fatura» eklenmiştir" mesajından alınır.
   9. `kesilenler.json`'a yaz (sipariş no → fatura no). **Aynı sipariş ikinci kez kesilmez.**
3. **Kesilenleri yazdır:**
   - Tarih aralığı / son kesim seçilir, liste önizlenir.
   - A4'e iki sütun × 57 = 114 fatura sığacak şekilde PDF'e dönüştürülür ve Masaüstü\Kesilen Fatura Raporları\yıl\Ay adı klasörüne kaydedilir.
   - "Yazdır…" PDF'i açar, yazdırmayı kullanıcı yapar.
4. **Stok kartına toplu resim ekleme** (SCF2300 → Değiştir → resim ekranı). Bu az kullanılıyor; en sona bırakın.
5. Diğer özellikler:
   - Sağ tık menüsü: kilidi aç, elle kesildi işaretle, stok kodu kilidini kaldır.
   - Stok çevirileri (`eslestirme.json`).
   - DİA'nın tanımadığı stok kodlarını hatırlama (`bilinmeyen_stok.json`).
   - Esc ile durdurma.
   - Kesim sırasında bilgisayarın uyumasını engelleme.

Mac sürümünün tamamı `kaynak_mac/dia_fatura.js` içinde. JXA ile yazıldı, mantığın referansı bu dosya; yorumlar Türkçe ve
her düzeltmenin nedenini anlatıyor. Arayüz sayfası (HTML+JS) bu dosyadaki `PENCERE_HTML` değişkeninde.

## 2. Windows'ta önerilen yapı

Tek dil: **Python 3**. Fetcher'lar zaten Python.

| Mac'teki parça | Windows karşılığı |
|---|---|
| JXA + System Events erişilebilirlik | `pywinauto` (backend="uia") ya da `uiautomation` paketi. DİA'nın Windows istemcisi de Qt; önce neyi gösterip neyi göstermediğini ölç |
| CGEvent gerçek fare tıklaması | `SendInput` (pywinauto.mouse / `pyautogui`). Qt'de sentetik "click" çoğu zaman çalışmıyordu, **gerçek tıklama** gerekiyordu |
| `keystroke` / `keyCode` | `pywinauto.keyboard.send_keys` (Türkçe karakterleri test et) |
| WKWebView pencere + `window.webkit.messageHandlers.df.postMessage` | `pywebview` (Edge WebView2). Sayfa JS'inde `gonder(m)` fonksiyonunu `window.pywebview.api.mesaj(m)` çağıracak şekilde değiştir; Python → sayfa için `window.evaluate_js` |
| Anahtar Zinciri (`security`) | `keyring` (Windows Credential Manager). Fetcher'lardaki `anahtar()` fonksiyonu değişecek |
| PDF (WKWebView yazdırma, `pdf_yap.js`) | Edge headless: `msedge --headless --print-to-pdf=<pdf> <html>` (`raporHtml` çıktısı aynı kalır; ölçüler pt) |
| `caffeinate` | `SetThreadExecutionState(ES_CONTINUOUS \| ES_SYSTEM_REQUIRED \| ES_DISPLAY_REQUIRED)` |
| Esc dinleme (NSEvent) | `keyboard` / `pynput` global hook |
| `~/Library/Application Support/DIA Fatura` | `%APPDATA%\DIA Fatura` (`veri\` klasöründeki dosyalar buraya) |
| Masaüstü kayıt dosyası | `%USERPROFILE%\Desktop\DİA Fatura Kayıtları.txt`. **Her satırı anında yaz** (uygulama yarıda kapatılsa da adımlar kalsın) |

Kurulum: tek klasör + `python` ile çalışan bir başlatıcı (`.bat` ya da `pythonw`). Gerekirse daha sonra PyInstaller ile .exe yapılır.
**Mac'teki gibi:** başlatıcıyı bir kez kur, mantığı ayrı bir dosyada tut; güncelleme = sadece o dosyayı değiştirmek.

## 3. DİA'da öğrenilen tuhaflıklar (Windows'ta da büyük ihtimalle olur, baştan hazırlıklı ol)

Mac'te bunların hepsi canlı kesimde görüldü ve tek tek çözüldü. Ayrıntısı ve tarihleri `dia_fatura.js` yorumlarında.

1. **Erişilebilirlik ağacı bayat kalıyor.**
   - DİA ekranı değiştirdiğinde ağaç çoğu zaman güncellenmiyor: alan görünüyor ama ağaçta yok, ya da eski değeri gösteriyor.
   - Mac'te çare: başka bir uygulamayı öne alıp DİA'yı tekrar öne almak (`agacTazele`).
   - **Ekran noktasından okuma** (hit-test, `AXUIElementCopyElementAtPosition`) çoğu zaman taze. Windows'ta UIA `ElementFromPoint` karşılığı.
2. **Eleman sırası değişiyor.** Kardeş elemanların indeksine güvenme; ad / konum / rol ile doğrula.
3. **Düğmeler ağaçtan düşüyor** (Kaydet, Evet, Ekle, Tamam), ya da basılıyor ama DİA tepki vermiyor. Sırayla şunları dene, her birinden sonra ekranın değişmesini bekle:
   1. Erişilebilirlik basışı.
   2. Düğmenin ekrandaki yerine **gerçek fare tıklaması**.
   3. DİA kısayolu: F2 = Kaydet, F3 = Vazgeç, F12 = Diğer.

   Evet görünmüyorsa Hayır'ın solundadır.
4. **Cari arama filtresi:**
   - İsim Ünvan filtre hücresine **çift tıkla**: düzenleyici o hücrede açılır, eski yazı seçili gelir ve yeni yazı yerine geçer.
   - Tek tıkla bazen yazı başka hücreye gidiyordu. DİA her Enter'dan sonra seçili hücreyi bir sağa kaydırıyor.
   - Enter'dan sonra filtreyi ekrandan oku. Başka bir filtre hücresinde yazı varsa satırın solundaki **kırmızı çöp kutusu** hepsini temizler.
   - Temizleyince tüm cari listesi yüklenir, **DİA bir süre meşgul**; o sırada yazılanlar kaybolur, bekle.
   - "İmleç nerede" sorgusu yavaş ve yanlıştı, kullanma.
5. **Sonuç tablosu geç güncelleniyor:**
   - Ekranda doğru cari varken ağaç 14 sn'den uzun anlamsız satır gösterdi.
   - "Cari yok" demeden önce ağacı tazele, satıra tıklayıp yeniden oku.
   - Yine yoksa siparişi bir kez daha baştan ara, sonra atla. Cari gerçekten yoksa sipariş **atlanır**, kesim durmaz.
6. **E-Fatura sorusu** bazen geç geliyor (modal, tuşları yutar), bazen metni boş geliyor. Her adımdan önce kontrol et.
   Kalemlerden ÖNCE gelen Evet/Hayır sorusu E-Fatura sorusudur.
7. **Kargo alanı** yazılan harfleri bir süre gösteriyor ("HEPSİ"); tam adı (HEPSİJET) bekle, ekrandan da oku.
8. **Durum çubuğu herkesin mesajını gösteriyor** (algan, MEŞİN gibi diğer DİA kullanıcıları). Kendi kullanıcının (`[diadestek]`)
   mesajına bak. Kayıt onayı için kayıttan sonra gelen uyarılardaki "Fatura Kaydedilmiştir" ve ekranların hatasız kapanması da sayılır.
9. **Zararsız uyarılar** (Tamam ile kapat):
   - "… fiş numarası kullanıldığından … fiş numarası verilmiştir" (başka kullanıcı aynı anda fiş açınca)
   - "mükerrer belge no kaydedildi"
   - "Fatura Kaydedilmiştir"
10. **DİA oturumu süreli**:
    - Durum çubuğunda "Diadestek N dakika sonra kapanacak" yazar. Kapanınca ekran bilgisi gelmez.
    - Kesim başlarken süre yetmiyorsa uyar.
11. **Arkada açık kalmış "Fatura" sekmesi** varsa başlama. Yarım kalan bir faturadır; kullanıcı Vazgeç ile kapatsın.
    Vazgeç → "kaydetmeden çıkmak istediğinizden emin misiniz?" → **Tamam** = kaydetmeden kapatır.
12. **Tutarlar:** 1000 üstü tutarlarda DİA binlik ayırıcı olarak **boşluk** yazıyor ("3 447,50").
13. **İsimlerde çift boşluk** (Trendyol'dan "MUSA  YILMAZ" geliyor). Tek boşluğa indir.
    Mac'te çift boşluk nokta oluyordu; Windows'ta da metni temizle.
14. Bedenli üründen sonra alt sekme **Varyant**'a geçiyor. İndirim yapmadan önce **İndirim & Masraflar** sekmesini aç.

## 4. Aşama aşama plan (her aşama sonunda kullanıcıya göster, DİA'da denemeden önce onay al)

1. **Kurulum ve veri:**
   - Python, `pywebview`, `pywinauto`, `keyring` kur.
   - `veri\` dosyalarını `%APPDATA%\DIA Fatura`'ya kopyala.
   - Fetcher'ları `keyring`'e çevir; kullanıcı şifreleri uygulamanın Ayarlar ekranından girsin.
   - Sipariş çekmeyi dene (sadece okur, DİA'ya dokunmaz).
2. **Arayüz:** `PENCERE_HTML` sayfasını `pywebview` ile aç (liste, filtreler, takvim, sağ tık, yazdırma ekranı). DİA'ya dokunmaz.
3. **DİA'yı tanı (sadece okuma):**
   - UIA ile Cari Kart Listesi, fatura ekranı ve ödeme ekranı ağacını dök.
   - Hangi alanlar ve düğmeler görünüyor, ekran noktasından okuma çalışıyor mu, bak. Ekran noktaları Windows'ta farklı: yeniden ölç (bkz. `var P = {…}`).
4. **Cari arama:** Teşhis yöntemi:
   - Gerçek arama kodunu çalıştır, fatura menüsüne tıklamadan HEMEN ÖNCE kendiliğinden dursun.
   - Her tıklama ve yazma kaydedilsin, her adımda ekran görüntüsü alınsın.

   Onaylı.
5. **Fatura doldurma**, kaydetmeden. Sonunda Vazgeç → Tamam ile kaydetmeden kapat. Onaylı.
6. **Kaydetme:** kullanıcı izliyor, tek siparişle.
7. Sonra çoklu kesim, yazdırma PDF'i, resim ekleme.

## 5. Mac ve Windows birlikte kullanılacaksa

`kesilenler.json` aynı siparişin iki kez kesilmesini engelleyen kayıt. **26.10.2026'dan beri ortak kayıt Appwrite'ta**
(7. bölüm): uygulama sipariş çekmeden ve kesimden önce Appwrite'taki kesilenleri yerel dosyaya ekliyor, her kesimi de
Appwrite'a gönderiyor. Windows sürümü de aynısını yapmalı; o zaman iki bilgisayar birbirinin kestiğini görür.
İnternet yokken kontrol yalnız yerel dosyaya dayanır; Windows sürümü bu eşitleme çalışana kadar Mac'le aynı anda fatura kesmesin.

## 6. Pakette ne var

- `kaynak_mac/dia_fatura.js`: Mac uygulamasının tamamı (mantık + arayüz sayfası). Referans.
- `kaynak_mac/trendyol_cek.py`, `kaynak_mac/hepsiburada_cek.py`, `kaynak_mac/n11_cek.py`: sipariş çekme. `anahtar()` fonksiyonu Windows'ta `keyring`'e çevrilecek.
- `kaynak_mac/appwrite_gonder.py`: Appwrite eşitlemesi (7. bölüm). `fcntl` Windows'ta yok (`msvcrt`/`portalocker`), anahtar `keyring`'e.
- `kaynak_mac/kayitlar_sitesi/index.html`: faturaları gösteren site (Appwrite Sites). Windows'a taşınacak bir şey yok, sadece referans.
- `MAC_SOHBET_DOKUMU.zip`: 28–29 Ekim'deki son Mac sohbetinin tam dökümü (resim ekleme düzeltmeleri, Windows kararı).
- `eski_22ekim/`: paketin 22 Ekim hali (karşılaştırmak için; kullanma).
- `kaynak_mac/pdf_yap.js`, `kaynak_mac/baslatici.js`: Mac'e özel; nasıl çalıştıklarını görmek için.
- `veri/`:
  - `kesilenler.json`: 30.10.2026'ya kadar kesilen faturalar; **mutlaka taşınmalı** (Appwrite'ta da var).
  - `kesilenler_acilan.json`, `eslestirme.json` (stok kodu çevirileri), `bilinmeyen_stok.json`,
    `yazdirilanlar.json`, `resimler.json`, `ayarlar.json`.
- Pakette **şifre yok**. API bilgileri Windows'ta yeniden girilecek.

## 7. 22 Ekim'den sonra eklenenler (Mac'te canlı)

- **N11** (23.10): `n11_cek.py`. Anahtar Zinciri servisi "DIA Fatura N11" (appKey, appSecret). Kalem tutarı iki ayrı alandan
  hesaplanıp karşılaştırılıyor; tutmazsa sipariş "sorunlu", kesilmez. Ayrıntı dosyanın başındaki yorumda.
- **Appwrite eşitlemesi** (26.10): ana kayıt Appwrite TablesDB, `kesilenler.json` onun yerel kopyası.
  - Uygulama her değişikliği `appwrite_sira\` altına ayrı bir JSON dosyası olarak bırakır; `appwrite_gonder.py` gönderip siler.
    İnternet yoksa dosyalar bekler, uygulama açıkken dakikada bir yeniden denenir.
  - Açılışta, sipariş çekmeden ve kesimden önce `appwrite_gonder.py cek` ile Appwrite'taki kayıtlar yerel dosyaya eklenir.
  - API anahtarı Anahtar Zinciri'nde ("DIA Fatura Appwrite" / "anahtar") → Windows'ta `keyring`. Kullanıcı yeniden girecek.
  - Her kayıtta `bilgisayar` / `macKullanici` alanı var (hangi bilgisayardan kesildi). Windows'ta bilgisayar adı ve
    Windows kullanıcı adı yazılsın; sitede görünüyor.
- **Site** (WaweFinance for DİA, https://dia-fatura.appwrite.network): faturaları canlı gösteriyor (Appwrite Realtime),
  "Sistem durumu" sayfası (`aktivite`, `cevrimici` tabloları). Kural: değişiklik önce yerelde denenir, kullanıcı
  "canlıya çıkar" deyince yayınlanır.
- **Temalar**: uygulama penceresinde site temaları (varsayılan Siyah; eski mor temalar "Eski temalar" altında).
- `excel_oku.py`: kodda Excel'den sipariş okumak için çağrılıyor ama Mac klasöründe de yok. Kullanıcıya sor.

### Resim ekleme (28.10'da yeniden düzenlendi; kullanıcı sık kullanmaya başladı)

Kullanıcının şikâyetleri ve çözümleri, Windows'ta da aynen uygulanmalı:
- **Daha bitmeden "bitti" diyordu.** Kayıttan sonra DİA listeyi yeniliyor; o anda tablo boş/yarım okunuyordu.
  Çözüm: kısa/boş okumada bekleyip yeniden oku; kaydırınca DİA geç çiziyorsa hemen "liste bitti" deme;
  "resimsiz kart kalmadı" demeden önce 2 sn bekleyip listeyi **baştan bir kez daha tara**.
- **Tek kartta hata bütün işi durduruyordu** ("Kaydet bulunamadı", "satır seçilemedi"). Çözüm: kaydetmeden Vazgeç ile listeye dön,
  kartı bir kez daha dene, yine olmazsa atla ve sonda "Eklenemeyen kartlar" olarak listele. Tanınmayan pencere çıkarsa dokunma, dur.
  Üst üste 3 hatada dur.
- **İsim kontrolü yoktu** (sadece filtreye güveniliyordu). Çözüm:
  - Filtresiz listede başlatma.
  - Kart açılınca filtredeki her kelime kartın bir metin alanında geçmeli. Kartın adı **Açıklama** alanında
    (Stok Kodu'nun yanındaki adsız metin kutusu, ör. "M10*100 İNOX İMBUS CİVATA"). Geçmiyorsa dokunmadan Vazgeç.
  - İlk 3 kart uymazsa dur (filtre isim sütununda değil ya da alan okunamıyor).
- **Resim yüklenmeden kart kaydediliyordu.** Çözüm: Resim Listeleme ekranında sayaç "1 / 1" olmalı; stok kartına dönünce
  sağdaki **Resim kutusunda resim görünmeden kartı kaydetme** (12 sn bekle, görünmezse kaydetmeden çık, kartı yeniden dene).
  Resim kutusu erişilebilirlikte boş/dolu ayırt etmiyor (Mac'te AXImage, değer yok; Qt kimliği `...page_Genel1.lbl_Resim`).
  Mac'te DİA penceresinin o bölgesinin görüntüsü alınıp koyu nokta sayıldı: boş kutu düz beyaz, resimli kutuda 361 örnekten ~90 koyu.
  Windows'ta da pencere görüntüsünden (ör. `PrintWindow` / `mss`) aynısı yapılabilir.
- Uygulamanın kendi bastığı Esc, kullanıcının "durdur" Esc'i sanılmamalı.
- Mac kodunda ilgili yer: `dia_fatura.js` içinde "stok kartlarına toplu resim ekleme" bölümü
  (`rSiradakiniSec`, `kartaResimEkle`, `rIsimUyar`, `rResimGorunuyor`, `rListeyeDon`, `resimEkleBaslat`).

## 8. Windows sürümü (30.10.2026, `windows\` klasörü)

Mac'teki uygulamanın tamamı Python'a aktarıldı. 2. bölümdeki önerilen yapı kullanıldı: pywebview, pywinauto (UIA), keyring, SendInput, Edge headless PDF.
Mac'te yazıldı; **Windows'ta ve Windows'taki DİA'da hiç çalıştırılmadı.**

### Dosyalar

| Dosya | Ne |
|---|---|
| `uygulama.pyw` | Pencere ve komutlar (Mac'teki `pencereAdimIc`, `pencereKes`, `resimEkleBaslat`, `pazarAyarlari`...) |
| `arayuz.html`, `temalar.json` | Arayüz. Mac'teki `PENCERE_HTML` olduğu gibi çıkarıldı; yalnızca `gonder()` köprüsü değişti |
| `ortak.py` | DİA'ya dokunmayan her şey: sipariş okuma (`coz`), tutarlar, kesilenler, Appwrite sırası, PDF raporu, günlük, şifreler |
| `dia_ekran.py` | DİA'yı okuma/kullanma katmanı. Mac adlarıyla aynı işlevler: `pencere`, `tara`, `bul`, `tikla`, `yaz`, `tus`, `nokta_degeri`... |
| `fatura.py` | `doldur()` / `kaydet()`, Mac kodundan satır satır aktarıldı |
| `resim.py` | Stok kartına toplu resim ekleme. Mac'teki 28–29.10 düzeltmelerinin hepsi içinde |
| `kesif.py` | DİA'yı tanıma ve ekran noktalarını ölçme aracı. Yalnızca okur, tıklamaz |
| `noktalar.json` | Ekran noktaları. Boş gelir; ölçülenler `%APPDATA%\DIA Fatura\noktalar.json`'a yazılır |
| `trendyol_cek.py`, `hepsiburada_cek.py`, `n11_cek.py`, `appwrite_gonder.py` | Mac'tekilerin aynısı. Tek fark: şifreler Windows'ta keyring'den okunuyor; `appwrite_gonder.py` için kilit ve klasör değişti. Mac'te de aynen çalışır |
| `KUR.bat`, `BASLAT.bat`, `gereksinimler.txt` | Kurulum (Python paketleri, `veri\` kopyası, masaüstü kısayolu) ve başlatma |

### Neler denendi (Mac'te)

- `coz()`: Mac uygulamasının çıktısıyla birebir aynı. Dört örnek siparişle denendi: tek satırlı, çok ürünlü + eşitle, bedenli, indirimli.
- Gerçek kayıtlar okundu: kesilenler listesi (393 kayıt, "son kesim" işareti), yazdırma arşivi, rapor HTML'i (130 satır → 2 sayfa),
  resim raporu, tema ile pencere HTML'i.
- Arayüz köprüsü tarayıcıda denendi: Çek, Resimler ve Kes düğmeleri doğru komutları gönderiyor, sipariş listesi tabloya düşüyor.
- Bütün dosyalar sözdizimi ve tanımsız ad denetiminden geçti.

### Windows'ta ilk kurulum

1. Python 3.11+ (python.org, "Add python.exe to PATH" işaretli). Sonra `KUR.bat`.
   Bu adım paketleri kurar, `veri\` dosyalarını `%APPDATA%\DIA Fatura`'ya kopyalar ve masaüstü kısayolunu oluşturur.
2. Uygulamayı açın. **Ayarlar** düğmesine Trendyol / Hepsiburada / N11 seçiliyken basıp şifreleri girin.
   Appwrite anahtarı girilmemişse uygulama pazaryeri şifrelerinden sonra onu da sorar. Anahtar Mac'teki Anahtar Zinciri'nde
   ("DIA Fatura Appwrite") ya da Appwrite konsolunda.
3. Sipariş çekmeyi deneyin. DİA'ya dokunmaz.
4. **DİA'yı tanıma (Claude ile, yalnızca okuma):**
   - `python kesif.py pencereler`: DİA'nın pencere başlıkları.
     Mac'te her ekran ayrı pencereydi ("DİA - [SCF1100] Cari Kart Listesi"). Windows'ta tek pencere olabilir; o zaman `dia_ekran.pencere()` düzeltilir.
   - `python kesif.py agac SCF1100` (ve fatura ekranı, ödeme ekranı, stok kartı, resim ekranı için):
     DİA'nın UIA ağacı masaüstüne dökülür. Şunlara bakılır:
     - Rol eşlemesi (`dia_ekran.ROL`).
     - Düğme adları ("[F2] Kaydet" açıklamada mı, adda mı).
     - Tablo yapısı (`tablo_hucreleri`).
     - "Fatura No" alanının adı ve "Stok Kodu" alanının adı.
5. **Ekran noktaları:** `python kesif.py eksik` hangi noktaların ölçülmesi gerektiğini açıklamasıyla listeler.
   Her biri için `python kesif.py nokta <ad>` komutunu çalıştırın, fareyi yerine götürüp F8'e basın.
   Ayrıca şunlar var: `kesif.py filtreler`, `kesif.py satir`, `kesif.py beden`.
   Hepsi bitince `python kesif.py olculdu`. O zamana kadar uygulama fatura **kesmez** (uyarı verir).
6. **İlk kesim:** tek sipariş, DİA'yı izleyerek. Önce mümkünse test şirketinde.
   Sorun çıkarsa Masaüstü\DİA Fatura Kayıtları.txt'ye bakın; beklenmeyen hatalarda tam hata metni oraya yazılır.
7. Resim ekleme: Stok-Malzeme Listesi'ni ürün adıyla filtreleyip **Resimler → Eklemeyi başlat**. Önce 2–3 kartlık küçük bir grupla deneyin.

### Bilinen belirsizlikler (DİA görülmeden yazıldığı için)

- **Pencere başlıkları.** `R_*` desenleri ve `SCF1100`, `SCF2201`, `SCF4200`, `SCF2010`, `^Uyarı`, `^Hata`.
  Windows dosya penceresinin başlığı "Aç" olabilir (`resim.R_DOSYA`).
- **Ağaçta görünmeyen kısımlar.** Qt'nin Windows'ta erişilebilirlikte neyi gösterdiği bilinmiyor:
  - tablo hücreleri adda mı değerde mi,
  - filtre satırı ayrı tablo mu,
  - düğme açıklamaları.
- **Kısayollar.** Fatura No temizleme Mac'te ⌘A + Backspace idi, burada Ctrl+A + Backspace. F1/F2/F3 aynı.
- **Ağacı tazeleme.** Mac'te DİA'yı arkaya alıp öne getirmek bayat ağacı düzeltiyordu (`agac_tazele`). Windows'ta gerekip gerekmediği bilinmiyor.
- **Resim kutusu.** Boş/dolu kontrolü ekran görüntüsüyle yapılıyor (Pillow ImageGrab). DİA önde ve görünür olmalı.
- **Uygulama içi soru pencereleri.** Mac'teki özel düğmeler ("Kes", "Sıradan git") Windows'ta Tamam/İptal ve Evet/Hayır/İptal oldu.
  Metinde hangisinin ne olduğu yazıyor.
