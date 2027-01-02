"""
pagecheck.py: the structural check for generated APEX page files (apex-page-gen skill, 5 Dec 2026).

What:  reads APEX import files (page_NNNNN_<TS>.sql, shell and component files: wwv_flow_imp... calls) and reports the
       import mistakes a generator has made before (lessons.md, G-numbers). a PL/SQL linter checks the code *inside*
       the components; this checks the *calls themselves*, which fail at import (the run rolls back) or leave a page
       that will not open.
Who:   run by hand (or by Claude) on every generated page file before handing it over.
Usage: python -I pagecheck.py <files or folders> [--all-versions] [--apex <version>]
       --apex 24.2.4: the APEX version of the database the files go to; a file written for another release is reported (G24).
       The last line names the APEX release(s) the files were written for.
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
  G6  a page file without remove_page before create_page: ORA-00001 on the page when it already exists
      (not a whole-app install: it deletes the app first with wwv_flow_imp.remove_flow).
  G7  a -- comment with an odd number of quotes (an apostrophe: "the passenger's") in the query of a region that a
      faceted search or smart filter filters. A precaution: first suspected for the ORA-00907 of G8, but not its
      cause (removing the apostrophes did not help); kept because an unpaired quote is what such a scan can misread.
  G8  FETCH FIRST / NEXT (with an ORDER BY) inside the query of a region that a faceted search or smart filter
      filters: the search takes the inner ORDER BY for the end of the query, cuts it there and fails with ORA-00907
      missing right parenthesis ("Ajax call returned server error ... for Search").
  G9  a map layer's value column (p_fill_value_column: heat map weight, colour or extrusion) that is not in the
      map region's own SQL query: APEX 24.2 adds min / max of every layer's value column to the region's query, so
      the map fails with ORA-00904 "<COLUMN>": invalid identifier (seen 10 Dec 2026: the weight column of a heat map
      layer with its own query). A region that reads a table or view is not checked (its columns are not here).
  G10 the items of one region overflow a row of the 12-column grid: APEX lays a region's items out in order of
      p_item_sequence (not their order in the file), a row starting at each item without p_begin_on_new_line 'N',
      and stops the page with "Component X cannot be rendered as the grid settings for this component are invalid.
      It is set to be displayed at Column 10 with a Column Span of 6" (APP app 156 page 10, 12 Dec 2026: items
      moved into sections with widths that fit in file order, but one kept its old, larger sequence). Hidden items,
      items stacked in the same column (p_begin_on_new_field 'N') and rows with an automatic width are not summed.
  G11 a line of a multi-line text value (wwv_flow_string.join(wwv_flow_t_varchar2( ... ))) that is not one whole
      quoted string followed by "," or "))" (or by a next line starting ||', as APEX splits long strings): its closing quote is missing (e.g. a JavaScript line "var x = ''a'',"
      written without the export's own closing "'"), so the string runs on into the next line and the import fails
      with PLS-00103 (APP app 103 page 2 version 20261214_0857, caught by the parse check, 14 Dec 2026).
  G12 a region in REGION_POSITION_03 on a normal page that uses the app's default page template (no p_page_mode of a
      dialog, no p_step_template): 03 is the footer of a dialog (where dialog buttons go); the Standard page template
      has no such position, so the region and its buttons are never shown, with no error (APP app 127 page 54, 15 Dec
      2026: "where is the create btn"). Put the buttons region in the body, or in a position the template has.
  G13 a branch back to its own page (f?p=&APP_ID.:<this page>:...) that passes no item, on a page whose primary-key
      item is kept per request only (p_is_primary_key true, p_is_persistent 'N'): the key is gone after the redirect,
      so Create / Save open a blank new form (APP app 213 pages 131 / 141 / 151 / 171, 16 Dec 2026: "i still go
      to a new page when i click create or save"). Pass the key: f?p=&APP_ID.:131:&SESSION.::&DEBUG.::P131_ID:&P131_ID.
      Not flagged on a public page (a form without sign-in comes back empty on purpose, 2 Jan 2027).
      Not flagged when the page sets the key itself (":P180_ID := ..." or apex_util.set_session_state('P106_ID', ...)
      in a process: a one-record page such as the user's own profile).
  G14 a template component in a classic report column (create_report_columns with p_attributes, or a TMPL_ value in
      p_display_as): 24.2 has no p_attributes there (PLS-00306) and no native actions on such a column (19 Dec 2026,
      found in review). Use an interactive report or a Content Row region.
  G15 !STRIPHTML or !RAW inside a quoted attribute of a plug-in's template (title="#LABEL!STRIPHTML#"): neither removes
      quotes, so a typed value can add an event handler and run script (19 Dec 2026, found in review). Use !ATTR.
  G16 a region column of an APEX 26.1 file with p_session_state_data_type but no p_item_type, or the reverse: ORA-02290
      REGION_COL_SS at import, rolled back (19 Dec 2026). 24.2 exports do write it on a display column, so a call copied
      from a 24.2 sample fails on 26.1.
  G17 #NAME# in the report row template of a template component, where NAME is a column attribute (SESSION STATE VALUE):
      APEX prints it as it stands, with or without a filter (19 Dec 2026, on 26.1). Use it in the partial template.
  G18 a Dynamic Content region with no region template (p_plug_template missing or null): APEX's JavaScript finds no element with
      the region's id and stops with "Region element not found" (19 Dec 2026). Use Blank with Attributes.
  G19 an id that was a page item in the page's previous version (same folder) and now names another component: APEX
      keeps session state by item id, so sessions open across the install read another component's value (21 Dec 2026: an interactive grid took the old id of a hidden
      item and wrote its view, "...:GRID", into it; the page opened read only). Keep item ids; give a renamed or new
      item an id never used before.
  G20 a cascading list (p_lov_cascade_parent_items) with p_ajax_optimize_refresh 'Y' whose query handles a blank parent
      (nvl / coalesce / "is null" on the parent item): with Optimize Refresh on, APEX does not run the query while the
      parent is blank, so the list is empty in exactly that case (21 Dec 2026, caught in review: WSMD Location would have
      offered nothing on most contracts). Set it to 'N'.
  G21 an interactive report's column, saved report or condition (create_worksheet_*) created after another kind of
      component (item, button, dynamic action ...) instead of in the report's own block. These calls carry no
      worksheet id and attach to the worksheet created last, so they rely on nothing coming in between; APEX
      exports always keep them together right after create_worksheet (21 Dec 2026, caught in review: a user's saved
      report rebuilt at the end of a page file). Put them right after the report's other worksheet calls.
  G22 an import file (import_begin) that does not name its own target first: before import_begin it must call
      apex_application_install.clear_all, set_workspace_id, set_application_id, set_schema and set_offset(0). An import's
      target stays for the whole session, so the next file in the same worksheet can act on the app before it (lessons
      L12, L34, L58; 22 Dec 2026, caught in review: 23 sign-in pages of 17 workspaces to be run in one go). A plug-in file
      to share (Component Export with placeholder ids, for App Builder's Import) needs none.
  G23 a list of values (p_lov, p_list_of_values_query) whose query starts with a comment: APEX looks at the first word to
      tell a query from a PL/SQL function body, so it runs the query as PL/SQL and the page stops with PLS-00428 (lesson L6;
      29 Dec 2026: two lists of a page installed on 2 Dec, found by APEX's own code checker). Start with select or with.
  G24 only with --apex: the file was written for another APEX release than the database has. The version comes first: ask the
      database (select version_no from apex_release), then check. A file for an older release is refused after an upgrade,
      one for a newer release fails on parameters that are not there yet (29 Dec 2026, the move from 24.2 to 26.1).
  G25 an After Submit process that sends a file (apex_data_export.download, wpg_docload, apex_http.download, a call of a package's
      EXPORT or DOWNLOAD) on a page without p_reload_on_submit=>'A': APEX stops with "Downloads are not supported if the page
      attribute Reload on Submit is set to Only for Success" (lesson L113; 31 Dec 2026, caught in review).
  G27 (precaution) a JavaScript dynamic action over 4,000 characters: none that long is known to work (1 Jan 2027).
  G28 a page's own CSS sets the background of  body.t-PageBody  (the class named once): with a theme style that is light and dark, Oracle's dark
      page colour is the stronger rule since APEX 26.1 and the page turns dark brown (lesson L126; six public forms, 1 Jan 2027).
  G29 the primary key column of an interactive report with p_available_clientside=>'N' in a 26.1 file: APEX needs its value in the browser and
      refuses the import with ORA-02290 WWV_FLOW_WS_COL_AV_CLIENT_CK (lesson L137; APP app 174 page 9103, 1 Jan 2027).
  G30 a region with page items and no p_plug_item_display_point in a 26.1 file: APEX draws the region without its fields, no error (lesson L142).
  G26 an item (hidden or not) with p_use_cache_before_default=>'NO' and no source, that a Before Header process fills: APEX empties it when it
      draws the page, so the submit sends nothing (lesson L114; APP 27 Nov 2026, APP 31 Dec 2026).
"""
import re
import sys
from pathlib import Path

