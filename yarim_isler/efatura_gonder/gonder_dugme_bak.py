# SALT OKUMA: E-Fatura Hazırlama → "2 E-Fatura Taslakları" sekmesindeki düğmelerin adlarını ve kimliklerini listeler. HİÇBİR DÜĞMEYE BASILMAZ.
import sys, time, ctypes
sys.path[:0] = [r'C:\Users\YapıHırdavat\AppData\Local\Temp\claude\s\940424889809\scratchpad\gelistir_gonder', r'C:\Users\YapıHırdavat\Desktop\WaweFinance Windows Paketi\windows']
sys.dont_write_bytecode = True
import fatura, efatura as ef
class L(ctypes.Structure): _fields_ = [('s', ctypes.c_uint), ('t', ctypes.c_uint)]
def bosta():
    l = L(); l.s = ctypes.sizeof(l); ctypes.windll.user32.GetLastInputInfo(ctypes.byref(l))
    return ((ctypes.windll.kernel32.GetTickCount() - l.t) & 0xffffffff) / 1000
t = time.time()
while bosta() < 40:
    if time.time() - t > 300: sys.exit('KULLANICI BİLGİSAYARI KULLANIYOR: bakılmadı')
    time.sleep(2)
if 'Fatura' in fatura.dia_sekmeleri(): sys.exit('açık Fatura sekmesi var, dokunulmadı')
acik_once = 'E-Fatura Hazırlama' in fatura.dia_sekmeleri()
w = ef._pencere(); ef._sekme(w, '2 E-Fatura Taslakları'); time.sleep(1.5)
for c in w.descendants():
    if c.element_info.control_type == 'Button' and c.element_info.rectangle.width() > 0:
        print('DÜĞME', repr(c.element_info.name), '| kimlik', ef._aid(c)[-60:])
b = ef._gonder_dugmesi(w); print('\nKODUN BULACAĞI GÖNDER DÜĞMESİ:', repr(b.element_info.name) if b else None, ef._aid(b)[-60:] if b else '')
try: print('taslaktaki fatura sayısı:', len(ef._gorulen(ef._tablo(w, ef.TASLAK_TABLO, 5))))
except Exception as e: print('tablo okunamadı', e)
if not acik_once: fatura.sekme_kapat('E-Fatura Hazırlama'); print('ekran kapatıldı')
