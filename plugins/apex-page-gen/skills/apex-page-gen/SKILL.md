---
name: apex-page-gen
description: Build Oracle APEX pages with Python generators that write APEX 24.2 import files (page_NNNNN_<timestamp>.sql, application shell, update scripts), plus pagecheck.py (import-structure check, rules G1-G24) and lessons.md (every generator mistake seen on a real install, with its fix). Use when creating or changing an APEX page, region, report, form, dialog, menu entry or shared component through a generator; when starting a generator for an app; when a generated page fails to import (PLS-00201 / PLS-00306 / PLS-00703 / ORA-00001 / ORA-02291) or fails to open after import (ORA-01403); and whenever a new kind of generator mistake turns up, to add it as a lesson.
---

# apex-page-gen: build APEX pages with a generator

Instead of clicking pages together in App Builder, a Python **generator** writes each page as an APEX import file:
the same `wwv_flow_imp_page.create_...` calls an APEX export contains. You install the file in SQL Developer or
SQLcl. A generator is reproducible, reviewable in git, and keeps every version of every page, so any change can be
reverted by installing the previous file.

This skill is the method and its memory: **every time a generated page fails to import or to open, the cause becomes
a lesson in `lessons.md`** (section 6).

Files in this skill's folder (the base directory shown when the skill loads):

| File | What it is |
|---|---|
| `SKILL.md` | this method |
| `lessons.md` | every known generator mistake: what it looked like, the cause, the fix |
| `pagecheck.py` | checks generated import files for the G mistakes: `python -I pagecheck.py <files or folders>` |
| `app_check.sql` | after an install or an upgrade: APEX compiles the code of every page against the real tables: `@app_check.sql <app>` |
| `pagecheck_test.py` | its test cases: `python -I pagecheck_test.py` |
| `features/README.md` | native 24.2 features worth suggesting (workflows, approvals, search, automations, e-mail templates, data loads ...): what each replaces, where Oracle's working example is |
| `features/workflow_and_tasks.md`, `features/other_features.md` | how to generate them, with calls taken from Oracle's 24.2 sample apps |
| `sample_calls.py` | prints real 24.2 calls from Oracle's sample apps: `python -I sample_calls.py --setup` once, then `python -I sample_calls.py "<regex>" [--app name] [--params]` |

## 1. Pick the kind of generator

- **A new app**: one generator file that builds the application shell (create_flow, authentication, authorization
  schemes, navigation, theme, static files) and every page, each page in a `page_N()` function. New authorization
  schemes and menu entries go at the **end** of their lists, so ids already installed never move.
- **An app that already has a generator**: read its newest generator and helper library, and continue them. Never
  start a second style in the same app.
- **A live app built in App Builder**: a per-page generator (`gen_page_NNNNN_<timestamp>.py`) that writes the whole
  page, refers to existing components by their **live ids** read from the APEX views (lesson L1), and gives new
  components ids from a free block. Start from an export of the page as it is now, so nothing on it is lost.

Folder layout used by the method (one folder per app):

```
<SCHEMA>/App<id>/
  pages/
    _generator/gen_..._<timestamp>.py    a new dated copy per change; never edited after it has been run
    page_NNNNN_<YYYYMMDD_HHMM>.sql       one import file per page per version; never overwritten
    page_NNNNN_versions.md               newest first: what changed, Install and Revert lines
  scripts/   files/   docs/   export/
```

## 2. The file a generator writes

Every page file is one import, in this order:

