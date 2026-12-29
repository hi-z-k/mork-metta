from pathlib import Path
import re
import subprocess

root = Path.cwd()
base = 'upstream/WAM-core'
layers = ['mork-backend', 'prolog-bridge', 'python-bridge', 'query-execution',
          'startup-and-loading', 'golden-regressions']

def git(*args, cwd=root, stdin=None):
    return subprocess.check_output(['git', *args], cwd=cwd, text=True, input=stdin).strip()

def remove_test_items(src):
    lines = src.splitlines()
    while True:
        start = next((i for i, line in enumerate(lines) if line.strip() == '#[cfg(test)]'), None)
        if start is None:
            return '\n'.join(lines).rstrip() + '\n'
        indent = lines[start].split('#', 1)[0]
        item = start + 1
        while lines[item].startswith(indent + '#['):
            item += 1
        declaration = lines[item].strip()
        if declaration.endswith(';'):
            end = item
        else:
            assert re.match(r'(mod|enum|fn|pub\(super\) fn) ', declaration), declaration
            end = next(i for i in range(item + 1, len(lines)) if lines[i] == indent + '}')
        while start > 0 and lines[start - 1].startswith(indent + '///'):
            start -= 1
        if end + 1 < len(lines) and not lines[end + 1].strip():
            end += 1
        if start > 0 and end + 1 < len(lines) and lines[end + 1] == indent[:-4] + '}' and not lines[start-1]:
            start -= 1
        del lines[start:end + 1]

worktrees = {}
for entry in git('worktree', 'list', '--porcelain').split('\n\n'):
    fields = dict(line.split(' ', 1) for line in entry.splitlines() if ' ' in line)
    if 'branch' in fields:
        worktrees[fields['branch']] = Path(fields['worktree'])

parent = git('rev-parse', base)
mapping = []
for number, layer in enumerate(layers, 1):
    branch = 'feat/wam-' + layer
    old = git('rev-parse', 'origin/' + branch)
    directory = worktrees['refs/heads/' + branch]
    assert not git('status', '--porcelain', cwd=directory), directory
    assert git('rev-parse', 'HEAD', cwd=directory) == old
    git('switch', '--detach', old, cwd=directory)
    paths = git('diff', '--name-only', base, old).splitlines()
    keep = {'Cargo.toml', 'Cargo.lock', 'src/lib.rs', 'src/parser.rs'}
    if number >= 2:
        keep.add('lib/lib_zar.pl')
    if number >= 3:
        keep.add('src/eval/python.rs')
    if number >= 5:
        keep.add('src/space/core.rs')
    if number == 6:
        keep.update(p for p in paths if p.startswith('tests/') and not p.endswith('.md'))
        keep.add('examples/nilbc.metta')
    keep.update(p for p in paths if p.startswith('src/wam/') and
                (number == 6 or not p.endswith('_tests.rs')))
    git('restore', '--source=' + base, '--staged', '--worktree', '--',
        *(p for p in paths if p not in keep), cwd=directory)
    lib = git('show', base + ':src/lib.rs') + '\n'
    (directory / 'src/lib.rs').write_text(lib.replace(
        'pub mod trace;\n', 'pub mod trace;\n#[cfg(feature = "wam")]\npub mod wam;\n', 1))
    if number < 6:
        for path in (directory / 'src/wam').glob('*.rs'):
            path.write_text(remove_test_items(path.read_text()))
    git('add', '-u', cwd=directory)
    tree = git('write-tree', cwd=directory)
    subject = git('log', '-1', '--format=%s', old)
    new = git('commit-tree', tree, '-p', parent, '-m', subject)
    git('switch', '--detach', new, cwd=directory)
    assert not git('status', '--porcelain', cwd=directory)
    mapping.append(f'{number}\t{branch}\t{old}\t{new}\t{directory}')
    parent = new
    print(mapping[-1], flush=True)
    (root / '.scratch/native-wam-core/run/pr-stack/code-only-heads.tsv').write_text(
        '\n'.join(mapping) + '\n')