# parameters that always hold a SQL query (G7); p_plug_source / p_source count only in a query region (query_params)
G7_PARAMS = {'p_query', 'p_list_of_values_query', 'p_lov', 'p_plug_query'}


def query_params(proc, body_orig):
    """The parameters of this call that hold a SQL query: the fixed ones, plus p_plug_source in a region with
    p_query_type 'SQL' and p_source in a classic report region (create_report_region)."""
    params = set(G7_PARAMS)
    if re.search(r"p_query_type=>'SQL'", body_orig):
        params.add('p_plug_source')
    if proc.endswith('create_report_region'):
        params.add('p_source')
    return params
CALL = re.compile(r'^(wwv_flow_imp(?:_page|_shared)?\.\w+)\s*\(\s*$', re.M)
PARAM = re.compile(r'^\s*,?\s*(p_\w+)\s*(=>|=)', re.M)


def strings_blanked(text):
    """The text with every '...' literal and every -- comment emptied (same length), so code inside literals is never
    read as calls. Read as SQL*Plus does: an apostrophe inside a -- comment line (a header "the passenger's") does not
    open a literal; before 8 Dec 2026 it did, and the whole file was then skipped as "clean"."""
    out, i, n = list(text), 0, len(text)
    while i < n:
        if text[i] == "'":
            # a literal: blank up to its closing quote ('' inside is a quote)
            j = i + 1
            while j < n and not (text[j] == "'" and text[j + 1:j + 2] != "'"):
                j += 2 if text[j] == "'" else 1
            for k in range(i + 1, min(j, n)):
                if out[k] != '\n':
                    out[k] = ' '
            i = j + 1
        elif text.startswith('--', i):
            # a comment: blank to the end of the line
            j = text.find('\n', i)
            j = n if j < 0 else j
            for k in range(i, j):
                out[k] = ' '
            i = j
        else:
            i += 1
    return ''.join(out)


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


