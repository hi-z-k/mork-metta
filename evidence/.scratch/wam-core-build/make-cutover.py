from difflib import unified_diff
from pathlib import Path
import re
import subprocess
import sys

root = Path('/home/hi-z-k/Projects/mork-metta-wam-integration')
rev = sys.argv[1]
assert re.fullmatch(r'[0-9a-f]{40}', rev)
url = 'https://github.com/hi-z-k/WAM-Core.git'
hunks = []
def edit(name, rewrite, delete=False):
    old = (root / name).read_text()
    new = rewrite(old)
    assert new != old, name
    hunks.extend(unified_diff(old.splitlines(True), new.splitlines(True),
                             f'a/{name}', '/dev/null' if delete else f'b/{name}'))

edit('Cargo.toml', lambda s: s.replace(
    'wam = ["dep:scryer-prolog"]', 'wam = ["dep:wam-core"]').replace(
    '    # Local WAM-Core revision under integration testing.\n'
    '    scryer-prolog = { package = "wam-core", path = "../WAM-Core", optional = true }',
    f'    wam-core = {{ git = "{url}", rev = "{rev}", optional = true }}'))
edit('Cargo.lock', lambda s: s.replace(
    ' "wam-core",\n "thiserror 2.0.18",', ' "thiserror 2.0.18",\n "wam-core",').replace(
    'name = "wam-core"\nversion = "0.10.0"\n',
    f'name = "wam-core"\nversion = "0.10.0"\nsource = "git+{url}?rev={rev}#{rev}"\n'))
for path in ('src/wam/lower.rs', 'src/wam/mod.rs', 'src/wam/mork_space.rs',
             'tests/wam_smoke.rs', 'tests/wam_install.rs', 'tests/wam_perf_probe.rs'):
    edit(path, lambda s: s.replace('scryer_prolog::', 'wam_core::')
         .replace('embed the Scryer WAM', 'embed WAM-Core'))
patches = subprocess.check_output(
    ['git', 'ls-files', 'patches/scryer'], cwd=root, text=True).splitlines()
assert len(patches) == 7
for path in ['scripts/setup-scryer.sh', 'scripts/scryer-pin.txt', *patches]:
    edit(path, lambda _: '', delete=True)
Path(__file__).with_name('T05-cutover.patch').write_text(''.join(hunks))