1. `set define off verify off feedback off`, `whenever sqlerror exit sql.sqlcode rollback`, a header comment (app,
   what the page is, the generator's file name, "do not edit by hand", how to install).
2. `apex_application_install.set_workspace_id / set_application_id / set_schema`, then
   `wwv_flow_imp.import_begin(p_version_yyyy_mm_dd=>'2024.11.30', p_release=>'24.2.4', ... p_default_id_offset=>0)`.
   Take the version and release from the app's latest export when it differs.
3. `wwv_flow_imp_page.remove_page(...)` (G6), then `component_begin`, `create_page`, its regions, items, buttons,
   processes, validations, branches, dynamic actions, `component_end`.
4. `wwv_flow_imp.import_end(...)`, `commit`.

A minimal helper core (the rest of a library is built from these):

```python
def q(text):
    """A SQL literal; text over several lines becomes wwv_flow_string.join(...) as APEX exports it."""
    lines = str(text).strip('\n').split('\n')
    if len(lines) == 1:
        return "'" + lines[0].replace("'", "''") + "'"
    return ('wwv_flow_string.join(wwv_flow_t_varchar2(\n'
            + ',\n'.join("'" + l.replace("'", "''") + "'" for l in lines) + '))')

def call(proc, **kw):
    """proc( p_a=>.., p_b=>.. ); in APEX export layout; None values are left out."""
    items = [(k, v) for k, v in kw.items() if v is not None]
    s = f'{proc}(\n {items[0][0]}=>{items[0][1]}\n'
    s += ''.join(f',{k}=>{v}\n' for k, v in items[1:])
    return s + ');\n'

def wid(n):
    return f'wwv_flow_imp.id({n})'

def attrs(*pairs):
    """Plug-in attributes, as 24.2 exports them."""
    body = ',\n'.join(f"  '{k}', '{v}'" for k, v in pairs)
    return f'wwv_flow_t_plugin_attributes(wwv_flow_t_varchar2(\n{body})).to_clob'

_next = [0]
def start_page(app, page):
    """Ids 7 <app> <page> nnnnnn: each page has its own block, so pages never share an id."""
    _next[0] = 7_000_000_000_000_000 + app * 1_000_000_000_000 + page * 1_000_000

def new_id():
    _next[0] += 1
    return _next[0]
```

Building rules that keep imports clean:
- Every component is built by `call()`. Never type a parameter line as text (G1, G2).
- Every value goes through `q()` (L3).
- With offset 0, `wwv_flow_imp.id(n)` is `n` (L1). Shared components get their own block (e.g. page 900).
- Parameter names: copy them from an APEX export of the same kind of component, not from memory (G3).
- An interactive report is one block: region, worksheet, columns, saved report (G4).
- Page aliases are unique in the app (G5).
- Universal Theme 42 template ids are the same in every 24.2 app; take them once from an export
  (page templates Standard / Modal Dialog / Login, region templates Standard / Blank / Buttons Container, button,
  field labels Optional / Required). An app's own templates come from `apex_application_templates`.
- Useful helpers to grow: `region`, `html_region`, `plsql_region`, `form_region`, `buttons_region`, `ir` (interactive
  report with columns and default report), items (`text`, `textarea`, `number`, `date`, `select`, `popup`, `pills`
  radio group, `switch`, `display`, `hidden`), `button` / `link_button` / `dialog_buttons`, `process` / `plsql` /
  `form_init` / `form_dml` / `close_dialog`, `validation`, `branch`, dynamic actions (`cancel_da`, `show_when`), and
  `refresh_after_dialog` (a list page refreshes its reports when a dialog closes, L9).
- Code inside components (region PL/SQL, processes, conditions, validations, queries) gets a header comment and a
  comment per step, and is checked with a PL/SQL linter if you have one: the import does not compile it, so a
  mistake there shows only when the page runs.

## 3. Facts from the live app (read only)

```sql
select page_id, page_name, page_alias, page_template, authorization_scheme from apex_application_pages
 where application_id = :app and page_id = :page;
select region_id, region_name, source_type from apex_application_page_regions where application_id = :app and page_id = :page;
select item_id, item_name from apex_application_page_items where application_id = :app and page_id = :page;
select authorization_scheme_id, authorization_scheme_name from apex_application_authorization where application_id = :app;
select list_id, list_name from apex_application_lists where application_id = :app;
select template_id, template_name, template_type from apex_application_templates where application_id = :app;
select page_alias, page_id from apex_application_pages where application_id = :app and page_alias is not null;  -- G5
select workspace_id from apex_workspaces where workspace = :workspace;
```

Run every query the page will use against real data before handing the page over.

## 4. Run, check, hand over

0. **The version comes first.** Ask the database the files go to (`select version_no from apex_release`), never a note or your memory, and give it to
   pagecheck (`--apex 24.2.4`). In a script, look whether a feature is there instead of comparing numbers. A test this version does not have is
   reported as skipped, never counted as passed.
1. Copy the newest generator to `gen_..._<timestamp>.py` and make the change there; its docstring says what changed
   and why. Run it with `python -I`. It refuses to overwrite an existing file.
2. Check every file it wrote and fix every finding in the **generator** (never hand-edit output), then regenerate:
   `python -I <this skill's folder>/pagecheck.py <files or the app's pages folder>`. On a folder it checks the newest
   version of every page together (G5 aliases).
3. Add the version to `page_NNNNN_versions.md` (newest first, Install and Revert lines) and to the project's changelog.
4. Hand over the install list: one `@` line per file with its full path, in order (database objects, then the shell
   if it changed, then the pages). SQL Developer does not resolve relative `@` paths against the script's folder.
5. After installing, run `@app_check.sql <app>` and compare with the list from before (old pages have old faults). Then open the page and check the activity log:
   `select view_date, page_id, error_message from apex_workspace_activity_log where application_id = :app and
   error_message is not null order by view_date desc`.

## 4b. Suggest better native features, then build them from Oracle's samples

Before building a page, check `features/README.md`: if the page does by hand what a native APEX 24.2 feature does
(a status column moved along by Approve / Reject buttons → human tasks and a workflow; a LIKE search → Search region;
a scheduler job that loops over rows → automation; HTML e-mail built in PL/SQL → e-mail template; a shuttle →
Combobox / Select Many ...), suggest it in one or two lines with what it gains, and build it only if the user agrees.
Use 24.2 features only (Oracle's samples on branch 24.2, not later branches). Copy every call from the samples with
`sample_calls.py` (never from memory, G3); ids stay plain numbers in your own blocks (L1) and shared components run
in REPLACE mode (L2).

## 4c. A custom component: reuse before building

Before making a template component, plug-in or other custom piece, look in this order, and say in one or two lines what
was found:
1. **APEX itself:** a native 24.2 component or theme template component (`features/README.md`, the samples).
2. **Ours:** `template_components/` (Row Actions, Progress Steps).
3. **apex.world:** https://apex.world/ords/f?p=100:700, Plug-ins, Filters: pick the plug-in type (Template Component,
   Region, Item, Dynamic Action), then Report View, which lists them all with a GitHub link. Check:
   the licence (MIT or similar; none means no reuse), the APEX version (24.2 or lower; many new ones need 26.x), whether
   it works where it is needed (`p_supported_component_types` PARTIAL for a report column), the last update, and what
   its PL/SQL and JavaScript do (calls to other sites, SQL built from input). Read it before it is installed.
4. **Build our own** only when nothing fits; a good idea from 3 may still be used, with credit and its licence notice.

A reused plug-in is installed from the author's file, unchanged, after the app owner agrees; note its name, version, licence and link
in the app's reference doc. A new component of ours goes in `template_components/`, so every app can have it.

Looked at so far (19 Dec 2026): *Simple Menu Popup* 1.0 (domi089, MIT, 2023): a native menu in a report column, no icons
beside it; it showed that a partial can hold native actions, which Row Actions now uses. *Pretius Button Builder* 23.2.2
(MIT, 2024): one styled button per column, no menu. No stepper among the 50 newest of 52 template components
(*Vertical Timeline* 1.1 is the nearest, not read).

## 5. Lessons at a glance (details and fixes in `lessons.md`)

| # | The mistake | Fails with |
|---|---|---|
| G1 | `p_x='...'` (no `>`) | PLS-00201 at import |
| G2 | the same parameter twice in a call | PLS-00703 at import |
| G3 | `p_page_template` in create_page (it is `p_step_template`) | PLS-00306 at import |
| G4 | a region between an IR region and its worksheet | page will not open, ORA-01403 |
| G5 | two pages with one alias | ORA-00001 at import |
| G6 | create_page without remove_page | ORA-00001 when the page exists |
| G7 | an apostrophe in a `--` comment of a query that a faceted search / smart filter filters (precaution) | a scan of the query can misread it |
| G8 | `FETCH FIRST` (with its ORDER BY) inside a query that a faceted search / smart filter filters | ORA-00907 "for Search" |
| G9 | a map layer's value column (`p_fill_value_column`) not in the map region's own query | ORA-00904 on the map |
| L1 | `wwv_flow_imp.id()` expected to add an offset in a live app | replaced another app's component |
| L2 | shared component created again without REPLACE / remove | ORA-00001 (lists, app items) |
| L3 | page files patched by text edits (apostrophes) | import fails |
| L4 | app settings changed without a full install | ORA-02291 GLOBAL_PAGE_FK, rolled back |
| L5 | theme style set without an APEX session | ORA-20987 |
| L6 | a region / LOV query starting with a comment | read as PL/SQL, PLS-00428 |
| L7-L9 | timestamped files and logs; persistent sign-in; dialogs refresh their opener | practice |
| L10 | page `protection_level` 'U' taken for Unrestricted (it is No Arguments; Unrestricted is 'N') | session state protection violation on a link |

## 6. Keep it learning

When a generated page fails to import or to open:

1. Find the cause in the generator, fix it there (a new dated copy), regenerate, re-check.
2. Add the lesson to `lessons.md` (template at its end): what was seen, the cause, the fix.
3. If a static check can catch it, make it a G rule in `pagecheck.py`, with cases in `pagecheck_test.py` (one caught,
   the look-alikes not); run the tests, then pagecheck on every app's pages folder to find false findings.
4. Update the table in section 5.

Found a lesson that would help others? Open an issue or pull request on the repository this skill came from.
