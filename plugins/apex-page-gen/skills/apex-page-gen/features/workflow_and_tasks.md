# Workflows and human tasks (approvals) in APEX 24.2, by generator

Reference app: **Sample Workflow, Approvals, and Tasks** (`sample-apps\sample-approvals\split\f7870` in the local
24.2 clone). All calls below are copied from it (24.2.14 export); copy more with `sample_calls.py --app approvals`.

## What they are, in plain words

- A **task definition** (shared component) describes one kind of human task: an **Approval** (approve / reject) or
  an **Action** task (complete). It says who may act (**potential owners**), who administers it (**business
  admins**), the subject line, priority, due date, the parameters the task carries, and the PL/SQL or e-mail to run
  when it is approved, rejected, completed, expired ... A task instance is one row in APEX's own task tables, with
  its history and comments: no task table of our own.
- A **workflow** (shared component) is a diagram of steps (**activities**) joined by **transitions**: start, switch
  (yes/no or on a value), invoke a PL/SQL API, run PL/SQL, send e-mail, create a human task and wait for it, wait
  for a time, start another workflow, end. A workflow instance belongs to one row of a table (its **detail
  primary key**), keeps its own variables, and survives log-outs and restarts. The Workflow Diagram region shows
  where an instance is.
- Pages start them (**Create Task** / **Workflow** processes), list them (**Unified Task List**: My Tasks, Initiated
  by Me, Admin; **Workflow Console**) and act on them (**Manage Task** process: claim, approve, reject, delegate,
  renew, add comment ...; **Workflow** process: suspend, resume, retry, terminate).
- PL/SQL APIs: `apex_approval` / `apex_human_task` (create, complete, approve, list with `get_tasks`,
  `is_allowed`), `apex_workflow` (`start_workflow`, `get_workflows`, `terminate` ...).

**Suggest it when** a table has a `status` that people move along by hand, an `approved_by` column, Approve / Reject
buttons, or a job that "checks what's pending": a task definition gives the inbox, history, delegation, due dates and
e-mails for free, and a workflow makes the steps visible as a diagram.

**Users.** Participants are APEX user names (`:APP_USER`). With a custom sign-in that sets `APP_USER` to the
account's user name, a participant expression returns user names from the app's own accounts table (one name, or a
comma-separated list / a query for several). Keep the role check in the app's permission model: the expression looks the
names up there (e.g. every active account with the "Approver" permission).

## Build order in the generator

1. Database objects (table the workflow is about, the package its activities call): the install script, as usual.
2. Shared components, in this order, in the shared-components file (REPLACE mode, lesson L2): e-mail templates →
   task definitions (+ params, actions, participants) → workflows (+ variables, version, activities, invoke-API
   params, transitions, participants).
3. Pages: request page (Create Task or Workflow START process), details page for the task (Manage Task processes),
   task list page(s), optional workflow console / diagram page.

## 1. Task definition

