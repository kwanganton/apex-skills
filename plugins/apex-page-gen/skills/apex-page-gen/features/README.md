# APEX 24.2 features not yet in our apps: what to suggest, and how to generate them

Found by comparing every component type in Oracle's 24.2 sample / starter apps with every page and export of 52
production APEX apps built with this method (8 Dec 2026). The features below appear in Oracle's samples and in
**none** (or only one or two) of those apps. Each row says when to suggest it, what it replaces, and where a working
24.2 example lives.

**Working examples.** A local clone of github.com/oracle/apex, branch `24.2`, at `~/.claude/reference/oracle_apex_24.2`
(or wherever the `APEX_SAMPLES` environment variable points). Set it up once with
`python -I sample_calls.py --setup` (in this folder): it clones the branch, unpacks each app's export into
`<app>/split/` (one file per page and per shared component), and writes `INDEX.md` (the apps) and `PAGES.md`
(every page). Take parameter names from there (rule G3), never from memory, and never from a 26.x branch (features
that 24.2 does not have).

**Copy a real call:** `python -I sample_calls.py <regex> [--app name] [-n N] [--params]` in this folder, e.g.
`python -I sample_calls.py "p_process_type=>'NATIVE_MANAGE_TASK'" -n 1` or
`python -I sample_calls.py "create_workflow_activity\(" --params`.

**Ids.** The samples write `wwv_flow_imp.id(n)` with a non-zero offset; our files use offset 0 (lesson L1): give
every component a plain id from the app's block, shared components in the shared block. Shared components
(workflows, task definitions, search configurations, automations, e-mail templates, data loads, REST sources) are
re-runnable only with `wwv_flow_imp.g_mode := 'REPLACE'` or a remove first (lesson L2).

## The catalogue

| Feature (24.2) | Suggest it instead of | Example (sample app: file) | Guide |
|---|---|---|---|
| **Workflow** (designer diagram, start / switch / wait / invoke API / send e-mail / human task / end) | a status column moved along by buttons and triggers; DBMS_SCHEDULER chains; hand-made "next step" logic | sample-approvals: `shared_components/workflow/workflows/*.sql`, pages 16, 22, 26, 31 | [workflow_and_tasks.md](workflow_and_tasks.md) |
| **Human tasks: approvals and action tasks** (task definitions, participants, actions on approve / reject, vacation rules, history) | a hand-made `approved_by` / `status` column and Approve / Reject buttons, e-mails built in PL/SQL | sample-approvals: `workflow/task_definitions/*.sql`, pages 2-9, 12, 15, 17, 20, 28 | [workflow_and_tasks.md](workflow_and_tasks.md) |
| **Unified Task List** (My Tasks, Initiated by Me, Admin) and **Workflow Console** | a report of "things waiting for me" written by hand | sample-approvals pages 3, 5, 6, 12, 25, 26 | [workflow_and_tasks.md](workflow_and_tasks.md) |
| **Search configurations + Search region** (one search box over many tables, as-you-type, result cards) | a page item + `LIKE '%'||:P_SEARCH||'%'` reports, one per table | sample-application-search (all pages), json-sample-sources page 408 | [other_features.md](other_features.md#search) |
| **Automations** (scheduled or on-demand, per row of a query, with actions) | DBMS_SCHEDULER jobs that loop over rows; "run nightly" packages | sample-data-loading: `shared_components/automations/`; apextogo | [other_features.md](other_features.md#automations) |
| **E-mail templates** (HTML with `#PLACEHOLDERS#`, used by `apex_mail.send(p_template_static_id=>...)`, workflow and task "Send E-mail") | HTML e-mail text concatenated in PL/SQL | sample-approvals `shared_components/email/templates/`, sample-email-authentication | [other_features.md](other_features.md#email-templates) |
| **Data load definitions** (CSV / XLSX / JSON / XML profile, column mapping, merge, error rows; `NATIVE_DATA_LOADING` process; background with execution chain) | `apex_data_parser` loops written by hand; the old Parse / Load Uploaded Data pair | sample-data-loading pages 11, 17 and `shared_components/data_loads/` | [other_features.md](other_features.md#data-loading) |
| **Execution chains** (run processes in the background with progress) | long processes that make the user wait | sample-data-loading page 17, sample-vector-search | [other_features.md](other_features.md#execution-chains) |
| **REST Data Sources** (web source modules, used by reports, forms, automations) | `apex_web_service.make_rest_request` + `json_table` in every report | sample-rest-services, sample-cards, sample-application-search | [other_features.md](other_features.md#rest-data-sources) |
| **Row actions layout** (View / Edit / Delete icons, the rest behind "⋯"; the standard when a row has two or more actions) | several link columns or text buttons per row | our template component `ROW_ACTIONS` (`template_components/`) | [other_features.md](other_features.md#row-actions) |
| **Step bar** (numbered circles joined by a line; ticks for done steps, the current one bigger with a ring; the standard for a record's status) | a text status alone, or a bar drawn per column whose line stops halfway | our template component `PROGRESS_STEPS` (`template_components/`); a PL/SQL function where that cannot be used | [other_features.md](other_features.md#step-bar) |
| **Actions menus on regions / cards** (`create_component_action` + `create_comp_menu_entry`, row-level "⋮" menus) | many buttons per row, link columns | sample-approvals page 2, strategic-planner, universal-theme-reference | [other_features.md](other_features.md#actions-menus) |
| **Combobox, Select Many** items (24.1+: chips, multi-value, manual entries) | shuttles, multi-select lists, popup LOVs used for tags | universal-theme-reference page 1601 | [other_features.md](other_features.md#items) |
| **IR computations, group-by, IG charts, column groups** saved in the default report | doing the maths in the SQL for every report | sample-reporting, sample-charts, sample-interactive-grids, team-calendar | [other_features.md](other_features.md#report-extras) |
| **PWA** (installable app, shortcuts, screenshots, Share dynamic action, push notifications) | a phone bookmark | apex-pwa-reference, apextogo | [other_features.md](other_features.md#pwa) |
| **Document generator / report layouts** (Word / PDF templates filled from a query) | HTML-to-PDF hacks, hand-made print pages | sample-document-generator, customers (`create_report_layout`) | [other_features.md](other_features.md#documents) |
| **AI configuration / vector search** (24.2 `create_ai_config`, Show AI Assistant, Generate Text with AI) | — (new) | sample-vector-search | [other_features.md](other_features.md#ai) |
| **Text messages, build options, help text** | text hard-coded in pages; commented-out features | most samples (`create_message`, `create_build_option`) | [other_features.md](other_features.md#housekeeping) |

Also rare in our apps (one or two apps only), worth suggesting where they fit: Display Image, Tree regions, Range
and QR code items, Markdown editor, application settings (`create_app_setting`), shared LOVs (`create_list_of_values`:
inline LOV queries repeated on many pages), page groups.

## How to suggest

When building or changing a page, if the page does by hand what a feature above does natively, say so in one or two
lines: the feature, what the user gains (design, less code, audit history, notifications), and the example to look
at. Build it only on the user's yes. When the user agrees, read the guide, copy calls from the sample with
`sample_calls.py`, write them through the generator's `call()` helper, run pagecheck and the lint as usual, and
add a lesson if anything fails on import.
