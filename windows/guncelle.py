# WaweFinance for DİA (Windows): EXE'nin kendini güncellemesi (24.12.2026).
# Yeni sürüm gizli GitHub deposunun "Releases" bölümünden gelir (.github\workflows\exe.yml üretir). Yalnız EXE'de çalışır;
# kaynaktan (BASLAT.bat) açılınca kapalıdır. Kendiliğinden kurmaz: yeni sürüm varsa "Güncelle" düğmesi renklenir.
# Kurulum: zip indirilir, SHA-256'sı denetlenir, yan klasöre açılır; program kapanınca klasörler yer değiştirir. Yeni sürüm
# açıldığını bildirmezse eskisi geri konur (<klasör>.eski).
import hashlib
import http.client
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile

import ortak
from surum import SURUM

DEPO = 'SloweNGG/wawefinance-exe'      # yalnız hazır sürümler; kaynak kod ayrı depoda (25.12.2026)
API = 'https://api.github.com/repos/' + DEPO
EXE_ADI = 'WaweFinance.exe'
ARA = 6 * 3600          # yeni sürüme kaç saniyede bir bakılır
DENEME = 6              # indirme üst üste kaç kez hiç ilerlemezse vazgeçilir
DURUM = {'son': 0.0, 'yeni': ''}


def exe_mi():
    return '__compiled__' in globals()


def klasor():
    return ortak.PROGRAM


def isaret_yolu():
    return ortak.yol('guncelle_acildi.txt')


def sayi(s):
    m = re.match(r'^v?(\d+)\.(\d+)\.(\d+)$', str(s or '').strip())
    return tuple(int(x) for x in m.groups()) if m else None


class _Yonlendirme(urllib.request.HTTPRedirectHandler):
    # GitHub dosyayı başka bir sunucudan verir: anahtar o sunucuya gönderilmez
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.startswith('https://'):
            raise urllib.error.URLError('güvenli olmayan yönlendirme')
        y = super().redirect_request(req, fp, code, msg, headers, newurl)
        if y is not None:
            y.headers.pop('Authorization', None)
            y.unredirected_hdrs.pop('Authorization', None)
        return y


def _ac(url, tur='application/vnd.github+json', sure=20, bas=None):
    """bas verilirse dosya o bayttan istenir; geçici ağ hataları o zaman olduğu gibi yükselir (_indir yeniden dener)"""
    if not url.startswith(API + '/'):
        ortak.hata('Güncelleme adresi beklenmedik')
    i = urllib.request.Request(url, headers={'Accept': tur, 'User-Agent': 'WaweFinance',
                                             'Authorization': 'Bearer ' + (ortak.sifre_oku(ortak.GH_SERVIS, 'anahtar') or '')})
    if bas:
        i.add_header('Range', 'bytes=%d-' % bas)
    try:
        return urllib.request.build_opener(_Yonlendirme).open(i, timeout=sure)
    except urllib.error.HTTPError as e:
        if e.code == 401:
            ortak.hata('GitHub anahtarı kabul edilmedi (süresi dolmuş olabilir). Yenisini oluşturup yeniden girin.')
        if e.code in (403, 404):
            ortak.hata('Güncelleme okunamadı (%s): girilen GitHub anahtarı wawefinance-exe deposunu okuyamıyor ya da orada henüz sürüm yok.' % e.code)
        if bas is not None and e.code >= 500:
            raise
        ortak.hata('GitHub hatası: %s' % e.code)
    except OSError as e:
        if bas is not None:
            raise
        ortak.hata('GitHub\'a bağlanılamadı: %s' % getattr(e, 'reason', e))


def son_surum():
    """{'surum', 'zip', 'sha', 'not'}; sürüm eksik üretilmişse Hata"""
    with _ac(API + '/releases/latest') as r:
        v = json.loads(r.read().decode('utf-8'))
    dosya = {a.get('name'): a.get('url') for a in v.get('assets') or []}
    ad = str(v.get('tag_name') or '').lstrip('v')
    if not sayi(ad) or 'WaweFinance.zip' not in dosya or 'WaweFinance.zip.sha256' not in dosya:
        ortak.hata('Son sürüm eksik üretilmiş (%s)' % (v.get('tag_name') or '-'))
    return {'surum': ad, 'zip': dosya['WaweFinance.zip'], 'sha': dosya['WaweFinance.zip.sha256'], 'not': str(v.get('body') or '')[:600]}