def odd_quote_comments(proc, body_orig):
    """G7 messages for one call: each text line of a query parameter (G7_PARAMS) whose -- comment holds an odd
    number of quotes. Lines are read as APEX exports them: 'text', inside wwv_flow_string.join, or one 'text'."""
    wanted = query_params(proc, body_orig)
    # 1. each query parameter's value as plain SQL: its export lines decoded and joined
    values, current = {}, None
    for line in body_orig.split('\n'):
        m = re.match(r"\s*,?\s*(p_\w+)\s*=>\s*", line)
        if m:
            # a new parameter starts; its value may follow on the same line
            current, line = m.group(1), line[m.end():]
            if line.startswith('wwv_flow_string.join('):
                continue
        line = line.strip()
        if current not in wanted or not line.startswith("'"):
            continue
        # the line's text: outer quotes and the trailing ',' / '))' taken off, doubled quotes made single
        values.setdefault(current, []).append(re.sub(r"'(\)\))?,?$", '', line[1:]).replace("''", "'"))
    # 2. read each value as SQL does (text in quotes, /* */ and -- comments) and test each -- comment
    out = []
    for param, lines in values.items():
        sql, i, n = '\n'.join(lines), 0, len('\n'.join(lines))
        while i < n:
            if sql[i] == "'":                                   # a text literal: skip to its closing quote
                j = sql.find("'", i + 1)
                while j >= 0 and sql[j + 1:j + 2] == "'":
                    j = sql.find("'", j + 2)
                i = n if j < 0 else j + 1
            elif sql.startswith('/*', i):                       # a block comment or hint: skip it
                j = sql.find('*/', i + 2)
                i = n if j < 0 else j + 2
            elif sql.startswith('--', i):                       # a line comment: its quotes must pair up
                j = sql.find('\n', i)
                comment = sql[i:] if j < 0 else sql[i:j]
                if comment.count("'") % 2:
                    out.append(f'{param}: odd number of quotes in a -- comment ("{comment.strip()[:60]}"); '
                               f'reword it without the apostrophe (e.g. "of the passenger")')
                i = n if j < 0 else j
            else:
                i += 1
    return out


