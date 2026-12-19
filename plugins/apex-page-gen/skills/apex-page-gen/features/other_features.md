# Other APEX 24.2 features missing from our apps: how to generate them

Calls below are copied from the 24.2 samples (local clone, see `README.md`). For anything not shown, print the real
call with `python -I sample_calls.py "<regex>" --app <name> -n 1`. Ids: plain numbers from the app's block (L1);
shared components in REPLACE mode (L2). Code inside: `apex-lint` rules and the comment rule.

<a id="search"></a>
## Search configurations + Search region

One search box over several sources, results as a list with title, subtitle, badge and icon, search-as-you-type.
Suggest it for any "find a customer / order / document" page, or a global search in the navigation bar.
Example: sample-application-search (every page), json-sample-sources page 408.

```
wwv_flow_imp_shared.create_search_config(          -- one per source (table/query)
 p_id=>..., p_label=>'Cancelled Orders Search Configuration', p_static_id=>'cancelled_orders_search_configuration'
,p_search_type=>'SIMPLE'          -- samples also use 'TEXT_MANUAL' (Oracle Text index) and 'VECTOR'
,p_location=>'LOCAL', p_query_type=>'SQL', p_query_source=>'select order_id, ... from ...'
,p_searchable_columns=>'ORDER_TITLE:ORDER_STATUS:ITEMS'
,p_pk_column_name=>'ORDER_ID', p_title_column_name=>'ORDER_TITLE', p_subtitle_column_name=>'CUSTOMER_NAME'
,p_description_column_name=>'ITEMS', p_badge_column_name=>'ORDER_STATUS', p_last_modified_column_name=>'ORDER_DATETIME'
,p_icon_source_type=>'STATIC_CLASS', p_icon_css_classes=>'fa-exclamation-circle u-danger-text');
-- page: a search item (Pn_SEARCH, text field), then the region and one source per configuration
create_page_plug(p_plug_name=>'Search Results', p_plug_source_type=>'NATIVE_SEARCH_REGION'
,p_attributes=>wwv_flow_t_plugin_attributes(wwv_flow_t_varchar2(
  'custom_layout','N', 'lazy_loading','Y', 'minimum_characters','0',
  'no_query_entered_message','Enter a query to search for products.', 'no_results_found_message','No products found.',
  'results_per_page','15', 'results_per_page_type','STATIC', 'search_as_you_type','Y',
  'search_page_item','P101_SEARCH', 'show_result_count','N', 'use_pagination','Y')).to_clob);
wwv_flow_imp_page.create_search_region_source(
 p_id=>..., p_region_id=>..., p_search_config_id=>..., p_use_as_initial_result=>false, p_display_sequence=>10, p_name=>'Products_Search');
```
The result's link (to the row's form) is set in the configuration (`sample_calls.py "create_search_config" --params`
lists the link parameters). The search configuration query must apply the app's data-scope rule (each user sees only the rows they may see).

<a id="automations"></a>
## Automations

A scheduled (or on-demand) job owned by the app: a query, and actions run once or for each row, with a log in
Shared Components. Suggest it in place of DBMS_SCHEDULER jobs that loop over rows (reminders, expiries, syncs).
Example: sample-data-loading `shared_components/automations/load_employee_data.sql`, apextogo.

```
wwv_flow_imp_shared.create_automation(
 p_id=>A, p_name=>'Load Employee Data', p_static_id=>'load-employee-data'
,p_trigger_type=>'POLLING'                                   -- scheduled (the only type in the samples; for on-demand, export one from the builder)
,p_polling_interval=>'FREQ=HOURLY;INTERVAL=1;BYMINUTE=0'     -- DBMS_SCHEDULER calendar syntax
,p_polling_status=>'DISABLED'                               -- 'ACTIVE' to run; leave DISABLED until tested
,p_result_type=>'ROWS'                                       -- actions run for each row of the query
,p_location=>'LOCAL', p_use_local_sync_table=>false
,p_query_type=>'TABLE', p_query_table=>'EBA_DEMO_LOAD_EMP'   -- or 'SQL' with p_query_source
,p_include_rowid_column=>false, p_commit_each_row=>false, p_error_handling_type=>'IGNORE');
wwv_flow_imp_shared.create_automation_action(
 p_id=>..., p_automation_id=>A, p_name=>'New Action', p_execution_sequence=>10
,p_action_type=>'NATIVE_PLSQL', p_action_clob=>'begin null; end;', p_action_clob_language=>'PLSQL'
,p_location=>'LOCAL', p_stop_execution_on_error=>true);
```
Run on demand from PL/SQL: `apex_automation.execute` (not used in the samples: check its parameters in the 24.2 API reference). The query's columns are
binds in the actions (`:EMPNO`). Automations run as the app with no APEX user: write audit rows with a fixed user name.