```
wwv_flow_imp_shared.create_task_def(
 p_id=>...                      -- shared block id
,p_name=>'Salary Change'
,p_static_id=>'SALARY_CHANGE'   -- used by apex_approval.create_task(p_task_def_static_id=>...)
,p_subject=>'Salary Change for &INITCAP_ENAME. from &SAL. to &P_NEW_SALARY.'   -- columns of the actions query and params
,p_task_type=>'APPROVAL'        -- or 'ACTION'
,p_priority=>3                  -- 1 urgent .. 5 lowest
,p_due_on_interval=>'P7D'       -- ISO 8601 interval
,p_due_on_type=>'INTERVAL'
,p_expiration_policy=>'NONE'    -- or 'RENEW' (with p_max_renewal_count); for other policies copy from an export
,p_max_renewal_count=>3
,p_details_link_target=>'f?p=&APP_ID.:15:&SESSION.::&DEBUG.:RP,15:P15_TASK_ID:&TASK_ID.'   -- the task details page
,p_actions_sql_query=>'select ename, sal, initcap(ename) as initcap_ename, job from emp where empno = :APEX$TASK_PK'
,p_initiator_can_complete=>false   -- the requester may not approve their own request
);
wwv_flow_imp_shared.create_task_def_param(          -- one per value the task carries
 p_id=>..., p_task_def_id=>..., p_label=>'Proposed Salary', p_static_id=>'P_NEW_SALARY'
,p_data_type=>'VARCHAR2', p_is_required=>true, p_is_visible=>true);
wwv_flow_imp_shared.create_task_def_action(         -- what happens on an event
 p_id=>..., p_task_def_id=>..., p_name=>'On Approve', p_execution_sequence=>1
,p_outcome=>'APPROVED'          -- or 'REJECTED'; leave out for any outcome
,p_on_event=>'COMPLETE'         -- seen in the samples: COMPLETE, CREATE, BEFORE_EXPIRE, REQUEST_INFO, SUBMIT_INFO, UPDATE_COMMENT
,p_action_type=>'NATIVE_PLSQL'  -- or 'NATIVE_SEND_EMAIL' (attribute_11 = e-mail template id, attribute_12 = JSON placeholders)
,p_action_clob=>'update emp set sal = :P_NEW_SALARY where empno = :APEX$TASK_PK;'
,p_action_clob_language=>'PLSQL', p_location=>'LOCAL'
,p_success_message=>'Salary change approved', p_stop_execution_on_error=>true);
wwv_flow_imp_shared.create_task_def_participant(
 p_id=>..., p_task_def_id=>...
,p_participant_type=>'POTENTIAL_OWNER'   -- or 'BUSINESS_ADMIN' (workflows use 'OWNER' / 'ADMIN')
,p_identity_type=>'USER'
,p_value_type=>'EXPRESSION'              -- or 'STATIC' (p_value=>'PAT'), 'SQL_QUERY'
,p_value_language=>'PLSQL'
,p_value=>'my_pkg.approvers_for(''SALARY_CHANGE'', :APEX$TASK_PK)');
```

Binds inside a task definition: `:APEX$TASK_PK` (the row it is about), `:APEX$TASK_ID`, the params by static id
(`:P_NEW_SALARY`), the actions-query columns (`:JOB`). E-mail sent from an action: example
`job_change.sql` (NATIVE_SEND_EMAIL with `p_attribute_11` = template id, `p_attribute_12` = JSON of placeholders).

## 2. Workflow

```
wwv_flow_imp_shared.create_workflow(p_id=>W, p_name=>'Laptop Procurement', p_static_id=>'LAPTOP_PROCUREMENT', p_title=>'Laptop Procurement');
wwv_flow_imp_shared.create_workflow_variable(       -- parameters: p_workflow_id, direction 'IN' / 'OUT'
 p_id=>..., p_workflow_id=>W, p_label=>'Delivered from Stock', p_static_id=>'P_DELIVERED_FROM_STOCK'
,p_direction=>'OUT', p_data_type=>'VARCHAR2', p_is_required=>false);
wwv_flow_imp_shared.create_workflow_version(
 p_id=>V, p_workflow_id=>W, p_version=>'1.0'
,p_state=>'DEVELOPMENT'          -- 'ACTIVE' for production: activate a version before go-live
,p_query_type=>'TABLE', p_query_table=>'EBA_DEMO_APPR_LAPTOP_REQUESTS', p_pk_column=>'ID');   -- the detail row; its columns are binds
wwv_flow_imp_shared.create_workflow_variable(       -- working variables: p_workflow_version_id, direction 'VARIABLE'
 p_id=>..., p_workflow_version_id=>V, p_label=>'TaskOutcome', p_static_id=>'TASK_OUTCOME'
,p_direction=>'VARIABLE', p_data_type=>'VARCHAR2', p_is_required=>false, p_value_type=>'NULL');
wwv_flow_imp_shared.create_workflow_participant(    -- who owns / administers instances
 p_id=>..., p_workflow_version_id=>V, p_participant_type=>'OWNER', p_name=>'New'
,p_identity_type=>'USER', p_value_type=>'EXPRESSION', p_value_language=>'PLSQL', p_value=>'my_pkg.owners');
```

Activities (`create_workflow_activity`, all with `p_workflow_version_id`, `p_name`, `p_static_id`,
`p_display_sequence`, `p_diagram=>'{"position":{"x":..,"y":..},"z":n}'`):