def check_file(path, text):
    findings = []
    seen_page_alias = None
    previous = []                                  # (proc, body) of the calls so far, for G4
    ws_open = False                                # G21: inside an interactive report's block of worksheet calls
    in_row = set()                                        # G17: the names in the row template of the last plug-in
    # the regions filtered by a faceted search or smart filter on this page (for G7)
    filtered = set(re.findall(r"p_filtered_region_id=>wwv_flow_imp\.id\((\d+)\)", text))
    # G22: the file names its own workspace, app, schema and offset 0 before import_begin
    # (not a component to share, with placeholders: App Builder's Import replaces them and names the target)
    begin = text.find('wwv_flow_imp.import_begin')
    to_share = re.search(r'Export Type:\s+Component Export', text) and re.search(r'p_default_workspace_id=>1000000000000000\b', text)
    if begin >= 0 and not to_share:
        before = re.sub(r'--[^\n]*', '', text[:begin])
        missing = [n for n, pat in (('clear_all', r'clear_all'), ('set_workspace_id', r'set_workspace_id\s*\('),
                                    ('set_application_id', r'set_application_id\s*\('), ('set_schema', r'set_schema\s*\('),
                                    ('set_offset(0)', r'set_offset\s*\((?:\s*p_offset\s*=>)?\s*0\s*\)'))
                   if not re.search(r'apex_application_install\s*\.\s*' + pat, before, re.I)]
        if missing:
            findings.append(('G22', 'import_begin', 'the file does not name its own target first (apex_application_install.'
                                                    + ', '.join(missing) + '): it can act on the app of an earlier import'))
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
        # G21: worksheet calls belong to the block that create_worksheet opens; any other component closes it
        short = proc.split('.')[-1]
        if short == 'create_worksheet':
            ws_open = True
        elif short.startswith('create_worksheet_'):
            if not ws_open:
                findings.append(('G21', comp, f'{short} comes after another kind of component, outside its interactive '
                                              'report\'s block: put it with the report\'s other worksheet calls'))
        else:
            ws_open = False
        # G7: an odd number of quotes in a -- comment of the query of a region that a faceted search or smart
        # filter filters (that search scans the query for quotes without skipping comments)
        m = re.match(r"\s*p_id=>wwv_flow_imp\.id\((\d+)\)", body_orig)
        if proc.endswith('create_page_plug') and m and m.group(1) in filtered:
            findings.extend(('G7', comp, msg) for msg in odd_quote_comments(proc, body_orig))
            # G8: FETCH FIRST / NEXT (a row limit, with its ORDER BY) inside such a query: the search takes the inner
            # ORDER BY for the end of the query and cuts it there (ORA-00907, APP app 199 page 40, 8 Dec 2026)
            if re.search(r"p_query_type=>'SQL'", body_orig) and re.search(r"\bfetch\s+(first|next)\b", body_orig, re.I):
                findings.append(('G8', comp, 'FETCH FIRST / NEXT in the query of a region filtered by a faceted search '
                                             'or smart filter: write the lookup without it (e.g. where id = (select '
                                             'max(id) ...)), or the search cuts the query (ORA-00907)'))
        # G14: a template component in a classic report column
        if proc.endswith('create_report_columns') and ('p_attributes' in names or re.search(r"p_display_as=>'TMPL_", body_orig)):
            findings.append(('G14', comp, 'a classic report column cannot hold a template component: use an interactive '
                                          'report or a Content Row region'))
        # G15: a value inside a quoted attribute of a plug-in template that keeps its quotes
        if re.search(r'create_plugin(_act_template)?$', proc):
            for m in re.finditer(r'=\s*"[^"<>]*?(#[A-Z0-9_$]+!(?:STRIPHTML|RAW)#)', body_orig):
                findings.append(('G15', comp, f'{m.group(1)} inside an attribute: write !ATTR, the others keep quotes'))
        # G17: a column's value in a row template is not filled in
        if proc.endswith('create_plugin'):
            row = re.search(r"p_report_row_template=>(.*?)(?=\n,p_\w+=>|\Z)", body_orig, re.S)
            in_row = set(re.findall(r'#([A-Z0-9_]+)(?:![A-Z]+)?#', row.group(1) if row else ''))
        if proc.endswith('create_plugin_attribute') and "p_attribute_type=>'SESSION STATE VALUE'" in body_orig:
            static = re.search(r"p_static_id=>'(\w+)'", body_orig)
            if static and static.group(1) in in_row:
                findings.append(('G17', comp, f'#{static.group(1)}# is a column value and stands in the row template, where '
                                              'APEX does not fill it in: move it to the partial template'))
        # G18: a dynamic content region needs a template that prints its id; one that never shows does no harm
        if proc.endswith('create_page_plug') and "p_plug_source_type=>'NATIVE_DYNAMIC_CONTENT'" in body_orig:
            no_template = 'p_plug_template' not in names or re.search(r'\n,p_plug_template=>null\b', body_orig)
            if no_template and "p_plug_display_condition_type=>'NEVER'" not in body_orig:
                findings.append(('G18', comp, 'a Dynamic Content region without a region template: JavaScript error '
                                              '"Region element not found"; give it Blank with Attributes'))
        # G20: optimize refresh skips the list query while the parent is blank, so a query written for a blank parent never runs
        cascade = re.search(r"\n,p_lov_cascade_parent_items=>'([^']+)'", body_orig)
        if cascade and re.search(r"\n,p_ajax_optimize_refresh=>'Y'", body_orig):
            for parent in (x.strip().upper() for x in cascade.group(1).split(',')):
                if re.search(r"(nvl|coalesce)\s*\(\s*:" + re.escape(parent) + r"\b|:" + re.escape(parent) + r"\s+is\s+null",
                             body_orig, re.I):
                    findings.append(('G20', comp, f'the list query handles a blank {parent}, but Optimize Refresh is on, '
                                                  'so it never runs then and the list is empty: set p_ajax_optimize_refresh N'))
                    break
        # G23: a list whose query starts with a comment is taken for a PL/SQL function body
        for p in ('p_lov', 'p_list_of_values_query'):
            m = re.search(r"\n,?\s*" + p + r"=>(?:wwv_flow_string\.join\(wwv_flow_t_varchar2\(\s*)?'((?:[^']|'')*)", body_orig)
            if m and re.match(r'\s*(--|/\*)', m.group(1)):
                findings.append(('G23', comp, 'the list query starts with a comment, so APEX runs it as PL/SQL (PLS-00428): start with '
                                              'select and put the note in the generator'))
        # G16: 26.1 wants the session state data type on editable columns (with an item type) and only there
        if proc.endswith('create_region_column') and re.search(r"p_version_yyyy_mm_dd=>'202[6-9]", text):
            if ('p_session_state_data_type' in names) != ('p_item_type' in names):
                findings.append(('G16', comp, 'p_session_state_data_type and p_item_type go together in 26.1: a column that '
                                              'is only shown has neither'))
        previous.append((proc, body, body_orig))
    # G12: a dialog-footer region (REGION_POSITION_03) on a normal page with the default (Standard) page template
    page_call = next((b for pr, _, b in previous if pr.endswith('create_page')), None)
    if (page_call is not None and not re.search(r"p_page_mode=>'(MODAL|NON_MODAL)'", page_call)
            and 'p_step_template=>' not in page_call):
        for pr, _, b in previous:
            if pr.endswith('create_page_plug') and "p_plug_display_point=>'REGION_POSITION_03'" in b:
                findings.append(('G12', f'create_page_plug {name_of(b)}'.strip(),
                                 'REGION_POSITION_03 is the footer of a dialog; this normal page (Standard template) '
                                 'has no such position, so the region is never shown: put it in the body'))
    # G13: a branch back to this page that passes no item, while the page's key item lives per request only
    if page_call is not None:
        pm = re.search(r"\bp_id=>(\d+)", page_call)
        this_page = pm.group(1) if pm else None
        # the key items kept per request only (not in session state): gone after a redirect unless passed
        lost_keys = [re.search(r"p_name=>'([^']+)'", b).group(1) for pr, _, b in previous
                     if pr.endswith('create_page_item') and 'p_is_primary_key=>true' in b
                     and "p_is_persistent=>'N'" in b and re.search(r"p_name=>'([^']+)'", b)]
        for pr, _, b in previous:
            m = re.search(r"p_branch_action=>'f\?p=([^']*)'", b) if pr.endswith('create_page_branch') else None
            if not (m and this_page and lost_keys):
                continue
            # a public form (no sign-in) comes back empty on purpose: a visitor must not be sent to the record just saved
            if "p_page_is_public_y_n=>'Y'" in page_call:
                continue
            # not lost when the page sets the key itself on load (e.g. :P180_ID := bz_tenant.company_id)
            # (or apex_util.set_session_state(''P106_ID'', :USER_ID): APP app 199 page 106, the user's own profile)
            k = re.escape(lost_keys[0])
            if re.search(r":" + k + r"\s*:=|set_session_state\s*\(\s*'+" + k + r"'+", text, re.I):
                continue
            # f?p parts: app:page:session:request:debug:clear cache:item names:item values
            fp = m.group(1).split(':')
            if len(fp) > 1 and fp[1] == this_page and (len(fp) < 7 or not fp[6].strip()):
                findings.append(('G13', f'create_page_branch {name_of(b)}'.strip(),
                                 f'goes back to page {this_page} without {lost_keys[0]}, which is kept per request only: '
                                 f'the page opens as a blank new form; pass it (...::{lost_keys[0]}:&{lost_keys[0]}.)'))
    # G9: every map layer's value column must be in its map region's own SQL query (APEX adds min / max of each
    # value column to that query). Map: layer -> p_map_region_id -> create_map_region p_region_id -> the region.
    plugs, maps = {}, {}
    for proc, body, start, body_orig in calls(text):
        m = re.match(r"\s*p_id=>wwv_flow_imp\.id\((\d+)\)", body_orig)
        if not m:
            continue
        if proc.endswith('create_page_plug'):
            plugs[m.group(1)] = body_orig
        elif proc.endswith('create_map_region'):
            r = re.search(r"p_region_id=>wwv_flow_imp\.id\((\d+)\)", body_orig)
            if r:
                maps[m.group(1)] = r.group(1)
    for proc, body, start, body_orig in calls(text):
        if not proc.endswith('create_map_region_layer'):
            continue
        col = re.search(r"p_fill_value_column=>'(\w+)'", body_orig)
        mid = re.search(r"p_map_region_id=>wwv_flow_imp\.id\((\d+)\)", body_orig)
        if not col or not mid or maps.get(mid.group(1)) not in plugs:
            continue
        region = plugs[maps[mid.group(1)]]
        if not re.search(r"p_query_type=>'SQL'", region):
            continue                               # a table or view source: its columns cannot be checked here
        src = re.search(r"p_plug_source=>(.*?)(?=\n,p_\w+=>|\Z)", region, re.S)
        if src and not re.search(r'\b' + re.escape(col.group(1)) + r'\b', src.group(1), re.I):
            comp = f'create_map_region_layer {name_of(body_orig)}'.strip()
            findings.append(('G9', comp, f'value column {col.group(1)} is not in the map region query: APEX adds '
                                         f'min / max of it to that query (ORA-00904); add the column there or drop '
                                         f'p_fill_value_column'))
    # G10: per region, its visible items in sequence order must fit the 12 grid columns on every row
    regions = {}
    for proc, body, start, body_orig in calls(text):
        if not proc.endswith('create_page_item') or "p_display_as=>'NATIVE_HIDDEN'" in body_orig:
            continue
        get = lambda k: (re.search(r"\n\s*,?\s*p_" + k + r"=>'?([^'\n]*)'?\n", '\n' + body_orig + '\n') or [None, None])[1]
        plug, seq = get('item_plug_id'), get('item_sequence')
        if not plug or not seq or not seq.isdigit():
            continue
        regions.setdefault(plug, []).append((int(seq), name_of(body_orig), get('begin_on_new_line'),
                                             get('begin_on_new_field'), get('colspan'), get('grid_column')))
    for plug, items in regions.items():
        col, auto, row = 0, False, []
        for seq, name, new_line, new_field, span, grid_col in sorted(items, key=lambda x: x[0]):
            if new_line != 'N':
                col, auto, row = 0, False, []
            if new_field == 'N':
                continue                           # stacked under the item before it: takes no width of its own
            if not span or not span.isdigit():
                auto = True
                continue
            col = (int(grid_col) - 1 if grid_col and grid_col.isdigit() else col) + int(span)
            row.append(name)
            if col > 12 and not auto:
                findings.append(('G10', f'create_page_item {name}',
                                 f'ends at grid column {col} of 12 (row in sequence order: {", ".join(row)}): give '
                                 f'the items sequences in their screen order, or narrower widths'))
                break
    # G11: every line of a multi-line text value is one whole string literal ending with "," or "))"
    for m in re.finditer(r"wwv_flow_string\.join\(wwv_flow_t_varchar2\(\n", text):
        line_no = text.count('\n', 0, m.end()) + 1
        lines = text[m.end():].split('\n')
        for i, line in enumerate(lines):
            # APEX splits a long string over lines: 'part one' then ||'part two', (no , or )) between them)
            # (also: indented inside plug-in attributes, a unistr('...') for non-ASCII text, ')),' closing a list
            # that is itself one attribute value, and ')))).to_clob' when that value is the last attribute)
            whole = re.fullmatch(r"\s*(?:\|\|)?(unistr\()?'(?:[^']|'')*'(?(1)\))(,|\)\)(?:,|\)\)\.to_clob)?|)", line)
            if whole and whole.group(2) == '' and not (i + 1 < len(lines) and lines[i + 1].lstrip().startswith("||")):
                whole = None
            if not whole:
                findings.append(('G11', f'line {line_no}',
                                 'not one whole quoted string ending with , or )): a closing quote is missing '
                                 '(PLS-00103 at import); fix the generator line'))
                break
            if whole.group(2).startswith('))'):
                break
            line_no += 1
    # G6: a page file must remove the page before creating it (read in the code, not inside text values)
    plain = strings_blanked(text)
    # (a whole-app install deletes the app first with wwv_flow_imp.remove_flow, so its pages need no remove_page)
    if (re.search(r'wwv_flow_imp_page\.create_page\s*\(', plain) and 'remove_page' not in plain
            and not re.search(r'wwv_flow_imp\.remove_flow\s*\(', plain)):
        findings.append(('G6', 'create_page', 'no wwv_flow_imp_page.remove_page before create_page'))
    return findings, seen_page_alias


