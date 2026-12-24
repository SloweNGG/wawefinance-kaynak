# WaweFinance.exe üretir. Kaynak (windows\) değişmez: kopyası uyarlanıp derlenir.
#   python exe_yap.py <çalışma klasörü> kopya    → yalnız uyarlanmış kopya
#   python exe_yap.py <çalışma klasörü>          → kopya + derleme (sonuç: <çalışma klasörü>\uygulama.dist)
#   --surum 1.0.2 eklenirse sürüm numarası EXE'ye yazılır
# Gerekenler: gereksinimler-exe.txt (ayrı bir sanal ortamda)
import glob
import os
import re
import shutil
import subprocess
import sys

KAYNAK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'windows')
# EXE içinde ayrı .py çalıştırılamaz: bu betikler aynı EXE'nin "--betik <ad>" kipinde çalışır
BETIKLER = ['trendyol_cek', 'hepsiburada_cek', 'n11_cek', 'pazarama_cek', 'koctas_cek', 'appwrite_gonder', 'kesif']
VERI = ['arayuz.html', 'noktalar.json', 'temalar.json']

GIRIS = '''import sys
if len(sys.argv) > 2 and sys.argv[1] == '--betik':
    import importlib
    _ad = sys.argv[2].replace('.py', '')
    if _ad not in %r:
        sys.exit(2)
    for _a in (sys.stdout, sys.stderr):
        try:
            _a.reconfigure(encoding='utf-8')
        except Exception:
            pass
    sys.argv = [sys.argv[2]] + sys.argv[3:]
    importlib.import_module(_ad).exe_ana()
    try:
        sys.stdout.flush()
    except Exception:
        pass
    sys.exit(0)
''' % (BETIKLER,)


def degistir(s, eski, yeni, adet=1):
    if s.count(eski) != adet:
        sys.exit('Kaynak değişmiş, uyarlama yeri bulunamadı (%d kez): %s' % (s.count(eski), eski[:80]))
    return s.replace(eski, yeni)


def kopyala(hedef, surum):
    shutil.rmtree(hedef, ignore_errors=True)
    os.makedirs(hedef)
    for p in glob.glob(os.path.join(KAYNAK, '*.py')) + glob.glob(os.path.join(KAYNAK, '*.pyw')):
        ad = os.path.basename(p)
        s = open(p, encoding='utf-8-sig').read()
        if ad[:-3] in BETIKLER:
            s = degistir(s, "\nif __name__ == '__main__':\n", '\ndef exe_ana():\n')
        elif ad == 'ortak.py':
            s = degistir(s, "[_python(), os.path.join(PROGRAM, betik)]", "[_python(), '--betik', betik]")
            s = degistir(s, "[_python(), os.path.join(PROGRAM, 'appwrite_gonder.py')]", "[_python(), '--betik', 'appwrite_gonder.py']")
            s = degistir(s, "    return sys.executable\n", "    return os.path.join(PROGRAM, 'WaweFinance.exe')\n")
        elif ad == 'uygulama.pyw':
            s, ad = GIRIS + s, 'uygulama.py'
        compile(s, ad, 'exec')
        open(os.path.join(hedef, ad), 'w', encoding='utf-8', newline='\n').write(s)
    with open(os.path.join(hedef, 'surum.py'), 'w', encoding='utf-8') as f:
        f.write('SURUM = %r\n' % surum)
    for v in VERI:
        shutil.copy2(os.path.join(KAYNAK, v), hedef)


def derle(calisma, kopya, surum):
    moduller = [os.path.basename(p)[:-3] for p in glob.glob(os.path.join(kopya, '*.py')) if not p.endswith('uygulama.py')]
    k = [sys.executable, '-m', 'nuitka', '--standalone', '--zig', '--assume-yes-for-downloads', '--jobs=3',
         '--windows-console-mode=attach', '--output-filename=WaweFinance.exe', '--output-dir=' + calisma,
         '--enable-plugin=tk-inter',   # pywebview'i Nuitka kendi eklentisiyle ekler
         '--include-package=comtypes', '--include-package=pywinauto', '--include-package=keyring.backends',
         '--include-distribution-metadata=keyring', '--include-package=pypdf',
         '--company-name=WaweFinance', '--product-name=WaweFinance for DIA', '--file-version=' + surum, '--product-version=' + surum,
         # comtypes.gen gömülmez: derleyen bilgisayara özgüdür, sürüm tutmazsa DİA pencereleri okunamaz.
         # Program onu çalıştığı bilgisayarda kendisi oluşturur.
         '--nofollow-import-to=pytest,setuptools,pip,*.tests,*.unittests,*.test,comtypes.gen.*']
    k += ['--include-module=' + m for m in moduller]
    k += ['--include-data-files=%s=%s' % (os.path.join(kopya, v), v) for v in VERI]
    kod = subprocess.run(k + [os.path.join(kopya, 'uygulama.py')], cwd=kopya).returncode
    if kod == 0:
        with open(os.path.join(calisma, 'uygulama.dist', 'surum.txt'), 'w', encoding='utf-8') as f:
            f.write(surum)
    return kod


if __name__ == '__main__':
    c = os.path.abspath(sys.argv[1])
    surum = sys.argv[sys.argv.index('--surum') + 1] if '--surum' in sys.argv else '0.0.1'
    if not re.match(r'^\d+\.\d+\.\d+$', surum):
        sys.exit('Sürüm 1.0.2 biçiminde olmalı')
    kopyala(os.path.join(c, 'kopya'), surum)
    print('kopya hazır', flush=True)
    if 'kopya' not in sys.argv[2:]:
        sys.exit(derle(c, os.path.join(c, 'kopya'), surum))