| `p_activity_type` | Attributes (from the sample) |
|---|---|
| `NATIVE_WORKFLOW_START` | none |
| `NATIVE_WORKFLOW_END` | `p_attribute_01=>'COMPLETED'` (or 'TERMINATED') |
| `NATIVE_WORKFLOW_SWITCH` | true/false: `01=>'TRUE_FALSE_CHECK'`, `03=>'FUNCTION_BODY'`, `06=>'PLSQL'`, `07=>` PL/SQL returning boolean; branches then use `p_condition_expr1=>'TRUE'/'FALSE'`. On a value: transitions with `p_condition_type=>'EQUALS'`, `p_condition_expr1=>'APPROVED'` |
| `NATIVE_INVOKE_API` | `01=>'PLSQL_PACKAGE'`, `03=>` package, `04=>` procedure; one `create_invokeapi_comp_param` per argument (`p_workflow_activity_id`, `p_name`, `p_direction`, `p_data_type`, `p_has_default`, `p_display_sequence`, `p_value_type=>'ITEM'/'STATIC'/'API_DEFAULT'`, `p_value`) |
| `NATIVE_PLSQL` | PL/SQL block (copy from the sample: `sample_calls.py "NATIVE_PLSQL'" --app approvals`) |
| `NATIVE_CREATE_TASK` | `01=>` task definition id, `04=>` variable that receives the task id, `05=>` detail pk (`'APEX$WORKFLOW_DETAIL_PK'` or a variable), `08=>` variable that receives the outcome, `09=>` variable that receives the approver, `10=>'N'`. The workflow waits until the task completes |
| `NATIVE_SEND_EMAIL` | `01=>` from, `02=>` to, `10=>'N'`, `11=>` e-mail template id, `12=>` JSON of placeholders (`"P_ENAME":"&ENAME."`) |
| `NATIVE_WORKFLOW_WAIT` | `01=>'EXPRESSION'`, `03=>` PL/SQL expression returning the time to wait until, `06=>'PLSQL'` |
| `NATIVE_INVOKE_WF` | starts a sub-workflow (copy from the sample) |

Transitions: `create_workflow_transition(p_id, p_name, p_transition_type=>'NORMAL'|'BRANCH', p_from_activity_id,
p_to_activity_id, [p_condition_type, p_condition_expr1], p_diagram=>'{"source":{},"target":{},"vertices":[],"z":n}')`.
Binds in a workflow: the detail row's columns (`:LAPTOP_TYPE`), variables by static id, `APEX$WORKFLOW_DETAIL_PK`.

**Diagram positions:** the designer draws from `p_diagram`. Lay activities out on a grid (e.g. x step 170, y step
180), the switch's branches on separate rows; the transitions' `p_diagram` can stay minimal
(`{"source":{},"target":{},"vertices":[],"z":n}`); open it once in the Workflow Designer to tidy and re-export.

## 3. Pages

**Start a workflow** (request page, after the row is saved, sample page 22):
```
create_page_process(p_process_point=>'AFTER_SUBMIT', p_process_type=>'NATIVE_WORKFLOW', p_process_name=>'Start Laptop Request Workflow'
 ,p_attribute_01=>'START', p_attribute_02=>W   -- workflow id
 ,p_error_display_location=>'INLINE_IN_NOTIFICATION', p_process_when_button_id=>...);
wwv_flow_imp_shared.create_workflow_comp_param(      -- one per IN parameter
 p_id=>..., p_page_process_id=>..., p_workflow_variable_id=>..., p_page_id=>22, p_value_type=>'ITEM', p_value=>'P22_EMPNO');
```
Other `p_attribute_01` modes (workflow console pages): `SUSPEND`, `RESUME`, `RETRY`, `TERMINATE`.
Or in PL/SQL with `apex_workflow.start_workflow` (not used by the samples: check its parameters in the 24.2
API reference before generating it; the samples use `apex_workflow.t_workflow_parameters` for `update_variables`).