ITEM_ID = re.compile(r"p_id=>wwv_flow_imp\.id\((\d+)\)\n,p_name=>'(P\d+_\w+)'")
COMP_ID = re.compile(r"(?ms)^wwv_flow_imp_page\.(create_\w+)\(\n p_id=>wwv_flow_imp\.id\((\d+)\)\n(.*?)\n\);\n")


def previous_version(path):
    """The page's previous version file in the same folder (page_NNNNN_<older stamp>.sql), or None."""
    m = re.match(r'(page_\d{5})_\d{8}_\d{4}\.sql$', path.name)
    if not m:
        return None
    older = sorted(p for p in path.parent.glob(f'{m.group(1)}_*.sql')
                   if re.match(r'page_\d{5}_\d{8}_\d{4}\.sql$', p.name) and p.name < path.name)
    return older[-1] if older else None


def check_item_ids(path, text):
    """G19: an id that was a page item in the previous version is not given to another component (item moved ids alone are
    left to the generator: keep them when you can)."""
    prev = previous_version(path)
    if prev is None:
        return []
    norm = lambda t: t.replace('\r\n', '\n')
    old = {n: i for i, n in ITEM_ID.findall(norm(prev.read_text(encoding='utf-8', errors='replace')))}
    new_text = norm(text)
    new = {n: i for i, n in ITEM_ID.findall(new_text)}
    by_id = {}
    for m in COMP_ID.finditer(new_text):
        name = re.search(r"\n,p_(?:name|plug_name|button_name|process_name)=>'([^']*)'", '\n' + m.group(3))
        by_id[m.group(2)] = (m.group(1), name.group(1) if name else '')
    out = []
    for name, iid in old.items():
        now = by_id.get(iid)
        if now and now != ('create_page_item', name):
            out.append(('G19', f'{now[0]} {now[1]}'.strip(), f'has id {iid}, item {name} in {prev.name}: give it a new id'))
    return out


