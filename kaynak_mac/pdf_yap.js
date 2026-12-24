// Kesilen faturalar raporunu (HTML) A4 PDF'e çevirir. dia_fatura.js bunu ayrı süreç olarak çalıştırır: uygulamanın
// içindeki gizli WKWebView sayfası hiç yüklenmiyordu (22.10.2026), ayrı osascript sürecinde ise sorunsuz.
// Yalnızca dosyaya yazar, yazıcıya hiçbir şey göndermez.
// Kullanım: osascript -l JavaScript pdf_yap.js <html dosyası> <pdf yolu>   → "TAMAM" ya da "HATA: …" yazar
ObjC.import('Cocoa');
ObjC.import('WebKit');

var BITTI = { v: null };
function s(f) { try { return f(); } catch (e) { return null; } }
function pompala(sn) {
  var app = $.NSApplication.sharedApplication, bitis = $.NSDate.dateWithTimeIntervalSinceNow(sn);
  for (;;) {
    var ev = app.nextEventMatchingMaskUntilDateInModeDequeue($.NSAnyEventMask, bitis, $.NSDefaultRunLoopMode, true);
    if (ev.isNil()) break;
    app.sendEvent(ev);
  }
}

function run(argv) {
  var html = $.NSString.stringWithContentsOfFileEncodingError(argv[0], $.NSUTF8StringEncoding, null), hedef = argv[1];
  if (html.isNil() || !hedef) return 'HATA: HTML dosyası okunamadı';
  var web = $.WKWebView.alloc.initWithFrameConfiguration($.NSMakeRect(0, 0, 800, 1100), $.WKWebViewConfiguration.alloc.init);
  var win = $.NSWindow.alloc.initWithContentRectStyleMaskBackingDefer($.NSMakeRect(-3000, -3000, 800, 1100), 15, $.NSBackingStoreBuffered, false);
  win.releasedWhenClosed = false; win.contentView = web; win.orderFront(null);
  web.loadHTMLStringBaseURL(html, $());
  // Yazdırma işlemi sayfa yüklenmeden boş (nil) dönüyor: belgenin kendisine "hazır mısın" diye sorulur
  var hazir = { v: '' };
  for (var t = 0; t < 75 && hazir.v !== 'complete'; t++) {
    if (!web.isLoading) web.evaluateJavaScriptCompletionHandler($('document.body&&document.body.children.length?document.readyState:"bos"'),
      function (x) { hazir.v = s(function () { return ObjC.unwrap(x); }) || ''; });
    pompala(0.2);
  }
  if (hazir.v !== 'complete') return 'HATA: sayfa 15 sn\'de yüklenmedi';
  pompala(0.3);

  var pi = $.NSPrintInfo.sharedPrintInfo.copy;
  pi.paperSize = $.NSMakeSize(595, 842);   // A4
  pi.topMargin = 28; pi.bottomMargin = 28; pi.leftMargin = 28; pi.rightMargin = 28;
  pi.horizontalPagination = $.NSPrintingPaginationModeFit; pi.verticalPagination = $.NSPrintingPaginationModeAutomatic;
  pi.jobDisposition = $.NSPrintSaveJob;   // dosyaya kaydet; yazıcıya değil
  pi.dictionary.setObjectForKey($.NSURL.fileURLWithPath(hedef), $.NSPrintJobSavingURL);
  var op = null;
  for (var d = 0; d < 10; d++) { op = web.printOperationWithPrintInfo(pi); if (op && !op.isNil()) break; pompala(0.3); }
  if (!op || op.isNil()) return 'HATA: macOS PDF işlemini başlatmadı';
  op.showsPrintPanel = false; op.showsProgressPanel = false;
  var gorunum = op.view;   // çerçevesi verilmezse WKWebView sayfaları boş basıyor
  if (gorunum && !gorunum.isNil()) gorunum.frame = $.NSMakeRect(0, 0, 539, 786);
  // Eşzamanlı runOperation JXA'da asılı kalıyor; temsilciyle (delegate) çalıştırılır
  ObjC.registerSubclass({ name: 'DFPdfTemsilci', superclass: 'NSObject', methods: { 'printOperationDidRun:success:contextInfo:': {
    types: ['void', ['id', 'bool', 'void *']], implementation: function (o, basari, ctx) { BITTI.v = !!basari; } } } });
  op.runOperationModalForWindowDelegateDidRunSelectorContextInfo(win, $.DFPdfTemsilci.alloc.init, 'printOperationDidRun:success:contextInfo:', null);
  for (var k = 0; k < 300 && BITTI.v === null; k++) pompala(0.1);
  win.orderOut(null);
  if (BITTI.v !== true) return 'HATA: PDF yazılamadı';
  return $.NSFileManager.defaultManager.fileExistsAtPath(hedef) ? 'TAMAM' : 'HATA: PDF dosyası oluşmadı';
}
