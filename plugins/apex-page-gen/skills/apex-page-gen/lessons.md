# Page generator lessons

Every mistake a generator has made on a real install, what it looked like, and the fix. **G** lessons are checked by
`pagecheck.py`; **L** lessons are rules to follow by hand (no static check yet: turn one into a G rule when a check
becomes possible). Mistakes in the PL/SQL *inside* a component (NVL2, EXISTS in a PL/SQL condition, double quotes,
END labels ...) belong to a PL/SQL linter (e.g. the apex-lint plugin), not here.

Newest lessons are added at the end of their section.

## Checked by pagecheck.py

### G1 `=` instead of `=>`
- **Cause:** a hand-typed parameter line in a generator (not built through `call()`).
- **Fix:** build every component through the generator's `call()` helper, which always writes `=>`. Never write a
  parameter line as text.

### G2 the same parameter twice in one call
- **Cause:** `a.update(...)` or `extra=` adding a parameter the helper already set under the same name, or two
  condition helpers on one region.
- **Fix:** one condition per component (combine them into one PL/SQL expression); helpers take `extra` as a dict so
  a key can only appear once; check the call with pagecheck.

### G3 `p_page_template` in create_page
- **Fix:** the 24.2 import API calls it `p_step_template`. When unsure of a parameter's name, copy it from an APEX
  export of a page of the same kind (App Builder > Export, or `App<id>/export`), not from memory.

### G4 a region between an interactive report and its worksheet
- **Fix:** an interactive report is one block: `create_page_plug` (NATIVE_IR), `create_worksheet`, its
  `create_worksheet_column`s, `create_worksheet_rpt`. Add new regions before or after the whole block (the
  `ir()` helper writes it as one string).

### G5 two pages with one alias
- **Fix:** aliases are unique in the app. Derive them from the page name and check them with pagecheck across the
  app's `pages` folder; in an existing app also check `apex_application_pages.page_alias` (read-only login).

### G6 create_page without remove_page
- **Fix:** every page file removes the page first (`wwv_flow_imp_page.remove_page`), so it installs over an existing
  version and a revert file works the same way.

### G8 FETCH FIRST inside a query that a faceted search or smart filter filters
- **Cause:** the card query found the latest status with `outer apply (select ... order by ss.id desc fetch first 1
  row only) st`. To count its filters, the search takes the query apart around its final ORDER BY; it took that
  inner `order by ... fetch first` for the end of the query, cut it there and left `outer apply (` unclosed.
- **Fix:** no FETCH FIRST / NEXT inside such a query: the latest row is the row with the highest id,
  `(select ss.job_status from shuttle_status ss where ss.id = (select max(s2.id) from shuttle_status s2 where
  s2.request_id = r.id))` (same rows, same speed with an index on (request_id, id)). Proven in the working copy app
  105 (18:04) before app 199 (18:10). pagecheck G8 flags it.
- **Also learnt:** try a changed region query of a page with a faceted search or smart filters in a working copy
  first, opening the page and using every filter: running the query alone does not show this.

### G7 an apostrophe in a comment of a faceted-search query (a precaution, not the cause)
- **Kept as a precaution:** pagecheck G7 flags a `--` comment with an odd number of quotes in a region that a faceted
  search or smart filter filters; reword it ("the bookings of the passenger"). Found on the way: pagecheck read a
  header comment's apostrophe as a quote and skipped the whole file as "clean"; since 8 Dec 2026 it skips `--`
  comments when blanking text values.