def check_page_processes(text):
    """G25 and G26: what the page's processes do against the page's and the items' attributes. Input: the file's text. Output: findings."""
    out, blanked = [], strings_blanked(text)
    found = [(m.group(1), m.start()) for m in CALL.finditer(blanked)]
    bodies = [(proc, text[pos:(found[i + 1][1] if i + 1 < len(found) else len(text))]) for i, (proc, pos) in enumerate(found)]
    processes = [b for proc, b in bodies if proc.endswith('create_page_process')]
    # G29: the key column of an interactive report is always available in the browser
    for proc, b in bodies:
        if proc.endswith('create_worksheet_column') and "p_is_primary_key=>'Y'" in b and "p_available_clientside=>'N'" in b:
            out.append(('G29', f'create_worksheet_column {name_of(b)}'.strip(), "the primary key column cannot have p_available_clientside=>'N' (ORA-02290): leave the line out"))
    # G30: a 26.1 region that has fields must say where they go
    if re.search(r"p_version_yyyy_mm_dd=>'202[6-9]", text):
        filled = set(re.findall(r'p_item_plug_id=>wwv_flow_imp\.id\((\d+)\)', ''.join(b for proc, b in bodies if proc.endswith('create_page_item'))))
        for proc, b in bodies:
            i = re.search(r'p_id=>wwv_flow_imp\.id\((\d+)\)', b)
            if proc.endswith('create_page_plug') and i and i.group(1) in filled and 'p_plug_item_display_point' not in b:
                out.append(('G30', f'create_page_plug {name_of(b)}'.strip(), "no p_plug_item_display_point: APEX 26.1 draws this region without its fields; write 'ABOVE' (or 'BELOW' the text)"))
    # G25: a file sent after submit needs Reload on Submit: Always
    pages = [b for proc, b in bodies if proc.endswith('create_page')]
    if pages and not re.search(r"p_reload_on_submit=>'A'", pages[0]):
        for b in processes:
            if "p_process_point=>'AFTER_SUBMIT'" in b and re.search(r'(?i)\b(wpg_docload\.\w+|apex_http\.download|\w+\.export|\w+\.download)\s*\(', re.sub(r'--[^\n]*', '', b)):
                name = re.search(r"p_process_name=>'([^']*)'", b)
                out.append(('G25', f"process {name.group(1) if name else '?'}", "sends a file after submit, but the page has no p_reload_on_submit=>'A': APEX refuses the download"))
    # G26: an item that a Before Header process fills must keep its value when the page is drawn (every kind of item since 1 Jan 2027)
    filled = ' '.join(re.sub(r'--[^\n]*', '', b) for b in processes if "p_process_point=>'BEFORE_HEADER'" in b and "'NATIVE_PLSQL'" in b)
    for proc, b in bodies:
        if proc.endswith('create_page_item') and "p_use_cache_before_default=>'NO'" in b and 'p_source=>' not in b:
            name = re.search(r"p_name=>'(\w+)'", b).group(1)
            if re.search(rf'(?i):{name}\s*:=|\binto\b[^;]*?:{name}\b(?=[^;]*?\bfrom\b)', filled):
                out.append(('G26', f'item {name}', "a Before Header process fills it, but p_use_cache_before_default=>'NO' empties it when the page is drawn: leave that parameter out"))
    # G27 (precaution): a JavaScript action longer than any that is known to work; on page 0 it would stop every page
    for proc, b in bodies:
        if proc.endswith('create_page_da_action') and "'NATIVE_JAVASCRIPT_CODE'" in b:
            code = re.search(r"(?:'js_code',|p_attribute_01=>)\s*(.*)", b, re.S)
            size = sum(len(x.replace("''", "'")) + 1 for x in re.findall(r"'((?:[^']|'')*)'", code.group(1))) if code else 0
            if size > 4000:
                name = re.search(r"p_event_id=>(?:wwv_flow_imp\.id\()?(\d+)", b)
                out.append(('G27', f"JavaScript action of event {name.group(1) if name else '?'}", f'about {size} characters: keep it under 4,000 (explanations in the generator) or put it in a file'))
    # G28: the page colour set with a selector that is too weak since 26.1
    for proc, b in bodies:
        if proc.endswith('create_page') and re.search(r'(?<![\w.-])body\.t-PageBody\s*(?:,[^{}]*)?\{[^}]*\bbackground', b):
            out.append(('G28', 'inline CSS', 'body.t-PageBody sets the background, but Oracle\'s dark page colour is stronger since APEX 26.1: write body.t-PageBody.t-PageBody'))
    return out


