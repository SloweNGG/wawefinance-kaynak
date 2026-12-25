# Şifre kasası: arka uç ne, iş parçacıkları paket taraması yapıyor mu, anahtarlar aynı okunuyor mu (değer yazdırılmaz)
import hashlib, importlib.metadata as md, os, sys, tempfile, threading
os.environ['DIA_FATURA_KLASOR'] = tempfile.mkdtemp(prefix='wf_kasa_')
sys.path.insert(0, r'C:\Users\YapıHırdavat\Desktop\WaweFinance Windows Paketi\windows')
tarama = []; ep = md.entry_points
def say(*a, **k):
    tarama.append(threading.current_thread().name); return ep(*a, **k)
md.entry_points = say
import ortak, appwrite_gonder as a, keyring, keyring.backend
if hasattr(keyring.backend.metadata, 'entry_points'): keyring.backend.metadata.entry_points = say
L = [(ortak.GH_SERVIS, 'anahtar'), (a.SERVIS, 'anahtar'), ('yok-servis', 'yok')]
son, bar = [], threading.Barrier(12)
def is_():
    bar.wait(); son.append(tuple(hashlib.sha256((ortak.sifre_oku(*x) or '').encode()).hexdigest()[:6] + str(bool(ortak.sifre_oku(*x))) for x in L))
t = [threading.Thread(target=is_) for _ in range(12)]; [x.start() for x in t]; [x.join() for x in t]
print('arka uç', type(keyring.get_keyring()).__module__, type(keyring.get_keyring()).__name__, '| iş parçacığında tarama', len([x for x in tarama if x != 'MainThread']), '| toplam', len(tarama), '| okunan', set(son))
