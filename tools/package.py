"""Create a reproducible, disabled launcher package from a closed file list."""
import ast
from hashlib import sha256
from json import loads
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

root = Path(__file__).resolve().parents[1]
launcher = loads((root / 'evejs-launcher.mod.json').read_text())
reverie = loads((root / 'reverie.json').read_text())
assert launcher['id'] == reverie['id'] == 'local-ibis-slot-sync'
assert launcher['supportedBackends'] == ['docker']
assert loads((root / "defs/slots.json").read_text())["count"] == 24
assert not (root / "loader.js").exists()
files = ('evejs-launcher.mod.json', 'reverie.json', 'loader.js.disabled',
         'evejs-launcher.settings-layout.json', 'defs/classes.json', 'defs/config.json', 'defs/policy.js', 'defs/slots.json', 'defs/layer.js', 'server/index.js', 'server/rollback.cjs', 'client/scripts/slots.py', 'client/scripts/mounts.py', 'client/scripts/attributes.py', 'server/attributes.js', 'README.md', 'LICENSE', 'NOTICE.md')
assert reverie['client']['scripts'] == ['client/scripts/slots.py', 'client/scripts/mounts.py', 'client/scripts/attributes.py']
archive = root.parent / ('EvEJS_Ship_Fitting_Customizer_v%s-beta.zip' % launcher['version'])
def payload(path):
    if path.suffix!='.py':
        return path.read_bytes()
    # Reverie joins all login scripts and client data into one 256 KiB source.
    # Reduce indentation in the distribution only. Keep all literals intact.
    source=path.read_text(encoding='ascii')
    lines=[]
    for line in source.splitlines():
        body=line.lstrip(' ')
        if body and not body.startswith('#'):
            lines.append(' '*((len(line)-len(body))//2)+body)
    compact='\n'.join(lines)+'\n'
    assert ast.dump(ast.parse(source))==ast.dump(ast.parse(compact)),path
    return compact.encode('ascii')

with ZipFile(archive, 'w') as output:
    for name in files:
        path = root / name
        assert path.resolve().is_relative_to(root) and path.is_file()
        entry = ZipInfo(name)
        entry.external_attr = 0o100644 << 16
        output.writestr(entry, payload(path), compress_type=ZIP_DEFLATED)
with ZipFile(archive) as check:
    assert check.testzip() is None and check.namelist() == list(files)
    for name in files:
        assert check.read(name) == payload(root / name)
print(sha256(archive.read_bytes()).hexdigest(), archive.name)
