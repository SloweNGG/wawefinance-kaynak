# Projenin herkese açık kopyasını üretir: açıklamalar silinir, kaynak klasöre dokunulmaz.
import ast, io, os, re, subprocess, sys, tokenize

KAYNAK = r"C:\Users\YapıHırdavat\Desktop\WaweFinance Windows Paketi"
HEDEF = sys.argv[1]
GIT = os.path.join(os.environ['ProgramFiles'], 'Git', 'cmd', 'git.exe')


def py_temizle(s):
    sat = s.split('\n')
    # belge metinleri (docstring) → tek satırlık boş metin
    ara = []
    for d in ast.walk(ast.parse(s)):
        if isinstance(d, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and d.body:
            b = d.body[0]
            if isinstance(b, ast.Expr) and isinstance(b.value, ast.Constant) and isinstance(b.value.value, str):
                ara.append(b)
    yor = [t for t in tokenize.generate_tokens(io.StringIO(s).readline) if t.type == tokenize.COMMENT]
    for t in yor:
        i, c = t.start
        sat[i - 1] = sat[i - 1][:c].rstrip()
    bos = {t.start[0] for t in yor if not sat[t.start[0] - 1].strip()}
    for b in ara:
        i, j = b.lineno - 1, b.end_lineno - 1
        bas = sat[i].encode()[:b.col_offset].decode()
        son = sat[j].encode()[b.end_col_offset:].decode() if j != i or len(sat[j].encode()) >= b.end_col_offset else ''
        sat[i] = bas + '""' + son
        for k in range(i + 1, j + 1):
            sat[k] = ''
            bos.add(k + 1)
    return '\n'.join(x for n, x in enumerate(sat, 1) if n not in bos)


def js_temizle(s):
    out, i, n = [], 0, len(s)
    yigin = []      # şablon içindeki ${ } derinliği

    def onceki():
        t = ''.join(out[-60:]).rstrip()
        return t

    def sablon(i):
        while i < n:
            if s[i] == '\\':
                out.append(s[i:i + 2]); i += 2; continue
            if s[i] == '`':
                out.append('`'); return i + 1
            if s.startswith('${', i):
                out.append('${'); yigin.append(0); return i + 2
            out.append(s[i]); i += 1
        return i

    while i < n:
        c = s[i]
        if c in '"\'':
            j = i + 1
            while j < n and s[j] != c and s[j] != '\n':
                j += 2 if s[j] == '\\' else 1
            out.append(s[i:j + 1]); i = j + 1
        elif c == '`':
            out.append(c); i = sablon(i + 1)
        elif s.startswith('//', i):
            j = s.find('\n', i); i = n if j < 0 else j
        elif s.startswith('/*', i):
            j = s.find('*/', i + 2); i = n if j < 0 else j + 2
            out.append(' ')
        elif c == '/':
            t = onceki()
            if not t or t[-1] in '(,=:[!&|?{};+-*%~^<>' or re.search(r'\b(return|typeof|case|in|of|delete|void)$', t):
                j, k = i + 1, False
                while j < n and s[j] != '\n' and (k or s[j] != '/'):
                    if s[j] == '\\': j += 1
                    elif s[j] == '[': k = True
                    elif s[j] == ']': k = False
                    j += 1
                out.append(s[i:j + 1]); i = j + 1
            else:
                out.append(c); i += 1
        elif yigin and c == '{':
            yigin[-1] += 1; out.append(c); i += 1
        elif yigin and c == '}':
            out.append(c); i += 1
            if yigin[-1] == 0:
                yigin.pop(); i = sablon(i)
            else:
                yigin[-1] -= 1
        else:
            out.append(c); i += 1
    return re.sub(r'\n(?:[ \t]*\n)+', '\n', re.sub(r'[ \t]+\n', '\n', ''.join(out)))


def html_temizle(s):
    parca = re.split(r'(?is)(<script\b[^>]*>.*?</script>|<style\b[^>]*>.*?</style>)', s)
    for i, p in enumerate(parca):
        if i % 2 == 0:
            parca[i] = re.sub(r'(?s)<!--.*?-->', '', p)
        else:
            m = re.match(r'(?is)(<(script|style)\b[^>]*>)(.*)(</\2>)$', p)
            ic = js_temizle(m[3]) if m[2].lower() == 'script' else re.sub(r'(?s)/\*.*?\*/', '', m[3])
            parca[i] = m[1] + ic + m[4]
    return ''.join(parca)


DEGIS = {
    'windows/hepsiburada_cek.py': [(r"DOGRULANMIS_ESKI = \{[^}]*\}", "DOGRULANMIS_ESKI = set()"),
                                   (r"BEKLEYEN_EK = \{[^}]*\}", "BEKLEYEN_EK = set()")],
    'windows/pazarama_cek.py': [(r"DIA_KESILMIS = \{[^}]*\}", "DIA_KESILMIS = {}"), (r"DIA_YOK = \{[^}]*\}", "DIA_YOK = set()")],
    'windows/trendyol_fatura.py': [(r"BIZIM_VKN = '\d+'", "BIZIM_VKN = '0000000000'")],
    'windows/site_komut.py': [(r"örn\. 4005280751", "örn. 4000000000")],
    'kaynak_mac/kayitlar_sitesi/index.html': [(r"var ad = \['Nadezhda[^\]]*\]",
        "var ad = ['Örnek Müşteri A', 'Örnek Müşteri B', 'Örnek Müşteri C', 'Örnek Müşteri D']"),
        (r"120\.03\.1209\d", "120.03.00000")],
}


def degistir(f, ham):
    for d, y in DEGIS.get(f, []):
        s, n = re.subn(d, lambda m: y, ham.decode('utf-8'))
        assert n, (f, d)
        ham = s.encode('utf-8')
    if f.endswith(('.py', '.pyw')):
        compile(ham, f, 'exec')
    return ham


dosyalar = [f for f in subprocess.run([GIT, '-C', KAYNAK, 'ls-files'], capture_output=True, text=True,
                                      encoding='utf-8').stdout.split('\n') if f]
for f in dosyalar:
    ham = open(os.path.join(KAYNAK, f), 'rb').read()
    u = os.path.splitext(f)[1].lower()
    if u in ('.py', '.pyw', '.js', '.html'):
        s = ham.decode('utf-8-sig').replace('\r\n', '\n')
        y = py_temizle(s) if u in ('.py', '.pyw') else js_temizle(s) if u == '.js' else html_temizle(s)
        if u in ('.py', '.pyw'):
            compile(y, f, 'exec')
        ham = y.encode('utf-8')
    ham = degistir(f, ham)
    h = os.path.join(HEDEF, f)
    os.makedirs(os.path.dirname(h), exist_ok=True)
    open(h, 'wb').write(ham)
print(len(dosyalar), 'dosya yazıldı')