<a id="email-templates"></a>
## E-mail templates

HTML e-mail with `#PLACEHOLDER#` substitutions, edited in Shared Components and previewed there. Suggest it wherever
PL/SQL builds e-mail HTML by concatenation (approvals, password resets, notices).
Example: sample-approvals `shared_components/email/templates/*.sql`; sent from PL/SQL in
sample-email-authentication `deployment/install/install_package_body.sql`.

```
wwv_flow_imp_shared.create_email_template(
 p_id=>..., p_name=>'Job Change Notification', p_static_id=>'JOB_CHANGE_NOTIFICATION', p_version_number=>2
,p_subject=>'Job Change for #P_ENAME# Completed'
,p_html_body=>'Hello,<br>The job change for #P_ENAME# from #P_JOB_BEFORE# to #P_JOB_AFTER# has been approved.'
,p_html_header=>'<b style="font-size: 24px;">Sample Workflow, Approvals, and Tasks</b>');
```
(Templates also take `p_html_footer` and `p_text_template`: `sample_calls.py "create_email_template" --params`.)
Send: `apex_mail.send(p_to => ..., p_from => ..., p_template_static_id => 'JOB_CHANGE_NOTIFICATION',
p_placeholders => '{"P_ENAME":"KING", ...}', p_application_id => ...)` (build the JSON with `apex_json` or
`json_object`, not by concatenation); the "Send E-Mail" process / workflow activity / task action take the template
id in `p_attribute_11` and the placeholders JSON in `p_attribute_12`. Lint rule E6 covers `apex_mail.send` bodies.

<a id="data-loading"></a>
## Data load definitions

Upload CSV / XLSX / JSON / XML into a table with column mapping, lookups, transformation rules, merge on the
primary key and error rows. Replaces the old Parse / Load Uploaded Data pair and hand-written `apex_data_parser`
loops. Example: sample-data-loading pages 11 (simple), 17 (background), `shared_components/data_loads/*.sql`.

```
wwv_flow_imp_shared.create_data_profile(p_id=>DP, p_name=>'CSV Load', p_format=>'CSV', p_encoding=>'iso-8859-1', p_csv_enclosed=>'"', p_has_header_row=>true);
wwv_flow_imp_shared.create_data_profile_col(        -- one per column
 p_id=>..., p_data_profile_id=>DP, p_name=>'EMPNO', p_sequence=>1, p_is_primary_key=>true
,p_column_type=>'DATA', p_data_type=>'NUMBER', p_selector_type=>'NAME', p_selector=>'EMPNO');
wwv_flow_imp_shared.create_load_table(
 p_id=>LT, p_name=>'CSV Load', p_static_id=>'CSV_Load', p_target_type=>'TABLE', p_table_name=>'EBA_DEMO_LOAD_EMP'
,p_data_profile_id=>DP, p_loading_method=>'MERGE'   -- samples: MERGE or REPLACE
,p_commit_interval=>200, p_error_handling=>'ABORT', p_skip_validation=>'N');
-- page: a File Browse item (Pn_FILE, storage APEX_APPLICATION_TEMP_FILES), a Load button, and
create_page_process(p_process_type=>'NATIVE_DATA_LOADING', p_process_name=>'Load File Data'
,p_attribute_01=>LT, p_attribute_02=>'FILE', p_attribute_03=>'P11_FILE', p_attribute_08=>'P11_FILE_ERROR_ROW_COUNT'
,p_process_when_button_id=>..., p_process_when=>'P11_FILE', p_process_when_type=>'ITEM_IS_NOT_NULL');
```
Lookups (`create_load_table_lookup`) and rules (`create_load_table_rule`): copy from the sample. From PL/SQL:
`apex_data_loading.load_data(p_static_id => 'CSV_Load', p_data_to_load => <blob>)`.