### G9 a map layer's value column that is not in the map region's query
- **Cause:** a heat map layer with its own query (location LOCAL) had `p_fill_value_column=>'<COUNT_B>'`, a column
  only its own query had. APEX 24.2 builds the map region's own query with `min(<col>) over ()` /
  `max(<col>) over ()` for the value column of **every** layer (the statement in the error lists the region layer's
  `<COUNT_A>` and the other layer's `<COUNT_B>`), so a column that only the layer's query has is an invalid
  identifier there.
- **Fix:** a layer's value column (heat map weight, colour spectrum value, extrusion) must also be a column of the map
  region's query: give the region query a column of that name, or leave the layer without a value column. Checked by
  pagecheck G9 (regions with a SQL query; a table or view source is not checked).

## Rules to follow by hand

### L1 ids in an existing app are plain live numbers (no offset)
- **Fix:** with `p_default_id_offset=>0`, `wwv_flow_imp.id(n)` is `n`. To refer to an existing component, read its id
  from the APEX views (`apex_application_page_regions.region_id`, `apex_application_authorization.authorization_scheme_id`,
  ...) with the read-only login and write it as a plain number. New ids must be free: use the app's id block
  (`7 <app> <page> nnnnnn`) and check it against the views. A script that replaces a shared component checks first
  that the id belongs to the expected app, and stops if not.

### L2 shared components need REPLACE mode or a remove first
- **Fix:** a component script that may run on an app that already has the component sets
  `wwv_flow_imp.g_mode := 'REPLACE'` after `import_begin`, or removes the component first. Lists, list entries,
  application items, authorization schemes, static files.

### L3 a page name with an apostrophe
- **Fix:** never patch page files with text edits or regexes; regenerate them, and quote every value through `q()`
  (doubles the `'`).

### L4 the whole application cannot be partly replaced
- **Fix:** application settings (create_flow, the PWA, the theme, the global page) change only with a full install:
  the shell file, then every page, in one script (`scripts/install_app_<id>.sql`). Small shared-component changes in
  an installed app go in an update script (static files, list entries) instead.

### L5 a theme style is set inside an APEX session
- **Fix:** the script sets the workspace, creates a session for the app (`apex_session.create_session`), sets the
  style, and deletes the session.

### L6 a SQL query that starts with a comment is read as PL/SQL
- **Fix:** a region / LOV / report query starts with `select` (or `with`). Put its comment in the component's
  comments, or after the first line.

### L7 page files are timestamped, never overwritten, and logged
- **Rule:** `pages/page_NNNNN_YYYYMMDD_HHMM.sql`, local time; an existing file stops the run;
  `page_NNNNN_versions.md` newest first with Install and Revert lines; the generator itself is a new dated copy per
  change (`_generator/gen_..._<TS>.py`), its docstring says what the change was and why.

### L8 persistent authentication on the sign-in page
- **Rule:** the Login process calls `apex_authentication.login(p_username, p_password,
  p_set_persistent_auth => true)`, not `wwv_flow_custom_auth_std.login`. Check the home link is the page the old call
  went to.

### L9 dialogs refresh what opened them
- **Practice:** a list page that opens a dialog refreshes its reports on
  `apexafterclosedialog` (by static id, `refresh_after_dialog()`), and the dialog closes only on its own requests
  (`close_dialog(requests='CREATE,SAVE,DELETE')`), so a failed save keeps the dialog open with its message.

### L10 page access protection codes: 'U' is not "Unrestricted"
- **Cause:** the generator set `p_protection_level=>'U'`, read as "Unrestricted". In `create_page` the codes are
  **N** = Unrestricted, **C** = Arguments Must Have Checksum, **U** = No Arguments Supported, **D** = No URL Access
  (`apex_application_pages.page_access_protection` shows the words).
- **Fix:** a page whose links carry item values without a checksum (an invitation code, a public link) uses `'N'`;
  every other page keeps `'C'`. After installing, check the words in `apex_application_pages`. The value in the link
  is then untrusted input: check it in the database (here BSH_INVITE_STATUS), never trust it on the page.

### L11 a classic report's default sort loses to a sort the user saved earlier
- **Cause:** APEX remembers a classic report's sort per user as the preference `FSP<app>_P<page>_R<region>_SORT`
  (e.g. `sort_1_asc`), saved when someone once sorted by a heading. A saved sort wins over the default sort. A Media
  List / cards-style template has no headings, so the users cannot change it back.
- **Fix:** when a generator sets or changes a classic report's default sort, check
  `apex_workspace_preferences` (`preference_name like 'FSP<app>_P<page>_R<region>_SORT'`). If the report has no
  sortable headings, add a Before Header PL/SQL process that runs
  `apex_util.remove_preference('FSP' || :APP_ID || '_P<page>_R<region>_SORT', :APP_USER)`; with headings, tell
  the user the saved sorts exist instead of removing them.

### L12 a page file that does not name its app can act on the app of an earlier import
- **Cause:** the file was built from an export's `set_environment` (import_begin with `p_default_application_id`)
  and had no `apex_application_install` calls. Most likely the session still held the earlier import's target, so
  `remove_page (p_flow_id=>wwv_flow.g_flow_id ...)` did not remove this app's page, and its first region then
  collided with itself.
- **Check before wrapping an export:** compare a few of its region ids with `apex_application_page_regions` (live =
  file means offset 0). After an install, every import should print "ID offset during import: 0".
- **Fix:** every generated install file starts, before `import_begin`, with
  `apex_application_install.clear_all; set_workspace_id(<ws>); set_application_id(<app>); set_schema('<SCHEMA>');
  set_offset(0);` (section 2), and passes `p_default_id_offset=>0` to `import_begin` and every `component_begin`
  (an export's page file carries its own). This includes files made by wrapping an export's page file. Until a project's older
  files have it, run each app's files in a worksheet of their own.

### L13 an id item passed in links at session-level checksum breaks links in a new session
- **Cause:** the item the links set (P52_ID) had `p_protection_level=>'S'` (Checksum Required - Session Level) on a
  page with "Arguments Must Have Checksum". A link's checksum is then valid only in the session that made it.
- **Fix:** an item that links set to open a record (the primary key of a form page) gets `'B'` (Checksum Required -
  Application Level): links still cannot be altered by hand, but stay valid across sessions and users; the page's
  authorization still decides who may open it. Use `'P'` (User Level) when a link must not work for another user.
  Keep `'S'` / `'I'` for items no link sets. To find the cause of such errors, list the sessions where the error
  was the first view: `apex_workspace_activity_log` by `apex_session_id`.

### L14 a static file replaced by an install script keeps its old URL, and browsers keep the old copy
- **Cause:** the files folder version (v95) changes only when a file is uploaded in App Builder, not when an import
  replaces one.
- **Fix:** every reference to an app static file that install scripts replace carries a version stamp the same
  script changes: `#APP_FILES#x.css?v=<STAMP>` in the theme style / page settings, and for a file loaded from
  JavaScript the same stamp (e.g. read from the CSS link's `?v=`). After installing, check with
  `fetch(url, {cache: 'no-store'})` in the page that the URL the page uses serves the new content.

### L15 names shown as typed (capitals, login names) instead of in proper case
- **Cause:** the report query selected the name columns as stored.
- **Fix:** in the query or view a page reads, a person's name is `initcap(regexp_replace(trim(x), ' {2,}', ' '))`
  under the same alias (search, facets and sorting keep working); a login-name column shows the user's full name
  (scalar subquery on the users table, `initcap` of the login as fallback). Stored data is not changed. Addresses,
  codes and acronyms stay as they are.

### L16 a conditional badge written on every row and hidden by a CSS class
- **Cause:** the badge depended on a CSS rule to disappear; when the class or the rule does not land, every row shows it.
- **Fix:** write the badge only when it applies, with a template directive in the column's HTML Expression:
  `#SEQUENCE_NO#{case CANCELLED_SEQUENCE/}{when Yes/}<span class="rg-badge rg-cancel">Cancelled</span>{endcase/}`
  (or `{if FLAG/}...{endif/}` for a column that is empty when false). Directives work in classic report HTML
  Expressions in 24.2 (Oracle's strategic-planner sample, page 33). Check a new badge on live data: it must be
  missing on rows where it does not apply.

### L17 a patch swap that replaces a block also removes the function defined in it
- **Cause:** `swap(old, new)` with an `old` that spans a whole function, and a `new` that does not contain it again.
- **Fix:** when a swap's `old` text holds a function definition, keep that definition in `new` (insert next to it
  instead of replacing it). After building a page, run the script check: evaluate the page's global JavaScript with
  stubs and confirm every `obj.method` that the global and onload code call is defined (the namespace object's keys);
  then call the main paths (Register / submit) with stub `apex` and `$v`.

### L18 a long inline dialog (popup) cut off on a phone
- **Cause:** autoheight grows the dialog to its content; on a phone it is taller than the screen, and the page
  behind a modal dialog does not scroll, so whatever is at the bottom is unreachable. A `tabindex` on the text box
  also made the dialog focus it on open and scroll the top (logo) away.
- **Fix:** for a popup with long content: no `js-dialog-autoheight`; when it opens (and on resize / orientationchange)
  size it to the screen, `$r.dialog("option", {width: min(innerWidth-16, W), height: min(innerHeight-16, H),
  position: {my:"center", at:"center", of: window}})`; make only the body scroll (`#id { overflow: hidden }`,
  `.t-DialogRegion-wrap { height: 100%; display: flex; flex-direction: column }`, `.t-DialogRegion-bodyWrapperOut
  { flex: 1 1 auto; min-height: 0; overflow-y: auto }`); put the must-see controls (tick box, button) in a footer
  with `position: sticky; bottom: 0` and a background; no `tabindex` on the content; `scrollTop(0)` after opening.
  Check it in a 375 x 812 viewport: the button's bottom must be inside the screen.
  Read the screen size from `document.documentElement.clientWidth / clientHeight`, not `innerWidth / innerHeight`:
  on a phone the dialog first opens at its template width (720), the page grows, and `innerWidth` grows with it, so
  a popup that can be opened again (a "read the terms" button) came out wider each time and off screen (seen
  11 Dec 2026 in a mock-up of `gen_page_00001_20261211_1704.py`, before handover). Test such a popup by opening it
  three times.

### L19 regions touching each other (no space between regions)
- **Cause:** Blank with Attributes (and other frameless templates) adds no margin, and our own HTML blocks (card
  rows, headers) had none or a few px, so the next region started right under them.
- **Fix (user rule, every APEX app):** leave visible space between regions, at least 16-20px: every card row, header
  or block written by a Dynamic Content / Blank with Attributes region gets its own `margin-bottom` (20px for a card
  row, 16px for a header). Put the margin on our own classes, never on the grid rows (`.row + .row`): form items use
  the same rows and would spread apart. Check the screenshot: no card, chart or list touches another.

### G10 / L20 items laid out by sequence, not by file order (row wider than 12 columns)
- **Cause:** APEX places a region's items in order of `p_item_sequence`. The moved items kept their old sequences,
  so Programme (240) came after Batch Start / End / Graduating Date (30, 40, 230) on their row: 3 + 3 + 3 + 6 = 15.
- **Fix:** when items are moved or given widths, give them sequences in their screen order as well (section x 100,
  then 10 per field). pagecheck G10 sums the widths per row in sequence order and reports a row over 12.

### G11 / L21 a text line without its closing quote (patch generators)
- **Cause:** export string lines typed by hand in the generator, quotes doubled by eye.
- **Fix:** never type export string lines by hand: build them with a helper that quotes and doubles
  (`js(*lines)` in the app 103 page 2 generator of 14 Dec 2026: `"'" + line.replace("'", "''")
  + "',\n"`), and match the existing lines through the same helper. pagecheck G11 checks every line of a
  `wwv_flow_string.join(wwv_flow_t_varchar2(` list is one whole quoted string ending with `,` or `))` (APEX's own
  `||'` continuation of long strings, `unistr('...')` lines and lists nested in plug-in attributes are allowed).
  Still run the parse check: it is what caught this one.

### L22 a field's input container padding set to 0 (content clipped on the left)
- **Cause:** Universal Theme moves each `.t-Form-fieldContainer` 8px left (`margin-left: -8px`) and pads its
  `.t-Form-inputContainer` 8px back; the grid `.container` hides overflow. Without the padding the content starts 8px
  outside its column. (The "Hidden" label template, the first try, keeps an empty label column instead.)
- **Fix:** for a heading or note that should line up with the fields, use the fields' own label template ("Optional -
  Above"), hide only its label (visually hidden, still read by screen readers), and leave the input container's padding
  alone. Measure on the live page (left edge of the field label vs. the heading) before handing over.

### L23 a sign-in (Login) region with no icon class (an empty grey box above the title)
- **Cause:** the Universal Theme Login region template always draws `<span class="t-Login-logo #ICON_CSS_CLASSES#">`.
  With no icon class, the theme fills it with its plain placeholder box.
- **Fix:** give the Login region `p_icon_css_classes=>'app-icon'` and draw the app's own icon for it in the app's CSS:
  `.t-PageBody--login .t-Login-logo.app-icon { background: url("icons/app-icon-192.png?v=<stamp>") center / cover
  no-repeat; }` (a relative URL from app.css to the Static Application File; the `?v=` so browsers fetch a new icon,
  L14). A Font APEX class (e.g. `fa fa-file-text-o`) works too when the app has no icon image. Fixed in the app
  template's generator and app.css.

### L24 CSS copied from a website keeps its rem sizes (everything about 40% too small in APEX)
- **Cause:** Universal Theme sets the root font size to 10px (`html { font-size: 62.5% }`), so `1rem` is 10px in an
  APEX page and 16px on the website. Every `rem` size, padding and gap copied from the site shrinks to 62.5%.
- **Fix:** in an APEX stylesheet use px (1rem of the site = 16px) or `em` from a container whose font size is set in
  px; never `rem` copied from a site. Convert a copied stylesheet with one regex (`Xrem` -> `X*16px`) and set the
  frame's own text size (`.my-site { font-size: 17px }`, the site's body). Preview before handing over: save the live
  page (curl), inject the new CSS and HTML, serve it on localhost and open it in the browser.

### L25 An interactive grid column's LOV that binds its own column (`or id = :ITEM_ID`)
- **Cause:** an IG column's list of values is run for the whole column, not per row, so `:ITEM_ID` is looked up as a
  page or application item, which does not exist. (Column binds do work in the grid's own row code: Set Value
  queries, the save process.)
- **Fix:** no row binds in a column LOV: list every value and mark the retired ones, e.g. `select name || case when
  active_yn <> 'Y' then ' (inactive)' end d, id r from v order by case when active_yn = 'Y' then 0 else 1 end, name`.
  For a list that must depend on another column of the row, use the LOV's Cascading LOV Parent Column instead.

### G12 / L26 Buttons in REGION_POSITION_03 on a normal page (never shown, no error)
- **Cause:** the generator put the Buttons region in `REGION_POSITION_03`, the dialog footer, as on the app's modal
  dialogs (page 20). Page 54 is a normal page with the Standard page template, which has no position 03, so APEX
  silently leaves the region out.
- **Fix:** on a normal page put the buttons region in the body, last (no `p_plug_display_point`, after the form
  regions), template Buttons Container. Use `REGION_POSITION_03` only on `p_page_mode` MODAL / NON_MODAL pages (or a
  page template that has that position, e.g. a right column). pagecheck G12 flags it on a page with no dialog mode
  and no `p_step_template`.

### G13 / L27 Create / Save come back to a blank form (branch without the key item)
- **Cause:** the form's key item (P131_ID) is kept per request only (`p_is_persistent=>'N'`, the 24.2 default for a
  form's items), and the branch back was `f?p=&APP_ID.:131:&SESSION.::&DEBUG.:::`, with no item. The generator's
  branch helper assumed "no cache cleared, so the key keeps its value": true only for items kept in session state.
- **Fix:** the branch passes the key: `f?p=&APP_ID.:131:&SESSION.::&DEBUG.::P131_ID:&P131_ID.&success_msg=#SUCCESS_MSG#`
  (the value is the item's at branch time, so a Create's returned key is used; APEX adds the checksum a protected
  item needs). The generator's `branch()` helper takes `key_item`. User rule (CLAUDE.md): Create / Save on a normal form page
  always come back to the same record. pagecheck G13 flags a branch to its own page without an item when the page's
  key item is per request only and the page does not set it itself.
- **Public forms are left out** (2 Jan 2027): a form without sign-in comes back empty on purpose, as a visitor must not be sent to the record just saved.

### L28 A canvas cannot read a picture from S3's address (photo editing in the browser)
- **Cause:** a browser lets a page read a picture's pixels only from its own site or one that allows it (CORS).
- **Fix:** send the picture from the app itself: a Before Header process on a request (here LICENCE_PHOTO_IMG) that
  streams the blob with `wpg_docload` and stops the engine; the button carries that same-site URL
  (`apex_page.get_url(... p_request => ...)`). Also: build such editors as the page's usual jQuery UI dialog (focus
  kept inside, Escape), with arrow keys as well as dragging.

### L29 The web firewall refuses an AJAX call holding a data URL (photo saves fail with 403)
- **Cause:** the canvas picture was sent as `canvas.toDataURL()`, a data URL starting `data:image/jpeg;base64,`;
  Cloudflare's managed rules take that start for script injection (tested: refused on every picture, accepted without
  the start; plain base64 of the same picture goes through).
- **Fix:** send only the base64 text (`toDataURL('image/jpeg', 0.9).split(',')[1]`) and let the PL/SQL accept both
  forms (take what follows the first comma, if any). When an AJAX call fails with a whole web page and leaves no trace
  in `apex_workspace_activity_log`, suspect the firewall: replay the call with parts of the payload left out.

### L30 A process that takes a number (counter, sequence) runs on requests that do not save the row
- **Cause:** a "not in" request list written for the owner check, reused for a step with a side effect.
- **Fix:** a process that takes a counter / sequence value (or locks one) runs on exactly the requests that save the row
  (`:REQUEST in ('CREATE', 'SAVE')`, the same list as its validation); set the item's `trim_spaces` to BOTH and test the
  same expression in the condition and the body. Read the counter with `select ... for update wait n` (lock held to
  the commit), and work the number out before any UPDATE of the same table (a function reading the table inside the
  UPDATE raises ORA-04091), never in a row trigger on that table.

### L31 A `--` comment at the end of an LOV / region / report query
- **Cause:** APEX wraps these queries (cascading refresh, the "display extra value" lookup
  `select ... from (<query>) where r = :val`, report pagination). If the wrapper's closing text lands on the same line,
  a single-line comment swallows it: ORA-00907 or a wrong lookup. A comment at the start is L6 (run as PL/SQL).
- **Fix:** no `--` comment at the start or the end of a query in `p_lov`, `p_plug_source`, `p_query` and the like. Put
  the note in the generator (a Python comment) or the versions log; inside the query use `/* ... */` between clauses.

### L32 Reinstalling a page deletes the saved reports users made on it
- **Cause:** no step looked at the live page's saved reports before handing over a file that replaces it.
- **Fix:** before handing over any page file that replaces a live page with an interactive report or grid, run
  `@saved_reports.sql <app> <page>` (this skill's folder) as the read-only login. If it lists reports, say so in the
  hand-over: who owns each, its columns, sort and filters, and that it will be gone after the install; offer to add
  it to the page file as a named public report (`create_worksheet_rpt` with `p_status=>'PUBLIC'`, a report name and
  the same columns / sort / conditions, mapped to the new column names), or let the owner know to note and rebuild it.
  Column names the new version renames or drops must be mapped in that rebuild.

### L33 A file the browser makes, stored as shared truth for other users
- **Cause:** the server cannot check that a browser-made file matches its source, and the process trusted an id from
  the browser with no tie to the page's key item or to the user's right to change the record.
- **Fix:** prefer making the file on the server. When only the browser can make it: accept it only for the record of
  the page's checksummed key item (`x01` must equal what the server works out from `:P_ID`) and only from a user who
  may edit that record (the owner check); record who sent it (e.g. in the description) and show that where the result
  is used, so it can be compared; the read process that hands out the source has the same checks.

### L34 A static-file (or shared-component) script without the install reset block
- **Cause:** the reset block of L12 was written for page files only; the static-file generator was copied from one
  without it.
- **Fix:** every generated import (page, static files, shared components) starts with `apex_application_install
  .clear_all`, `set_workspace_id`, `set_application_id`, `set_schema` and `set_offset(0)` before `import_begin`.

### L35 A Word template for AOP with a relationship id that is not rId<number>
- **Cause:** the template generator added a footer with the relationship id `rIdMyFooter1`. AOP works out the ids of
  the pictures it adds from the numbers in the existing ids; a name gives NaN.
- **Fix:** every relationship a template generator adds has `rId` plus a number above the existing ones (`rId900`).
  When a download will not open, unzip it and look for `rIdNaN` in `word/_rels/document.xml.rels`.

### L36 Page pictures in a document: one crop box per document, single line spacing, fit the text area
- **Cause:** crop and size worked out per page; the template paragraph kept the document's default spacing.
- **Fix:** cut every page of one document to the same box (measure all pages first, then cut), so the text is one
  size; the pictures' paragraph gets single spacing and no space before / after; the size limit is the text area
  measured in Word (`Range.Information`), not the page; empty paragraphs after the pictures are 1 pt high. Check the
  page count in Word on a real download.

### L37 A public form's save process with no request condition
- **Cause:** checks tied to a request list, and the process that saves not tied to the same list.
- **Fix:** on a public page every process that saves (form process, file upload) has a condition listing the same
  requests as the checks (on signed-in pages too); staff-only requests also need `not apex_authentication.is_public_user`.

### L38 A public form's validation message that gives away what is stored
- **Cause:** a message that depends on a table lookup, taken to be protected by the validations before it.
- **Fix:** the validation first returns null when `apex_error.have_errors_occurred`, then takes its own limit of
  lookups per address (`public_guard.lookup_ok('<FORM>')`), and only then reads the table. A lookup inside a package
  function counts too, and an older check on the page without the guard gets it in the same change.

### L39 A column that starts being filled, used elsewhere as a record-type test
- **Cause:** only the page being changed was searched for the column.
- **Fix:** before a hidden or unused column starts being filled, search page regions, views, packages and jobs for it,
  above all `is null` / `is not null` tests and e-mail recipients; fix or report each one.

### L40 Several actions per row: icons plus a "⋯" menu, not a row of links
- **Cause:** each action added as its own link column or text button: wide rows, and no clear order.
- **Fix (standing rule, every page built or changed):** when a row has two or more actions, use one Actions column on
  the right: View, Edit, Delete as icons in that order, the rest in a "⋯" menu. In an interactive report that is the
  `ROW_ACTIONS` template component (`template_components/`), not pasted HTML; a classic report cannot hold it (G14). Rules and calls:
  `features/other_features.md`, "Row actions in a table".

### L41 A step bar whose line stops halfway between two circles
- **Cause:** each step coloured the line of its own column, so the colour ended at a column edge, not at a circle; the
  current step was no bigger than the others; a hint for one status showed on every record.
- **Fix (standing look, every status bar built or changed):** the `PROGRESS_STEPS` template component, or the
  function where that cannot be used (`features/other_features.md`, "Step bar"): the
  line runs from centre to centre, done steps have a tick, the current step is bigger with a ring in its status colour, and
  a hint shows only while it applies.

### L42 Required fields warned about on the form, but not enforced where the record moves on
- **Cause:** the list of missing fields lived only in the page's JavaScript, which warned ("Save anyway"); the submit code looked for
  placeholders in the printed text, and a clause that drops an empty field leaves none. A page item default for a region that
  only shows after the first save never reached the new row either.
- **Fix:** the status change itself checks every needed field in the database, with the form's show / hide conditions, and names the
  empty ones. When copying rules from a page, search the page file for code that wraps the function (e.g. `x.list = function`), not only
  the .js file. A default for a region hidden on create goes in the insert trigger.

### G14 / L43 A template component in a classic report column
- **Cause:** in 24.2 `create_report_columns` has no `p_attributes` (only `p_attribute_01` to `15`): PLS-00306; and
  `create_component_action` has no parent parameter for a classic report column.
- **Fix:** an interactive report or a Content Row region. pagecheck G14 flags `p_attributes` or a `TMPL_` display type there.

### L44 The text of a link becomes the label of every menu entry
- **Cause:** an action added to `apex.actions` with `label: null`: APEX fills the label from any link to
  `#action$<name>`, and a menu entry that uses the action shows the action's label instead of its own.
- **Fix:** give a shared action `label: ""`. Take the row from the menu button APEX passes as the action's second value, not
  from a variable, so a link elsewhere on the page cannot act on the last opened row.

### G15 / L45 `!STRIPHTML` or `!RAW` inside an attribute of a template
- **Cause:** STRIPHTML removes tags, not quotes: a typed name `x" onfocus="..."` would leave the attribute and run script.
- **Fix:** `!ATTR` for every value inside an attribute's quotes. pagecheck G15 flags the other two in a plug-in's templates
  (the bare `#X_ATTR!RAW#` that APEX itself fills is right).

### L46 A password field disabled while the page loads loses its show-password eye
- **Cause:** page code disabled the fields in `DOMContentLoaded` (until a security check passed). The theme connects the eye's
  click inside APEX's `apexreadyend` event, and only for a field that is not disabled then; enabling it later does not repair it.
- **Fix:** disable fields after that event has finished: `apex.jQuery(document).one('apexreadyend', function () { setTimeout(function () { ... }, 0); });`
  (`apexreadyend` alone is too early: the theme's own handler runs after yours). Check by clicking the eye in a clean browser.

### G16 / L47 A display column with a session state data type on APEX 26.1
- **Cause:** 26.1 stores `p_session_state_data_type` only for a column with `p_item_type` (an editable grid column). A column
  that is only shown (Content Row, template component) must have neither; 24.2 exports write it on every column.
- **Fix:** leave it out in 26.1 files. Copy calls from an export of the target's own release. pagecheck G16 compares the two in files
  with version 2026.

### G17 / L48 A column's value in the row template of a template component
- **Cause:** in `p_report_row_template` APEX fills fixed settings (attribute type Text) but not column values (SESSION STATE VALUE),
  though `{if ?NAME/}` works there. All of Oracle's components use column values in the partial template only. A preview drawn by
  the browser fills them in both, so it hid the mistake.
- **Fix:** put what depends on a column in the partial, if need be the whole `<li>`, with the row template `#APEX$PARTIAL#`. A fixed list
  of values is best written with `{case NAME/}{when x/}`. pagecheck G17. Prove a template on an installed page, and compare with
  Oracle's own components (`apex_appl_plugins`, `apex_appl_plugin_attributes`) before guessing.

### G18 / L49 A Dynamic Content region with no region template
- **Cause:** with no template APEX prints the region's HTML alone, without an element that has the region's id, and its own JavaScript
  looks for that id. A missing id in the page had been noticed on 4 Dec and worked around, not explained.
- **Fix:** `p_plug_template` = Blank with Attributes, also for a region that only prints a note. pagecheck G18.
- **Test:** the error log in the database does not hold JavaScript errors. After an install, open the page once per state of the record
  (new, draft, locked, signed ...) and read the browser console each time.

### L50 The generator run without the installed app's own settings
- **Cause:** the generator takes the time zone, its label and other settings from the command line, with defaults; the run left out
  `--log-tz` and `--log-tz-label`, so the defaults went into the page without a word.
- **Fix:** after every run compare each page with its newest earlier file, and explain every changed line that the change did not ask for. Run a
  template generator with the app's own values (`--log-tz`, `--log-tz-label` ...): its installed pages show them.

### L51 An update on "the open company" when no company is open any more
- **Cause:** `update ... where id = <current tenant>` with a function that returns null when there is none: no error, no row.
- **Fix:** every save takes the tenant once, at its start, from the function that raises when there is none (`require_company`), and
  uses that variable throughout. A redirect that can happen on any page can also happen inside a dialog: the target page leaves the
  frame (`window.top`). The template's import header now calls `clear_all` and `set_offset(0)` itself (L12, L34).

### L52 One "open record" per session, and a second browser tab
- **Cause:** every save read "the open company" at save time, not the company the page was drawn for; a session is shared by all
  tabs of the browser.
- **Fix:** the Global Page holds a value-protected hidden item with the company (or other session-wide choice) the page was drawn
  for; an application process at `ON_SUBMIT_BEFORE_COMPUTATION` compares it with the current one and calls `apex_error.add_error`
  (inline) when they differ (tested on 24.2.4: the submit stops there, nothing is saved); every Ajax callback that saves gets it in an `x` parameter and checks the same. Tell the tab at once
  too: each page writes its choice and the server time it was drawn to `localStorage`; the other tabs' `storage` event shows a
  modal `<dialog>` that closes when the choice is back. A dialog opened from the old tab is drawn for the new choice and passes
  the server check: in its frame, compare its own item with `window.top`'s and block it there too. The notice reads the page's
  choice from the item, not the package, so a page shown again after an error keeps telling the truth. A script that returns early
  in a dialog (frame) branch adds its shared listeners (Escape / `cancel`) before that return.

### L53 A computation that reads a form item, at the point where the form reads its record
- **Cause:** a form region's *Initialization* process ran After Header in that page; at one point APEX runs the computations before
  the processes, so the item was still empty.
- **Fix:** a computation that needs the record (or a value derived from it) runs Before Regions (`BEFORE_BOX_BODY`), after every
  before-header and after-header process; check where the page's `NATIVE_FORM_INIT` sits before choosing. A region's or button's
  condition is evaluated when it renders, so it can read the item.

### L54 Copying a page to give it a new access rule
- **Cause:** a page check written as a validation is skipped by every button with *Execute Validations* = No (Delete usually);
  an interactive grid's own Save is an Ajax call that sends no page items; old components carry their own scheme / processes.
- **Fix:** the guard validation gets `p_always_execute=>'Y'`; each editable grid gets a PL/SQL process with the grid as its editable
  region, just before its save, that checks the row's stored parent (`:APEX$ROW_STATUS` U / D) and the parent it is sent with (C / U);
  legacy tabular forms get a row validation (all rows, always run) tying each row's parent and stored id to the page's record;
  strip `p_report_column_required_role` / `p_security_scheme` of the old rule and remove regions shown NEVER together with their
  processes, buttons, validations and report columns (in exports, report columns follow their region without naming it).

### L55 An old item id given to another component (G19)
- **Cause:** APEX keeps session state by item id. Sessions that span an install keep the old rows; a region or item that
  takes an old item id writes into (or reads) that row, and a lookup by the item's name can find it.
- **Fix:** keep every page item's id from one version to the next; give new components ids that were never used on the
  page (allocate them from their own block, or add them after the existing ones). When an item has to move, give it a new
  name as well (P890_CAN_EDIT became P890_MAY_EDIT with a never-used id), so no session reads the stale row. Users can
  also sign out and in again. pagecheck G19 compares each page file with its previous version in the folder.

### L56 A cascading list with Optimize Refresh on, written for a blank parent (G20)
- **Cause:** the generator copied `p_ajax_optimize_refresh=>'Y'` from another cascading list on the page. With Optimize
  Refresh on, APEX runs the list query only when every parent item has a value; with a blank parent the list is simply
  empty, so the blank-parent branch of the query never runs.
- **Fix:** a cascading list whose query handles a blank parent gets `p_ajax_optimize_refresh=>'N'`. Keep 'Y' only when the
  list really needs the parent. pagecheck G20 flags the combination.

### L57 A saved report rebuilt after the page's items, outside its interactive report's block (G21)
- **Cause:** the generator used the end of the page block as its insert point. `create_worksheet_rpt` /
  `_condition` / `_column` take no worksheet id: they attach to the worksheet created last, so the file only works while
  nothing in between creates another worksheet, and APEX's own exports never place them like this.
- **Fix:** insert worksheet calls right after the report's other worksheet calls (after the default report and its
  conditions, before the first item). pagecheck G21 flags a `create_worksheet_*` call that follows any other kind of
  component.

### L58 Many page files in one worksheet, built from older page files with no target block (G22)
- **Cause:** the new versions were patched from page files older than L12, and nothing checked the header.
- **Fix:** `set_target` in `gen_sign_in_after_failure_20261222_1516.py` rewrites the header of any older page file: the
  five `apex_application_install` calls before `import_begin`, and offset 0, as the ids in the file are the live ids.
  The revert files get it too. pagecheck G22 flags a file without it.

### L59 A view that builds HTML from typed values, shown unescaped by a page
- **Cause:** a column shown as `WITHOUT_MODIFICATION` needs its HTML built from safe parts. When the HTML is built in a view, the
  page file shows only a column name, so a check of the page alone cannot tell a fixed badge from typed text.
- **Fix:** every stored value joined onto HTML goes through `apex_escape.html`, in the view or query that builds it; look inside
  the view for each `WITHOUT_MODIFICATION` column. `apex_escape.html` also turns `/` into `&#x2F;`, which can show up in downloads
  and searches: `replace(..., '&#x2F;', '/')` around the escaped text is safe between tags (never inside an attribute or a
  script). Compare old and new output for every row, and test with `<img src=x onerror=alert(1)>`.

### L60 A typed field turned into a pick-several list rewrites old values on the next save
- **Cause:** the item splits, trims and joins its value again; the form process writes every column.
- **Fix:** count the stored values that the split and join would change. Add an After Submit process before the form process:
  when old and new are the same once the spaces round the separator are taken out, put the old value back; else store one
  agreed form. `p_multi_value_trim_space` does not trim what the browser gets (seen live: `Bovine`, ` Ovine`), so an official
  name with a space in front can be picked a second time: a Before Header process after the form's load process (L53) takes
  the spaces out of the item. Keep `p_lov_display_extra` YES so values outside the list are not lost. Simulate the step in SQL over the table.
- **Values outside the list, Select One / Select Many (23 Dec 2026):** a Select One with `p_lov_display_extra` YES keeps a stored value
  that is not in its list and shows the value itself (seen live, page 257: a farmer who is no longer active shows as its id). For Select
  Many this is not proven: count the stored values outside the list and add the open record's own to the list query (a third
  `union all` over `apex_string.split(:ITEM, ',')` that leaves out the listed ones; needs fetch on search N).

### L61 A value from a closed dialog shown with showPageSuccess without escaping
- **Cause:** the message is treated as HTML, and the number is text a user can type (stored XSS).
- **Fix:** `apex.util.escapeHTML(String(value || ""))` round every item or dialog value in the message, once, in the JavaScript.

### L62 A button stops submitting, but its request name stays in the page
- **Cause:** only the button, its process and its branch were changed.
- **Fix:** after removing or redirecting a submit button, search the page for its request name in `:REQUEST` tests and in
  `REQUEST_IN_CONDITION` lists, and take it out. An exemption nobody needs is a way past the check.

### L63 A rich text item saved in a VARCHAR2(4000) column
- **Cause:** pasted formatting on every cell, a 4000-byte column, and no check of the length.
- **Fix:** a CLOB column for text that may hold tables or pictures. Otherwise check before submit in JavaScript (count bytes, a line
  break as CR+LF, and measure again after `setValue`, as the editor rewrites the HTML) and add a `lengthb` validation. A message
  about a hidden item must say how to show it.

### L64 A trigger that keeps a second column in step with a text column
- **Cause 1:** the trigger compared the old column as it is. A browser posts line ends as CR+LF, the database had written LF, so a save of an
  older page without any change looked like a change and emptied the CLOB.
- **Cause 2:** a reset copied both columns in one UPDATE; the trigger saw the CLOB change and wrote its own text over the copied one.
- **Fix:** compare without CR and without spaces at the end; and check every copy, reset and restore that sets both columns at once.
- **Also:** a CLOB / BLOB column cannot be named in `before update of ...` (ORA-25006 at install): use `before update` and compare in the body.

### L65 A rich text item: what an empty or missing editor sends
- **Seen:** the same page and day, by review. An emptied editor can send `<p><br></p>`, and an editor that did not load sends nothing.
- **Cause:** the first was not seen as empty, so old notes stayed; the second would have been saved as "emptied".
- **Fix:** decide "empty" on the cleaned text, and stop the save in the browser when the editor's own element is not on the page.

### L66 Help text shown on the form, and a hover box that closes by itself
- **Cause:** wording the user only looks up now and then took room in the form. The box closed on every scroll event, but Tab scrolls the page to the
  control, and other parts of the page scroll too; and the timer closed all boxes, not its own.
- **Fix:** show such wording on hover of the control itself. Use a popover (`popover="manual"`), so the region's overflow cannot cut it off;
  inside the control's wrapper, so the mouse can move into it; also open on keyboard focus and tap, Escape closes. On scroll move the box with its
  control. Each control closes only its own box. A locked control is `aria-disabled`, not `disabled`, so hover and focus still work.

### L67 Fields that look editable to people who cannot save them
- **Cause:** the Save button had a condition, the regions holding the form items did not; and one submit button saved only part of the form.
- **Fix:** every region with form items gets the Save button's condition, turned round, as its read-only condition
  (`p_plug_read_only_when_type` EXPRESSION, `..._when`, `..._when2` PLSQL). With more than one submit button, each region is read only for whoever
  sees only the button that does not save it.

### L68 Access that depends on a field the user may change
- **Cause:** an access function reads columns (partner, manager, owner ...) that an ordinary edit right can change, and the save process
  never compared the old value with the new one.
- **Fix:** list the columns every access function reads. For each one a form can change, the save process compares old and new and refuses
  people who would give themselves access. Keep the list in the access function short, and ask for the role itself, not for "a FULL level plus
  a firm-wide scope", which two smaller roles can add up to.

### L69 "Looked up once per query" in a view, but repeated for every row
- **Cause:** Oracle merges the one-row query into the rest, so each function call in it runs again for every row (25,372 calls for 8,000
  rows; `where rownum = 1` does not stop it). And the access function ran once per task, before the cheaper tests written above it.
- **Fix:** in the one-row query write each look-up as its own `(select pkg.f(...) from dual)`: it runs once (3 calls). Decide access once per parent
  record, not per child: `case when me.sees_all = 'Y' then 1 when <cheap link> then (select case when pkg.has_access(me.user_id, t.parent_id) = 'Y' then
  1 else 0 end from dual) else 0 end = 1`. CASE keeps the order, an OR does not; a number as the result lets Oracle remember many answers.
- **Check:** compare the rows of the old and the new rule for every kind of user before installing. `WITH FUNCTION` lets the read-only login run the
  package's rules on simulated rows. Count the calls (`dbms_application_info.set_client_info`), and time repeated runs: the first one is mostly parsing.

### L70 A status that says "fine" when nothing is known
- **Cause:** `if days < 0 ... elsif days <= 14 ... else 'ON_TRACK'`: every comparison with an empty value is unknown, so it falls through to ELSE; and
  `else days || ' days'` joins text to nothing.
- **Fix:** give "not known" its own code, colour, count and place in the sort order; end such a CASE with a tested WHEN, not an ELSE. Try each page with
  empty dates, no child records, one record, and many late ones.

### L71 A classic report that ignores its query's ORDER BY from the first visit
- **Cause:** when the first column of a classic report is visible and sortable and no default sort is set, APEX sorts by it on the first view and saves
  that as the user's sort. Reports whose first column is hidden (the ID) had no such preference and kept the query's order.
- **Fix:** put a hidden column (the key) first in the query, or switch sorting off (`p_disable_sort_column=>'Y'`), or set a default sort. The saved
  sort outlives a reinstall (L11), so also give the region a new id. Check: `apex_workspace_preferences` where `preference_name like 'FSP%SORT'`.

### L72 A heading that sorts dates and days as text
- **Fix:** the visible column is the date / number / rank itself, and its HTML expression (or link text) shows the text from a hidden column beside it. Make
  the sort value never empty where the text or a link must show for empty ones too (`nvl(d, date '9999-12-31')`).

### L73 Two roles that add up to more than either gives
- **Cause:** "may they" was `has_permission(user, X)` and "which records" was `get_user_scope(user)`: the permission of one role met the widest scope of
  another. A page process that asks `require_permission('X')` next to a record check has the same hole.
- **Fix:** ask one question per record: does permission X reach it, through a role that grants X (`has_engagement_access(user, id, 'X')`). The same for a level: the
  Full level counts only within the scope of the role that gives Full. Then go through every place that asks only "has the right somewhere": a link in a
  row (it now leads to a refusal), a download region, a change log, a count over two scoped views that no longer cover the same records.
- **Check:** run old and new rules side by side for every single role (nothing may change) and every pair and triple (an answer "yes" must come from rights
  that each reach the record). The packages' own functions run as local functions of a read-only block, on simulated links to a record.

### L74 Editable grids are not in the regions view
- **Fix:** `APEX_APPL_PAGE_IGS` where `is_editable = 'Yes'`.

### L75 "May the user add here?" read from authorization schemes only
- **Fix:** let APEX judge the component: `apex_plugin_util.is_component_used` with its scheme id, condition type and expressions (build option too), for the
  button, the region and every region around it. When it cannot be told, the answer is no.

### L76 A service worker hook that "returns" to skip APEX's caching does nothing
- **Fix:** in *Function and Global Variable Declaration* (it runs before APEX adds its listeners) add a `fetch` listener of your own that calls
  `event.stopImmediatePropagation()`; then answer with `respondWith`, or leave the request to the browser. Model: `offline_kit/files/offline-kit-sw.js`.

### L77 A script's global with the same name as an element's id
- **Fix:** test for something only the script has (`window.offlineKit && window.offlineKit.send`), or name the two differently.

### L78 What a page keeps in the browser is shown to the next user
- **Fix:** print the signed-in user (and company) into the page and compare before anything is drawn; wipe on the sign-in page (`apex.env.APP_USER` is
  `nobody`), not only on a click on Sign Out (the menu may not be a link, and sessions also end by themselves); give what is kept an age limit.

### L79 One submit tied to one record: a hidden f50, not a cookie
- **Fix:** put `<input type="hidden" name="f50">` in that page view's `wwvFlowForm`; the process reads `apex_application.g_f50(1)`. Check user, app, page, company,
  status and `:REQUEST`, and raise when the mark does not fit. Proven on a live app on 28 Dec 2026: two records typed offline, each saved once.

### L80 A browser call that takes an address, on a page with `<base href="/ords/">`
- **Cause:** APEX pages have `<base href="/ords/">`: an empty or relative address (also in `fetch`, `new URL(x, document.baseURI)`, `register`) starts there, not at the page.
- **Fix:** give the full address (`location.origin + location.pathname`). A stand-in page for tests gets the same `<base>`.

### L81 `#NAME!ATTR#` of a column that is shown through an HTML expression
- **Cause:** in a classic report `#COLUMN#` in another column's HTML expression brings the column as it is drawn, its own HTML expression included.
- **Fix:** a hidden column with the plain value for attributes, labels and scripts.

### L82 An Ajax call from a script on every page, to a process that only one page has
- **Cause:** `apex.server.process("X")` looks for X on the page that asks, then among the application's processes; never on another page.
- **Fix:** a call used by a script on every page is an application process (On Demand). It can be called from public pages as well, so it always carries an
  authorization scheme. A stand-in server for tests refuses names the app does not have at that place (`offline_kit/test/phone_test.mjs` reads them from the generator).

### L83 "Look it up, else insert it" without a handler for the same row coming twice
- **Fix:** a nested block round the insert, `when dup_val_on_index then` look it up again, and raise only when it is still not there.

### L84 A History section that shows what the child pages refuse
- **Cause:** the history view asked one question for all tables ("may they open the parent?").
- **Fix:** in the view, give each table the right its own page asks for, on that record; deleted rows from the copy before the delete.

### L85 A second save process that checks rights after the form's own save
- **Fix:** run the extra save before the form process (the record exists already), or raise a message instead of returning quietly.

### L84 An approve dialog that sends back only the record's id
- **Fix:** the version shown (a revision number or a hash of the values) in a value-protected hidden item, given to the approve call, compared with the locked row.

### L85 What an approver reads must be made from what will be saved
- **Fix:** labels from the page, list texts from the database, no silent cut (no Approve button when it does not fit), and after the approval only the approver can save it.

### L86 A function with its own transaction does not see what its caller has changed
- **Fix:** read in the caller's transaction; put only the question that may commit (an authorization scheme) in a small local autonomous function.

### L87 A pattern with {4} in a Python f-string
- **Fix:** double the braces (`{{4}}`) in an f-string, or build that part without one; after generating, look at one pattern in the file.

### L88 Fields that are read only for the person who typed them
- **Fix:** when a page is filled in for somebody, judge permission, display condition **and** read-only condition (item, else its region, else the page) as the person who typed it.

### L89 A test script run after page imports in the same connection
- **Cause:** an import leaves its app in `v('APP_ID')`, with no session and no parsing schema. Code that asks APEX about a condition then gets an internal error, APEX **rolls back the caller's
  transaction**, and its error flag stays on for the rest of the connection.
- **Fix:** a test starts with `apex_session.detach` (when there is a session), `apex_application.g_flow_id := null` and `apex_application.g_unrecoverable_error := false`; it prints why a permission
  check failed instead of only that it did; and it checks at the end that its rows are really gone. When a test fails, read `apex_debug_messages` first: `apex_debug.error` is written there even
  with debug off.

### L90 A check before the form's save reads the row as it was
- **Cause:** an after-submit check runs before the form process, so a function that reads the table sees the old values.
- **Fix:** compare the page items the check depends on with the row, and refuse when one of them changes in the same save ("save this first, then close"); or repeat the check after the save.

### L91 A check on the past mixes a value from the history with one of today's row
- **Fix:** take every value of a past state from the history, or leave the other column out of the rule. Test with a save that changes both.

### L90 A plug-in region on the Global Page
- **Fix:** the plug-in's own PL/SQL draws that region without naming the package, with `when others` around it (`apex_debug.error`), and calls the package through `execute immediate` only.

### L91 A form's list may be a register of people
- **Fix:** anything that takes lists out of the database (offline, export, cache) needs a list of names that never go, refused on the server for every form, and shows the administrator which lists
  go, with their number of rows, before it is switched on. A field that also takes typed values needs no list.

### L92 A version number that comes from the browser
- **Fix:** refuse a version that is not a whole number in a sensible range, in the code and with a check constraint.

### L93 "In the same transaction as the page's save" and Session State Commits
- **Fix:** look at `apex_applications.session_state_commits`; with Immediate, nothing that changes an item may run between that write and the form's own process.

### L94 Putting things back after a test
- **Fix:** keep the whole row (`%rowtype`) at the start, restore every column and commit that first, then clean up the rest; a row with an append-only log is closed, not deleted.

### L95 A download link on a report, in an app with its own right to export
- **Fix:** before a report gets `csv_output` or `show_download`, look for an authorization scheme about exporting in the app; put the downloads on one page behind it, or two copies of the region.

### L96 `{if AMOUNT/}` hides a zero
- **Fix:** for a number, or a text that can be N or F, ask whether it is there: `{if ?AMOUNT/}#AMOUNT#%{endif/}`.

### L97 A step named after its result
- **Fix:** name a step after the thing ("Client data request"), and let the column or the status say whether it is done.

### L98 Tick boxes saved as "everything not ticked is off"
- **Fix:** send along which boxes the page showed and which were ticked when it opened, and write only those this person changed.

### L99 A Before Header process that loads tick boxes runs again after a refused save
- **Fix:** leave the process when the request is one of the page's own saves: `if :REQUEST in ('CREATE', 'SAVE') then return; end if;`.

### L100 Going to the new record after Create
- **Fix:** hand over the address only when the person may open the record; otherwise say that it is made.

### L101 A list that starts with a comment, again (G23)
- **Cause:** a lesson without a check depends on somebody remembering it.
- **Fix:** pagecheck G23. When a lesson can be checked in the file, write the check the same day.

### L102 A Save process that had never worked
- **Cause:** a page item is text; SQL wants one type for all branches of a CASE. In PL/SQL the same line works, which hides it.
- **Fix:** `to_number(:P37_AMOUNT)`; lint rule E35.

### L103 Let APEX compile the whole app
- **Fix:** `app_check.sql <app>` after an install and after an upgrade. Keep the list from before to compare with. Not every line is a fault that hurts: look at the activity log for who uses the page.
- **Reports need opening too:** the checker compiles, it does not run. A test that opens every report (`apex_region.open_query_context`, one row) must have a time limit in a second session, retry a
  fault in a fresh APEX session on the report's own page (one failing report spoiled every grid after it), and run on a copy, never on the live database.

### L104 Which version is this?
- **Fix:** the first line of every check prints the Oracle and the APEX version it found. Test for the feature, not for a number. Missing means SKIPPED, not passed. `pagecheck.py --apex <version>`
  (G24) compares the files with the database.

### L105 A column with a list of values that is not there
- **Fix:** show it as plain text, or give it a list. To find them in every app:
  `select application_id, page_id, column_alias from apex_application_page_rpt_cols where display_as_code like '%LOV%' and named_list_of_values is null and inline_list_of_values is null`,
  and the same in `apex_application_page_ir_col` (`display_text_as`, `named_lov`, `rpt_lov`).

### L106 A photo upload that takes phone photos nobody can show
- **Cause:** many phones save photos as HEIC. Browsers other than Safari, and MaxPrint, cannot read it, and nothing said so.
- **Fix:** look at the first bytes when a photo is chosen (bytes 5-8 `ftyp`, then `hei` / `hev` / `mif1`), turn it into JPEG in the browser (heic-to from jsDelivr
  with an integrity hash, loaded only then: 2 to 4 seconds) and put it in the upload with a `DataTransfer`, then trigger `change`; hold the submit back meanwhile
  (`apexbeforepagesubmit`, `apex.event.gCancelFlag = true`). For an iPhone set `accept` to `image/jpeg,image/png`: it converts the photo itself. The server refuses
  anything that is not a JPEG or PNG, by its bytes. Test in headless Edge with real photos, on a local web server (`--virtual-time-budget` stops the converter's worker).
  Do not raise `apexbeforepagesubmit` by hand on a live form to test the hold: a security check (Turnstile) that listens to it can send the page afterwards. Call the
  handler's own code, or test on a copy.

### L107 A file check that looks at one name while the save takes several
- **Fix:** check exactly what the save will take: loop over `apex_string.split(:ITEM, ':')`, test every file, and refuse when the number of files found is not the one expected.

### L108 A list with its own fields, drawn by PL/SQL
- **Fix:** the script fills the item on every Save, with `[]` when there is no list; the server refuses a missing list, so a script that did not run never loses typed values quietly. Keep *Reload on Submit: Only for Success*, or a refused save
  draws the list again from the database. Give the block `box-sizing: border-box` for everything in it. `apex.page.warnOnUnsavedChanges(null, fn)` (after `apexreadyend`) covers fields APEX does not know. A region that is refreshed does not run
  the page's Before Header check: check the right in the function too.

### L109 A bar that should stay at the bottom of the screen
- **Fix:** put it on the row: `.row:has(> .col > .my-bar) { position: sticky; bottom: 0; z-index: 5; }`, the bar as the last region of the page. Test by scrolling, not with a picture of the whole page.

### L110 One switch for several things forgets what each was
- **Fix:** a switch changes what it stands beside. For things that belong together, say so on the screen, and refuse the one combination that makes no sense, with the reason.

### L111 A list limited to what the person may see erases a stored value
- **Fix:** always add the stored value to the list, with a neutral text when the person may not see the record, or make the item read only.

### L112 A button position that the region's template does not have
- **Cause:** the position was copied from an older export, where the region had another template. Lint and pagecheck do not read templates.
- **Fix:** read the slots of the template first: `select template_name, template from apex_application_temp_region where application_id = :app and template_name = 'Standard'`. A button under
  the fields is `CREATE` (right) or `CLOSE` (left). With *removeHeader* the EDIT and COPY slots are hidden too. *Blank with Attributes* has PREVIOUS and NEXT only.

### L113 A button that sends a file, on a page that reloads only for success (G25)
- **Fix:** `p_reload_on_submit=>'A'` in `create_page` on every page with an After Submit process that downloads. (A download in a Before Header process of its own page needs none.)

### L114 A hidden item filled before the header, emptied when the page is drawn (G26)
- **Cause:** `p_use_cache_before_default=>'NO'` (Source used: always) with no source.
- **Fix:** leave the parameter out for an item that a process fills. Better: do not carry the value through the browser at all; read it again in the save process.

### L115 Long columns joined inside SQL (ORA-01489)
- **Fix:** test one column at a time (`instr(upper(a), x) > 0 or instr(upper(b), x) > 0`); for a hash, hash each long column first, or build a CLOB in PL/SQL.

### L116 A public form that must answer the same for everybody
- **Fix:** check lengths (`lengthb`), lookups and formats before the account check; after it, catch everything, undo, log, and answer as always. Count the try (`public_guard.log_submit`) before the save.

### L117 A script file's global that comes from a file the page does not load
- **Fix:** look in `apex_applications` / the live pages' `javascript_file_urls`, not in a file's header; name every needed file on the page. A stand-in page for tests loads only what the page file lists.

### L118 What is kept on the device carries its owner, and Sign Out is watched on every page
- **Fix:** the watcher goes on the Global Page (Sign In included); every kept record holds the owner (name and account number) and only that owner's are shown; after Sign Out a flag stops all writing, also in
  other tabs (`storage` event).

### L119 A file changed after it was handed over, with the same `?v=` stamp
- **Fix:** once an install list has been given, every changed file gets a new timestamp and the pages a new `?v=`, whether or not the user said it is installed. After an install, fetch each script at the
  address the page uses and compare it with the repo. See L14.

### L122 A log that public pages can write to, with one limit for everybody
- **Fix:** people who are not signed in get their own, lower limit (an hour and a day), and one row says that a limit was reached.

### L121 An app-wide error handler that overwrites the page's own message
- **Fix:** show `p_error.message` when it does not repeat the database's text; log the error behind it. `app_template/db/09_app_error_log.sql`, `PAGE_MESSAGE`.

### L120 A dialog that hands the next page's address to the page behind it
- **Cause:** `apex_page.get_url` called on a modal dialog page wraps the address of a normal page into an action for that dialog; after the close there is no dialog to act on.
- **Fix:** `apex_page.get_url(..., p_plain_url => true)` for an address that leaves the dialog in an item. The page behind may also take `target` out of such a wrapper.

### L123 A page changed from its live export on APEX 26.1
- **Fix:** anchor on the component itself: new columns go right after the report's own last `create_report_columns`, never before "the next" component. `scripts/_build/live_page.py` starts from the live export,
  changes only texts that are there exactly once, and writes the page and its revert with a safe import target.
- **Also different in a 26.1 file:** `p_version_yyyy_mm_dd=>'2026.03.30'`, `p_release=>'26.1.6'`; `p_static_id` on regions, buttons, processes, validations and dynamic actions; the script of a JavaScript action
  is `p_attributes=>wwv_flow_t_plugin_attributes(wwv_flow_t_varchar2('js_code', '...')).to_clob`, no longer `p_attribute_01`.

### L124 A list query that was once stored as PL/SQL
- **Cause:** APEX decides the language from the first word when the page is imported, and writes it into every later export.
- **Fix:** take the comment away **and** the `p_lov_language=>'PLSQL'` line: a query list has no such line. Only removing the comment leaves a query that is run as PL/SQL.

### L125 A long script in a dynamic action (G27)
- **Fix:** under 4,000 characters, short comments in the script and the explanation in the generator and the reference doc, or a static file. The generator asserts the length. Try the script in a headless browser with stand-ins for `apex` before it goes out.

### L126 A page's own colour loses to Oracle's dark style (G28)
- **Cause:** theme style "Redwood Light Dark" paints the body dark. Our inline rule was `body.t-PageBody { background: #fff }`. In 24.2 Oracle's rule was `.rw-mode-body--dark` (one class), in 26.1 it is `.rw-mode-body--dark:not(.t-Dialog-page,.t-PageTemplate--drawer)`, which counts as two.
- **Fix:** name the class twice: `body.t-PageBody.t-PageBody { ... }`. G28 finds the weak form.

### L127 After an APEX upgrade or a theme change: look at every app, old against new
- **Fix:** `scripts/_build/apps_look.mjs` opens each app's first page in a private headless browser, counts text that is hard to read and saves a picture. Run it a second time with the old version number as last argument: Oracle's old theme files are put in place of the new ones, so the same page shows as before the upgrade. `apps_look_diff.py <old> <new>` lists the differences, biggest first (68 apps, about 2 minutes). Large photos may still be loading: look at a high share before calling it a fault. Then compare the class, variable, icon and `apex.*` names of Oracle's old and new files, and search the exports for those that are gone (26.1: no icon, 10 style names, no script function).
- **Trap:** a headless browser with the PC user's profile fills in saved passwords: always a fresh profile and `Target.createBrowserContext`, and delete the profile afterwards.

### L128 One connection that stays open, a yes for every job
- **Fix:** `scripts/_build/stay_connected/stay_connected.py <work folder>` (how to start it: its header). Collect the work in one job, say in chat what it does and how to undo it, wait for the yes, then put the file in `jobs\`. Read-only jobs need the yes too. No `exit` in a job. The user then types Y and Enter in the tab; Enter alone runs nothing.
- **A failure must not close it** (user, the same day: "If it fails, don't disconnect from the session"). Our install files hold `whenever sqlerror exit`, which disconnects; without that line the steps after an error run on and the last one commits half a page. `make_job.py` in the same folder builds the job from the files: every step runs only when all before it worked, unfinished work is rolled back, and the job first proves its stop with an error on purpose. Compare the steps in the job with the files before it is queued, and queue it only when that check says yes.
- **Trap:** Git Bash turns `/nolog` into a path: `export MSYS_NO_PATHCONV=1` when testing SQLcl from it.

### L129 A Delete that is switched off is not gone
- **Fix:** when nobody deletes, take it out of the form region: Allowed Operations without Delete (`p_edit_operations=>'i:u'`). Scanner check `hidden-delete`.

### L130 "Read-only when filled" is open when the page is opened without arguments
- **Fix:** fill the owner (client, company, employee) from the signed-in user in a process Before Header, after the form's own initialization, and check it again in a validation with Always Execute. Stop the page when the user has no owner.

### L131 The file type a browser sends is not a fact
- **Fix:** store a type worked out from the ending (the check has compared it with the content); unknown = `application/octet-stream`. Count that every name sent is really an uploaded file: a name the check does not find is skipped, not refused (L107). Scanner check `upload-type-trusted`.

### L132 A test that asks for two users gets the first one's rights
- **Cause:** APEX remembers the result of an authorization scheme (evaluation point once per session). In one database connection that memory is still there after `apex_session.delete_session` and a new `create_session`. Visitors are not affected.
- **Fix:** `apex_authorization.reset_cache` right after every `create_session`; ask for the user who must be allowed as well as for the one who must not; print what the role check, `is_authorized` and the component check each say. Lint W44.

### L133 A button that a script adds to a public form is switched off for up to 25 seconds
- **Cause:** `TURNSTILE_API.render` switches off every `button` in the form after `apexreadyend`, until the security check has its answer (25 seconds at most).
- **Fix:** a link with `role="button"`, `tabindex="0"` and Enter / Space, as `button()` in `public_form/form_keep.js`. Test with every real button of the form switched off.

### L134 "Kept for 3 hours" that starts again by itself
- **Cause:** the time of saving was taken for the time of the last change; the age was tested only when reading.
- **Fix:** write only when the answers differ from those last written; remove old ones on every opening of the page and every minute. The whole standard: `features/public_forms.md`.

### L135 The timer of a submit that waits fires on the next one
- **Fix:** one variable for the timer, `clearTimeout` when the submit is sent and before a new one starts; start the timer before anything that can fail (a spinner), so that a form can never stay held.

### L136 "Success!" under a form that is not sent yet
- **Fix:** a check that needs nothing from the person stays out of sight; when it does, it says that it does not send the form. Nothing but the thank-you page says success.

### L137 The key column of a report refuses "not available in the browser" (G29)
- **Cause:** 26.1 exports write `p_available_clientside=>'N'` on nearly every report column, so the converter put it on all. The primary key column (`p_is_primary_key=>'Y'`) never has it.
- **Fix:** leave it out on the key column. When a 24.2 generator is turned into 26.1, compare every value with real 26.1 exports before
  the install: values no export has, and parameters every export has, are the suspects. The parameter names alone (all accepted here) do not show it.

### L138 The page every sign-in leads to needs a role that not everybody has
- **Fix:** the home page opens for every signed-in user; its cards and menu entries carry the roles.

### L139 "Switched off" that does not reach an open browser
- **Fix:** the role check asks for an active account; switching off, a reset and the page-walking stop call `apex_authentication.remove_persistent_auth(p_username => ...)`. Never with an empty name: that signs out the whole workspace. It ends the user's own session too.

### L140 The security check's answer is older than the upload is long
- **Cause:** Cloudflare's answer is good for 5 minutes and was checked only once the files had arrived. Besides, the script gave up after 40 silent seconds and then sent all files, only to have the reason logged; and its last try drew the box inside a part of the page that had been moved out of sight.
- **Fix:** confirm the answer by a small call before the upload and give a one-time pass (`TURNSTILE_API.PRECHECK`, `CHECK_CALLBACK`); never send files after a failed check; photos made smaller on the phone; a window with the progress. Whole standard: `features/public_forms.md`. Test with an upload of more than 5 minutes.

### L141 `apex.server.process` inside an `apexbeforepagesubmit` handler lifts the hold on the submit
- **Cause:** the handler set `apex.event.gCancelFlag = true` and then made a call to the server; `apex.server.process()` sets the flag back to false, so the form left at once with an answer that the call had just used up. The tests passed, because the test page had a stand-in for `apex.server.process` that did not touch the flag; cases that started without an answer used a timer and were right.
- **Fix:** start the call after the handler has returned (`setTimeout(..., 0)`) and set the flag as the handler's very last statement. Test with APEX's own JavaScript and only the server's answers faked, and with a real submission before the install is called finished.

### L142 A page without its fields on APEX 26.1 (G30)
- **Cause:** a 26.1 region says where its fields go (`p_plug_item_display_point`). Left out, nothing is stored and APEX draws the region without them: no error, and the dictionary lists the fields as usual. Pages upgraded by APEX itself have ABOVE.
- **Fix:** write `'ABOVE'` on every region with fields. The comparison with real exports had listed this parameter as "always there, missing here" and it was passed over: every line of that list is checked before an install. And open every kind of page once before the app goes on. To find it in all apps: `select application_id, page_id from apex_application_page_regions where items > 0 and display_item_position_code is null`.

### L143 The app-wide rule "Must Not Be Public User" blocks the public pages too
- **Fix:** an app with public pages gets no app-wide rule (*No application authorization required*), and a role on every page (`authorization_scheme is null` on a page that needs a sign-in: none). Open every public page without a sign-in after changing that setting.

### L144 A search that looks at the stored text while the list shows a cleaned one
- **Fix:** the filter cleans both sides the way the column is shown (`regexp_replace(trim(x), ' +', ' ')`). Test: every name as shown must find its own row.

### L145 A status 200 and the right title taken for "the page opens"
- **Fix:** look for the page's own field or text, not for the status or the title, and open a dialog page through the link that people use.

### L146 A phone page wider than the screen although every part fits
- **Cause:** words hidden for screen readers (`position: absolute`) inside a part that scrolls sideways are not held by it unless it is `position: relative`; and Oracle's theme gives the body a least width of 20rem, which grows with the text size.
- **Fix:** `position: relative` on the scrolling part; `html body.t-PageBody { min-width: 0; }` in the app's style sheet. Measure `scrollWidth` at 375 px, also with the root font at 130%.

### L147 A page installed over somebody's change in App Builder, and nobody looking after the install
- **Fix:** `make_job.py` (L128) puts three checks around every page file, in `page_guard.py` next to it. Before: the page is exported again and must be word for word the page our file was made from. After: every component with its id must be there and nothing else, and the page is opened inside the database; if not, the page exported a moment before is put back and compared. Record: a line in `<SCHEMA>/installed.tsv`, and the page as APEX now holds it in `pages/_generator/live/`, ready as the source of the next change. Commit both after the job.
- **What to compare with:** the `_revert.sql` of `live_page.py`, or the copy kept after our last install. A file we wrote is never word for word what APEX exports (45 of 45 pages), so without such a copy the job stops and asks (`--no-base N`, only after looking at the live page and with the user's yes).
- **Limits:** a page that refuses the test user is reported NOT SEEN, never as good: open it yourself. Database scripts earlier in the same job stay in when a page is put back. Files installed in SQL Developer are not in the record.
- **Opening the page:** the made-up test user is sent to the sign-in page by most of our apps, so the first real installs (1 Jan 2027, two pages) both said NOT SEEN. `--open-as <account>` shows the page as that person sees it, without a password; the visit stands in the activity log under that name, so ask the user which account.
- **Trap (the review before commit found these):** a check that crashes, a lost connection or an answer left from the file before must never read as "good": every answer starts as NO, a `new_value` variable is set to UNKNOWN before its query, and a page is looked at only after the file has saved its work.
- **Tests:** `page_guard_test.py` after every change to the runner; `--db` runs whole jobs in SQLcl with emptied install steps, `--db <case>` only some.

### L148 A public form whose needed fields only the server checks: the refusal comes after the upload and leads nowhere
- **Cause:** the fields had the red star but Value Required was off (they are needed for some types only), so `apex.page.validate` found nothing. The message stood at the top of the screen while the cursor went back to Submit, 3,700 pixels below the empty field (the closing upload window gave it back). Nothing said that the documents were kept.
- **Fix:** before the security check and the upload, look at every field that is shown, has the star (`.is-required`) and is empty; mark each, name them in one message, bring the first into view with the cursor in it. After a refusal by the server: its message, "your answers and documents are still here", and the same jump, after the window has closed.
- **Test:** for every type on the form, press Submit on an empty form and compare the marked fields with the page's own validations: one too many would stop people the server accepts.
- **Also:** a look-up with a limit per address is not repeated for the same question (putting a draft back asked three times).

### L149 A double click that became a single click: the second click undoes the first
- **Cause:** a row played on double click; changed to one click with "the one playing: pause it", the second click of people's old double click paused it again.
- **Fix:** first line of the click handler: `if (e.detail > 1) { return; }` (a click by keyboard has detail 0 and still works).

### L150 A style rule on a class name of the Cards region that is not there
- **Fix:** use `.a-CardView-items:has(.our-class)`; try every new rule on the live page (a style element added in the browser) and read the computed value before building the file.

### L151 One class name for two things in two style files of an app
- **Fix:** search every style file of the app for a class before using its name; scope page rules under the page's own root class.
- **Phone check without a phone:** in a signed-in tab, copy the page into an `iframe` of 390 pixels with `srcdoc` (scripts left out): media queries answer to the frame, and pages that forbid framing still work.

### L152 apexbeforerefresh / apexafterrefresh expected from a Cards region
- **Fix:** call your own function where the page's script refreshes, and on the `change` event of the items whose dynamic action refreshes. Before relying on an event, listen for it on the live page.

### L153 A region shown "only when it has rows" with a condition wider than its query
- **Fix:** the EXISTS condition reads the same view with the same filters as the query.

### L154 The title of a Cards region does not show
- **Fix:** show it by the region's id (`#my-region .t-CardsRegion-title`: position, clip, size, overflow); a class alone lost against the theme's rule.

### L155 A file from outside (an e-book, an HTML or SVG upload) shown in a frame of our own site
- **Fix:** never trust the type the file gives itself, clean everything and give it one of two known types; take out those elements too; as a second wall put a Content-Security-Policy `meta` first in the head (`default-src 'none'`, pictures and styles from `blob:` and `data:` only). Test with a file that does run without the cleaner.

### L156 A log of failed sign-ins that keeps the typed name
- **Fix:** keep the name only when an account has it, else a salted fingerprint (which can still be counted for the lock).

### L157 The sign-in function replaced in the same script as the package it calls
- **Fix:** look for compile errors (DBA_ERRORS / USER_ERRORS) after the packages and before the sign-in function is touched.

### L158 `:ITEM is null or id in (select ... from table(pkg.fn(:ITEM)))` in a region query
- **Fix:** only `id in (select ... from table(pkg.fn(:ITEM)))`, and let the function give all ids for an empty item.

### L159 A signed link, or any function, in the select list of a long list
- **Fix:** the cards carry a key, and one Ajax call gets the links of those on the screen.

### L160 A sheet over the page (position: fixed) inside the side column
- **Fix:** hide the bars while it is open, and test with `elementFromPoint` on the button that nothing lies over it.

### L161 A key item without item protection, in an app where any other page is unrestricted
- **Cause:** "Arguments Must Have Checksum" guards the page that the address names, not the items: an item of another page can be set through any page that is unrestricted.
- **Fix:** a key item that decides whose record is open always gets its own protection (`p_protection_level` 'B' when links in e-mails set it, 'S' otherwise), and every page of the app gets page protection, template pages such as sign-in too. Look at the whole export, not only at the pages that change.

### L162 A chosen photo that the phone takes away again before Submit
- **Cause:** the browser only points to the file. Changed, deleted or no longer allowed (cloud photos, the app was in the background), the upload fails before it starts, with status 0, and no server log shows it. Tests with files that stay on the disk never find it.
- **Fix:** on Android take a full-size copy when the file is chosen (`file.arrayBuffer()`, then a new `File`), use it only when it can be read back, and keep the original otherwise; test-read every file just before sending; name the document that cannot be read and ask for that one only.

## Template for a new lesson

```
### Gn / Ln <short name>
- **Seen:** <schema> app <id> page <n>, <date>: <what the user / the log saw, the error code>; <rolled back or not>.
- **Cause:** <what in the generator produced it>.
- **Fix:** <the rule, and the helper / generator change that makes it impossible to repeat>.
```
