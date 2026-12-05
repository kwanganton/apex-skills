"""
pagecheck.py: the structural check for generated APEX page files (apex-page-gen skill, 5 Dec 2026).

What:  reads APEX import files (page_NNNNN_<TS>.sql, shell and component files: wwv_flow_imp... calls) and reports the
       import mistakes a generator has made before (lessons.md, G-numbers). a PL/SQL linter checks the code *inside*
       the components; this checks the *calls themselves*, which fail at import (the run rolls back) or leave a page
       that will not open.
Who:   run by hand (or by Claude) on every generated page file before handing it over.
Usage: python -I pagecheck.py <files or folders> [--all-versions]
       A folder is read recursively; by default only the newest version of each page_NNNNN_*.sql in it is checked
       (the older versions are history and may hold mistakes fixed later). --all-versions checks every file.
Output: one line per finding, "RULE  file  component: message", then "N file(s) checked: clean" or the count.
       Exit 1 when there is a finding.

Rules (each is a lesson in lessons.md):
  G1  a parameter written with "=" instead of "=>" (",p_plug_source='...'"): PLS-00201 at import.
  G2  the same parameter twice in one call (e.g. a second display condition): PLS-00703 at import.
  G3  create_page with p_page_template: the 24.2 import API calls it p_step_template (PLS-00306).
  G4  a component created between an interactive report region and its create_worksheet: the report loses its
      definition and the page fails to open (ORA-01403).
  G5  two pages with the same alias (among the newest version of each page checked together): ORA-00001 at import.
  G6  a page file without remove_page before create_page: ORA-00001 on the page when it already exists.
"""
import re
import sys
from pathlib import Path

CALL = re.compile(r'^(wwv_flow_imp(?:_page|_shared)?\.\w+)\s*\(\s*$', re.M)
PARAM = re.compile(r'^\s*,?\s*(p_\w+)\s*(=>|=)', re.M)


def strings_blanked(text):
    """The text with every '...' literal emptied (same length), so code inside literals is never read as calls."""
    return re.sub(r"'(?:[^']|'')*'", lambda m: "'" + ' ' * (len(m.group(0)) - 2) + "'", text)


def calls(text):
    """Yield (procedure, body, start) for every wwv_flow_imp* call laid out as APEX exports it:
    'proc(' on its own line, one parameter per line, ');' to close."""
    plain = strings_blanked(text)
    for m in CALL.finditer(plain):
        end = plain.find('\n);', m.end())
        if end < 0:
            continue
        yield m.group(1), plain[m.end():end], m.start(), text[m.end():end]


def name_of(body_orig):
    """A readable name for the component: its name / button / item / alias parameter, if any."""
    m = re.search(r"p_(?:name|plug_name|button_name|process_name|validation_name|db_column_name)=>'((?:[^']|'')*)'",
                  body_orig)
    return f'"{m.group(1)}"' if m else ''


def check_file(path, text):
    findings = []
    seen_page_alias = None
    previous = []                                  # (proc, body) of the calls so far, for G4
    for proc, body, start, body_orig in calls(text):
        comp = f'{proc.split(".")[-1]} {name_of(body_orig)}'.strip()
        params = PARAM.findall(body)
        # G1: "p_x=" without ">" (a "=" inside a value is blanked out, so this is a parameter line)
        for p, op in params:
            if op == '=':
                findings.append(('G1', comp, f'{p}= without > (write {p}=>)'))
        # G2: a parameter twice
        names = [p for p, _ in params]
        for p in sorted({p for p in names if names.count(p) > 1}):
            findings.append(('G2', comp, f'{p} appears {names.count(p)} times'))
        # G3: the page template parameter's name
        if proc.endswith('create_page') and 'p_page_template' in names:
            findings.append(('G3', comp, 'p_page_template is not a parameter of create_page: use p_step_template'))
        if proc.endswith('create_page'):
            m = re.search(r"p_alias=>'((?:[^']|'')*)'", body_orig)
            if m:
                seen_page_alias = m.group(1).upper()
        # G4: create_worksheet must follow its NATIVE_IR region directly (columns and reports follow the worksheet)
        if proc.endswith('create_worksheet'):
            last_plug = next((i for i in range(len(previous) - 1, -1, -1)
                              if previous[i][0].endswith('create_page_plug')), None)
            if last_plug is None or "NATIVE_IR" not in previous[last_plug][2]:
                findings.append(('G4', comp, 'the region just before it is not an interactive report (was a region put between the report and its worksheet?)'))
            elif last_plug != len(previous) - 1:
                between = previous[-1][0].split('.')[-1]
                findings.append(('G4', comp, f'{between} sits between the interactive report region and its worksheet'))
        previous.append((proc, body, body_orig))
    # G6: a page file must remove the page before creating it
    if re.search(r'wwv_flow_imp_page\.create_page\s*\(', text) and 'remove_page' not in text:
        findings.append(('G6', 'create_page', 'no wwv_flow_imp_page.remove_page before create_page'))
    return findings, seen_page_alias


def newest_pages(folder):
    """The files to check in a folder: the newest page_NNNNN_*.sql of each page, plus every other .sql."""
    out, newest = [], {}
    for p in sorted(folder.rglob('*.sql')):
        m = re.match(r'(page_\d{5})_\d{8}_\d{4}\.sql$', p.name)
        if m:
            key = (p.parent, m.group(1))
            if key not in newest or p.name > newest[key].name:
                newest[key] = p
        elif 'wwv_flow_imp' in p.read_text(encoding='utf-8', errors='replace'):
            out.append(p)
    return out + sorted(newest.values())


def main(argv):
    all_versions = '--all-versions' in argv
    args = [a for a in argv if not a.startswith('--')]
    if not args:
        print(__doc__)
        return 2
    files = []
    for a in args:
        p = Path(a)
        if p.is_dir():
            files += sorted(p.rglob('*.sql')) if all_versions else newest_pages(p)
        elif p.exists():
            files.append(p)
        else:
            print(f'E0  {p}  file not found')
            return 1
    total, aliases = 0, {}
    for f in files:
        text = f.read_text(encoding='utf-8', errors='replace')
        if 'wwv_flow_imp' not in text:
            continue
        findings, alias = check_file(f, text)
        if alias:
            aliases.setdefault((f.parent, alias), []).append(f)
        for rule, comp, msg in findings:
            print(f'{rule}  {f}  {comp}: {msg}')
        total += len(findings)
    # G5: the same alias on two different pages (only among the files checked together, newest versions)
    for (folder, alias), fs in aliases.items():
        pages = {re.match(r'(page_\d{5})', x.name).group(1) if re.match(r'page_\d{5}', x.name) else x.name for x in fs}
        if len(pages) > 1:
            print(f'G5  {folder}  alias {alias}: used by {", ".join(sorted(pages))}')
            total += 1
    n = len(files)
    print(f'{n} file(s) checked: ' + ('clean' if total == 0 else f'{total} finding(s)'))
    return 1 if total else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
