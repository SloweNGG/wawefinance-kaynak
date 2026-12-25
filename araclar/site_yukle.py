# Kayıt sitesini Appwrite "kayitlar" sitesine yükler. Anahtarı yazdırmaz.
#   kontrol  salt okunur: site ayarları ve şu anki yayın
#   yukle    kaynak_mac/kayitlar_sitesi/index.html'i yükleyip etkinleştirir (kullanıcı: "Canlıya çıkar", 02.12.2026)
import io, json, os, sys, tarfile, time, urllib.request, uuid
sys.path.insert(0, r'C:\Users\YapıHırdavat\Desktop\WaweFinance Windows Paketi\windows')
import appwrite_gonder as a

AY = dict(a.AYAR, anahtar=a.anahtar())
KLASOR = r'C:\Users\YapıHırdavat\Desktop\WaweFinance Windows Paketi\kaynak_mac\kayitlar_sitesi'


def site():
    return a.istek(AY, 'GET', '/sites/kayitlar', None)


if sys.argv[1] == 'kontrol':
    s = site()
    print('site:', s.get('name'), '| şu anki yayın:', s.get('deploymentId'))
else:
    b = io.BytesIO()
    with tarfile.open(fileobj=b, mode='w:gz') as tar:
        for f in ('index.html', 'package.json'):
            tar.add(os.path.join(KLASOR, f), arcname=f)
    sinir = uuid.uuid4().hex
    govde = b''.join([('--%s\r\nContent-Disposition: form-data; name="activate"\r\n\r\ntrue\r\n' % sinir).encode(),
                      ('--%s\r\nContent-Disposition: form-data; name="code"; filename="kod.tar.gz"\r\nContent-Type: application/gzip\r\n\r\n' % sinir).encode(),
                      b.getvalue(), ('\r\n--%s--\r\n' % sinir).encode()])
    req = urllib.request.Request(AY['endpoint'] + '/sites/kayitlar/deployments', data=govde, method='POST', headers={
        'Content-Type': 'multipart/form-data; boundary=' + sinir, 'X-Appwrite-Project': AY['projeId'], 'X-Appwrite-Key': AY['anahtar']})
    d = json.loads(urllib.request.urlopen(req, timeout=120).read())
    print('yükleme:', d['$id'])
    for _ in range(60):
        time.sleep(3)
        d = a.istek(AY, 'GET', '/sites/kayitlar/deployments/' + d['$id'], None)
        if d.get('status') in ('ready', 'failed', 'canceled'):
            break
    print('durum:', d.get('status'), '| etkin:', site().get('deploymentId') == d['$id'])
