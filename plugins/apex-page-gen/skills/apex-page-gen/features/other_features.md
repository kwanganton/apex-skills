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
