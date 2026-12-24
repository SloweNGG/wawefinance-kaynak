// DİA Fatura başlatıcısı (açık kalan uygulama).
// Asıl betik ~/Library/Application Support/DIA Fatura/dia_fatura.js'den yüklenir; betik güncellenince
// uygulamayı yeniden derlemek (ve izni yeniden vermek) gerekmez.
// Pencere macOS'un kendi olay döngüsünde çalışır; Çık / ⌘Q / kapat düğmesi normal işler.
ObjC.import('Foundation');
var yuklendi = false;
function run(argv) {
  var yol = $.NSHomeDirectory().js + '/Library/Application Support/DIA Fatura/dia_fatura.js';
  var kod = $.NSString.stringWithContentsOfFileEncodingError(yol, $.NSUTF8StringEncoding, null);
  if (kod.isNil()) {
    var app = Application.currentApplication(); app.includeStandardAdditions = true;
    app.displayDialog('Betik bulunamadı:\n' + yol, { buttons: ['Tamam'], withTitle: 'DİA Fatura' });
    $.NSApplication.sharedApplication.terminate(null);
    return;
  }
  (0, eval)(kod.js);
  pencereKur();
  yuklendi = true;
}
function idle() {
  if (yuklendi) pencereAdim();
  return 0.2;
}
function quit() { return true; }
