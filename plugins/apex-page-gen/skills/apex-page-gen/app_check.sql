-- =====================================================================================================================
-- app_check.sql <app number>  (29 Dec 2026): has APEX itself compile all code of one app, after an install or an upgrade.
--   Why:   pagecheck.py and the lint read the files. This asks the database: every SQL and PL/SQL text of the app (processes,
--          conditions, dynamic actions, lists, charts, columns) is compiled against the real tables, so it finds a missing
--          table, a wrong column or a CASE of a number and a text on pages nobody has opened yet.
--   Version first: the check looks up which Oracle and which APEX it is on, and whether that APEX has the checker
--          (APEX_APP_OBJECT_DEPENDENCY). Without it the last line says SKIPPED, which is not a pass.
--   Who:   the app's own schema, or a user with APEX_ADMINISTRATOR_ROLE, in SQLcl or SQL Developer (F5). Input: the app number.
--   Changes nothing of the app: APEX keeps the findings in its own tables (APEX_USED_DB_OBJECT_COMP_PROPS). A big app takes a minute
--          or two; run it in quiet hours on a busy database.
--   Not faults: a query that ends with a "--" comment is reported on its columns (ORA-00933), and a query with CURSOR( ) in it
--          (PLS-00989). Old pages and plug-ins nobody uses are often in the list: look at the activity log before repairing them.
-- =====================================================================================================================
set define on
set verify off
set feedback off
set linesize 400
set trimspool on
set serveroutput on size unlimited
declare
    c_app   constant number := &1;
    l_apex  varchar2(100);
    l_db    varchar2(100);
    l_have  pls_integer;
    l_ws    varchar2(255);
    l_name  varchar2(255);
    l_rc    sys_refcursor;
    l_page  number;
    l_what  varchar2(1000);
    l_msg   varchar2(4000);
    l_more  number;
    l_n     pls_integer := 0;     -- different faults
begin
    -- 1. the versions, before anything else
    select max(version_no) into l_apex from apex_release;
    select max(version_full) into l_db from product_component_version where product like 'Oracle Database%';
    dbms_output.put_line('Oracle ' || l_db || ', APEX ' || l_apex);
    select count(*) into l_have from all_synonyms
     where owner = 'PUBLIC' and synonym_name in ('APEX_APP_OBJECT_DEPENDENCY', 'APEX_USED_DB_OBJECT_COMP_PROPS');
    if l_have < 2 then
        dbms_output.put_line('CODE CHECK SKIPPED: this APEX does not have the checker. This is not a pass.');
        return;
    end if;

    -- 2. the check, as dynamic SQL: this script must also compile where the checker does not exist
    select workspace, application_name into l_ws, l_name from apex_applications where application_id = c_app;
    apex_util.set_workspace(p_workspace => l_ws);
    execute immediate q'[begin apex_app_object_dependency.scan(p_application_id => :a, p_options => 'ERRORS'); end;]' using c_app;

    -- 3. each different fault of a page once
    open l_rc for q'[select page_id, min(component_type_name || ' "' || substr(component_display_name, 1, 50) || '" ' || property_name), msg, count(*) - 1
                       from (select page_id, component_type_name, component_display_name, property_name,
                                    substr(regexp_replace(error_message, '\s+', ' '), 1, 220) msg
                               from apex_used_db_object_comp_props
                              where application_id = :a and error_message is not null
                                and error_message not like 'Warning: analysis of%')
                      group by page_id, msg
                      order by page_id nulls first, msg]' using c_app;
    loop
        fetch l_rc into l_page, l_what, l_msg, l_more;
        exit when l_rc%notfound;
        l_n := l_n + 1;
        dbms_output.put_line('  page ' || nvl(to_char(l_page), '-') || ' ' || l_what || case when l_more > 0 then ' and ' || l_more || ' more' end || ': ' || l_msg);
    end loop;
    close l_rc;
    dbms_output.put_line(case when l_n = 0 then 'CODE CHECK CLEAN: ' else 'CODE CHECK: ' || l_n || ' different fault(s) in ' end || 'app ' || c_app || ' ' || l_name);
end;
/