<a id="execution-chains"></a>
## Execution chains (background processing)

A process of type Execution Chain groups child processes (`p_parent_process_id`) and can run them in the
background, so the page returns at once and shows progress. Suggest it for loads, mass e-mails, report builds.
Example: sample-data-loading page 17:
```
create_page_process(p_process_type=>'NATIVE_EXECUTION_CHAIN', p_process_name=>'Load Data Background'
,p_attribute_01=>'Y'                 -- run in background
,p_attribute_02=>'Y', p_attribute_03=>'P17_LOAD_EXEC_ID'    -- return the execution id into an item (for progress)
,p_attribute_04=>'MOVE', p_attribute_05=>'P17_FILE'          -- move the uploaded file to the background session
,p_attribute_06=>'1', p_attribute_08=>'WAIT', p_attribute_09=>'Y'   -- one at a time per user; the next waits
,p_process_error_message=>'Only one file can be loaded at a time.' ...);
```
Progress: the `apex_appl_page_bg_proc_status` view (the sample's progress region); inside the child process,
`apex_background_process.set_progress` / `set_status`.

<a id="rest-data-sources"></a>
## REST Data Sources

A REST endpoint described once (operations, parameters, data profile) and then used by reports, forms, charts and
automations as if it were a table. Suggest it wherever a page calls `apex_web_service` and parses JSON by hand.
Example: sample-rest-services, sample-cards, sample-application-search
(`create_web_source_module`, `create_web_source_param`, `create_web_source_operation`, `create_data_profile`).
Credentials go in a Web Credential (never in the source); the module's base URL in a Remote Server. Generate the
module from an export made in the builder (its data profile is long); our generators then point regions at it
(`p_location=>'WEB_SOURCE'`, `p_web_src_module_id=>...`: copy the region call from sample-cards).

<a id="row-actions"></a>
## Row actions in a table (more than one action per row)

The standard layout for a report whose rows have **two or more actions**: one "Actions" column, last on the right,
with the everyday actions as icons and the rest behind a "⋯" button.

```
 Location               | Actions
 United States          | (eye) (pencil) (bin) (⋯)
                                              | Send email
                                              | Copy email
                                              | Export
                                              | Change status
                                              | Archive
```

**Layout rules**
- **One action:** no Actions column needed; keep the plain link or single button.
- **Visible icons:** at most three, always in this order: View, Edit, Delete. Same order on every row and every page.
- **"⋯" comes last** and holds the less frequent actions, each with an icon and a short verb label. Order them:
  contact and copy, then export or print, then change status, then Archive or Cancel at the bottom. Leave "⋯" out when
  nothing is left to put in it; never open an empty menu.
- **Not allowed on this row or for this user:** leave the action out, and keep its place empty so the other icons stay
  lined up. Hiding is only for looks: the process behind it checks the right and the row's status again.
- **Delete** (and anything hard to undo) asks first, naming the record, with a red button that says what it does.
- **Every icon button has a `title` and an `aria-label` naming the row** ("Edit Jane Smith"), as it has no text.
- The column never wraps, is not sortable or filterable, and stays out of downloads where the report type allows it. Icons are neutral grey, at least
  32px square (40px on a phone), in theme variables so dark mode works.
- **Phone:** show only "⋯" and put View, Edit and Delete at the top of its menu.
- Page-level buttons stay above the table: Export quiet, the one main action ("Add Customer") hot.

**How to build it: the Row Actions template component** (`template_components/`, 19 Dec 2026)

- **Interactive reports:** our template component `ROW_ACTIONS` as the column's display type.
- **Classic reports:** not possible. A classic report column has no template component settings and no native actions in 24.2
  (`create_report_columns` has no `p_attributes`: PLS-00306, pagecheck G14). Make it an interactive report or a Content Row.
- **Cards, Content Row and other template component regions:** their own native actions and menu (next section).
- **Interactive grid:** it has its own row menu (`APEX$ROW_ACTION`); add entries to that rather than a second menu.

1. Install the components once per app (also again after a change to them); the file is run as the schema owner:
   ```
   python -I template_components/gen_template_components.py --app 101 --workspace-id <id> --schema DEMO --out <App101/files>
   ```
   Then give the page (or the whole app) the two static files, with a stamp so browsers take a new version (L14):
   `#APP_FILES#template_components.css?v=<stamp>` and `#APP_FILES#template_components.js?v=<stamp>`.
2. The report query gives the key, the name, and a Y / N for delete. The Actions column is the key again:
   ```
   select customer_id, initcap(customer_name) customer_name, status, customer_id as row_actions,
          case when status = 'DRAFT' then 'Y' else 'N' end can_delete
   ```
   The columns named in the attributes can be hidden ones (`HIDDEN_ESCAPE_SC`), and must be in the report's
   `p_report_columns`. Set the Actions column to no sorting, filtering, highlighting or computing. An interactive
   report has no setting to leave a column out of downloads: look at a CSV and an Excel download on the first page, and
   say so if the column shows there. A report with no View or no Edit sets `'SHOW_VIEW', 'N'` / `'SHOW_EDIT', 'N'`, so no gap is kept for it;
   `'DELETE_NOTE'` is the sentence after "Delete <name>?" (default "This cannot be undone."; change it when it can).
   ```
   create_worksheet_column( ... p_db_column_name=>'ROW_ACTIONS', p_column_label=>'Actions', p_allow_sorting=>'N', ...
   ,p_display_text_as=>'TMPL_ROW_ACTIONS'
   ,p_attributes=>wwv_flow_t_plugin_attributes(wwv_flow_t_varchar2(
     'CAN_DELETE', 'CAN_DELETE', 'ROW_DATA', 'STATUS', 'ROW_ID', 'CUSTOMER_ID', 'ROW_NAME', 'CUSTOMER_NAME')).to_clob);
   ```
3. View, Edit and the menu are **native actions on the column**, after the report's own calls. APEX adds the checksum,
   checks the authorization scheme, and runs the condition for each row:
   ```
   create_component_action(p_id=>A, p_region_id=><report>, p_ir_column_id=><Actions column>, p_position_id=><EDIT position>
   ,p_display_sequence=>20, p_link_target_type=>'REDIRECT_PAGE'
   ,p_link_target=>'f?p=&APP_ID.:12:&SESSION.::&DEBUG.:12:P12_ID:#CUSTOMER_ID#', p_authorization_scheme=>...);
   create_component_action(p_id=>M, ... p_position_id=><MORE position>, p_template_id=><Menu template>
   ,p_label=>'More actions', p_button_display_type=>'ICON', p_icon_css_classes=>'fa-ellipsis-h', p_is_hot=>false, p_show_as_disabled=>false);
   create_comp_menu_entry(p_id=>..., p_component_action_id=>M, p_menu_entry_type=>'ENTRY', p_label=>'Archive'
   ,p_display_sequence=>50, p_link_target_type=>'REDIRECT_URL', p_link_target=>'#action$row-action?do=ARCHIVE&ask=Archive'
   ,p_icon_css_classes=>'fa-archive', p_condition_type=>..., p_exec_cond_for_each_row=>true);
   ```
   The generator's ids: component `7<app>900000800001`, Menu template `...009`, positions View `...010`, Edit `...011`,
   More `...012`. A menu entry can link to a page like any other, or use `#action$row-action?do=<CODE>` as here; add
   `&ask=<Verb>` when it is hard to undo: the user is asked "Archive Jane Smith?" first.
   - **Columns and items:** on an interactive report column write columns as `#CUSTOMER_ID#` and page items as `&P1_ID.`
     (as App Builder's own pages do). On a region's actions (cards, Content Row) columns are `&CUSTOMER_ID.`.
   - **Only on some rows:** on the action or entry, `p_condition_type=>'EXPRESSION', p_condition_expr1=>':STATUS = ''DRAFT'''`,
     `p_condition_expr2=>'PLSQL', p_exec_cond_for_each_row=>true`; columns are bind variables there.
   - **No empty menu:** when every entry can be hidden on a row, put the same condition (entries joined with or) on the
     MORE action itself, so the "⋯" goes too.
   - **Links:** a page target or a fixed address, never a whole address out of a column (a typed `javascript:` address
     would run); if it must be one, let the query pass only `https://` addresses. No column values in Link Attributes.
     The checksum protects only when the target page asks for it (Arguments Must Have Checksum), and that page still
     needs its own authorization scheme and its own check that the user may see this record.
4. Delete, and entries with a code, raise the event `rowaction` on the region. One dynamic action (event Custom,
   `rowaction`, on the report region) sends `this.data.action` and `this.data.id` to the server process, refreshes the
   report and shows the answer: a success message that names the record ("Jane Smith archived"), or the plain reason
   why not. When the row is gone after that, put the focus on the report's search field.
5. **The server process decides.** Icons, `CAN_DELETE`, conditions and an entry's authorization scheme only hide things;
   the browser can send any action with any id. So: a fixed list of actions, the right checked for each action, and the
   key, the user's data scope and the status in the same statement, with an error when no row was changed. `name` and
   `data` are for the screen only.
   ```
   -- Row action on a customer. In: x01 = action, x02 = customer id. Out: JSON with a message for the user.
   -- Called by: the rowaction dynamic action of the customer list.
   declare
       l_id   number := to_number(apex_application.g_x02 default null on conversion error);
       l_name customers.customer_name%type;
   begin
       case apex_application.g_x01
           when 'DELETE' then
               -- 1. the right to this action, apart from the right to open the page
               if not apex_authorization.is_authorized('Customers: delete') then
                   raise_application_error(-20001, 'You may not delete customers.');
               end if;
               -- 2. key, data scope and status together, so nothing can change in between
               delete from customers
                where customer_id = l_id and branch_id = :G_BRANCH_ID and status = 'DRAFT'
               returning customer_name into l_name;
               -- 3. no row: another branch's customer, or no longer a draft
               if sql%rowcount = 0 then
                   raise_application_error(-20002, 'This customer is not a draft any more, or is not yours to delete.');
               end if;
           else
               raise_application_error(-20003, 'Unknown action.');
       end case;
       apex_json.open_object;
       apex_json.write('message', initcap(l_name) || ' deleted.');
       apex_json.close_object;
   end;
   ```
   `:G_BRANCH_ID` stands for the app's own data scope (set on the server at sign-in, never from the page).

`gen_template_components.py --preview page.html` writes a page that shows both components with APEX's own library,
menu and theme: look at it after every change.

**State of proof:** tested in a browser that way (19 Dec 2026: menu by mouse and keyboard, the questions, focus back on "⋯",
phone 360px, dark theme), and every import parameter checked against the 24.2.4 API; **not yet installed in an app**. On
the first page that uses it check:
- the View and Edit icons, the menu after a refresh and after paging, a dialog closing;
- a row named `x" onfocus="alert(1)" y='<img src=x onerror=alert(1)>` (nothing may run) and one named O'Neil (no `&#x27;` in
  the question);
- **running the installer again**: it replaces the component (delete and insert), and it is not known whether the actions
  and menu entries of pages that use it survive. Try it on a test app first; until then, export the app before a re-run.

Then add a "Built in" line here and keep the real calls.

<a id="step-bar"></a>
<a id="progress-steps"></a>
## Step bar (where a record stands: Draft, In review, Approved, Signed)

The standard look for the progress of a record through fixed steps: numbered circles joined by a line, names below.
Use it at the top of an approval window or form section whose record moves through 3 to 6 steps.

**When not to use it:** for a form split over several pages, use the native *Wizard Progress* list template (the user
moves between pages there; here the bar only shows a status). For a history with dates and names, use a Timeline.

**Layout rules**
- **The line runs from circle to circle**, coloured up to the current step and grey after it. Draw it from the centre of
  the previous circle to the centre of this one. A piece of line per column always stops halfway between two circles.
- **Done:** green circle with a tick. **To come:** outlined grey circle with its number.
- **Current:** bigger (38px against 30px), bold name, and a soft ring, in the colour of its status: blue while it waits,
  amber with "!" when someone must act again, red with "!" when it was refused, green with a tick when the step is itself
  an achievement (Approved, Signed). Use the same colours as the status badge next to it.
- **A hint under the name only when it applies now** ("Upload a new version" while changes are requested), never a
  standing note that shows on every record.
- **Colour is not the only sign:** tick, number or "!" in the circle, `aria-current="step"` on the current step, and a
  hidden "(done)" for screen readers.
- Theme variables only, so dark mode works; step names wrap on a phone (keep them to one or two words). Known flaw: with four steps
  in a narrow region (about 230px) a word of 8 letters or more breaks in the middle ("Approve-d").
- **Five steps or more on a phone** turn into a list from top to bottom; best is three or four.
- If people act on the steps (approve, reject), a native workflow or task is the better base (`workflow_and_tasks.md`); the
  bar then only shows where it is. Inside a report column use a THEME$BADGE ("Step 2 of 4") instead.

**Built in** a live app on APEX 26.1 (19 Dec 2026, a four-step approval bar): colours, ticks and hint checked on the installed page.

**How to build it: the template component `PROGRESS_STEPS`**, installed by the same file as Row Actions (above); the page
needs only the style sheet. A region (`p_plug_source_type=>'TMPL_PROGRESS_STEPS'`, `p_template_component_type=>'REPORT'`)
whose query gives one row per step, in order:
```
select s.label,
       -- the hint, only on the current step and only while it applies
       case when s.seq = c.seq and c.status = 'CHANGES_REQUESTED' then 'Upload a new version' end note,
       case when s.seq < c.seq then 'done'                                              -- steps passed
            when s.seq > c.seq then 'todo'                                              -- steps to come
            when c.status in ('APPROVED', 'SIGNED') then 'reached'                      -- current, and an achievement
            when c.status = 'CHANGES_REQUESTED' then 'warn'                             -- someone must act
            when c.status = 'REFUSED' then 'stop' else 'now' end state
  from ... order by s.seq
```
`STATE` is in lower case, as above. Attributes `'LABEL', 'LABEL', 'NOTE', 'NOTE', 'STATE', 'STATE'` (each names a column), and
one `create_region_column` per column, as in sample strategic-planner page 141 (on 26.1 without `p_session_state_data_type`: G16). Its green is the theme's made a quarter
darker, as the white tick is hard to see on the light green of some kits. Same state of proof as Row Actions: not yet
installed in an app.

**Where the component cannot be used** (the bar is part of HTML that PL/SQL already writes, or the app does not have the
component yet): one function writes the bar with its own style, so every page that shows it looks the same and a
change of look needs no page import. Call it from a *Dynamic Content* region (`return my_pkg.step_bar_html(...);`). It
returns long HTML, so call it from PL/SQL, not from a SQL query (text over 4000 characters fails there).

```
-- The step bar. In: the step names in order; the number of the current step; its state: NOW (blue), DONE (green tick),
-- WARN (amber "!"), STOP (red "!"); an optional hint under its name. Out: HTML. Called by: Dynamic Content regions.
function step_bar_html(p_steps in apex_t_varchar2, p_now in pls_integer, p_state in varchar2 default 'NOW',
                       p_hint in varchar2 default null) return varchar2 is
    -- the style, once per bar; isolation keeps the circles under sticky page headers
    c_css  constant varchar2(4000) := '<style>'
        || '.step-bar{display:flex;isolation:isolate;list-style:none;margin:6px 0 16px;padding:0}'
        || '.step-bar li{flex:1 1 0;min-width:0;margin:0;position:relative;padding:0 4px;text-align:center;font-size:13px;'
        || 'line-height:1.3;color:var(--ut-component-text-muted-color)}'
        || '.step-bar li+li::before{content:"";position:absolute;top:20px;left:-50%;width:100%;height:3px;'
        || 'background:var(--ut-component-border-color)}'
        || '.step-bar li.is-reached::before{background:var(--ut-palette-success)}'
        || '.step-dot{position:relative;z-index:1;display:flex;align-items:center;justify-content:center;'
        || 'box-sizing:border-box;width:30px;height:30px;margin:6px auto 12px;border-radius:50%;font-size:14px;'
        || 'font-weight:700;background:var(--ut-component-background-color);color:var(--ut-component-text-muted-color);'
        || 'border:2px solid var(--ut-component-border-color)}'
        || '.step-bar .is-now .step-dot{width:38px;height:38px;margin:2px auto 8px;font-size:17px}'
        || '.step-bar .is-now .step-dot::after{content:"";position:absolute;inset:-7px;border-radius:50%;'
        || 'background:inherit;opacity:.22;z-index:-1}'
        || '.step-bar .is-done .step-dot{background:var(--ut-palette-success);border-color:var(--ut-palette-success);'
        || 'color:var(--ut-palette-success-contrast)}'
        || '.step-bar .st-now .step-dot{background:var(--ut-palette-info);border-color:var(--ut-palette-info);'
        || 'color:var(--ut-palette-info-contrast)}'
        || '.step-bar .st-warn .step-dot{background:var(--ut-palette-warning);border-color:var(--ut-palette-warning);'
        || 'color:var(--ut-palette-warning-contrast)}'
        || '.step-bar .st-stop .step-dot{background:var(--ut-palette-danger);border-color:var(--ut-palette-danger);'
        || 'color:var(--ut-palette-danger-contrast)}'
        || '.step-bar .is-done,.step-bar .is-now{color:var(--ut-component-text-default-color)}'
        || '.step-bar .is-now{font-weight:700;font-size:14px}'
        || '.step-bar small{display:block;font-size:12px;font-weight:400}'
        || '</style>';
    l_done boolean;
    l_html varchar2(32767) := c_css || '<ol class="step-bar" aria-label="Progress">';
begin
    for i in 1 .. p_steps.count loop
        -- 1. done: every step before the current one, and the current one when its state is DONE
        l_done := i < p_now or (i = p_now and p_state = 'DONE');
        -- 2. is-reached colours the line that leads to the step, is-now makes it bigger, st-... is its colour
        l_html := l_html || '<li class="'
            || case when i <= p_now then 'is-reached ' end
            || case when l_done then 'is-done ' end
            || case when i = p_now then 'is-now ' || case when not l_done then 'st-' || lower(p_state) end end
            || '"' || case when i = p_now then ' aria-current="step"' end || '>'
            -- 3. the circle: a tick, "!" or the number of the step
            || '<span class="step-dot" aria-hidden="true">'
            || case when l_done then '&#10003;'
                    when i = p_now and p_state in ('WARN', 'STOP') then '!'
                    else to_char(i) end
            || '</span>'
            -- 4. the name, "(done)" for screen readers, and the hint under the current step
            || apex_escape.html(p_steps(i))
            || case when l_done then '<span class="u-VisuallyHidden"> (done)</span>' end
            || case when i = p_now and p_hint is not null then '<small>' || apex_escape.html(p_hint) || '</small>' end
            || '</li>';
    end loop;
    return l_html || '</ol>';
end step_bar_html;
```

Map the record's status to the call in the package that owns the status, not in the page:
```
return step_bar_html(
    p_steps => apex_t_varchar2('Draft',
                               case when l_status = 'CHANGES_REQUESTED' then 'Changes requested' else 'In review' end,
                               'Approved', 'Signed'),
    p_now   => case l_status when 'DRAFT' then 1 when 'APPROVED' then 3 when 'SIGNED' then 4 else 2 end,
    p_state => case when l_status in ('APPROVED', 'SIGNED') then 'DONE' when l_status = 'CHANGES_REQUESTED' then 'WARN'
                    else 'NOW' end,
    p_hint  => case when l_status = 'CHANGES_REQUESTED' then 'Upload a new version' end);
```
An install script that holds this code needs `set define off` (the `&#10003;` tick).

**Built in:** a contract approval window and form section, 19 Dec 2026 (the same design, as a function of its package).

<a id="actions-menus"></a>
## Actions menus on regions and cards

A "⋮" button with a menu per card / row / region instead of a row of buttons. Example: sample-approvals page 2,
strategic-planner, universal-theme-reference.
```
wwv_flow_imp_page.create_component_action(
 p_id=>CA, p_region_id=>..., p_position_id=>362316004162771045, p_display_sequence=>20
,p_template_id=>362317865359806322             -- UT "Menu" action template; position id = the region template's slot
,p_label=>'Actions', p_button_display_type=>'ICON', p_icon_css_classes=>'fa-ellipsis-v', p_is_hot=>false, p_show_as_disabled=>false);
wwv_flow_imp_page.create_comp_menu_entry(
 p_id=>..., p_component_action_id=>CA, p_menu_entry_type=>'ENTRY', p_label=>'Renew Task', p_display_sequence=>10
,p_link_target_type=>'REDIRECT_URL', p_link_target=>'#action$renew?do=submit'
,p_condition_type=>'EXPRESSION', p_condition_expr1=>'apex_human_task.is_allowed(...)', p_condition_expr2=>'PLSQL'
,p_exec_cond_for_each_row=>true);
```
The position and template ids are theme ids: read them from the sample for the same region type (Cards, Template
Component), or from `apex_application_templates` in our app; they are the same in every app on UT 42 / 24.2, but
check before relying on it.

<a id="items"></a>
## Combobox and Select Many items

Chips for several values, type-ahead, optional free entries (Combobox), multi-select from a list (Select Many).
Suggest them in place of shuttles and multi-select lists, and for tags. Example: universal-theme-reference page 1601.
```
create_page_item(p_name=>'P1601_COMBOBOX', p_display_as=>'NATIVE_COMBOBOX', p_lov=>'STATIC:Display1;Return1,Display2;Return2'
,p_attributes=>wwv_flow_t_plugin_attributes(wwv_flow_t_varchar2(
  'case_sensitive','N', 'fetch_on_search','N', 'manual_entries_item','P1601_COMBO_BOX_MANUAL_ENTRIES',
  'match_type','CONTAINS', 'min_chars','0', 'multi_selection','N')).to_clob ...);
create_page_item(p_name=>'P1601_SELECT_MANY', p_display_as=>'NATIVE_SELECT_MANY', p_lov=>'STATIC2:Apple;APPLE,Orange;ORANGE'
,p_attributes=>wwv_flow_t_plugin_attributes(wwv_flow_t_varchar2(
  'case_sensitive','N', 'fetch_on_search','N', 'match_type','CONTAINS', 'min_chars','0', 'use_defaults','Y')).to_clob
,p_multi_value_type=>'SEPARATED', p_multi_value_separator=>':' ...);
```
The samples only use `'SEPARATED'`; for a JSON-array column export one item from the builder first. Saving several values: split with
`apex_string.split` in the process.

<a id="report-extras"></a>
## Report extras

Saved in the default report, so users get them without writing SQL: IR computations
(`create_worksheet_computation`) and group-by views (`create_worksheet_group_by`: sample-reporting, sample-charts),
IR column groups (`create_worksheet_col_group`: team-calendar), IG charts (`create_ig_report_chart_col`:
sample-interactive-grids). Copy each call from the sample after the IR's `create_worksheet_rpt` (rule G4: keep the
IR block together).