def yeni_mi(v):
    return bool(sayi(v) and sayi(SURUM) and sayi(v) > sayi(SURUM))


def bosta_yokla():
    """İş yokken çağrılır; yeni sürüm bulunduğunda bir kez sürüm adını döner. Hata sessiz geçilir."""
    if not exe_mi() or time.time() - DURUM['son'] < ARA:
        return None
    DURUM['son'] = time.time()
    if not ortak.sifre_oku(ortak.GH_SERVIS, 'anahtar'):
        return None
    v = son_surum()['surum']
    if yeni_mi(v) and v != DURUM['yeni']:
        DURUM['yeni'] = v
        return v
    return None


def paketi_ac(zip_yolu, beklenen_sha, surum, hedef):
    """SHA-256 ve içerik denetlenir, hedef klasöre açılır"""
    h = hashlib.sha256()
    with open(zip_yolu, 'rb') as f:
        for p in iter(lambda: f.read(1 << 20), b''):
            h.update(p)
    if not re.match(r'^[0-9a-f]{64}$', beklenen_sha or '') or h.hexdigest() != beklenen_sha:
        ortak.hata('İndirilen güncelleme bozuk (denetim tutmadı); hiçbir şey değişmedi.')
    shutil.rmtree(hedef, ignore_errors=True)
    if os.path.exists(hedef):
        ortak.hata('Önceki güncelleme klasörü silinemedi: ' + hedef)
    kok = os.path.realpath(hedef)
    with zipfile.ZipFile(zip_yolu) as z:
        for ad in z.namelist():
            if not os.path.realpath(os.path.join(hedef, ad)).startswith(kok + os.sep):
                ortak.hata('Güncelleme paketinde beklenmedik dosya yolu')
        z.extractall(hedef)
    try:
        with open(os.path.join(hedef, 'surum.txt'), encoding='utf-8') as f:
            ic = f.read().strip()
    except OSError:
        ic = ''
    if ic != surum or not os.path.exists(os.path.join(hedef, EXE_ADI)):
        shutil.rmtree(hedef, ignore_errors=True)
        ortak.hata('Güncelleme paketi eksik; hiçbir şey değişmedi.')