**Create a task** without a workflow (sample page 4):
```
create_page_process(p_process_type=>'NATIVE_CREATE_TASK', p_process_name=>'Submit Task'
 ,p_attribute_01=>T             -- task definition id
 ,p_attribute_05=>'P4_EMPNO'    -- item holding the detail pk
 ,p_error_display_location=>'INLINE_IN_NOTIFICATION', p_process_when_button_id=>...);
wwv_flow_imp_shared.create_task_def_comp_param(
 p_id=>..., p_page_id=>4, p_task_def_param_id=>..., p_page_process_id=>..., p_value_type=>'ITEM', p_value=>'P4_PROPOSED_SALARY');
```

**Task details page** (the page `p_details_link_target` opens; sample pages 2, 15, 17): item `Pn_TASK_ID`,
regions on `apex_human_task.get_tasks(p_context => 'SINGLE_TASK', p_task_id => :P2_TASK_ID)`,
`apex_human_task.get_task_history` and `get_task_delegates` (copy the queries from the sample page), an Actions menu (`create_component_action` +
`create_comp_menu_entry` with `p_condition_expr1=>'apex_human_task.is_allowed(p_task_id => :P2_TASK_ID, p_operation
=> apex_human_task.c_task_op_renew)'`), and one Manage Task process per action:
```
create_page_process(p_process_type=>'NATIVE_MANAGE_TASK', p_process_name=>'Approve'
 ,p_attribute_01=>'APPROVE_TASK'   -- values seen in the 24.2 samples: CLAIM_TASK, APPROVE_TASK, REJECT_TASK,
                                    -- COMPLETE_TASK, RELEASE_TASK, DELEGATE_TASK, RENEW_TASK, CANCEL_TASK,
                                    -- ADD_TASK_COMMENT, REQUEST_INFO, SUBMIT_INFO, SET_TASK_PRIORITY, SET_DUE_DATE,
                                    -- SET_TASK_PARAMS, ADD_TASK_POTENTIAL_OWNER, REMOVE_POTENTIAL_OWNER
 ,p_attribute_02=>'P2_TASK_ID'
 ,p_process_error_message=>'#SQLERRM_TEXT#', p_error_display_location=>'INLINE_IN_NOTIFICATION'
 ,p_process_when_button_id=>..., p_process_success_message=>'Task approved');
```
Copy the whole page with `sample_calls.py ".*" --app approvals` filtered to `page_00002.sql` when building one:
the easiest correct start is to generate the sample's page 2 structure with our ids and templates.

**Task list** (sample page 3, "Unified Task List" page type): a Cards region (`p_plug_template` = the app's Cards
container) on
```sql
select task_id, task_type, task_def_name, details_app_name, details_link_target, subject, initiator,
       actual_owner, priority, due_on, due_in, due_code, state_code, is_completed, outcome,
       created_on, created_ago, badge_text, badge_state
  from table ( apex_human_task.get_tasks ( p_context => 'MY_TASKS', p_application_id => :APP_ID ) )
```
`p_context`: `'MY_TASKS'`, `'INITIATED_BY_ME'`, `'ADMIN_TASKS'`, `'SINGLE_TASK'` (workflows:
`apex_workflow.get_workflows(p_context => 'MY_WORKFLOWS' | 'SINGLE_WORKFLOW')`); Smart Filters region above it
(`NATIVE_SMART_FILTERS`, `p_filtered_region_id`). The card's link is `details_link_target`.

**Workflow diagram** (sample page 31):
```
create_page_plug(p_plug_name=>'Workflow Diagram', p_plug_source_type=>'NATIVE_WORKFLOW_DIAGRAM'
 ,p_attributes=>wwv_flow_t_plugin_attributes(wwv_flow_t_varchar2(
   'enable_navigator','N', 'initial_zoom','0', 'workflow_id','P31_CURRENT_WORKFLOW')).to_clob);
```
plus the sample's CSS class `diagram-vstretch` (from its app CSS) so it fills the page.

## Checks before handing over

- Task definition and workflow ids are in the shared block and free (L1); file runs in REPLACE mode (L2).
- Every PL/SQL in actions, participants, switches passes `plsql_lint.py` and has its comments.
- The workflow version is `ACTIVE` for production use (DEVELOPMENT versions can be changed but are meant for
  testing); a new version is needed to change an active one that has running instances.
- After install: start one instance, open the diagram, approve the task as a potential owner, check the outcome.
