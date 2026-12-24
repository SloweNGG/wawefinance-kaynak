// DİA (DIAApp3) Trendyol e-arşiv fatura otomasyonu
//
// Uygulama olarak (çift tık): siparişleri yapıştır → onayla → sırayla keser.
// Komut satırından:
//   osascript -l JavaScript dia_fatura.js coz <dosya>      siparişleri çözüp gösterir, DİA'ya dokunmaz
//   osascript -l JavaScript dia_fatura.js toplu <dosya>    dosyadaki siparişleri sırayla keser
//   osascript -l JavaScript dia_fatura.js doldur '<json>'  tek faturayı doldurur, kaydetmez
//   osascript -l JavaScript dia_fatura.js kaydet           açık faturayı kaydeder
//
// Sipariş biçimi (aralarında boş satır olabilir de olmayabilir de):
//   İdris Ağacan
//   Stok Kodu: YKV20151
//   Fiyat: ₺281,99
//   Tarih: 13.10.2026
//   Adet: 1
//   Kargo: Trendyol Express
// ya da tek satırda: İdris Ağacan; YKV20151; 1; 281,99; Trendyol Express; 13.10.2026
//
// Başlamadan önce DİA tam ekran açık ve Cari Kart Listesi (SCF1100) ekranında olmalı.
ObjC.import('CoreGraphics');
ObjC.import('Foundation');
ObjC.import('ApplicationServices');

var se = Application('System Events');
var dia = se.processes.byName('DIAApp3');
var log = [];
var DURDUR_ISTENDI = false;
// Adım süreleri (hız ölçümü): olc('ad') bir önceki çağrıdan bu yana geçen süreyi kaydeder
var OLCUM = { t: 0, adimlar: [] };
function olcBasla() { OLCUM = { t: Date.now(), adimlar: [] }; }
function olc(ad) { var n = Date.now(); OLCUM.adimlar.push(ad + ' ' + ((n - OLCUM.t) / 1000).toFixed(1)); OLCUM.t = n; }
var SON = {};          // son faturanın numaraları (pencerede göstermek için)
var KLASOR = $.NSHomeDirectory().js + '/Library/Application Support/DIA Fatura';

function s(f) { try { return f(); } catch (e) { return null; } }
function hata(m) { throw new Error(m); }
// Cari DİA'da yok: henüz DİA'da hiçbir şey açılmadı (yalnızca liste araması yapıldı), bu sipariş atlanıp sıradakine geçilebilir.
function cariYok(m) { var e = new Error(m); e.atlanabilir = true; throw e; }
ObjC.import('AppKit');
// Kaydın yapıldığı bilgisayar (kullanıcı isteği 28.10.2026): sitede faturanın hangi bilgisayardan eklendiği görünsün
var BILGISAYAR = s(function () { return ObjC.unwrap($.NSHost.currentHost.localizedName); }) || '';
var MAC_KULLANICI = s(function () { return ObjC.unwrap($.NSFullUserName()); }) || '';
// Öndeki uygulama System Events'ten sorulur: NSWorkspace.frontmostApplication, betik uzun süre çalışırken
// (çalışma döngüsü dönmediği için) eski değeri döndürebiliyor (20.10.2026'da görüldü: DİA öndeyken "Finder").
function diaOnde() { return !!s(function () { return dia.frontmost(); }); }   // ~7 ms
function front() { return s(function () { return se.processes.whose({ frontmost: true })[0].name(); }) || '?'; }

// ---------- klavye / fare ----------
// Her tuş ve tıklamadan önce DİA'yı öne getirir; gelmezse durur.
function one() {
  for (var i = 0; i < 4 && !diaOnde(); i++) {
    // Uygulamanın kendi penceresi öne geçmişse gizle
    if (front() === 'DİA Fatura') {
      DURDUR_ISTENDI = true;   // kullanıcı kesim sırasında pencereyi öne aldı: bu fatura bitince dur
      s(function () { se.processes.byName('DİA Fatura').visible = false; });
    }
    if (i < 2) dia.frontmost = true;
    else if (i === 2) s(function () {   // yedek yöntem: macOS'a DİA'yı doğrudan etkinleştir dedir
      var ap = $.NSRunningApplication.runningApplicationsWithBundleIdentifier('tr.com.dia.diaapp3_arm64.client');
      if (ap.count) ap.objectAtIndex(0).activateWithOptions($.NSApplicationActivateIgnoringOtherApps | $.NSApplicationActivateAllWindows);
      delay(0.5);
    });
    else s(function () { var ca = Application.currentApplication(); ca.includeStandardAdditions = true; ca.doShellScript('/usr/bin/open -b tr.com.dia.diaapp3_arm64.client'); for (var w = 0; w < 10 && !diaOnde(); w++) delay(0.2); });   // LaunchServices ile (arka plandan da çalışıyor)
    delay(0.6);
  }
  for (var w2 = 0; w2 < 5 && !diaOnde(); w2++) delay(0.2);
  if (!diaOnde()) hata('DİA öne gelmedi (önde: ' + front() + ')');
}
// macOS "çift boşlukla nokta ekle" özelliği iki boşluğu ". " yapıyor ("MUSA  YILMAZ" → "MUSA. YILMAZ"): hiçbir zaman çift boşluk yazma
function yaz(t) { one(); se.keystroke(String(t).replace(/ {2,}/g, ' ')); delay(0.2); }
function tus(k, mod) { one(); if (mod) se.keyCode(k, { using: mod }); else se.keyCode(k); delay(0.2); }
function tikla(x, y, kez) {
  one();
  var pt = $.CGPointMake(x, y);
  for (var i = 1; i <= (kez || 1); i++) {
    var d = $.CGEventCreateMouseEvent(null, $.kCGEventLeftMouseDown, pt, $.kCGMouseButtonLeft);
    $.CGEventSetIntegerValueField(d, $.kCGMouseEventClickState, i); $.CGEventPost($.kCGHIDEventTap, d);
    delay(0.03);
    var u = $.CGEventCreateMouseEvent(null, $.kCGEventLeftMouseUp, pt, $.kCGMouseButtonLeft);
    $.CGEventSetIntegerValueField(u, $.kCGMouseEventClickState, i); $.CGEventPost($.kCGHIDEventTap, u);
    delay(0.08);
  }
  delay(0.4);
}

// ---------- erişilebilirlik ağacı ----------
function rol(c) { return s(function () { return c.role(); }); }
function ad(c) { return s(function () { return c.name(); }) || ''; }
function deger(c) { return s(function () { return c.value(); }) || ''; }
function cocuklar(e) { return s(function () { return e.uiElements(); }) || []; }
function bas(btn) { s(function () { btn.actions.byName('AXPress').perform(); }); }
function pencere(re) {
  var adlar = s(function () { return dia.windows.name(); }) || [];
  // Sıra numarasıyla değil adıyla döndür: dia.windows[i] tembel bir belirteç; bir uyarı penceresi açılıp
  // kapanınca sıra kayar ve eski belirteç başka (ya da olmayan) pencereyi gösterir.
  for (var i = 0; i < adlar.length; i++) if (re.test(adlar[i] || '')) return dia.windows.byName(adlar[i]);
  return undefined;
}
// "E-Fatura sistemine kayıtlı değil" sorusu bazen cari bilgileri dolduktan sonra, 3-5 sn geç geliyor.
// Modal olduğu için açık kalırsa bütün tuşları yutar. Görünürse Evet de; kapandığını bekle.
// Fatura açılışında (kalemler girilmeden önce) mı? Bu evrede DİA'nın sorduğu tek Evet/Hayır sorusu E-Fatura sorusu.
var KALEMLER_BASLADI = false;
function eFaturaSorusu() {
  var d = pencere(/^Uyarı/);
  if (!d) return false;
  var mt = metni(d);
  // Soru metni pencere açıldıktan biraz sonra gelebilir; 1,5 sn yokla
  for (var mb = 0; mb < 6 && !/E-Fatura sistemine kayıtlı değil/.test(mt); mb++) { delay(0.25); if (!pencere(/^Uyarı/)) return false; mt = metni(d); }
  var evet = bekleBul(d, 'evetDugmesi', function (c, r) { return r === 'AXButton' && /Evet/.test(ad(c)); }, 4);
  var evetNoktasi = null;
  if (!/E-Fatura sistemine kayıtlı değil/.test(mt)) {
    // DİA bazen bu sorunun metnini erişilebilirlikte BOŞ veriyor; yalnızca başlık "Uyarı!" okunuyor
    // (shahzad usmanov, 21.10.2026). Metin okunamıyor, düğmeler Evet + Hayır ve henüz kalem girilmediyse
    // bu E-Fatura sorusudur. Kalemlerden sonra okunamayan bir soru çıkarsa güvenli tarafta kal: dur.
    var metinYok = !mt.replace(/Uyarı!?/g, '').trim();
    var hayir = bul(d, 'hayirDugmesi', function (c, r) { return r === 'AXButton' && /Hayır/.test(ad(c)); });
    // 22.10.2026 Mertcan Doğan: metin boş, Evet düğmesi de ağaçta yok (o noktada boş eleman), yalnızca Hayır var. Ekranda
    // Evet, Hayır'ın hemen solunda (aynı boyda, ~7 pt aralıkla). Bu durumda Evet'in yerine gerçek fare tıklaması yapılır.
    if (metinYok && !evet && hayir && !KALEMLER_BASLADI) {
      var hp = s(function () { return hayir.position(); }), hb = s(function () { return hayir.size(); });
      if (hp && hb) evetNoktasi = [hp[0] - 7 - hb[0] / 2, hp[1] + hb[1] / 2];
    }
    if (!(metinYok && (evet || evetNoktasi) && hayir && !KALEMLER_BASLADI)) hata('Tanınmayan uyarı: ' + mt);
    log.push('  (uyarı metni okunamadı; fatura açılışındaki Evet/Hayır sorusu E-Fatura sorusu sayıldı)');
  }
  if (!evet && !evetNoktasi) hata('Evet düğmesi yok');
  if (evet) bas(evet);
  else { tikla(evetNoktasi[0], evetNoktasi[1]); log.push('  (Evet düğmesi ağaçta yoktu; Hayır\'ın solundaki Evet\'e fareyle tıklandı)'); }
  for (var i = 0; i < 12 && pencere(/^Uyarı/); i++) delay(0.25);
  if (pencere(/^Uyarı/) && evet) {   // erişilebilirlik basışı işlemediyse aynı düğmeye fareyle
    var ep2 = s(function () { return evet.position(); }), eb2 = s(function () { return evet.size(); });
    if (ep2 && eb2) { tikla(ep2[0] + eb2[0] / 2, ep2[1] + eb2[1] / 2); for (var i2 = 0; i2 < 12 && pencere(/^Uyarı/); i2++) delay(0.25); }
  }
  if (pencere(/^Uyarı/)) hata('E-Fatura uyarısına Evet denemedi');
  log.push('  E-Fatura uyarısı: Evet');
  delay(0.4);
  return true;
}
function bekle(re, sn) {
  for (var i = 0; i < sn * 4; i++) { var w = pencere(re); if (w) return w; delay(0.25); }
  hata('Pencere gelmedi: ' + re);
}
function metni(w) {
  var m = [];
  (function f(e) { cocuklar(e).forEach(function (c) { var r = rol(c); if (r === 'AXStaticText') m.push(deger(c) || ad(c)); else if (!ICINE_GIRME[r]) f(c); }); })(w);
  return m.join(' ').replace(/\s+/g, ' ').trim();
}

// Ağacı tek geçişte tarar, istenen elemanları toplar. Tablo ve sütunların içine
// girmez (yüzlerce boş eleman var), yavaşlığın asıl kaynağı oydu.
var ICINE_GIRME = { AXTable: 1, AXColumn: 1, AXRow: 1, AXCell: 1, AXList: 1, AXImage: 1, AXStaticText: 1 };
function tara(kok, istekler) {
  var bulunan = {}, kalan = Object.keys(istekler).length;
  (function f(e) {
    var k = cocuklar(e);
    for (var i = 0; i < k.length && kalan > 0; i++) {
      var c = k[i], r = rol(c);
      for (var anahtar in istekler) {
        if (!bulunan[anahtar] && istekler[anahtar](c, r)) { bulunan[anahtar] = c; kalan--; }
      }
      if (!ICINE_GIRME[r]) f(c);
    }
  })(kok);
  return bulunan;
}

// Yol önbelleği: bir elemanın pencere içindeki konumunu (çocuk sırası) hatırlar.
// Sonraki faturalarda tüm ağacı taramak yerine doğrudan o konuma gidilir; eleman koşulu tutmazsa yeniden taranır.
var YOL = s(function () { return jsonOku(KLASOR + '/yollar.json'); }) || {};
function yollariKaydet() { s(function () { jsonYaz(KLASOR + '/yollar.json', YOL); }); }
function bul(kok, anahtar, kosul, sadeceOnbellek) {
  var y = YOL[anahtar];
  if (y) {
    var e = kok;
    for (var i = 0; i < y.length; i++) e = e.uiElements[y[i]];   // belirteç kurar, DİA'ya sormaz
    var r = rol(e);
    if (r && kosul(e, r)) return e;
    // DİA aynı grup içindeki elemanların sırasını ekrandan ekrana değiştirebiliyor: önce aynı grubun çocuklarına bak
    if (y.length > 1) {
      var ust = kok;
      for (var u = 0; u < y.length - 1; u++) ust = ust.uiElements[y[u]];
      var kardes = cocuklar(ust);
      for (var k = 0; k < kardes.length; k++) {
        if (kosul(kardes[k], rol(kardes[k]))) { YOL[anahtar] = y.slice(0, -1).concat(k); return kardes[k]; }
      }
    }
  }
  if (sadeceOnbellek) return null;
  var sonuc = null;
  (function f(el, yol) {
    var k = cocuklar(el);
    for (var j = 0; j < k.length && !sonuc; j++) {
      var c = k[j], rr = rol(c);
      if (kosul(c, rr)) { sonuc = c; YOL[anahtar] = yol.concat(j); return; }
      if (!ICINE_GIRME[rr]) f(c, yol.concat(j));
    }
  })(kok, []);
  return sonuc;
}
// DİA'nın erişilebilirlik ağacı bazen bayatlıyor: cari değişince Qt alanları yeniden kuruyor, ağaçta
// Hesap Kodu/Ünvan/E-Posta alanları kayboluyor (ekranda görünseler de). Bu durumda ekrandaki noktaya
// doğrudan "burada ne var" diye sorulabiliyor. Verilen grupların alanını ızgara gibi tarar (~0,3 sn),
// okunan bütün metin değerlerini döndürür.
// Tek bir ekran noktasındaki elemanın değeri (ağaçtaki eleman ölüyse yedek okuma)
function noktaDegeri(x, y) {
  try {
    var app = $.AXUIElementCreateApplication(dia.unixId()), ref = Ref();
    if ($.AXUIElementCopyElementAtPosition(app, x, y, ref) !== 0) return '';
    var r = Ref();
    if ($.AXUIElementCopyAttributeValue(ref[0], $('AXValue'), r) !== 0) return '';
    var v = ObjC.unwrap(ObjC.castRefToObject(r[0]));
    return typeof v === 'string' ? v : '';
  } catch (e) { return ''; }
}
// Ekran noktasındaki hücrenin başlığı (filtre hücrelerinin metni burada). Ağaçtaki filtre satırı bayat/boş kalabiliyor;
// nokta okuması her zaman ekrandakini veriyor (22.10.2026: ağaç boş derken ekranda Cari filtresinde "Mehmet Mecit" vardı).
function noktaBasligi(x, y) {
  try {
    var app = $.AXUIElementCreateApplication(dia.unixId()), ref = Ref();
    if ($.AXUIElementCopyElementAtPosition(app, x, y, ref) !== 0) return '';
    var r = Ref();
    if ($.AXUIElementCopyAttributeValue(ref[0], $('AXTitle'), r) !== 0) return '';
    var v = ObjC.unwrap(ObjC.castRefToObject(r[0]));
    return typeof v === 'string' ? v : '';
  } catch (e) { return ''; }
}
// Filtre hücresinin metni; DİA o noktada hücre vermezse null (= okunamadı, "boş" DEĞİL). 22.10.2026 denemesinde ekranda
// "Mehmet Mecit" yazarken nokta okuması -25208 döndü: okunamamayı boş saymak gereksiz durmaya yol açardı.
function noktaHucresi(x, y) {
  try {
    var app = $.AXUIElementCreateApplication(dia.unixId()), ref = Ref();
    if ($.AXUIElementCopyElementAtPosition(app, x, y, ref) !== 0) return null;
    var rr = Ref();
    if ($.AXUIElementCopyAttributeValue(ref[0], $('AXRole'), rr) !== 0 || ObjC.unwrap(ObjC.castRefToObject(rr[0])) !== 'AXCell') return null;
    var r = Ref();
    if ($.AXUIElementCopyAttributeValue(ref[0], $('AXTitle'), r) !== 0) return '';
    var v = ObjC.unwrap(ObjC.castRefToObject(r[0]));
    return typeof v === 'string' ? v : '';
  } catch (e) { return null; }
}
// DİA'da oturum açan kullanıcı (sağ üstteki "diadestek@tahircoskunyapi" → "diadestek"); okunamazsa ''
var DIA_KULLANICI = null;
function diaKullanici() {
  if (DIA_KULLANICI === null) {
    var t = (s(function () { return pencere(/^DİA/).staticTexts.value(); }) || []).filter(function (x) { return /^[^@\s]+@\S+$/.test(String(x || '').trim()); })[0];
    DIA_KULLANICI = t ? String(t).trim().split('@')[0].toLocaleLowerCase('tr') : '';
  }
  return DIA_KULLANICI;
}
function filtreSatiriOku() {   // İsim Ünvan dışındaki filtre hücreleri: dolu olanlar ve kaç hücrenin okunabildiği
  var dolu = [], okunan = 0;
  P.digerFiltreX.forEach(function (x) { var t = noktaHucresi(x, P.unvanFiltre[1]); if (t !== null) okunan++; if (t && t.trim()) dolu.push(t.trim()); });
  return { dolu: dolu, okunan: okunan };
}
function digerFiltreler() {   // okunabilen ve dolu olan diğer filtre hücreleri
  var dolu = [];
  P.digerFiltreX.forEach(function (x) { var t = noktaHucresi(x, P.unvanFiltre[1]); if (t && t.trim()) dolu.push(t.trim()); });
  return dolu;
}
function noktaDegerleri(gruplar) {
  var sonuc = {};
  try {
    var app = $.AXUIElementCreateApplication(dia.unixId());
    gruplar.forEach(function (g) {
      var p = s(function () { return g.position(); }), b = s(function () { return g.size(); });
      if (!p || !b) return;
      for (var y = p[1] + 4; y < p[1] + b[1]; y += 9) for (var x = p[0] + 20; x < p[0] + b[0]; x += 60) {
        var ref = Ref();
        if ($.AXUIElementCopyElementAtPosition(app, x, y, ref) !== 0) continue;
        var r = Ref();
        if ($.AXUIElementCopyAttributeValue(ref[0], $('AXValue'), r) !== 0) continue;
        var v; try { v = ObjC.unwrap(ObjC.castRefToObject(r[0])); } catch (e) { continue; }
        if (typeof v === 'string' && v.trim()) sonuc[v.trim()] = 1;
      }
    });
  } catch (e) {}
  return sonuc;
}
// Birden çok elemanı arar: önce önbellekteki yollar (hızlı), bulunamayanlar için TEK tam tarama.
// DİA yavaşladığında bir tam tarama ~3 sn sürüyor; her eleman için ayrı tarama 10 sn'yi aşıyordu.
function bulCok(kok, kosullar, sonuc) {
  var kalan = [];
  for (var a in kosullar) if (!sonuc[a]) { var el0 = bul(kok, a, kosullar[a], true); if (el0) sonuc[a] = el0; else kalan.push(a); }
  if (!kalan.length) return sonuc;
  (function f(el, yol) {
    var k = cocuklar(el);
    for (var j = 0; j < k.length && kalan.length; j++) {
      var c = k[j], rr = rol(c), eslesti = false;
      for (var q = 0; q < kalan.length; q++) {
        if (kosullar[kalan[q]](c, rr)) { sonuc[kalan[q]] = c; YOL[kalan[q]] = yol.concat(j); kalan.splice(q, 1); eslesti = true; break; }
      }
      if (!eslesti && !ICINE_GIRME[rr]) f(c, yol.concat(j));
    }
  })(kok, []);
  return sonuc;
}
// DİA ekranı geç ya da parça parça kurabiliyor: eleman bulunana kadar tekrar dene (en çok `sn` saniye).
// Qt, ekran yeniden kurulduğunda erişilebilirlik ağacını bazen güncellemiyor: alan/tablo/düğme ekranda
// görünüyor ama ağaçta yok (ya da ölü). DİA'yı yeniden etkinleştirmek ağacı tazeliyor (20.10.2026'da denendi:
// Cari Kart Listesi'nin kaybolan filtre tablosu DİA öne alınınca hemen geri geldi).
var TAZELEME = 0;
function agacTazele(neden) {
  TAZELEME++;
  s(function () { se.processes.byName('Finder').frontmost = true; });
  for (var i = 0; i < 6 && diaOnde(); i++) delay(0.15);
  one(); delay(0.8);
  log.push('  (DİA erişilebilirlik ağacı tazelendi: ' + neden + ')');
}
// Cari Kart Listesi'nin sonuç tablosu ağaçtan tamamen düşebiliyor ve DİA'yı etkinleştirmek, gizleyip göstermek,
// sekme değiştirmek, aramayı yinelemek geri getirmiyor. Kesin çözüm (20.10.2026'da denendi): sekmeyi kapatıp
// DİA ana ekranındaki Favori Ekranlar'dan yeniden açmak; tablo sıfırdan kurulur, tıklama noktaları aynı kalır.
// DİA'nın üstteki sekme adları (ör. ["Cari Kart Listesi", "Fatura"])
function diaSekmeleri() {
  var w = pencere(/^DİA/), adlar = [];
  if (!w) return adlar;
  tara(w, { x: function (c, r) { if (r === 'AXRadioButton') { var p = s(function () { return c.position(); }); if (p && p[1] < 90 && ad(c)) adlar.push(ad(c)); } return false; } });
  return adlar;
}
// Liste yeni açılınca/öne gelince filtre tablosu hücrelerinin konumları bir süre 0,0 geliyor: yerleşmesini bekle
function listeHazirBekle(liste) {
  for (var m = 0; m < 20; m++) {
    var ok = false;
    tara(liste, { x: function (c, r) { if (r === 'AXTable' && (s(function () { return c.size(); }) || [0, 0])[1] < 40) { var px = s(function () { return c.rows[0].uiElements[0].position(); }); ok = !!(px && px[0] > 0); } return false; } });
    if (ok) break;
    delay(0.3);
  }
  delay(0.5);
}
function listeyiYenidenAc() {
  var w = pencere(/^DİA/) || hata('DİA penceresi yok');
  // Arkada açık bir Fatura sekmesi varsa liste sekmesini kapatmak onu öne getirir ve sonraki tıklama/yazılar faturaya
  // gider (22.10.2026 teşhisi): hiçbir şey kapatmadan dur
  var sekmeler = diaSekmeleri();
  if (sekmeler.indexOf('Fatura') >= 0) hata('DİA\'da açık bir Fatura sekmesi var; Cari Kart Listesi yeniden açılmadı. Fatura sekmesini kontrol edip kapatın');
  var listeOnce = sekmeler.filter(function (n) { return n === 'Cari Kart Listesi'; }).length;
  var sek = null;
  tara(w, { x: function (c, r) { if (r === 'AXRadioButton' && ad(c) === 'Cari Kart Listesi') sek = c; return false; } });
  if (sek) {
    var p = s(function () { return sek.position(); }), b = s(function () { return sek.size(); });
    if (!p || !b) hata('Cari Kart Listesi sekmesinin yeri okunamadı');
    tikla(p[0] + b[0] - 10, p[1] + b[1] / 2);   // sekmenin sağındaki kapatma işareti
    var listeSonra = listeOnce;
    for (var i = 0; i < 8 && listeSonra >= listeOnce; i++) { delay(0.3); listeSonra = diaSekmeleri().filter(function (n) { return n === 'Cari Kart Listesi'; }).length; }
    if (listeSonra >= listeOnce) hata('Cari Kart Listesi sekmesi kapatılamadı');
    // İkinci bir liste sekmesi vardıysa o öne gelir: ana ekranı bekleme, onu kullan
    var kalan = listeSonra > 0 ? pencere(/SCF1100/) : null;
    if (kalan) { listeHazirBekle(kalan); log.push('  (Cari Kart Listesi okunamıyordu; sekmesi kapatıldı, açık olan diğer liste sekmesi kullanılıyor)'); return kalan; }
  }
  var ana = null;
  for (var j = 0; j < 12 && !ana; j++) { ana = pencere(/SİS2101/); if (!ana) delay(0.25); }
  if (!ana) hata('DİA ana ekranı gelmedi; Cari Kart Listesi\'ni elle açın');
  var fav = null;
  tara(ana, { x: function (c, r) { if (!fav && /^Cari Kart Listesi$/.test(String(ad(c) || deger(c)).trim()) && (s(function () { return c.position(); }) || [0, 0])[1] > 400) fav = c; return false; } });
  if (!fav) hata('DİA ana ekranındaki Favori Ekranlar\'da "Cari Kart Listesi" bulunamadı; elle açın');
  var fp = s(function () { return fav.position(); }), fs = s(function () { return fav.size(); });
  tikla(fp[0] + 40, fp[1] + fs[1] / 2, 2);
  var liste = null;
  for (var k = 0; k < 24 && !liste; k++) { liste = pencere(/SCF1100/); if (!liste) delay(0.25); }
  if (!liste) hata('Cari Kart Listesi yeniden açılmadı');
  listeHazirBekle(liste);
  log.push('  (Cari Kart Listesi DİA\'da okunamıyordu; sekme kapatılıp yeniden açıldı)');
  return liste;
}
// Fatura ekranını KAYDETMEDEN kapatır (Vazgeç → "Değişiklik kaydedilmedi" → Tamam).
// Yalnızca Fatura No (F1) alınmadan önce kullanılır: hiçbir numara harcanmaz.
function faturaEkraniniKapat() {
  var fat = pencere(/SCF2201/);
  if (!fat) return;
  var v = tara(fat, { v: function (c, r) { return r === 'AXButton' && /Vazgeç/.test(ad(c)); } }).v;
  if (v) bas(v); else { one(); tus(99); }   // düğme ağaçta yoksa F3 (Vazgeç)
  var d = null;
  for (var i = 0; i < 16 && !d; i++) { d = pencere(/Değişiklik kaydedilmedi/); if (!d) delay(0.25); }
  if (d) {
    var t = tara(d, { t: function (c, r) { return r === 'AXButton' && ad(c).trim() === 'Tamam'; } }).t;
    if (t) bas(t); else { one(); tus(36); }
  }
  for (var j = 0; j < 16 && pencere(/SCF2201/); j++) delay(0.25);
  if (pencere(/SCF2201/)) hata('Fatura ekranı kapatılamadı; DİA\'da Vazgeç\'e elle basın');
  delay(0.6);
}
function bekleBul(kok, anahtar, kosul, sn) {
  var bas0 = Date.now(), son = bas0 + (sn || 6) * 1000, yari = bas0 + (sn || 6) * 500, e = null, tazelendi = false;
  do {
    e = bul(kok, anahtar, kosul);
    if (!e && !tazelendi && Date.now() > yari) { tazelendi = true; agacTazele(anahtar); son += 1500; continue; }
    if (!e) delay(0.3);
  } while (!e && Date.now() < son);
  return e;
}
// DİA durum çubuğu (pencerenin doğrudan çocuğu olan "SS:DD | ..." metni)
function durum(w) {
  var k = cocuklar(w);
  for (var i = 0; i < k.length; i++) {
    if (rol(k[i]) !== 'AXStaticText') continue;
    var v = deger(k[i]);
    if (/^\d\d:\d\d \|/.test(v)) return v;
  }
  return '';
}

// ---------- yardımcılar ----------
function buyuk(t) { return String(t).replace(/i/g, 'İ').replace(/ı/g, 'I').toUpperCase().replace(/\s+/g, ' ').trim(); }
function kurusa(fiyat) {
  var t = String(fiyat).replace(/[₺\s]|TL/gi, '');
  if (t.indexOf(',') >= 0) t = t.replace(/\./g, '').replace(',', '.');
  else if (/\.\d{3}$/.test(t)) t = t.replace(/\./g, '');
  var n = Number(t);
  if (!isFinite(n) || n <= 0) hata('Fiyat anlaşılamadı: ' + fiyat);
  return Math.round(n * 100);
}
// "1.439,97" / "427,44" → kuruş (okunamazsa null; hata fırlatmaz)
function kurusOku(x) {
  var t = String(x == null ? '' : x).replace(/[₺\s]|TL/gi, '');
  if (!t) return null;
  if (t.indexOf(',') >= 0) t = t.replace(/\./g, '').replace(',', '.');
  var n = Number(t);
  return isFinite(n) ? Math.round(n * 100) : null;
}
// Faturanın olması gereken G. Toplam'ı (kuruş): eşitle varsa o, yoksa pazaryeri toplamı, yoksa kalemlerden
function beklenenToplamK(o) {
  if (o.esitle) return kurusOku(o.esitle);
  if (o.toplam) return kurusOku(o.toplam);
  var t = 0;
  o.kalemler.forEach(function (k) { var f = String(k.fiyat).replace(/\./g, '').replace(',', '.'); t += Number(f) * Number(k.adet) * 100; });
  return Math.round(t);
}
// Fatura ekranındaki "G. Toplam" (TL) değeri. Etiketin sağındaki ilk alan; önce ekran noktasından (hızlı, bayat ağaca
// dayanıklı), olmazsa ağaçta aynı satırdaki en yakın metin alanından okunur. Okunamazsa ''.
function gToplamOku(fat) {
  var et = bul(fat, 'gToplamEtiket', function (c, r) { return r === 'AXStaticText' && /^G\.\s*Toplam$/i.test(String(ad(c) || deger(c)).trim()); });
  if (!et) return '';
  var p = s(function () { return et.position(); }), b = s(function () { return et.size(); });
  if (!p || !b) return '';
  for (var dx = 25; dx <= 85; dx += 20) {
    var v = noktaDegeri(p[0] + b[0] + dx, p[1] + b[1] / 2);
    // 1.000 TL üstünde DİA binlik ayırıcı olarak boşluk yazıyor ("3 447,50"; Kilic Ali Akyüz, 21.10.2026 "okunamadı" ile durmuştu)
    if (/^-?\d[\d.\s\u00a0\u202f]*,\d{2}$/.test(String(v).trim())) return String(v).trim();
  }
  var aday = null, ax = 1e9;
  tara(fat, { x: function (c, r) {
    if (r !== 'AXTextField') return false;
    var q = s(function () { return c.position(); });
    if (q && Math.abs(q[1] - p[1]) < 8 && q[0] > p[0] && q[0] < ax) { ax = q[0]; aday = c; }
    return false;
  } });
  return aday ? String(deger(aday)).trim() : '';
}
function tl(kurus) {
  var tam = Math.floor(kurus / 100).toString().replace(/\B(?=(\d{3})+(?!\d))/g, '.');
  return tam + ',' + ('0' + (kurus % 100)).slice(-2);
}
function birimFiyat(toplamKurus, adet) {
  if (toplamKurus % adet === 0) return tl(toplamKurus / adet);
  var v = Math.round(toplamKurus * 1000 / adet);           // 1/100000 TL
  var tam = Math.floor(v / 100000).toString().replace(/\B(?=(\d{3})+(?!\d))/g, '.');
  return tam + ',' + ('0000' + (v % 100000)).slice(-5).replace(/0+$/, '').padEnd(2, '0');
}
// Varyant Miktar Girişi (SCF2010) penceresindeki beden sütunları: "7 / S", "8 / M", "9 / L", "10 / XL".
// Sütun sırası (0 = 7/S). Yeni bir beden düzeni görülürse buraya eklenir.
var BEDENLER = { S: 0, M: 1, L: 2, XL: 3, '7': 0, '8': 1, '9': 2, '10': 3 };
function bedenSutunu(b, no) {
  var k = String(b).trim().toUpperCase();
  if (!(k in BEDENLER)) hata(no + 'tanımlı olmayan beden: ' + b + ' (S, M, L, XL)');
  return BEDENLER[k];
}
function kargoKisa(k) {
  if (/trendyol/i.test(k)) return 't';
  if (/aras/i.test(k)) return 'ar';
  if (/hepsi\s*jet/i.test(k)) return 'hepsi';   // DİA: HEPSİJET
  if (/s[üu]rat/i.test(k)) return 'sür';          // DİA: SÜRAT KARGO
  hata('Tanımlı olmayan kargo: ' + k + ' (Trendyol Express, Aras, HepsiJET, Sürat)');
}

// Trendyol → DİA stok kodu çevirisi (eslestirme.json). Büyük/küçük harf ve boşluk fark etmez.
var STOK_CEVIRI = null;
function stokCevir(kod) {
  if (!STOK_CEVIRI) {
    STOK_CEVIRI = {};
    var e = s(function () { return jsonOku(KLASOR + '/eslestirme.json'); }) || {};
    for (var k in (e.stok || {})) STOK_CEVIRI[k.toUpperCase().replace(/\s+/g, '')] = e.stok[k];
  }
  return STOK_CEVIRI[kod.toUpperCase().replace(/\s+/g, '')] || kod;
}

// Yapıştırılan metni siparişlere çevirir.
// Bir siparişte birden fazla ürün olabilir: her "stok kodu" satırı yeni bir ürün başlatır,
// ardından gelen Fiyat / Adet / İndirim / Beden o ürüne aittir.
// "Faturalanacak: 429,29" verilirse ürünler düz fiyatla girilir, İndirim satırı "G.Toplamı Eşitle" yapılır.
// "Cari: 120.03.11098" aynı isimde birden fazla cari kart varsa hangisinin seçileceğini söyler.
var STOK_KODU = /^(?=.*\d)(?=.*[A-Za-zÇĞİÖŞÜçğıöşü])[\wÇĞİÖŞÜçğıöşü*,.\/-]{4,}$/;
var SAYI = /^₺?\s*\d[\d.,]*\s*(TL)?$/i;
function coz(metin) {
  var siparisler = [], cur = null, kalem = null;
  var anahtarlar = { stokkodu: 'stok', stok: 'stok', kod: 'stok', fiyat: 'fiyat', tutar: 'fiyat', tarih: 'tarih',
    adet: 'adet', miktar: 'adet', kargo: 'kargo', indirim: 'indirim', beden: 'beden', isim: 'isim', ad: 'isim', 'ünvan': 'isim', unvan: 'isim',
    'müşteri': 'isim', musteri: 'isim', cari: 'cari', carikodu: 'cari', hesapkodu: 'cari' };
  var KALEM_ALANI = { fiyat: 1, adet: 1, indirim: 1, beden: 1 };
  function anahtar(k) { k = k.toLocaleLowerCase('tr').replace(/\s+/g, ''); return /^fatura/.test(k) ? 'esitle' : anahtarlar[k]; }
  function yeniSiparis(isim) { cur = { isim: isim, kalemler: [] }; kalem = null; siparisler.push(cur); }
  function siparis() { if (!cur) yeniSiparis(''); return cur; }   // isim ürünlerden sonra da gelebilir
  function isimKoy(isim) { if (cur && !cur.isim) cur.isim = isim; else yeniSiparis(isim); }
  function yeniKalem(stok) { siparis(); kalem = { stok: stok }; cur.kalemler.push(kalem); }
  metin.split(/\r\n|\r|\n/).forEach(function (satir) {
    satir = satir.trim(); if (!satir) return;
    var parca = satir.split(/\s*;\s*/);
    if (parca.length >= 6) {
      siparisler.push({ isim: parca[0], kalemler: [{ stok: parca[1], adet: parca[2], fiyat: parca[3] }], kargo: parca[4], tarih: parca[5] });
      cur = null; kalem = null; return;
    }
    var m = satir.match(/^([^:]+?)\s*:\s*(.*)$/);
    if (!m) {
      // Başlıksız satır: tarih, kargo adı, stok kodu (harf+rakam), fiyat (yalnız sayı) ya da müşteri adı
      if (/^\d{2}\.\d{2}\.\d{4}$/.test(satir)) { siparis().tarih = satir; return; }
      if (/^(trendyol|aras|hepsi\s*jet|s[üu]rat)/i.test(satir)) { siparis().kargo = satir; return; }
      if (STOK_KODU.test(satir)) { yeniKalem(satir); return; }
      if (SAYI.test(satir) && kalem && kalem.fiyat === undefined) { kalem.fiyat = satir; return; }
      isimKoy(satir); return;
    }
    var k = anahtar(m[1]);
    if (!k) hata('Tanınmayan satır: ' + satir);
    if (k === 'isim') { isimKoy(m[2]); return; }
    if (k === 'stok') { yeniKalem(m[2]); return; }
    if (KALEM_ALANI[k]) {
      if (!kalem) hata('Stok kodundan önce gelen satır: ' + satir);
      if (kalem[k] !== undefined) hata('Aynı ürün için ikinci kez ' + m[1].trim() + ': ' + satir + ' (her ürün için önce stok kodunu yazın)');
      kalem[k] = m[2]; return;
    }
    siparis()[k] = m[2];
  });
  return siparisler.map(function (o, i) {
    var no = (i + 1) + '. sipariş (' + (o.isim || '?') + '): ';
    if (!o.isim) hata(no + 'müşteri adı eksik');
    if (!o.kalemler.length) hata(no + 'stok kodu eksik');
    ['tarih', 'kargo'].forEach(function (k) { if (!o[k]) hata(no + k + ' eksik'); });
    if (!/^\d{2}\.\d{2}\.\d{4}$/.test(o.tarih.trim())) hata(no + 'tarih GG.AA.YYYY olmalı: ' + o.tarih);
    var kalemler = o.kalemler.map(function (k, j) {
      var kn = no + (j + 1) + '. ürün (' + k.stok + '): ';
      if (!k.fiyat) hata(kn + 'fiyat eksik');
      var adet = Number(String(k.adet || '1').replace(',', '.'));
      if (!(adet > 0) || Math.floor(adet) !== adet) hata(kn + 'adet tam sayı olmalı: ' + k.adet);
      // İndirim varsa: Fiyat ürünün toplam satış tutarıdır, birim fiyat = (Fiyat − İndirim) ÷ Adet.
      // İndirim yoksa: Fiyat verildiği gibi birim fiyat olarak yazılır.
      var kurus = kurusa(k.fiyat), birim, aciklama = '';
      if (k.indirim !== undefined) {
        var ind = String(k.indirim).replace(/[₺\s]|TL/gi, '') ? kurusa(k.indirim) : 0;
        if (ind >= kurus) hata(kn + 'indirim fiyattan büyük olamaz');
        birim = birimFiyat(kurus - ind, adet);
        aciklama = ' (' + tl(kurus) + ' − ' + tl(ind) + ' = ' + tl(kurus - ind) + ')';
      } else birim = birimFiyat(kurus, 1);
      var tyKod = k.stok.trim(), diaKod = stokCevir(tyKod);
      return { stok: diaKod, tyStok: diaKod !== tyKod ? tyKod : '', adet: String(adet), fiyat: birim, fiyatGiris: birim.replace(/\./g, ''), aciklama: aciklama,
        beden: k.beden ? bedenSutunu(k.beden, kn) : null, bedenAd: k.beden ? k.beden.trim().toUpperCase() : '' };
    });
    var esitle = o.esitle ? tl(kurusa(o.esitle)) : null;
    if (esitle && kalemler.some(function (k) { return k.aciklama; })) hata(no + '"Faturalanacak" ile ürün İndirim satırı birlikte kullanılamaz');
    return { isim: o.isim.trim(), cari: o.cari ? o.cari.trim() : '', kalemler: kalemler, esitle: esitle, esitleGiris: esitle ? esitle.replace(/\./g, '') : null,
      kargo: kargoKisa(o.kargo), kargoAd: o.kargo.trim(), tarih: o.tarih.trim() };
  });
}
function ozetSatiri(o) {
  return o.isim + (o.cari ? ' [' + o.cari + ']' : '') + ' · ' +
    o.kalemler.map(function (k) { return k.stok + (k.tyStok ? ' (' + (o.pazarAd || 'Trendyol') + ' ' + k.tyStok + ')' : '') + (k.bedenAd ? ' (' + k.bedenAd + ')' : '') + ' ' + k.adet + ' x ' + k.fiyat + k.aciklama; }).join(' + ') +
    (o.esitle ? ' → G.Toplam ' + o.esitle : '') + ' · ' + o.kargoAd + ' · ' + o.tarih;
}

// ---------- DİA adımları ----------
// Ekran noktaları (DİA penceresi tam ekran, 1710x988 iken ölçüldü)
var P = { unvanFiltre: [380, 175], faturaBtn: [94, 526], satis: [94, 593], perakende: [250, 593], kalemKodu: [120, 452], digerSekme: [222, 150],
  ilkCariSatiri: [329, 216], cariFiltreX: [490, 520], unvanFiltreX: 285, cariFiltre: [520, 175], filtreTemizle: [150, 174],
  kalemDoviz: [447, 454], satirYuksekligi: 23,
  digerFiltreX: [172, 215, 510, 560, 688, 917, 1017, 1052, 1211, 1311, 1411, 1491, 1571],   // Tür … E-Fatura (İsim Ünvan dışında)
  indirimTuru: [195, 818], gToplamiEsitle: [188, 926], indirimDovizTL: [342, 851], gonderimTarihi: [1090, 329],
  // beden penceresi içi (pencere sol üstüne göre): ilk beden sütunu (7/S) x, sütun aralığı, beden satırı y
  bedenIlkSutun: 252, bedenSutunAraligi: 75, bedenSatir: 133 };

function doldur(o) {
  KALEMLER_BASLADI = false;
  o.isim = String(o.isim || '').replace(/\s+/g, ' ').trim();   // çift boşluklu isimler (Trendyol) tek boşlukla aranır
  // 1) Cari Kart Listesi'nde Ünvan filtresiyle ara
  // Önceki faturadan geç gelip açık kalmış zararsız bir uyarı (ör. fiş numarası değişti) varsa kapat; başka bir uyarıysa dur
  var kalanUyari = pencere(/^Uyarı/);
  if (kalanUyari && zararsizUyariKapat(kalanUyari) === null) hata('DİA\'da açık bir uyarı var: ' + metni(kalanUyari));
  var liste = pencere(/SCF1100/) || hata('Cari Kart Listesi (SCF1100) açık değil');
  var listeYenilendi = false;
  // Sonuç tablosu ve filtre satırı tablosu. Önceki fatura yeni kapandıysa liste geç kurulabiliyor ya da
  // ağaç bayat kalıp filtre tablosu görünmüyor: bekle, olmazsa DİA'yı yeniden etkinleştirip ağacı tazele.
  function tablolariBul() {
    var grup = bul(liste, 'listeGrubu', function (c, r) { return r === 'AXGroup' && ad(c) === 'Cari Kart Listesi'; });
    var tb = grup ? cocuklar(grup).filter(function (c) { return rol(c) === 'AXTable'; }) : [];
    if (tb.length < 2) { tb = []; (function f(e) { cocuklar(e).forEach(function (c) { var r = rol(c); if (r === 'AXTable') tb.push(c); else if (!ICINE_GIRME[r]) f(c); }); })(liste); }
    if (tb.length < 2) {
      // Yalnızca büyük sonuç tablosu görünüyorsa onu döndür; filtre tablosu yok (null)
      var b0 = tb.length ? (s(function () { return tb[0].size(); }) || [0, 0])[1] : 0;
      return b0 > 100 ? [tb[0], null] : [];
    }
    // Sırasına değil boyuna göre: filtre satırı tek satırlık alçak tablo, sonuç tablosu büyük olan
    var boy = tb.map(function (c) { return (s(function () { return c.size(); }) || [0, 0])[1]; });
    var sonuc = 0, filtre = 0;
    boy.forEach(function (b, i) { if (b > boy[sonuc]) sonuc = i; if (b < boy[filtre]) filtre = i; });
    return sonuc === filtre ? tb : [tb[sonuc], tb[filtre]];
  }
  // Filtre satırı tablosu ağaçta sık sık kayboluyor ve DİA'yı yeniden etkinleştirmek her zaman geri getirmiyor
  // (20.10.2026'da denendi). Filtre tablosu yalnızca EK kontrol için (Cari filtresi boş mu, isim doğru yere yazıldı mı);
  // cariyi seçen sonuç tablosu ve e-posta/isim eşleşmesi, fatura ekranında da Hesap Kodu/e-posta kontrolü var.
  // Bu yüzden: sonuç tablosu varsa filtre tablosu olmadan devam et.
  var tablolar = [], tabloSon = Date.now() + 3000, tazeTablo = false;
  for (;;) {
    tablolar = tablolariBul();
    if (tablolar.length >= 2 && tablolar[1]) break;
    if (tablolar.length >= 2 && Date.now() > tabloSon - 1500) break;   // 1,5 sn bekledik, filtre yok: onsuz devam
    if (Date.now() < tabloSon) { delay(0.4); continue; }
    if (!tazeTablo) { tazeTablo = true; agacTazele('cari listesi tabloları'); tabloSon = Date.now() + 2000; continue; }
    if (listeYenilendi) break;
    listeYenilendi = true; liste = listeyiYenidenAc(); tabloSon = Date.now() + 3000;
  }
  if (!tablolar.length) hata('Cari Kart Listesi\'nin sonuç tablosu okunamadı (DİA ekranı tazelendiği halde). DİA\'da Cari Kart Listesi açık ve önde mi, kontrol edin');
  if (!tablolar[1]) log.push('  (filtre satırı DİA\'da okunamadı; cari yalnızca sonuç tablosundan doğrulandı)');
  // "Cari" sütununun filtre hücresi (ekranda Ünvan'ın sağındaki dar sarı hücre) dolu olursa arama sonuç vermez.
  // Hücreyi sırasına göre değil KONUMUNA göre bul: DİA hücre sırasını değiştirebiliyor.
  var filtre = s(function () { return tablolar[1].rows[0].uiElements(); }) || [];
  var konum = s(function () { return tablolar[1].rows[0].uiElements.position(); }) || [];
  for (var fi = 0; fi < filtre.length; fi++) {
    var px = konum[fi] && konum[fi][0];
    if (px >= P.cariFiltreX[0] && px <= P.cariFiltreX[1] && ad(filtre[fi]) && !filtreleriTemizle(cariFiltresi)) hata('Cari sütununun filtresinde "' + ad(filtre[fi]) + '" yazıyor, önce silinmeli');
  }
  // Önceki aramalardan başka sütunların filtresinde metin kalmışsa (Cari, E-Posta…) arama boş döner: önce temizle
  var kalanFiltre = digerFiltreler();
  if (kalanFiltre.length && !filtreleriTemizle(cariFiltresi)) hata('Cari Kart Listesi filtresinde "' + kalanFiltre.join('", "') + '" yazıyor, önce silinmeli');
  // Ünvan filtre hücresine tıkla ve yaz. Seçili hücreye yazmak eski yazının YERİNE yazar; ⌘A/Backspace KULLANMA:
  // Backspace yazma modunda değilken seçimi soldaki "Cari Kodu" filtresine kaydırıyor (20.10.2026'da görüldü).
  // 22.10.2026: isim bir kez "Cari" filtresine yazıldı (Faruk Vural; DİA bulamadı, sonraki sipariş de durdu). Yazmadan önce
  // imlecin gerçekten İsim Ünvan filtre hücresinde olduğuna bakılır (DİA odaktaki elemanı bildiriyor). İmleç filtre
  // satırının BAŞKA bir hücresindeyse yazılmaz; filtre satırı dışında ya da okunamıyorsa eskisi gibi devam edilir.
  var filtreY = (function () {
    var fp = tablolar[1] && s(function () { return tablolar[1].position(); }), fb = tablolar[1] && s(function () { return tablolar[1].size(); });
    return fp && fb ? [fp[1], fp[1] + fb[1]] : [P.unvanFiltre[1] - 12, P.unvanFiltre[1] + 12];
  })();
  // İsim Ünvan filtresine yaz. Seçili hücre her Enter'dan sonra bir sağa kayıyor; çift tık düzenleyiciyi doğrudan İsim Ünvan
  // hücresinde açar ve eski yazıyı seçili getirir (22.10.2026'da iki turda canlı denendi: seçili hücre Cari'deyken bile doğru
  // yazdı, eskisinin yerine geçti). DİA'ya "imleç nerede" diye sormak ~3 sn sürüyor ve işe yaramıyor (düzenleyiciyi
  // göstermiyor, bazen filtre tablosunun kendisini veriyor; bu yüzden isim hiç yazılmıyordu): sorulmaz. Doğrulama Enter'dan
  // SONRA ekran noktasından yapılır (ekrandakiFiltre).
  function unvanaYaz() {
    delay(0.5);                                       // önceki işlemden sonra DİA sakinleşsin
    tikla(P.unvanFiltre[0], P.unvanFiltre[1], 2);
    delay(0.8);                                       // düzenleyici açılsın; erken yazılan harfler kayboluyordu
    yaz(o.isim); delay(0.3);
    tus(36);
  }
  // İsim Ünvan hücresinde açık düzenleyici (AXTextField) varsa içindeki yazı, yoksa null. Önce odaktaki elemana, sonra
  // ekran noktasına bakılır.
  function unvanDuzenleyicisi() {
    try {
      var app = $.AXUIElementCreateApplication(dia.unixId()), ref = Ref();
      if ($.AXUIElementCopyElementAtPosition(app, P.unvanFiltre[0], P.unvanFiltre[1], ref) !== 0) return null;
      var rr = Ref();
      if ($.AXUIElementCopyAttributeValue(ref[0], $('AXRole'), rr) !== 0 || ObjC.unwrap(ObjC.castRefToObject(rr[0])) !== 'AXTextField') return null;
      var r = Ref();
      if ($.AXUIElementCopyAttributeValue(ref[0], $('AXValue'), r) !== 0) return '';
      var v = ObjC.unwrap(ObjC.castRefToObject(r[0]));
      return typeof v === 'string' ? v : '';
    } catch (e) { return null; }
  }
  function cariFiltresi() {   // Cari sütununun filtre hücresindeki metin (yoksa '')
    var fAd = s(function () { return tablolar[1].rows[0].uiElements.name(); }) || [];
    var fKo = s(function () { return tablolar[1].rows[0].uiElements.position(); }) || [];
    for (var fj = 0; fj < fAd.length; fj++) if (fKo[fj] && fKo[fj][0] >= P.cariFiltreX[0] && fKo[fj][0] <= P.cariFiltreX[1] && String(fAd[fj] || '').trim()) return String(fAd[fj]).trim();
    return '';
  }
  var hedef = buyuk(o.isim);
  unvanaYaz();
  // İsmin gerçekten Ünvan filtresine yazıldığını konuma göre doğrula
  function filtreOku() {
    var fAd = s(function () { return tablolar[1].rows[0].uiElements.name(); }) || [];
    var fKo = s(function () { return tablolar[1].rows[0].uiElements.position(); }) || [];
    var m = '';
    for (var fj = 0; fj < fAd.length; fj++) if (fKo[fj] && Math.abs(fKo[fj][0] - P.unvanFiltreX) < 6) m = String(fAd[fj] || '');
    return m;
  }
  var unvanFiltreMetni = '';
  for (var uf = 0; uf < 6; uf++) { unvanFiltreMetni = filtreOku(); if (buyuk(unvanFiltreMetni) === hedef) break; delay(0.25); }
  // Yazılanı EKRANDAN doğrula (ağaçtaki filtre satırı bayat kalabiliyor). İki aksilik görüldü (22.10.2026):
  //  - Enter aramayı başlatmak yerine hücreye alt satır ekledi ("Yunus Emre Şanlıtürk\n"; DİA bulamadı)
  //  - tıklama İsim Ünvan'a geçmedi, isim önceki Enter'dan sonra seçili kalan "Cari" filtresine yazıldı (Faruk Vural, Mehmet Mecit)
  // Düzgün değilse: Cari filtresi doluysa filtreler temizlenir, isim yeniden yazılır (en çok 2 kez); olmazsa ARAMADAN durulur.
  // Ekrandan filtre durumu (3 sn'ye kadar bekler). sorun: 'diger' = başka bir filtre hücresinde yazı var (isim yanlış hücreye
  // gitmiş), 'satir' = isimde satır sonu kalmış, 'baska' = İsim Ünvan'da başka bir metin var, 'bos' = İsim Ünvan boş görünüyor
  // (yazı kaybolmuş ya da DİA geç gösteriyor), '' = doğru ya da okunamıyor.
  function ekrandakiFiltre() {
    var u = null, c = '';
    for (var t = 0; t < 12; t++) {
      u = noktaHucresi(P.unvanFiltre[0], P.unvanFiltre[1]); c = digerFiltreler().join(', ');
      if (c || (u !== null && buyuk(u) === hedef && !/[\r\n]/.test(u))) break;
      delay(0.25);
    }
    var ed = unvanDuzenleyicisi(), sorun = '';
    if (c) sorun = 'diger';
    else if ((ed !== null && /[\r\n]/.test(ed)) || (u && /[\r\n]/.test(u))) sorun = 'satir';
    else if (u && u.trim() && buyuk(u) !== hedef) sorun = 'baska';
    else if (u !== null && !u.trim()) sorun = 'bos';
    return { unvan: u, cari: c, sorun: sorun };
  }
  // 22.10.2026: eskiden "düzgün görünmüyor"da hemen çöp kutusuyla temizleniyordu; temizleme tüm cari listesini yeniden
  // yüklüyor, DİA meşgulken sonraki yazı da kayboluyor ve döngü "sürekli Enter + sayfa yenileme"ye dönüyordu. Artık çöp
  // kutusu yalnızca başka bir filtre hücresinde yazı varsa; diğer durumlarda isim yalnızca yeniden yazılır. İsim Ünvan boş
  // görünüyorsa bir kez yeniden yazılır, yine boşsa karar arama sonuçlarına bırakılır ("cari yok"ta zaten bir kez daha aranıyor).
  var ef = ekrandakiFiltre(), bosTekrar = 0;
  for (var yy = 0; yy < 3 && ef.sorun; yy++) {
    if (ef.sorun === 'bos' && bosTekrar >= 1) break;
    log.push('  (filtre: ' + ef.sorun + ' — İsim Ünvan ' + JSON.stringify(ef.unvan) + (ef.cari ? ', diğer filtreler ' + JSON.stringify(ef.cari) : '') + '; ' + (ef.sorun === 'diger' ? 'temizlenip ' : '') + 'yeniden yazılıyor)');
    if (ef.sorun === 'diger' && !filtreleriTemizle(cariFiltresi)) hata('Filtreler temizlenemedi (diğer filtreler ' + JSON.stringify(ef.cari) + ')');
    if (ef.sorun === 'bos') bosTekrar++;
    unvanaYaz();
    ef = ekrandakiFiltre();
  }
  if (ef.sorun === 'diger' || ef.sorun === 'satir' || ef.sorun === 'baska')
    hata('İsim Ünvan filtresine "' + o.isim + '" doğru yazılamadı (filtrede ' + JSON.stringify(ef.unvan) + (ef.cari ? ', diğer filtrelerde "' + ef.cari + '"' : '') + ')');
  if (ef.sorun === 'bos') log.push('  (İsim Ünvan ekranda boş görünüyor; arama sonucuna bakılacak)');
  if (ef.unvan === null) log.push('  (filtre ekrandan okunamadı)');
  unvanFiltreMetni = '';   // karar ekrandan verildi; ağaçtaki okuma yazmadan önceye ait olabilir
  // Filtre satırı yazınca yeniden kuruluyor ve ağaçta çoğu zaman BOŞ görünüyor (20.10.2026). Boşsa karar sonuç
  // tablosuna kalır: aşağıda e-posta/isim eşleşmesi zaten zorunlu, yanlış filtreye yazıldıysa sonuç çıkmaz ve durur.
  // Filtrede BAŞKA bir metin okunursa ağaç eski aramayı gösteriyor olabilir: tazeleyip bir kez daha oku, yine farklıysa dur.
  if (unvanFiltreMetni && buyuk(unvanFiltreMetni) !== hedef) {
    agacTazele('cari filtre satırı');
    var yeniT = tablolariBul();
    if (yeniT.length) tablolar = yeniT;
    unvanFiltreMetni = tablolar[1] ? filtreOku() : '';
  }
  if (unvanFiltreMetni && buyuk(unvanFiltreMetni) !== hedef) hata('İsim Ünvan filtresine yazılamadı (filtrede: "' + unvanFiltreMetni + '"). DİA\'da Cari Kart Listesi\'nin filtre satırını kontrol edin');
  // Arama sonucu gelene kadar yokla. DİA bazen 4 sn'den geç getiriyor; en çok ~12 sn bekle.
  // Hücre adları tek seferde okunur.
  function hucreOku() { return (s(function () { return tablolar[0].rows.uiElements.name(); }) || []).map(function (h) { return h.map(function (x) { return String(x || '').trim(); }); }); }
  var ep = String(o.eposta || '').toLowerCase().trim();
  function epostaSatirlari(hs) { var r = []; if (ep && hs.length < 50) hs.forEach(function (h, i) { if (h.some(function (x) { return String(x).toLowerCase().trim() === ep; })) r.push(i); }); return r; }
  function eslesenVar(hs) { return hs.length && hs.length < 50 && (epostaSatirlari(hs).length > 0 || hs.some(function (h) { return h.some(function (x) { return buyuk(x) === hedef; }); })); }
  var hucreler = [];
  for (var bk = 0; bk < 48 && !eslesenVar(hucreler); bk++) { delay(0.25); hucreler = hucreOku(); }
  delay(0.4);   // liste son halini alsın (aynı isimli ikinci kart geç gelebilir)
  var son = hucreOku();
  if (eslesenVar(son) || !eslesenVar(hucreler)) hucreler = son;
  if (!eslesenVar(hucreler)) { delay(1.5); hucreler = hucreOku(); }   // son bir deneme
  // Sonuç tablosu ağaçta bayat kalabiliyor: ekranda doğru satır (MERTCAN DOĞAN, 120.03.11481) varken ağaç 14 sn'den uzun
  // anlamsız bir satır gösterdi (["4736407","1","3","2044",…]), biraz sonra düzeldi (22.10.2026 teşhisi). "Yok" demeden
  // önce ağacı tazele ve yeniden bekle; aşağıda cari kodu okunamayan satırlara da tıklanıyor.
  if (!eslesenVar(hucreler)) {
    agacTazele('cari arama sonucu');
    for (var bt = 0; bt < 16 && !eslesenVar(hucreler); bt++) { delay(0.25); hucreler = hucreOku(); }
  }
  // Sonuç tablosu aramadan sonra ağaçtan düşmüş olabilir: o zaman boş okuma "cari yok" demek değildir.
  // Listeyi kapatıp yeniden aç, aramayı bir kez yinele.
  if (!eslesenVar(hucreler) && !listeYenilendi && !tablolariBul().length) {
    listeYenilendi = true; liste = listeyiYenidenAc();
    tablolar = tablolariBul();
    if (!tablolar.length) hata('Cari Kart Listesi yeniden açıldığı halde sonuç tablosu okunamadı');
    unvanaYaz();
    hucreler = [];
    for (var bk2 = 0; bk2 < 48 && !eslesenVar(hucreler); bk2++) { delay(0.25); hucreler = hucreOku(); }
    delay(0.4);
    var son2 = hucreOku();
    if (eslesenVar(son2) || !eslesenVar(hucreler)) hucreler = son2;
  }
  // DİA bazı satırların hücrelerini, satır seçilene kadar erişilebilirlik ağacında boş gösteriyor.
  // Eşleşme yoksa içi boş satırlara tek tek tıklayıp yeniden oku (satır seçmek bir şey değiştirmez).
  // E-posta varsa ona göre (doğru kart gizli satırda olabilir), yoksa isme göre karar ver
  var acmaGerek = ep ? !epostaSatirlari(hucreler).length : !eslesenVar(hucreler);
  if (acmaGerek && hucreler.length && hucreler.length < 50) {
    for (var bs = 0; bs < hucreler.length; bs++) {
      // İçi dolu VE içinde cari kodu olan satır okunmuştur; boş ya da anlamsız (kodsuz) satıra tıklayıp yeniden oku
      if (hucreler[bs].some(function (x) { return x; }) && hucreler[bs].some(function (x) { return /^\d{3}\.\d{2}\.\d+$/.test(x); })) continue;
      tikla(P.ilkCariSatiri[0], P.ilkCariSatiri[1] + bs * P.satirYuksekligi); delay(0.5);
      hucreler = hucreOku();
    }
    if (ep ? epostaSatirlari(hucreler).length : eslesenVar(hucreler)) log.push('  (cari satırı DİA\'da gizliydi, seçilerek okundu)');
  }
  // Sıra (kullanıcı kararı 20.10.2026): 1) Trendyol e-postası  2) isim  3) isim + şehir
  function kodu(h) { return h.filter(function (x) { return /^\d{3}\.\d{2}\.\d+$/.test(x); })[0] || ''; }
  function kodKarsilastir(a, b) {
    var x = a.split('.').map(Number), y = b.split('.').map(Number);
    for (var k = 0; k < Math.max(x.length, y.length); k++) if ((x[k] || 0) !== (y[k] || 0)) return (y[k] || 0) - (x[k] || 0);
    return 0;
  }
  var yedekSira = -1, yedekNeden = '';
  var epS = epostaSatirlari(hucreler);
  if (epS.length) {
    epS.sort(function (a, b) { return kodKarsilastir(kodu(hucreler[a]), kodu(hucreler[b])); });
    yedekSira = epS[0];
    yedekNeden = 'e-posta eşleşti' + (epS.length > 1 ? ', ' + epS.length + ' aynı e-postalı karttan en yüksek kodlu' : '');
  } else if (!hucreler.some(function (h) { return h.some(function (x) { return buyuk(x) === hedef; }); }) && hucreler.length && hucreler.length < 50) {
    if (o.sehir) {
      var kelimeler = hedef.split(' ').filter(function (k) { return k; }), sehir = buyuk(o.sehir);
      var shS = [];
      hucreler.forEach(function (h, i) {
        var ic = h.map(buyuk);
        var adUyar = ic.some(function (x) { return kelimeler.every(function (k) { return (' ' + x + ' ').indexOf(' ' + k + ' ') >= 0; }); });
        if (adUyar && ic.indexOf(sehir) >= 0) shS.push(i);
      });
      if (shS.length === 1) { yedekSira = shS[0]; yedekNeden = 'isim + şehir (' + o.sehir + ') eşleşti'; }
    }
  }
  var satirlar = hucreler;
  var secilenKod = '';   // fatura ekranındaki Hesap Kodu ile doğrulamak için
  var secilenSira = 0;   // fatura menüsü "Seçili kayıt yok" derse yeniden tıklamak için
  var eslesen = hucreler.filter(function (h) { return h.some(function (x) { return buyuk(x) === hedef; }); }).length;
  if (yedekSira >= 0) {
    var ykod = hucreler[yedekSira].filter(function (x) { return /^\d{3}\.\d{2}\.\d+$/.test(x); })[0] || '';
    secilenSira = yedekSira;
    tikla(P.ilkCariSatiri[0], P.ilkCariSatiri[1] + yedekSira * P.satirYuksekligi); delay(0.5);
    log.push('  Cari: ' + ykod + ' (' + yedekNeden + ')');
    secilenKod = ykod;   // ünvanı listeden tahmin etme: DİA hücre sırasını karıştırabiliyor
  } else if (o.cari) {
    // Aynı isimde birden fazla cari kart: verilen cari koduna sahip satırı seç
    var sira = -1;
    hucreler.forEach(function (h, i) { if (sira < 0 && h.indexOf(o.cari) >= 0) sira = i; });
    if (sira < 0) hata('Cari kodu ' + o.cari + ' arama sonuçlarında yok (' + satirlar.length + ' satır)');
    secilenSira = sira;
    tikla(P.ilkCariSatiri[0], P.ilkCariSatiri[1] + sira * P.satirYuksekligi); delay(0.5);
    log.push('  Cari: ' + o.cari + ' (' + (sira + 1) + '. satır)');
    secilenKod = o.cari;
  } else if (satirlar.length > 1) {
    // Aynı isimde birden fazla cari kart: ünvanı tam eşleşenler arasından cari kodu en yüksek olanı seç
    // (örn. 120.03.11098 > 120.03.10760). Kullanıcı kuralı, 19.10.2026.
    var adaylar = [];
    hucreler.forEach(function (h, i) {
      if (!h.some(function (x) { return buyuk(x) === hedef; })) return;
      var kod = h.filter(function (x) { return /^\d{3}\.\d{2}\.\d+$/.test(x); })[0];
      if (kod) adaylar.push({ i: i, kod: kod });
    });
    if (!adaylar.length) cariYok('Cari aramasında ' + satirlar.length + ' satır çıktı ama hiçbirinin ünvanı "' + o.isim + '" ile tam eşleşmiyor');
    function karsilastir(a, b) {
      var x = a.kod.split('.').map(Number), y = b.kod.split('.').map(Number);
      for (var k = 0; k < Math.max(x.length, y.length); k++) if ((x[k] || 0) !== (y[k] || 0)) return (y[k] || 0) - (x[k] || 0);
      return 0;
    }
    adaylar.sort(karsilastir);
    secilenSira = adaylar[0].i;
    tikla(P.ilkCariSatiri[0], P.ilkCariSatiri[1] + adaylar[0].i * P.satirYuksekligi); delay(0.5);
    log.push('  Cari: ' + adaylar[0].kod + ' (' + adaylar.length + ' aynı isimli karttan en yüksek kodlu)');
    secilenKod = adaylar[0].kod;
  } else if (eslesen !== 1) {
    cariYok('Cari DİA\'da yok: "' + o.isim + '" ile eşleşen kart bulunamadı' + (o.eposta ? ' (e-posta ' + o.eposta + ' de yok)' : '') + '. Cariyi DİA\'ya aktarıp yeniden deneyin');
  } else {
    secilenKod = hucreler[0].filter(function (x) { return /^\d{3}\.\d{2}\.\d+$/.test(x); })[0] || '';
  }

  olc('cari');
  for (var acma = 0; acma < 2; acma++) {
  // 2) Fatura > Satış > Perakende Satış
  // Satır tıklaması tutmadıysa DİA "Seçili kayıt yok" hatası verir (20.10.2026'da görüldü):
  // Tamam de, satırı yeniden seç, menüyü yeniden aç (en çok 3 deneme).
  var faturaAcildi = false;
  for (var fa = 0; fa < 3 && !faturaAcildi; fa++) {
    if (fa > 0) { tikla(P.ilkCariSatiri[0], P.ilkCariSatiri[1] + secilenSira * P.satirYuksekligi); delay(0.8); }
    tikla(P.faturaBtn[0], P.faturaBtn[1]); delay(0.6);
    tikla(P.satis[0], P.satis[1]); delay(0.6);
    tikla(P.perakende[0], P.perakende[1]);
    for (var fb = 0; fb < 40; fb++) {
      if (pencere(/SCF2201/)) { faturaAcildi = true; break; }
      var hp = pencere(/^Hata/);
      if (hp) {
        var hm = metni(hp);
        if (!/Seçili kayıt yok/.test(hm)) hata('DİA hatası: ' + hm);
        var hTamam = bekleBul(hp, 'hataTamam', function (c, r) { return r === 'AXButton' && /Tamam/.test(ad(c)); }, 2);
        if (hTamam) bas(hTamam); else tus(36);
        for (var hk = 0; hk < 8 && pencere(/^Hata/); hk++) delay(0.25);
        log.push('  (cari satırı seçili değildi, yeniden seçildi)');
        break;
      }
      delay(0.25);
    }
  }
  if (!faturaAcildi) hata('Fatura ekranı açılmadı (cari satırı seçilemedi ya da menü açılmadı)');
  delay(0.5);

  olc('fatura-ekranı');
  // 3) "E-Fatura sistemine kayıtlı değil" uyarısı → Evet
  //    Geç gelebilir; aşağıdaki her adımda yeniden bakılıyor.
  var sorulduMu = false;
  for (var i = 0; i < 10 && !sorulduMu; i++) { sorulduMu = eFaturaSorusu(); if (!sorulduMu) delay(0.3); }

  olc('evet');
  // 4) Gereken alanları tek taramada bul
  // DİA fatura ekranını parça parça kuruyor ve cari alanlarını uyarıdan sonra geç dolduruyor:
  // gereken TÜM alanlar bulunana kadar bekle (en çok ~10 sn).
  var fat = pencere(/SCF2201/), e = {}, alanSon = Date.now() + (acma === 0 ? 12000 : 25000), KOD_RE = /^\d{3}\.\d{2}\.\d+$/;
  var KOSUL = {
    // Doğru cari açıldı mı: seçilen cari kodu biliniyorsa Hesap Kodu alanına (cari kodu biçimindeki alan), bilinmiyorsa ünvana bak.
    // Alan bulunduktan sonra değeri hızlıca yeniden okunur; DİA cariyi geç doldurabiliyor.
    unvan: function (c, r) { return r === 'AXTextField' && (secilenKod ? KOD_RE.test(deger(c).trim()) : buyuk(deger(c).normalize('NFC')) === hedef.normalize('NFC')); },
    faturaNo: function (c, r) { return r === 'AXTextField' && ad(c) === 'Fatura No'; },
    diger: function (c, r) { return r === 'AXRadioButton' && /^3 Di/.test(ad(c)); }
  };
  // Ağaç bayatsa yedek kanıt: ekran noktalarından okunan değerlerde seçilen kod ya da siparişin e-postası
  var GRUP = {
    faturaEfGrubu: function (c, r) { return r === 'AXGroup' && ad(c) === 'E-Fatura & E-Arşiv'; },
    faturaCariGrubu: function (c, r) { return r === 'AXGroup' && ad(c) === 'Cari Hesap Bilgileri'; }
  };
  var hazir = false, gorulenKod = '', cariKaniti = '', gr = {}, alanTazelendi = false, alanBas = Date.now();
  do {
    if (eFaturaSorusu()) sorulduMu = true;
    bulCok(fat, KOSUL, e);
    if (e.unvan && secilenKod) gorulenKod = deger(e.unvan).trim();
    if (e.unvan && (!secilenKod || gorulenKod === secilenKod)) cariKaniti = 'ağaç';
    else if (secilenKod && e.faturaNo && e.diger) {
      bulCok(fat, GRUP, gr);
      var nd = noktaDegerleri([gr.faturaEfGrubu, gr.faturaCariGrubu].filter(Boolean));
      if (nd[secilenKod]) cariKaniti = 'ekran: hesap kodu';
      else if (ep && Object.keys(nd).some(function (v) { return v.toLowerCase() === ep; })) cariKaniti = 'ekran: e-posta ' + ep;
    }
    hazir = !!(cariKaniti && e.faturaNo && e.diger);
    // 6 sn'de hâlâ kanıt yoksa ağaç bayat olabilir: bir kez tazele, bulunanları sıfırla
    if (!hazir && !alanTazelendi && Date.now() - alanBas > 6000) { alanTazelendi = true; agacTazele('fatura ekranı alanları'); e = {}; gr = {}; continue; }
    if (!hazir) delay(0.4);
  } while (!hazir && Date.now() < alanSon);
  // Alanlar okunamadıysa (cari YANLIŞ değil, yalnızca görünmüyor) DİA'nın ağacı bayattır: ilk denemede fatura
  // ekranını kaydetmeden kapatıp yeniden aç (20.10.2026, Burcu Nur Uslu: Fatura No alanı ağaçta yoktu; DİA'yı
  // etkinleştirmek düzeltmedi, yeni açılan ekranın ağacı temiz geliyor). Fatura No henüz alınmadı, numara harcanmaz.
  var yanlisCari = !cariKaniti && secilenKod && gorulenKod && gorulenKod !== secilenKod;
  if (acma === 0 && !yanlisCari && !(cariKaniti && e.faturaNo && e.diger)) {
    log.push('  (fatura ekranı DİA\'da okunamıyordu' + (e.faturaNo ? '' : ': Fatura No') + '; kaydetmeden kapatılıp yeniden açılıyor)');
    faturaEkraniniKapat();
    continue;
  }
  if (!cariKaniti) {
    if (secilenKod && gorulenKod && gorulenKod !== secilenKod) hata('Fatura ekranında Hesap Kodu ' + gorulenKod + ', beklenen ' + secilenKod + ' (yanlış cari açılmış olabilir)');
    hata(secilenKod ? 'Fatura ekranında Hesap Kodu okunamadı (beklenen ' + secilenKod + ')' : 'Fatura ekranında ünvan "' + hedef + '" görünmedi');
  }
  if (cariKaniti !== 'ağaç') log.push('  Cari doğrulama: ' + cariKaniti + ' (DİA alanları erişilebilirlikte bayattı)');
  ['faturaNo', 'diger'].forEach(function (k) { if (!e[k]) hata('Fatura ekranında bulunamadı: ' + k); });
  break;
  }

  // Soru henüz gelmediyse, cari dolduktan sonra gelme ihtimaline karşı kısa bir süre daha bak
  for (var gs = 0; gs < 6 && !sorulduMu; gs++) { sorulduMu = eFaturaSorusu(); if (!sorulduMu) delay(0.25); }

  olc('alan-tarama');
  // 5) Fatura No: sil, E, F1
  for (var fd = 0; fd < 4; fd++) {
    eFaturaSorusu();
    if (fd === 0) s(function () { e.faturaNo.focused = true; });
    else {   // AX odağı tutmadıysa alanın ortasına gerçekten tıkla
      var fp = s(function () { return e.faturaNo.position(); }), fs = s(function () { return e.faturaNo.size(); });
      if (fp && fs) tikla(fp[0] + fs[0] / 2, fp[1] + fs[1] / 2);
    }
    delay(0.4);
    tus(0, 'command down'); tus(51); delay(0.3);
    if (!deger(e.faturaNo)) break;
  }
  if (deger(e.faturaNo)) { var ac = pencere(/^Uyarı/); hata('Fatura No temizlenemedi' + (ac ? ' (açık uyarı: ' + metni(ac) + ')' : '')); }
  eFaturaSorusu();
  yaz('E'); delay(0.2); tus(122);
  var no = '';
  for (var fn = 0; fn < 32 && !/^ETC\d+$/.test(no); fn++) { delay(0.25); no = deger(e.faturaNo); }   // en çok ~8 sn
  if (!/^ETC\d+$/.test(no)) hata('Fatura No beklenen biçimde değil: ' + no);
  var onceki = jsonOku(KLASOR + '/kesilenler.json');
  for (var sn in onceki) if (onceki[sn].faturaNo === no) hata('DİA ' + no + ' numarasını verdi ama bu numara daha önce ' + onceki[sn].isim + ' faturasında kullanıldı. DİA\'da numarayı kontrol edin');
  log.push('  Fatura No: ' + no);
  SON = { faturaNo: no };

  olc('fatura-no');
  // 6) Kalemler: kod → (beden) → miktar → fiyat. Yeni satır: önceki satırın Döviz hücresi + iki kez Enter.
  o.kalemler.forEach(function (k, j) {
    eFaturaSorusu();
    KALEMLER_BASLADI = true;
    if (j === 0) tikla(P.kalemKodu[0], P.kalemKodu[1]);
    else {
      tikla(P.kalemDoviz[0], P.kalemDoviz[1] + (j - 1) * P.satirYuksekligi); delay(0.5);
      tus(36); delay(0.6); tus(36); delay(1);
    }
    var saatOnce = new Date();
    yaz(k.stok); tus(48); delay(1.6);
    // DİA kodu tanımazsa durum çubuğuna "İlgili Kayıt/kayıtlar Bulunamadı" yazar; kalemi boş bırakıp devam etme
    var dc = (durum(fat).match(/(\d\d):(\d\d) \| \[([^\]]*)\] İlgili Kayıt\/kayıtlar Bulunamadı/) || null);
    // Durum çubuğu DİA'yı kullanan herkesin mesajını gösterir: başka kullanıcının mesajıysa yok say (kod gerçekten
    // tanınmadıysa kalem boş kalır, G. Toplam kontrolü kaydetmeden durdurur)
    var benimKullanici = diaKullanici();
    if (dc && benimKullanici && dc[3].trim().toLocaleLowerCase('tr') !== benimKullanici) dc = null;
    if (dc) {
      var dk = Number(dc[1]) * 60 + Number(dc[2]), simdi = saatOnce.getHours() * 60 + saatOnce.getMinutes();
      if (dk >= simdi) bilinmeyenStokKaydet(k.stok, o);
      if (dk >= simdi) hata('DİA "' + k.stok + '" stok kodunu bulamadı. Doğru DİA kodunu bana yazın, çeviri listesine ekleyeyim');
    }
    var varyant = null;
    for (var v = 0; v < (k.beden !== null ? 8 : 2) && !varyant; v++) { varyant = pencere(/SCF2010/); if (!varyant) delay(0.4); }
    if (varyant && k.beden === null) hata(k.stok + ' bedenli bir ürün; siparişe "Beden:" satırı ekleyin');
    if (!varyant && k.beden !== null) hata(k.stok + ' için beden penceresi açılmadı; beden gerekmiyorsa "Beden:" satırını silin');
    if (varyant) {
      // Beden satırı (ilk satır) × beden sütunu hücresine adet yaz, Ekle'ye bas.
      var vp = varyant.position();
      tikla(vp[0] + P.bedenIlkSutun + k.beden * P.bedenSutunAraligi, vp[1] + P.bedenSatir);
      yaz(k.adet); tus(48); delay(0.6);
      var ekle = bekleBul(varyant, 'ekleDugmesi', function (c, r) { return r === 'AXButton' && s(function () { return c.description(); }) === '[F2] Ekle'; }, 4);
      if (ekle) { one(); bas(ekle); }
      else {
        if (!pencere(/SCF2010/)) hata('Beden penceresi kapandı, Ekle\'ye basılamadı');   // F2 fatura ekranına gitmesin (orada Kaydet)
        one(); s(function () { varyant.focused = true; }); tus(120); log.push('  (beden penceresinde Ekle görünmedi, F2 ile eklendi)');
      }
      delay(1.5);
      if (pencere(/SCF2010/)) hata('Beden penceresi kapanmadı');
      tus(48); delay(0.6);                 // Miktar otomatik doldu, fiyata geç
    } else {
      yaz(k.adet); tus(48); delay(0.6);
    }
    yaz(k.fiyatGiris); tus(48); delay(1.6);
    log.push('  Ürün ' + (j + 1) + ': ' + k.stok + (k.bedenAd ? ' (' + k.bedenAd + ')' : '') + ' ' + k.adet + ' x ' + k.fiyat);
  });
  // Fiyatlar verildiği gibi yazılır; G. Toplam erişilebilirlik üzerinden güvenilir okunamadığı için kontrol edilmez.

  // 7) Faturalanacak tutar verildiyse: İndirim satırı → Türü "G.Toplamı Eşitle", Değer = faturalanacak tutar
  // Bedenli üründen sonra DİA alt sekmeyi "C Varyant"a geçiriyor; eşitle tıklamaları o zaman Varyant tablosuna
  // gidiyordu (Aslıhan Abay, 21.10.2026: kaydetmeden durdu, G. Toplam 497,15). Önce "A İndirim & Masraflar"ı aç.
  function indirimSekmesiAc() {
    var sk = bekleBul(fat, 'indirimSekmesi', function (c, r) { return r === 'AXRadioButton' && /İndirim.*Masraf/i.test(ad(c) || ''); }, 4);
    if (!sk) { log.push('  (İndirim & Masraflar sekmesi bulunamadı)'); return; }
    one(); bas(sk); delay(0.6);
    if (s(function () { return sk.value(); }) != 1) {   // AXPress tutmadıysa sekme başlığına gerçek tıklama
      var p = s(function () { return sk.position(); }), z = s(function () { return sk.size(); });
      if (p && z) { tikla(p[0] + z[0] / 2, p[1] + z[1] / 2); delay(0.6); }
    }
  }
  function esitleUygula() {
    indirimSekmesiAc();
    tikla(P.indirimTuru[0], P.indirimTuru[1]); delay(0.4);
    tikla(P.indirimTuru[0], P.indirimTuru[1], 2); delay(0.9);       // çift tık listeyi açar
    tikla(P.gToplamiEsitle[0], P.gToplamiEsitle[1]); delay(0.9);   // listenin 6. seçeneği; odak Değer'e geçer
    yaz(o.esitleGiris); tus(48); delay(1.5);
    tikla(P.indirimDovizTL[0], P.indirimDovizTL[1]); delay(0.8);   // Tab'dan sonra açılan Döviz listesinde TL'yi seç
  }
  if (o.esitle) { esitleUygula(); log.push('  G.Toplamı Eşitle: ' + o.esitle); }

  // 7b) KAYDETMEDEN ÖNCE G. Toplam'ı doğrula (20.10.2026, Aslıhan Abay: eşitle DİA'da tutmamış, fatura indirimsiz
  //     497,15 kesilmişti; doğrusu 427,44). Eşitlenen siparişte tam, diğerlerinde ±1 kuruş tutmalı.
  //     Tutmazsa eşitle bir kez daha uygulanır; yine tutmazsa KAYDETMEDEN durulur.
  var beklenenK = beklenenToplamK(o), gtMetin = '', gtK = null;
  function gtTutuyor() {
    for (var gt = 0; gt < 8; gt++) {
      gtMetin = gToplamOku(fat); gtK = kurusOku(gtMetin);
      if (gtK !== null && Math.abs(gtK - beklenenK) <= (o.esitle ? 0 : 1)) return true;
      delay(0.4);
    }
    return false;
  }
  var gtOk = beklenenK === null || gtTutuyor();
  if (!gtOk && gtK === null) { agacTazele('G. Toplam okunamadı'); gtOk = gtTutuyor(); }
  if (!gtOk) {
    if (o.esitle) { log.push('  (G. Toplam ' + (gtMetin || 'okunamadı') + ', beklenen ' + tl(beklenenK) + ': eşitle yeniden uygulanıyor)'); esitleUygula(); }
    if (!o.esitle || !gtTutuyor())
      hata('Fatura KAYDEDİLMEDİ: DİA\'da G. Toplam ' + (gtMetin || '(okunamadı)') + ', olması gereken ' + tl(beklenenK) +
        '. DİA ekranında tutarı/indirimi düzeltip Kaydet\'e elle basın ya da Vazgeç deyin');
  }
  if (beklenenK !== null) log.push('  G. Toplam doğrulandı: ' + gtMetin);

  eFaturaSorusu();
  olc('kalemler');
  // 8) 3 Diğer: kargo + gönderim tarihi
  // Kargo Bilgileri bölümü ancak bu sekmeye geçince ağaçta oluşuyor.
  // Sekmeye önce erişilebilirlikle bas; tutmazsa sekme başlığına gerçek tıklama yap.
  var kargoGrubu = null, kf = null;
  function kargoAlani() {
    return cocuklar(kargoGrubu).filter(function (c) {
      var p = s(function () { return c.position(); }); return rol(c) === 'AXTextField' && p && Math.abs(p[0] - 990) < 4 && Math.abs(p[1] - 295) < 4;
    })[0] || null;
  }
  for (var k = 0; k < 8 && !kf; k++) {
    if (k === 0) { one(); bas(e.diger); }
    else if (k === 2 || k === 6) tikla(P.digerSekme[0], P.digerSekme[1]);
    else if (k === 4) agacTazele('kargo bölümü');   // sekme açık ama ağaç bayat olabilir
    delay(0.8);
    kargoGrubu = bul(fat, 'kargoGrubu', function (c, r) { return r === 'AXGroup' && ad(c) === 'Kargo Bilgileri'; });
    if (kargoGrubu) kf = kargoAlani();
  }
  if (!kargoGrubu) hata('3 Diğer sekmesinde Kargo Bilgileri bulunamadı');
  if (!kf) hata('Kargo Firması alanı yok');
  // Alan ağaçta ölürse değeri ekran noktasından oku
  function kargoDegeri() { return deger(kf) || noktaDegeri(1050, 306); }
  // İmleci kargo alanına koy ve GERÇEKTEN girdiğini doğrula; girmezse alana gerçek tıklama yap.
  // (Tutmazsa "t"+Enter kalemdeki açıklama hücresine gidebilir.)
  var kfOdak = false;
  for (var ko = 0; ko < 3 && !kfOdak; ko++) {
    if (ko === 0) s(function () { kf.focused = true; });
    else { var kp = s(function () { return kf.position(); }), ks = s(function () { return kf.size(); }); if (kp && ks) tikla(kp[0] + ks[0] / 2 - 20, kp[1] + ks[1] / 2); }
    delay(0.4);
    kfOdak = !!s(function () { return kf.focused(); });
  }
  if (!kfOdak) hata('İmleç Kargo Firması alanına girmedi');
  yaz(o.kargo); tus(36);
  // DİA önce yazılan harfi ("T") gösterip sonra tam ada ("TRENDYOL EXPRESS") tamamlıyor: tam adı bekle (en çok ~5 sn)
  // NFC: DİA "İ"yi ayrışık biçimde (I + nokta) döndürebilir
  function kb(x) { return buyuk(String(x || '').normalize('NFC')).normalize('NFC'); }
  var kargo = '', kargoBeklenen = kb(o.kargoAd).split(' ')[0];
  function kargoTutuyor(v) { return kb(v).indexOf(kargoBeklenen) >= 0; }
  // Ağaçtaki değer bazen yazılan harflerde takılı kalıyor: ekranda "HEPSİJET" yazarken ağaç 5 sn'den uzun "HEPSİ" dedi,
  // biraz sonra doğru değeri verdi (22.10.2026 Sevgi Pelin; 20.10.2026'da "T"). Hem ağaçtan hem ekran noktasından okunur;
  // gelmezse önce ağaç tazelenir, sonra odak alandan çıkarılır (Tab: DİA değeri işler). Kargo gerçekten yanlışsa yine durur.
  function kargoOku(sn) {
    for (var kg = 0; kg < sn * 4; kg++) {
      var adaylar = [deger(kf), noktaDegeri(1050, 306)];
      kargo = adaylar.filter(kargoTutuyor)[0] || adaylar[0] || adaylar[1] || '';
      if (kargoTutuyor(kargo)) return true;
      delay(0.25);
    }
    return false;
  }
  var kargoTamam = kargoOku(3);
  if (!kargoTamam) {
    log.push('  (kargo alanı "' + kargo + '" gösteriyor; ağaç tazeleniyor)');
    agacTazele('kargo değeri');
    kargoGrubu = bul(fat, 'kargoGrubu', function (c, r) { return r === 'AXGroup' && ad(c) === 'Kargo Bilgileri'; }) || kargoGrubu;
    kf = kargoAlani() || kf;
    kargoTamam = kargoOku(3);
  }
  if (!kargoTamam && s(function () { return kf.focused(); })) {
    log.push('  (kargo değeri hâlâ "' + kargo + '"; odak alandan çıkarılıyor)');
    tus(48); delay(0.8);   // Tab
    kargoTamam = kargoOku(3);
  }
  delay(0.3);
  if (!kargoTamam) hata('Kargo firması "' + kargo + '" geldi, beklenen ' + o.kargoAd);
  if (kargo && kargoTamam) log.push('  Kargo: ' + kargo);
  // Kargodan sonra odak her zaman Gönderim Tarihi'ne geçmiyor (bazen tabloya dönüyor); alana doğrudan tıkla.
  tikla(P.gonderimTarihi[0], P.gonderimTarihi[1]); delay(0.4);
  yaz(o.tarih); tus(48); delay(0.8);
  olc('kargo-tarih');
}

function dugme(w, aciklama) {
  return bekleBul(w, 'dugme:' + aciklama + ':' + (s(function () { return w.name(); }) || '').slice(0, 20), function (c, r) { return r === 'AXButton' && s(function () { return c.description(); }) === aciklama; }, 3);
}

// Kayıttan sonra gelen ve kaydı bozmayan DİA uyarıları. Başka bir kullanıcı aynı anda fiş açınca DİA,
// fişi bir sonraki numarayla kaydedip bunu liste ekranına dönüldükten SONRA bildirebiliyor (20.10.2026, Savaş Yavuz).
var ZARARSIZ_UYARI = /fiş numarası kullanıldığından\s*(\d+)\s*fiş numarası verilmiştir|Fatura Kaydedilmiştir|mükerrer belge no kaydedildi/i;
function zararsizUyariKapat(d) {
  var mt = metni(d).replace(/^Uyarı!?\s*/, '').replace(/\s*Uyarı!?$/, '');
  if (!ZARARSIZ_UYARI.test(mt)) return null;
  var t = bekleBul(d, 'tamamDugmesi', function (c, r) { return r === 'AXButton' && ad(c).trim() === 'Tamam'; }, 3);
  if (t) bas(t); else { one(); tus(36); }
  for (var i = 0; i < 12 && pencere(/^Uyarı/); i++) delay(0.25);
  log.push('  Uyarı: ' + mt);
  var yeni = mt.match(ZARARSIZ_UYARI);
  if (yeni && yeni[1]) SON.fis = yeni[1];
  return mt;
}
function kaydet() {
  var logBasi = log.length;   // yalnızca bu faturanın uyarılarına bak
  var fat = pencere(/SCF2201/) || hata('Fatura ekranı açık değil');
  var k = dugme(fat, '[F2] Kaydet');
  if (k) { one(); bas(k); }
  else {
    // Qt alttaki düğme şeridini (Kaydet, Kaydet & Yeni, Vazgeç) bazen erişilebilirlik ağacından düşürüyor: ekranda
    // görünüyor, o noktada boş eleman var, ağaç tazelemek de getirmiyor (22.10.2026, Naci Tuncer). Ödeme ekranındaki
    // gibi DİA'nın kendi kısayolu F2 (Kaydet) kullanılır; işe yaramazsa aşağıdaki 15 sn beklemesi durdurur.
    if (!pencere(/SCF2201/)) hata('Fatura ekranı kapandı, Kaydet\'e basılamadı');
    one(); s(function () { fat.focused = true; }); tus(120);   // F2
    log.push('  (fatura ekranında Kaydet düğmesi görünmedi, F2 ile kaydedildi)');
  }
  // Kaydet'ten sonra ödeme ekranı, bir uyarı penceresi ya da (ödeme planı yoksa) doğrudan liste gelebilir.
  // Düğme ağaçta olsa da DİA erişilebilirlik "bas" komutuna bazen tepki vermiyor (22.10.2026, Göksel Erkan Çetin ödeme
  // ekranında: düğme vardı, etkindi, basıldı, hiçbir şey olmadı). Normalde ödeme ekranı ~1,2 sn'de geliyor; 4 sn'de bir şey
  // olmazsa düğmenin ekrandaki yerine gerçek fare tıklaması, 10 sn'de F2 (geçmişte en yavaşı 3,3 sn).
  var kp = k && s(function () { return k.position(); }), kb = k && s(function () { return k.size(); });
  var od = null, uyariVar = false, listeyeDondu = false;
  for (var w8 = 0; w8 < 80 && !od && !uyariVar && !listeyeDondu; w8++) {
    delay(0.25);
    od = pencere(/SCF4200/);
    uyariVar = dia.windows().some(function (w) { return s(function () { return w.subrole(); }) === 'AXDialog'; });
    listeyeDondu = !pencere(/SCF2201/) && !!pencere(/SCF1100/);
    if (od || uyariVar || listeyeDondu || !pencere(/SCF2201/)) continue;
    if (w8 === 24 && kp && kb) { log.push('  (Kaydet\'e basılınca bir şey olmadı; düğmeye fareyle tıklandı)'); tikla(kp[0] + kb[0] / 2, kp[1] + kb[1] / 2); }
    if (w8 === 40 && k) { log.push('  (Kaydet hâlâ çalışmadı; F2 denendi)'); one(); s(function () { fat.focused = true; }); tus(120); }
  }
  olc('kaydet-ödeme-ekranı');
  function odemeEkraniniKaydet(od) {
    delay(0.6);
    // DİA bazen ödeme ekranındaki Kaydet düğmesini erişilebilirlik ağacında göstermiyor:
    // ~3 sn tekrar ara, yoksa DİA'nın kendi kısayolu F2'ye (Kaydet) bas.
    // Düğme bulunsa bile basış bazen işlemiyor (Göksel Erkan Çetin, 22.10.2026): sırayla düğme → ekrandaki yerine gerçek
    // fare tıklaması → F2 denenir; her denemeden sonra ekranın kapanması (ya da bir uyarı gelmesi) beklenir.
    var k2 = dugme(od, '[F2] Kaydet');   // kendi içinde ~3 sn bekler
    var p2 = k2 && s(function () { return k2.position(); }), b2 = k2 && s(function () { return k2.size(); });
    function kapandi(sn) { for (var t = 0; t < sn * 4; t++) { if (!pencere(/SCF4200/) || pencere(/^Uyarı/)) return true; delay(0.25); } return false; }
    var yollar = [];
    if (k2) yollar.push(['düğme', function () { one(); bas(k2); }]);
    if (p2 && b2) yollar.push(['fare tıklaması', function () { tikla(p2[0] + b2[0] / 2, p2[1] + b2[1] / 2); }]);
    yollar.push(['F2', function () { one(); s(function () { od.focused = true; }); tus(120); }]);
    for (var y = 0; y < yollar.length; y++) {
      // Ekran zaten kapandıysa (ör. geç işlenen bir basış kaydetti) hata verme; kaydın olup olmadığına aşağıdaki onay bakar
      if (!pencere(/SCF4200/)) { if (y === 0) log.push('  (ödeme ekranı Kaydet\'e basılmadan kapandı; kayıt onayına bakılacak)'); return; }
      yollar[y][1]();
      if (kapandi(5)) { if (y > 0 || !k2) log.push('  (ödeme ekranında Kaydet ' + yollar[y][0] + ' ile çalıştı)'); return; }
    }
    hata('Ödeme ekranında Kaydet çalışmadı (düğme, fare ve F2 denendi); DİA ekranında Kaydet\'e elle basın');
  }
  if (od) odemeEkraniniKaydet(od);
  else if (!uyariVar && !listeyeDondu) {
    hata('Kaydet\'e basıldı ama DİA 20 sn içinde ne ödeme ekranını ne de bir uyarı gösterdi');
  } else {
    // Kaydet'ten hemen sonra görülen pencere geçici olabilir (Kilic Ali Akyüz, 21.10.2026: bir AXDialog göründü,
    // ödeme ekranı ondan sonra geldi; uygulama ödeme ekranında Kaydet'e basmadan listeyi bekleyip durdu).
    // Bir "Uyarı" ya da listeye dönüş yoksa ödeme ekranını ~6 sn daha bekle.
    for (var g2 = 0; g2 < 24 && !od; g2++) {
      od = pencere(/SCF4200/);
      if (!od) { if (pencere(/^Uyarı/) || (!pencere(/SCF2201/) && pencere(/SCF1100/))) break; delay(0.25); }
    }
    if (od) { log.push('  (ödeme ekranı geç geldi)'); odemeEkraniniKaydet(od); }
    else log.push('  (ödeme ekranı gelmedi' + (uyariVar ? ', uyarı var' : ', doğrudan listeye dönüldü') + ')');
  }
  for (var i = 0; i < 10; i++) {
    // Sonraki uyarı biraz geç gelebilir: "kalmadı" demeden önce ~1,5 sn yokla
    var d = null;
    for (var uy = 0; uy < 6 && !d; uy++) {
      d = pencere(/^Uyarı/);
      if (!d) { if (pencere(/SCF1100/) && !pencere(/SCF2201|SCF4200/) && uy >= 2) break; delay(0.25); }
    }
    if (!d) break;
    var mt = metni(d).replace(/^Uyarı!?\s*/, '').replace(/\s*Uyarı!?$/, '');
    var t = bekleBul(d, 'tamamDugmesi', function (c, r) { return r === 'AXButton' && ad(c).trim() === 'Tamam'; }, 3);
    if (/hata|başarısız|kaydedilemedi/i.test(mt)) hata('Hata uyarısı: ' + mt);
    if (!t) {
      // Tamam düğmesi ağaçta yoksa: yalnızca bilinen bilgi uyarılarında Enter (varsayılan düğme Tamam) — 20.10.2026'da
      // "mükerrer belge no" uyarısında düğme görünmediği için durmuştu
      if (!ZARARSIZ_UYARI.test(mt)) hata('DİA bir soru sordu, otomatik cevaplanmadı: ' + mt);
      one(); tus(36); delay(0.7);
      if (pencere(/^Uyarı/) && metni(pencere(/^Uyarı/)).indexOf(mt.slice(0, 30)) >= 0) hata('Uyarı kapanmadı: ' + mt);
      log.push('  Uyarı (Enter ile): ' + mt);
      continue;
    }
    bas(t); delay(0.7);
    if (pencere(/^Uyarı/) && metni(pencere(/^Uyarı/)).indexOf(mt.slice(0, 30)) >= 0) {   // basış işlemediyse fareyle
      var tp = s(function () { return t.position(); }), tb = s(function () { return t.size(); });
      if (tp && tb) { tikla(tp[0] + tb[0] / 2, tp[1] + tb[1] / 2); delay(0.7); }
    }
    log.push('  Uyarı: ' + mt);
  }
  olc('uyarılar');
  // Ödeme ekranı uyarılardan sonra açık kaldıysa (geç geldi) şimdi kaydet
  var odGec = pencere(/SCF4200/);
  if (odGec && !pencere(/^Uyarı/)) { log.push('  (ödeme ekranı uyarılardan sonra açık: kaydediliyor)'); odemeEkraniniKaydet(odGec); }
  var liste = bekle(/SCF1100/, 10); delay(0.4);
  // Durum çubuğu DİA'yı kullanan herkesin mesajını gösterir; başka birinin mesajı gelmiş olabilir.
  // Bu yüzden uyarılardaki "(Fatura Kaydedilmiştir.)" da onay sayılır.
  // Kayıt onayı üç yoldan gelebilir:
  //  1) Durum çubuğunda "«fişno» fiş nolu «Fatura» eklenmiştir" (başka bir DİA kullanıcısının mesajı bunu ezebilir)
  //  2) Uyarılarda "(Fatura Kaydedilmiştir.)"
  //  3) Fatura ve ödeme ekranlarının hatasız kapanması (DİA kaydedemezse fatura ekranı açık kalır)
  var onay = '';
  for (var od2 = 0; od2 < 16 && !onay; od2++) {
    onay = ((durum(liste) || '').match(/«\d+» fiş nolu «Fatura» eklenmiştir/) || [''])[0];
    if (!onay) {
      var gec = pencere(/^Uyarı/);
      if (gec) {
        // Geç gelen uyarı: zararsızsa (fiş numarası değişti) kapat ve onayı aramaya devam et; bilinmiyorsa dur
        if (zararsizUyariKapat(gec) === null) break;
        continue;
      }
      delay(0.25);
    }
  }
  var uyaridaKayit = log.slice(logBasi).some(function (l) { return /Fatura Kaydedilmiştir/.test(l); });
  var ekranlarKapandi = !pencere(/SCF2201|SCF4200|^Uyarı/) && !!pencere(/SCF1100/);
  if (!onay && !uyaridaKayit && !ekranlarKapandi) hata('Kayıt onayı görülmedi; DİA\'da faturanın kaydedilip kaydedilmediğini kontrol edin');
  log.push('  ' + (onay || (uyaridaKayit ? 'Fatura kaydedildi (DİA uyarısından)' : 'Fatura kaydedildi (fatura ekranı hatasız kapandı; durum çubuğunda başka kullanıcının mesajı vardı)')));
  SON.fis = (onay.match(/«(\d+)»/) || ['', ''])[1] || SON.fis || '';
}

function toplu(siparisler, ilerleme) {
  var kesilen = 0;
  for (var i = 0; i < siparisler.length; i++) {
    var o = siparisler[i], bas0 = Date.now();
    log.push((i + 1) + '/' + siparisler.length + ' ' + ozetSatiri(o));
    if (ilerleme) ilerleme(i, o);
    try { doldur(o); kaydet(); }
    catch (err) { log.push('  DURDU: ' + err.message); return { kesilen: kesilen, duran: o, hata: err.message }; }
    kesilen++;
    log.push('  süre: ' + Math.round((Date.now() - bas0) / 1000) + ' sn');
  }
  return { kesilen: kesilen };
}

// ---------- dosya / günlük ----------
function oku(yol) {
  var str = $.NSString.stringWithContentsOfFileEncodingError($(yol).stringByStandardizingPath, $.NSUTF8StringEncoding, null);
  if (str.isNil()) hata('Dosya okunamadı: ' + yol);
  return str.js;
}
// Kayıt dosyasına yalnızca henüz yazılmamış satırları ekler; kesim yarıda kalsa (uygulama kapansa) bile
// o ana kadarki her şey dosyada olsun diye her faturadan sonra çağrılır.
var LOG_YAZILAN = 0, LOG_BASLIK = false;
// Kesim sırasında log.push her satırı hemen dosyaya yazsın (22.10.2026: uygulama yarıda kapatılınca adımlar kayboluyordu)
function canliGunluk() {
  log.push = function () { var n = Array.prototype.push.apply(log, arguments); s(gunlugeYaz); return n; };
}
function gunlugeYaz() {
  var yol = $.NSHomeDirectory().js + '/Desktop/DİA Fatura Kayıtları.txt';
  if (LOG_YAZILAN > log.length) { LOG_YAZILAN = 0; LOG_BASLIK = false; }   // log sıfırlandı (yeni kesim)
  var ek = (LOG_BASLIK ? '' : '\n=== ' + new Date().toLocaleString('tr-TR') + ' ===\n') + log.slice(LOG_YAZILAN).map(function (l) { return l + '\n'; }).join('');
  if (!ek) return yol;
  var eski = $.NSString.stringWithContentsOfFileEncodingError(yol, $.NSUTF8StringEncoding, null);
  $((eski.isNil() ? '' : eski.js) + ek).writeToFileAtomicallyEncodingError(yol, true, $.NSUTF8StringEncoding, null);
  LOG_YAZILAN = log.length; LOG_BASLIK = true;
  return yol;
}

// ---------- izinler ----------
// İki ayrı izin gerekiyor: Erişilebilirlik (tuş/tıklama, ekran okuma) ve Otomasyon → System Events.
function izinEksik() {
  ObjC.import('ApplicationServices');
  var erisim = $.AXIsProcessTrusted();
  var seHata = null;
  try { dia.windows(); } catch (e) { seHata = e.message + (e.errorNumber ? ' (' + e.errorNumber + ')' : ''); }
  if (erisim && !seHata) return '';
  var eksik = [];
  if (!erisim) eksik.push('• Erişilebilirlik: Sistem Ayarları → Gizlilik ve Güvenlik → Erişilebilirlik → DİA Fatura açık olmalı.');
  if (seHata && /-1743|izin verilmedi|not allowed|not authorized/i.test(seHata)) eksik.push('• Otomasyon: Sistem Ayarları → Gizlilik ve Güvenlik → Otomasyon → DİA Fatura altında "System Events" açık olmalı.');
  if (!eksik.length) eksik.push('• DİA penceresi okunamadı. DİA açık mı?');
  if (!erisim) $.AXIsProcessTrustedWithOptions($({ AXTrustedCheckOptionPrompt: true }));
  return 'İzin eksik:\n\n' + eksik.join('\n') + '\n\nAyarı yaptıktan sonra DİA Fatura\'yı kapatıp yeniden açın.\n\nTeknik bilgi: Erişilebilirlik=' + erisim + (seHata ? ', System Events: ' + seHata : '');
}

// ---------- kesilenler listesi (mükerrer fatura koruması) ----------
function jsonOku(yol) {
  var str = $.NSString.stringWithContentsOfFileEncodingError(yol, $.NSUTF8StringEncoding, null);
  return str.isNil() ? {} : JSON.parse(str.js);
}
function jsonYaz(yol, veri) { $(JSON.stringify(veri, null, 1)).writeToFileAtomicallyEncodingError(yol, true, $.NSUTF8StringEncoding, null); }
// Appwrite eşitlemesi (kullanıcı isteği 26.10.2026): ana kayıt Appwrite, kesilenler.json onun yerel kopyası.
// Kayıt önce yerel dosyaya yazılır (anında, internetsiz de olur), sonra appwrite_sira/ altına ayrı bir dosya olarak bırakılır;
// appwrite_gonder.py arka planda gönderip siler. İnternet yoksa sırada bekler, uygulama açıkken dakikada bir yeniden denenir.
// Açılışta, sipariş çekmeden ve kesimden önce appwriteEsitle() Appwrite'taki kayıtları yerel dosyaya ekler: dosya silinse
// de geri gelir. Buradaki hiçbir hata kesimi durdurmaz.
var AW = { gorev: null, son: 0, sayac: 0, acilis: false };
function appwriteSirala(is) {
  s(function () {
    if (!dosyaVar(KLASOR + '/appwrite_gonder.py')) return;
    var klasor = KLASOR + '/appwrite_sira';
    $.NSFileManager.defaultManager.createDirectoryAtPathWithIntermediateDirectoriesAttributesError(klasor, true, $(), null);
    is.bilgisayar = BILGISAYAR; is.macKullanici = MAC_KULLANICI;
    jsonYaz(klasor + '/' + Date.now() + '-' + ('00' + (AW.sayac++ % 1000)).slice(-3) + '.json', is);   // ad sırası = değişiklik sırası
    appwriteGonder();
  });
}
// neden verilirse kayıt yerelde silindi demektir: Appwrite'ta satır kalır, kaldirildi/kaldirmaNedeni dolar
function appwriteKesilen(siparisNo, kayit, neden) {
  appwriteSirala({ tablo: 'kesilenler', siparisNo: siparisNo, kayit: kayit, kaldirildi: neden ? new Date().toISOString() : null, neden: neden || null });
}
function appwriteRapor(r) { appwriteSirala({ tablo: 'yazdirilanlar', rapor: r }); }
function appwriteGonder() {
  s(function () {
    if (AW.gorev && AW.gorev.isRunning) return;   // çalışan gönderici bitince kalanları bir sonraki kontrol alır
    AW.son = Date.now();
    var g = $.NSTask.alloc.init;
    g.launchPath = '/usr/bin/python3';
    g.arguments = $(['-I', KLASOR + '/appwrite_gonder.py']);
    g.standardOutput = $.NSFileHandle.fileHandleWithNullDevice;   // sonuç appwrite_gunluk.txt'ye yazılır
    g.standardError = $.NSFileHandle.fileHandleWithNullDevice;
    g.launch;
    AW.gorev = g;
  });
}
// Sırada bekleyen varsa dakikada bir gönderir (pencereAdim'den çağrılır)
function appwriteSiraKontrol() {
  if (Date.now() - AW.son < 60000) return;
  AW.son = Date.now();
  var dosyalar = s(function () { return ObjC.deepUnwrap($.NSFileManager.defaultManager.contentsOfDirectoryAtPathError(KLASOR + '/appwrite_sira', null)); }) || [];
  if (dosyalar.some(function (f) { return /^[^.].*\.json$/.test(f); })) appwriteGonder();
}
// Appwrite'taki etkin kesilenleri kesilenler.json'a ekler. Yerelden hiçbir kaydı silmez (silmek mükerrer fatura riskidir);
// gönderilmeyi bekleyen değişikliği olan siparişlere dokunmaz (örn. internetsizken açılan kilit geri gelmesin).
// Dönüş: { tamam: Appwrite'a ulaşıldı mı, eklenen: dosyaya geri eklenen kayıt sayısı }
function appwriteEsitle() {
  var ciktiYol = KLASOR + '/.appwrite_cek.json';
  var cikti = s(function () {
    // Çıktı dosyaya yazılır: boru 64 KB'ta dolup süreci kilitler, boruyu beklerken okumak da pencereyi dondurur
    $.NSFileManager.defaultManager.createFileAtPathContentsAttributes(ciktiYol, $(), $());
    var g = $.NSTask.alloc.init;
    g.launchPath = '/usr/bin/python3';
    g.arguments = $(['-I', KLASOR + '/appwrite_gonder.py', 'cek']);
    g.standardOutput = $.NSFileHandle.fileHandleForWritingAtPath(ciktiYol);
    g.standardError = $.NSFileHandle.fileHandleWithNullDevice;
    g.launch;
    for (var t = 0; t < 450 && g.isRunning; t++) pompala(0.1);   // en çok ~45 sn; beklerken pencere donmasın
    if (g.isRunning) { g.terminate; return null; }
    return oku(ciktiYol);
  });
  s(function () { $.NSFileManager.defaultManager.removeItemAtPathError(ciktiYol, null); });
  var bulut = s(function () { return JSON.parse(cikti); });
  if (!bulut || !bulut.tamam) return { tamam: false, eklenen: 0 };
  var yol = KLASOR + '/kesilenler.json', k = jsonOku(yol), eklenen = 0;
  Object.keys(bulut.kayitlar).forEach(function (no) {
    if (!k[no] && bulut.bekleyen.indexOf(no) < 0) { k[no] = bulut.kayitlar[no]; eklenen++; }
  });
  if (eklenen) jsonYaz(yol, k);
  return { tamam: true, eklenen: eklenen };
}
function kesilenlerVar() { return Object.keys(s(function () { return jsonOku(KLASOR + '/kesilenler.json'); }) || {}).length > 0; }
// Elle kesilen siparişi işaretle (kullanıcı isteği 20.10.2026): kesilenler.json'a "elle: true" ile yazılır,
// uygulama bir daha kesmez. Fatura No isteğe bağlı; girilirse aynı numaranın tekrar verilmesine karşı korur.
function elleKesildiIsaretle(o) {
  var a = Application.currentApplication(); a.includeStandardAdditions = true;
  var r = s(function () {
    return a.displayDialog(o.isim + ' · ' + (o.pazarAd || 'Trendyol') + ' ' + o.siparisNo + '\n\nBu sipariş "DİA\'da elle kesildi" olarak işaretlenecek; uygulama bir daha kesmeyecek.' +
      '\n\nFatura No (isteğe bağlı, örn. ETC2026000001234):',
      { defaultAnswer: '', buttons: ['Vazgeç', 'İşaretle'], defaultButton: 'İşaretle', cancelButton: 'Vazgeç', withTitle: 'Elle kesildi' });
  });
  if (!r) return null;
  var fno = String(r.textReturned || '').toUpperCase().replace(/\s+/g, '');
  if (fno && !/^[A-Z0-9]{3}\d{13}$/.test(fno)) { bilgiVer('Fatura No biçimi tanınmadı: ' + fno + '\nÖrnek: ETC2026000001234. İsterseniz boş bırakabilirsiniz.'); return null; }
  var yol = KLASOR + '/kesilenler.json', k = jsonOku(yol);
  for (var sn in k) if (fno && sn !== o.siparisNo && k[sn].faturaNo === fno) { bilgiVer(fno + ' zaten ' + k[sn].isim + ' siparişinde kayıtlı.'); return null; }
  k[o.siparisNo] = { isim: o.isim, faturaNo: fno, fis: '', tarih: o.tarih, kesim: new Date().toLocaleString('tr-TR'), tutar: o.toplam || '', elle: true,
    bilgisayar: BILGISAYAR, macKullanici: MAC_KULLANICI };
  jsonYaz(yol, k);
  appwriteKesilen(o.siparisNo, k[o.siparisNo]);
  o.kesildi = true; o.elleKesildi = true; o.secili = false;
  return '✓ Elle kesildi' + (fno ? ': ' + fno : '');
}
function elleIsaretiKaldir(o) {
  var a = Application.currentApplication(); a.includeStandardAdditions = true;
  var yol = KLASOR + '/kesilenler.json', k = jsonOku(yol), kayit = k[o.siparisNo];
  if (kayit && !kayit.elle) { bilgiVer('Bu sipariş uygulama tarafından kesildi (' + (kayit.faturaNo || '') + '); işareti kaldırılamaz.'); return false; }
  var r = s(function () {
    return a.displayDialog(o.isim + ' · ' + o.siparisNo + '\n\n"Elle kesildi" işareti kaldırılsın mı? Kaldırılırsa uygulama bu siparişi yeniden kesebilir.',
      { buttons: ['Vazgeç', 'İşareti kaldır'], defaultButton: 'Vazgeç', cancelButton: 'Vazgeç', withTitle: 'Elle kesildi' });
  });
  if (!r || r.buttonReturned !== 'İşareti kaldır') return false;
  if (kayit) { delete k[o.siparisNo]; jsonYaz(yol, k); appwriteKesilen(o.siparisNo, kayit, 'elle işareti kaldırıldı'); }
  o.kesildi = false; o.elleKesildi = false;
  return true;
}
// Kesilmiş siparişin kilidini aç (kullanıcı isteği 21.10.2026): yanlış kesilen fatura DİA'da silindikten/iptal
// edildikten sonra sipariş yeniden kesilebilsin. Kayıt silinmeden önce kesilenler_acilan.json'a arşivlenir.
function kesimKilidiniAc(o) {
  var a = Application.currentApplication(); a.includeStandardAdditions = true;
  var yol = KLASOR + '/kesilenler.json', k = jsonOku(yol), kayit = k[o.siparisNo];
  if (!kayit) { o.kesildi = false; o.elleKesildi = false; return true; }   // kayıt yoksa zaten kilitli değil
  var r = s(function () {
    return a.displayDialog(o.isim + ' · ' + (o.pazarAd || 'Trendyol') + ' ' + o.siparisNo +
      '\nFatura: ' + (kayit.faturaNo || '(numara yok)') + (kayit.fis ? ' · fiş ' + kayit.fis : '') + (kayit.elle ? ' · elle işaretli' : '') +
      (kayit.kesim ? '\nKesim: ' + kayit.kesim : '') +
      '\n\nKilit açılırsa bu sipariş hiç kesilmemiş gibi olur ve uygulama yeniden kesebilir.' +
      '\n\nÖnce DİA\'daki yanlış faturayı silin ya da iptal edin; yoksa aynı sipariş için iki fatura olur.',
      { buttons: ['Vazgeç', 'Kilidi aç'], defaultButton: 'Vazgeç', cancelButton: 'Vazgeç', withTitle: 'Kesim kilidi' });
  });
  if (!r || r.buttonReturned !== 'Kilidi aç') return false;
  var arsivYol = KLASOR + '/kesilenler_acilan.json', arsiv = s(function () { return jsonOku(arsivYol); }) || {};
  var liste = Array.isArray(arsiv.kayitlar) ? arsiv.kayitlar : [];
  liste.push({ siparisNo: o.siparisNo, kayit: kayit, acilis: new Date().toLocaleString('tr-TR') });
  s(function () { jsonYaz(arsivYol, { kayitlar: liste }); });
  delete k[o.siparisNo]; jsonYaz(yol, k);
  appwriteKesilen(o.siparisNo, kayit, 'kilit açıldı');
  o.kesildi = false; o.elleKesildi = false;
  o.bilgi = (o.bilgi || []).filter(function (b) { return !/^Daha önce kesildi/.test(b); });
  return true;
}
// DİA'nın "İlgili Kayıt Bulunamadı" dediği stok kodları (22.10.2026: Murat Yılmaz YSBYH1614.4V4AH her çalıştırmada
// kesimi durduruyordu). Bu kodlu siparişler listede kilitli gelir. Çeviri eklenince kod değişir, kilit kendiliğinden kalkar;
// kod DİA'da tanımlanırsa sağ tık "Stok kodu kilidini kaldır".
function bilinmeyenStoklar() { return s(function () { return jsonOku(KLASOR + '/bilinmeyen_stok.json'); }) || {}; }
function bilinmeyenStokKaydet(kod, o) {
  var b = bilinmeyenStoklar();
  b[kod] = { tarih: new Date().toLocaleString('tr-TR'), siparis: (o.isim || '') + ' ' + (o.siparisNo || '') };
  s(function () { jsonYaz(KLASOR + '/bilinmeyen_stok.json', b); });
}
function bilinmeyenStokIsaretle(liste) {
  var b = bilinmeyenStoklar();
  liste.forEach(function (o) {
    var yok = (o.kalemler || []).map(function (k) { return k.stok; }).filter(function (k, i, a) { return b[k] && a.indexOf(k) === i; });
    if (!yok.length || o.kesildi) return;
    o.stokYok = yok; o.secili = false;
    o.kilit = o.kilit || 'DİA’da stok kodu yok: ' + yok.join(', ') + ' (çevirisini yazın ya da DİA’da tanımlayın)';
    (o.bilgi = o.bilgi || []).push('DİA’da stok kodu yok: ' + yok.join(', ') + ' — kilitli');
  });
}
function bilinmeyenStokKaldir(o) {
  var a = Application.currentApplication(); a.includeStandardAdditions = true;
  var r = s(function () {
    return a.displayDialog(o.isim + '\n\n' + o.stokYok.join(', ') + ' stok kodu DİA\'da tanımlandı mı?\n\nKilit kaldırılırsa uygulama bu kodlu siparişleri kesmeyi dener; ' +
      'DİA kodu yine tanımazsa kesim bu siparişte durur.', { buttons: ['Vazgeç', 'Kilidi kaldır'], defaultButton: 'Kilidi kaldır', cancelButton: 'Vazgeç', withTitle: 'Stok kodu' });
  });
  if (!r || r.buttonReturned !== 'Kilidi kaldır') return false;
  var b = bilinmeyenStoklar();
  o.stokYok.forEach(function (k) { delete b[k]; });
  s(function () { jsonYaz(KLASOR + '/bilinmeyen_stok.json', b); });
  if (/^DİA’da stok kodu yok/.test(o.kilit || '')) o.kilit = '';
  o.bilgi = (o.bilgi || []).filter(function (x) { return !/^DİA’da stok kodu yok/.test(x); });
  o.stokYok = null;
  return true;
}
// Cari Kart Listesi filtre satırının solundaki kırmızı çöp kutusu: tüm filtreleri temizler. 22.10.2026'da kullanıcı onayıyla
// denendi: İsim Ünvan "lokman ekşioğlu" ve Cari "Mehmet Mecit" 0,5 sn içinde boşaldı, pencere açılmadı.
var FILTRE_COP_DENENDI = true;
function listeYuklenmesiniBekle() {
  for (var t = 0; t < 24; t++) { delay(0.25); var h = noktaHucresi(P.ilkCariSatiri[0], P.ilkCariSatiri[1]); if (h && h.trim()) break; }
  delay(1);
}
function filtreleriTemizle(agacKontrol) {   // agacKontrol: ağaçtaki Cari filtresini okuyan işlev (isteğe bağlı)
  if (!FILTRE_COP_DENENDI) return false;
  tikla(P.filtreTemizle[0], P.filtreTemizle[1]);
  for (var t = 0; t < 16; t++) {
    delay(0.25);
    var un = noktaHucresi(P.unvanFiltre[0], P.unvanFiltre[1]), fs = filtreSatiriOku();
    if (un === null && !fs.okunan) continue;   // ekrandan hiçbir hücre okunamadı: "boş" sayma, beklemeye devam
    if (!fs.dolu.length && !(un || '').trim()) {
      log.push('  (filtreler çöp kutusuyla temizlendi)');
      listeYuklenmesiniBekle();   // filtresiz tüm cari listesi yükleniyor; o sırada yapılan çift tık ve yazı kayboluyordu
      return true;
    }
  }
  // Ekran 4 sn boyunca okunamadı: ağaçta Cari filtresi hâlâ doluysa temizlenmemiş say
  var agacta = agacKontrol ? (s(agacKontrol) || '') : '';
  if (agacta) return false;
  log.push('  (filtreler çöp kutusuyla temizlendi; ekrandan doğrulanamadı)');
  listeYuklenmesiniBekle();
  return true;
}
function kesildiOlarakIsaretle(o) {
  if (!o.siparisNo) { yollariKaydet(); return; }
  var yol = KLASOR + '/kesilenler.json', k = jsonOku(yol);
  yollariKaydet();
  k[o.siparisNo] = { isim: o.isim, faturaNo: SON.faturaNo || '', fis: SON.fis || '', tarih: o.tarih, kesim: new Date().toLocaleString('tr-TR'),
    tutar: o.toplam || '', oturum: UI.kesimOturumu || '', bilgisayar: BILGISAYAR, macKullanici: MAC_KULLANICI };
  jsonYaz(yol, k);
  appwriteKesilen(o.siparisNo, k[o.siparisNo]);
}

// ---------- kesilen faturaların listesi: yazdır / PDF / arşiv (kullanıcı isteği 22.10.2026) ----------
// Uygulama hiçbir zaman kendiliğinden yazıcıya göndermez: "Yazdır…" macOS yazdırma penceresini açar, Yazdır'a kullanıcı basar.
// Her liste Masaüstü/Kesilen Fatura Raporları/<yıl>/<ay>/ altına PDF olarak kaydedilir ve yazdirilanlar.json'a arşivlenir;
// pencerede yıl › ay › gün gruplu görünür, oradan yeniden yazdırılabilir ya da PDF'i açılabilir.
var AY_ADLARI = ['Ocak', 'Şubat', 'Mart', 'Nisan', 'Mayıs', 'Haziran', 'Temmuz', 'Ağustos', 'Eylül', 'Ekim', 'Kasım', 'Aralık'];
var RAPOR_KOK = $.NSHomeDirectory().js + '/Desktop/Kesilen Fatura Raporları';
function iki(n) { return ('0' + n).slice(-2); }
function trZaman(d) { return iki(d.getDate()) + '.' + iki(d.getMonth() + 1) + '.' + d.getFullYear() + ' ' + iki(d.getHours()) + ':' + iki(d.getMinutes()); }
function isoGun(d) { return d.getFullYear() + '-' + iki(d.getMonth() + 1) + '-' + iki(d.getDate()); }
function tutarSayi(t) { var v = parseFloat(String(t || '').replace(/\s/g, '').replace(/\./g, '').replace(',', '.')); return isNaN(v) ? 0 : v; }
function dosyaVar(yol) { return !!yol && $.NSFileManager.defaultManager.fileExistsAtPath(yol); }
// "21.10.2026 17:34:34" (kesim) ya da "19.10.2026 elle/uygulama" (eski kayıtların kaynak bilgisi) → Date
function kesimZamani(x) {
  var m = /(\d{1,2})\.(\d{1,2})\.(\d{4})(?:\s+(\d{1,2}):(\d{2})(?::(\d{2}))?)?/.exec(x.kesim || x.kaynak || '');
  return m ? new Date(+m[3], +m[2] - 1, +m[1], +(m[4] || 0), +(m[5] || 0), +(m[6] || 0)) : null;
}
function kesilenSatirlari() {
  var k = jsonOku(KLASOR + '/kesilenler.json'), tutarlar = {};
  (UI.siparisler || []).forEach(function (o) { if (o.siparisNo) tutarlar[o.siparisNo] = o.toplam; });   // eski kayıtlarda tutar yok
  var l = Object.keys(k).map(function (no) {
    var x = k[no], z = kesimZamani(x);
    return { no: no.replace(/^(HB|N11)-/, ''), pazar: /^HB-/.test(no) ? 'Hepsiburada' : /^N11-/.test(no) ? 'N11' : 'Trendyol', isim: x.isim || '', faturaNo: x.faturaNo || '',
      tutar: x.tutar || tutarlar[no] || '', siparis: x.tarih || '', kesim: z ? trZaman(z) : '', t: z ? z.getTime() : 0,
      gun: z ? isoGun(z) : '', oturum: x.oturum || '', elle: !!x.elle };
  });
  l.sort(function (a, b) { return a.t - b.t || a.faturaNo.localeCompare(b.faturaNo); });
  // Son kesim: en son kesim çalışmasında kesilenler. Eski kayıtlarda çalışma bilgisi yok: aralarında en çok 10 dk olan son blok.
  var kesilen = l.filter(function (r) { return r.t && !r.elle; }), sonuncu = kesilen[kesilen.length - 1];
  if (sonuncu && sonuncu.oturum) kesilen.forEach(function (r) { r.son = r.oturum === sonuncu.oturum; });
  else if (sonuncu) {
    sonuncu.son = true;
    for (var i = kesilen.length - 2; i >= 0 && !kesilen[i].oturum && kesilen[i + 1].t - kesilen[i].t <= 10 * 60000; i--) kesilen[i].son = true;
  }
  l.forEach(function (r) { r.son = !!r.son; delete r.oturum; delete r.t; });
  return l;
}
function yazdirilanlar() { var a = s(function () { return jsonOku(KLASOR + '/yazdirilanlar.json'); }) || {}; return Array.isArray(a.raporlar) ? a.raporlar : []; }
function yazdirilanlariYaz(liste) { jsonYaz(KLASOR + '/yazdirilanlar.json', { raporlar: liste }); }
function yazdirmaVerisi() {
  return { satirlar: kesilenSatirlari(), arsiv: yazdirilanlar().map(function (r) {
    return { id: r.id, zaman: r.zaman, gun: r.gun, baslik: r.baslik, adet: r.satirlar.length, toplam: r.toplam, basildi: r.basildi || 0, pdfVar: dosyaVar(r.pdf),
      ara: r.satirlar.map(function (x) { return [x.isim, x.no, x.faturaNo, x.pazar].join(' '); }).join(' ') };   // geçmişte arama: listedeki müşteri / sipariş / fatura no
  }).reverse() };
}
// Kağıt tasarrufu (kullanıcı isteği 22.10.2026): A4'e en az 100 fatura. İki sütun × 57 satır = sayfa başına 114.
// Kesim saati satırlardan çıkarıldı, sayfa başlığında tarih aralığı olarak yazılıyor. Ölçüler pt (yazdırmada CSS px
// 0,75 pt'ye küçülüyordu, sayfanın yalnızca dörtte üçü kullanılıyordu).
var RAPOR_SUTUN_SATIR = 57;
function raporHtml(r) {
  function e(x) { return String(x == null ? '' : x).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  var say = {}, eksik = 0, elleVar = false, gunler = [];
  r.satirlar.forEach(function (x) {
    say[x.pazar] = (say[x.pazar] || 0) + 1; if (!x.tutar) eksik++; if (x.elle) elleVar = true;
    var g = String(x.kesim || '').slice(0, 10); if (g && gunler.indexOf(g) < 0) gunler.push(g);
  });
  var kesimAraligi = gunler.length ? (gunler.length === 1 ? gunler[0] : gunler[0] + ' – ' + gunler[gunler.length - 1]) : '';
  var sayfaBasi = RAPOR_SUTUN_SATIR * 2, sayfaSayisi = Math.max(1, Math.ceil(r.satirlar.length / sayfaBasi));
  var ozet = r.satirlar.length + ' fatura (' + Object.keys(say).map(function (p) { return p + ' ' + say[p]; }).join(', ') + ')' +
    (kesimAraligi ? ' · Kesim: ' + kesimAraligi : '') + ' · Hazırlanma: ' + r.zaman;
  var toplamSatiri = '<tr class="top"><td></td><td colspan="4">Toplam ' + r.satirlar.length + ' fatura' + (eksik ? ' (' + eksik + ' faturada tutar yok)' : '') +
    '</td><td class="s">' + (eksik < r.satirlar.length ? e(r.toplam) + ' ₺' : '—') + '</td></tr>';
  function tablo(dilim, bas, sonMu) {
    return '<table><colgroup><col style="width:19pt"><col><col style="width:15pt"><col style="width:47pt"><col style="width:64pt"><col style="width:38pt"></colgroup>' +
      '<thead><tr><th class="s">#</th><th>Müşteri</th><th></th><th>Sipariş No</th><th>Fatura No</th><th class="s">Tutar</th></tr></thead><tbody>' +
      dilim.map(function (x, i) {
        return '<tr><td class="s">' + (bas + i + 1) + '</td><td class="ad">' + e(x.isim) + (x.elle ? '*' : '') + '</td><td>' + (x.pazar === 'Hepsiburada' ? 'HB' : x.pazar === 'N11' ? 'N11' : 'TY') +
          '</td><td class="m">' + e(x.no) + '</td><td class="m">' + e(x.faturaNo) + '</td><td class="s">' + e(x.tutar) + '</td></tr>';
      }).join('') + (sonMu ? toplamSatiri : '') + '</tbody></table>';
  }
  var sayfalar = [];
  for (var sp = 0; sp < sayfaSayisi; sp++) {
    var bas = sp * sayfaBasi, sol = r.satirlar.slice(bas, bas + RAPOR_SUTUN_SATIR), sag = r.satirlar.slice(bas + RAPOR_SUTUN_SATIR, bas + sayfaBasi);
    var sonSayfa = sp === sayfaSayisi - 1;
    sayfalar.push('<div class="sayfa' + (sonSayfa ? '' : ' kir') + '"><div class="ust"><b>Kesilen Faturalar</b> · Sayfa ' + (sp + 1) + '/' + sayfaSayisi +
      ' · ' + e(r.baslik) + ' · ' + e(ozet) + '</div><div class="ikili">' +
      tablo(sol, bas, sonSayfa && !sag.length) + (sag.length ? tablo(sag, bas + RAPOR_SUTUN_SATIR, sonSayfa) : '<table></table>') + '</div>' +
      (sonSayfa && elleVar ? '<div class="not">* DİA\'da elle kesildi olarak işaretlenen sipariş</div>' : '') + '</div>');
  }
  return '<!doctype html><html lang="tr"><head><meta charset="utf-8"><style>' +
    'body{font:8pt "Helvetica Neue",Helvetica,Arial,sans-serif;color:#000;margin:0}' +
    '.sayfa{width:539pt}.kir{page-break-after:always}' +
    '.ust{font-size:7.5pt;color:#333;margin:0 0 4pt;padding-bottom:2pt;border-bottom:.8pt solid #000;line-height:1.25}' +
    '.ust b{font-size:9.5pt;color:#000}' +
    '.ikili{display:flex;gap:12pt;align-items:flex-start}.ikili table{width:263.5pt;table-layout:fixed;border-collapse:collapse}' +
    'th{text-align:left;font-weight:600;font-size:7pt;border-bottom:.7pt solid #000;padding:1.2pt 1.5pt}' +
    'td{padding:1.5pt 1.5pt;border-bottom:.35pt solid #bbb;line-height:1.15;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}' +
    '.s{text-align:right}.m{font-family:Menlo,monospace;font-size:6.3pt}' +
    'tr.top td{border:0;border-top:.7pt solid #000;font-weight:600;overflow:visible;text-overflow:clip}.not{font-size:7pt;color:#444;margin-top:3pt}' +
    '</style></head><body>' + sayfalar.join('') + '</body></html>';
}
// PDF ayrı süreçte (pdf_yap.js) yapılır: uygulamanın içinde gizli WKWebView sayfası hiç yüklenmiyordu, PDF
// "12 sn'de hazırlanamadı" hatası veriyordu (22.10.2026); aynı kod ayrı osascript sürecinde sorunsuz. Yalnızca dosyaya yazar.
var PDF_BETIGI = KLASOR + '/pdf_yap.js';
function raporCiktisi(r, pdfYol) {
  var htmlYol = KLASOR + '/.rapor_gecici.html', hataYol = KLASOR + '/pdf_yap_hata.txt';
  $(raporHtml(r)).writeToFileAtomicallyEncodingError(htmlYol, true, $.NSUTF8StringEncoding, null);
  $.NSFileManager.defaultManager.createFileAtPathContentsAttributes(hataYol, $(), $());
  var gorev = $.NSTask.alloc.init, boru = $.NSPipe.pipe;
  gorev.launchPath = '/usr/bin/osascript';
  gorev.arguments = $(['-l', 'JavaScript', PDF_BETIGI, htmlYol, pdfYol]);
  gorev.standardOutput = boru;
  gorev.standardError = $.NSFileHandle.fileHandleForWritingAtPath(hataYol);   // macOS'un yazı tipi notları; hata ararken bakılır
  gorev.launch;
  for (var t = 0; t < 600 && gorev.isRunning; t++) pompala(0.1);   // beklerken pencere donmasın
  if (gorev.isRunning) { gorev.terminate; hata('PDF 60 sn\'de oluşmadı; tekrar deneyin'); }
  var cikti = ($.NSString.alloc.initWithDataEncoding(boru.fileHandleForReading.readDataToEndOfFile, $.NSUTF8StringEncoding).js || '').trim();
  if (cikti !== 'TAMAM' || !dosyaVar(pdfYol)) hata('PDF oluşmadı: ' + (cikti || 'pdf_yap.js cevap vermedi'));
}
function raporPdfYaz(r) {
  var d = new Date(r.iso), klasor = RAPOR_KOK + '/' + d.getFullYear() + '/' + AY_ADLARI[d.getMonth()];   // "10 Ekim" ayın 10'u gibi okunuyordu
  $.NSFileManager.defaultManager.createDirectoryAtPathWithIntermediateDirectoriesAttributesError(klasor, true, $(), null);
  var ad = iki(d.getDate()) + '.' + iki(d.getMonth() + 1) + '.' + d.getFullYear() + ' ' + iki(d.getHours()) + '.' + iki(d.getMinutes()) +
    ' - ' + String(r.kisa || 'Liste').replace(/[\/:]/g, '-') + ' (' + r.satirlar.length + ' fatura)';
  r.pdf = klasor + '/' + ad + '.pdf';
  raporCiktisi(r, r.pdf);
  if (!dosyaVar(r.pdf)) hata('PDF kaydedilemedi: ' + r.pdf);
}
function raporYeri(r) { return 'Masaüstü › ' + r.pdf.slice(RAPOR_KOK.length - 'Kesilen Fatura Raporları'.length).split('/').join(' › '); }
// m: sayfadan {islem: 'pdf' | 'yazdir' | 'ac', baslik, kisa, satirlar} ya da geçmişten {islem, id}. Sayfada gösterilecek mesajı döndürür.
function raporIslemi(m) {
  var liste = yazdirilanlar(), r;
  if (m.id) {
    r = liste.filter(function (x) { return x.id === m.id; })[0];
    if (!r) hata('Rapor arşivde bulunamadı');
    if (!dosyaVar(r.pdf)) { raporPdfYaz(r); yazdirilanlariYaz(liste); appwriteRapor(r); }   // PDF silinmiş ya da taşınmışsa arşivdeki satırlardan yeniden yaz
  } else {
    var anahtar = m.baslik + '|' + m.satirlar.map(function (x) { return x.faturaNo || x.no; }).join(','), son = liste[liste.length - 1];
    if (son && son.anahtar === anahtar && dosyaVar(son.pdf)) r = son;   // aynı liste art arda (önce PDF, sonra Yazdır): yeni kayıt açma
    else {
      var d = new Date(), toplam = 0;
      m.satirlar.forEach(function (x) { toplam += tutarSayi(x.tutar); });
      r = { id: d.toISOString(), iso: d.toISOString(), zaman: trZaman(d), gun: isoGun(d), baslik: m.baslik, kisa: m.kisa, anahtar: anahtar,
        toplam: tl(Math.round(toplam * 100)), basildi: 0, satirlar: m.satirlar, bilgisayar: BILGISAYAR, macKullanici: MAC_KULLANICI };
      raporPdfYaz(r);
      liste.push(r); yazdirilanlariYaz(liste); appwriteRapor(r);
    }
  }
  if (m.islem === 'ac') { $.NSWorkspace.sharedWorkspace.openURL($.NSURL.fileURLWithPath(r.pdf)); return ''; }
  if (m.islem !== 'yazdir') return 'PDF kaydedildi: ' + raporYeri(r);
  // Yazdırmayı kullanıcı yapar: PDF Önizleme'de açılır, kontrol edip ⌘P ile basar (uygulama yazıcıya hiçbir şey göndermez)
  var ac = $.NSTask.alloc.init; ac.launchPath = '/usr/bin/open'; ac.arguments = $(['-a', 'Preview', r.pdf]); ac.launch;
  return 'PDF Önizleme\'de açıldı: kontrol edip ⌘P ile yazdırın. Kayıt: ' + raporYeri(r);
}

// ---------- uygulama arayüzü ----------
function uygulama() {
  var app = Application.currentApplication(); app.includeStandardAdditions = true;
  function sor(metin, dugmeler, varsayilan, girdi) {
    var o = { buttons: dugmeler, defaultButton: varsayilan, withTitle: 'DİA Fatura' };
    if (girdi !== undefined) o.defaultAnswer = girdi;
    try { return app.displayDialog(metin, o); } catch (e) { return null; }
  }
  var r = sor('Siparişleri yapıştırın (her sipariş: isim, Stok Kodu, Fiyat, Tarih, Adet, Kargo).',
    ['İptal', 'Dosyadan Oku', 'Devam'], 'Devam', '\n\n\n\n\n\n\n\n');
  if (!r || r.buttonReturned === 'İptal') return;
  var metin = r.textReturned;
  if (r.buttonReturned === 'Dosyadan Oku') {
    var dosya = s(function () { return app.chooseFile({ withPrompt: 'Sipariş dosyasını seçin (.txt)' }); });
    if (!dosya) return;
    metin = oku(dosya.toString());
  }
  var siparisler;
  try { siparisler = coz(metin); } catch (e) { sor('Siparişler okunamadı:\n\n' + e.message, ['Tamam'], 'Tamam'); return; }
  if (!siparisler.length) { sor('Hiç sipariş bulunamadı.', ['Tamam'], 'Tamam'); return; }
  var ozet = siparisler.map(function (o, i) { return (i + 1) + '. ' + ozetSatiri(o); });
  if (ozet.length > 25) ozet = ozet.slice(0, 25).concat(['… ve ' + (ozet.length - 25) + ' sipariş daha']);
  var onay = sor(siparisler.length + ' fatura kesilecek:\n\n' + ozet.join('\n') +
    '\n\nDİA Cari Kart Listesi ekranında açık olmalı. Bitene kadar Mac\'e dokunmayın.', ['İptal', 'Kes'], 'Kes');
  if (!onay || onay.buttonReturned !== 'Kes') return;
  var izin = izinEksik();
  if (izin) { sor(izin, ['Tamam'], 'Tamam'); return; }
  if (!pencere(/SCF1100/)) { sor('DİA\'da Cari Kart Listesi (SCF1100) açık değil. Açıp tekrar deneyin.', ['Tamam'], 'Tamam'); return; }

  var sonuc = toplu(siparisler);
  var yol = gunlugeYaz();
  app.activate();
  if (sonuc.duran) {
    sor(sonuc.kesilen + ' fatura kesildi, sonra durdu.\n\nDuran sipariş: ' + sonuc.duran.isim + '\nNeden: ' + sonuc.hata +
      '\n\nDİA ekranı olduğu gibi bırakıldı; kontrol edip faturayı elle tamamlayın ya da Vazgeç deyin. Kalan siparişleri sonra yeniden verebilirsiniz.\n\nKayıt: ' + yol, ['Tamam'], 'Tamam');
  } else {
    sor(sonuc.kesilen + ' faturanın hepsi kesildi.\n\nKayıt: ' + yol, ['Tamam'], 'Tamam');
  }
}

// ---------- stok kartlarına toplu resim ekleme (21.10.2026) ----------
// Kullanıcı DİA'da Stok-Malzeme Listesi'ni (SCF2300) açıp filtreler. Uygulama tabloyu okur, Resim Sayısı boş olan
// sıradaki satırı bulur (görünmüyorsa tabloyu fare tekerleğiyle kaydırır) ve ona tıklar: Değiştir → kartın Stok Kodu
// beklenen kod mu → Resim kutusu → Resim Listeleme ekranında sayaç "0 / 0" ise ilk kareye çift tık → dosya penceresinde
// ⌘⇧G ile yol → Kaydet → kartta Kaydet. Seçime güvenilmez: DİA kayıttan sonra seçimi başka satıra atabiliyor (HB grubunda
// her kayıttan sonra listenin başına döndü, uygulama resimli kartlara tekrar tekrar girdi).
// Resim yolu ayarlar.json'da "resimYolu"; grup grup rapor resimler.json'da.
var R_LISTE = 'DİA - [SCF2300] Stok-Malzeme Listesi';
var R_KART = 'DİA - [SCF2101] Stok Kart Bilgileri';
var R_RESIM = 'DİA - [SİS5700] Resim Listeleme Ekranı';
var R_DOSYA = 'Resim Dosyasını Seçiniz';

function rPencereler() { return s(function () { return dia.windows.name(); }) || []; }
function rBekle(ad, sn) {   // ad adlı pencere en öne gelene kadar bekler
  for (var t = 0; t < sn * 5; t++) { if (rPencereler()[0] === ad) return true; delay(0.2); }
  return false;
}
function rGovde() { return dia.windows.byName(rPencereler()[0]).uiElements[28].uiElements[3]; }
function rDugme(ad) {
  var b = s(function () { return rGovde().buttons.whose({ name: ad })[0]; });
  if (!b || !s(function () { return b.name(); })) hata('"' + ad + '" düğmesi bulunamadı (' + rPencereler()[0] + ')');
  b.actions['AXPress'].perform();
}
// Kaydet: DİA bazen düğmeyi erişilebilirlik ağacından düşürüyor (ekranda görünse de; 21.10.2026 SİS5700'de görüldü).
// O zaman yanındaki düğmeye göre konumundan gerçek tıklama: Resim ekranında "Görünüm Değiştir"in solunda,
// stok kartında "Kaydet & Yeni"nin solunda (ölçülen: Kaydet 671/715, Görünüm 793, Kaydet & Yeni 813; aralık 2 pt).
function rKaydet() {
  for (var t = 0; t < 10; t++) {
    var b = s(function () { return rGovde().buttons.whose({ name: 'Kaydet' })[0]; });
    if (b && s(function () { return b.name(); })) { b.actions['AXPress'].perform(); return; }
    delay(0.3);
  }
  var komsu = null;
  ['Görünüm Değiştir', 'Kaydet & Yeni'].forEach(function (ad) {
    if (komsu) return;
    var k = s(function () { return rGovde().buttons.whose({ name: ad })[0]; });
    if (k && s(function () { return k.name(); })) komsu = { p: k.position(), sz: k.size() };
  });
  if (!komsu) hata('"Kaydet" düğmesi bulunamadı (' + rPencereler()[0] + ')');
  tikla(komsu.p[0] - 2 - 48, komsu.p[1] + komsu.sz[1] / 2);   // Kaydet 96 pt genişliğinde: ortası
}
// Resim Listeleme ekranındaki "n / m" sayacı ve onu taşıyan 6 karelik alan. Sıra numarasına güvenilmez (Qt sıra değiştiriyor).
function rSayacOku() {
  var gruplar = s(function () { return rGovde().groups(); }) || [];
  for (var i = 0; i < gruplar.length; i++) {
    var v = s(function () { return gruplar[i].staticTexts.value(); }) || [];
    for (var j = 0; j < v.length; j++) if (/^\d+ \/ \d+$/.test(v[j] || '')) return { sayac: v[j], g: gruplar[i] };
  }
  return null;
}
// Kart ekranındaki Resim kutusunda resim görünüyor mu (28.10.2026): bazen resim yüklenmeden kart kaydediliyor, resim
// gitmiyordu. Kutunun erişilebilirlik bilgisi boş/dolu ayırt etmiyor (AXImage, değer yok); DİA penceresinin o bölgesinin
// görüntüsü alınır (DİA arkada olsa da), boş kutu düz beyaz. Ölçülen: resimli kutuda 361 noktanın ~90'ı koyu, boşta 0.
// Ekran Kaydı izni gerekir; izin yoksa null döner (kontrol edilemedi).
ObjC.bindFunction('CGPreflightScreenCaptureAccess', ['bool', []]);
ObjC.bindFunction('CGRequestScreenCaptureAccess', ['bool', []]);
function rEkranIzni() { return !!s(function () { return $.CGPreflightScreenCaptureAccess(); }); }
function rDiaPencereNo() {
  var ad = rPencereler()[0], en = null;
  var liste = s(function () { return ObjC.deepUnwrap(ObjC.castRefToObject($.CGWindowListCopyWindowInfo(1, 0))); }) || [];
  liste.forEach(function (w) {
    if (w.kCGWindowOwnerName !== 'DIAApp3' || w.kCGWindowLayer !== 0) return;
    var a = w.kCGWindowBounds.Width * w.kCGWindowBounds.Height + (w.kCGWindowName === ad ? 1e9 : 0);
    if (!en || a > en.a) en = { no: w.kCGWindowNumber, a: a };
  });
  return en && en.no;
}
function rResimGorunuyor(etiket) {
  if (!rEkranIzni()) return null;
  var kutu = s(function () { return rGovde().uiElements[1].uiElements[0].images[0]; });
  var p = s(function () { return kutu.position(); }), z = s(function () { return kutu.size(); });
  if (!p || !z) { var e = s(function () { return etiket.position(); }) || [1252, 340]; p = [e[0], e[1] + 17]; z = [200, 273]; }
  var no = rDiaPencereNo(); if (!no) return null;
  return s(function () {
    var img = $.CGWindowListCreateImage($.CGRectMake(p[0] + 8, p[1] + 8, z[0] - 16, z[1] - 16), 8, no, 0);
    var rep = $.NSBitmapImageRep.alloc.initWithCGImage(img), W = rep.pixelsWide, H = rep.pixelsHigh, koyu = 0;
    if (!W || !H) return null;
    for (var i = 1; i < 20; i++) for (var j = 1; j < 20; j++) {
      var c = rep.colorAtXY(Math.floor(W * i / 20), Math.floor(H * j / 20));
      if ((c.redComponent + c.greenComponent + c.blueComponent) / 3 < 0.85) koyu++;
    }
    return koyu >= 5;
  });
}
function rResimBekle(etiket, sn) {   // true: göründü, false: süre doldu, null: kontrol edilemiyor
  for (var t = 0; t < sn * 2; t++) { var g = rResimGorunuyor(etiket); if (g !== false) return g; delay(0.5); }
  return false;
}
function rDurumBekle(re, sn) {
  for (var t = 0; t < sn * 5; t++) {
    var d = s(function () { return dia.windows.byName(rPencereler()[0]).staticTexts.value().filter(function (x) { return x && x.indexOf(' | ') > 0; }).join(' '); }) || '';
    if (re.test(d)) return true;
    delay(0.2);
  }
  return false;
}
function rHataKapat() {
  var b = s(function () { return dia.windows.byName('Hata').buttons.whose({ name: { _contains: 'Tamam' } })[0]; });
  if (b && s(function () { return b.name(); })) b.actions['AXPress'].perform(); else tus(36);
  for (var t = 0; t < 15 && rPencereler()[0] === 'Hata'; t++) delay(0.2);
  delay(0.4);
}

// ---- liste tablosu ----
function rMalzemeler() { return dia.windows.byName(R_LISTE).uiElements[28].uiElements[3].uiElements.whose({ name: 'Malzemeler' })[0]; }
// Filtre satırına yazılan metin (ör. "İNOX İMBUS CİVATA HB"): raporda grup adı
function rGrupAdi() {
  var n = s(function () { return rMalzemeler().tables[1].rows.uiElements.name()[0]; }) || [];
  return n.filter(function (x) { return x && String(x).trim() && !/^[\d.,\s<>=-]+$/.test(String(x)); })   // "0" gibi sayı filtreleri grup adı değil
    .map(function (x) { return String(x).replace(/\s+/g, ' ').trim().toLocaleUpperCase('tr-TR'); }).join(' · ') || 'Filtresiz liste';
}
// Filtre satırında sayı filtresi var mı (ör. Resim Sayısı'na "0"): resim eklenen satır listeden düşer
function rSayiFiltresiVar() {
  var n = s(function () { return rMalzemeler().tables[1].rows.uiElements.name()[0]; }) || [];
  return n.some(function (x) { return x && /^[\d.,\s<>=-]+$/.test(String(x)) && /\d/.test(String(x)); });
}
// DİA tabloyu iki biçimde veriyor: (a) her satır ~165 hücre (model sırası: 14 = Kart Kodu, 29 = Resim Sayısı),
// konumlar yalnız ekrandaki satırlarda dolu; (b) yalnızca ekrandaki satırlar, hücre konumu sütunla eşleşir —
// bu ekranda en soldaki sütun Resim Sayısı, ikincisi Kart Kodu. Görünmeyen satır boş gelir (bilinmiyor).
function rTabloOku() {
  var m = rMalzemeler(), t = m.tables[0];
  var tp = t.position(), ts = t.size();
  var n = s(function () { return t.rows.uiElements.name(); }) || [];
  var ps = s(function () { return t.rows.uiElements.position(); }) || [];
  var ust = tp[1] + 2, alt = tp[1] + ts[1] - 24, satirlar = [];
  for (var i = 0; i < n.length; i++) {
    var a = n[i] || [], p = ps[i] || [], y = null;
    for (var j = 0; j < p.length; j++) if (p[j] && p[j][1] > 0) { y = p[j][1]; break; }
    var r = { i: i, kod: null, resim: '', y: y, gorunur: y !== null && y >= ust && y <= alt };
    if (a.length > 100) { r.kod = a[14] || null; r.resim = a[29] || ''; r.bos = !r.kod; }   // kodsuz tam satır: listenin sonundaki boş satır
    else if (a.length) {
      var hucre = [];
      for (var k = 0; k < a.length; k++) if (p[k] && p[k][1] > 0) hucre.push({ x: p[k][0], v: a[k] });
      hucre.sort(function (u, v) { return u.x - v.x; });
      if (hucre.length > 1) { r.resim = hucre[0].v || ''; r.kod = hucre[1].v || null; }
    }
    satirlar.push(r);
  }
  return { satirlar: satirlar, tp: tp, ts: ts };
}
function rKaydir(adim) {   // adim < 0: aşağı. Bir adım ~3 satır.
  one();
  var t = rTabloOku(), pt = $.CGPointMake(t.tp[0] + t.ts[0] / 2, t.tp[1] + t.ts[1] / 2);
  for (var k = 0; k < Math.abs(adim); k++) {
    var ev = $.CGEventCreateScrollWheelEvent(null, $.kCGScrollEventUnitLine, 1, adim < 0 ? -3 : 3);
    $.CGEventSetLocation(ev, pt); $.CGEventPost($.kCGHIDEventTap, ev); delay(0.12);
  }
  delay(0.6);
}
function resimVar(r) { var v = String(r.resim || '').replace(',', '.'); return !!v && parseFloat(v) > 0; }
// Sıradaki resimsiz satırı bulur, gerekirse kaydırır, tıklayıp seçer. { i, kod } ya da null (listenin sonu).
// ilerleme.bas: bundan önceki satırlara bakıldı (resimli ya da işlendi). Kaydırınca ekrandan çıkan satırlar okunamaz
// hale geldiği için geri dönülmez; yalnızca ileri gidilir.
function rSiradakiniSec(ilerleme, islenen) {
  var ayni = 0, onceGorunen = '';
  for (var deneme = 0; deneme < 80; deneme++) {
    rEscMi();
    var t = s(rTabloOku), S = t ? t.satirlar : [], hedef = null, bilinmeyen = null;
    // Kayıttan sonra DİA listeyi yeniliyor; o sırada tablo boş/yarım okunur ve "resimsiz kalmadı" sanılıyordu (28.10.2026)
    if (S.length <= ilerleme.bas) { delay(0.6); if (deneme < 8) continue; return null; }
    for (var i = ilerleme.bas; i < S.length; i++) {
      var r = S[i];
      if (r.bos || (r.kod && (islenen[r.kod] || resimVar(r)))) { ilerleme.bas = i + 1; continue; }
      if (!r.kod) { bilinmeyen = i; break; }
      hedef = r; break;
    }
    if (hedef && hedef.gorunur) {
      tikla(t.tp[0] + 300, hedef.y + 11);
      return { i: hedef.i, kod: hedef.kod };
    }
    var gorunen = S.filter(function (r) { return r.gorunur; }).map(function (r) { return r.i; });
    if (!hedef && bilinmeyen === null) return null;          // bütün satırlar okundu, resimsiz kalmadı
    var ilk = gorunen.length ? gorunen[0] : 0, son = gorunen.length ? gorunen[gorunen.length - 1] : 0;
    var aranan = hedef ? hedef.i : bilinmeyen;
    // Görünen satırlar kaydırmayla değişmiyorsa liste sona gelmiştir
    var imza = gorunen.join(',');
    if (imza === onceGorunen) { if (++ayni >= 5) return null; delay(0.6); } else ayni = 0;   // DİA yavaş çizerse erken bitmesin
    onceGorunen = imza;
    if (aranan > son) rKaydir(-Math.min(10, Math.ceil((aranan - son) / 3) + 1));
    else if (aranan < ilk) rKaydir(Math.min(10, Math.ceil((ilk - aranan) / 3) + 1));
    else delay(0.5);                                            // görünmesi gereken satır henüz dolmadı
  }
  hata('Sıradaki satıra kaydırılamadı');
}

// ---- tek kart ----
function rKartiAc() {
  for (var den = 0; den < 3; den++) {
    if (rPencereler()[0] === 'Hata') rHataKapat();
    rDugme('Değiştir');
    for (var t = 0; t < 50; t++) { var w = rPencereler()[0]; if (w === R_KART) return true; if (w === 'Hata') break; delay(0.2); }
    if (rPencereler()[0] !== 'Hata') break;
    rHataKapat();   // "Seçili kayıt yok": satır seçimi tutmamış, çağıran yeniden seçer
    return false;
  }
  hata('Stok kartı açılmadı');
}
// Esc ile durdurma: resim eklerken uygulama gizli, DİA önde. Esc sistem genelinde dinlenir (NSEvent global monitor;
// olay ancak pompala() çalışınca işlenir), bayrak her adımdan önce kontrol edilir. Esc DİA'ya da gider ve açık
// ekranı/dosya penceresini kapatabilir; bu yüzden yarım kalan kart kaydedilmeden bırakılır.
// Uzun işlerde (kesim, resim ekleme) Mac uyursa ya da ekran kilitlenirse tıklamalar DİA'ya gitmez, iş yarıda kalır
// (22.10.2026 incelemesi). caffeinate bu uygulama açık kaldıkça ekranın ve Mac'in uyumasını engeller; iş bitince kapatılır.
function uykuEngelle() {
  if (UI.uykuGorevi) return;
  UI.uykuGorevi = s(function () {
    var g = $.NSTask.alloc.init; g.launchPath = '/usr/bin/caffeinate';
    g.arguments = $(['-d', '-i', '-w', String($.NSProcessInfo.processInfo.processIdentifier)]); g.launch; return g;
  });
}
function uykuSerbest() { if (UI.uykuGorevi) s(function () { if (UI.uykuGorevi.isRunning) UI.uykuGorevi.terminate; }); UI.uykuGorevi = null; }
function rEscDinle() {
  uykuEngelle();
  UI.escDurdur = false;
  UI.escMonitor = s(function () {
    return $.NSEvent.addGlobalMonitorForEventsMatchingMaskHandler(1 << 10, function (ev) { if (ev.keyCode == 53) UI.escDurdur = true; });
  });
}
function rEscBirak() { uykuSerbest(); if (UI.escMonitor) s(function () { $.NSEvent.removeMonitor(UI.escMonitor); }); UI.escMonitor = null; }
// Uygulamanın kendi bastığı Esc de global dinleyiciye düşüyor; kullanıcı durdurdu sanılmasın
function rEsc() { var once = UI.escDurdur; tus(53); s(function () { pompala(0); }); if (!once) UI.escDurdur = false; }
function rEscMi() {
  s(function () { pompala(0); });
  if (UI.escDurdur) { var e = new Error('Esc ile durduruldu'); e.esc = true; throw e; }
}
// Filtre metnindeki kelimeler ("İNOX BB İMBUS" → İNOX, BB, İMBUS); joker karakterler atılır
function rFiltreKelimeleri(grup) {
  if (!grup || grup === 'Filtresiz liste') return [];
  return grup.split(' · ').join(' ').replace(/[%*?]/g, ' ').split(/\s+/).filter(function (k) { return k && !/^[\d.,<>=-]+$/.test(k); });
}
// Açık stok kartının yazı alanlarından biri bütün kelimeleri içeriyor mu (alan adına güvenilmez, hepsine bakılır)
function rIsimUyar(kelimeler) {
  var degerler = [];
  [function () { return rGovde().uiElements[1].textFields.value(); },
   function () { return rGovde().uiElements[1].uiElements.textFields.value(); }].forEach(function (f) {
    (s(f) || []).forEach(function d(x) { if (Array.isArray(x)) x.forEach(d); else if (x) degerler.push(String(x).toLocaleUpperCase('tr-TR')); });
  });
  return degerler.some(function (v) { return kelimeler.every(function (k) { return v.indexOf(k) >= 0; }); });
}
function kartaResimEkle(beklenen, yol, kelimeler) {
  rEscMi();
  if (!rKartiAc()) return { tekrar: true };
  delay(0.8);
  var kod = '';
  for (var t = 0; t < 15 && !kod; t++) {
    kod = s(function () { return rGovde().uiElements[1].textFields.whose({ name: 'Stok Kodu' })[0].value(); }) || '';
    if (!kod) delay(0.3);
  }
  if (kod !== beklenen) {   // tıklama başka satıra denk geldi: hiçbir şeye dokunmadan çık, yeniden seçilsin
    rDugme('Vazgeç'); rBekle(R_LISTE, 10);
    return { tekrar: true, kod: kod };
  }
  // İsim kontrolü (28.10.2026): filtredeki her kelime kartın bir alanında geçmeli; geçmiyorsa karta dokunmadan çık
  if (kelimeler && kelimeler.length && !rIsimUyar(kelimeler)) {
    rDugme('Vazgeç'); rBekle(R_LISTE, 10);
    return { kod: kod, eklendi: false, isimUymuyor: true, mesaj: 'atlandı (isim filtreyle uyuşmuyor)' };
  }
  // Resim kutusu: "Resim" yazısının altındaki beyaz kare (açılmazsa bir kez daha tıklanır)
  var etiket = s(function () { return rGovde().uiElements[1].uiElements[0].staticTexts.whose({ name: 'Resim' })[0]; });
  var p = s(function () { return etiket.position(); }) || [1252, 358];
  var b = s(function () { return etiket.size(); }) || [200, 15];
  tikla(p[0] + b[0] / 2, p[1] + 130);
  if (!rBekle(R_RESIM, 6)) { tikla(p[0] + b[0] / 2, p[1] + 130); if (!rBekle(R_RESIM, 8)) hata(kod + ': Resim ekranı açılmadı'); }
  // Sayaç ("0 / 0") ekran açıldıktan biraz sonra geliyor; okunamadan "resim var" sanılıp kart atlanıyordu
  // (CIM5*10BBI, 21.10.2026). Bekle; yine okunamazsa tablodaki "Resim Sayısı boş" bilgisine güven.
  var sy = null;
  for (var w = 0; w < 20 && !sy; w++) { delay(0.3); sy = rSayacOku(); }
  if (sy && sy.sayac !== '0 / 0') {   // kartta gerçekten resim var: hiçbir şey eklemeden çık
    rDugme('Vazgeç'); rBekle(R_KART, 10); delay(0.5); rDugme('Vazgeç'); rBekle(R_LISTE, 10);
    return { kod: kod, eklendi: false, mesaj: 'atlandı (zaten resim var: ' + sy.sayac + ')' };
  }
  var alan = (sy && sy.g) || s(function () { return rGovde().uiElements[2]; });   // 6 karelik alan
  var gp = s(function () { return alan.position(); }) || [66, 153], gs = s(function () { return alan.size(); }) || [1633, 667];
  tikla(gp[0] + gs[0] / 6, gp[1] + gs[1] / 4, 2);   // ilk kareye çift tık
  if (!rBekle(R_DOSYA, 8)) hata(kod + ': dosya seçme penceresi açılmadı');
  delay(0.6);
  rEscMi();
  one(); se.keystroke('g', { using: ['command down', 'shift down'] }); delay(1.2);
  one(); se.keystroke(yol); delay(1.0);
  tus(36); delay(1.5);
  if (rPencereler().indexOf(R_DOSYA) >= 0) tus(36);
  for (var k = 0; k < 25 && rPencereler().indexOf(R_DOSYA) >= 0; k++) delay(0.2);
  if (rPencereler().indexOf(R_DOSYA) >= 0) { rEsc(); delay(0.5); rEsc(); hata(kod + ': dosya seçilemedi (' + yol + ')'); }
  // Yüklendi: sayaç "1 / 1"; sayaç okunamıyorsa Boyut alanında "1260 x 1296" gibi bir değer
  var yuklendi = false;
  for (var y = 0; y < 30 && !yuklendi; y++) {
    var sy2 = rSayacOku();
    yuklendi = sy2 ? sy2.sayac === '1 / 1' :
      (s(function () { return rGovde().groups.textFields.value(); }) || []).some(function (d) { return (d || []).some(function (x) { return /^\d+ x \d+$/.test(x || ''); }); });
    if (!yuklendi) delay(0.3);
  }
  if (!yuklendi) hata(kod + ': resim yüklenmedi (Resim ekranı açık bırakıldı, kaydedilmedi)');
  rEscMi();
  rKaydet();
  if (!rBekle(R_KART, 10)) hata(kod + ': Resim ekranı kaydedilip kapanmadı');
  var onay = rDurumBekle(/Resimler başarıyla güncellenmiştir/, 5);
  // Kartı kaydetmeden önce resim kutuda görünmeli; görünmezse kaydetmeden çıkılır, kart yeniden denenir
  var gorunur = rResimBekle(etiket, 12);
  if (gorunur === false) hata(kod + ': resim kartta görünmedi, kart kaydedilmedi');
  if (gorunur === null && !onay && !rDurumBekle(/Resimler başarıyla güncellenmiştir/, 8)) hata(kod + ': resim kaydı onaylanmadı, kart kaydedilmedi');
  delay(0.8);
  rKaydet();
  if (!rBekle(R_LISTE, 12)) hata(kod + ': stok kartı kaydedilip kapanmadı');
  var ok = rDurumBekle(new RegExp('«' + kod.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '» kodlu «Stok Kartı» değiştirilmiştir'), 6);
  return { kod: kod, eklendi: true, mesaj: ok ? 'resim eklendi' : 'resim eklendi (durum çubuğu onayı görülmedi)' };
}

// Bir kartta takılınca (Kaydet bulunamadı, dosya seçilemedi...) kaydetmeden listeye döner. Tanımadığı bir pencere
// çıkarsa (ör. "kaydedilsin mi?" sorusu) dokunmaz, false döner: iş orada durur, ekran kullanıcıya bırakılır.
function rListeyeDon() {
  for (var t = 0; t < 8; t++) {
    var w = rPencereler()[0];
    if (w === R_LISTE) return true;
    if (w === 'Hata') rHataKapat();
    else if (w === R_DOSYA) { rEsc(); delay(0.8); }
    else if (w === R_RESIM) { s(function () { rDugme('Vazgeç'); }); rBekle(R_KART, 6); delay(0.5); }
    else if (w === R_KART) { s(function () { rDugme('Vazgeç'); }); rBekle(R_LISTE, 8); delay(0.5); }
    else return false;
  }
  return rPencereler()[0] === R_LISTE;
}

// ---- rapor (grup grup) ----
function resimRaporu() { return s(function () { return jsonOku(KLASOR + '/resimler.json'); }) || { gruplar: {} }; }
function resimRaporaEkle(grup, kod, resim) {
  var r = resimRaporu(); r.gruplar = r.gruplar || {};
  var g = r.gruplar[grup] || (r.gruplar[grup] = { kodlar: [], resim: '', ilk: '', son: '' });
  var simdi = new Date().toLocaleString('tr-TR');
  if (g.kodlar.indexOf(kod) < 0) g.kodlar.push(kod);
  g.resim = resim; g.son = simdi; g.sonIso = new Date().toISOString(); if (!g.ilk) g.ilk = simdi;
  s(function () { jsonYaz(KLASOR + '/resimler.json', r); });
}
function resimEkranVerisi(ozet) {
  var r = resimRaporu(), yol = tercihler().resimYolu || '';
  var gruplar = Object.keys(r.gruplar || {}).map(function (ad) {
    var g = r.gruplar[ad]; return { ad: ad, sayi: g.kodlar.length, kodlar: g.kodlar, resim: g.resim, son: g.son, sira: g.sonIso || '' };
  }).sort(function (a, b) { return b.sira.localeCompare(a.sira); });
  return { yol: yol, dosya: yol.split('/').pop(), gruplar: gruplar, ozet: ozet || null };
}
function resimEkraniGoster(ozet) { uiJs('resimEkrani(' + JSON.stringify(resimEkranVerisi(ozet)) + ')'); }

function resimDosyasiSec() {
  var panel = $.NSOpenPanel.openPanel;
  panel.allowedFileTypes = $(['jpg', 'jpeg', 'png']);
  panel.title = $('Stok kartlarına eklenecek resmi seçin');
  if (panel.runModal != $.NSModalResponseOK) return null;
  var yol = panel.URLs.objectAtIndex(0).path.js;
  var t = tercihler(); t.resimYolu = yol;
  s(function () { jsonYaz(KLASOR + '/ayarlar.json', t); });
  return yol;
}
function resimEkleBaslat(win) {
  var a = Application.currentApplication(); a.includeStandardAdditions = true;
  var yol = tercihler().resimYolu || resimDosyasiSec();
  if (!yol) { resimEkraniGoster(); return; }
  var izin = izinEksik();
  if (izin) { a.displayDialog(izin, { buttons: ['Tamam'], withTitle: 'Resim ekle' }); return; }
  if (rPencereler()[0] !== R_LISTE) {
    a.displayDialog('DİA\'da önde Stok-Malzeme Listesi (SCF2300) açık değil. Listeyi açıp filtreleyin, sonra tekrar deneyin.', { buttons: ['Tamam'], withTitle: 'Resim ekle' });
    return;
  }
  if (!rEkranIzni()) {
    s(function () { $.CGRequestScreenCaptureAccess(); });
    var iz = s(function () {
      return a.displayDialog('Ekran Kaydı izni yok: resmin stok kartında göründüğü kontrol edilemez, yalnızca DİA\'nın "Resimler başarıyla güncellenmiştir" mesajına bakılır.\n\n' +
        'İzin için: Sistem Ayarları → Gizlilik ve Güvenlik → Ekran ve Sistem Ses Kaydı → DİA Fatura açık olmalı; sonra DİA Fatura\'yı kapatıp açın.',
        { buttons: ['Vazgeç', 'İzinsiz devam et'], defaultButton: 'Vazgeç', cancelButton: 'Vazgeç', withTitle: 'Resim ekle' });
    });
    if (!iz || iz.buttonReturned !== 'İzinsiz devam et') return;
  }
  var grup = s(rGrupAdi) || 'Filtresiz liste';
  var kelimeler = rFiltreKelimeleri(grup);
  if (!kelimeler.length) {   // filtresiz listede bütün resimsiz kartlara aynı resim gider: başlatılmaz
    a.displayDialog('Listede isim filtresi yok. Filtresiz listede bütün resimsiz kartlara bu resim eklenirdi.\n\nDİA\'da listeyi ürün adıyla filtreleyin (ör. İNOX İMBUS CİVATA), sonra tekrar başlatın.', { buttons: ['Tamam'], withTitle: 'Resim ekle' });
    return;
  }
  // İlerleme biçimi (29.10.2026): liste resimsizlere göre filtreliyse resim eklenen satır listeden düşer, sıra kayar.
  // "En üstten devam et": her karttan sonra aramaya listenin başından başlanır (işlenen kartlar atlanır).
  var SIRADAN = 'Sıradan git', USTTEN = 'En üstten devam et';
  var c = s(function () {
    return a.displayDialog('Grup: ' + grup + '\nResim: ' + yol.split('/').pop() + '\n\nListedeki Resim Sayısı boş olan bütün stok kartlarına bu resim eklenecek; ' +
      'resmi olanlara dokunulmaz. Adında "' + kelimeler.join(' ') + '" geçmeyen kartlar atlanır.\n\n' +
      SIRADAN + ': liste yukarıdan aşağı sırayla gezilir.\n' + USTTEN + ': her karttan sonra listenin başına dönülür. ' +
      'Listeyi resmi olmayanlara göre (Resim Sayısı 0) filtrelediyseniz bunu seçin; resim eklenen kart listeden kaybolsa da sıra şaşmaz.\n\n' +
      'Bitene kadar Mac\'e dokunmayın. Durdurmak için Esc tuşuna basın.',
      { buttons: ['Vazgeç', SIRADAN, USTTEN], defaultButton: s(rSayiFiltresiVar) ? USTTEN : SIRADAN, cancelButton: 'Vazgeç', withTitle: 'Resim ekle' });
  });
  if (!c || (c.buttonReturned !== SIRADAN && c.buttonReturned !== USTTEN)) return;
  var ustten = c.buttonReturned === USTTEN;
  UI.durdur = false; DURDUR_ISTENDI = false; log = []; LOG_YAZILAN = 0; LOG_BASLIK = false;
  log.push('Resim ekleme: ' + grup + ' · ' + yol + ' · ' + c.buttonReturned);
  $.NSApplication.sharedApplication.hide(null); delay(0.4);
  rEscDinle();
  var yapilan = 0, atlanan = 0, ilerleme = { bas: 0 }, islenen = {}, tekrar = 0, durduMesaj = '', durduruldu = false, sonKod = '';
  // Kesintisiz çalışma (28.10.2026): "kalmadı" denmeden önce liste baştan bir kez daha taranır (kontrol turu);
  // tek kartta çıkan hata işi durdurmaz: kaydetmeden listeye dönülür, kart bir kez daha denenir, olmazsa atlanır.
  var kontrolTuru = false, kartHata = {}, hataliKartlar = [], ustUsteHata = 0, isimUymayan = 0;
  try {
    one(); rKaydir(40); // listenin başına
    for (;;) {
      var sec = rSiradakiniSec(ilerleme, islenen);
      if (!sec) {
        if (kontrolTuru) { log.push('Listede resimsiz kart kalmadı'); break; }
        kontrolTuru = true; log.push('Kontrol: liste baştan yeniden taranıyor');
        delay(2); one(); rKaydir(40); ilerleme.bas = 0; continue;
      }
      var r;
      try { r = kartaResimEkle(sec.kod, yol, kelimeler); }
      catch (e) {
        s(function () { pompala(0.1); });
        if (e.esc || UI.escDurdur) throw e;
        log.push(new Date().toTimeString().slice(0, 8) + ' ' + sec.kod + ': hata, yeniden denenecek (' + e.message + ')');
        gunlugeYaz();
        if (++ustUsteHata >= 3) hata('3 kartta üst üste hata: ' + e.message);
        delay(1);
        if (!rListeyeDon()) hata(e.message + ' — listeye dönülemedi (' + rPencereler()[0] + ')');
        if ((kartHata[sec.kod] = (kartHata[sec.kod] || 0) + 1) >= 2) { islenen[sec.kod] = true; hataliKartlar.push(sec.kod); }
        tekrar = 0; ilerleme.bas = Math.min(ilerleme.bas, sec.i); delay(1.5);
        continue;
      }
      if (r.tekrar) {   // seçim tutmadı ya da başka satır açıldı: aynı satırı yeniden seç
        if (++tekrar > 3) {   // liste kaymış olabilir: baştan arayıp bir tur daha dene, yine olmazsa kartı atla
          if ((kartHata[sec.kod] = (kartHata[sec.kod] || 0) + 1) >= 2) { islenen[sec.kod] = true; hataliKartlar.push(sec.kod); }
          log.push(sec.kod + ' satırı seçilemedi' + (r.kod ? ' (açılan kart: ' + r.kod + ')' : '') + (islenen[sec.kod] ? ', atlandı' : ', baştan aranıyor'));
          tekrar = 0; delay(1.5); one(); rKaydir(40); ilerleme.bas = 0;
        }
        continue;
      }
      ustUsteHata = 0; kontrolTuru = false;
      // Resim Sayısı'na göre filtreli listede kaydedilen satır listeden düşer, alttakiler bir yukarı kayar:
      // bir sonraki aramaya aynı sıradan başla (satır duruyorsa işlenmiş olarak atlanır)
      tekrar = 0; ilerleme.bas = ustten ? 0 : sec.i; islenen[r.kod] = true; sonKod = r.kod;
      log.push(new Date().toTimeString().slice(0, 8) + ' ' + r.kod + ': ' + r.mesaj);
      gunlugeYaz();
      if (r.eklendi) { yapilan++; resimRaporaEkle(grup, r.kod, yol.split('/').pop()); } else atlanan++;
      if (r.isimUymuyor && ++isimUymayan >= 3 && !yapilan) hata('İlk 3 kartın adı filtreyle uyuşmadı ("' + kelimeler.join(' ') + '"). Filtreyi ürün adı sütununa yazdığınızdan emin olun');
      pompala(0.1);
      if (UI.durdur || DURDUR_ISTENDI || UI.escDurdur) { durduruldu = true; break; }
    }
  } catch (e) {
    s(function () { pompala(0.1); });
    // Esc'den sonra çıkan hata (Esc DİA'da ekranı kapatmış olabilir) gerçek hata değil
    if (e.esc || UI.escDurdur) { durduruldu = true; log.push('Esc ile durduruldu' + (e.esc ? '' : ' (' + e.message + ')')); }
    else { durduMesaj = e.message; log.push('DURDU: ' + e.message); }
  }
  rEscBirak();
  if (hataliKartlar.length) log.push('Eklenemeyen kartlar (elle bakın): ' + hataliKartlar.join(', '));
  log.push('Bitti: ' + yapilan + ' karta resim eklendi' + (atlanan ? ', ' + atlanan + ' kart atlandı' : ''));
  gunlugeYaz();
  pencereGoster(); win.makeKeyAndOrderFront(null);
  a.activate();
  resimEkraniGoster({ grup: grup, eklenen: yapilan, atlanan: atlanan,
    durum: durduMesaj ? 'Durdu: ' + durduMesaj + ' — DİA ekranını kontrol edin, sonra yeniden başlatabilirsiniz.' :
      (durduruldu ? (UI.escDurdur ? 'Esc ile durduruldu' : 'İsteğiniz üzerine durduruldu') + (sonKod ? ' (son tamamlanan kart: ' + sonKod + ')' : '') +
        '. DİA\'da açık kalan bir ekran varsa kontrol edin.' : 'Tamamlandı.') +
      (hataliKartlar.length ? ' Eklenemeyen kartlar (elle bakın): ' + hataliKartlar.join(', ') : '') });
}

// ---------- pencere (Excel'den toplu kesim) ----------
// Cocoa penceresi + WKWebView. Tablo HTML'de çizilir; düğmeler "df" mesajıyla buraya döner.
// Açılış ekranı logosu: kullanıcının verdiği mor çizgi görseli (20.10.2026), 360px JPEG
var ACILIS_LOGO = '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';
// Site temaları (kullanıcı isteği 28.10.2026): WaweFinance sitesiyle (kayitlar_sitesi) aynı görünüm; shadcn renkleri, cam şeritler,
// renkli ya da manzaralı zemin. Değer: [menüde ad, yazı tonu]. Mor temalar "Eski temalar" altında duruyor.
var SITE_TEMALARI = { siyah: ['Siyah', 'koyu'], gecemavi: ['Gece', 'koyu'], okyanus: ['Okyanus', 'koyu'], gunbatimi: ['Gün batımı', 'koyu'],
  orman: ['Orman', 'koyu'], dag: ['Dağ', 'koyu'], sehir: ['Şehir', 'koyu'], aurora: ['Aurora', 'acik'], beyaz: ['Beyaz', 'acik'] };
// Stil yalnızca <html data-arka> olunca devreye girer; zemin (renkli lekeler + orman/dağ/şehir çizimleri) sitedekinin aynısı
var SITE_TEMA_CSS = ":root[data-arka]{--radius:.625rem;--seri:#2a78d6;--background:oklch(.985 .002 260);--foreground:oklch(.145 0 0);--card:oklch(1 0 0);--primary:oklch(.205 0 0);--primary-foreground:oklch(.985 0 0);--muted-foreground:oklch(.5 0 0);--destructive:oklch(.577 .245 27.325);--warning:oklch(.62 .15 65);--success:oklch(.56 .13 155);--border:oklch(.922 0 0);--input:oklch(.88 0 0);--ring:oklch(.708 0 0);--kutu:oklch(1 0 0 / .55);--dugme:oklch(1 0 0 / .5);--cam:oklch(1 0 0 / .52);--cam-yogun:oklch(1 0 0 / .72);--cam-kenar:oklch(1 0 0 / .7);--cam-parlak:oklch(1 0 0 / .9);--cam-golge:0 1px 2px oklch(0 0 0 / .04),0 12px 40px -12px oklch(.3 .05 265 / .22);--blob1:oklch(.8 .13 250);--blob2:oklch(.82 .12 300);--blob3:oklch(.86 .11 190);--blob4:oklch(.88 .1 30);--bg:var(--kutu);--fg:var(--foreground);--mut:var(--muted-foreground);--bd:var(--border);--hd:var(--cam-yogun);--acc:var(--seri);--sel:color-mix(in oklch,var(--seri) 18%,transparent);--ok:var(--success);--err:var(--destructive);--warn:var(--warning);color-scheme:light}:root[data-ton=koyu]{--seri:#3987e5;--background:oklch(.13 .005 265);--foreground:oklch(.985 0 0);--card:oklch(.205 0 0);--primary:oklch(.922 0 0);--primary-foreground:oklch(.205 0 0);--muted-foreground:oklch(.708 0 0);--destructive:oklch(.704 .191 22.216);--warning:oklch(.8 .14 75);--success:oklch(.75 .14 155);--border:oklch(1 0 0 / .1);--input:oklch(1 0 0 / .15);--ring:oklch(.556 0 0);--kutu:oklch(1 0 0 / .05);--dugme:oklch(1 0 0 / .06);--cam:oklch(.22 .01 265 / .42);--cam-yogun:oklch(.2 .01 265 / .7);--cam-kenar:oklch(1 0 0 / .12);--cam-parlak:oklch(1 0 0 / .18);--cam-golge:0 1px 2px oklch(0 0 0 / .3),0 16px 48px -12px oklch(0 0 0 / .55);--blob1:oklch(.45 .16 260);--blob2:oklch(.42 .17 305);--blob3:oklch(.45 .1 195);--blob4:oklch(.4 .12 25);color-scheme:dark}:root[data-arka=siyah]{--background:oklch(0 0 0);--blob1:oklch(.3 .03 265);--blob2:oklch(.26 .03 300);--blob3:oklch(.27 .02 200);--blob4:oklch(.24 .01 30);--cam:oklch(.2 0 0 / .45);--cam-yogun:oklch(.18 0 0 / .75)}:root[data-arka=okyanus]{--background:oklch(.14 .03 240);--blob1:oklch(.48 .14 235);--blob2:oklch(.42 .1 205);--blob3:oklch(.52 .12 180);--blob4:oklch(.36 .12 265)}:root[data-arka=gunbatimi]{--background:oklch(.15 .03 20);--blob1:oklch(.55 .17 40);--blob2:oklch(.46 .18 355);--blob3:oklch(.42 .16 305);--blob4:oklch(.6 .15 70)}:root[data-arka=orman]{--background:#06141a}:root[data-arka=dag]{--background:#14183f}:root[data-arka=sehir]{--background:#05061a}:root[data-arka=beyaz]{--background:oklch(.985 0 0);--blob1:oklch(.92 .01 260);--blob2:oklch(.94 .01 300);--blob3:oklch(.93 .01 200);--blob4:oklch(.95 .01 40)}.zemin{display:none}:root[data-arka] .zemin{display:block;position:fixed;inset:0;z-index:-1;overflow:hidden;pointer-events:none}.zemin i{position:absolute;width:52vmax;height:52vmax;border-radius:50%;filter:blur(70px);opacity:.75;animation:yuz 28s ease-in-out infinite alternate}.zemin i:nth-child(1){background:var(--blob1);top:-18vmax;left:-12vmax}.zemin i:nth-child(2){background:var(--blob2);top:10vh;right:-20vmax;animation-duration:34s;animation-delay:-8s}.zemin i:nth-child(3){background:var(--blob3);bottom:-24vmax;left:18vw;animation-duration:31s;animation-delay:-15s}.zemin i:nth-child(4){background:var(--blob4);bottom:-10vmax;right:-6vmax;width:34vmax;height:34vmax;opacity:.5;animation-duration:38s}@keyframes yuz{0%{transform:translate(0,0) scale(1)}50%{transform:translate(6vmax,4vmax) scale(1.08)}100%{transform:translate(-4vmax,7vmax) scale(.95)}}:root[data-arka=siyah] .zemin i{opacity:.45}.manzara{display:none;position:absolute;inset:0;width:100%;height:100%}:root[data-arka=orman] .manzara[data-manzara=orman],:root[data-arka=dag] .manzara[data-manzara=dag],:root[data-arka=sehir] .manzara[data-manzara=sehir]{display:block}:root[data-arka=orman] .zemin i,:root[data-arka=dag] .zemin i,:root[data-arka=sehir] .zemin i{display:none}:root[data-arka] body{box-sizing:border-box;padding:8px;gap:8px;background:var(--background);font-family:\"Geist\",-apple-system,system-ui,sans-serif;-webkit-font-smoothing:antialiased}:root[data-arka] :is(main,footer){border:1px solid var(--cam-kenar);border-radius:calc(var(--radius) + 4px);background:var(--cam);-webkit-backdrop-filter:blur(22px) saturate(180%);backdrop-filter:blur(22px) saturate(180%);box-shadow:inset 0 1px 0 var(--cam-parlak),var(--cam-golge)}:root[data-arka] header{isolation:isolate;z-index:2;border:1px solid var(--cam-kenar);border-radius:calc(var(--radius) + 4px);background:none;box-shadow:var(--cam-golge)}:root[data-arka] header::before{content:\"\";position:absolute;inset:0;z-index:-1;border-radius:inherit;background:var(--cam);box-shadow:inset 0 1px 0 var(--cam-parlak);-webkit-backdrop-filter:blur(22px) saturate(180%);backdrop-filter:blur(22px) saturate(180%)}:root[data-arka] #serit{left:14px;right:14px}:root[data-arka] th{background:var(--cam-yogun);-webkit-backdrop-filter:blur(16px);backdrop-filter:blur(16px)}:where(:root[data-arka]) :is(th,td){padding:6px 10px;border-bottom-color:var(--border)}:where(:root[data-arka]) tbody tr:hover td{background:oklch(.5 0 0 / .07)}:where(:root[data-arka]) button{padding:5px 12px;border-radius:calc(var(--radius) - 2px);border-color:var(--cam-kenar);background:var(--dugme);font-weight:500;box-shadow:inset 0 1px 0 var(--cam-parlak),0 1px 2px oklch(0 0 0 / .05);transition:background .15s,opacity .15s,box-shadow .15s}:where(:root[data-arka]) button:hover:not(:disabled){background:var(--cam-yogun)}:where(:root[data-arka]) button.ana{background:var(--primary);border-color:transparent;color:var(--primary-foreground);box-shadow:inset 0 1px 0 oklch(1 0 0 / .15),0 1px 2px oklch(0 0 0 / .1)}:where(:root[data-arka]) button.ana:hover:not(:disabled){background:color-mix(in oklch,var(--primary) 88%,transparent)}:root[data-arka] button.ana .donen{border-color:color-mix(in oklch,currentColor 30%,transparent);border-top-color:currentColor}:where(:root[data-arka]) :is(select,input[type=search]){padding:5px 10px;border-color:var(--input);border-radius:calc(var(--radius) - 2px);background-color:var(--kutu);outline:none;box-shadow:0 1px 2px oklch(0 0 0 / .05)}:where(:root[data-arka]) select{-webkit-appearance:none;appearance:none;padding-right:28px;background-repeat:no-repeat;background-position:right 8px center;background-image:url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='14' height='14' viewBox='0 0 24 24' fill='none' stroke='%23888' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='m6 9 6 6 6-6'/%3E%3C/svg%3E\")}:where(:root[data-arka]) :is(select,input[type=search],button):focus-visible{outline:none;border-color:var(--ring);box-shadow:0 0 0 3px color-mix(in oklch,var(--ring) 50%,transparent)}:root[data-arka] input[type=checkbox]{accent-color:var(--seri)}:root[data-arka] :is(#takvim .gun,#pzMenu button,#sagMenu button){box-shadow:none}:root[data-arka] :is(#sagMenu,#pzMenu,#takvim,#cvKart){border-color:var(--cam-kenar);-webkit-backdrop-filter:blur(28px) saturate(180%);backdrop-filter:blur(28px) saturate(180%);box-shadow:inset 0 1px 0 var(--cam-parlak),0 24px 60px -12px oklch(0 0 0 / .5)}@media (prefers-reduced-motion:reduce){.zemin i{animation:none}}@media (prefers-reduced-transparency:reduce){:root[data-arka]{--cam:var(--card);--cam-yogun:var(--card)}:root[data-arka] .zemin{display:none}}";
var SITE_ZEMIN = "<div class=\"zemin\" aria-hidden=\"true\"><i></i><i></i><i></i><i></i>\n<svg class=\"manzara\" data-manzara=\"orman\" viewBox=\"0 0 1600 900\" preserveAspectRatio=\"xMidYMax slice\" xmlns=\"http://www.w3.org/2000/svg\" aria-hidden=\"true\" focusable=\"false\"><defs><linearGradient id=\"oGok\" x1=\"0\" y1=\"0\" x2=\"0\" y2=\"1\"><stop offset=\"0\" stop-color=\"#06141a\"/><stop offset=\".45\" stop-color=\"#0f3433\"/><stop offset=\".75\" stop-color=\"#3d6f5c\"/><stop offset=\"1\" stop-color=\"#8fbf9a\"/></linearGradient><radialGradient id=\"oAy\" cx=\".5\" cy=\".5\" r=\".5\"><stop offset=\"0\" stop-color=\"#f4f1d8\" stop-opacity=\".55\"/><stop offset=\"1\" stop-color=\"#f4f1d8\" stop-opacity=\"0\"/></radialGradient><linearGradient id=\"oSis\" x1=\"0\" y1=\"0\" x2=\"0\" y2=\"1\"><stop offset=\"0\" stop-color=\"#a9d3b8\" stop-opacity=\"0\"/><stop offset=\"1\" stop-color=\"#a9d3b8\" stop-opacity=\".35\"/></linearGradient></defs><rect width=\"1600\" height=\"900\" fill=\"url(#oGok)\"/><circle cx=\"518.1\" cy=\"45.3\" r=\"0.6\" fill=\"#fff\" opacity=\"0.3\"/><circle cx=\"857.4\" cy=\"109.7\" r=\"0.6\" fill=\"#fff\" opacity=\"0.8\"/><circle cx=\"343.5\" cy=\"25.8\" r=\"1.2\" fill=\"#fff\" opacity=\"0.3\"/><circle cx=\"145.1\" cy=\"127.4\" r=\"1.6\" fill=\"#fff\" opacity=\"0.3\"/><circle cx=\"357.2\" cy=\"188.2\" r=\"0.6\" fill=\"#fff\" opacity=\"0.6\"/><circle cx=\"634.7\" cy=\"292.9\" r=\"0.6\" fill=\"#fff\" opacity=\"0.6\"/><circle cx=\"213.1\" cy=\"125.7\" r=\"1.6\" fill=\"#fff\" opacity=\"0.3\"/><circle cx=\"493.6\" cy=\"244.8\" r=\"0.8\" fill=\"#fff\" opacity=\"0.3\"/><circle cx=\"913.9\" cy=\"56.4\" r=\"0.6\" fill=\"#fff\" opacity=\"0.6\"/><circle cx=\"100.5\" cy=\"17.9\" r=\"0.8\" fill=\"#fff\" opacity=\"0.6\"/><circle cx=\"850.8\" cy=\"233.2\" r=\"1.2\" fill=\"#fff\" opacity=\"0.6\"/><circle cx=\"725.1\" cy=\"89.9\" r=\"0.8\" fill=\"#fff\" opacity=\"0.7\"/><circle cx=\"390.6\" cy=\"172.3\" r=\"1.6\" fill=\"#fff\" opacity=\"0.6\"/><circle cx=\"549.6\" cy=\"134.7\" r=\"1.6\" fill=\"#fff\" opacity=\"0.9\"/><circle cx=\"188.9\" cy=\"125.4\" r=\"1\" fill=\"#fff\" opacity=\"0.3\"/><circle cx=\"782.3\" cy=\"11.8\" r=\"0.6\" fill=\"#fff\" opacity=\"0.7\"/><circle cx=\"916.8\" cy=\"262.6\" r=\"1\" fill=\"#fff\" opacity=\"0.5\"/><circle cx=\"560.3\" cy=\"149\" r=\"1.2\" fill=\"#fff\" opacity=\"0.3\"/><circle cx=\"149.8\" cy=\"81\" r=\"0.6\" fill=\"#fff\" opacity=\"0.3\"/><circle cx=\"1122.4\" cy=\"194.1\" r=\"1.2\" fill=\"#fff\" opacity=\"0.4\"/><circle cx=\"617.3\" cy=\"200.6\" r=\"0.6\" fill=\"#fff\" opacity=\"0.9\"/><circle cx=\"568.7\" cy=\"183.3\" r=\"1.2\" fill=\"#fff\" opacity=\"0.3\"/><circle cx=\"1229.2\" cy=\"38.8\" r=\"0.8\" fill=\"#fff\" opacity=\"0.5\"/><circle cx=\"1466.9\" cy=\"149\" r=\"0.8\" fill=\"#fff\" opacity=\"0.5\"/><circle cx=\"879.1\" cy=\"265\" r=\"1.2\" fill=\"#fff\" opacity=\"0.8\"/><circle cx=\"445.5\" cy=\"124.6\" r=\"1\" fill=\"#fff\" opacity=\"0.7\"/><circle cx=\"608.7\" cy=\"69.2\" r=\"0.6\" fill=\"#fff\" opacity=\"0.4\"/><circle cx=\"371.1\" cy=\"70\" r=\"1.2\" fill=\"#fff\" opacity=\"0.8\"/><circle cx=\"291.7\" cy=\"84.6\" r=\"0.8\" fill=\"#fff\" opacity=\"0.5\"/><circle cx=\"590.8\" cy=\"169.9\" r=\"0.8\" fill=\"#fff\" opacity=\"0.7\"/><circle cx=\"824.8\" cy=\"185.3\" r=\"0.6\" fill=\"#fff\" opacity=\"0.5\"/><circle cx=\"1393.6\" cy=\"285.6\" r=\"1.6\" fill=\"#fff\" opacity=\"0.5\"/><circle cx=\"638.4\" cy=\"31.1\" r=\"1.2\" fill=\"#fff\" opacity=\"0.3\"/><circle cx=\"107.8\" cy=\"62.6\" r=\"0.8\" fill=\"#fff\" opacity=\"0.3\"/><circle cx=\"961.2\" cy=\"30.7\" r=\"1.6\" fill=\"#fff\" opacity=\"0.3\"/><circle cx=\"162.3\" cy=\"109.1\" r=\"0.6\" fill=\"#fff\" opacity=\"0.3\"/><circle cx=\"332.7\" cy=\"112.9\" r=\"1\" fill=\"#fff\" opacity=\"0.9\"/><circle cx=\"963.6\" cy=\"142.2\" r=\"0.6\" fill=\"#fff\" opacity=\"0.8\"/><circle cx=\"1589\" cy=\"139.8\" r=\"1.2\" fill=\"#fff\" opacity=\"0.5\"/><circle cx=\"230.6\" cy=\"224.9\" r=\"1\" fill=\"#fff\" opacity=\"0.6\"/><circle cx=\"1107.3\" cy=\"154.9\" r=\"0.8\" fill=\"#fff\" opacity=\"0.9\"/><circle cx=\"845.2\" cy=\"44\" r=\"1.6\" fill=\"#fff\" opacity=\"0.8\"/><circle cx=\"1213\" cy=\"89.4\" r=\"0.6\" fill=\"#fff\" opacity=\"0.7\"/><circle cx=\"417.8\" cy=\"110\" r=\"0.8\" fill=\"#fff\" opacity=\"0.5\"/><circle cx=\"356.5\" cy=\"162.5\" r=\"1.6\" fill=\"#fff\" opacity=\"0.5\"/><circle cx=\"356.9\" cy=\"243.5\" r=\"0.8\" fill=\"#fff\" opacity=\"0.8\"/><circle cx=\"1309.3\" cy=\"222\" r=\"0.8\" fill=\"#fff\" opacity=\"0.4\"/><circle cx=\"788.5\" cy=\"219.3\" r=\"0.6\" fill=\"#fff\" opacity=\"0.8\"/><circle cx=\"755.6\" cy=\"58.1\" r=\"1.6\" fill=\"#fff\" opacity=\"0.9\"/><circle cx=\"715.6\" cy=\"281.1\" r=\"1\" fill=\"#fff\" opacity=\"0.9\"/><circle cx=\"583.4\" cy=\"66.1\" r=\"0.8\" fill=\"#fff\" opacity=\"0.6\"/><circle cx=\"540.4\" cy=\"144.8\" r=\"1.6\" fill=\"#fff\" opacity=\"0.8\"/><circle cx=\"767.2\" cy=\"195.9\" r=\"0.6\" fill=\"#fff\" opacity=\"0.8\"/><circle cx=\"191.8\" cy=\"116.6\" r=\"0.8\" fill=\"#fff\" opacity=\"0.6\"/><circle cx=\"285.6\" cy=\"236.7\" r=\"1\" fill=\"#fff\" opacity=\"0.3\"/><circle cx=\"1513.9\" cy=\"216.5\" r=\"1.2\" fill=\"#fff\" opacity=\"0.5\"/><circle cx=\"1514.9\" cy=\"217.4\" r=\"0.8\" fill=\"#fff\" opacity=\"0.9\"/><circle cx=\"44.1\" cy=\"177.2\" r=\"1.2\" fill=\"#fff\" opacity=\"0.8\"/><circle cx=\"233.9\" cy=\"248\" r=\"1.2\" fill=\"#fff\" opacity=\"0.7\"/><circle cx=\"560.7\" cy=\"164.6\" r=\"0.8\" fill=\"#fff\" opacity=\"0.3\"/><circle cx=\"1279\" cy=\"217.9\" r=\"0.6\" fill=\"#fff\" opacity=\"0.6\"/><circle cx=\"1493.8\" cy=\"130.1\" r=\"0.8\" fill=\"#fff\" opacity=\"0.8\"/><circle cx=\"337.7\" cy=\"75.6\" r=\"1\" fill=\"#fff\" opacity=\"0.6\"/><circle cx=\"1221.9\" cy=\"97.8\" r=\"1.6\" fill=\"#fff\" opacity=\"0.5\"/><circle cx=\"209.7\" cy=\"273\" r=\"1\" fill=\"#fff\" opacity=\"0.8\"/><circle cx=\"1060\" cy=\"244.5\" r=\"1.6\" fill=\"#fff\" opacity=\"0.5\"/><circle cx=\"1468.4\" cy=\"150.5\" r=\"1.6\" fill=\"#fff\" opacity=\"0.3\"/><circle cx=\"816.9\" cy=\"261.8\" r=\"0.8\" fill=\"#fff\" opacity=\"0.6\"/><circle cx=\"1241.7\" cy=\"44.9\" r=\"0.8\" fill=\"#fff\" opacity=\"0.6\"/><circle cx=\"1160.3\" cy=\"166.9\" r=\"1\" fill=\"#fff\" opacity=\"0.7\"/><circle cx=\"1180\" cy=\"190\" r=\"160\" fill=\"url(#oAy)\"/><circle cx=\"1180\" cy=\"190\" r=\"46\" fill=\"#eef0d6\" opacity=\".92\"/><path d=\"M0,900L-42.9,560L-48.8,549.1L-22.8,511.1L-38.4,514.4L-18.4,480.7L-26.5,484L-11.7,451.4L3.2,484L-5,480.7L15.1,514.4L-0.5,511.1L25.5,549.1L19.5,560L-6.3,560L-9.8,552.5L5.6,526.5L-3.6,528.7L8.2,505.6L3.4,507.8L12.2,485.5L21,507.8L16.2,505.6L28.1,528.7L18.8,526.5L34.2,552.5L30.7,560L5.3,560L1.3,552.2L18.5,525L8.2,527.3L21.5,503.2L16.1,505.5L25.9,482.2L35.8,505.5L30.4,503.2L43.6,527.3L33.3,525L50.5,552.2L46.6,560L5.6,560L-0.9,545.8L27.4,496.3L10.4,500.6L32.2,456.7L23.3,460.9L39.5,418.5L55.6,460.9L46.7,456.7L68.5,500.6L51.6,496.3L79.8,545.8L73.3,560L15.8,560L8,545.2L42,493.5L21.6,497.9L47.9,452.1L37.2,456.5L56.6,412.1L76,456.5L65.3,452.1L91.6,497.9L71.2,493.5L105.2,545.2L97.4,560L47.4,560L42.7,550.8L63.3,518.5L50.9,521.3L66.9,492.7L60.4,495.5L72.2,467.8L84,495.5L77.5,492.7L93.5,521.3L81.1,518.5L101.8,550.8L97,560L67.3,560L62,548.9L85.2,510.2L71.3,513.5L89.2,479.2L81.9,482.6L95.2,449.4L108.4,482.6L101.2,479.2L119.1,513.5L105.1,510.2L128.3,548.9L123,560L73,560L65.1,546L99.8,497L79,501.2L105.8,457.7L94.9,461.9L114.7,419.9L134.6,461.9L123.6,457.7L150.4,501.2L129.6,497L164.3,546L156.4,560L103.9,560L97.2,545.9L126.5,496.4L108.9,500.6L131.5,456.8L122.3,461L139.1,418.6L155.8,461L146.6,456.8L169.2,500.6L151.6,496.4L181,545.9L174.3,560L130.7,560L125.5,549.7L148,513.5L134.5,516.6L151.9,484.6L144.8,487.7L157.7,456.7L170.6,487.7L163.5,484.6L180.9,516.6L167.3,513.5L189.9,549.7L184.7,560L142.1,560L135.8,547.6L163.1,504.3L146.7,508L167.7,469.7L159.2,473.4L174.7,436.3L190.3,473.4L181.7,469.7L202.7,508L186.4,504.3L213.6,547.6L207.4,560L167.6,560L163.2,550.6L182.3,517.6L170.8,520.4L185.6,491.2L179.6,494L190.5,465.8L201.4,494L195.4,491.2L210.1,520.4L198.7,517.6L217.8,550.6L213.4,560L172.7,560L165,545.5L198.7,494.7L178.4,499L204.4,454L193.8,458.4L213.1,414.8L232.3,458.4L221.8,454L247.7,499L227.5,494.7L261.2,545.5L253.5,560L208.7,560L204.5,551L222.8,519.4L211.8,522.1L226,494.1L220.2,496.8L230.7,469.8L241.2,496.8L235.4,494.1L249.6,522.1L238.6,519.4L257,551L252.8,560L218.2,560L212.3,547L238.4,501.6L222.7,505.5L242.9,465.3L234.7,469.2L249.6,430.3L264.5,469.2L256.3,465.3L276.4,505.5L260.8,501.6L286.9,547L280.9,560L250.2,560L245.8,551.7L265.2,522.6L253.6,525.1L268.5,499.4L262.4,501.9L273.5,477L284.6,501.9L278.5,499.4L293.4,525.1L281.8,522.6L301.2,551.7L296.7,560L251.2,560L243.9,547.3L275.8,503.1L256.6,506.9L281.2,467.7L271.2,471.4L289.4,433.5L307.6,471.4L297.6,467.7L322.1,506.9L303,503.1L334.9,547.3L327.6,560L280.6,560L275.5,549.6L297.9,513.3L284.4,516.4L301.7,484.3L294.7,487.4L307.5,456.3L320.3,487.4L313.2,484.3L330.5,516.4L317.1,513.3L339.5,549.6L334.4,560L296.2,560L291.3,550.1L312.7,515.3L299.8,518.3L316.3,487.5L309.6,490.5L321.8,460.7L334,490.5L327.3,487.5L343.7,518.3L330.9,515.3L352.3,550.1L347.4,560L307.6,560L301.3,547.4L328.8,503.2L312.3,507L333.5,467.8L324.9,471.6L340.5,433.7L356.2,471.6L347.6,467.8L368.8,507L352.3,503.2L379.8,547.4L373.5,560L331.9,560L326.6,550.6L350,517.9L335.9,520.7L354,491.6L346.6,494.5L360,466.4L373.4,494.5L366,491.6L384.1,520.7L370,517.9L393.4,550.6L388.1,560L338.6,560L331.8,545.7L361.7,495.4L343.8,499.7L366.9,455.3L357.5,459.6L374.6,416.5L391.7,459.6L382.3,455.3L405.4,499.7L387.4,495.4L417.4,545.7L410.5,560L378.9,560L375.2,552.3L391.4,525.5L381.7,527.8L394.2,504L389.1,506.3L398.4,483.3L407.6,506.3L402.5,504L415,527.8L405.3,525.5L421.5,552.3L417.8,560L398.4,560L393.8,551.5L413.9,522L401.8,524.5L417.4,498.3L411,500.8L422.5,475.5L434,500.8L427.7,498.3L443.3,524.5L431.2,522L451.3,551.5L446.7,560L406.9,560L399.6,546.2L431.8,497.9L412.5,502.1L437.4,459.3L427.2,463.4L445.7,422L464.1,463.4L454,459.3L478.8,502.1L459.5,497.9L491.7,546.2L484.4,560L442.5,560L437.2,549.8L460.4,513.9L446.5,517L464.3,485.2L457.1,488.3L470.3,457.5L483.5,488.3L476.3,485.2L494.1,517L480.2,513.9L503.4,549.8L498.1,560L461.6,560L456.2,549L479.7,510.7L465.6,514L483.7,480L476.3,483.3L489.7,450.4L503.2,483.3L495.8,480L513.9,514L499.8,510.7L523.3,549L517.9,560L473.2,560L466.8,546.6L494.5,499.7L477.9,503.7L499.2,462.2L490.5,466.2L506.3,426L522.1,466.2L513.4,462.2L534.7,503.7L518.2,499.7L545.8,546.6L539.5,560L508.7,560L504.6,550.8L522.6,518.8L511.8,521.6L525.7,493.2L520,495.9L530.3,468.5L540.6,495.9L535,493.2L548.9,521.6L538.1,518.8L556.1,550.8L552,560L519.5,560L514.8,550.9L535.7,519.1L523.1,521.8L539.2,493.7L532.7,496.4L544.6,469.2L556.6,496.4L550,493.7L566.1,521.8L553.6,519.1L574.5,550.9L569.7,560L538.3,560L534.1,550.9L552.6,519L541.5,521.7L555.8,493.5L549.9,496.2L560.5,468.8L571.1,496.2L565.3,493.5L579.5,521.7L568.4,519L586.9,550.9L582.7,560L534.5,560L527,545L559.8,492.7L540.1,497.2L565.4,450.8L555.1,455.3L573.8,410.5L592.6,455.3L582.3,450.8L607.6,497.2L587.9,492.7L620.7,545L613.2,560L569.6,560L564.2,548L587.9,506.1L573.7,509.7L592,472.6L584.5,476.2L598.1,440.3L611.7,476.2L604.2,472.6L622.6,509.7L608.3,506.1L632.1,548L626.6,560L576.3,560L568,545.5L604.3,494.7L582.6,499.1L610.6,454.1L599.2,458.5L619.9,414.9L640.7,458.5L629.2,454.1L657.2,499.1L635.5,494.7L671.8,545.5L663.5,560L611.1,560L606.3,551.6L627.3,522L614.7,524.5L630.9,498.3L624.3,500.9L636.3,475.5L648.3,500.9L641.7,498.3L657.8,524.5L645.3,522L666.2,551.6L661.4,560L629.1,560L623.7,548.8L647.1,509.4L633.1,512.8L651.1,477.9L643.7,481.3L657.1,447.5L670.4,481.3L663.1,477.9L681.1,512.8L667.1,509.4L690.4,548.8L685.1,560L644.3,560L638.3,547.6L664.5,504.3L648.8,508L669,469.6L660.7,473.4L675.7,436.2L690.6,473.4L682.4,469.6L702.6,508L686.9,504.3L713,547.6L707,560L663.1,560L656.3,545L685.9,492.7L668.1,497.2L691,450.8L681.7,455.3L698.6,410.4L715.5,455.3L706.2,450.8L729.1,497.2L711.3,492.7L740.9,545L734.1,560L678.8,560L672.5,549L700.2,510.3L683.5,513.6L704.9,479.4L696.2,482.7L712,449.5L727.9,482.7L719.1,479.4L740.5,513.6L723.9,510.3L751.6,549L745.3,560L707.7,560L703.1,551L723,519.7L711.1,522.3L726.4,494.6L720.1,497.2L731.4,470.3L742.8,497.2L736.5,494.6L751.8,522.3L739.9,519.7L759.8,551L755.2,560L718.5,560L712,547.8L740.4,505.1L723.4,508.8L745.3,470.9L736.4,474.6L752.6,438L768.8,474.6L759.9,470.9L781.8,508.8L764.8,505.1L793.2,547.8L786.7,560L730,560L722,545.9L757.3,496.5L736.1,500.7L763.3,457L752.2,461.2L772.4,418.9L792.6,461.2L781.5,457L808.7,500.7L787.6,496.5L822.9,545.9L814.8,560L767.5,560L763.3,551.3L781.5,520.8L770.6,523.4L784.7,496.3L778.9,498.9L789.3,472.8L799.8,498.9L794,496.3L808.1,523.4L797.1,520.8L815.4,551.3L811.2,560L765,560L757.4,545.9L790.7,496.8L770.7,501L796.4,457.4L785.9,461.6L804.9,419.4L824,461.6L813.5,457.4L839.2,501L819.2,496.8L852.5,545.9L844.9,560L774.9,560L766.4,545.1L803.8,492.9L781.3,497.4L810.2,451.1L798.4,455.6L819.8,410.8L841.2,455.6L829.5,451.1L858.3,497.4L835.9,492.9L873.3,545.1L864.8,560L823.4,560L819.7,552.9L836.1,528L826.3,530.1L838.9,508.1L833.8,510.2L843.2,488.9L852.6,510.2L847.4,508.1L860.1,530.1L850.2,528L866.6,552.9L862.9,560L842.1,560L837.3,549.6L858.1,513L845.6,516.1L861.7,483.7L855.1,486.9L867,455.5L878.9,486.9L872.4,483.7L888.4,516.1L875.9,513L896.7,549.6L892,560L861.2,560L856.1,550L878.6,514.8L865.1,517.8L882.5,486.7L875.4,489.7L888.3,459.5L901.1,489.7L894.1,486.7L911.4,517.8L897.9,514.8L920.5,550L915.3,560L880,560L873.7,548.2L901.3,506.9L884.7,510.5L906.1,473.9L897.4,477.5L913.2,442.1L929,477.5L920.3,473.9L941.7,510.5L925.1,506.9L952.8,548.2L946.4,560L905.5,560L901.4,551.5L919.3,521.8L908.5,524.4L922.4,498.1L916.7,500.6L927,475.2L937.2,500.6L931.6,498.1L945.4,524.4L934.6,521.8L952.5,551.5L948.4,560L914.7,560L909.8,550.1L931.1,515.4L918.3,518.4L934.7,487.6L928.1,490.6L940.2,460.9L952.3,490.6L945.7,487.6L962.1,518.4L949.3,515.4L970.6,550.1L965.7,560L942.5,560L938.2,550.4L957.2,516.9L945.8,519.7L960.4,490L954.5,492.9L965.3,464.1L976.2,492.9L970.2,490L984.8,519.7L973.4,516.9L992.4,550.4L988.1,560L967.6,560L963.4,551.3L981.5,520.7L970.6,523.3L984.6,496.2L978.9,498.8L989.2,472.6L999.5,498.8L993.8,496.2L1007.7,523.3L996.9,520.7L1015,551.3L1010.8,560L987,560L983.3,552.3L999.5,525.5L989.8,527.8L1002.3,504L997.2,506.3L1006.4,483.3L1015.7,506.3L1010.6,504L1023.1,527.8L1013.4,525.5L1029.6,552.3L1025.9,560L1001.8,560L996.8,551L1018.4,519.6L1005.5,522.3L1022.1,494.4L1015.3,497.1L1027.6,470.1L1039.9,497.1L1033.1,494.4L1049.7,522.3L1036.8,519.6L1058.3,551L1053.4,560L1008.7,560L1002.4,546.5L1030,499.1L1013.5,503.1L1034.8,461.2L1026.1,465.2L1041.9,424.6L1057.7,465.2L1049,461.2L1070.3,503.1L1053.7,499.1L1081.3,546.5L1075,560L1036.3,560L1031.3,549.8L1052.9,514.3L1040,517.4L1056.6,485.9L1049.8,488.9L1062.2,458.5L1074.5,488.9L1067.7,485.9L1084.4,517.4L1071.4,514.3L1093,549.8L1088.1,560L1060,560L1055.6,552.3L1074.8,525.5L1063.3,527.8L1078.1,504L1072.1,506.3L1083,483.2L1094,506.3L1087.9,504L1102.7,527.8L1091.2,525.5L1110.4,552.3L1106,560L1082.2,560L1077.6,551.8L1097.8,522.9L1085.7,525.4L1101.3,499.8L1094.9,502.3L1106.5,477.6L1118.1,502.3L1111.7,499.8L1127.4,525.4L1115.2,522.9L1135.5,551.8L1130.9,560L1095.5,560L1089.1,548.2L1117.2,507L1100.3,510.6L1122,474.1L1113.2,477.6L1129.2,442.3L1145.3,477.6L1136.4,474.1L1158.1,510.6L1141.3,507L1169.4,548.2L1163,560L1123.3,560L1118,549L1141.2,510.7L1127.3,514L1145.2,480L1137.9,483.3L1151.1,450.5L1164.4,483.3L1157.1,480L1175,514L1161.1,510.7L1184.3,549L1179,560L1148.1,560L1143.6,551.8L1163.4,523.3L1151.5,525.7L1166.7,500.4L1160.5,502.9L1171.8,478.4L1183.1,502.9L1176.9,500.4L1192.1,525.7L1180.3,523.3L1200,551.8L1195.5,560L1164.4,560L1158.8,548.9L1183.2,510L1168.5,513.4L1187.4,478.9L1179.7,482.3L1193.7,449L1207.6,482.3L1200,478.9L1218.8,513.4L1204.1,510L1228.6,548.9L1223,560L1182.6,560L1176.4,549L1203.7,510.3L1187.3,513.6L1208.3,479.4L1199.8,482.7L1215.4,449.6L1230.9,482.7L1222.4,479.4L1243.4,513.6L1227,510.3L1254.3,549L1248.1,560L1204.2,560L1197.8,548.5L1225.7,508L1209,511.5L1230.5,475.7L1221.7,479.2L1237.7,444.5L1253.6,479.2L1244.8,475.7L1266.4,511.5L1249.6,508L1277.5,548.5L1271.1,560L1215,560L1208.1,547.5L1238.2,503.8L1220.1,507.5L1243.3,468.8L1233.9,472.6L1251.1,435.1L1268.2,472.6L1258.8,468.8L1282,507.5L1263.9,503.8L1294,547.5L1287.1,560L1232.1,560L1224.3,545.4L1258.3,494.1L1237.9,498.5L1264.1,453.1L1253.4,457.5L1272.9,413.5L1292.3,457.5L1281.6,453.1L1307.8,498.5L1287.4,494.1L1321.4,545.4L1313.7,560L1266.7,560L1262.8,552.7L1279.8,527L1269.6,529.2L1282.7,506.5L1277.4,508.7L1287.1,486.7L1296.8,508.7L1291.5,506.5L1304.6,529.2L1294.4,527L1311.4,552.7L1307.5,560L1285.3,560L1280.3,550L1302.4,514.9L1289.1,517.9L1306.2,486.9L1299.2,489.9L1311.9,459.9L1324.6,489.9L1317.6,486.9L1334.7,517.9L1321.4,514.9L1343.6,550L1338.5,560L1306.3,560L1302.7,552.8L1318.8,527.8L1309.1,530L1321.6,507.8L1316.5,509.9L1325.7,488.5L1334.9,509.9L1329.9,507.8L1342.3,530L1332.6,527.8L1348.8,552.8L1345.1,560L1317.7,560L1313,550.9L1333.2,519L1321.1,521.7L1336.7,493.5L1330.3,496.2L1341.9,468.9L1353.4,496.2L1347.1,493.5L1362.6,521.7L1350.5,519L1370.7,550.9L1366.1,560L1313.2,560L1305.1,545.5L1340.7,494.9L1319.3,499.3L1346.8,454.4L1335.6,458.8L1355.9,415.4L1376.3,458.8L1365.1,454.4L1392.6,499.3L1371.2,494.9L1406.8,545.5L1398.7,560L1338.3,560L1332.2,548.8L1358.8,509.6L1342.8,512.9L1363.4,478.2L1355,481.5L1370.2,447.9L1385.5,481.5L1377.1,478.2L1397.7,512.9L1381.7,509.6L1408.3,548.8L1402.2,560L1349.8,560L1342.3,546.5L1375.1,499.4L1355.4,503.4L1380.7,461.6L1370.4,465.7L1389.2,425.3L1407.9,465.7L1397.6,461.6L1422.9,503.4L1403.2,499.4L1436,546.5L1428.5,560L1372.5,560L1366.3,546.9L1393.5,501.3L1377.2,505.2L1398.2,464.7L1389.6,468.6L1405.2,429.5L1420.8,468.6L1412.2,464.7L1433.3,505.2L1416.9,501.3L1444.2,546.9L1437.9,560L1395.1,560L1389.1,549.3L1415.1,511.9L1399.5,515.1L1419.6,482L1411.4,485.2L1426.3,453.2L1441.1,485.2L1433,482L1453,515.1L1437.4,511.9L1463.4,549.3L1457.5,560L1404.1,560L1397.1,545.7L1427.4,495.7L1409.2,500L1432.6,455.7L1423.1,460L1440.4,417.2L1457.7,460L1448.2,455.7L1471.6,500L1453.4,495.7L1483.7,545.7L1476.8,560L1424.2,560L1418.5,547.9L1443.5,505.7L1428.5,509.3L1447.8,471.9L1439.9,475.6L1454.2,439.4L1468.5,475.6L1460.6,471.9L1479.9,509.3L1464.9,505.7L1489.9,547.9L1484.2,560L1447.7,560L1442.6,550.3L1465,516.6L1451.5,519.5L1468.9,489.5L1461.8,492.4L1474.6,463.5L1487.5,492.4L1480.4,489.5L1497.7,519.5L1484.3,516.6L1506.7,550.3L1501.6,560L1467,560L1461.4,548L1485.8,506.1L1471.2,509.7L1490,472.6L1482.3,476.2L1496.2,440.3L1510.1,476.2L1502.5,472.6L1521.3,509.7L1506.7,506.1L1531,548L1525.4,560L1482.5,560L1476.3,549.1L1503.6,511L1487.2,514.3L1508.2,480.5L1499.7,483.8L1515.3,451.1L1530.8,483.8L1522.3,480.5L1543.3,514.3L1526.9,511L1554.2,549.1L1548,560L1506.2,560L1501.8,551.3L1521.3,520.7L1509.6,523.3L1524.6,496.2L1518.5,498.8L1529.7,472.6L1540.8,498.8L1534.7,496.2L1549.7,523.3L1538,520.7L1557.6,551.3L1553.1,560L1526.7,560L1522,550.7L1542.6,518.2L1530.2,521L1546.1,492.2L1539.7,495L1551.4,467.2L1563.2,495L1556.7,492.2L1572.6,521L1560.3,518.2L1580.9,550.7L1576.2,560L1533.2,560L1525.5,545.1L1559.4,492.7L1539.1,497.2L1565.2,450.9L1554.6,455.4L1573.9,410.5L1593.3,455.4L1582.6,450.9L1608.8,497.2L1588.4,492.7L1622.3,545.1L1614.6,560L1570.4,560L1566.5,552.3L1583.6,525.4L1573.3,527.7L1586.5,503.9L1581.1,506.2L1590.9,483.1L1600.7,506.2L1595.3,503.9L1608.5,527.7L1598.2,525.4L1615.3,552.3L1611.4,560L1587.1,560L1583.2,552.4L1600.3,525.7L1590,528L1603.2,504.4L1597.8,506.7L1607.6,483.9L1617.4,506.7L1612,504.4L1625.2,528L1614.9,525.7L1632,552.4L1628.1,560L1600,900Z\" fill=\"#2f5f50\"/><rect y=\"559\" width=\"1600\" height=\"341\" fill=\"#2f5f50\"/><rect y=\"440\" width=\"1600\" height=\"120\" fill=\"url(#oSis)\"/><path d=\"M0,900L-64,630L-71.3,617.1L-39.5,572.1L-58.6,576L-34,536.1L-44,539.9L-25.8,501.3L-7.7,539.9L-17.7,536.1L6.9,576L-12.2,572.1L19.6,617.1L12.3,630L-20.5,630L-24.9,620.3L-5.3,586.1L-17.1,589.1L-2,558.9L-8.1,561.8L3.1,532.5L14.3,561.8L8.1,558.9L23.2,589.1L11.5,586.1L31.1,620.3L26.6,630L-0.8,630L-6.5,618.4L18.6,577.7L3.5,581.2L22.9,545.2L15,548.7L29.4,513.8L43.7,548.7L35.8,545.2L55.2,581.2L40.1,577.7L65.2,618.4L59.5,630L14.7,630L7.3,614.7L39.7,561.1L20.2,565.7L45.2,518.2L35.1,522.8L53.6,476.8L72.1,522.8L61.9,518.2L86.9,565.7L67.5,561.1L99.9,614.7L92.5,630L36.8,630L30.3,617.3L58.7,573.1L41.7,576.9L63.5,537.6L54.6,541.4L70.8,503.5L87,541.4L78.1,537.6L99.9,576.9L82.9,573.1L111.3,617.3L104.8,630L67.1,630L61,617.1L87.6,571.8L71.6,575.6L92.1,535.5L83.8,539.4L98.9,500.6L114.1,539.4L105.7,535.5L126.2,575.6L110.3,571.8L136.8,617.1L130.7,630L86.6,630L78.7,614.2L113.3,558.8L92.5,563.6L119.2,514.5L108.3,519.3L128.1,471.8L147.9,519.3L137,514.5L163.7,563.6L142.9,558.8L177.5,614.2L169.6,630L119.8,630L113.3,616.8L141.9,570.8L124.7,574.7L146.8,533.9L137.8,537.9L154.1,498.4L170.4,537.9L161.5,533.9L183.5,574.7L166.3,570.8L194.9,616.8L188.4,630L139.8,630L133.8,617.7L160.1,574.6L144.3,578.3L164.7,540.1L156.4,543.8L171.4,506.9L186.5,543.8L178.2,540.1L198.6,578.3L182.7,574.6L209.1,617.7L203.1,630L153.1,630L145.8,617L178,571.6L158.7,575.5L183.6,535.2L173.4,539.1L191.9,500.2L210.3,539.1L200.2,535.2L225.1,575.5L205.7,571.6L238,617L230.6,630L184.3,630L179.3,620.9L201,589L188,591.7L204.7,563.4L197.9,566.2L210.3,538.8L222.6,566.2L215.8,563.4L232.5,591.7L219.5,589L241.2,620.9L236.2,630L204.3,630L199.5,620.4L220.5,586.6L207.9,589.5L224.1,559.6L217.5,562.5L229.5,533.5L241.5,562.5L234.9,559.6L251.1,589.5L238.5,586.6L259.5,620.4L254.7,630L228.5,630L223,620.2L247.2,586.1L232.6,589L251.3,558.7L243.7,561.7L257.5,532.4L271.4,561.7L263.8,558.7L282.4,589L267.9,586.1L292.1,620.2L286.6,630L239.4,630L230.9,612.5L268,551.1L245.7,556.3L274.4,501.9L262.7,507.2L283.9,454.6L305.2,507.2L293.5,501.9L322.1,556.3L299.9,551.1L337,612.5L328.5,630L256.9,630L248.6,614.4L284.8,559.7L263.1,564.4L291,516L279.6,520.7L300.3,473.8L320.9,520.7L309.6,516L337.5,564.4L315.8,559.7L351.9,614.4L343.7,630L268.5,630L259.1,611.3L300.3,545.8L275.6,551.4L307.4,493.4L294.4,499L318,442.9L341.6,499L328.6,493.4L360.4,551.4L335.7,545.8L376.9,611.3L367.5,630L289.9,630L280.8,613.3L320.9,554.7L296.8,559.7L327.8,507.9L315.2,512.9L338.1,462.7L361.1,512.9L348.4,507.9L379.4,559.7L355.3,554.7L395.5,613.3L386.3,630L333.2,630L328.2,620.7L350.3,588.2L337,591L354.1,562.2L347.2,565L359.8,537.1L372.5,565L365.5,562.2L382.6,591L369.3,588.2L391.5,620.7L386.4,630L332.8,630L323.6,612.2L363.9,550.1L339.7,555.4L370.8,500.4L358.1,505.7L381.2,452.4L404.2,505.7L391.5,500.4L422.6,555.4L398.4,550.1L438.7,612.2L429.5,630L370.4,630L364.9,620.2L389.2,585.9L374.6,588.8L393.4,558.4L385.8,561.4L399.7,531.9L413.6,561.4L405.9,558.4L424.7,588.8L410.1,585.9L434.4,620.2L428.9,630L384.1,630L377,614.9L407.9,561.8L389.4,566.4L413.2,519.4L403.5,524L421.1,478.5L438.8,524L429.1,519.4L452.9,566.4L434.4,561.8L465.2,614.9L458.2,630L408.1,630L400.3,616.1L434.5,567.6L414,571.8L440.4,528.9L429.6,533L449.2,491.4L468.7,533L458,528.9L484.4,571.8L463.8,567.6L498.1,616.1L490.3,630L444.5,630L439.1,619.3L462.6,581.8L448.5,585L466.6,551.8L459.2,555L472.6,522.9L486.1,555L478.7,551.8L496.8,585L482.7,581.8L506.2,619.3L500.8,630L459.3,630L453.1,618.4L480.5,578L464.1,581.5L485.2,545.6L476.6,549.1L492.3,514.4L507.9,549.1L499.3,545.6L520.5,581.5L504,578L531.5,618.4L525.2,630L484.4,630L478.1,616.9L505.5,571.2L489.1,575.1L510.2,534.6L501.6,538.6L517.2,499.4L532.8,538.6L524.2,534.6L545.3,575.1L528.9,571.2L556.3,616.9L550,630L501.6,630L494.3,614.3L526.1,559.4L507,564.1L531.5,515.5L521.5,520.2L539.7,473.1L557.9,520.2L547.9,515.5L572.4,564.1L553.3,559.4L585.1,614.3L577.9,630L538.3,630L533.3,620.2L555.1,586.1L542,589L558.9,558.8L552,561.7L564.5,532.5L577,561.7L570.1,558.8L587,589L573.9,586.1L595.7,620.2L590.7,630L553.2,630L545.9,615.5L578,564.7L558.7,569.1L583.5,524.1L573.4,528.5L591.7,485L610.1,528.5L600,524.1L624.7,569.1L605.5,564.7L637.6,615.5L630.2,630L568.3,630L559.9,613.4L596.4,555.3L574.5,560.3L602.7,508.9L591.2,513.9L612.1,464.1L632.9,513.9L621.5,508.9L649.6,560.3L627.7,555.3L664.2,613.4L655.9,630L607.3,630L601.9,618.6L625.4,578.5L611.3,581.9L629.5,546.5L622.1,549.9L635.5,515.6L649,549.9L641.6,546.5L659.7,581.9L645.6,578.5L669.1,618.6L663.8,630L627.4,630L621.3,617.8L647.7,575.1L631.9,578.8L652.3,541L644,544.6L659.1,508.1L674.2,544.6L665.9,541L686.2,578.8L670.4,575.1L696.8,617.8L690.8,630L660.2,630L655.2,619L676.9,580.4L663.9,583.7L680.6,549.5L673.8,552.9L686.2,519.8L698.7,552.9L691.8,549.5L708.6,583.7L695.5,580.4L717.3,619L712.3,630L677.7,630L670.7,617.2L701.2,572.3L682.9,576.1L706.4,536.4L696.9,540.2L714.3,501.7L731.7,540.2L722.1,536.4L745.7,576.1L727.4,572.3L757.9,617.2L750.9,630L699.5,630L693.1,618.3L720.9,577.3L704.2,580.8L725.7,544.6L717,548.1L732.9,513L748.8,548.1L740.1,544.6L761.6,580.8L744.8,577.3L772.7,618.3L766.3,630L717.4,630L710.1,615.3L742,563.7L722.8,568.1L747.4,522.4L737.4,526.8L755.6,482.6L773.8,526.8L763.8,522.4L788.4,568.1L769.3,563.7L801.1,615.3L793.9,630L739.8,630L732,615.7L766.3,565.7L745.7,570L772.2,525.7L761.4,530L781,487.1L800.7,530L789.9,525.7L816.4,570L795.7,565.7L830.1,615.7L822.2,630L779.4,630L773.9,620.1L798.3,585.3L783.6,588.3L802.5,557.5L794.8,560.5L808.8,530.7L822.7,560.5L815.1,557.5L833.9,588.3L819.2,585.3L843.7,620.1L838.1,630L789,630L781.2,614.5L815.3,560.4L794.9,565.1L821.1,517.2L810.4,521.8L829.9,475.4L849.3,521.8L838.6,517.2L864.9,565.1L844.5,560.4L878.5,614.5L870.7,630L798.5,630L788.7,612.9L831.5,552.9L805.8,558L838.9,504.9L825.4,510L849.9,458.6L874.4,510L861,504.9L894,558L868.3,552.9L911.2,612.9L901.4,630L829.4,630L822.1,616.7L853.8,570.4L834.8,574.3L859.2,533.3L849.3,537.2L867.3,497.5L885.4,537.2L875.5,533.3L899.9,574.3L880.9,570.4L912.6,616.7L905.3,630L844.4,630L834.8,611.3L876.6,545.9L851.5,551.5L883.7,493.6L870.6,499.2L894.5,443.2L918.3,499.2L905.2,493.6L937.4,551.5L912.3,545.9L954.1,611.3L944.5,630L856.6,630L846.3,611.7L891.6,547.6L864.4,553.1L899.4,496.4L885.2,501.9L911.1,447L937,501.9L922.8,496.4L957.8,553.1L930.5,547.6L975.9,611.7L965.6,630L897.9,630L891,616.3L921.3,568.4L903.1,572.5L926.5,530.1L917,534.2L934.2,493.2L951.5,534.2L942,530.1L965.4,572.5L947.2,568.4L977.5,616.3L970.6,630L933.5,630L928.2,618.8L951.2,579.4L937.4,582.8L955.1,548L947.9,551.3L961,517.6L974.2,551.3L967,548L984.7,582.8L970.9,579.4L993.9,618.8L988.6,630L961.2,630L955.6,619.9L980.1,584.6L965.4,587.6L984.3,556.4L976.6,559.4L990.5,529.1L1004.5,559.4L996.8,556.4L1015.7,587.6L1001,584.6L1025.5,619.9L1019.9,630L964.6,630L954.8,612.5L997.7,551.4L972,556.6L1005.1,502.5L991.6,507.7L1016.2,455.3L1040.7,507.7L1027.2,502.5L1060.4,556.6L1034.6,551.4L1077.6,612.5L1067.7,630L993.5,630L986,613.2L1018.9,554.5L999.2,559.6L1024.5,507.6L1014.2,512.6L1033,462.3L1051.8,512.6L1041.4,507.6L1066.8,559.6L1047.1,554.5L1080,613.2L1072.4,630L1015.4,630L1008.8,615.3L1037.9,563.9L1020.4,568.3L1042.9,522.7L1033.7,527.1L1050.4,483.1L1067,527.1L1057.9,522.7L1080.3,568.3L1062.9,563.9L1092,615.3L1085.3,630L1024.6,630L1014.7,611.4L1057.8,546.2L1031.9,551.8L1065.1,494L1051.6,499.6L1076.2,443.8L1100.8,499.6L1087.3,494L1120.5,551.8L1094.6,546.2L1137.7,611.4L1127.8,630L1061,630L1053.7,616.6L1085.7,569.8L1066.5,573.8L1091.1,532.4L1081.1,536.4L1099.4,496.3L1117.6,536.4L1107.6,532.4L1132.2,573.8L1113,569.8L1145,616.6L1137.7,630L1080.5,630L1073.7,618L1103.6,576L1085.7,579.6L1108.7,542.4L1099.3,546L1116.4,510L1133.4,546L1124.1,542.4L1147.1,579.6L1129.2,576L1159,618L1152.2,630L1101.2,630L1094.9,618.4L1122.8,577.8L1106,581.2L1127.5,545.3L1118.8,548.7L1134.7,513.9L1150.7,548.7L1141.9,545.3L1163.4,581.2L1146.7,577.8L1174.6,618.4L1168.2,630L1106.9,630L1098.6,615.6L1134.8,565.3L1113.1,569.6L1141,525.1L1129.7,529.4L1150.3,486.3L1171,529.4L1159.6,525.1L1187.6,569.6L1165.8,565.3L1202,615.6L1193.8,630L1134.5,630L1127.7,617.8L1157.3,575.3L1139.5,578.9L1162.3,541.2L1153,544.9L1169.9,508.4L1186.8,544.9L1177.5,541.2L1200.3,578.9L1182.6,575.3L1212.1,617.8L1205.4,630L1150.2,630L1142.8,615.7L1175.1,565.8L1155.7,570.1L1180.7,525.9L1170.5,530.2L1189,487.4L1207.5,530.2L1197.3,525.9L1222.2,570.1L1202.8,565.8L1235.2,615.7L1227.8,630L1168.4,630L1161.5,616.9L1191.9,571L1173.6,574.9L1197.2,534.2L1187.6,538.2L1205,498.8L1222.4,538.2L1212.8,534.2L1236.4,574.9L1218.1,571L1248.6,616.9L1241.6,630L1189.2,630L1183,619.1L1209.9,580.8L1193.8,584L1214.5,550.1L1206,553.4L1221.4,520.6L1236.7,553.4L1228.3,550.1L1249,584L1232.9,580.8L1259.8,619.1L1253.6,630L1221.7,630L1217,620.2L1237.5,585.9L1225.2,588.8L1241,558.4L1234.5,561.3L1246.3,531.9L1258,561.3L1251.5,558.4L1267.3,588.8L1255,585.9L1275.5,620.2L1270.8,630L1233.8,630L1227.3,617.3L1255.7,572.8L1238.7,576.7L1260.6,537.3L1251.7,541.1L1267.9,503L1284.1,541.1L1275.2,537.3L1297.1,576.7L1280.1,572.8L1308.5,617.3L1302,630L1251.5,630L1243.5,613.8L1278.5,557.2L1257.5,562L1284.5,511.9L1273.5,516.7L1293.5,468.2L1313.5,516.7L1302.5,511.9L1329.5,562L1308.5,557.2L1343.5,613.8L1335.5,630L1291.6,630L1287.2,620.9L1306.5,589.2L1294.9,591.9L1309.8,563.8L1303.7,566.5L1314.7,539.3L1325.7,566.5L1319.7,563.8L1334.5,591.9L1323,589.2L1342.2,620.9L1337.8,630L1316.4,630L1311.5,620.3L1333.1,586.5L1320.2,589.4L1336.9,559.4L1330.1,562.3L1342.4,533.3L1354.8,562.3L1348,559.4L1364.7,589.4L1351.7,586.5L1373.3,620.3L1368.4,630L1319.5,630L1311.7,613.3L1346.1,555L1325.4,560L1352,508.4L1341.2,513.4L1360.9,463.4L1380.6,513.4L1369.7,508.4L1396.3,560L1375.7,555L1410.1,613.3L1402.2,630L1348.8,630L1342.2,618.3L1370.9,577.6L1353.7,581.1L1375.8,545L1366.8,548.4L1383.1,513.5L1399.5,548.4L1390.5,545L1412.6,581.1L1395.4,577.6L1424,618.3L1417.5,630L1358.2,630L1350.2,614.8L1385.3,561.4L1364.2,566L1391.3,518.8L1380.3,523.3L1400.3,477.6L1420.3,523.3L1409.3,518.8L1436.4,566L1415.3,561.4L1450.4,614.8L1442.4,630L1387.7,630L1379.8,616.1L1414.1,567.7L1393.5,571.8L1419.9,528.9L1409.2,533L1428.7,491.5L1448.3,533L1437.5,528.9L1463.9,571.8L1443.4,567.7L1477.6,616.1L1469.8,630L1400.7,630L1392.2,615.1L1429.3,562.7L1407.1,567.2L1435.6,520.9L1424,525.4L1445.1,480.5L1466.3,525.4L1454.6,520.9L1483.2,567.2L1461,562.7L1498,615.1L1489.5,630L1436.1,630L1431.2,620.8L1452.4,588.4L1439.7,591.2L1456.1,562.6L1449.4,565.3L1461.5,537.6L1473.6,565.3L1466.9,562.6L1483.3,591.2L1470.6,588.4L1491.8,620.8L1486.9,630L1443.2,630L1435.6,613.9L1468.8,557.6L1448.9,562.4L1474.5,512.5L1464.1,517.3L1483,469L1502,517.3L1491.6,512.5L1517.2,562.4L1497.3,557.6L1530.5,613.9L1522.9,630L1463.8,630L1455.9,613.9L1490.3,557.5L1469.7,562.3L1496.2,512.3L1485.4,517.2L1505.1,468.8L1524.7,517.2L1513.9,512.3L1540.5,562.3L1519.8,557.5L1554.3,613.9L1546.4,630L1498.2,630L1493.6,620.2L1513.7,585.9L1501.6,588.9L1517.1,558.5L1510.8,561.4L1522.3,532.1L1533.8,561.4L1527.5,558.5L1543,588.9L1530.9,585.9L1551,620.2L1546.4,630L1498.6,630L1490.6,614.5L1525.6,560.1L1504.6,564.8L1531.6,516.7L1520.6,521.3L1540.6,474.8L1560.6,521.3L1549.6,516.7L1576.6,564.8L1555.6,560.1L1590.6,614.5L1582.6,630L1528.5,630L1521.9,617.9L1550.6,575.5L1533.4,579.1L1555.5,541.5L1546.5,545.2L1562.9,508.8L1579.3,545.2L1570.3,541.5L1592.4,579.1L1575.2,575.5L1603.9,617.9L1597.3,630L1540.6,630L1531.1,611.2L1572.7,545.2L1547.7,550.8L1579.8,492.4L1566.7,498.1L1590.5,441.5L1614.3,498.1L1601.2,492.4L1633.3,550.8L1608.3,545.2L1650,611.2L1640.4,630L1584.1,630L1579.6,620.2L1599.3,586L1587.5,588.9L1602.6,558.6L1596.5,561.5L1607.7,532.2L1618.9,561.5L1612.7,558.6L1627.8,588.9L1616.1,586L1635.7,620.2L1631.2,630L1600,900Z\" fill=\"#21493e\"/><rect y=\"629\" width=\"1600\" height=\"271\" fill=\"#21493e\"/><rect y=\"510\" width=\"1600\" height=\"120\" fill=\"url(#oSis)\"/><path d=\"M0,900L-81.9,710L-92.2,691.3L-47.5,625.7L-74.3,631.3L-39.8,573.2L-53.9,578.9L-28.3,522.7L-2.8,578.9L-16.8,573.2L17.6,631.3L-9.2,625.7L35.5,691.3L25.3,710L-56.8,710L-67.1,688.8L-21.8,614.5L-49,620.9L-14.1,555.1L-28.3,561.4L-2.4,497.8L23.4,561.4L9.2,555.1L44.1,620.9L17,614.5L62.2,688.8L51.9,710L-6,710L-13,696.9L17.7,651.3L-0.7,655.2L23,614.7L13.3,618.6L30.9,579.5L48.5,618.6L38.8,614.7L62.5,655.2L44.1,651.3L74.8,696.9L67.8,710L4.5,710L-4.8,691.5L36,626.8L11.5,632.3L43,575L30.2,580.5L53.6,525L76.9,580.5L64.1,575L95.6,632.3L71.1,626.8L112,691.5L102.6,710L22.8,710L12.2,689.2L58.6,616.2L30.7,622.4L66.5,557.8L51.9,564.1L78.4,501.5L105,564.1L90.4,557.8L126.2,622.4L98.3,616.2L144.7,689.2L134.1,710L67.2,710L59.3,695L93.9,642.6L73.2,647.1L99.9,600.7L89,605.2L108.8,560.2L128.5,605.2L117.7,600.7L144.4,647.1L123.6,642.6L158.2,695L150.3,710L91.1,710L82.7,693.5L119.4,635.7L97.4,640.7L125.7,589.5L114.2,594.5L135.1,544.9L156,594.5L144.5,589.5L172.8,640.7L150.8,635.7L187.4,693.5L179.1,710L136.8,710L130.8,697.3L157.1,652.7L141.3,656.5L161.6,617L153.4,620.8L168.4,582.6L183.5,620.8L175.2,617L195.6,656.5L179.7,652.7L206.1,697.3L200.1,710L138.7,710L129.2,690.7L170.9,623.3L145.9,629.1L178,569.3L164.9,575.1L188.7,517.3L212.6,575.1L199.5,569.3L231.6,629.1L206.6,623.3L248.3,690.7L238.8,710L158,710L147.4,686.6L193.9,604.5L166,611.5L201.9,538.9L187.2,545.9L213.8,475.5L240.4,545.9L225.8,538.9L261.7,611.5L233.8,604.5L280.3,686.6L269.7,710L185.9,710L174.4,689.7L224.6,618.8L194.5,624.8L233.3,562L217.5,568.1L246.2,507.3L274.9,568.1L259.1,562L297.8,624.8L267.7,618.8L317.9,689.7L306.4,710L213.7,710L202.9,689.3L250.3,617L221.9,623.2L258.4,559.2L243.5,565.4L270.6,503.4L297.7,565.4L282.8,559.2L319.3,623.2L290.9,617L338.3,689.3L327.5,710L248,710L237.4,686.6L284,604.9L256,611.9L292,539.5L277.3,546.5L304,476.4L330.6,546.5L316,539.5L352,611.9L324,604.9L370.6,686.6L359.9,710L300.1,710L292.9,696.7L324.3,650.2L305.5,654.2L329.7,613L319.8,617L337.7,577.1L355.6,617L345.8,613L370,654.2L351.2,650.2L382.5,696.7L375.4,710L303.7,710L292,688.7L343.2,614.1L312.4,620.5L351.9,554.4L335.9,560.8L365.1,496.8L394.4,560.8L378.3,554.4L417.8,620.5L387.1,614.1L438.3,688.7L426.6,710L347.2,710L337.1,688.2L381.4,612L354.8,618.5L389,551L375.1,557.6L400.4,492.2L425.7,557.6L411.8,551L446,618.5L419.4,612L463.7,688.2L453.6,710L392.3,710L385.4,697.9L415.5,655.5L397.4,659.2L420.6,621.6L411.2,625.3L428.3,589L445.5,625.3L436.1,621.6L459.2,659.2L441.2,655.5L471.2,697.9L464.4,710L403,710L393.6,689.7L435.1,618.6L410.2,624.7L442.2,561.8L429.1,567.9L452.9,506.9L476.6,567.9L463.5,561.8L495.6,624.7L470.7,618.6L512.2,689.7L502.7,710L416.8,710L405.5,687.7L455,609.5L425.3,616.2L463.5,547L447.9,553.7L476.2,486.7L504.5,553.7L489,547L527.2,616.2L497.5,609.5L547,687.7L535.7,710L457.6,710L447.8,690.9L490.8,623.8L465,629.6L498.2,570.2L484.6,576L509.2,518.5L533.8,576L520.3,570.2L553.5,629.6L527.7,623.8L570.7,690.9L560.8,710L498.8,710L491.8,696.1L522.3,647.4L504,651.5L527.5,608.4L517.9,612.6L535.3,570.8L552.7,612.6L543.2,608.4L566.6,651.5L548.4,647.4L578.8,696.1L571.9,710L517.6,710L508.4,692.2L548.7,630L524.5,635.3L555.6,580.2L542.9,585.5L565.9,532.2L589,585.5L576.3,580.2L607.4,635.3L583.2,630L623.5,692.2L614.3,710L546.5,710L538.6,692.9L573.2,633L552.4,638.1L579.1,585L568.2,590.2L588,538.8L607.7,590.2L596.9,585L623.5,638.1L602.8,633L637.4,692.9L629.5,710L559.9,710L550.6,690.5L591.1,622.3L566.8,628.1L598,567.7L585.3,573.5L608.4,515L631.6,573.5L618.9,567.7L650.1,628.1L625.8,622.3L666.3,690.5L657,710L563.3,710L549.7,686.1L609.4,602.6L573.6,609.8L619.7,535.8L600.9,543L635.1,471.4L669.2,543L650.4,535.8L696.5,609.8L660.7,602.6L720.4,686.1L706.8,710L621.1,710L614.2,696.4L644.4,648.8L626.3,652.9L649.6,610.8L640.1,614.8L657.3,574L674.5,614.8L665.1,610.8L688.3,652.9L670.2,648.8L700.4,696.4L693.5,710L652,710L644.3,695.2L677.8,643.3L657.7,647.8L683.6,601.8L673,606.3L692.2,561.8L711.3,606.3L700.8,601.8L726.7,647.8L706.6,643.3L740.1,695.2L732.4,710L664.3,710L652.7,688.9L703.3,615L673,621.3L712,555.9L696.1,562.2L725,498.9L753.9,562.2L738,555.9L777.1,621.3L746.7,615L797.3,688.9L785.7,710L710.5,710L703.1,694.6L735.5,640.9L716.1,645.5L741.1,597.9L730.9,602.5L749.4,556.5L767.9,602.5L757.7,597.9L782.7,645.5L763.3,640.9L795.7,694.6L788.3,710L733,710L725.4,694.9L758.8,641.9L738.7,646.5L764.5,599.6L754,604.1L773.1,558.8L792.1,604.1L781.6,599.6L807.4,646.5L787.4,641.9L820.7,694.9L813.1,710L757.9,710L750.7,695.2L782.1,643.3L763.2,647.7L787.5,601.8L777.6,606.2L795.5,561.7L813.5,606.2L803.6,601.8L827.8,647.7L809,643.3L840.4,695.2L833.2,710L796.5,710L790,695.7L818.5,645.8L801.4,650.1L823.4,605.9L814.4,610.2L830.7,567.4L847,610.2L838,605.9L860,650.1L842.9,645.8L871.4,695.7L864.9,710L813.9,710L806.2,695L839.9,642.7L819.7,647.2L845.7,600.9L835.1,605.3L854.3,560.5L873.6,605.3L863,600.9L889,647.2L868.8,642.7L902.5,695L894.8,710L849.8,710L843.1,696.8L872.4,650.6L854.8,654.5L877.4,613.6L868.2,617.6L885,577.9L901.7,617.6L892.5,613.6L915.1,654.5L897.5,650.6L926.8,696.8L920.1,710L869.3,710L862.6,697.9L892.1,655.8L874.4,659.4L897.2,622L887.9,625.6L904.8,589.5L921.7,625.6L912.4,622L935.2,659.4L917.5,655.8L947.1,697.9L940.3,710L882.8,710L874.2,692.6L911.9,631.8L889.3,637L918.4,583.1L906.5,588.3L928.1,536.2L949.6,588.3L937.8,583.1L966.9,637L944.2,631.8L981.9,692.6L973.3,710L927.4,710L920.7,695.2L950.1,643.4L932.5,647.9L955.2,602L945.9,606.4L962.7,562.1L979.5,606.4L970.3,602L993,647.9L975.3,643.4L1004.7,695.2L998,710L938,710L927.7,688.1L973,611.3L945.8,617.9L980.8,549.9L966.6,556.5L992.5,490.6L1018.4,556.5L1004.2,549.9L1039.2,617.9L1011.9,611.3L1057.3,688.1L1046.9,710L968.1,710L959.6,691.8L997,628.3L974.6,633.8L1003.4,577.5L991.6,582.9L1013,528.5L1034.4,582.9L1022.6,577.5L1051.5,633.8L1029,628.3L1066.4,691.8L1057.9,710L983.2,710L971.9,688.7L1021.5,614.2L991.7,620.5L1030,554.5L1014.4,560.9L1042.8,497L1071.2,560.9L1055.6,554.5L1093.9,620.5L1064.1,614.2L1113.8,688.7L1102.4,710L1006.5,710L996,690.4L1042.3,621.6L1014.5,627.5L1050.2,566.6L1035.7,572.5L1062.1,513.5L1088.6,572.5L1074,566.6L1109.8,627.5L1082,621.6L1128.3,690.4L1117.7,710L1055.4,710L1049.2,697.6L1076,654L1059.9,657.7L1080.6,619.1L1072.2,622.9L1087.5,585.5L1102.8,622.9L1094.4,619.1L1115,657.7L1099,654L1125.7,697.6L1119.6,710L1050.4,710L1039.5,686L1087.1,602L1058.6,609.2L1095.2,534.8L1080.3,542L1107.5,470L1134.6,542L1119.7,534.8L1156.4,609.2L1127.8,602L1175.4,686L1164.5,710L1073,710L1060.3,687L1115.8,606.6L1082.5,613.5L1125.3,542.3L1107.8,549.2L1139.6,480.3L1171.3,549.2L1153.8,542.3L1196.6,613.5L1163.3,606.6L1218.8,687L1206.1,710L1129.2,710L1120.8,693.1L1157.5,633.9L1135.5,639L1163.7,586.6L1152.2,591.6L1173.2,540.9L1194.1,591.6L1182.6,586.6L1210.9,639L1188.9,633.9L1225.5,693.1L1217.2,710L1172.6,710L1166.7,697.1L1192.3,651.8L1177,655.7L1196.7,615.6L1188.7,619.5L1203.3,580.6L1217.9,619.5L1209.9,615.6L1229.6,655.7L1214.3,651.8L1239.8,697.1L1234,710L1184.5,710L1175.6,692.2L1214.5,629.9L1191.1,635.2L1221.2,580L1209,585.4L1231.2,532L1253.5,585.4L1241.2,580L1271.3,635.2L1247.9,629.9L1286.9,692.2L1278,710L1215.4,710L1206,690L1246.9,620.1L1222.4,626.1L1253.9,564.2L1241.1,570.2L1264.4,510.3L1287.8,570.2L1274.9,564.2L1306.5,626.1L1281.9,620.1L1322.8,690L1313.5,710L1241.1,710L1231.2,690.2L1274.5,620.7L1248.5,626.7L1281.9,565.2L1268.3,571.1L1293,511.6L1317.8,571.1L1304.2,565.2L1337.6,626.7L1311.6,620.7L1354.9,690.2L1345,710L1250.2,710L1237.4,686.1L1293.1,602.6L1259.7,609.8L1302.7,535.8L1285.2,543L1317,471.4L1348.8,543L1331.3,535.8L1374.3,609.8L1340.9,602.6L1396.5,686.1L1383.8,710L1307.6,710L1300.7,697.4L1330.7,653.2L1312.7,657L1335.8,617.9L1326.4,621.7L1343.5,583.8L1360.7,621.7L1351.3,617.9L1374.4,657L1356.4,653.2L1386.4,697.4L1379.5,710L1338.2,710L1330.5,693L1364,633.6L1343.9,638.7L1369.7,586.1L1359.2,591.2L1378.3,540.3L1397.4,591.2L1386.9,586.1L1412.7,638.7L1392.6,633.6L1426.1,693L1418.4,710L1350.8,710L1339.3,688.4L1389.5,612.7L1359.4,619.2L1398.1,552.1L1382.3,558.6L1411,493.7L1439.7,558.6L1423.9,552.1L1462.6,619.2L1432.5,612.7L1482.7,688.4L1471.2,710L1386.7,710L1377.2,693.1L1419.1,634.1L1393.9,639.2L1426.3,586.9L1413.1,592L1437.1,541.4L1461,592L1447.9,586.9L1480.2,639.2L1455,634.1L1497,693.1L1487.4,710L1430.2,710L1423.8,696.1L1451.9,647.5L1435,651.7L1456.7,608.7L1447.9,612.8L1463.9,571.2L1480,612.8L1471.1,608.7L1492.8,651.7L1475.9,647.5L1504,696.1L1497.6,710L1435.5,710L1426.2,691.1L1467.1,624.8L1442.6,630.5L1474.2,571.8L1461.3,577.5L1484.7,520.7L1508.1,577.5L1495.2,571.8L1526.9,630.5L1502.3,624.8L1543.2,691.1L1533.9,710L1485.1,710L1479,696.4L1506,649L1489.8,653L1510.6,611L1502.1,615.1L1517.5,574.4L1532.9,615.1L1524.4,611L1545.2,653L1529.1,649L1556,696.4L1549.9,710L1482.5,710L1471.6,688.3L1518.9,612.5L1490.6,619L1527.1,551.8L1512.2,558.3L1539.2,493.2L1566.2,558.3L1551.4,551.8L1587.9,619L1559.5,612.5L1606.8,688.3L1596,710L1502.6,710L1490.1,686.9L1545,605.9L1512.1,612.9L1554.4,541.2L1537.1,548.1L1568.5,478.7L1599.9,548.1L1582.6,541.2L1624.9,612.9L1592,605.9L1646.9,686.9L1634.4,710L1550.9,710L1543.3,693.8L1576.5,637.2L1556.6,642.1L1582.2,591.9L1571.8,596.8L1590.7,548.2L1609.7,596.8L1599.3,591.9L1624.8,642.1L1604.9,637.2L1638.1,693.8L1630.5,710L1579.5,710L1573.2,697.2L1601,652.4L1584.3,656.2L1605.8,616.5L1597,620.4L1612.9,581.9L1628.9,620.4L1620.1,616.5L1641.6,656.2L1624.9,652.4L1652.7,697.2L1646.4,710L1600,900Z\" fill=\"#14342d\"/><rect y=\"709\" width=\"1600\" height=\"191\" fill=\"#14342d\"/><rect y=\"590\" width=\"1600\" height=\"120\" fill=\"url(#oSis)\"/><path d=\"M0,900L-100.8,800L-114,772.9L-56.4,678.2L-91,686.3L-46.5,602.4L-64.6,610.5L-31.7,529.3L1.2,610.5L-16.9,602.4L27.6,686.3L-7,678.2L50.6,772.9L37.5,800L-35.7,800L-44.5,784.3L-5.8,729.6L-29.1,734.3L0.8,685.7L-11.4,690.4L10.7,643.5L32.8,690.4L20.7,685.7L50.5,734.3L27.3,729.6L66,784.3L57.2,800L-25.4,800L-38.1,775.9L17.7,691.5L-15.8,698.7L27.3,624L9.7,631.2L41.7,558.9L73.6,631.2L56,624L99.1,698.7L65.6,691.5L121.5,775.9L108.7,800L-4.7,800L-18.5,774.3L41.7,684.4L5.6,692.1L52.1,612.5L33.1,620.2L67.6,543.2L102,620.2L83,612.5L129.5,692.1L93.4,684.4L153.6,774.3L139.8,800L39.1,800L25.4,775.4L85.4,689.3L49.4,696.7L95.7,620.4L76.9,627.8L111.2,554L145.5,627.8L126.6,620.4L172.9,696.7L136.9,689.3L196.9,775.4L183.2,800L88.7,800L77.2,775.8L127.3,691L97.3,698.3L135.9,623.2L120.2,630.5L148.8,557.8L177.5,630.5L161.7,623.2L200.4,698.3L170.3,691L220.4,775.8L209,800L127.3,800L116.7,776.5L163.3,694.3L135.3,701.4L171.3,628.6L156.6,635.6L183.2,565.2L209.8,635.6L195.2,628.6L231.1,701.4L203.2,694.3L249.8,776.5L239.1,800L182.9,800L174.3,782.7L211.8,721.9L189.3,727.1L218.2,673.4L206.5,678.6L227.9,626.5L249.3,678.6L237.5,673.4L266.4,727.1L243.9,721.9L281.4,782.7L272.9,800L169.4,800L153.1,770.4L224.5,667L181.7,675.8L236.8,584.2L214.3,593.1L255.2,504.4L296,593.1L273.5,584.2L328.6,675.8L285.8,667L357.2,770.4L340.9,800L200.9,800L185.2,771.7L253.9,672.8L212.7,681.3L265.7,593.7L244.1,602.2L283.4,517.4L322.7,602.2L301.1,593.7L354.1,681.3L312.8,672.8L381.6,771.7L365.9,800L257.9,800L245.6,775L299.2,687.4L267.1,694.9L308.4,617.4L291.6,624.9L322.2,549.8L352.8,624.9L336,617.4L377.3,694.9L345.2,687.4L398.7,775L386.5,800L290.9,800L278.8,778.2L332,701.7L300.1,708.3L341.1,640.6L324.4,647.1L354.8,581.6L385.2,647.1L368.4,640.6L409.5,708.3L377.6,701.7L430.7,778.2L418.6,800L332.6,800L320.5,775.3L373.3,688.7L341.6,696.1L382.3,619.4L365.7,626.9L395.9,552.6L426,626.9L409.4,619.4L450.1,696.1L418.5,688.7L471.2,775.3L459.2,800L371.2,800L360.9,779.2L406,706.2L378.9,712.5L413.8,647.9L399.6,654.1L425.4,591.6L451.2,654.1L437,647.9L471.8,712.5L444.7,706.2L489.8,779.2L479.5,800L418.8,800L410.9,782.3L445.6,720.4L424.8,725.7L451.5,670.9L440.6,676.2L460.4,623.2L480.3,676.2L469.4,670.9L496.1,725.7L475.3,720.4L510,782.3L502.1,800L447.8,800L436.7,778L485.3,701.1L456.2,707.7L493.6,639.6L478.4,646.1L506.1,580.2L533.9,646.1L518.6,639.6L556.1,707.7L527,701.1L575.5,778L564.4,800L464.2,800L449.1,772.7L515.4,677.2L475.6,685.4L526.7,600.8L505.9,609L543.7,527.2L581.6,609L560.8,600.8L611.9,685.4L572.1,677.2L638.4,772.7L623.3,800L535.2,800L525.6,779L567.6,705.5L542.4,711.8L574.8,646.7L561.6,653L585.6,589.9L609.6,653L596.4,646.7L628.7,711.8L603.6,705.5L645.5,779L635.9,800L558.3,800L547,779.5L596.3,707.8L566.7,714L604.8,650.5L589.3,656.6L617.5,595.2L645.7,656.6L630.2,650.5L668.2,714L638.6,707.8L688,779.5L676.7,800L593.4,800L582.2,775.1L631.4,688.1L601.9,695.6L639.9,618.5L624.4,626L652.6,551.4L680.7,626L665.2,618.5L703.3,695.6L673.7,688.1L723,775.1L711.7,800L605.5,800L591.5,771.2L653,670.3L616.1,678.9L663.6,589.5L644.2,598.2L679.4,511.7L714.6,598.2L695.3,589.5L742.8,678.9L705.8,670.3L767.4,771.2L753.3,800L673,800L664.2,783.8L702.7,727.1L679.6,732L709.4,681.7L697.2,686.6L719.3,638L741.3,686.6L729.2,681.7L759,732L735.8,727.1L774.4,783.8L765.6,800L691.6,800L678,775.2L737.5,688.4L701.8,695.9L747.7,619L729,626.5L763,552.1L797,626.5L778.3,619L824.1,695.9L788.5,688.4L847.9,775.2L834.3,800L743.3,800L734.9,784L771.7,728L749.6,732.8L778.1,683.2L766.5,688L787.5,640L808.6,688L797,683.2L825.4,732.8L803.3,728L840.2,784L831.8,800L786.2,800L778.4,783.4L812.3,725.1L792,730.1L818.1,678.5L807.4,683.5L826.8,633.6L846.1,683.5L835.5,678.5L861.6,730.1L841.3,725.1L875.1,783.4L867.4,800L814.3,800L803.6,780.7L850.3,713.1L822.3,718.9L858.3,659L843.6,664.8L870.3,606.8L896.9,664.8L882.2,659L918.2,718.9L890.2,713.1L936.9,780.7L926.2,800L840,800L826.3,774.7L886.1,686.2L850.3,693.8L896.4,615.4L877.6,623L911.7,547.1L945.9,623L927.1,615.4L973.2,693.8L937.4,686.2L997.2,774.7L983.5,800L864.7,800L850.2,772.5L913.5,676.3L875.5,684.5L924.3,599.3L904.4,607.5L940.6,525L976.8,607.5L956.9,599.3L1005.7,684.5L967.7,676.3L1031,772.5L1016.6,800L915.3,800L904.8,780.1L950.6,710.6L923.1,716.6L958.4,655L944,661L970.2,601.4L996.3,661L981.9,655L1017.2,716.6L989.8,710.6L1035.5,780.1L1025.1,800L959,800L948.5,778.2L994.4,701.7L966.8,708.2L1002.3,640.5L987.8,647.1L1014.1,581.5L1040.3,647.1L1025.9,640.5L1061.3,708.2L1033.8,701.7L1079.7,778.2L1069.2,800L998.2,800L986.6,777.8L1037.5,700.1L1007,706.8L1046.2,637.9L1030.2,644.6L1059.3,578L1088.4,644.6L1072.4,637.9L1111.6,706.8L1081.1,700.1L1132,777.8L1120.3,800L1048.5,800L1039.3,781.4L1079.6,716.5L1055.4,722L1086.5,664.5L1073.8,670.1L1096.8,614.4L1119.8,670.1L1107.2,664.5L1138.2,722L1114.1,716.5L1154.3,781.4L1145.1,800L1066.7,800L1055.5,778.9L1104.3,705.3L1075.1,711.6L1112.7,646.3L1097.3,652.6L1125.2,589.5L1153.1,652.6L1137.8,646.3L1175.4,711.6L1146.1,705.3L1194.9,778.9L1183.7,800L1103.4,800L1093.6,780.1L1136.8,710.4L1110.9,716.3L1144.2,654.6L1130.6,660.6L1155.3,600.8L1180,660.6L1166.5,654.6L1199.8,716.3L1173.9,710.4L1217.1,780.1L1207.2,800L1142.4,800L1132,781L1177.3,714.7L1150.1,720.3L1185.1,661.6L1170.9,667.2L1196.8,610.3L1222.7,667.2L1208.4,661.6L1243.4,720.3L1216.2,714.7L1261.5,781L1251.2,800L1138.2,800L1122.2,772.1L1192,674.6L1150.1,682.9L1203.9,596.5L1182,604.9L1221.8,521.3L1261.7,604.9L1239.8,596.5L1293.5,682.9L1251.7,674.6L1321.4,772.1L1305.5,800L1191.6,800L1179.3,777.2L1232.9,697.3L1200.7,704.1L1242,633.4L1225.2,640.2L1255.8,571.8L1286.4,640.2L1269.6,633.4L1310.9,704.1L1278.7,697.3L1332.3,777.2L1320,800L1248.6,800L1238.9,781.2L1281.3,715.5L1255.9,721.1L1288.6,662.9L1275.3,668.5L1299.5,612.2L1323.8,668.5L1310.4,662.9L1343.2,721.1L1317.7,715.5L1360.1,781.2L1350.4,800L1274.5,800L1261.6,773.9L1318.1,682.7L1284.2,690.5L1327.8,609.7L1310.1,617.5L1342.4,539.3L1374.7,617.5L1356.9,609.7L1400.5,690.5L1366.6,682.7L1423.1,773.9L1410.2,800L1324.3,800L1314.7,779.5L1356.7,707.6L1331.5,713.8L1363.8,650.1L1350.7,656.3L1374.6,594.7L1398.6,656.3L1385.4,650.1L1417.7,713.8L1392.6,707.6L1434.5,779.5L1424.9,800L1365.2,800L1357.5,783.8L1391.4,727L1371,731.9L1397.2,681.6L1386.5,686.5L1405.9,637.8L1425.3,686.5L1414.6,681.6L1440.7,731.9L1420.4,727L1454.3,783.8L1446.6,800L1368.5,800L1354.2,770.6L1416.7,667.8L1379.2,676.6L1427.4,585.6L1407.8,594.4L1443.4,506.3L1479.1,594.4L1459.5,585.6L1507.7,676.6L1470.2,667.8L1532.6,770.6L1518.4,800L1419.8,800L1408.6,780.3L1457.7,711.6L1428.2,717.5L1466.2,656.5L1450.7,662.4L1478.8,603.5L1506.9,662.4L1491.4,656.5L1529.3,717.5L1499.9,711.6L1549,780.3L1537.8,800L1436.5,800L1420.2,771.1L1491.4,669.8L1448.7,678.5L1503.6,588.8L1481.2,597.5L1521.9,510.7L1562.6,597.5L1540.2,588.8L1595.2,678.5L1552.5,669.8L1623.7,771.1L1607.4,800L1496.5,800L1484,773.8L1538.7,682.1L1505.9,689.9L1548,608.7L1530.9,616.6L1562.1,537.9L1593.3,616.6L1576.1,608.7L1618.2,689.9L1585.5,682.1L1640.1,773.8L1627.6,800L1528.3,800L1516,775.6L1569.5,690.3L1537.4,697.6L1578.7,622L1561.9,629.3L1592.5,556.2L1623,629.3L1606.2,622L1647.5,697.6L1615.4,690.3L1668.9,775.6L1656.7,800L1582.4,800L1574.3,784.3L1609.4,729.3L1588.4,734L1615.4,685.3L1604.4,690L1624.5,642.8L1644.5,690L1633.5,685.3L1660.6,734L1639.5,729.3L1674.6,784.3L1666.6,800L1600,900Z\" fill=\"#0b221d\"/><rect y=\"799\" width=\"1600\" height=\"101\" fill=\"#0b221d\"/><rect y=\"680\" width=\"1600\" height=\"120\" fill=\"url(#oSis)\"/><path d=\"M0,900L-59.7,900L-70.6,879L-22.8,805.6L-51.5,811.9L-14.7,746.9L-29.7,753.1L-2.4,690.2L24.9,753.1L9.9,746.9L46.8,811.9L18.1,805.6L65.9,879L55,900L-42.2,900L-57.4,870.6L9,767.6L-30.8,776.5L20.4,685.3L-0.5,694.1L37.5,605.8L75.5,694.1L54.6,685.3L105.9,776.5L66,767.6L132.4,870.6L117.3,900L18.5,900L6.6,874.6L58.4,785.6L27.3,793.2L67.2,714.4L51,722.1L80.5,645.8L110.1,722.1L93.8,714.4L133.7,793.2L102.7,785.6L154.4,874.6L142.6,900L36.4,900L20,865.1L91.6,742.9L48.6,753.4L103.8,645.1L81.3,655.6L122.2,550.9L163.1,655.6L140.6,645.1L195.8,753.4L152.9,742.9L224.4,865.1L208,900L56.5,900L37.9,865.6L119,745.1L70.4,755.4L133,648.7L107.5,659L153.8,555.7L200.2,659L174.7,648.7L237.2,755.4L188.6,745.1L269.7,865.6L251.2,900L146.1,900L136.3,878.9L179.4,804.8L153.5,811.2L186.8,745.6L173.2,752L197.9,688.5L222.6,752L209,745.6L242.3,811.2L216.4,804.8L259.6,878.9L249.7,900L176.1,900L162.4,875.1L222.4,788.1L186.4,795.6L232.7,718.6L213.8,726L248.1,651.4L282.4,726L263.6,718.6L309.9,795.6L273.9,788.1L333.9,875.1L320.2,900L246,900L234.4,879L285.2,805.5L254.7,811.8L293.9,746.6L277.9,752.9L307,689.9L336.1,752.9L320.1,746.6L359.3,811.8L328.8,805.5L379.6,879L368,900L279.6,900L263.5,869.3L333.7,761.8L291.6,771L345.7,675.9L323.7,685.1L363.7,592.9L403.8,685.1L381.8,675.9L435.9,771L393.8,761.8L463.9,869.3L447.9,900L333.5,900L318.5,870.7L384.1,768.1L344.7,776.9L395.3,686L374.7,694.8L412.1,606.8L449.6,694.8L429,686L479.6,776.9L440.2,768.1L505.8,870.7L490.8,900L400.2,900L391.1,880L431,810L407,816L437.8,753.9L425.3,759.9L448.1,699.9L470.9,759.9L458.3,753.9L489.1,816L465.2,810L505.1,880L496,900L422.6,900L411.7,876.7L459.5,795L430.8,802L467.7,729.6L452.7,736.6L480,666.6L507.3,736.6L492.3,729.6L529.2,802L500.5,795L548.3,876.7L537.4,900L476.8,900L465.2,878.1L515.7,801.5L485.4,808.1L524.3,740.2L508.5,746.8L537.3,681.1L566.1,746.8L550.2,740.2L589.1,808.1L558.9,801.5L609.3,878.1L597.8,900L525.3,900L513.5,876.4L565.1,794L534.2,801.1L574,728.1L557.8,735.1L587.2,664.5L616.7,735.1L600.5,728.1L640.3,801.1L609.4,794L661,876.4L649.2,900L545.3,900L528.5,868.4L601.8,757.9L557.9,767.4L614.4,669.6L591.4,679L633.3,584.3L675.2,679L652.1,669.6L708.7,767.4L664.7,757.9L738,868.4L721.3,900L592.7,900L576.8,869L646.5,760.3L604.7,769.6L658.4,673.4L636.5,682.7L676.3,589.6L716.2,682.7L694.3,673.4L748,769.6L706.2,760.3L775.9,869L760,900L614.9,900L597,868.7L675.6,759.3L628.4,768.7L689.1,671.7L664.4,681.1L709.4,587.3L754.3,681.1L729.6,671.7L790.3,768.7L743.1,759.3L821.8,868.7L803.8,900L683.7,900L668.9,871.4L733.6,771.3L694.8,779.9L744.7,691.2L724.3,699.8L761.3,614L798.2,699.8L777.9,691.2L827.8,779.9L789,771.3L853.7,871.4L838.9,900L720.6,900L704.9,872.1L773.7,774.6L732.4,783L785.5,696.6L763.9,705L803.2,621.4L842.6,705L820.9,696.6L874,783L832.7,774.6L901.6,872.1L885.8,900L758.2,900L743.2,868.2L808.7,756.9L769.4,766.4L819.9,667.9L799.3,677.4L836.7,582L874.1,677.4L853.5,667.9L904,766.4L864.8,756.9L930.2,868.2L915.3,900L827.6,900L814.5,875.3L871.8,788.8L837.4,796.2L881.7,719.6L863.7,727.1L896.4,652.9L929.2,727.1L911.2,719.6L955.4,796.2L921,788.8L978.3,875.3L965.2,900L824,900L803.5,864L892.9,737.8L839.3,748.6L908.2,636.9L880.1,647.7L931.1,539.6L982.2,647.7L954.1,636.9L1023,748.6L969.4,737.8L1058.7,864L1038.3,900L930.2,900L919,875.3L968.2,788.7L938.7,796.1L976.7,719.4L961.2,726.8L989.3,652.6L1017.4,726.8L1002,719.4L1039.9,796.1L1010.4,788.7L1059.6,875.3L1048.4,900L948,900L930.8,867.8L1006.3,755L961,764.6L1019.3,664.7L995.5,674.4L1038.7,577.7L1081.9,674.4L1058.1,664.7L1116.4,764.6L1071.1,755L1146.6,867.8L1129.3,900L1000.5,900L982.3,862.5L1062,731.3L1014.2,742.5L1075.6,626.3L1050.6,637.5L1096.1,525.1L1141.7,637.5L1116.6,626.3L1178.1,742.5L1130.3,731.3L1210,862.5L1191.8,900L1066.9,900L1050.4,863.9L1122.8,737.6L1079.3,748.4L1135.3,636.5L1112.5,647.3L1153.9,539L1195.3,647.3L1172.5,636.5L1228.4,748.4L1184.9,737.6L1257.4,863.9L1240.9,900L1131.4,900L1118.4,876.9L1175.2,796.2L1141.1,803.2L1185,731.7L1167.1,738.6L1199.6,669.4L1232.1,738.6L1214.2,731.7L1258.1,803.2L1224,796.2L1280.8,876.9L1267.8,900L1196.7,900L1185.6,876.4L1234.1,793.6L1205,800.7L1242.4,727.4L1227.2,734.5L1254.9,663.5L1282.6,734.5L1267.3,727.4L1304.7,800.7L1275.6,793.6L1324.1,876.4L1313,900L1250.9,900L1239.3,876.5L1290.4,794.5L1259.7,801.5L1299.1,728.8L1283.1,735.8L1312.2,665.5L1341.4,735.8L1325.4,728.8L1364.8,801.5L1334.1,794.5L1385.2,876.5L1373.5,900L1282.2,900L1267.2,873.2L1332.6,779.3L1293.4,787.3L1343.8,704.1L1323.3,712.2L1360.6,631.7L1398,712.2L1377.4,704.1L1427.9,787.3L1388.7,779.3L1454,873.2L1439.1,900L1308.3,900L1287.4,862.3L1378.9,730.5L1324,741.8L1394.6,625L1365.9,636.3L1418.2,523.3L1470.5,636.3L1441.7,625L1512.4,741.8L1457.4,730.5L1549,862.3L1528.1,900L1387.5,900L1372.8,871.5L1437.2,771.8L1398.6,780.3L1448.2,692L1428,700.5L1464.7,615L1501.5,700.5L1481.3,692L1530.9,780.3L1492.3,771.8L1556.6,871.5L1541.9,900L1434.8,900L1423.1,879.5L1474.2,807.9L1443.6,814L1483,750.5L1466.9,756.7L1496.1,695.2L1525.3,756.7L1509.3,750.5L1548.7,814L1518,807.9L1569.1,879.5L1557.4,900L1430.5,900L1410.7,864.1L1497,738.3L1445.2,749.1L1511.8,637.7L1484.7,648.5L1534,540.7L1583.3,648.5L1556.2,637.7L1622.8,749.1L1571,738.3L1657.3,864.1L1637.6,900L1493,900L1477.1,869.5L1546.6,762.6L1504.9,771.7L1558.5,677.1L1536.7,686.2L1576.4,594.6L1616.1,686.2L1594.3,677.1L1647.9,771.7L1606.2,762.6L1675.7,869.5L1659.8,900L1562.5,900L1553,879.4L1594.7,807.3L1569.7,813.5L1601.8,749.7L1588.7,755.9L1612.5,694.1L1636.3,755.9L1623.2,749.7L1655.4,813.5L1630.4,807.3L1672,879.4L1662.5,900L1600,900Z\" fill=\"#04110e\"/><rect y=\"899\" width=\"1600\" height=\"1\" fill=\"#04110e\"/></svg>\n<svg class=\"manzara\" data-manzara=\"dag\" viewBox=\"0 0 1600 900\" preserveAspectRatio=\"xMidYMax slice\" xmlns=\"http://www.w3.org/2000/svg\" aria-hidden=\"true\" focusable=\"false\"><defs><linearGradient id=\"dGok\" x1=\"0\" y1=\"0\" x2=\"0\" y2=\"1\"><stop offset=\"0\" stop-color=\"#14183f\"/><stop offset=\".4\" stop-color=\"#3f3678\"/><stop offset=\".7\" stop-color=\"#b0718e\"/><stop offset=\"1\" stop-color=\"#f2b38a\"/></linearGradient><radialGradient id=\"dGunes\" cx=\".5\" cy=\".5\" r=\".5\"><stop offset=\"0\" stop-color=\"#ffd9a8\" stop-opacity=\".8\"/><stop offset=\"1\" stop-color=\"#ffd9a8\" stop-opacity=\"0\"/></radialGradient><linearGradient id=\"dPus\" x1=\"0\" y1=\"0\" x2=\"0\" y2=\"1\"><stop offset=\"0\" stop-color=\"#f2b38a\" stop-opacity=\"0\"/><stop offset=\".6\" stop-color=\"#f2b38a\" stop-opacity=\".2\"/><stop offset=\"1\" stop-color=\"#f2b38a\" stop-opacity=\"0\"/></linearGradient><linearGradient id=\"dK0\" gradientUnits=\"userSpaceOnUse\" x1=\"0\" y1=\"269.6\" x2=\"0\" y2=\"379.6\"><stop offset=\"0\" stop-color=\"#f6eefc\" stop-opacity=\"0.9\"/><stop offset=\".45\" stop-color=\"#8f78ad\"/><stop offset=\"1\" stop-color=\"#8f78ad\"/></linearGradient><linearGradient id=\"dK1\" gradientUnits=\"userSpaceOnUse\" x1=\"0\" y1=\"448\" x2=\"0\" y2=\"558\"><stop offset=\"0\" stop-color=\"#f6eefc\" stop-opacity=\"0\"/><stop offset=\".45\" stop-color=\"#6a5891\"/><stop offset=\"1\" stop-color=\"#6a5891\"/></linearGradient><linearGradient id=\"dK2\" gradientUnits=\"userSpaceOnUse\" x1=\"0\" y1=\"554.8\" x2=\"0\" y2=\"664.8\"><stop offset=\"0\" stop-color=\"#f6eefc\" stop-opacity=\"0\"/><stop offset=\".45\" stop-color=\"#463c70\"/><stop offset=\"1\" stop-color=\"#463c70\"/></linearGradient><linearGradient id=\"dK3\" gradientUnits=\"userSpaceOnUse\" x1=\"0\" y1=\"691.6\" x2=\"0\" y2=\"801.6\"><stop offset=\"0\" stop-color=\"#f6eefc\" stop-opacity=\"0\"/><stop offset=\".45\" stop-color=\"#2a2550\"/><stop offset=\"1\" stop-color=\"#2a2550\"/></linearGradient><linearGradient id=\"dK4\" gradientUnits=\"userSpaceOnUse\" x1=\"0\" y1=\"870.2\" x2=\"0\" y2=\"980.2\"><stop offset=\"0\" stop-color=\"#f6eefc\" stop-opacity=\"0\"/><stop offset=\".45\" stop-color=\"#141331\"/><stop offset=\"1\" stop-color=\"#141331\"/></linearGradient></defs><rect width=\"1600\" height=\"900\" fill=\"url(#dGok)\"/><circle cx=\"1473.3\" cy=\"111.2\" r=\"1\" fill=\"#fff\" opacity=\"0.6\"/><circle cx=\"739.2\" cy=\"84.3\" r=\"1.6\" fill=\"#fff\" opacity=\"0.3\"/><circle cx=\"902.7\" cy=\"126.1\" r=\"1.2\" fill=\"#fff\" opacity=\"0.4\"/><circle cx=\"1240.8\" cy=\"19.8\" r=\"0.8\" fill=\"#fff\" opacity=\"0.8\"/><circle cx=\"966\" cy=\"180.7\" r=\"1.2\" fill=\"#fff\" opacity=\"0.7\"/><circle cx=\"1110.4\" cy=\"73.6\" r=\"0.8\" fill=\"#fff\" opacity=\"0.4\"/><circle cx=\"1051.6\" cy=\"85\" r=\"0.6\" fill=\"#fff\" opacity=\"0.5\"/><circle cx=\"705.6\" cy=\"154.6\" r=\"1\" fill=\"#fff\" opacity=\"0.5\"/><circle cx=\"1284.9\" cy=\"79.2\" r=\"1\" fill=\"#fff\" opacity=\"0.4\"/><circle cx=\"1548.4\" cy=\"189.7\" r=\"1.6\" fill=\"#fff\" opacity=\"0.4\"/><circle cx=\"578.7\" cy=\"95\" r=\"1\" fill=\"#fff\" opacity=\"0.7\"/><circle cx=\"935.7\" cy=\"207\" r=\"1.6\" fill=\"#fff\" opacity=\"0.5\"/><circle cx=\"624.4\" cy=\"40.2\" r=\"1.6\" fill=\"#fff\" opacity=\"0.6\"/><circle cx=\"282.5\" cy=\"197.3\" r=\"1\" fill=\"#fff\" opacity=\"0.8\"/><circle cx=\"354\" cy=\"15\" r=\"0.8\" fill=\"#fff\" opacity=\"0.6\"/><circle cx=\"1546.3\" cy=\"169.3\" r=\"1.2\" fill=\"#fff\" opacity=\"0.3\"/><circle cx=\"874.9\" cy=\"204.9\" r=\"0.6\" fill=\"#fff\" opacity=\"0.5\"/><circle cx=\"437.8\" cy=\"27.4\" r=\"1\" fill=\"#fff\" opacity=\"0.3\"/><circle cx=\"1014.6\" cy=\"37.4\" r=\"1.2\" fill=\"#fff\" opacity=\"0.4\"/><circle cx=\"352.7\" cy=\"199\" r=\"1.6\" fill=\"#fff\" opacity=\"0.5\"/><circle cx=\"734.5\" cy=\"91.1\" r=\"1\" fill=\"#fff\" opacity=\"0.7\"/><circle cx=\"789.9\" cy=\"139.7\" r=\"0.6\" fill=\"#fff\" opacity=\"0.7\"/><circle cx=\"1464\" cy=\"106.8\" r=\"1\" fill=\"#fff\" opacity=\"0.8\"/><circle cx=\"1289.5\" cy=\"216.8\" r=\"1.2\" fill=\"#fff\" opacity=\"0.9\"/><circle cx=\"1024.4\" cy=\"136.2\" r=\"0.6\" fill=\"#fff\" opacity=\"0.8\"/><circle cx=\"674.6\" cy=\"109.3\" r=\"0.8\" fill=\"#fff\" opacity=\"0.4\"/><circle cx=\"259.6\" cy=\"165.1\" r=\"0.8\" fill=\"#fff\" opacity=\"0.5\"/><circle cx=\"622.9\" cy=\"137.6\" r=\"1\" fill=\"#fff\" opacity=\"0.9\"/><circle cx=\"94.7\" cy=\"80.2\" r=\"0.6\" fill=\"#fff\" opacity=\"0.4\"/><circle cx=\"248.8\" cy=\"239.1\" r=\"0.6\" fill=\"#fff\" opacity=\"0.7\"/><circle cx=\"27.5\" cy=\"125.1\" r=\"0.6\" fill=\"#fff\" opacity=\"0.5\"/><circle cx=\"316.2\" cy=\"93.4\" r=\"1.6\" fill=\"#fff\" opacity=\"0.4\"/><circle cx=\"1147.6\" cy=\"154.6\" r=\"0.8\" fill=\"#fff\" opacity=\"0.5\"/><circle cx=\"1431.2\" cy=\"104.6\" r=\"1\" fill=\"#fff\" opacity=\"0.7\"/><circle cx=\"1507.2\" cy=\"143.1\" r=\"1\" fill=\"#fff\" opacity=\"0.6\"/><circle cx=\"644.2\" cy=\"248.5\" r=\"1.6\" fill=\"#fff\" opacity=\"0.8\"/><circle cx=\"147.9\" cy=\"224.3\" r=\"1.2\" fill=\"#fff\" opacity=\"0.3\"/><circle cx=\"1516\" cy=\"208.4\" r=\"1.2\" fill=\"#fff\" opacity=\"0.9\"/><circle cx=\"1271.5\" cy=\"201.3\" r=\"0.6\" fill=\"#fff\" opacity=\"0.7\"/><circle cx=\"380.2\" cy=\"2.8\" r=\"1.2\" fill=\"#fff\" opacity=\"0.8\"/><circle cx=\"720\" cy=\"64.1\" r=\"1.2\" fill=\"#fff\" opacity=\"0.6\"/><circle cx=\"251.7\" cy=\"40.8\" r=\"1\" fill=\"#fff\" opacity=\"0.3\"/><circle cx=\"1453\" cy=\"210.6\" r=\"0.8\" fill=\"#fff\" opacity=\"0.7\"/><circle cx=\"1589\" cy=\"69.3\" r=\"1.6\" fill=\"#fff\" opacity=\"0.3\"/><circle cx=\"915\" cy=\"46.4\" r=\"0.8\" fill=\"#fff\" opacity=\"0.8\"/><circle cx=\"1353.9\" cy=\"213.7\" r=\"0.6\" fill=\"#fff\" opacity=\"0.5\"/><circle cx=\"983.8\" cy=\"137.3\" r=\"1.2\" fill=\"#fff\" opacity=\"0.7\"/><circle cx=\"132.6\" cy=\"194.6\" r=\"1.6\" fill=\"#fff\" opacity=\"0.8\"/><circle cx=\"485.8\" cy=\"205.2\" r=\"1.2\" fill=\"#fff\" opacity=\"0.4\"/><circle cx=\"1091.6\" cy=\"203.2\" r=\"1.2\" fill=\"#fff\" opacity=\"0.4\"/><circle cx=\"869.4\" cy=\"136.7\" r=\"0.8\" fill=\"#fff\" opacity=\"0.9\"/><circle cx=\"1542.3\" cy=\"82.2\" r=\"1.2\" fill=\"#fff\" opacity=\"0.3\"/><circle cx=\"489.1\" cy=\"121.5\" r=\"0.6\" fill=\"#fff\" opacity=\"0.5\"/><circle cx=\"1099.4\" cy=\"27.5\" r=\"1.2\" fill=\"#fff\" opacity=\"0.7\"/><circle cx=\"1194.6\" cy=\"203.9\" r=\"0.6\" fill=\"#fff\" opacity=\"0.7\"/><circle cx=\"19.8\" cy=\"98.1\" r=\"1.2\" fill=\"#fff\" opacity=\"0.4\"/><circle cx=\"902.6\" cy=\"119.1\" r=\"0.6\" fill=\"#fff\" opacity=\"0.8\"/><circle cx=\"1351.2\" cy=\"187\" r=\"1.6\" fill=\"#fff\" opacity=\"0.3\"/><circle cx=\"1004.4\" cy=\"243.7\" r=\"1\" fill=\"#fff\" opacity=\"0.9\"/><circle cx=\"1207.9\" cy=\"144.5\" r=\"0.6\" fill=\"#fff\" opacity=\"0.4\"/><circle cx=\"420\" cy=\"430\" r=\"220\" fill=\"url(#dGunes)\"/><circle cx=\"420\" cy=\"430\" r=\"58\" fill=\"#ffe2bd\" opacity=\".9\"/><path d=\"M0,900L0,421.1L12.5,413.5L25,400.1L37.5,397.5L50,385.6L62.5,390.3L75,384.8L87.5,380.1L100,382.3L112.5,386.5L125,383.2L137.5,378.5L150,375.1L162.5,371.6L175,366.8L187.5,376.3L200,378.6L212.5,371.4L225,369.6L237.5,379.4L250,380.6L262.5,378L275,378.7L287.5,389.1L300,390.5L312.5,387.8L325,383.2L337.5,387L350,384.2L362.5,381.2L375,372.8L387.5,357.9L400,354L412.5,358.4L425,369.9L437.5,374.7L450,374.9L462.5,369.4L475,372.8L487.5,370.9L500,362.2L512.5,365.6L525,366.5L537.5,355.9L550,353.6L562.5,347.6L575,344.9L587.5,350.6L600,346.9L612.5,344.6L625,353.6L637.5,358.3L650,356.4L662.5,350.4L675,338.9L687.5,333.9L700,335.3L712.5,333.6L725,327.8L737.5,324.2L750,315.8L762.5,305.9L775,286.1L787.5,285.2L800,274.8L812.5,272L825,271L837.5,279.1L850,281.1L862.5,282.1L875,285.4L887.5,279L900,269.6L912.5,281L925,291.4L937.5,291.2L950,301.7L962.5,297.6L975,293.2L987.5,296.4L1000,301.3L1012.5,298L1025,303.2L1037.5,307.3L1050,303.9L1062.5,303.2L1075,294.4L1087.5,294.5L1100,304.1L1112.5,305.2L1125,313.7L1137.5,319.4L1150,319.2L1162.5,329.8L1175,333.2L1187.5,328.9L1200,330.1L1212.5,325.1L1225,330.4L1237.5,336.7L1250,335.9L1262.5,335.2L1275,345L1287.5,350.7L1300,365.3L1312.5,363.8L1325,364.7L1337.5,360.7L1350,354.9L1362.5,361.4L1375,358.6L1387.5,357.6L1400,345.8L1412.5,339.9L1425,344.8L1437.5,344L1450,337.1L1462.5,330.4L1475,328.4L1487.5,336.1L1500,338.2L1512.5,338.1L1525,345.5L1537.5,353.3L1550,363.2L1562.5,375.7L1575,383.4L1587.5,389.6L1600,388.2L1600,900Z\" fill=\"url(#dK0)\"/><rect y=\"390\" width=\"1600\" height=\"200\" fill=\"url(#dPus)\"/><path d=\"M0,900L0,448L12.5,458.2L25,461.5L37.5,463.5L50,469.7L62.5,473.5L75,469.4L87.5,475.9L100,484L112.5,483.5L125,482.7L137.5,477.9L150,468.7L162.5,468.1L175,470.7L187.5,472.5L200,474.2L212.5,472.5L225,472.7L237.5,472L250,478.3L262.5,484.7L275,487.1L287.5,501.6L300,507.9L312.5,508.2L325,505.2L337.5,505.9L350,509.6L362.5,513.1L375,511.6L387.5,518.4L400,519.7L412.5,517.1L425,521.3L437.5,525.2L450,531.7L462.5,534.7L475,536.7L487.5,542.1L500,554L512.5,559.6L525,562.3L537.5,562.9L550,566.3L562.5,571.6L575,571.9L587.5,578.1L600,583.1L612.5,584.2L625,590.4L637.5,596.6L650,609.6L662.5,605.5L675,607.8L687.5,613.4L700,617L712.5,619.1L725,622.5L737.5,625.5L750,625.5L762.5,622.3L775,613.1L787.5,611.2L800,609.3L812.5,605.3L825,606.8L837.5,608.1L850,615.2L862.5,608L875,604.3L887.5,596.1L900,595.5L912.5,588.1L925,577.1L937.5,572.5L950,562.3L962.5,560.8L975,558.4L987.5,556.6L1000,551L1012.5,553L1025,550.2L1037.5,551.7L1050,551.8L1062.5,552.9L1075,556L1087.5,559.7L1100,563.4L1112.5,565L1125,563.5L1137.5,554.4L1150,551.1L1162.5,549.1L1175,555.1L1187.5,559.6L1200,563.3L1212.5,569.4L1225,568.4L1237.5,582.2L1250,588.2L1262.5,582.1L1275,582.2L1287.5,588.7L1300,587.6L1312.5,587.1L1325,590.2L1337.5,594.3L1350,599.5L1362.5,606.7L1375,610.8L1387.5,612.3L1400,618.7L1412.5,623.6L1425,620.5L1437.5,627.9L1450,629.2L1462.5,631.4L1475,632.8L1487.5,639.7L1500,638.8L1512.5,633.1L1525,632.9L1537.5,631.3L1550,625.2L1562.5,625.4L1575,619.6L1587.5,625.5L1600,623.9L1600,900Z\" fill=\"#6a5891\"/><rect y=\"480\" width=\"1600\" height=\"200\" fill=\"url(#dPus)\"/><path d=\"M0,900L0,596.1L12.5,595.3L25,590.4L37.5,590.7L50,591.2L62.5,586.4L75,584.3L87.5,583.6L100,587L112.5,581.5L125,578.2L137.5,570.8L150,568.7L162.5,564.4L175,560.1L187.5,554.8L200,554.8L212.5,561L225,562.3L237.5,564.4L250,563.2L262.5,566.5L275,570.1L287.5,577.2L300,581.8L312.5,578.2L325,577.3L337.5,577.7L350,579.7L362.5,577.3L375,575.1L387.5,572.2L400,573.5L412.5,570.3L425,567.9L437.5,568.6L450,567L462.5,570.5L475,572.6L487.5,570.3L500,572L512.5,565L525,562.8L537.5,564.3L550,562.3L562.5,559.1L575,560.2L587.5,561.6L600,568.6L612.5,568.1L625,567.9L637.5,572.4L650,577.7L662.5,577.5L675,573.7L687.5,571.9L700,570.5L712.5,568.9L725,567.4L737.5,568.3L750,570.6L762.5,578.7L775,581.1L787.5,581.6L800,587.8L812.5,586.6L825,585.7L837.5,589.7L850,592.5L862.5,592.1L875,595.3L887.5,600.3L900,606L912.5,608.1L925,610L937.5,609.3L950,610.8L962.5,613.3L975,610.5L987.5,605.6L1000,601.1L1012.5,601.6L1025,601L1037.5,597.6L1050,599.6L1062.5,596L1075,597.4L1087.5,598.2L1100,596.3L1112.5,591.7L1125,586.9L1137.5,587.3L1150,583.2L1162.5,581.7L1175,579.3L1187.5,575.3L1200,575.1L1212.5,576L1225,581.6L1237.5,579.8L1250,577.8L1262.5,581.9L1275,583.8L1287.5,592.1L1300,596.6L1312.5,600.2L1325,605.2L1337.5,602.1L1350,604.2L1362.5,605.5L1375,602.3L1387.5,603L1400,607L1412.5,612.2L1425,611.7L1437.5,612.3L1450,609.2L1462.5,613L1475,613.5L1487.5,612.7L1500,614.2L1512.5,614.5L1525,612.6L1537.5,615.9L1550,617.4L1562.5,623.2L1575,630.4L1587.5,635.3L1600,635.6L1600,900Z\" fill=\"#463c70\"/><rect y=\"580\" width=\"1600\" height=\"200\" fill=\"url(#dPus)\"/><path d=\"M0,900L0,693.4L12.5,692.6L25,691.6L37.5,691.9L50,694.2L62.5,697.7L75,699.8L87.5,702.2L100,704.4L112.5,705.8L125,707.3L137.5,711L150,714.1L162.5,715.7L175,718.1L187.5,719.2L200,716.8L212.5,718.4L225,721.4L237.5,721.8L250,724.6L262.5,728.6L275,730.3L287.5,734.7L300,738.6L312.5,739L325,741L337.5,739.3L350,736.8L362.5,740.5L375,742.1L387.5,743.8L400,743.2L412.5,742.4L425,741.8L437.5,744L450,742.8L462.5,742.5L475,745.1L487.5,748L500,753L512.5,750.6L525,749.7L537.5,750L550,752.8L562.5,752.4L575,753L587.5,750.7L600,747.8L612.5,747.5L625,748L637.5,748.1L650,748.2L662.5,744.5L675,744.2L687.5,742.9L700,743.7L712.5,743.5L725,741.6L737.5,739L750,739.4L762.5,739.6L775,741.6L787.5,742.9L800,746.3L812.5,748.9L825,753.7L837.5,755.6L850,756.8L862.5,757.7L875,761.3L887.5,759.3L900,760L912.5,761.6L925,764.5L937.5,763.2L950,763.7L962.5,768.6L975,775.3L987.5,778.3L1000,780.6L1012.5,779.7L1025,780.3L1037.5,782L1050,780.7L1062.5,783.8L1075,785.8L1087.5,788.5L1100,791L1112.5,795.2L1125,795.9L1137.5,799.4L1150,801.8L1162.5,802.8L1175,804.7L1187.5,803.4L1200,802.9L1212.5,804.9L1225,805.1L1237.5,802.4L1250,802.9L1262.5,801.6L1275,801.5L1287.5,799.4L1300,796.1L1312.5,795L1325,795L1337.5,796.6L1350,798.6L1362.5,798.9L1375,799.5L1387.5,803.7L1400,807.1L1412.5,804L1425,804.5L1437.5,805.7L1450,807.8L1462.5,807.1L1475,807.8L1487.5,804L1500,802.2L1512.5,803.4L1525,808L1537.5,809.6L1550,807.8L1562.5,804.6L1575,802.3L1587.5,801.7L1600,802.9L1600,900Z\" fill=\"#2a2550\"/><path d=\"M0,900L0,891L12.5,893.8L25,894.4L37.5,896.4L50,898.4L62.5,902.7L75,905.4L87.5,908L100,910.4L112.5,913L125,916.4L137.5,920.4L150,924.3L162.5,926.7L175,928.1L187.5,928.9L200,930L212.5,929.9L225,929.4L237.5,926.3L250,924.5L262.5,925.5L275,926.7L287.5,925.6L300,926.7L312.5,929.1L325,933.6L337.5,934.5L350,936.5L362.5,938.7L375,939.8L387.5,940.8L400,940.1L412.5,939.3L425,940.2L437.5,940.8L450,942.7L462.5,943.1L475,944.2L487.5,944.7L500,944.7L512.5,945.9L525,946.1L537.5,948.2L550,951.2L562.5,950.6L575,950.3L587.5,950.8L600,951.7L612.5,950.9L625,950.7L637.5,947.6L650,945.7L662.5,943.8L675,940.5L687.5,940.6L700,939.6L712.5,938L725,938.5L737.5,939.1L750,941.5L762.5,942.6L775,945.3L787.5,946.4L800,945.3L812.5,944.3L825,941.3L837.5,941.6L850,940.8L862.5,938.1L875,934.9L887.5,931.4L900,928.4L912.5,926.8L925,923.5L937.5,920.9L950,918.4L962.5,917.8L975,915.3L987.5,916.8L1000,916.4L1012.5,916.1L1025,916.6L1037.5,915.4L1050,914.4L1062.5,913.2L1075,912.6L1087.5,912.1L1100,911L1112.5,910.7L1125,910.3L1137.5,912.6L1150,913.6L1162.5,914.2L1175,914.2L1187.5,914.9L1200,916.7L1212.5,915.2L1225,915.2L1237.5,915.2L1250,913.4L1262.5,912.8L1275,910.4L1287.5,910.4L1300,911.8L1312.5,908.6L1325,905.9L1337.5,903.8L1350,902.9L1362.5,900.5L1375,896.8L1387.5,894.4L1400,891.6L1412.5,892L1425,891.2L1437.5,888.6L1450,887.3L1462.5,885.3L1475,882.7L1487.5,880.6L1500,879.2L1512.5,876.7L1525,876.4L1537.5,875.2L1550,873.3L1562.5,873.1L1575,873.1L1587.5,871.1L1600,870.2L1600,900Z\" fill=\"#141331\"/></svg>\n<svg class=\"manzara\" data-manzara=\"sehir\" viewBox=\"0 0 1600 900\" preserveAspectRatio=\"xMidYMax slice\" xmlns=\"http://www.w3.org/2000/svg\" aria-hidden=\"true\" focusable=\"false\"><defs><linearGradient id=\"sGok\" x1=\"0\" y1=\"0\" x2=\"0\" y2=\"1\"><stop offset=\"0\" stop-color=\"#05061a\"/><stop offset=\".55\" stop-color=\"#1b1648\"/><stop offset=\".85\" stop-color=\"#4b2766\"/><stop offset=\"1\" stop-color=\"#a24a6e\"/></linearGradient><radialGradient id=\"sIsik\" cx=\".5\" cy=\"1\" r=\".75\"><stop offset=\"0\" stop-color=\"#ff9a6a\" stop-opacity=\".45\"/><stop offset=\"1\" stop-color=\"#ff9a6a\" stop-opacity=\"0\"/></radialGradient><pattern id=\"sP0\" width=\"22\" height=\"30\" patternUnits=\"userSpaceOnUse\"><rect x=\"13\" y=\"19\" width=\"5\" height=\"7\" fill=\"#9fd4ff\" opacity=\"0.6\"/></pattern><pattern id=\"sP1\" width=\"22\" height=\"30\" patternUnits=\"userSpaceOnUse\"><rect x=\"4\" y=\"5\" width=\"5\" height=\"7\" fill=\"#ffe6b0\" opacity=\"0.5\"/><rect x=\"4\" y=\"19\" width=\"5\" height=\"7\" fill=\"#ffe6b0\" opacity=\"0.5\"/></pattern><pattern id=\"sP2\" width=\"22\" height=\"30\" patternUnits=\"userSpaceOnUse\"><rect x=\"4\" y=\"5\" width=\"5\" height=\"7\" fill=\"#9fd4ff\" opacity=\"0.7\"/><rect x=\"4\" y=\"19\" width=\"5\" height=\"7\" fill=\"#9fd4ff\" opacity=\"0.8\"/><rect x=\"13\" y=\"5\" width=\"5\" height=\"7\" fill=\"#ffd38a\" opacity=\"0.6\"/><rect x=\"13\" y=\"19\" width=\"5\" height=\"7\" fill=\"#ffe6b0\" opacity=\"0.8\"/></pattern></defs><rect width=\"1600\" height=\"900\" fill=\"url(#sGok)\"/><circle cx=\"993.6\" cy=\"407.7\" r=\"1\" fill=\"#fff\" opacity=\"0.6\"/><circle cx=\"1376.2\" cy=\"406.8\" r=\"1\" fill=\"#fff\" opacity=\"0.7\"/><circle cx=\"503\" cy=\"36\" r=\"1.2\" fill=\"#fff\" opacity=\"0.4\"/><circle cx=\"772.9\" cy=\"332.4\" r=\"0.8\" fill=\"#fff\" opacity=\"0.4\"/><circle cx=\"285.7\" cy=\"135.8\" r=\"1.6\" fill=\"#fff\" opacity=\"0.4\"/><circle cx=\"182.9\" cy=\"41.4\" r=\"0.6\" fill=\"#fff\" opacity=\"0.6\"/><circle cx=\"1504.2\" cy=\"117.8\" r=\"1.6\" fill=\"#fff\" opacity=\"0.5\"/><circle cx=\"591.4\" cy=\"121.2\" r=\"1\" fill=\"#fff\" opacity=\"0.8\"/><circle cx=\"727.6\" cy=\"91.7\" r=\"0.8\" fill=\"#fff\" opacity=\"0.3\"/><circle cx=\"1254.1\" cy=\"297\" r=\"1.2\" fill=\"#fff\" opacity=\"0.4\"/><circle cx=\"872.8\" cy=\"385.9\" r=\"1.6\" fill=\"#fff\" opacity=\"0.3\"/><circle cx=\"612.9\" cy=\"188.7\" r=\"0.6\" fill=\"#fff\" opacity=\"0.3\"/><circle cx=\"666\" cy=\"9.8\" r=\"0.8\" fill=\"#fff\" opacity=\"0.7\"/><circle cx=\"1558\" cy=\"338.1\" r=\"0.6\" fill=\"#fff\" opacity=\"0.6\"/><circle cx=\"1581.1\" cy=\"314.6\" r=\"1\" fill=\"#fff\" opacity=\"0.3\"/><circle cx=\"1261.2\" cy=\"206.1\" r=\"0.6\" fill=\"#fff\" opacity=\"0.3\"/><circle cx=\"745.5\" cy=\"82.6\" r=\"1.2\" fill=\"#fff\" opacity=\"0.9\"/><circle cx=\"345.5\" cy=\"43.5\" r=\"1.6\" fill=\"#fff\" opacity=\"0.7\"/><circle cx=\"1105\" cy=\"234.4\" r=\"0.8\" fill=\"#fff\" opacity=\"0.4\"/><circle cx=\"674.8\" cy=\"378.4\" r=\"1.2\" fill=\"#fff\" opacity=\"0.7\"/><circle cx=\"1050.5\" cy=\"174.1\" r=\"0.8\" fill=\"#fff\" opacity=\"0.8\"/><circle cx=\"1100.4\" cy=\"173.3\" r=\"0.8\" fill=\"#fff\" opacity=\"0.6\"/><circle cx=\"680.2\" cy=\"125.5\" r=\"1.6\" fill=\"#fff\" opacity=\"0.6\"/><circle cx=\"82.4\" cy=\"119.6\" r=\"0.6\" fill=\"#fff\" opacity=\"0.7\"/><circle cx=\"532\" cy=\"234.9\" r=\"1.2\" fill=\"#fff\" opacity=\"0.4\"/><circle cx=\"1522.4\" cy=\"33\" r=\"1.6\" fill=\"#fff\" opacity=\"0.7\"/><circle cx=\"181.8\" cy=\"372.5\" r=\"1.2\" fill=\"#fff\" opacity=\"0.8\"/><circle cx=\"1581.3\" cy=\"114.3\" r=\"1\" fill=\"#fff\" opacity=\"0.5\"/><circle cx=\"1257\" cy=\"59.6\" r=\"1.2\" fill=\"#fff\" opacity=\"0.4\"/><circle cx=\"1089.8\" cy=\"72.7\" r=\"1.2\" fill=\"#fff\" opacity=\"0.7\"/><circle cx=\"1527.5\" cy=\"176.4\" r=\"1\" fill=\"#fff\" opacity=\"0.6\"/><circle cx=\"1102.4\" cy=\"226.4\" r=\"1.6\" fill=\"#fff\" opacity=\"0.4\"/><circle cx=\"851.9\" cy=\"111.5\" r=\"0.6\" fill=\"#fff\" opacity=\"0.4\"/><circle cx=\"99.5\" cy=\"373.8\" r=\"1.2\" fill=\"#fff\" opacity=\"0.8\"/><circle cx=\"1077.4\" cy=\"254.1\" r=\"1\" fill=\"#fff\" opacity=\"0.7\"/><circle cx=\"651.8\" cy=\"338\" r=\"1\" fill=\"#fff\" opacity=\"0.9\"/><circle cx=\"546\" cy=\"162.8\" r=\"1.2\" fill=\"#fff\" opacity=\"0.8\"/><circle cx=\"1068.6\" cy=\"317.5\" r=\"1\" fill=\"#fff\" opacity=\"0.6\"/><circle cx=\"1105.6\" cy=\"161.3\" r=\"1\" fill=\"#fff\" opacity=\"0.9\"/><circle cx=\"234\" cy=\"155.8\" r=\"1.6\" fill=\"#fff\" opacity=\"0.6\"/><circle cx=\"193.5\" cy=\"237.7\" r=\"1.2\" fill=\"#fff\" opacity=\"0.3\"/><circle cx=\"59.3\" cy=\"328.8\" r=\"0.6\" fill=\"#fff\" opacity=\"0.4\"/><circle cx=\"1572.2\" cy=\"266.4\" r=\"0.6\" fill=\"#fff\" opacity=\"0.5\"/><circle cx=\"127.4\" cy=\"84.2\" r=\"1.6\" fill=\"#fff\" opacity=\"0.3\"/><circle cx=\"1339.9\" cy=\"38\" r=\"1.6\" fill=\"#fff\" opacity=\"0.5\"/><circle cx=\"1087.1\" cy=\"123.1\" r=\"0.6\" fill=\"#fff\" opacity=\"0.7\"/><circle cx=\"1114.3\" cy=\"254.1\" r=\"0.6\" fill=\"#fff\" opacity=\"0.9\"/><circle cx=\"1458.9\" cy=\"76.7\" r=\"0.6\" fill=\"#fff\" opacity=\"0.3\"/><circle cx=\"1092.7\" cy=\"391.5\" r=\"1\" fill=\"#fff\" opacity=\"0.6\"/><circle cx=\"1134.5\" cy=\"239.3\" r=\"0.6\" fill=\"#fff\" opacity=\"0.8\"/><circle cx=\"964.6\" cy=\"248.4\" r=\"1\" fill=\"#fff\" opacity=\"0.3\"/><circle cx=\"560.8\" cy=\"67.2\" r=\"0.8\" fill=\"#fff\" opacity=\"0.4\"/><circle cx=\"682.5\" cy=\"133\" r=\"1.6\" fill=\"#fff\" opacity=\"0.4\"/><circle cx=\"939.2\" cy=\"394.3\" r=\"1\" fill=\"#fff\" opacity=\"0.6\"/><circle cx=\"351.1\" cy=\"235.6\" r=\"1\" fill=\"#fff\" opacity=\"0.5\"/><circle cx=\"1055.5\" cy=\"401.4\" r=\"0.8\" fill=\"#fff\" opacity=\"0.5\"/><circle cx=\"1571.2\" cy=\"130.4\" r=\"0.6\" fill=\"#fff\" opacity=\"0.6\"/><circle cx=\"560.4\" cy=\"88.3\" r=\"1.6\" fill=\"#fff\" opacity=\"0.4\"/><circle cx=\"505.4\" cy=\"177.5\" r=\"0.6\" fill=\"#fff\" opacity=\"0.5\"/><circle cx=\"683.8\" cy=\"345.6\" r=\"1.6\" fill=\"#fff\" opacity=\"0.9\"/><circle cx=\"586.5\" cy=\"401.2\" r=\"0.6\" fill=\"#fff\" opacity=\"0.7\"/><circle cx=\"712.7\" cy=\"72.7\" r=\"1\" fill=\"#fff\" opacity=\"0.6\"/><circle cx=\"1548\" cy=\"225.3\" r=\"1.6\" fill=\"#fff\" opacity=\"0.7\"/><circle cx=\"1302.1\" cy=\"76.3\" r=\"1.2\" fill=\"#fff\" opacity=\"0.9\"/><circle cx=\"1057.5\" cy=\"180.7\" r=\"0.6\" fill=\"#fff\" opacity=\"0.5\"/><circle cx=\"5.1\" cy=\"267.6\" r=\"1\" fill=\"#fff\" opacity=\"0.3\"/><circle cx=\"54.6\" cy=\"164\" r=\"1\" fill=\"#fff\" opacity=\"0.7\"/><circle cx=\"229.8\" cy=\"413.3\" r=\"1.6\" fill=\"#fff\" opacity=\"0.8\"/><circle cx=\"742.7\" cy=\"315.4\" r=\"0.6\" fill=\"#fff\" opacity=\"0.5\"/><circle cx=\"1098.4\" cy=\"411.2\" r=\"1\" fill=\"#fff\" opacity=\"0.3\"/><circle cx=\"28.4\" cy=\"218.5\" r=\"0.8\" fill=\"#fff\" opacity=\"0.6\"/><circle cx=\"315.7\" cy=\"145.8\" r=\"1\" fill=\"#fff\" opacity=\"0.4\"/><circle cx=\"454.9\" cy=\"207.2\" r=\"1.6\" fill=\"#fff\" opacity=\"0.9\"/><circle cx=\"867\" cy=\"142\" r=\"0.6\" fill=\"#fff\" opacity=\"0.4\"/><circle cx=\"1070.1\" cy=\"330.8\" r=\"1.6\" fill=\"#fff\" opacity=\"0.3\"/><circle cx=\"1102.8\" cy=\"397.8\" r=\"0.6\" fill=\"#fff\" opacity=\"0.7\"/><circle cx=\"496.8\" cy=\"105.3\" r=\"1.6\" fill=\"#fff\" opacity=\"0.3\"/><circle cx=\"130.1\" cy=\"334.1\" r=\"1.2\" fill=\"#fff\" opacity=\"0.9\"/><circle cx=\"1011.1\" cy=\"214.9\" r=\"1\" fill=\"#fff\" opacity=\"0.6\"/><circle cx=\"674.9\" cy=\"266.8\" r=\"0.6\" fill=\"#fff\" opacity=\"0.8\"/><circle cx=\"315.9\" cy=\"308.7\" r=\"0.6\" fill=\"#fff\" opacity=\"0.7\"/><circle cx=\"210.7\" cy=\"350.9\" r=\"1.2\" fill=\"#fff\" opacity=\"0.3\"/><circle cx=\"1060.3\" cy=\"59.8\" r=\"0.6\" fill=\"#fff\" opacity=\"0.6\"/><circle cx=\"617.9\" cy=\"19.1\" r=\"1.6\" fill=\"#fff\" opacity=\"0.5\"/><circle cx=\"73.3\" cy=\"7.5\" r=\"0.8\" fill=\"#fff\" opacity=\"0.8\"/><circle cx=\"566.2\" cy=\"245.2\" r=\"1.6\" fill=\"#fff\" opacity=\"0.6\"/><circle cx=\"1561.1\" cy=\"3.5\" r=\"1.2\" fill=\"#fff\" opacity=\"0.3\"/><circle cx=\"521.9\" cy=\"281.6\" r=\"1.6\" fill=\"#fff\" opacity=\"0.3\"/><circle cx=\"266.3\" cy=\"129\" r=\"0.6\" fill=\"#fff\" opacity=\"0.3\"/><circle cx=\"223.7\" cy=\"245\" r=\"0.6\" fill=\"#fff\" opacity=\"0.6\"/><circle cx=\"684.7\" cy=\"212.9\" r=\"0.8\" fill=\"#fff\" opacity=\"0.6\"/><circle cx=\"858.8\" cy=\"249.2\" r=\"0.8\" fill=\"#fff\" opacity=\"0.8\"/><circle cx=\"425.9\" cy=\"252.1\" r=\"1.6\" fill=\"#fff\" opacity=\"0.7\"/><circle cx=\"1522.9\" cy=\"384.4\" r=\"0.8\" fill=\"#fff\" opacity=\"0.3\"/><circle cx=\"688.4\" cy=\"27\" r=\"1.6\" fill=\"#fff\" opacity=\"0.5\"/><circle cx=\"535.1\" cy=\"341.2\" r=\"0.8\" fill=\"#fff\" opacity=\"0.3\"/><circle cx=\"1009.5\" cy=\"178.6\" r=\"0.8\" fill=\"#fff\" opacity=\"0.4\"/><circle cx=\"880.3\" cy=\"103.8\" r=\"0.6\" fill=\"#fff\" opacity=\"0.6\"/><circle cx=\"1557.1\" cy=\"40.4\" r=\"0.8\" fill=\"#fff\" opacity=\"0.7\"/><circle cx=\"244.2\" cy=\"235.9\" r=\"0.6\" fill=\"#fff\" opacity=\"0.7\"/><circle cx=\"714.7\" cy=\"22.4\" r=\"1\" fill=\"#fff\" opacity=\"0.5\"/><circle cx=\"329.8\" cy=\"296.5\" r=\"1\" fill=\"#fff\" opacity=\"0.4\"/><circle cx=\"1282.8\" cy=\"382.4\" r=\"0.6\" fill=\"#fff\" opacity=\"0.5\"/><circle cx=\"1066.3\" cy=\"158.1\" r=\"0.6\" fill=\"#fff\" opacity=\"0.4\"/><circle cx=\"1408.1\" cy=\"396.6\" r=\"0.6\" fill=\"#fff\" opacity=\"0.3\"/><circle cx=\"1483.1\" cy=\"138\" r=\"0.8\" fill=\"#fff\" opacity=\"0.3\"/><circle cx=\"1172.6\" cy=\"324.1\" r=\"1\" fill=\"#fff\" opacity=\"0.9\"/><circle cx=\"1013.8\" cy=\"388.5\" r=\"0.8\" fill=\"#fff\" opacity=\"0.5\"/><circle cx=\"204.2\" cy=\"115.3\" r=\"1.6\" fill=\"#fff\" opacity=\"0.9\"/><circle cx=\"1017.5\" cy=\"261\" r=\"1.6\" fill=\"#fff\" opacity=\"0.7\"/><rect y=\"300\" width=\"1600\" height=\"600\" fill=\"url(#sIsik)\"/><rect x=\"-20.5\" y=\"392.4\" width=\"110.5\" height=\"507.6\" fill=\"#2a2552\"/><rect x=\"1.6\" y=\"368.4\" width=\"66.3\" height=\"24\" fill=\"#2a2552\"/><rect x=\"95.7\" y=\"225.3\" width=\"119\" height=\"674.7\" fill=\"#2a2552\"/><rect x=\"217.4\" y=\"321.8\" width=\"122.8\" height=\"578.2\" fill=\"#2a2552\"/><rect x=\"335\" y=\"256.9\" width=\"94.8\" height=\"643.1\" fill=\"#2a2552\"/><rect x=\"382.4\" y=\"216.9\" width=\"2\" height=\"40\" fill=\"#2a2552\"/><circle cx=\"383.4\" cy=\"216.9\" r=\"2.2\" fill=\"#ff5a5a\" opacity=\".85\"/><rect x=\"424.1\" y=\"222.7\" width=\"106.7\" height=\"677.3\" fill=\"#2a2552\"/><rect x=\"539.1\" y=\"293\" width=\"119.9\" height=\"607\" fill=\"#2a2552\"/><rect x=\"661.4\" y=\"212.8\" width=\"85.6\" height=\"687.2\" fill=\"#2a2552\"/><rect x=\"704.3\" y=\"172.8\" width=\"2\" height=\"40\" fill=\"#2a2552\"/><circle cx=\"705.3\" cy=\"172.8\" r=\"2.2\" fill=\"#ff5a5a\" opacity=\".85\"/><rect x=\"743.8\" y=\"203.9\" width=\"102.3\" height=\"696.1\" fill=\"#2a2552\"/><rect x=\"845.2\" y=\"338.5\" width=\"116.3\" height=\"561.5\" fill=\"#2a2552\"/><rect x=\"959.1\" y=\"259.7\" width=\"95.6\" height=\"640.3\" fill=\"#2a2552\"/><rect x=\"1063\" y=\"261.9\" width=\"105.5\" height=\"638.1\" fill=\"#2a2552\"/><rect x=\"1115.7\" y=\"221.9\" width=\"2\" height=\"40\" fill=\"#2a2552\"/><circle cx=\"1116.7\" cy=\"221.9\" r=\"2.2\" fill=\"#ff5a5a\" opacity=\".85\"/><rect x=\"1165.4\" y=\"367.5\" width=\"122.1\" height=\"532.5\" fill=\"#2a2552\"/><rect x=\"1226.5\" y=\"327.5\" width=\"2\" height=\"40\" fill=\"#2a2552\"/><circle cx=\"1227.5\" cy=\"327.5\" r=\"2.2\" fill=\"#ff5a5a\" opacity=\".85\"/><rect x=\"1296\" y=\"365\" width=\"91.8\" height=\"535\" fill=\"#2a2552\"/><rect x=\"1394.8\" y=\"200.2\" width=\"125\" height=\"699.8\" fill=\"#2a2552\"/><rect x=\"1419.8\" y=\"176.2\" width=\"75\" height=\"24\" fill=\"#2a2552\"/><rect x=\"1520.2\" y=\"293.8\" width=\"105.9\" height=\"606.2\" fill=\"#2a2552\"/><rect y=\"560\" width=\"1600\" height=\"340\" fill=\"#2a2552\"/><rect x=\"-26.2\" y=\"301.5\" width=\"69.8\" height=\"598.5\" fill=\"#16133a\"/><rect x=\"8.7\" y=\"261.5\" width=\"2\" height=\"40\" fill=\"#16133a\"/><circle cx=\"9.7\" cy=\"261.5\" r=\"2.2\" fill=\"#ff5a5a\" opacity=\".85\"/><rect x=\"-20.2\" y=\"311.5\" width=\"57.8\" height=\"388.5\" fill=\"url(#sP1)\" opacity=\"0.6\"/><rect x=\"47.8\" y=\"356.6\" width=\"62.6\" height=\"543.4\" fill=\"#16133a\"/><rect x=\"53.8\" y=\"366.6\" width=\"50.6\" height=\"333.4\" fill=\"url(#sP2)\" opacity=\"0.6\"/><rect x=\"111.5\" y=\"218.7\" width=\"73.8\" height=\"681.3\" fill=\"#16133a\"/><rect x=\"117.5\" y=\"228.7\" width=\"61.8\" height=\"471.3\" fill=\"url(#sP0)\" opacity=\"0.6\"/><rect x=\"190.5\" y=\"248.1\" width=\"76.8\" height=\"651.9\" fill=\"#16133a\"/><rect x=\"229\" y=\"208.1\" width=\"2\" height=\"40\" fill=\"#16133a\"/><circle cx=\"230\" cy=\"208.1\" r=\"2.2\" fill=\"#ff5a5a\" opacity=\".85\"/><rect x=\"196.5\" y=\"258.1\" width=\"64.8\" height=\"441.9\" fill=\"url(#sP1)\" opacity=\"0.6\"/><rect x=\"270.8\" y=\"245.4\" width=\"105.5\" height=\"654.6\" fill=\"#16133a\"/><rect x=\"291.9\" y=\"221.4\" width=\"63.3\" height=\"24\" fill=\"#16133a\"/><rect x=\"276.8\" y=\"255.4\" width=\"93.5\" height=\"444.6\" fill=\"url(#sP0)\" opacity=\"0.6\"/><rect x=\"383.9\" y=\"375.6\" width=\"119.5\" height=\"524.4\" fill=\"#16133a\"/><rect x=\"407.8\" y=\"351.6\" width=\"71.7\" height=\"24\" fill=\"#16133a\"/><rect x=\"389.9\" y=\"385.6\" width=\"107.5\" height=\"314.4\" fill=\"url(#sP1)\" opacity=\"0.6\"/><rect x=\"512.9\" y=\"477.2\" width=\"112.1\" height=\"422.8\" fill=\"#16133a\"/><rect x=\"518.9\" y=\"487.2\" width=\"100.1\" height=\"212.8\" fill=\"url(#sP1)\" opacity=\"0.6\"/><rect x=\"621.9\" y=\"441.9\" width=\"109.9\" height=\"458.1\" fill=\"#16133a\"/><rect x=\"643.9\" y=\"417.9\" width=\"65.9\" height=\"24\" fill=\"#16133a\"/><rect x=\"627.9\" y=\"451.9\" width=\"97.9\" height=\"248.1\" fill=\"url(#sP1)\" opacity=\"0.6\"/><rect x=\"734.1\" y=\"192.2\" width=\"84.9\" height=\"707.8\" fill=\"#16133a\"/><rect x=\"740.1\" y=\"202.2\" width=\"72.9\" height=\"497.8\" fill=\"url(#sP0)\" opacity=\"0.6\"/><rect x=\"827.5\" y=\"335.4\" width=\"62.5\" height=\"564.6\" fill=\"#16133a\"/><rect x=\"840\" y=\"311.4\" width=\"37.5\" height=\"24\" fill=\"#16133a\"/><rect x=\"833.5\" y=\"345.4\" width=\"50.5\" height=\"354.6\" fill=\"url(#sP0)\" opacity=\"0.6\"/><rect x=\"887\" y=\"324\" width=\"62.3\" height=\"576\" fill=\"#16133a\"/><rect x=\"893\" y=\"334\" width=\"50.3\" height=\"366\" fill=\"url(#sP2)\" opacity=\"0.6\"/><rect x=\"948.5\" y=\"305.5\" width=\"89.1\" height=\"594.5\" fill=\"#16133a\"/><rect x=\"966.3\" y=\"281.5\" width=\"53.4\" height=\"24\" fill=\"#16133a\"/><rect x=\"954.5\" y=\"315.5\" width=\"77.1\" height=\"384.5\" fill=\"url(#sP1)\" opacity=\"0.6\"/><rect x=\"1032.5\" y=\"516.7\" width=\"114.3\" height=\"383.3\" fill=\"#16133a\"/><rect x=\"1089.7\" y=\"476.7\" width=\"2\" height=\"40\" fill=\"#16133a\"/><circle cx=\"1090.7\" cy=\"476.7\" r=\"2.2\" fill=\"#ff5a5a\" opacity=\".85\"/><rect x=\"1038.5\" y=\"526.7\" width=\"102.3\" height=\"173.3\" fill=\"url(#sP0)\" opacity=\"0.6\"/><rect x=\"1156\" y=\"283.2\" width=\"111\" height=\"616.8\" fill=\"#16133a\"/><rect x=\"1162\" y=\"293.2\" width=\"99\" height=\"406.8\" fill=\"url(#sP1)\" opacity=\"0.6\"/><rect x=\"1268.9\" y=\"244\" width=\"90.5\" height=\"656\" fill=\"#16133a\"/><rect x=\"1314.1\" y=\"204\" width=\"2\" height=\"40\" fill=\"#16133a\"/><circle cx=\"1315.1\" cy=\"204\" r=\"2.2\" fill=\"#ff5a5a\" opacity=\".85\"/><rect x=\"1274.9\" y=\"254\" width=\"78.5\" height=\"446\" fill=\"url(#sP2)\" opacity=\"0.6\"/><rect x=\"1356.1\" y=\"239.9\" width=\"79.2\" height=\"660.1\" fill=\"#16133a\"/><rect x=\"1362.1\" y=\"249.9\" width=\"67.2\" height=\"450.1\" fill=\"url(#sP0)\" opacity=\"0.6\"/><rect x=\"1438.5\" y=\"312.4\" width=\"74.5\" height=\"587.6\" fill=\"#16133a\"/><rect x=\"1444.5\" y=\"322.4\" width=\"62.5\" height=\"377.6\" fill=\"url(#sP1)\" opacity=\"0.6\"/><rect x=\"1519.1\" y=\"332.5\" width=\"117.4\" height=\"567.5\" fill=\"#16133a\"/><rect x=\"1525.1\" y=\"342.5\" width=\"105.4\" height=\"357.5\" fill=\"url(#sP2)\" opacity=\"0.6\"/><rect y=\"700\" width=\"1600\" height=\"200\" fill=\"#16133a\"/><rect x=\"-32.8\" y=\"639.5\" width=\"109\" height=\"260.5\" fill=\"#09081f\"/><rect x=\"-26.8\" y=\"649.5\" width=\"97\" height=\"250.5\" fill=\"url(#sP2)\" opacity=\"0.8\"/><rect x=\"83.4\" y=\"399.9\" width=\"120.9\" height=\"500.1\" fill=\"#09081f\"/><rect x=\"89.4\" y=\"409.9\" width=\"108.9\" height=\"490.1\" fill=\"url(#sP1)\" opacity=\"0.8\"/><rect x=\"210.9\" y=\"575.9\" width=\"87.9\" height=\"324.1\" fill=\"#09081f\"/><rect x=\"216.9\" y=\"585.9\" width=\"75.9\" height=\"314.1\" fill=\"url(#sP0)\" opacity=\"0.8\"/><rect x=\"294.1\" y=\"413.4\" width=\"96.2\" height=\"486.6\" fill=\"#09081f\"/><rect x=\"300.1\" y=\"423.4\" width=\"84.2\" height=\"476.6\" fill=\"url(#sP1)\" opacity=\"0.8\"/><rect x=\"398.7\" y=\"637.3\" width=\"87.6\" height=\"262.7\" fill=\"#09081f\"/><rect x=\"404.7\" y=\"647.3\" width=\"75.6\" height=\"252.7\" fill=\"url(#sP0)\" opacity=\"0.8\"/><rect x=\"483.5\" y=\"450.6\" width=\"125.5\" height=\"449.4\" fill=\"#09081f\"/><rect x=\"489.5\" y=\"460.6\" width=\"113.5\" height=\"439.4\" fill=\"url(#sP2)\" opacity=\"0.8\"/><rect x=\"603.9\" y=\"514.5\" width=\"91.3\" height=\"385.5\" fill=\"#09081f\"/><rect x=\"622.1\" y=\"490.5\" width=\"54.8\" height=\"24\" fill=\"#09081f\"/><rect x=\"609.9\" y=\"524.5\" width=\"79.3\" height=\"375.5\" fill=\"url(#sP0)\" opacity=\"0.8\"/><rect x=\"689.7\" y=\"602.8\" width=\"134.5\" height=\"297.2\" fill=\"#09081f\"/><rect x=\"695.7\" y=\"612.8\" width=\"122.5\" height=\"287.2\" fill=\"url(#sP0)\" opacity=\"0.8\"/><rect x=\"829.6\" y=\"460.3\" width=\"148.3\" height=\"439.7\" fill=\"#09081f\"/><rect x=\"835.6\" y=\"470.3\" width=\"136.3\" height=\"429.7\" fill=\"url(#sP0)\" opacity=\"0.8\"/><rect x=\"977.3\" y=\"351.4\" width=\"138.8\" height=\"548.6\" fill=\"#09081f\"/><rect x=\"1005.1\" y=\"327.4\" width=\"83.3\" height=\"24\" fill=\"#09081f\"/><rect x=\"983.3\" y=\"361.4\" width=\"126.8\" height=\"538.6\" fill=\"url(#sP2)\" opacity=\"0.8\"/><rect x=\"1121.6\" y=\"476.9\" width=\"145.4\" height=\"423.1\" fill=\"#09081f\"/><rect x=\"1127.6\" y=\"486.9\" width=\"133.4\" height=\"413.1\" fill=\"url(#sP1)\" opacity=\"0.8\"/><rect x=\"1261.4\" y=\"452.8\" width=\"85.3\" height=\"447.2\" fill=\"#09081f\"/><rect x=\"1304.1\" y=\"412.8\" width=\"2\" height=\"40\" fill=\"#09081f\"/><circle cx=\"1305.1\" cy=\"412.8\" r=\"2.2\" fill=\"#ff5a5a\" opacity=\".85\"/><rect x=\"1267.4\" y=\"462.8\" width=\"73.3\" height=\"437.2\" fill=\"url(#sP1)\" opacity=\"0.8\"/><rect x=\"1343.1\" y=\"663.6\" width=\"144.2\" height=\"236.4\" fill=\"#09081f\"/><rect x=\"1349.1\" y=\"673.6\" width=\"132.2\" height=\"226.4\" fill=\"url(#sP2)\" opacity=\"0.8\"/><rect x=\"1492.8\" y=\"341.8\" width=\"85.1\" height=\"558.2\" fill=\"#09081f\"/><rect x=\"1498.8\" y=\"351.8\" width=\"73.1\" height=\"548.2\" fill=\"url(#sP1)\" opacity=\"0.8\"/><rect x=\"1584.1\" y=\"634.1\" width=\"106\" height=\"265.9\" fill=\"#09081f\"/><rect x=\"1590.1\" y=\"644.1\" width=\"94\" height=\"255.9\" fill=\"url(#sP2)\" opacity=\"0.8\"/><rect y=\"900\" width=\"1600\" height=\"0\" fill=\"#09081f\"/></svg>\n</div>";
// Kullanıcı tercihleri (tema, pazaryeri): klasördeki ayarlar.json
function tercihler() { return s(function () { return jsonOku(KLASOR + '/ayarlar.json'); }) || {}; }
function tercihKaydet(anahtar, deger) {
  if (['tema', 'pazar'].indexOf(anahtar) < 0) return;
  var gecerli = { tema: ['', 'gece', 'neon', 'ametist', 'lacivert'].concat(Object.keys(SITE_TEMALARI)), pazar: ['ty', 'hb', 'n11'] }[anahtar];
  if (gecerli.indexOf(String(deger || '')) < 0) return;
  var t = tercihler(); t[anahtar] = String(deger || '');
  s(function () { jsonYaz(KLASOR + '/ayarlar.json', t); });
}
function pencereHtmlTercihli() {
  // Tema hiç seçilmediyse varsayılan sitedeki gibi Siyah (kullanıcı isteği 28.10.2026; önce Neon'du); "Sistem" ('') de geçerli bir seçim
  var t = tercihler(), temiz = { tema: String('tema' in t ? t.tema : 'siyah').replace(/[^a-z]/g, ''), pazar: String(t.pazar || '').replace(/[^a-z0-9]/g, '') };
  var tonlar = {}; Object.keys(SITE_TEMALARI).forEach(function (id) { tonlar[id] = SITE_TEMALARI[id][1]; });
  var html = PENCERE_HTML.replace('<head>', '<head><script>window.TERCIH=' + JSON.stringify(temiz) + ';window.SITE_TEMA=' + JSON.stringify(tonlar) + '</script>');
  var kok = tonlar[temiz.tema] ? ' data-arka="' + temiz.tema + '" data-ton="' + tonlar[temiz.tema] + '"' : temiz.tema ? ' data-tema="' + temiz.tema + '"' : '';
  return kok ? html.replace('<html lang="tr">', '<html lang="tr"' + kok + '>') : html;   // ilk karede doğru renk
}
var PENCERE_HTML = '<!doctype html><html lang="tr"><head><meta charset="utf-8">' +
  '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Geist:wght@400;500;600;700&display=swap" media="print" onload="this.media=\'all\'">' +
  '<style>' +
  ':root{--bg:#fff;--fg:#1d1d1f;--mut:#6e6e73;--bd:#d9d9de;--hd:#f5f5f7;--ok:#1a7f37;--err:#c62828;--warn:#9a6700;--acc:#0a66c2;--sel:#eef5ff}' +
  '@media (prefers-color-scheme:dark){:root{--bg:#1e1e1e;--fg:#f2f2f2;--mut:#a1a1a6;--bd:#3a3a3c;--hd:#2a2a2c;--ok:#4cc26a;--err:#ff6b6b;--warn:#e0b341;--acc:#4ea1ff;--sel:#1f2a3a}}' +
  // Mor koyu temalar (kullanıcı seçer, ayarlar.json'a kaydedilir). Değer yoksa sistem açık/koyu teması.
  ':root[data-tema]{color-scheme:dark;--ok:#4ade80;--err:#f87171;--warn:#fbbf24}' +
  ':root[data-tema=gece]{--bg:#120d1f;--fg:#ece8f7;--mut:#9a90b8;--bd:#2b2242;--hd:#1a1329;--acc:#8b5cf6;--sel:#251a3d}' +
  ':root[data-tema=neon]{--bg:#05030d;--fg:#f1edff;--mut:#8f86b3;--bd:#22193b;--hd:#0d0919;--acc:#a855f7;--sel:#1a1131}' +
  ':root[data-tema=ametist]{--bg:#1b1626;--fg:#efeaf7;--mut:#a79ec4;--bd:#372d4f;--hd:#241d34;--acc:#9d7bea;--sel:#2e2545}' +
  ':root[data-tema=lacivert]{--bg:#0d0f20;--fg:#e9eaff;--mut:#9597c6;--bd:#272b4f;--hd:#151834;--acc:#7c6cf2;--sel:#1e2147}' +
  ':root[data-tema=neon] button.ana{box-shadow:0 0 12px rgba(168,85,247,.55)}' +
  ':root[data-tema] button.ana{background:linear-gradient(180deg,color-mix(in srgb,var(--acc) 88%,#fff),var(--acc))}' +
  ':root[data-tema] tr:hover td{background:color-mix(in srgb,var(--sel) 55%,transparent)}' +
  ':root[data-tema] th{background:var(--hd)}:root[data-tema] header,:root[data-tema] footer{background:var(--hd)}' +
  'body{margin:0;font:12px -apple-system,system-ui,sans-serif;background:var(--bg);color:var(--fg);display:flex;flex-direction:column;height:100vh}' +
  'header{display:flex;flex-direction:column;gap:6px;padding:8px 12px;border-bottom:1px solid var(--bd);position:relative}' +
  // Çekme animasyonu (sade): başlık altında kayan ince çizgi, düğmede dönen halka, tablo hafif soluk
  '#serit{position:absolute;left:0;right:0;bottom:-1px;height:2px;overflow:hidden;opacity:0;transition:opacity .25s;pointer-events:none}' +
  'body.yukleniyor #serit{opacity:1}' +
  '#serit::before{content:"";position:absolute;top:0;bottom:0;width:35%;background:linear-gradient(90deg,transparent,var(--acc),transparent);box-shadow:0 0 8px var(--acc);animation:serit 1.1s ease-in-out infinite}' +
  '@keyframes serit{0%{transform:translateX(-100%)}100%{transform:translateX(300%)}}' +
  '.donen{display:inline-block;width:9px;height:9px;margin-right:6px;border:2px solid rgba(255,255,255,.35);border-top-color:#fff;border-radius:50%;vertical-align:-1px;animation:don .7s linear infinite}' +
  '@keyframes don{to{transform:rotate(360deg)}}' +
  'body.yukleniyor #tablo{opacity:.4;pointer-events:none}#tablo{transition:opacity .3s}' +
  'body.yukleniyor #cek:disabled{opacity:1}' +
  'body.yukleniyor #bos{animation:nabiz 1.4s ease-in-out infinite}@keyframes nabiz{50%{opacity:.4}}' +
  '@media (prefers-reduced-motion:reduce){#serit::before,.donen,body.yukleniyor #bos{animation:none}}' +
  '.satir{display:flex;gap:6px;align-items:center;flex-wrap:wrap}.satir>*{white-space:nowrap}' +
  '#ara{flex:1;min-width:180px}' +
  // Stok çevirileri penceresi (yalnızca görüntüleme; kullanıcı isteği 20.10.2026)
  '#sagMenu{position:fixed;z-index:90;min-width:220px;padding:4px;border-radius:10px;border:1px solid var(--bd);background:var(--hd);box-shadow:0 12px 32px rgba(0,0,0,.45)}#sagMenu[hidden]{display:none}' +
  '#sagMenu .smBas{padding:6px 10px 4px;font-size:11px;color:var(--mut);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:280px}' +
  '#sagMenu button{display:block;width:100%;text-align:left;border:0;background:transparent;color:var(--fg);padding:8px 10px;border-radius:6px;font:inherit;font-size:13px;cursor:pointer}' +
  '#sagMenu button:hover{background:var(--acc);color:#fff}#sagMenu small{display:block;font-size:11px;opacity:.7}' +
  '#cvPerde{position:fixed;inset:0;z-index:80;background:rgba(0,0,0,.55);display:flex;align-items:center;justify-content:center}' +
  '#cvPerde[hidden]{display:none}' +
  '#cvKart{width:min(560px,calc(100vw - 32px));max-height:calc(100vh - 80px);overflow:auto;border-radius:14px;border:1px solid var(--bd);background:var(--hd);box-shadow:0 24px 60px rgba(0,0,0,.5);padding:18px 20px}' +
  '#cvKart h3{margin:0 0 4px;font-size:16px}#cvKart p{margin:0 0 14px;color:var(--mut);font-size:12px}' +
  '#cvKart h4{margin:16px 0 6px;font-size:12px;color:var(--mut);font-weight:600;text-transform:uppercase;letter-spacing:.5px}' +
  '#cvKart table{width:100%;border-collapse:collapse;font-size:13px}' +
  '#cvKart th{position:static;background:transparent;text-align:left;font-weight:500;color:var(--mut);padding:6px 8px;border-bottom:1px solid var(--bd)}' +
  '#cvKart td{padding:7px 8px;border-bottom:1px solid var(--bd);font-family:ui-monospace,Menlo,monospace}' +
  '#cvKart td.ok2{color:var(--acc);font-weight:600}#cvKart td.ara{color:var(--mut);font-family:inherit;width:24px;text-align:center}' +
  '#cvKart .alt{display:flex;justify-content:flex-end;margin-top:16px}' +
  '#cvKart .rsUst{display:flex;align-items:center;gap:8px;padding:10px 12px;border:1px solid var(--bd);border-radius:10px;font-size:13px}#cvKart .rsUst .bosluk{flex:1}' +
  '#cvKart .rsOzet{display:flex;flex-wrap:wrap;align-items:baseline;gap:4px 12px;margin:0 0 12px;padding:12px 14px;border-radius:10px;border:1px solid var(--acc);font-size:14px}' +
  '#cvKart .rsOzet small{flex-basis:100%;color:var(--mut);font-size:12px}' +
  '#cvKart .rsSay{color:var(--acc);font-weight:700;white-space:nowrap}' +
  '#cvKart .rsGrup{border-bottom:1px solid var(--bd)}#cvKart .rsGrup summary{display:flex;gap:12px;align-items:baseline;padding:9px 4px;cursor:pointer;font-size:13px}' +
  '#cvKart .rsAd{flex:1;font-weight:600}#cvKart .rsBilgi{color:var(--mut);font-size:12px;padding:0 4px 4px}' +
  '#cvKart .rsKod{font-family:ui-monospace,Menlo,monospace;font-size:11px;color:var(--mut);padding:0 4px 10px;line-height:1.6}' +
  '#cvKart .rsTop{margin:10px 0 0;text-align:right;font-size:12px}' +
  // Kesilenleri yazdır penceresi (önizleme + geçmiş)
  '#cvKart.genis{width:min(920px,calc(100vw - 32px))}#cvKart .alt{gap:8px;align-items:center}' +
  '#cvKart .yzSek{display:flex;gap:4px;margin:0 0 12px}#cvKart .yzSek button.secili{background:var(--acc);border-color:var(--acc);color:#fff}' +
  '#cvKart .yzAyar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:0 0 10px}#cvKart #yzAra{flex:1;min-width:200px}' +
  '#cvKart .yzTarih{display:inline-flex;gap:6px;align-items:center;padding:3px 8px;border-radius:10px;border:1px solid transparent}' +
  '#cvKart .yzTarih.secili{border-color:var(--acc)}#cvKart .yzTarih:not(.secili) .tarih{opacity:.6}' +
  '#cvKart .yzTablo{max-height:calc(100vh - 380px);min-height:120px;overflow:auto;border:1px solid var(--bd);border-radius:8px}' +
  '#cvKart .yzTablo th{position:sticky;top:0;background:var(--hd)}#cvKart td.s{text-align:right;white-space:nowrap}#cvKart td.y{font-family:inherit}' +
  '#cvKart .yzOzet{display:flex;gap:14px;align-items:baseline;margin:10px 0 0;font-size:13px}' +
  '#cvKart .yzMesaj{margin:0 0 12px;padding:10px 12px;border-radius:10px;border:1px solid var(--acc);font-size:13px;color:var(--fg);word-break:break-word}' +
  '#cvKart .yzGun{margin:12px 0 2px;font-size:12px;font-weight:600}' +
  '#cvKart .yzKayit{display:flex;gap:10px;align-items:center;padding:7px 4px;border-bottom:1px solid var(--bd);font-size:13px}' +
  // Pazaryeri seçimi: logolu kendi menümüz (macOS'un açılır menüsüne resim konamıyor). Değer yine gizli #pazar'da.
  '#pazar{display:none}' +
  '.pzr{display:inline-flex;align-items:center;gap:8px;font:500 13px -apple-system,system-ui,sans-serif;padding:5px 10px 5px 6px;background:var(--bg)}' +
  '.pzr .ok2{opacity:.55;font-size:10px;margin-left:2px}' +
  '.pzr.acik{border-color:var(--acc);box-shadow:0 0 0 2px color-mix(in srgb,var(--acc) 35%,transparent)}' +
  'body.yukleniyor .pzr{opacity:.5;pointer-events:none}' +
  '.logo-pz{width:20px;height:20px;flex:none;border-radius:5px;display:block}' +
  '#pzMenu{position:fixed;z-index:50;min-width:210px;padding:6px;border-radius:12px;border:1px solid var(--bd);background:var(--hd);box-shadow:0 18px 50px rgba(0,0,0,.45)}' +
  '#pzMenu button{display:flex;width:100%;align-items:center;gap:10px;padding:8px 10px;border:0;border-radius:8px;background:transparent;font:500 14px -apple-system,system-ui,sans-serif;color:var(--fg);text-align:left}' +
  '#pzMenu button:hover{background:var(--sel)}' +
  '#pzMenu button .tik{margin-left:auto;color:var(--acc);font-weight:700;visibility:hidden}' +
  '#pzMenu button.secili .tik{visibility:visible}' +
  '#pzMenu .logo-pz{width:24px;height:24px;border-radius:6px}' +
  // Büyük Türkçe takvim (kullanıcı isteği 20.10.2026; macOS'un küçük tarih penceresi büyütülemiyor)
  '.tarih{font:500 14px -apple-system,system-ui,sans-serif;padding:6px 12px;min-width:132px;text-align:left;display:inline-flex;align-items:center;gap:8px;background:var(--bg)}' +
  '.tarih svg{width:15px;height:15px;opacity:.7;flex:none}' +
  '.tarih.acik{border-color:var(--acc);box-shadow:0 0 0 2px color-mix(in srgb,var(--acc) 35%,transparent)}' +
  '#takvim{position:fixed;z-index:95;width:336px;padding:14px;border-radius:14px;border:1px solid var(--bd);background:var(--hd);box-shadow:0 18px 50px rgba(0,0,0,.45);font:13px -apple-system,system-ui,sans-serif}' +
  '#takvim .ust{display:flex;align-items:center;justify-content:space-between;margin-bottom:10px}' +
  '#takvim .ust b{font-size:15px;font-weight:600}' +
  '#takvim .yon{width:34px;height:34px;padding:0;font-size:18px;line-height:1;border-radius:8px}' +
  '#takvim .izgara{display:grid;grid-template-columns:repeat(7,1fr);gap:4px}' +
  '#takvim .gad{text-align:center;color:var(--mut);font-size:11px;font-weight:600;padding:4px 0}' +
  '#takvim .gun{height:40px;padding:0;border:1px solid transparent;border-radius:9px;background:transparent;font-size:14px;color:var(--fg)}' +
  '#takvim .gun:hover:not(:disabled){background:var(--sel)}' +
  '#takvim .gun.baska{color:var(--mut);opacity:.45}' +
  '#takvim .gun.aralik{background:color-mix(in srgb,var(--acc) 18%,transparent);border-radius:4px}' +
  '#takvim .gun.bugun{border-color:var(--acc)}' +
  '#takvim .gun.secili{background:var(--acc);color:#fff;font-weight:600;border-radius:9px}' +
  '#takvim .gun:disabled{opacity:.2;cursor:default}' +
  '#takvim .hizli{display:flex;gap:6px;margin-top:12px;flex-wrap:wrap}' +
  '#takvim .hizli button{flex:1;padding:6px 4px;font-size:12px}' +
  'footer{display:flex;gap:8px;align-items:center;padding:6px 12px;border-top:1px solid var(--bd)}' +
  'button{font:inherit;padding:4px 10px;border-radius:6px;border:1px solid var(--bd);background:var(--hd);color:var(--fg);cursor:pointer}' +
  'button.ana{background:var(--acc);border-color:var(--acc);color:#fff}button:disabled{opacity:.45;cursor:default}' +
  '.bosluk{flex:1}.mut{color:var(--mut)}main{flex:1;overflow:auto}' +
  'table{width:100%;border-collapse:collapse}th{position:sticky;top:0;background:var(--hd);text-align:left;font-weight:500;color:var(--mut)}' +
  'th,td{padding:4px 6px;border-bottom:1px solid var(--bd);vertical-align:top}td.sayi{text-align:right;white-space:nowrap}.sira{text-align:right;color:var(--mut);font-variant-numeric:tabular-nums;width:1%}' +
  'tr.calisiyor{background:var(--sel)}.ok{color:var(--ok)}.err{color:var(--err)}.warn{color:var(--warn)}' +
  '.bos{padding:60px;text-align:center;color:var(--mut)}.ekbilgi{font-size:11px;color:var(--mut)}' +
  // Satır işlemi: "Elle kesildi" / "Geri al" (fareyle üzerine gelince görünür)
  '.mini{font-size:11px;padding:1px 8px;margin-left:8px;border-radius:5px;opacity:0;transition:opacity .15s;vertical-align:1px}' +
  'tr:hover .mini,.mini:focus{opacity:1}' +
  'select{font:inherit;padding:4px 6px;border-radius:6px;border:1px solid var(--bd);background:var(--bg);color:var(--fg)}' +
  'input[type=search]{font:inherit;padding:4px 8px;border-radius:6px;border:1px solid var(--bd);background:var(--bg);color:var(--fg)}' +
  // Açılış ekranı (WaweFinance for DİA): ~2 sn görünür, tıklayınca hemen kapanır
  '#acilis{position:fixed;inset:0;z-index:100;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:14px;' +
  'background:#02000c;color:#fff;cursor:pointer;transition:opacity .6s ease,visibility .6s}' +
  '#acilis.gizli{opacity:0;visibility:hidden}' +
  '#acilis .logo{width:190px;height:190px;margin:-20px 0 -34px;-webkit-mask-image:radial-gradient(circle,#000 42%,transparent 66%);mask-image:radial-gradient(circle,#000 42%,transparent 66%)}' +
  '#acilis .ad{font:700 46px/1 -apple-system,system-ui,sans-serif;letter-spacing:-1.5px}' +
  '#acilis .ad b{font-weight:700;color:#b98cff}' +
  '#acilis .alt{font:500 15px -apple-system,system-ui,sans-serif;letter-spacing:5px;text-transform:uppercase;color:#a99fd0;margin-top:-4px}' +
  '#acilis .cubuk{width:150px;height:3px;border-radius:2px;background:rgba(255,255,255,.15);overflow:hidden;margin-top:18px}' +
  '#acilis .cubuk i{display:block;height:100%;width:40%;border-radius:2px;background:#9b6cff;box-shadow:0 0 8px #8b5cf6;animation:kay 1.1s ease-in-out infinite}' +
  '@keyframes kay{0%{transform:translateX(-110%)}100%{transform:translateX(280%)}}' +
  '#acilis .imza{position:absolute;bottom:22px;font:500 11px ui-monospace,Menlo,monospace;letter-spacing:3px;color:rgba(169,159,208,.6)}' +
  '@media (prefers-reduced-motion:reduce){#acilis,#acilis .cubuk i{transition:none;animation:none}}' +
  SITE_TEMA_CSS +
  '</style></head><body>' + SITE_ZEMIN +
  '<div id="acilis" role="presentation">' +
  '<img class="logo" alt="" src="data:image/jpeg;base64,' + ACILIS_LOGO + '">' +
  '<div class="ad">Wawe<b>Finance</b></div><div class="alt">for DİA</div>' +
  '<div class="cubuk"><i></i></div><div class="imza">wawedev2026</div></div>' +
  '<header><div class="satir">' +
  '<span class="mut">Sipariş tarihi</span><input type="hidden" id="bas"><button class="tarih" id="basG" data-hedef="bas"><svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4"><rect x="2" y="3" width="12" height="11" rx="2"/><path d="M2 6.5h12M5.5 1.5v3M10.5 1.5v3"/></svg><span></span></button>' +
  '<span class="mut">–</span><input type="hidden" id="bit"><button class="tarih" id="bitG" data-hedef="bit"><svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4"><rect x="2" y="3" width="12" height="11" rx="2"/><path d="M2 6.5h12M5.5 1.5v3M10.5 1.5v3"/></svg><span></span></button>' +
  '<select id="pazar" title="Pazaryeri"><option value="ty">Trendyol</option><option value="hb">Hepsiburada</option><option value="n11">N11</option></select>' +
  '<button class="pzr" id="pazarG" title="Pazaryeri"></button><div id="pzMenu" hidden></div>' +
  '<button id="cek" class="ana">Trendyol\'dan çek</button><button id="metin">Metin yapıştır</button>' +
  '<span class="bosluk"></span><select id="tema" title="Tema"><optgroup label="WaweFinance">' +
  Object.keys(SITE_TEMALARI).map(function (id) { return '<option value="' + id + '">Tema: ' + SITE_TEMALARI[id][0] + '</option>'; }).join('') +
  '</optgroup><optgroup label="Eski temalar"><option value="">Tema: Sistem</option><option value="gece">Tema: Gece Moru</option>' +
  '<option value="neon">Tema: Neon</option><option value="ametist">Tema: Ametist</option><option value="lacivert">Tema: Mor Lacivert</option></optgroup></select>' +
  '<button id="resimEkle" title="DİA Stok-Malzeme Listesi\'ndeki resimsiz stok kartlarına resim ekler; grup grup rapor">Resimler</button>' +
  '<button id="ceviri" title="Pazaryeri stok kodu → DİA stok kodu çevirileri">Stok çevirileri</button>' +
  '<button id="ayar" title="Seçili pazaryerinin API bilgileri">Ayarlar</button></div>' +
  '<div class="satir"><input type="search" id="ara" placeholder="Ara: müşteri, sipariş no, stok kodu">' +
  '<select id="fdur"><option value="">Tüm siparişler</option><option value="yeni">Yeni</option><option value="isleme">İşleme alınanlar</option>' +
  '<option value="tasima">Taşıma durumunda</option><option value="teslim" selected>Teslim edilen</option><option value="yeniden">Yeniden gönderimler</option>' +
  '<option value="iptal">İptal / iade</option></select>' +
  '<select id="ffat"><option value="">Fatura: tümü</option><option value="yok" selected>Faturası yok</option><option value="var">Faturası var</option></select>' +
  '<select id="fmus"><option value="">Müşteri: tümü</option><option value="bireysel">Bireysel</option><option value="kurumsal">Kurumsal</option></select>' +
  '<button id="tumu">Hazır olanları seç</button><button id="hic">Seçimi kaldır</button></div><div id="serit"></div></header>' +
  '<div id="takvim" hidden></div><div id="sagMenu" hidden></div><div id="cvPerde" hidden><div id="cvKart"></div></div><main><div class="bos" id="bos">Pazaryerini ve tarih aralığını seçip "çek"e basın ya da "Metin yapıştır" ile elle girin.</div>' +
  '<table id="tablo" hidden><thead><tr><th></th><th class=sira>#</th><th>Tarih</th><th>Müşteri</th><th>Ürünler</th><th>Tutar</th><th>Kargo</th><th>Durum</th></tr></thead><tbody id="govde"></tbody></table></main>' +
  '<footer><span id="ozet" class="mut"></span><span class="bosluk"></span><button id="yazdirBtn" title="Kesilen faturaların listesi: önizleme, yazdır, PDF; geçmiş listeler">Kesilenleri yazdır</button><button id="durdur" disabled title="Kesim sırasında Esc tuşu da durdurur">Durdur</button><button id="kes" class="ana" disabled>Kes</button></footer>' +
  '<script>' +
  'var L=[],calisiyor=false;function g(i){return document.getElementById(i)}' +
  'function e(s){return String(s==null?"":s).replace(/[&<>"]/g,function(c){return{"&":"&amp;","<":"&lt;",">":"&gt;","\\"":"&quot;"}[c]})}' +
  'function gonder(m){window.webkit.messageHandlers.df.postMessage(m)}' +
  'function urunler(o){return o.kalemler.map(function(k){return e(k.stok)+(k.bedenAd?" ("+e(k.bedenAd)+")":"")+" × "+e(k.adet)+" <span class=mut>"+e(k.fiyat)+"</span>"}).join("<br>")+(o.esitle?"<br><span class=mut>G.Toplamı Eşitle "+e(o.esitle)+"</span>":"")}' +
  'function durumHtml(o){if(o.durum)return o.durum;if(o.sorun.length)return"<span class=err>"+e(o.sorun.join("; "))+"</span>";if(o.bilgi.length)return"<span class=warn>"+e(o.bilgi.join("; "))+"</span>";return"<span class=mut>Hazır</span>"}' +
  'function kucuk(s){return String(s||"").replace(/I/g,"ı").replace(/İ/g,"i").toLocaleLowerCase("tr").normalize("NFC")}' +
  'function gorunur(o){var q=kucuk(g("ara").value).trim();if(q){var h=kucuk([o.isim,o.siparisNo,o.cari,o.eposta,o.sehir].concat(o.kalemler.map(function(k){return k.stok+" "+(k.tyStok||"")})).join(" "));' +
  'if(!q.split(/\\s+/).every(function(p){return h.indexOf(p)>=0}))return false}' +
  'var f=g("ffat").value,m=g("fmus").value;if(f==="yok"&&o.faturaVar&&!o.bitti)return false;if(f==="var"&&!o.faturaVar&&!o.bitti)return false;' +
  'var d=g("fdur").value,td=o.tyDurum||"teslim";if(d&&td!==d&&!(d==="teslim"&&o.iade))return false;' +
  'if(m==="kurumsal"&&!o.kurumsal)return false;if(m==="bireysel"&&o.kurumsal)return false;return true}' +
  'function ciz(){var sira=0;g("bos").hidden=L.length>0;g("tablo").hidden=!L.length;g("govde").innerHTML=L.map(function(o,i){if(!gorunur(o))return"";' +
  'return"<tr id=r"+i+"><td><input type=checkbox data-i="+i+(o.secili&&!kilitli(o)?" checked":"")+(o.sorun.length||kilitli(o)||calisiyor||o.bitti?" disabled":"")+(kilitli(o)?" title=\'"+e(kilitNedeni(o))+"\'":"")+"></td><td class=sira>"+(++sira)+"</td><td>"+e(o.tarih)+"</td><td>"+e(o.isim)+(o.cari?"<br><span class=mut>"+e(o.cari)+"</span>":"")+(o.eposta||o.sehir?"<br><span class=ekbilgi>"+e([o.eposta,o.sehir].filter(Boolean).join(" · "))+"</span>":"")+"</td><td>"+urunler(o)+"</td><td class=sayi>"+e(o.toplam)+"</td><td>"+e(o.kargoAd)+"</td><td id=d"+i+">"+durumHtml(o)+islemHtml(o,i)+"</td></tr>"}).join("");ozet()}' +
  'var DAD={"":"Tüm siparişler",yeni:"Yeni",isleme:"İşleme alınanlar",tasima:"Taşıma durumunda",teslim:"Teslim edilen",yeniden:"Yeniden gönderimler",iptal:"İptal / iade"};' +
  'function sayilar(){var s={"":L.length};L.forEach(function(o){var d=o.tyDurum||"teslim";s[d]=(s[d]||0)+1;if(o.iade&&d!=="teslim")s.teslim=(s.teslim||0)+1});' +
  'Array.prototype.forEach.call(g("fdur").options,function(op){op.textContent=DAD[op.value]+(L.length?" ("+(s[op.value]||0)+")":"")})}' +
  'function ozet(){sayilar();var n=L.filter(function(o){return o.secili&&!o.bitti}).length,gz=L.filter(gorunur).length;g("ozet").textContent=L.length?gz+" / "+L.length+" sipariş gösteriliyor · "+n+" seçili · tahmini "+Math.ceil(n*50/60)+" dk":"";g("kes").textContent=n?n+" faturayı kes":"Kes";g("kes").disabled=!n||calisiyor||document.body.classList.contains("yukleniyor")}' +
  'document.addEventListener("change",function(ev){var i=ev.target.dataset.i;if(i!=null){L[i].secili=ev.target.checked&&!kilitli(L[i]);ozet()}});' +
  'function gun(d){return d.getFullYear()+"-"+String(d.getMonth()+1).padStart(2,"0")+"-"+String(d.getDate()).padStart(2,"0")}' +
  'function isoTarih(v){var p=v.split("-");return new Date(+p[0],+p[1]-1,+p[2])}' +
  'var bugun=new Date();bugun.setHours(0,0,0,0);g("bit").value=gun(bugun);g("bas").value=gun(new Date(bugun.getFullYear(),bugun.getMonth(),bugun.getDate()-7));' +
  'function trTarih(v){var p=v.split("-");return p[2]+"."+p[1]+"."+p[0]}' +
  'var AYLAR=["Ocak","Şubat","Mart","Nisan","Mayıs","Haziran","Temmuz","Ağustos","Eylül","Ekim","Kasım","Aralık"],GUNLER=["Pzt","Sal","Çar","Per","Cum","Cmt","Paz"];' +
  'var tk={hedef:null,ay:null};' +
  'function cift(h){return/^yz/.test(h)?["yzBas","yzBit"]:["bas","bit"]}' +
  'function tarihGoster(){document.querySelectorAll(".tarih").forEach(function(b){var h=b.dataset.hedef;if(h&&g(h))b.querySelector("span").textContent=trTarih(g(h).value)})}' +
  'function takvimSecildi(c){if(c[0]==="yzBas"){YZ.bas=g("yzBas").value;YZ.bit=g("yzBit").value;YZ.kapsam="aralik";yzCiz()}}' +
  'function takvimCiz(){var k=g("takvim"),y=tk.ay.getFullYear(),a=tk.ay.getMonth(),c=cift(tk.hedef),bas=g(c[0]).value,bit=g(c[1]).value,sec=g(tk.hedef).value;' +
  'var ilk=new Date(y,a,1),kay=(ilk.getDay()+6)%7,h="<div class=ust><button class=yon data-ay=-1>‹</button><b>"+AYLAR[a]+" "+y+"</b><button class=yon data-ay=1>›</button></div><div class=izgara>";' +
  'GUNLER.forEach(function(x){h+="<div class=gad>"+x+"</div>"});' +
  'for(var i=0;i<42;i++){var d=new Date(y,a,1-kay+i),v=gun(d),c="gun";if(d.getMonth()!==a)c+=" baska";if(v>=bas&&v<=bit)c+=" aralik";if(v===gun(bugun))c+=" bugun";if(v===sec)c+=" secili";' +
  'h+="<button class=\\""+c+"\\" data-g="+v+(d>bugun?" disabled":"")+">"+d.getDate()+"</button>"}' +
  'h+="</div><div class=hizli><button data-h=0>Bugün</button><button data-h=7>Son 7 gün</button><button data-h=30>Son 30 gün</button><button data-h=ay>Bu ay</button></div>";k.innerHTML=h}' +
  'function takvimAc(hedef){var b=g(hedef+"G"),k=g("takvim");if(tk.hedef===hedef&&!k.hidden){takvimKapat();return}' +
  'tk.hedef=hedef;var d=isoTarih(g(hedef).value);tk.ay=new Date(d.getFullYear(),d.getMonth(),1);takvimCiz();k.hidden=false;' +
  'document.querySelectorAll(".tarih").forEach(function(x){x.classList.toggle("acik",x===b)});' +
  'var r=b.getBoundingClientRect();k.style.top=(r.bottom+6)+"px";k.style.left=Math.max(8,Math.min(r.left,innerWidth-k.offsetWidth-8))+"px"}' +
  'function takvimKapat(){g("takvim").hidden=true;tk.hedef=null;document.querySelectorAll(".tarih").forEach(function(x){x.classList.remove("acik")})}' +
  'g("basG").onclick=function(e){e.stopPropagation();takvimAc("bas")};g("bitG").onclick=function(e){e.stopPropagation();takvimAc("bit")};' +
  'g("takvim").onclick=function(e){e.stopPropagation();var t=e.target.closest("button");if(!t||t.disabled)return;' +
  'if(t.dataset.ay){tk.ay=new Date(tk.ay.getFullYear(),tk.ay.getMonth()+(+t.dataset.ay),1);takvimCiz();return}' +
  'if(t.dataset.g){var c=cift(tk.hedef);g(tk.hedef).value=t.dataset.g;if(g(c[0]).value>g(c[1]).value){if(tk.hedef===c[0])g(c[1]).value=g(c[0]).value;else g(c[0]).value=g(c[1]).value}tarihGoster();takvimKapat();takvimSecildi(c);return}' +
  'if(t.dataset.h){var s=t.dataset.h,c=cift(tk.hedef);g(c[1]).value=gun(bugun);g(c[0]).value=s==="ay"?gun(new Date(bugun.getFullYear(),bugun.getMonth(),1)):gun(new Date(bugun.getFullYear(),bugun.getMonth(),bugun.getDate()-(+s)));tarihGoster();takvimKapat();takvimSecildi(c)}};' +
  'document.addEventListener("click",function(){if(!g("takvim").hidden)takvimKapat()});' +
  'document.addEventListener("keydown",function(e){if(e.key==="Escape")takvimKapat()});' +
  'tarihGoster();' +
  'function etiket(){var v=g("pazar").value;return v==="hb"?"Hepsiburada\'dan çek":v==="n11"?"N11\'den çek":"Trendyol\'dan çek"}' +
  'var T=window.TERCIH||{};if(T.pazar)g("pazar").value=T.pazar;g("cek").textContent=etiket();' +
  'function temaUygula(t){var k=document.documentElement,ton=(window.SITE_TEMA||{})[t];["data-tema","data-arka","data-ton"].forEach(function(a){k.removeAttribute(a)});' +
  'if(ton){k.setAttribute("data-arka",t);k.setAttribute("data-ton",ton)}else if(t)k.setAttribute("data-tema",t)}' +
  'g("tema").value=T.tema||"";temaUygula(T.tema||"");' +
  'g("tema").onchange=function(){temaUygula(g("tema").value);gonder({cmd:"tercih",anahtar:"tema",deger:g("tema").value})};' +
  'g("pazar").onchange=function(){g("cek").textContent=etiket();pazarGoster();gonder({cmd:"tercih",anahtar:"pazar",deger:g("pazar").value})};' +
  'var PZ={ty:{ad:"Trendyol",logo:\'<svg class=logo-pz viewBox="0 0 24 24"><rect width="24" height="24" rx="6" fill="#F27A1A"/><text x="12" y="17.5" text-anchor="middle" font-family="-apple-system,Helvetica,Arial" font-size="16" font-weight="800" fill="#fff">t</text></svg>\'},hb:{ad:"Hepsiburada",logo:\'<svg class=logo-pz viewBox="0 0 24 24"><rect width="24" height="24" rx="6" fill="#FF6000"/><text x="12" y="17.5" text-anchor="middle" font-family="-apple-system,Helvetica,Arial" font-size="16" font-weight="800" fill="#fff">h</text></svg>\'},n11:{ad:"N11",logo:\'<svg class=logo-pz viewBox="0 0 24 24"><rect width="24" height="24" rx="6" fill="#7B2D8E"/><text x="12" y="16.5" text-anchor="middle" font-family="-apple-system,Helvetica,Arial" font-size="11" font-weight="800" fill="#fff">n11</text></svg>\'}};' +
  'function pazarGoster(){var p=PZ[g("pazar").value]||PZ.ty;g("pazarG").innerHTML=p.logo+"<span>"+p.ad+"</span><span class=ok2>▾</span>"}' +
  'function pzKapat(){g("pzMenu").hidden=true;g("pazarG").classList.remove("acik")}' +
  'g("pazarG").onclick=function(e){e.stopPropagation();var m=g("pzMenu");if(!m.hidden){pzKapat();return}if(g("pazar").disabled)return;' +
  'm.innerHTML=Object.keys(PZ).map(function(k){return"<button data-pz="+k+(k===g("pazar").value?" class=secili":"")+">"+PZ[k].logo+"<span>"+PZ[k].ad+"</span><span class=tik>✓</span></button>"}).join("");' +
  'm.hidden=false;g("pazarG").classList.add("acik");var r=g("pazarG").getBoundingClientRect();m.style.top=(r.bottom+6)+"px";m.style.left=r.left+"px"};' +
  'g("pzMenu").onclick=function(e){e.stopPropagation();var b=e.target.closest("button");if(!b)return;pzKapat();if(b.dataset.pz!==g("pazar").value){g("pazar").value=b.dataset.pz;g("pazar").onchange()}};' +
  'document.addEventListener("click",function(){if(!g("pzMenu").hidden)pzKapat()});' +
  'document.addEventListener("keydown",function(e){if(e.key==="Escape")pzKapat()});' +
  'pazarGoster();' +
  'var bosMetin=g("bos").textContent;' +
  'g("cek").onclick=function(){if(!g("bas").value||!g("bit").value)return;g("cek").disabled=true;g("pazar").disabled=true;' +
  'document.body.classList.add("yukleniyor");g("kes").disabled=true;g("cek").innerHTML="<span class=donen></span>Çekiliyor";' +
  'g("bos").textContent=(g("pazar").value==="hb"?"Hepsiburada":g("pazar").value==="n11"?"N11":"Trendyol")+" siparişleri çekiliyor…";' +
  'gonder({cmd:"cek",pazar:g("pazar").value,bas:trTarih(g("bas").value),bit:trTarih(g("bit").value)})};' +
  'function cekildi(){document.body.classList.remove("yukleniyor");g("bos").textContent=bosMetin;g("cek").disabled=false;g("pazar").disabled=false;g("cek").textContent=etiket();ozet()}' +
  'g("ceviri").onclick=function(){gonder({cmd:"ceviriler"})};' +
  'g("resimEkle").onclick=function(){gonder({cmd:"resimEkrani"})};' +
  'function resimEkrani(v){var gr=v.gruplar||[],top=0;gr.forEach(function(x){top+=x.sayi});' +
  'var h="<h3>Stok kartı resimleri</h3><p>DİA’da Stok-Malzeme Listesi’ni açıp filtreleyin. Resim Sayısı boş olan kartlara seçili resim eklenir, resmi olanlara dokunulmaz.</p>";' +
  'if(v.ozet)h+="<div class=rsOzet><b>"+e(v.ozet.grup)+"</b><span class=rsSay>"+v.ozet.eklenen+" resim eklendi</span>"+(v.ozet.atlanan?"<small>"+v.ozet.atlanan+" kart zaten resimliydi</small>":"")+"<small>"+e(v.ozet.durum)+"</small></div>";' +
  'h+="<div class=rsUst><span>Resim: <b>"+(v.dosya?e(v.dosya):"seçilmedi")+"</b></span><span class=bosluk></span><button id=rsDegis>Resmi değiştir</button><button id=rsBasla class=ana>Eklemeyi başlat</button></div>";' +
  'h+="<h4>Gruplar</h4>"+(gr.length?gr.map(function(x){return"<details class=rsGrup><summary><span class=rsAd>"+e(x.ad)+"</span><span class=rsSay>"+x.sayi+" resim eklendi</span></summary><div class=rsBilgi>"+e(x.resim||"")+" · son: "+e(x.son||"")+"</div><div class=rsKod>"+x.kodlar.map(e).join(", ")+"</div></details>"}).join("")+"<p class=rsTop>Toplam "+top+" resim</p>":"<p>Henüz resim eklenmedi.</p>");' +
  'h+="<div class=alt><button id=cvKapat>Kapat</button></div>";g("cvKart").innerHTML=h;g("cvPerde").hidden=false;' +
  'g("rsDegis").onclick=function(){gonder({cmd:"resimDegistir"})};g("rsBasla").onclick=function(){cevirileriKapat();gonder({cmd:"resim"})};g("rsBasla").focus()}' +
  'function cevirileriGoster(v){var st=v.stok||{},bk=v.barkod||{},sk=Object.keys(st).sort(),bkk=Object.keys(bk);' +
  'var h="<h3>Stok kodu çevirileri</h3><p>Pazaryerinden soldaki kod gelirse DİA’ya sağdaki kod yazılır. Bu liste yalnızca görüntülenir.</p>";' +
  'h+="<h4>Stok kodu</h4>"+(sk.length?"<table><tr><th>Pazaryerindeki kod</th><th></th><th>DİA’ya yazılan</th></tr>"+sk.map(function(k){return"<tr><td>"+e(k)+"</td><td class=ara>→</td><td class=ok2>"+e(st[k])+"</td></tr>"}).join("")+"</table>":"<p>Tanımlı çeviri yok.</p>");' +
  'if(bkk.length)h+="<h4>Barkod (beden barkodun sonundan okunur)</h4><table><tr><th>Barkod başı</th><th></th><th>DİA’ya yazılan</th></tr>"+bkk.map(function(k){return"<tr><td>"+e(k)+"…</td><td class=ara>→</td><td class=ok2>"+e(bk[k])+"</td></tr>"}).join("")+"</table>";' +
  'h+="<div class=alt><button id=cvKapat class=ana>Kapat</button></div>";g("cvKart").innerHTML=h;g("cvPerde").hidden=false;g("cvKapat").focus()}' +
  'function cevirileriKapat(){g("cvPerde").hidden=true;g("cvKart").className=""}' +
  // Kesilenleri yazdır: "Yeni liste" (son kesim / bugün / tarih / tümü + pazaryeri, önizleme tablosu) ve "Geçmiş" (yıl › ay › gün)
  'var YZ={sekme:"yeni",kapsam:"son",pazar:"",bas:"",bit:"",ara:"",mesaj:"",veri:null},GUNADI=["Pazar","Pazartesi","Salı","Çarşamba","Perşembe","Cuma","Cumartesi"];' +
  'var TKSVG=\'<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4"><rect x="2" y="3" width="12" height="11" rx="2"/><path d="M2 6.5h12M5.5 1.5v3M10.5 1.5v3"/></svg>\';' +
  'function takvimDugme(h){return"<input type=hidden id="+h+" value="+YZ[h==="yzBas"?"bas":"bit"]+"><button class=tarih id="+h+"G data-hedef="+h+">"+TKSVG+"<span></span></button>"}' +
  'function yzSayi(t){var v=parseFloat(String(t||"").replace(/\\s/g,"").replace(/\\./g,"").replace(",","."));return isNaN(v)?0:v}' +
  'function yzTL(v){return v.toLocaleString("tr-TR",{minimumFractionDigits:2,maximumFractionDigits:2})}' +
  'function yzUyar(metin){var q=kucuk(YZ.ara).trim(),h=kucuk(metin);return!q||q.split(/\\s+/).every(function(p){return h.indexOf(p)>=0})}' +
  'function yzAraKutusu(ipucu){return"<input type=search id=yzAra placeholder=\'"+ipucu+"\'>"}' +
  'function yzSecilen(){var bg=gun(new Date());return YZ.veri.satirlar.filter(function(x){if(YZ.pazar&&x.pazar!==YZ.pazar)return false;' +
  'if(!yzUyar([x.isim,x.no,x.faturaNo,x.pazar,x.tutar].join(" ")))return false;' +
  'if(YZ.kapsam==="son")return x.son;if(YZ.kapsam==="bugun")return x.gun===bg;if(YZ.kapsam==="aralik")return x.gun>=YZ.bas&&x.gun<=YZ.bit;return true})}' +
  'function yzBaslik(){var son=YZ.veri.satirlar.filter(function(x){return x.son}),k=YZ.kapsam,b;' +
  'if(k==="son")b="Son kesim"+(son.length?" ("+son[0].kesim+" – "+son[son.length-1].kesim.slice(11)+")":"");' +
  'else if(k==="bugun")b="Bugün kesilenler ("+trTarih(gun(new Date()))+")";' +
  'else if(k==="aralik")b=YZ.bas===YZ.bit?trTarih(YZ.bas)+" tarihinde kesilenler":trTarih(YZ.bas)+" – "+trTarih(YZ.bit)+" arası kesilenler";else b="Tüm kesilenler";return b+(YZ.pazar?" · "+YZ.pazar:"")+(YZ.ara.trim()?" · Arama: "+YZ.ara.trim():"")}' +
  'function yzKisa(){var k=YZ.kapsam;return(k==="son"?"Son kesim":k==="bugun"?"Bugün":k==="aralik"?(YZ.bas===YZ.bit?trTarih(YZ.bas):trTarih(YZ.bas)+"-"+trTarih(YZ.bit)):"Tümü")+(YZ.pazar?" "+YZ.pazar:"")+(YZ.ara.trim()?" "+YZ.ara.trim().slice(0,30):"")}' +
  'function yazdirEkrani(v,mesaj){YZ.veri=v;if(!YZ.bas)YZ.bas=YZ.bit=gun(new Date());YZ.mesaj=mesaj||"";yzCiz();g("cvKart").className="genis";g("cvPerde").hidden=false}' +
  'function yzCiz(){var v=YZ.veri,h="<h3>Kesilen faturaları yazdır</h3><p>Yazdır… listeyi PDF yapıp Önizleme’de açar; kontrol edip ⌘P ile siz yazdırırsınız. Her liste PDF olarak Masaüstü › Kesilen Fatura Raporları › yıl › ay klasörüne de kaydedilir.</p>";' +
  'if(YZ.mesaj)h+="<div class=yzMesaj>"+e(YZ.mesaj)+"</div>";' +
  'h+="<div class=yzSek><button data-sek=yeni"+(YZ.sekme==="yeni"?" class=secili":"")+">Yeni liste</button><button data-sek=gecmis"+(YZ.sekme==="gecmis"?" class=secili":"")+">Geçmiş ("+v.arsiv.length+")</button></div>";' +
  'if(YZ.sekme==="yeni"){var l=yzSecilen(),top=0,eksik=0;l.forEach(function(x){top+=yzSayi(x.tutar);if(!x.tutar)eksik++});' +
  'h+="<div class=yzAyar><select id=yzKapsam><option value=son>Son kesim ("+v.satirlar.filter(function(x){return x.son}).length+")</option><option value=bugun>Bugün kesilenler</option><option value=aralik>Kesim tarihi aralığı</option><option value=tumu>Tümü ("+v.satirlar.length+")</option></select>";' +
  'h+="<span class=\'yzTarih"+(YZ.kapsam==="aralik"?" secili":"")+"\'><span class=mut>Kesim tarihi</span>"+takvimDugme("yzBas")+"<span class=mut>–</span>"+takvimDugme("yzBit")+"</span>";' +
  'h+="<select id=yzPazar><option value=\'\'>Tüm pazaryerleri</option><option>Trendyol</option><option>Hepsiburada</option><option>N11</option></select>"+yzAraKutusu("Ara: müşteri, sipariş no, fatura no")+"</div>";' +
  'if(!l.length)h+="<p>"+(YZ.ara.trim()?"Aramaya uyan kesilmiş fatura yok.":"Bu seçimde kesilmiş fatura yok.")+"</p>";' +
  'else h+="<div class=yzTablo><table><tr><th>#</th><th>Müşteri</th><th>Pazaryeri</th><th>Sipariş No</th><th>Fatura No</th><th>Tutar</th><th>Kesim</th></tr>"+l.map(function(x,i){return"<tr><td class=ara>"+(i+1)+"</td><td class=y>"+e(x.isim)+(x.elle?" <span class=mut>(elle)</span>":"")+"</td><td class=y>"+e(x.pazar)+"</td><td>"+e(x.no)+"</td><td>"+e(x.faturaNo)+"</td><td class=s>"+e(x.tutar||"—")+"</td><td class=y>"+e(x.kesim)+"</td></tr>"}).join("")+"</table></div>";' +
  'h+="<div class=yzOzet><b>"+l.length+" fatura</b>"+(eksik<l.length?"<span>Toplam "+yzTL(top)+" ₺</span>":"")+(eksik?"<span class=mut>"+eksik+" eski kaydın tutarı yok</span>":"")+"</div>";' +
  'h+="<div class=alt><button id=cvKapat>Kapat</button><button id=yzPdf"+(l.length?"":" disabled")+">PDF’i Masaüstüne kaydet</button><button id=yzYaz class=ana"+(l.length?"":" disabled")+">Yazdır…</button></div>"}' +
  'else{var sonAy="",sonGun="",ar=v.arsiv.filter(function(r){return yzUyar(r.baslik+" "+r.ara)});if(!v.arsiv.length)h+="<p>Henüz yazdırılan ya da PDF’i kaydedilen liste yok.</p>";' +
  'else{h+="<div class=yzAyar>"+yzAraKutusu("Ara: liste adı, müşteri, sipariş no, fatura no")+"</div>";if(!ar.length)h+="<p>Aramaya uyan liste yok.</p>"}' +
  'ar.forEach(function(r){var p=r.gun.split("-"),d=new Date(+p[0],+p[1]-1,+p[2]),ay=AYLAR[d.getMonth()]+" "+p[0];' +
  'if(ay!==sonAy){h+="<h4>"+e(ay)+"</h4>";sonAy=ay;sonGun=""}if(r.gun!==sonGun){h+="<div class=yzGun>"+d.getDate()+" "+AYLAR[d.getMonth()]+" "+GUNADI[d.getDay()]+"</div>";sonGun=r.gun}' +
  'h+="<div class=yzKayit><span class=mut>"+e(r.zaman.slice(11))+"</span><span class=bosluk>"+e(r.baslik)+" <span class=mut>· "+r.adet+" fatura"+(r.toplam!=="0,00"?" · "+e(r.toplam)+" ₺":"")+(r.basildi?" · "+r.basildi+" kez yazdırıldı":"")+"</span></span>' +
  '<button data-ac=\'"+e(r.id)+"\'>PDF’i aç</button><button data-yaz=\'"+e(r.id)+"\'>Yazdır…</button></div>"});' +
  'h+="<div class=alt><button id=yzKlasor>Klasörü aç</button><span class=bosluk></span><button id=cvKapat class=ana>Kapat</button></div>"}' +
  'g("cvKart").innerHTML=h;tarihGoster();' +
  'g("cvKart").querySelectorAll("[data-sek]").forEach(function(b){b.onclick=function(){YZ.sekme=b.dataset.sek;YZ.mesaj="";yzCiz()}});' +
  'if(g("yzKapsam")){g("yzKapsam").value=YZ.kapsam;g("yzPazar").value=YZ.pazar;g("yzKapsam").onchange=function(){YZ.kapsam=this.value;yzCiz()};g("yzPazar").onchange=function(){YZ.pazar=this.value;yzCiz()}}' +
  'if(g("yzAra")){g("yzAra").value=YZ.ara;g("yzAra").oninput=function(){var i=this.selectionStart;YZ.ara=this.value;YZ.mesaj="";yzCiz();var a=g("yzAra");a.focus();a.setSelectionRange(i,i)}}' +
  'if(g("yzBasG")){g("yzBasG").onclick=function(ev){ev.stopPropagation();takvimAc("yzBas")};g("yzBitG").onclick=function(ev){ev.stopPropagation();takvimAc("yzBit")}}' +
  'if(g("yzPdf")){g("yzPdf").onclick=function(){yzGonder("pdf",this)};g("yzYaz").onclick=function(){yzGonder("yazdir",this)}}' +
  'if(g("yzKlasor"))g("yzKlasor").onclick=function(){gonder({cmd:"yazdirKlasor"})};' +
  'g("cvKart").querySelectorAll("[data-ac],[data-yaz]").forEach(function(b){b.onclick=function(){yzBekle(b);gonder({cmd:"yazdir",id:b.dataset.ac||b.dataset.yaz,islem:b.dataset.ac?"ac":"yazdir"})}})}' +
  'function yzBekle(b){g("cvKart").querySelectorAll("button,select,input").forEach(function(x){x.disabled=true});b.textContent="Hazırlanıyor…"}' +
  'function yzGonder(islem,b){var l=yzSecilen();if(!l.length)return;yzBekle(b);' +
  'gonder({cmd:"yazdir",islem:islem,baslik:yzBaslik(),kisa:yzKisa(),satirlar:l.map(function(x){return{no:x.no,pazar:x.pazar,isim:x.isim,faturaNo:x.faturaNo,tutar:x.tutar,kesim:x.kesim,siparis:x.siparis,elle:x.elle}})})}' +
  'g("yazdirBtn").onclick=function(){gonder({cmd:"yazdirEkrani"})};' +
  'g("cvPerde").onclick=function(ev){if(ev.target===g("cvPerde")||ev.target.id==="cvKapat")cevirileriKapat()};' +
  'document.addEventListener("keydown",function(ev){if(ev.key==="Escape"&&!g("cvPerde").hidden&&!(ev.target.id==="yzAra"&&ev.target.value))cevirileriKapat()});' +
  // Sağ tık: kesilmiş satırda "Kilidi aç", kesilmemiş satırda "Elle kesildi olarak işaretle"
  'function sagKapat(){g("sagMenu").hidden=true}' +
  'document.addEventListener("contextmenu",function(ev){var tr=ev.target.closest&&ev.target.closest("#govde tr");ev.preventDefault();sagKapat();if(!tr||calisiyor)return;' +
  'var i=+tr.id.slice(1),o=L[i];if(!o||!o.siparisNo)return;var m=g("sagMenu"),h;' +
  'if(o.stokYok&&!o.kesildi&&!o.bitti)h="<button data-k=stokKilit>Stok kodu kilidini kaldır <small>DİA’da kod tanımlandıysa</small></button>";else if(o.kesildi||o.bitti)h="<button data-k=kilitAc>Kilidi aç <small>yeniden kesilebilsin</small></button>";' +
  'else h="<button data-k=elle>Elle kesildi olarak işaretle</button>";' +
  'm.innerHTML="<div class=smBas>"+e(o.isim)+"</div>"+h;m.dataset.i=i;m.hidden=false;' +
  'var x=Math.min(ev.clientX,innerWidth-m.offsetWidth-8),y=Math.min(ev.clientY,innerHeight-m.offsetHeight-8);m.style.left=x+"px";m.style.top=y+"px"});' +
  'g("sagMenu").addEventListener("click",function(ev){var b=ev.target.closest("button");if(!b)return;var i=+g("sagMenu").dataset.i;sagKapat();gonder({cmd:b.dataset.k,i:i,no:L[i].siparisNo})});' +
  'document.addEventListener("click",function(ev){if(!ev.target.closest("#sagMenu"))sagKapat()});' +
  'document.addEventListener("keydown",function(ev){if(ev.key==="Escape")sagKapat()});window.addEventListener("scroll",sagKapat,true);' +
  'g("metin").onclick=function(){gonder({cmd:"metin"})};g("ayar").onclick=function(){gonder({cmd:"ayar",pazar:g("pazar").value})};' +
  'g("tumu").onclick=function(){L.forEach(function(o){if(gorunur(o)&&o.uygun!==false&&!o.sorun.length&&!o.bilgi.length&&!o.bitti)o.secili=true});ciz()};' +
  'g("ara").oninput=function(){L.forEach(function(o){if(!gorunur(o))o.secili=false});ciz()};' +
  'g("ffat").onchange=g("fmus").onchange=g("fdur").onchange=function(){L.forEach(function(o){if(!gorunur(o))o.secili=false});ciz()};' +
  'g("hic").onclick=function(){L.forEach(function(o){o.secili=false});ciz()};' +
  'g("kes").onclick=function(){var s=[];L.forEach(function(o,i){if(o.secili&&!o.bitti)s.push(i)});if(!s.length)return;' +
  'gonder({cmd:"kes",sira:s})};' +
  'g("durdur").onclick=function(){gonder({cmd:"durdur"});g("durdur").disabled=true;g("durdur").textContent="Bu fatura bitince duracak"};' +
  'function kilitNedeni(o){return o.kesildi?"Bu sipariş daha önce kesildi"+(o.elleKesildi?" (elle işaretli)":""):o.kilit||(o.kurumsal?"Kurumsal sipariş: e-fatura, elle kesilmeli":"")}function kilitli(o){return!!kilitNedeni(o)}' +
  'function yukle(liste,ekle){liste.forEach(function(o){if(kilitli(o))o.secili=false});L=ekle?L.concat(liste):liste;ciz()}' +
  'function basla(){calisiyor=true;g("durdur").disabled=false;g("durdur").textContent="Durdur";ciz()}' +
  'function islemHtml(o,i){if(!o.siparisNo||calisiyor)return"";if(o.elleKesildi)return"<button class=mini data-geri="+i+">Geri al</button>";' +
  'if(o.kesildi||o.bitti||o.iade)return"";return"<button class=mini data-elle="+i+" title=\'DİA’da elle kestiyseniz işaretleyin; uygulama bir daha kesmez\'>Elle kesildi</button>"}' +
  'document.addEventListener("click",function(ev){var b=ev.target.closest&&ev.target.closest(".mini");if(!b)return;ev.stopPropagation();' +
  'if(b.dataset.elle!=null)gonder({cmd:"elle",i:+b.dataset.elle,no:L[b.dataset.elle].siparisNo});else if(b.dataset.geri!=null)gonder({cmd:"geriAl",i:+b.dataset.geri,no:L[b.dataset.geri].siparisNo})});' +
  'function elleIsaretlendi(i,m){var o=L[i];o.kesildi=true;o.elleKesildi=true;o.secili=false;o.durum="<span class=ok>"+e(m)+"</span>";ciz()}' +
  'function stokKilidiKalkti(i){var o=L[i];if(/^DİA’da stok kodu yok/.test(o.kilit||""))o.kilit="";o.stokYok=null;o.durum=null;o.bilgi=o.bilgi.filter(function(b){return!/^DİA’da stok kodu yok/.test(b)});ciz()}' +
  'function isaretKaldirildi(i){var o=L[i];o.kesildi=false;o.elleKesildi=false;o.bitti=false;o.durum=null;o.bilgi=o.bilgi.filter(function(b){return!/^Daha önce kesildi/.test(b)});ciz()}' +
  'function durum(i,tip,metin){var o=L[i];o.durum="<span class="+tip+">"+e(metin)+"</span>";if(tip==="ok"){o.bitti=true;o.secili=false}' +
  'var r=g("r"+i);if(r){r.className=tip==="calisiyor"?"calisiyor":"";g("d"+i).innerHTML=o.durum;if(tip==="calisiyor")r.scrollIntoView({block:"center"})}}' +
  'function bitti(){calisiyor=false;g("durdur").disabled=true;g("durdur").textContent="Durdur";ciz()}' +
  'var ac=g("acilis");function acilisKapat(){ac.classList.add("gizli");setTimeout(function(){ac.style.display="none"},700)}ac.onclick=acilisKapat;setTimeout(acilisKapat,2000);' +
  '</script></body></html>';

var UI = { web: null, gelen: [], durdur: false, cik: false };

function uiJs(kod) { UI.web.evaluateJavaScriptCompletionHandler($(kod), function (sonuc, hata) {}); }
// Pencere olaylarını işle (tıklama, kaydırma, mesajlar) — JXA tek iş parçacıklı olduğu için elle pompalanır.
function pompala(sn) {
  var app = $.NSApplication.sharedApplication, bitis = $.NSDate.dateWithTimeIntervalSinceNow(sn);
  for (;;) {
    var ev = app.nextEventMatchingMaskUntilDateInModeDequeue($.NSAnyEventMask, bitis, $.NSDefaultRunLoopMode, true);
    if (ev.isNil()) break;
    // Pencere kendi döngümüzde çalıştığı için ⌘Q / ⌘W'yi burada yakala
    if (ev.type == 10 && (ev.modifierFlags & (1 << 20)) && /^[qw]$/i.test(ev.charactersIgnoringModifiers.js)) { UI.cik = true; continue; }
    app.sendEvent(ev);
  }
}
function pencereGoster() {
  s(function () { se.processes.byName('DİA Fatura').visible = true; });
  $.NSApplication.sharedApplication.activateIgnoringOtherApps(true);
}

// ---------- Trendyol API ----------
var TY_SERVIS = 'DIA Fatura Trendyol';
function bilgiVer(metin) {
  var a = Application.currentApplication(); a.includeStandardAdditions = true;
  s(function () { a.displayDialog(metin, { buttons: ['Tamam'], defaultButton: 'Tamam', withTitle: 'DİA Fatura' }); });
}
// Anahtar Zinciri'ne yazar. Değer komut satırında görünmesin diye "security -i"ye stdin'den verilir.
function anahtarKaydet(hesap, deger, servis) {
  var gorev = $.NSTask.alloc.init, boru = $.NSPipe.pipe;
  gorev.launchPath = '/usr/bin/security';
  gorev.arguments = $(['-i']);
  gorev.standardInput = boru;
  gorev.standardOutput = $.NSFileHandle.fileHandleWithNullDevice;
  gorev.launch;
  function q(x) { return '"' + String(x).replace(/\\/g, '\\\\').replace(/"/g, '\\"') + '"'; }
  var komut = 'add-generic-password -U -s ' + q(servis || TY_SERVIS) + ' -a ' + q(hesap) + ' -w ' + q(deger) + '\n';
  boru.fileHandleForWriting.writeData($(komut).dataUsingEncoding($.NSUTF8StringEncoding));
  boru.fileHandleForWriting.closeFile;
  gorev.waitUntilExit;
  return gorev.terminationStatus === 0;
}
function anahtarVarMi(hesap, servis) {
  var a = Application.currentApplication(); a.includeStandardAdditions = true;
  return !!s(function () { a.doShellScript('/usr/bin/security find-generic-password -s ' + "'" + (servis || TY_SERVIS) + "'" + ' -a ' + hesap + ' >/dev/null'); return true; });
}
var HB_SERVIS = 'DIA Fatura Hepsiburada';
var N11_SERVIS = 'DIA Fatura N11';
var PAZAR_AYAR = {
  n11: { servis: N11_SERVIS, ad: 'N11', alanlar: [
    { hesap: 'appKey', baslik: 'App Key (N11 mağaza paneli → Hesabım → API Hesap Bilgileri; anahtar etkin olmalı):', gizli: true },
    { hesap: 'appSecret', baslik: 'App Secret:', gizli: true }] },
  ty: { servis: TY_SERVIS, ad: 'Trendyol', alanlar: [
    { hesap: 'saticiId', baslik: 'Satıcı ID (Trendyol satıcı paneli → Hesap Bilgilerim → Entegrasyon Bilgileri):', gizli: false },
    { hesap: 'apiKey', baslik: 'API Key:', gizli: true },
    { hesap: 'apiSecret', baslik: 'API Secret:', gizli: true }] },
  hb: { servis: HB_SERVIS, ad: 'Hepsiburada', alanlar: [
    { hesap: 'merchantId', baslik: 'Merchant ID (Hepsiburada satıcı paneli → Bilgilerim → Entegrasyon):', gizli: false },
    { hesap: 'servisAnahtari', baslik: 'Servis Anahtarı (Bilgilerim → Entegrasyon → Entegratör Bilgileri → Servis Anahtarı):', gizli: true },
    { hesap: 'kullaniciAdi', baslik: 'Entegratör kullanıcı adı (isteklerde User-Agent olarak gönderilir):', gizli: false }] }
};
function pazarAyarlari(pazar) {
  var p = PAZAR_AYAR[pazar] || PAZAR_AYAR.ty;
  var a = Application.currentApplication(); a.includeStandardAdditions = true;
  function sor(alan) {
    var r = s(function () {
      return a.displayDialog(alan.baslik + (anahtarVarMi(alan.hesap, p.servis) ? '\n\n(Kayıtlı bir değer var; değiştirmek istemiyorsanız boş bırakın.)' : ''),
        { defaultAnswer: '', hiddenAnswer: alan.gizli, buttons: ['Vazgeç', 'Devam'], defaultButton: 'Devam', cancelButton: 'Vazgeç', withTitle: p.ad + ' ayarları' });
    });
    return r ? r.textReturned.trim() : null;
  }
  var degerler = {};
  for (var i = 0; i < p.alanlar.length; i++) {
    var v = sor(p.alanlar[i]);
    if (v === null) return;
    degerler[p.alanlar[i].hesap] = v;
  }
  var kayit = 0;
  for (var h in degerler) if (degerler[h]) { if (!anahtarKaydet(h, degerler[h], p.servis)) { bilgiVer('Anahtar Zinciri\'ne kaydedilemedi: ' + h); return; } kayit++; }
  bilgiVer(kayit ? p.ad + ' bilgileri Anahtar Zinciri\'ne kaydedildi.' : 'Değişiklik yapılmadı.');
}
function trendyolAyarlari() { pazarAyarlari('ty'); }
// Çekme ayrı bir süreçte çalışır; beklerken pencere olayları işlenir ki pencere donmasın ve animasyon aksın.
// Çıktı borudan değil geçici dosyadan okunur (büyük JSON boruyu doldurup süreci kilitlemesin).
function trendyolCek(bas, bit, pazar) {
  var betik = { hb: 'hepsiburada_cek.py', n11: 'n11_cek.py' }[pazar] || 'trendyol_cek.py';
  var fm = $.NSFileManager.defaultManager;
  var cikisYolu = $.NSTemporaryDirectory().js + 'wawefinance_cek_' + Date.now() + '.json';
  fm.createFileAtPathContentsAttributes(cikisYolu, $.NSData.data, $());
  var fh = $.NSFileHandle.fileHandleForWritingAtPath(cikisYolu);
  if (fh.isNil()) hata('Geçici dosya açılamadı');
  var gorev = $.NSTask.alloc.init;
  gorev.launchPath = '/usr/bin/python3';
  gorev.arguments = $(['-I', KLASOR + '/' + betik, bas, bit, KLASOR]);
  gorev.standardOutput = fh;
  gorev.standardError = $.NSFileHandle.fileHandleWithNullDevice;
  gorev.launch;
  var son = Date.now() + 4 * 60 * 1000;
  while (gorev.isRunning) {
    if (Date.now() > son) { gorev.terminate; fh.closeFile; fm.removeItemAtPathError(cikisYolu, null); hata('Çekme 4 dakikada bitmedi; internet bağlantısını kontrol edip yeniden deneyin'); }
    pompala(0.1);
  }
  fh.closeFile;
  var str = $.NSString.stringWithContentsOfFileEncodingError(cikisYolu, $.NSUTF8StringEncoding, null);
  fm.removeItemAtPathError(cikisYolu, null);
  var cikti = str.isNil() ? '' : str.js.trim();
  if (!cikti) hata('Çekme sonuç vermedi (çıkış kodu ' + gorev.terminationStatus + ')');
  var v = JSON.parse(cikti);
  if (v && v.hata) hata(v.hata);
  return v;
}

function excelSec() {
  var panel = $.NSOpenPanel.openPanel;
  panel.allowedFileTypes = $(['xlsx']);
  panel.title = $('Trendyol sipariş Excel\'ini seçin');
  if (panel.runModal != $.NSModalResponseOK) return null;
  return panel.URLs.objectAtIndex(0).path.js;
}
function excelOku(yol) {
  var app = Application.currentApplication(); app.includeStandardAdditions = true;
  function q(x) { return "'" + x.replace(/'/g, "'\\''") + "'"; }
  var cikti = app.doShellScript('/usr/bin/python3 -I ' + q(KLASOR + '/excel_oku.py') + ' ' + q(yol) + ' ' +
    q(KLASOR + '/eslestirme.json') + ' ' + q(KLASOR + '/kesilenler.json'));
  return JSON.parse(cikti);
}
function metindenSiparisler() {
  var app = Application.currentApplication(); app.includeStandardAdditions = true;
  var r = s(function () {
    return app.displayDialog('Siparişleri yapıştırın (isim, stok kodu, fiyat, adet, kargo, tarih).',
      { defaultAnswer: '\n\n\n\n\n\n\n\n', buttons: ['İptal', 'Ekle'], defaultButton: 'Ekle', withTitle: 'DİA Fatura' });
  });
  if (!r || r.buttonReturned !== 'Ekle') return [];
  return coz(r.textReturned).map(function (o, i) {
    var t = o.esitle ? kurusa(o.esitle) : o.kalemler.reduce(function (a, k) { return a + Math.round(kurusa(k.fiyat) * Number(k.adet)); }, 0);
    o.id = 'm' + Date.now() + i; o.siparisNo = ''; o.toplam = tl(t); o.sorun = []; o.bilgi = []; o.secili = true;
    return o;
  });
}

function pencereKur() {
  ObjC.import('Cocoa');
  ObjC.import('WebKit');
  var app = $.NSApplication.sharedApplication;
  app.setActivationPolicy($.NSApplicationActivationPolicyRegular);
  ObjC.registerSubclass({
    name: 'DFMesajAlici', superclass: 'NSObject',   // protokol bildirimi JXA'da bulunamıyor; WebKit yöntemi adıyla çağırıyor
    methods: { 'userContentController:didReceiveScriptMessage:': { types: ['void', ['id', 'id']],
      implementation: function (ucc, mesaj) { UI.gelen.push(ObjC.deepUnwrap(mesaj.body)); } } }
  });
  var ayar = $.WKWebViewConfiguration.alloc.init;
  ayar.userContentController.addScriptMessageHandlerName($.DFMesajAlici.alloc.init, 'df');
  var cerceve = $.NSMakeRect(0, 0, 1180, 720);
  var win = $.NSWindow.alloc.initWithContentRectStyleMaskBackingDefer(cerceve, 15, $.NSBackingStoreBuffered, false);
  win.title = 'WaweFinance for DİA';
  win.releasedWhenClosed = false;
  UI.web = $.WKWebView.alloc.initWithFrameConfiguration(cerceve, ayar);
  UI.web.autoresizingMask = 18;
  win.contentView = UI.web;
  UI.web.loadHTMLStringBaseURL($(pencereHtmlTercihli()), $());
  win.center;
  win.makeKeyAndOrderFront(null);
  app.activateIgnoringOtherApps(true);

  UI.win = win;
  UI.siparisler = [];
}

// Pencereye gelen düğme mesajlarını işler. Açık kalan uygulamanın idle() işleyicisinden çağrılır.
function pencereAdim() {
  if (!UI.win || !UI.win.isVisible || UI.cik) { $.NSApplication.sharedApplication.terminate(null); return; }
  // Çekme ve kesim beklerken pompala() zamanlayıcıları da çalıştırır; iç içe girmesin, mesajlar sırada beklesin
  if (UI.mesgul) return;
  s(appwriteSiraKontrol);
  UI.mesgul = true;
  try {
    if (!AW.acilis) { AW.acilis = true; s(appwriteEsitle); }   // açılışta: silinmiş/eksik kesilenler.json Appwrite'tan tamamlanır
    pencereAdimIc();
  } finally { UI.mesgul = false; }
}
function pencereAdimIc() {
  var win = UI.win;
  while (UI.gelen.length) {
    var m = UI.gelen.shift();
    try {
      if (m.cmd === 'cek') {
        try {
          s(appwriteEsitle);   // çekme betikleri "daha önce kesildi" işaretini kesilenler.json'dan okur
          var gelen = trendyolCek(m.bas, m.bit, m.pazar);
          bilinmeyenStokIsaretle(gelen);
          // Çekme sürerken sıraya girmiş bir "kes" isteği eski listenin sıra numaralarını taşır: yeni listeye uygulama
          UI.gelen = UI.gelen.filter(function (x) { return x.cmd !== 'kes'; });
          UI.siparisler = gelen;
          uiJs('yukle(' + JSON.stringify(gelen) + ')');
          var pAd = { hb: 'Hepsiburada', n11: 'N11' }[m.pazar] || 'Trendyol';
          if (!gelen.length) bilgiVer(m.bas + ' – ' + m.bit + ' arasında ' + pAd + '\'da sipariş bulunamadı.' +
            (m.pazar === 'hb' ? '\n\nHepsiburada yalnızca son 1 ayda teslim edilen / kargoya verilen paketleri veriyor.' : ''));
        } finally { uiJs('cekildi()'); }
      } else if (m.cmd === 'stokKilit') {
        var sk = UI.siparisler && UI.siparisler[m.i];
        if (sk && sk.siparisNo === m.no && sk.stokYok && bilinmeyenStokKaldir(sk)) uiJs('stokKilidiKalkti(' + m.i + ')');
      } else if (m.cmd === 'kilitAc') {
        var ko = UI.siparisler && UI.siparisler[m.i];
        if (ko && ko.siparisNo === m.no && kesimKilidiniAc(ko)) uiJs('isaretKaldirildi(' + m.i + ')');
      } else if (m.cmd === 'elle' || m.cmd === 'geriAl') {
        var so = UI.siparisler && UI.siparisler[m.i];
        if (!so || so.siparisNo !== m.no) continue;
        if (m.cmd === 'elle') { var em = elleKesildiIsaretle(so); if (em) uiJs('elleIsaretlendi(' + m.i + ',' + JSON.stringify(em) + ')'); }
        else if (elleIsaretiKaldir(so)) uiJs('isaretKaldirildi(' + m.i + ')');
      } else if (m.cmd === 'ceviriler') {
        var cv = s(function () { return jsonOku(KLASOR + '/eslestirme.json'); }) || {};
        uiJs('cevirileriGoster(' + JSON.stringify({ stok: cv.stok || {}, barkod: cv.barkod || {} }) + ')');
      } else if (m.cmd === 'resim') {
        resimEkleBaslat(win);
      } else if (m.cmd === 'resimEkrani') {
        resimEkraniGoster();
      } else if (m.cmd === 'resimDegistir') {
        resimDosyasiSec(); resimEkraniGoster();
      } else if (m.cmd === 'yazdirEkrani') {
        uiJs('yazdirEkrani(' + JSON.stringify(yazdirmaVerisi()) + ',"")');
      } else if (m.cmd === 'yazdir') {
        var ym = '';
        try { ym = raporIslemi(m); }
        finally { uiJs('yazdirEkrani(' + JSON.stringify(yazdirmaVerisi()) + ',' + JSON.stringify(ym) + ')'); }   // hata olsa da düğmeler geri gelsin
      } else if (m.cmd === 'yazdirKlasor') {
        $.NSFileManager.defaultManager.createDirectoryAtPathWithIntermediateDirectoriesAttributesError(RAPOR_KOK, true, $(), null);
        $.NSWorkspace.sharedWorkspace.openURL($.NSURL.fileURLWithPath(RAPOR_KOK));
      } else if (m.cmd === 'tercih') {
        tercihKaydet(m.anahtar, m.deger);
      } else if (m.cmd === 'ayar') {
        pazarAyarlari(m.pazar);
      } else if (m.cmd === 'excel') {
        // Excel şablonu kullanıcıdan gelecek; o gelene kadar Excel okuma kapalı.
        var a0 = Application.currentApplication(); a0.includeStandardAdditions = true;
        a0.displayDialog('Excel şablonu henüz tanımlı değil. Şimdilik "Metin yapıştır" ile devam edin.', { buttons: ['Tamam'], withTitle: 'DİA Fatura' });
      } else if (m.cmd === 'metin') {
        var yeni = metindenSiparisler();
        bilinmeyenStokIsaretle(yeni);
        UI.siparisler = UI.siparisler.concat(yeni);
        if (yeni.length) uiJs('yukle(' + JSON.stringify(yeni) + ',true)');
      } else if (m.cmd === 'durdur') {
        UI.durdur = true;
      } else if (m.cmd === 'kes') {
        pencereKes(UI.siparisler, m.sira, win);
      }
    } catch (err) {
      var a = Application.currentApplication(); a.includeStandardAdditions = true;
      a.displayDialog('Hata: ' + err.message, { buttons: ['Tamam'], withTitle: 'DİA Fatura' });
    }
  }
}

// Eski tek parça çalışma (osascript ile denemek için): kendi olay döngüsünü döndürür.
function pencereArayuzu() {
  pencereKur();
  while (UI.win.isVisible && !UI.cik) { pompala(0.15); pencereAdimSadeceMesaj(); }
}
function pencereAdimSadeceMesaj() { pencereAdimIc(); }
function pencereKes(siparisler, sira, win) {
  var a = Application.currentApplication(); a.includeStandardAdditions = true;
  // Kilitli siparişler (kurumsal e-fatura; iade/talep açılmış) uygulamayla kesilmez (kullanıcı kararları 20.10.2026):
  // pencere kilitlese de burada ayrıca ele
  // Önce Appwrite'taki kesilenler yerel dosyaya eklenir. Appwrite'a ulaşılamazsa yerel dosyayla devam edilir; o da boşsa
  // (silinmişse) neyin kesildiği bilinmediği için kesilmez: aynı siparişe ikinci fatura riski (kullanıcı kararı 26.10.2026)
  var bulut = appwriteEsitle();
  if (!bulut.tamam && !kesilenlerVar()) {
    s(function () { a.displayDialog('Kesilen faturalar listesi bu bilgisayarda yok ve Appwrite\'a ulaşılamadı (internet bağlantısı yok olabilir).' +
      '\n\nHangi siparişlerin daha önce kesildiği bilinmeden kesim yapılmaz. İnternet gelince tekrar deneyin: liste Appwrite\'tan kendiliğinden geri gelir.',
      { buttons: ['Tamam'], withTitle: 'DİA Fatura' }); });
    return;
  }
  var kesilenK = jsonOku(KLASOR + '/kesilenler.json');
  function kilitli(o) { return !!(o && (o.kurumsal || o.kilit || o.kesildi || (o.siparisNo && kesilenK[o.siparisNo]))); }
  var kilitliSayi = sira.filter(function (i) { return kilitli(siparisler[i]); }).length;
  sira = sira.filter(function (i) { return siparisler[i] && !kilitli(siparisler[i]); });
  if (!sira.length) {
    if (kilitliSayi) s(function () { a.displayDialog('Seçilenlerin hepsi kilitli (kurumsal, iade/talep açılmış ya da daha önce kesilmiş). Bunlar uygulamayla kesilmez.', { buttons: ['Tamam'], withTitle: 'DİA Fatura' }); });
    return;
  }
  // Onay macOS kutusuyla sorulur (pencere içi confirm() WKWebView'da çalışmaz, sessizce "hayır" döner)
  var liste = sira.slice(0, 15).map(function (i) { return '• ' + ozetSatiri(siparisler[i]); });
  if (sira.length > 15) liste.push('… ve ' + (sira.length - 15) + ' sipariş daha');
  // DİA oturumu süreli ("Diadestek 37 dakika sonra kapanacak"): kesim bitmeden kapanacaksa önceden söyle (22.10.2026)
  var oturumUyari = '';
  s(function () {
    var dw = pencere(/^DİA/), t = ((dw && dw.staticTexts.value()) || []).filter(function (x) { return /sonra kapanacak/.test(x || ''); })[0] || '';
    var m = /(?:(\d+)\s*saat\s*)?(\d+)\s*dakika sonra kapanacak/.exec(t);
    if (!m) return;
    var kalan = Number(m[1] || 0) * 60 + Number(m[2]), gerek = Math.ceil(sira.length * 40 / 60) + 3;
    if (kalan < gerek) oturumUyari = '\n\n⚠️ DİA oturumu ' + kalan + ' dk sonra kapanacak; bu kesim yaklaşık ' + gerek + ' dk sürer. Oturum kapanınca kesim yarıda kalır: önce DİA oturumunu yenileyin ya da daha az sipariş seçin.';
  });
  var onay = s(function () {
    return a.displayDialog(sira.length + ' fatura kesilecek:\n\n' + liste.join('\n') + oturumUyari +
      '\n\nDİA Cari Kart Listesi ekranında açık olmalı. Bitene kadar Mac\'e dokunmayın.' +
      '\n\nDurdurmak için Esc\'ye basın: elindeki fatura bitince durur.',
      { buttons: ['Vazgeç', 'Kes'], defaultButton: 'Kes', cancelButton: 'Vazgeç', withTitle: 'DİA Fatura' });
  });
  if (!onay || onay.buttonReturned !== 'Kes') return;
  var izin = izinEksik();
  if (izin) { a.displayDialog(izin, { buttons: ['Tamam'], withTitle: 'DİA Fatura' }); return; }
  if (!pencere(/SCF1100/)) { a.displayDialog('DİA\'da Cari Kart Listesi (SCF1100) açık değil. Açıp tekrar deneyin.', { buttons: ['Tamam'], withTitle: 'DİA Fatura' }); return; }
  // Arkada açık kalmış bir fatura sekmesi varsa uygulama liste tablolarını okuyamıyor, listeyi yeniden açarken sekme
  // kapatıp arkadaki faturayı öne getiriyor, yazılar faturaya gidiyordu (22.10.2026 teşhisi: 13:07'de yarım kalan Sevgi
  // Pelin faturası arkada açıktı). Bu durumda başlama, ne yapılacağını söyle. (İki liste sekmesi sorun değil.)
  var sekmeler = diaSekmeleri();
  var acikFatura = sekmeler.filter(function (n) { return n === 'Fatura'; }).length;
  if (acikFatura) {
    a.displayDialog((acikFatura ? 'DİA\'da açık kalmış bir "Fatura" sekmesi var. O sekmeye geçip faturayı kontrol edin: kaydedilmemiş yarım bir faturaysa Vazgeç ile kapatın (kaydetmeyin; numarası başka faturada kullanılmış olabilir).\n\n' : '') +
      'Kesim, DİA\'da yalnızca Cari Kart Listesi açıkken başlar.', { buttons: ['Tamam'], withTitle: 'DİA Fatura' });
    return;
  }
  UI.durdur = false; DURDUR_ISTENDI = false; log = []; LOG_YAZILAN = 0; LOG_BASLIK = false; canliGunluk();
  UI.kesimOturumu = new Date().toISOString();   // yazdırmadaki "Son kesim" bu çalışmada kesilenlerdir
  $.NSApplication.sharedApplication.hide(null); delay(0.4);
  // Esc ile durdurma (kullanıcı isteği 21.10.2026): sistem genelinde dinlenir, yalnızca faturalar ARASINDA durulur
  // (yarım fatura bırakmamak için). Esc DİA'ya da gider; bir fatura sırasında basılırsa DİA ekranı etkilenebilir.
  rEscDinle();
  uiJs('basla()'); pompala(0.3);
  var kesilen = 0, duran = null, atlanan = [];
  sira.forEach(function (i) { if (siparisler[i]) delete siparisler[i].ikinciArama; });
  for (var n = 0; n < sira.length; n++) {
    var i = sira[n], o = siparisler[i], t0 = Date.now();
    uiJs('durum(' + i + ',"calisiyor","Kesiliyor…")'); pompala(0.3);
    log.push((n + 1) + '/' + sira.length + ' ' + ozetSatiri(o) + (o.siparisNo ? ' · ' + (o.pazarAd || 'Trendyol') + ' ' + o.siparisNo : ''));
    gunlugeYaz();
    try {
      SON = {}; olcBasla();
      doldur(o); kaydet(); olc('kayıt-onayı');
      kesildiOlarakIsaretle(o);
      kesilen++;
      log.push('  süre: ' + Math.round((Date.now() - t0) / 1000) + ' sn  [' + OLCUM.adimlar.join(', ') + ']');
      uiJs('durum(' + i + ',"ok",' + JSON.stringify('✓ ' + (SON.faturaNo || '') + (SON.fis ? ' · fiş ' + SON.fis : '')) + ')');
    } catch (err) {
      if (err.atlanabilir && !pencere(/SCF2201/) && !o.ikinciArama) {
        // Cari bulunamadı ama arama bir aksilikten (filtreye yanlış yazma vb.) bozulmuş olabilir: atlamadan önce bir kez
        // baştan ara (22.10.2026: Yunus Emre Şanlıtürk ve Faruk Vural DİA'da vardı, "yok" diye atlanmıştı)
        o.ikinciArama = true;
        log.push('  (' + err.message.slice(0, 60) + '…: cari bir kez daha aranıyor)');
        gunlugeYaz(); pompala(0.2);
        if (UI.durdur || DURDUR_ISTENDI || UI.escDurdur) { uiJs('durum(' + i + ',"warn","Durduruldu (cari ikinci kez aranmadı)")'); break; }
        n--; continue;
      }
      if (err.atlanabilir && !pencere(/SCF2201/)) {
        // Fatura ekranı açılmadı: DİA'da yarım kalan bir şey yok, sıradaki siparişe geç
        log.push('  ATLANDI: ' + err.message);
        gunlugeYaz();
        uiJs('durum(' + i + ',"warn",' + JSON.stringify('Atlandı: ' + err.message) + ')');
        atlanan.push(o.isim);
        pompala(0.2);
        if (UI.durdur || DURDUR_ISTENDI || UI.escDurdur) break;
        continue;
      }
      s(function () { pompala(0.1); });   // bu sırada Esc'ye basıldıysa öğren
      var escSonrasi = UI.escDurdur ? ' (Esc\'ye basılmıştı; Esc DİA ekranını da etkilemiş olabilir)' : '';
      log.push('  DURDU: ' + err.message + escSonrasi);
      gunlugeYaz();
      uiJs('durum(' + i + ',"err",' + JSON.stringify('Durdu: ' + err.message + escSonrasi + ' — DİA ekranı olduğu gibi bırakıldı') + ')');
      duran = o;
      break;
    }
    gunlugeYaz();
    pompala(0.2);
    if (UI.durdur || DURDUR_ISTENDI || UI.escDurdur) break;
  }
  rEscBirak();
  if (UI.escDurdur && !duran && n < sira.length - 1) { log.push('Esc ile durduruldu'); }
  var yol = gunlugeYaz();
  pencereGoster(); win.makeKeyAndOrderFront(null);
  uiJs('bitti()'); pompala(0.2);
  a.activate();
  var atlananMetin = atlanan.length ? '\n\nCarisi DİA\'da olmadığı için atlanan ' + atlanan.length + ' sipariş: ' + atlanan.slice(0, 10).join(', ') +
    (atlanan.length > 10 ? ' …' : '') + '\nBu carileri DİA\'ya Excel ile aktardıktan sonra listeyi yeniden çekip kesebilirsiniz.' : '';
  a.displayDialog(kesilen + ' fatura kesildi.' + atlananMetin + (duran ? '\n\nDuran sipariş: ' + duran.isim + '\nDİA ekranını kontrol edip faturayı elle tamamlayın ya da Vazgeç deyin.' :
    (n < sira.length - 1 ? '\n\n' + (UI.escDurdur ? 'Esc ile' : 'İsteğiniz üzerine') + ' durduruldu.' : '')) + '\n\nKayıt: ' + yol, { buttons: ['Tamam'], withTitle: 'DİA Fatura' });
}

function diaFaturaMain(argv) {
  argv = argv || [];
  if (!argv.length) { pencereArayuzu(); return; }
  if (argv[0] === 'eski') { uygulama(); return; }
  try {
    if (argv[0] === 'coz') return JSON.stringify(coz(oku(argv[1])), null, 1);
    if (argv[0] === 'doldur') { var o = coz(JSON.parse(argv[1]).isim ? (function (j) { return j.isim + '; ' + j.stok + '; ' + (j.adet || 1) + '; ' + j.fiyat + '; ' + j.kargo + '; ' + j.tarih; })(JSON.parse(argv[1])) : '')[0]; doldur(o); return 'TAMAM (kaydedilmedi)\n' + log.join('\n'); }
    if (argv[0] === 'kaydet') { kaydet(); return 'TAMAM\n' + log.join('\n'); }
    if (argv[0] === 'toplu') { var r = toplu(coz(oku(argv[1]))); gunlugeYaz(); return (r.duran ? 'DURDU' : 'TAMAM') + ' — kesilen ' + r.kesilen + '\n' + log.join('\n'); }
    if (argv[0] === 'hiz') { var t0 = Date.now(); var w = pencere(/SCF1100/) || pencere(/SCF2201/); var n = 0; tara(w, { x: function () { n++; return false; } }); return n + ' eleman, ' + ((Date.now() - t0) / 1000) + ' sn'; }
    hata('mod: coz | toplu | doldur | kaydet | hiz');
  } catch (e) { return 'DURDU: ' + e.message + '\n' + log.join('\n'); }
}

function run(argv) { return diaFaturaMain(argv); }
