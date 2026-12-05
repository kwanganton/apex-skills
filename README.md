# apex-page-gen

A Claude Code plugin with one skill: building **Oracle APEX** pages with Python generators instead of clicking them
together in App Builder. A generator writes each page as an APEX 24.2 import file (the same `wwv_flow_imp_page` calls
an export contains), so pages are reproducible, reviewable in git, and every version can be reinstalled.

The skill gives Claude:

- **The method**: which kind of generator to use (new app, existing generator, or a live App Builder app), the
  layout of an import file, a minimal helper core, the APEX views to read ids and aliases from, and the run / check /
  install steps.
- **`lessons.md`**: every generator mistake met on real installs (import failures, pages that would not open), each
  with the error you see, the cause and the fix.
- **`pagecheck.py`**: a static check for the import-structure mistakes (rules G1-G6), with tests.

## Install

In Claude Code:

```
/plugin marketplace add kwanganton/apex-page-gen
/plugin install apex-page-gen@apex-page-gen
```

Updates arrive with `/plugin marketplace update apex-page-gen` (or automatically, if auto-update is on for the
marketplace).

Without the plugin system: copy `plugins/apex-page-gen/skills/apex-page-gen` to `~/.claude/skills/apex-page-gen`.

## Use pagecheck on its own

Needs Python 3.8+, no packages.

```
python -I pagecheck.py path/to/App100/pages          # newest version of each page, plus other import files
python -I pagecheck.py page_00010_20261205_0900.sql  # one file
python -I pagecheck.py --all-versions path/to/pages  # every version
python -I pagecheck_test.py                          # its tests
```

| Rule | The mistake | Fails with |
|---|---|---|
| G1 | `p_x='...'` (no `>`) | PLS-00201 at import |
| G2 | the same parameter twice in a call | PLS-00703 at import |
| G3 | `p_page_template` in create_page (it is `p_step_template`) | PLS-00306 at import |
| G4 | a region between an interactive report region and its worksheet | page will not open, ORA-01403 |
| G5 | two pages with one alias | ORA-00001 at import |
| G6 | create_page without remove_page | ORA-00001 when the page exists |

## Contributing

Met a new way for a generated page to fail? Open an issue with the error, the call that caused it and the fix, or a
pull request adding the lesson (and, if it can be checked statically, a rule and test cases).

Tested with APEX 24.2. MIT licence.