def release_of(text):
    """The APEX release an import file was written for (p_release, e.g. 24.2.4), or None when it does not say."""
    m = re.search(r"\bp_release\s*=>\s*'([\d.]+)'", text)
    return m.group(1) if m else None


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
    # --apex <version>: the version of the database the files go to (G24)
    apex, rest = None, []
    i = 0
    while i < len(argv):
        if argv[i] == '--apex':
            apex = argv[i + 1] if i + 1 < len(argv) else ''
            if not re.fullmatch(r'\d+\.\d+(\.\d+)*', apex):
                print('--apex needs a version, e.g. --apex 24.2.4 (select version_no from apex_release)')
                return 2
            i += 1
        else:
            rest.append(argv[i])
        i += 1
    args = [a for a in rest if not a.startswith('--')]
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
    total, aliases, releases = 0, {}, set()
    for f in files:
        text = f.read_text(encoding='utf-8', errors='replace')
        if 'wwv_flow_imp' not in text:
            continue
        findings, alias = check_file(f, text)
        findings += check_item_ids(f, text)
        findings += check_page_processes(text)
        # G24: year and number decide (24.2 against 26.1); a patch (24.2.4 against 24.2.9) does not
        release = release_of(text)
        if release:
            releases.add(release)
            if apex and release.split('.')[:2] != apex.split('.')[:2]:
                findings.append(('G24', 'import_begin', f'the file was written for APEX {release}, the database has {apex}: '
                                                        'make it again for that release'))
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
    written_for = f' (written for APEX {", ".join(sorted(releases))})' if releases else ''
    print(f'{n} file(s) checked: ' + ('clean' if total == 0 else f'{total} finding(s)') + written_for)
    return 1 if total else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
