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
- **`pagecheck.py`**: a static check for the import-structure mistakes (rules G1-G15), with tests.
- **`features/`**: native APEX 24.2 features that hand-built apps often miss (workflows, approvals and the task
  inbox, search, automations, e-mail templates, data loads, background processing, actions menus, Combobox ...):
  when to suggest each one, what it replaces, and how to generate it, with calls taken from Oracle's 24.2 sample
  apps.
- **`sample_calls.py`**: prints real 24.2 import calls from Oracle's sample apps (github.com/oracle/apex, branch
  24.2), so parameter names are copied, not guessed. `python -I sample_calls.py --setup` clones and unpacks the
  samples once (needs git); then `python -I sample_calls.py "NATIVE_MANAGE_TASK" -n 1`.

## Install

In Claude Code:

```
/plugin marketplace add kwanganton/apex-skills
/plugin install apex-page-gen@apex-skills
```

Updates arrive with `/plugin marketplace update apex-skills` (or automatically, if auto-update is on for the
marketplace).

Without the plugin system: copy `skills/apex-page-gen` (in this folder) to `~/.claude/skills/apex-page-gen`.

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
| G7 | an apostrophe in a `--` comment of a query that a faceted search / smart filter filters (precaution) | a scan of the query can misread it |
| G8 | `FETCH FIRST` (with its ORDER BY) inside a query that a faceted search / smart filter filters | ORA-00907 "for Search" |
| G9 | a map layer's value column (`p_fill_value_column`) not in the map region's own query | ORA-00904 on the map |

## Contributing

Met a new way for a generated page to fail? Open an issue with the error, the call that caused it and the fix, or a
pull request adding the lesson (and, if it can be checked statically, a rule and test cases).

Tested with APEX 24.2. MIT licence.
