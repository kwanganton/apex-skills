"""sample_calls.py - print real APEX 24.2 import calls from Oracle's sample apps, to copy parameter names from (rule G3).

What it does: searches the unpacked split exports of Oracle's 24.2 sample / starter / utility apps (a local clone
of github.com/oracle/apex, branch 24.2) for import calls (wwv_flow_imp_page.create_... /
wwv_flow_imp_shared.create_...) and prints the ones that match, with the file each came from. With --setup it makes
that clone first.

Inputs (command line):
  pattern        regex matched against the whole call text, e.g. NATIVE_WORKFLOW  or  create_search_config
  --app NAME     only apps whose folder name contains NAME (e.g. approvals)
  -n N           print at most N calls (default 2)
  --params       print only the union of parameter names seen across all matches (a quick signature)
  --root PATH    the clone (default: $APEX_SAMPLES, else ~/.claude/reference/oracle_apex_24.2)
  --setup        clone branch 24.2 into --root if it is not there (needs git), unpack every app's split-export zip
                 into <app>/split/, and write INDEX.md (the apps, from Oracle's manifest) and PAGES.md (every page)
Output: the calls on stdout. Called by hand (or by Claude) while writing a generator; see features/README.md.

Examples:  python -I sample_calls.py --setup
           python -I sample_calls.py "p_process_type=>'NATIVE_MANAGE_TASK'" -n 1
           python -I sample_calls.py "create_workflow_activity\\(" --params
"""
import argparse
import json
import os
import pathlib
import re
import subprocess
import sys
import zipfile

REPO = 'https://github.com/oracle/apex.git'
BRANCH = '24.2'
DEFAULT_ROOT = os.environ.get('APEX_SAMPLES') or str(pathlib.Path.home() / '.claude' / 'reference' / 'oracle_apex_24.2')
# one call = from "wwv_flow_imp_xxx.create_" to the ");" that closes it on its own line (APEX export layout)
CALL = re.compile(r"wwv_flow_imp(?:_page|_shared)?\.create_\w+\(.*?\n\);", re.S)


def setup(root):
    """Clone the 24.2 branch (shallow) when missing, unpack the split exports, write INDEX.md and PAGES.md."""
    # Step 1: the clone (read-only reference; nothing in it is ever run)
    if not (root / 'sample-apps').is_dir():
        root.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(['git', 'clone', '--depth', '1', '--branch', BRANCH, '--single-branch', REPO, str(root)],
                       check=True)
    # Step 2: each app's zip (split export) into <app>/split; extractall drops ../ and absolute paths
    for z in sorted(root.glob('*-apps/*/*.zip')):
        zipfile.ZipFile(z).extractall(z.parent / 'split')
    # Step 3: keep the unpacked files and our two lists out of the clone's git status
    exclude = root / '.git' / 'info' / 'exclude'
    if exclude.exists() and '*/*/split/' not in exclude.read_text(encoding='utf-8'):
        with exclude.open('a', encoding='utf-8') as f:
            f.write('\n*/*/split/\nINDEX.md\nPAGES.md\n')
    # Step 4: INDEX.md from Oracle's own manifest (name, version, description of every app and plug-in)
    manifest = json.loads((root / 'docs' / 'json' / 'manifest.json').read_text(encoding='utf-8'))
    titles = {'sampleApps': 'Sample apps (feature how-tos)', 'starterApps': 'Starter apps (full working apps)',
              'utilityApps': 'Utility apps', 'plugins': 'Plug-ins'}
    lines = [f'# Oracle APEX sample apps, branch {BRANCH}', '',
             'Each app folder: the single-file export, the split-export zip, and split/ (one file per page and '
             'shared component). PAGES.md lists every page.', '']
    for section, items in manifest.items():
        lines += [f'## {titles.get(section, section)}', '']
        for a in items:
            en = a.get('i18n', {}).get('en', {})
            name = en.get('name') or a.get('name') or a.get('internalName') or '?'
            rel = re.sub(r'^.*/tree/[^/]+/', '', a.get('url', ''))
            desc = (en.get('description') or a.get('description') or '').strip().replace('\n', ' ')
            lines.append(f"- **[{name}]({rel})** (v{a.get('version', '?')}) - {desc}")
        lines.append('')
    (root / 'INDEX.md').write_text('\n'.join(lines), encoding='utf-8')
    # Step 5: PAGES.md, every page's number and name with its split file, to grep for an example
    pages = [f'# Every page in the {BRANCH} sample apps', '']
    for app in sorted(root.glob('*-apps/*/split/*')):
        pages.append(f'## {app.parent.parent.parent.name}/{app.parent.parent.name} ({app.name})')
        for f in sorted(app.glob('application/pages/page_*.sql')):
            m = re.search(r",p_name=>'([^']*)'", f.read_text(encoding='utf-8', errors='replace'))
            pages.append(f"- {f.stem[5:]} {m.group(1) if m else ''} - `{f.relative_to(root).as_posix()}`")
        pages.append('')
    (root / 'PAGES.md').write_text('\n'.join(pages), encoding='utf-8')
    print(f'ready: {root} (INDEX.md, PAGES.md)')


def main():
    # Step 1: read the arguments
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('pattern', nargs='?')
    ap.add_argument('--app', default='')
    ap.add_argument('-n', type=int, default=2)
    ap.add_argument('--params', action='store_true')
    ap.add_argument('--root', default=DEFAULT_ROOT)
    ap.add_argument('--setup', action='store_true')
    a = ap.parse_args()
    root = pathlib.Path(a.root).expanduser()
    if a.setup:
        setup(root)
        if not a.pattern:
            return 0
    if not a.pattern:
        ap.error('give a pattern (or --setup)')
    if not any(root.glob('*-apps/*/split')):
        sys.exit(f'No unpacked samples at {root}: run  python -I sample_calls.py --setup')

    want = re.compile(a.pattern)
    shown, params = 0, {}
    # Step 2: walk every split export file of the chosen apps
    for f in sorted(root.glob('*-apps/*/split/**/*.sql')):
        app = f.relative_to(root).parts[1]
        if a.app and a.app.lower() not in app.lower():
            continue
        for c in CALL.findall(f.read_text(encoding='utf-8', errors='replace')):
            if not want.search(c):
                continue
            if a.params:
                # Step 3a: collect parameter names (and one sample value) instead of printing calls
                for name, val in re.findall(r"^[ ,](p_\w+)=>(.{0,60})", c, re.M):
                    params.setdefault(name, val.strip())
                continue
            # Step 3b: print the call with its source file
            print(f'-- {f.relative_to(root).as_posix()}\n{c}\n')
            shown += 1
            if shown >= a.n:
                return 0
    # Step 4: the signature, or say nothing matched
    if a.params:
        for k, v in params.items():
            print(f'{k:40s} e.g. {v}')
    elif shown == 0:
        print('no match')
    return 0


if __name__ == '__main__':
    sys.exit(main())
