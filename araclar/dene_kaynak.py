# Kaynak sürüm: siparişleri programın kendi yoluyla çeker (boş kayıt klasörü, yalnız okuma), standart giriş bozukken
import concurrent.futures as cf, ctypes, datetime as dt, os, sys, tempfile
os.environ['DIA_FATURA_KLASOR'] = tempfile.mkdtemp(prefix='wf_kaynak_')
W = r'C:\Users\YapıHırdavat\Desktop\WaweFinance Windows Paketi\windows'
sys.path.insert(0, W)
import ortak
k = ctypes.windll.kernel32; k.SetStdHandle.argtypes = [ctypes.c_ulong, ctypes.c_void_p]
k.SetStdHandle(0xFFFFFFF6, ctypes.c_void_p(-1))
b, a = dt.date.today().strftime('%d.%m.%Y'), (dt.date.today() - dt.timedelta(days=1)).strftime('%d.%m.%Y')
def cek(p):
    try:
        return p, 'sipariş %d' % len(ortak.trendyol_cek(a, b, p))
    except Exception as e:
        return p, 'HATA %s' % str(e)[:150]
with cf.ThreadPoolExecutor(5) as h:
    for r in h.map(cek, ['ty', 'hb', 'n11', 'pz', 'kt']):
        print(*r)
compile(open(os.path.join(W, 'uygulama.pyw'), encoding='utf-8-sig').read(), 'uygulama', 'exec'); print('uygulama derlendi')