<a id="pwa"></a>
## Progressive Web App

Installable app with its own icon, splash, shortcuts, screenshots; Share dynamic action; push notifications.
Example: apex-pwa-reference (all features with explanations), apextogo (a mobile app built on it).
App-level settings are in `create_flow` (shell): `p_pwa_is_installable`, `p_pwa_is_push_enabled`, display, colours
(copy from `apex-pwa-reference/split/*/application/create_application.sql`), plus `create_pwa_shortcut` and
`create_pwa_screenshot`. Share action:
```
create_page_da_action(p_action=>'NATIVE_SHARE', p_attribute_01=>'Sharing a page title', p_attribute_02=>'Sharing an APEX page to the world!', p_attribute_03=>'current_page', p_wait_for_result=>'Y' ...);
```
Changing `create_flow` means a full app install (lesson L4): do it in apps built by a whole-app generator.

<a id="documents"></a>
## Document generation

sample-document-generator: PDF from Word templates + JSON through the OCI Document Generator pre-built function
(needs an OCI tenancy and a Web Credential). For plain reports, `create_report_layout` (customers starter app)
defines a print layout used by report queries. Suggest only where the user has OCI or a print server.

<a id="ai"></a>
## AI

24.2 `create_ai_config` (sample-vector-search: OCI and OpenAI configs on a Remote Server + Web Credential),
vector search configurations, the "Show AI Assistant" dynamic action. Needs an AI service account; suggest, never
add one without the user's yes (it sends data to a third party).

<a id="housekeeping"></a>
## Messages, build options, help

- **Text messages** (`create_message`): one place for user-facing texts, `apex_lang.message('MSG_NAME')` in code;
  needed for translation.
- **Build options** (`create_build_option`): switch features on / off per install (status `INCLUDE` / `EXCLUDE`);
  components point at them with `p_required_patch`.
- **Item help** (`p_inline_help_text` / `p_help_text`) instead of long labels.