def _indir(url, yol, ilerleme=None, ara=3):
    """Bağlantı kopar ya da 30 sn susarsa kaldığı yerden sürer; üst üste DENEME kez hiç ilerlemezse vazgeçer"""
    inen, toplam, son, bos = 0, 0, -1, 0
    with open(yol, 'wb') as f:
        while True:
            once, neden = inen, 'bağlantı yarıda kesildi'
            try:
                with _ac(url, 'application/octet-stream', 30, inen) as r:
                    if inen and r.status != 206:      # sunucu baştan gönderiyor
                        inen = 0
                    elif inen and not str(r.headers.get('Content-Range') or '').startswith('bytes %d-' % inen):
                        ortak.hata('Güncelleme indirilemedi: sunucu beklenmedik bir parça gönderdi. Hiçbir şey değişmedi.')
                    f.seek(inen)
                    f.truncate()
                    toplam = inen + int(r.headers.get('Content-Length') or 0)
                    for p in iter(lambda: r.read1(1 << 16), b''):
                        f.write(p)
                        inen += len(p)
                        yuzde = min(100, inen * 100 // toplam) if toplam else 0
                        if ilerleme and yuzde > son:
                            son = yuzde
                            ilerleme(yuzde)
                if inen >= toplam:
                    return
            except (OSError, http.client.HTTPException) as e:
                neden = e
            bos = 0 if inen > once else bos + 1
            if bos >= DENEME:
                raise OSError(neden)
            time.sleep(ara)


def hazirla(v, ilerleme=None):
    """İndirir ve <klasör>.yeni içine açar; ilerleme(yüzde) indirme sürerken çağrılır"""
    zip_yolu = ortak.yol('guncelleme.zip')
    try:
        with _ac(v['sha'], 'application/octet-stream') as r:
            sha = r.read(200).decode('ascii', 'replace').split()[0].lower()
        _indir(v['zip'], zip_yolu, ilerleme)
        paketi_ac(zip_yolu, sha, v['surum'], klasor() + '.yeni')
    except OSError as e:
        ortak.hata('Güncelleme indirilemedi, hiçbir şey değişmedi. İnterneti kontrol edip yeniden deneyin. (%s)' % e)
    finally:
        try:
            os.remove(zip_yolu)
        except OSError:
            pass


# Program kapandıktan sonra çalışır. Klasör adları parametreyle gelir; yalnız <klasör>, <klasör>.yeni ve <klasör>.eski'ye dokunur.
DEGISTIR = r'''param([int]$Surec, [string]$Klasor, [string]$Surum, [string]$Isaret, [string]$Gunluk, [int]$Bekle = 90)
$ErrorActionPreference = 'Stop'
$yeni = "$Klasor.yeni"; $eski = "$Klasor.eski"; $exe = Join-Path $Klasor 'WaweFinance.exe'
function Write-Gunluk($m) { "$(Get-Date -Format 'dd.MM.yyyy HH:mm:ss') $m" | Out-File -LiteralPath $Gunluk -Append -Encoding utf8 }
function Move-Klasor($a, $b) {
  for ($i = 0; $i -lt 60; $i++) { try { [IO.Directory]::Move($a, $b); return } catch { if ($i -eq 59) { throw }; Start-Sleep 1 } }
}
function Stop-Program { Get-Process WaweFinance -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $exe } | Stop-Process -Force -ErrorAction SilentlyContinue }
try {
  for ($i = 0; $i -lt 60 -and (Get-Process -Id $Surec -ErrorAction SilentlyContinue); $i++) { Start-Sleep 1 }
  if (Get-Process -Id $Surec -ErrorAction SilentlyContinue) { Write-Gunluk "Program kapanmadi, guncelleme yapilmadi"; exit 1 }
  if (Test-Path -LiteralPath $eski) { Remove-Item -LiteralPath $eski -Recurse -Force }
  if (Test-Path -LiteralPath $Isaret) { Remove-Item -LiteralPath $Isaret -Force }
  Move-Klasor $Klasor $eski
  try { Move-Klasor $yeni $Klasor } catch { Move-Klasor $eski $Klasor; throw }
  Start-Process -FilePath $exe -WorkingDirectory $Klasor
  for ($i = 0; $i -lt $Bekle; $i++) {
    Start-Sleep 1
    if ((Test-Path -LiteralPath $Isaret) -and ((Get-Content -LiteralPath $Isaret -Raw -ErrorAction SilentlyContinue) -replace '\s', '') -eq $Surum) { Write-Gunluk "Guncellendi: $Surum"; exit 0 }
  }
  Write-Gunluk "$Surum acilmadi, onceki surume donuluyor"
  Stop-Program; Start-Sleep 2
  Move-Klasor $Klasor "$Klasor.bozuk"
  Move-Klasor $eski $Klasor
  Remove-Item -LiteralPath "$Klasor.bozuk" -Recurse -Force -ErrorAction SilentlyContinue
  Start-Process -FilePath $exe -WorkingDirectory $Klasor
  exit 1
} catch {
  Write-Gunluk "HATA: $($_.Exception.Message)"
  if (Test-Path -LiteralPath $exe) { Start-Process -FilePath $exe -WorkingDirectory $Klasor }
  exit 1
}
'''


def degistir_baslat(surum, surec=None, hedef=None, bekle=90):
    """Yer değiştirme betiğini başlatır; ardından program kapatılmalı"""
    b = ortak.yol('guncelle_degistir.ps1')
    with open(b, 'w', encoding='utf-8-sig', newline='\r\n') as f:
        f.write(DEGISTIR)
    ps = os.path.join(os.environ.get('SystemRoot', r'C:\Windows'), r'System32\WindowsPowerShell\v1.0\powershell.exe')
    return subprocess.Popen([ps, '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', b, '-Surec', str(surec or os.getpid()),
                             '-Klasor', hedef or klasor(), '-Surum', surum, '-Isaret', isaret_yolu(), '-Gunluk', ortak.yol('guncelle_gunluk.txt'),
                             '-Bekle', str(bekle)], cwd=ortak.KLASOR, creationflags=0x08000000 | 0x00000200,
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def acildi():
    """Pencere açılınca çağrılır: yer değiştirme betiği yeni sürümün çalıştığını buradan anlar"""
    if exe_mi():
        with open(isaret_yolu(), 'w', encoding='utf-8') as f:
            f.write(SURUM)
