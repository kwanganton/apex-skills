"""plsql_lint_test.py: the cases plsql_lint.py must get right (run after every change to the lint).
Usage: python -I plsql_lint_test.py   (exit code 1 when a case fails)"""
import pathlib
import sys

sys.argv = ['plsql_lint.py']
src = (pathlib.Path(__file__).parent / 'plsql_lint.py').read_text(encoding='utf-8')
exec(src.split("if __name__ == '__main__':")[0])

# (code inside a BEGIN ... END block, E1 expected?)
CASES = [
    ('x := nvl2(a, b, c);', True),
    ('select nvl2(a,b,c) into x from dual;', False),
    ('cursor c is select case when a = 1 then coalesce(b, nvl2(c, d, e)) end from t;', False),
    ('for r in (select nvl2(a,b,c) v from t) loop null; end loop;', False),
    ('for r in (select a from t) loop x := nvl2(r.a, 1, 2); end loop;', True),
    ('x := case when a then nvl2(b, c, d) end;', True),
    ('if a is null then select nvl2(b,c,d) into x from dual; end if;', False),
    ("return '<p>' || nvl2(v.x, 'a', null);", True),
    ('insert into t (a) values (nvl2(b, 1, 2));', False),
    ('l := decode(a, 1, 2);', True),
    ('update t set a = decode(b, 1, 2) where c = 1;', False),
    ("x := 'a -- not a comment'; y := nvl2(a, 1, 2);", True),
    ("x := q'[it's nvl2(a,b,c) in a string]';", False),
    ('for r in (select a from t) loop add(f(nvl2(r.a, 1, 2))); end loop;', True),
]
failed = 0
for code, want in CASES:
    findings.clear()
    check_plsql('begin ' + code + ' end;', 'test')
    got = any(f[2] == 'E1' for f in findings)
    if got != want:
        failed += 1
        print('FAIL', want, code)
# E3: a private function inside SQL (object file with spec and body)
E3_CASES = [
    ('insert into t (a) values (priv(1));', True),
    ('x := priv(1); insert into t (a) values (x);', False),
    ('select pub(a) into x from t;', False),
    ('select other_pkg.priv(a) into x from t;', False),
    ('for r in (select priv(a) v from t) loop null; end loop;', True),
    ('for r in (select a from t) loop x := g(1, priv(r.a)); end loop;', False),
    # a private function without parameters, used without brackets (7 Dec 2026, APP COURSERA_CFG_API)
    ('update t set b = who where a = 1;', True),
    ('insert into t (a, b) values (1, who);', True),
    ('x := who; update t set b = x;', False),
    ('update t set who_did = 1;', False),
    ('select t.who into x from t;', False),
    ('select max(who) into x from t;', False),
    ('delete from t where who = 1;', False),
]
for code, want in E3_CASES:
    findings.clear()
    text_ = ('create or replace package p as\n function pub(a number) return number;\nend p;\n/\n'
             'create or replace package body p as\n function priv(a number) return number is begin return a; end priv;\n'
             ' function who return varchar2 is begin return user; end who;\n'
             ' function pub(a number) return number is begin return a; end pub;\n procedure t1 is x number; begin\n '
             + code + '\n end t1;\nend p;\n/\n')
    lint_object_file('test.sql', text_)
    got = any(f[2] == 'E3' for f in findings)
    if got != want:
        failed += 1
        print('FAIL E3', want, code)
CASES += E3_CASES
# E4: double-quoted text in PL/SQL (and no false E1 from the apostrophe inside it)
E4_CASES = [
    ('card(70, \'My Day\', "Today\'s visits", \'fa\');', True),
    ('x := "two words";', True),
    ('x := "MY_PKG".f(1);', False),
    ('select a "Total Hours" into x from t;', False),
    ("x := 'say \"hi there\"';", False),
    ('for r in (select a "A b" from t) loop null; end loop;', False),
]
for code, want in E4_CASES:
    findings.clear()
    check_plsql('begin ' + code + ' end;', 'test')
    got = any(f[2] == 'E4' for f in findings)
    if got != want or any(f[2] == 'E1' for f in findings):
        failed += 1
        print('FAIL E4', want, code)
CASES += E4_CASES
# E5: a subquery in a PL/SQL expression; none in SQL statements or as a SQL-language APEX condition
E5_CASES = [
    ("x := (select status from t where id = 1) = 'A';", True),
    ('if exists (select null from t) then null; end if;', True),
    ('select count(*) into x from t where a in (select b from u);', False),
    ('for r in (select a from t) loop null; end loop;', False),
    ('update t set a = (select max(b) from u);', False),
]
for code, want in E5_CASES:
    findings.clear()
    check_plsql('begin ' + code + ' end;', 'test')
    if any(f[2] == 'E5' for f in findings) != want:
        failed += 1
        print('FAIL E5', want, code)
CASES += E5_CASES
for lang, want in (('PLSQL', True), ('SQL', False)):
    findings.clear()
    lint_apex_file(pathlib.Path('page_test.sql'), "wwv_flow_imp_page.create_page_button(\n p_id=>1\n"
                   ",p_button_condition=>'(select status from t where id = :P1_ID) = ''A'''\n"
                   f",p_button_condition2=>'{lang}'\n,p_button_condition_type=>'EXPRESSION'\n);\n")
    if any(f[2] == 'E5' for f in findings) != want:
        failed += 1
        print('FAIL E5 condition language', lang)
    CASES.append(('condition ' + lang, want))
# an EXISTS condition is a SQL query: a subquery in it is fine (APP, 3 Dec 2026)
findings.clear()
lint_apex_file(pathlib.Path('page_test.sql'), "wwv_flow_imp_page.create_page_button(\n p_id=>1\n"
               ",p_button_condition=>'select 1 from dual where not exists (select 1 from t where id = :P1_ID)'\n"
               ",p_button_condition_type=>'EXISTS'\n);\n")
if findings:
    failed += 1
    print('FAIL EXISTS condition read as PL/SQL', findings)
CASES.append(('exists condition', False))
# an APEX region whose code has '))' before the mistake: the whole join must be read (3 Dec 2026)
findings.clear()
lint_apex_file(pathlib.Path('page_test.sql'), "wwv_flow_imp_page.create_page_plug(\n p_id=>1\n"
               ",p_plug_source=>wwv_flow_string.join(wwv_flow_t_varchar2(\n'begin',\n"
               "'  x := f(g(1));',\n'  y := nvl2(a, 1, 2);',\n'end;'))\n"
               ",p_plug_source_type=>'NATIVE_DYNAMIC_CONTENT'\n);\n")
if not any(f[2] == 'E1' for f in findings):
    failed += 1
    print('FAIL join read past the first ))')
CASES.append(('apex join', True))
# E2: a unit named in double quotes, as DBMS_METADATA writes it, ends with its plain name (3 Dec 2026)
E2_CASES = [
    ('create or replace editionable function "APP"."F_X" return number is begin return 1; end f_x;\n/\n', False),
    ('create or replace procedure "P_Y" is begin null; end P_Y;\n/\n', False),
    ('create or replace function "APP"."F_X" return number is begin return 1; end f_other;\n/\n', True),
    # indented CREATE with its BEGIN in column 1, as DBMS_METADATA.GET_DDL writes it (4 Dec 2026)
    ('\n  CREATE OR REPLACE EDITIONABLE PROCEDURE "APP"."P_NOTIFY" (p in number) AS\n'
     '    v number;\nBEGIN\n    null;\nEND P_NOTIFY;\n/\n', False),
    ('\n  CREATE OR REPLACE EDITIONABLE PROCEDURE "APP"."P_NOTIFY" (p in number) AS\n'
     '    v number;\nBEGIN\n    null;\nEND P_OTHER;\n/\n', True),
]
for text_, want in E2_CASES:
    findings.clear()
    lint_object_file(pathlib.Path('test.sql'), text_)
    got = any(f[2] == 'E2' for f in findings)
    if got != want:
        failed += 1
        print('FAIL E2 quoted name', want, text_[:60])
CASES += E2_CASES
# E6: APEX_MAIL.SEND bodies of different types (4 Dec 2026, APP P_ALERT_MAIL: PLS-00307)
E6_CASES = [
    ("declare l_html clob; l_mail number; begin l_mail := apex_mail.send(p_to => 'a', p_from => 'b', "
     "p_subj => 's', p_body => 'Found ' || n || ' rows', p_body_html => l_html); end;", True),
    ("declare l_html clob; begin apex_mail.send(p_to => 'a', p_from => 'b', p_body => 'x', "
     "p_body_html => l_html, p_subj => 's'); end;", True),
    ("declare l_text varchar2(100); l_html clob; begin apex_mail.send(p_to => 'a', p_from => 'b', "
     "p_body => l_text, p_body_html => l_html); end;", True),
    # same types: no finding
    ("declare l_html clob; l_text clob; l_mail number; begin l_mail := apex_mail.send(p_to => 'a', "
     "p_from => 'b', p_body => l_text, p_body_html => l_html); end;", False),
    ("declare l_mail number; begin l_mail := apex_mail.send(p_to => l_email, p_from => 'b', p_subj => 's', "
     "p_body => ' ', p_body_html => 'Reset for <b>' || apex_escape.html(u) || '</b>'); end;", False),
    # to_clob(...) text is a CLOB (APP P_MAIL_NEW's fix, 20 Nov 2026)
    ("declare l_body clob; l_id number; begin l_id := apex_mail.send(p_to => 'a', p_from => 'b', "
     "p_body => to_clob('New ' || x || '. Open ' || l_link), p_body_html => l_body); end;", False),
    # text || a CLOB variable is a CLOB (APP MAIL_API, compiles)
    ("declare l_html clob; l_text clob; l_m number; begin l_m := apex_mail.send(p_to => 'a', p_from => 'b', "
     "p_body => l_text, p_body_html => '<div>' || l_html || '</div>'); end;", False),
    # '' is text too: with a CLOB html body it is PLS-00307 (APP NOTIFY_API 21:46, 8 Dec 2026, parse-checked)
    ("declare v_message clob; v_send number; begin v_send := apex_mail.send(p_to => 'a', p_from => 'b', "
     "p_body => '', p_body_html => v_icon || v_message || '<br>'); end;", True),
    # '' with a text html body compiles (APP P_NOTIFY up to 8 Dec 2026, v_message varchar2)
    ("declare v_message varchar2(4000); v_send number; begin v_send := apex_mail.send(p_to => 'a', "
     "p_from => 'b', p_body => '', p_body_html => v_icon || v_message || '<br>'); end;", False),
    # a bare NULL matches either version (parse-checked)
    ("declare l_html clob; v_send number; begin v_send := apex_mail.send(p_to => 'a', p_from => 'b', "
     "p_body => null, p_body_html => l_html); end;", False),
    # an unknown type (a function call) is left alone
    ("declare l_html clob; begin apex_mail.send(p_to => 'a', p_from => 'b', p_body_html => l_html, "
     "p_body => f(l_html)); end;", False),
    # the nearest declaration counts: an earlier unit's l_text varchar2 does not make this CLOB text
    ("create or replace package body p is function a return t is l_text varchar2(100); begin return null; end a; "
     "procedure b is l_html clob; l_text clob; l_m number; begin l_m := apex_mail.send(p_to => 'a', p_from => 'b', "
     "p_body => l_text, p_body_html => l_html); end b; end p;", False),
]
for code, want in E6_CASES:
    findings.clear()
    check_plsql(code, 'test')
    if any(f[2] == 'E6' for f in findings) != want:
        failed += 1
        print('FAIL E6', want, code[:80])
CASES += E6_CASES
# E7-E10, W2-W5 (5 Dec 2026): (rule, code inside BEGIN ... END, expected?). Each rule: the mistake is caught, the
# correct look-alikes are not.
NEW_CASES = [
    # E7 comparison with NULL
    ('E7', 'if x = null then y := 1; end if;', True),
    ('E7', 'if x != null then y := 1; end if;', True),
    ('E7', 'if x <> null then y := 1; end if;', True),
    ('E7', 'select count(*) into n from t where a = null;', True),
    ('E7', 'update t set a = null, b = null where c = 1;', False),
    ('E7', "update t set a = case c when 'S' then 'X' else 'Y' end, d = null where id = 1;", False),
    ('E7', 'update t set a = (select max(x) from u where u.y = 1), b = null where id = 1;', False),
    ('E7', "update t set a = 1 where b = case when c = null then 1 end;", True),
    ('E7', 'update t set a = null where b = null;', True),
    ('E7', 'x := null; f(p_a => null);', False),
    ('E7', 'if x is null or y is not null then null; end if;', False),
    ('E7', "x := 'a = null';", False),
    ('E7', 'merge into t using s on (t.id = s.id) when matched then update set t.a = null;', False),
    # E9 RAISE_APPLICATION_ERROR number
    ('E9', "raise_application_error(-20001, 'x');", False),
    ('E9', "raise_application_error(-20999, 'x');", False),
    ('E9', "raise_application_error(-21000, 'x');", True),
    ('E9', "raise_application_error(20001, 'x');", True),
    ('E9', "raise_application_error(c_err, 'x');", False),
    # E10 a column compared with itself in SQL
    ('E10', 'delete from t where id = id;', True),
    ('E10', 'select a into x from t where t.id = t.id;', True),
    ('E10', 'delete from t where id = p_id;', False),
    ('E10', 'delete from t where t.id = s.id;', False),
    ('E10', 'if a = a then null; end if;', False),
    ('E10', 'update t set x = :new.x where id = :new.id;', False),
    ('E10', 'update t set a = a where id = :P1_ID;', False),
    ('E10', 'update t set a = 1 where id = id;', True),
    # E11 doubled single quotes in an XMLTABLE PATH (6 Dec 2026, APP feeds)
    ('E11', "select a into x from xmltable('/r' passing l_x columns a varchar2(9) path '*[local-name()=''a''][1]');", True),
    ('E11', "for r in (select a from xmltable('/r' passing l_x columns a varchar2(9) PATH 'b[@k=''v'']')) loop null; end loop;", True),
    ('E11', 'select a into x from xmltable(\'/r\' passing l_x columns a varchar2(9) path \'*[local-name()="a"][1]\');', False),
    ('E11', "select a into x from xmltable('/r' passing l_x columns a varchar2(9) path 'a');", False),
    ('E11', "x := 'it''s a path ''x''';", False),
    ('E11', "-- path '*[local-name()=''a'']'\nnull;", False),
    # E12 INSERT ... SELECT ... RETURNING INTO (7 Dec 2026, APP COURSERA_CFG_API.QUEUE_REPORT)
    ('E12', "insert into f (a, b) select a, b from t where n = p_n returning id into l_id;", True),
    ('E12', "insert into f (a)\n select a\n from t\n returning id into l_id;", True),
    ('E12', "insert into f (a, b) values (l_a, l_b) returning id into l_id;", False),
    ('E12', "insert into f (a) values ((select max(a) from t)) returning id into l_id;", False),
    ('E12', "insert into f (a, b) select a, b from t;", False),
    ('E12', "-- insert into f (a) select a from t returning id into x;\nnull;", False),
    # E13 SQLERRM / SQLCODE inside SQL (7 Dec 2026, APP COURSERA_CFG_API)
    ('E13', "update l set m = substr(sqlerrm, 1, 99) where id = 1;", True),
    ('E13', "insert into l (m) values (sqlcode);", True),
    ('E13', "x := sqlerrm; update l set m = x;", False),
    ('E13', "x := substr(sqlerrm || 'a', 1, 9);", False),
    # E14 static SQL on a table / column made by dynamic DDL in the same block (7 Dec 2026, APP install script)
    ('E14', "execute immediate 'create table bk_1 as select id from t'; select count(*) into n from bk_1;", True),
    ('E14', "ddl('select 0 from dual', 'create table bk_1 as select id from t'); select count(*) into n from bk_1;", True),
    ('E14', "execute immediate 'alter table dh add (lect_id number)'; select count(*) into n from dh where lect_id is null;", True),
    ('E14', "execute immediate 'alter table dh add (lect_id number)'; update dh set lect_id = 1;", True),
    ('E14', "execute immediate 'create table bk_1 as select id from t'; execute immediate 'select count(*) from bk_1' into n;", False),
    ('E14', "execute immediate 'alter table dh add (lect_id number)'; select count(*) into n from other where lect_id = 1;", False),
    ('E14', "execute immediate 'alter table dh add constraint dh_ck check (a > 0)'; select count(*) into n from dh where a = 1;", False),
    ('E14', "-- 'create table bk_1 (a number)'\nselect count(*) into n from bk_1;", False),
    # W2 TO_DATE without a format mask
    ('W2', "x := to_date('2026-12-05');", True),
    ('W2', "x := to_date('2026-12-05', 'YYYY-MM-DD');", False),
    ('W2', "x := to_date(f(a, b));", True),
    ('W2', "x := to_timestamp(s, 'YYYY-MM-DD HH24:MI');", False),
    # W3 INSERT without a column list
    ('W3', 'insert into t values (1, 2);', True),
    ('W3', 'insert into t (a, b) values (1, 2);', False),
    ('W3', 'insert into t values l_rec;', False),
    ('W3', 'insert into t (a) select a from u;', False),
    # W4 VARCHAR
    ('W4', 'declare x varchar(10); begin null; end;', True),
    ('W4', 'declare x varchar2(10); begin null; end;', False),
    # W5 code after RETURN / RAISE
    ('W5', 'return 1; x := 2;', True),
    ('W5', 'raise; x := 2;', True),
    ('W5', 'if a then return 1; end if; x := 2;', False),
    ('W5', 'if a then return 1; else return 2; end if;', False),
    ('W5', "raise_application_error(-20001, 'x'); x := 2;", False),
    ('W5', 'if a then raise e_bad; elsif b then null; end if;', False),
    # W6-W10 (8 Dec 2026, ideas from the pllint project's rule list)
    # W6 UPDATE / DELETE without WHERE
    ('W6', 'update t set a = 1;', True),
    ('W6', 'delete from t;', True),
    ('W6', 'if x then delete t; end if;', True),
    ('W6', 'update t set a = 1 where id = 2;', False),
    ('W6', 'delete from t where id = 2;', False),
    ('W6', 'l_tab.delete; l_tab.delete(1);', False),
    ('W6', 'select a into x from t where id = 1 for update;', False),
    ('W6', 'for r in (select a from t for update) loop null; end loop;', False),
    ('W6', 'merge into t using s on (t.id = s.id) when matched then update set t.a = s.a;', False),
    ('W6', 'update t set a = (select max(b) from u where u.id = 1);', True),
    ('W6', 'update t set a = 1 where current of c;', False),
    # W7 COMMIT inside a loop
    ('W7', 'for r in (select a from t) loop update u set b = r.a where id = 1; commit; end loop;', True),
    ('W7', 'loop exit when x; commit; end loop;', True),
    ('W7', 'for r in (select a from t) loop null; end loop; commit;', False),
    ('W7', 'update u set b = 1 where id = 1; commit;', False),
    # W8 SELECT INTO inside a loop
    ('W8', 'for r in (select a from t) loop select b into x from u where u.a = r.a; end loop;', True),
    ('W8', 'while i < 3 loop if a then select count(*) into n from u; end if; end loop;', True),
    ('W8', 'for r in (select a from t) loop x := r.a; end loop;', False),
    ('W8', 'select b into x from u where id = 1; for r in (select a from t) loop null; end loop;', False),
    ('W8', 'for r in (select a from t) loop insert into u (a) select a from v; end loop;', False),
    # W9 NOT IN (subquery)
    ('W9', 'select count(*) into n from t where a not in (select b from u);', True),
    ('W9', 'select count(*) into n from t where a not in (1, 2);', False),
    ('W9', 'select count(*) into n from t where not exists (select 1 from u where u.b = t.a);', False),
    # W10 dynamic SQL built with || from input
    ('W10', "execute immediate 'select count(*) from t where a = ''' || :P1_X || '''' into n;", True),
    # p_ in an anonymous block is a local helper's parameter (an install script), not outside input
    ('W10', "execute immediate 'delete from t where a = ' || p_id;", False),
    ('W10', "l_sql := 'select a from t where b = ' || v('P1_B'); open c for l_sql;", True),
    ('W10', "l_sql := 'select a from t'; l_sql := l_sql || ' where b = ' || :P1_B; execute immediate l_sql into x;", True),
    # lint-ok silences W6-W10 for one statement
    ('W7', "for r in (select a from t) loop f(r.a);\n -- lint-ok W7: the service has already acted\n commit; end loop;", False),
    ('W7', "for r in (select a from t) loop f(r.a); commit; -- lint-ok W7: one per row\n end loop;", False),
    ('W7', "for r in (select a from t) loop f(r.a); commit; -- lint-ok W6\n end loop;", True),
    ('W10', "execute immediate 'select count(*) from t where a = :1' into n using p_id;", False),
    ('W10', "execute immediate 'drop table ' || dbms_assert.enquote_name(p_name);", False),
    ('W10', "execute immediate 'select count(*) from ' || sys.dbms_assert.sql_object_name(p_tab) into n;", False),
    ('W10', "for r in (select table_name from user_tables) loop execute immediate 'drop table ' || r.table_name; end loop;", False),
    ('W10', "l_sql := 'x' || p_a; dbms_output.put_line(l_sql);", False),
]
for rule, code, want in NEW_CASES:
    findings.clear()
    check_plsql('begin ' + code + ' end;', 'test')
    if any(f[2] == rule for f in findings) != want:
        failed += 1
        print('FAIL', rule, want, code, [f[2] for f in findings])
CASES += NEW_CASES
# W10 in a stored unit: its p_ parameters come from callers (8 Dec 2026)
W10_STORED = [
    ("create or replace procedure d(p_id varchar2) is begin execute immediate 'delete from t where a = ' || p_id; end d;", True),
    ("create or replace procedure d(p_id varchar2) is l_sql varchar2(99); begin l_sql := 'delete from t where a = ' || p_id;"
     " execute immediate l_sql; end d;", True),
    ("create or replace procedure d(p_id varchar2) is begin execute immediate 'delete from t where a = :1' using p_id; end d;", False),
]
for code, want in W10_STORED:
    findings.clear()
    check_plsql(code, 'test')
    if any(f[2] == 'W10' for f in findings) != want:
        failed += 1
        print('FAIL W10 stored', want, code, [f[2] for f in findings])
CASES += W10_STORED
# W5 must not read a function's declared return type as a RETURN statement
for text_, want in (('create or replace package p as\n function f return number;\n procedure g;\nend p;\n/\n', False),
                    ('create or replace function f return number is\nbegin\n return 1;\nend f;\n/\n', False)):
    findings.clear()
    lint_object_file(pathlib.Path('test.sql'), text_)
    if any(f[2] == 'W5' for f in findings) != want:
        failed += 1
        print('FAIL W5 declaration', findings)
    CASES.append(('W5 decl', want))
# a multi-line value with '' in its literals that the value regex cannot match must not hang the lint (5 Dec 2026:
# with an optional comma between literals the regex tried every split; APP / APP page 26 never finished)
import time  # noqa: E402
findings.clear()
t0 = time.time()
lits = ',\n'.join("'x := ''a''; y := ''b'';'" for _ in range(40))
lint_apex_file(pathlib.Path('page_test.sql'), "wwv_flow_imp_page.create_page_plug(\n p_id=>1\n"
               ",p_plug_source=>wwv_flow_string.join(wwv_flow_t_varchar2(\n" + lits + "\n-- not closed\n"
               ",p_plug_source_type=>'NATIVE_DYNAMIC_CONTENT'\n);\n")
if time.time() - t0 > 2:
    failed += 1
    print(f'FAIL value regex too slow: {time.time() - t0:.1f}s')
CASES.append(('value regex speed', False))
# E8 COMMIT in a trigger (not an autonomous one); COMMIT in a procedure is fine
E8_CASES = [
    ('create or replace trigger t_biu before insert on t for each row\nbegin\n :new.a := 1;\n commit;\nend;\n/\n', True),
    ('create or replace trigger t_log after insert on t for each row\ndeclare\n pragma autonomous_transaction;\n'
     'begin\n insert into log (a) values (1);\n commit;\nend;\n/\n', False),
    ('create or replace procedure p is\nbegin\n update t set a = 1;\n commit;\nend p;\n/\n', False),
]
for text_, want in E8_CASES:
    findings.clear()
    lint_object_file(pathlib.Path('test.sql'), text_)
    if any(f[2] == 'E8' for f in findings) != want:
        failed += 1
        print('FAIL E8', want, text_[:50], findings)
CASES += E8_CASES
# E27 one name, two kinds of object in a script (15 Dec 2026, APP 25_bz_recurring.sql: ORA-00955)
E27_CASES = [
    ("begin\n execute immediate q'[create table bz_x (id number)]';\nend;\n/\n"
     "create or replace package bz_x as\n procedure p;\nend bz_x;\n/\n", True),
    ('create table t1 (id number);\ncreate or replace view t1 as select 1 a from dual;\n', True),
    ('create or replace package p1 as\n procedure a;\nend p1;\n/\ncreate or replace package body p1 as\n'
     ' procedure a is begin null; end a;\nend p1;\n/\n', False),
    ('create or replace view v1 as select 1 a from dual;\ncreate or replace view v1 as select 2 a from dual;\n', False),
    ('-- create table p2 (old)\ncreate or replace package p2 as\n procedure a;\nend p2;\n/\n', False),
    ('create table t2 (id number);\ncreate or replace trigger t2_biu before insert on t2 for each row\nbegin\n'
     ' null;\nend;\n/\ncreate index t2_i1 on t2 (id);\n', False),
]
for text_, want in E27_CASES:
    findings.clear()
    lint_object_file(pathlib.Path('test.sql'), text_)
    if any(f[2] == 'E27' for f in findings) != want:
        failed += 1
        print('FAIL E27', want, text_[:60], findings)
CASES += E27_CASES
# E29 a function reading T called inside DML on T (17 Dec 2026, APP LICENCE_API.SET_TEMPLATE: ORA-04091)
E29_CASES = [
    ("create or replace package body k as\n function d (p in number) return varchar2 is l varchar2(9); begin\n"
     " select max(a) into l from registration where id = p; return l; end d;\n"
     " procedure s (p in number) is begin\n update registration set b = d(p) where id = p;\n end s;\nend k;\n/\n", True),
    # through another function of the package
    ("create or replace package body k as\n function d (p in number) return varchar2 is l varchar2(9); begin\n"
     " select max(a) into l from t join registration r on r.id = t.id; return l; end d;\n"
     " function e (p in number) return varchar2 is begin return d(p); end e;\n"
     " procedure s (p in number) is begin\n delete from registration where b = e(p);\n end s;\nend k;\n/\n", True),
    # the fix: worked out first
    ("create or replace package body k as\n function d (p in number) return varchar2 is l varchar2(9); begin\n"
     " select max(a) into l from registration where id = p; return l; end d;\n"
     " procedure s (p in number) is l varchar2(9); begin\n l := d(p);\n update registration set b = l where id = p;\n"
     " end s;\nend k;\n/\n", False),
    # a function reading another table
    ("create or replace package body k as\n function d (p in number) return varchar2 is l varchar2(9); begin\n"
     " select max(a) into l from licence_templates where id = p; return l; end d;\n"
     " procedure s (p in number) is begin\n update registration set b = d(p) where id = p;\n end s;\nend k;\n/\n", False),
    # built-in functions in the DML
    ("create or replace package body k as\n procedure s (p in number) is begin\n"
     " update registration set b = nvl(trim(c), 'x'), d = sysdate where id = p;\n end s;\nend k;\n/\n", False),
]
for text_, want in E29_CASES:
    findings.clear()
    lint_object_file(pathlib.Path('test.sql'), text_)
    if any(f[2] == 'E29' for f in findings) != want:
        failed += 1
        print('FAIL E29', want, text_[:60], findings)
CASES += E29_CASES
# E15-E20, W11-W19 (10 Dec 2026, from the Trivadis guidelines that dbLinter checks; code inside BEGIN ... END)
GUIDE_CASES = [
    # E15 ROWNUM and ORDER BY in the same query level (G-3185)
    ('E15', 'select a into x from t where rownum = 1 order by created desc;', True),
    ('E15', 'for r in (select a from t where rownum <= 5 order by a) loop null; end loop;', True),
    ('E15', 'select a into x from (select a from t order by created desc) where rownum = 1;', False),
    ('E15', 'select a into x from t where rownum = 1;', False),
    ('E15', 'select a, row_number() over (order by b) rn into x, y from t where rownum = 1;', False),
    ('E15', 'select a into x from t order by a fetch first 1 rows only;', False),
    # E16 comparison with '' (G-2330)
    ("E16", "if l_name = '' then null; end if;", True),
    ("E16", "select count(*) into n from t where a <> '';", True),
    ("E16", "if '' = l_name then null; end if;", True),
    ("E16", "l_name := '';", False),
    ("E16", "f(p_a => '');", False),
    ("E16", "update t set a = '' where id = 1;", False),
    ("E16", "x := y = '' || z;", False),
    ("E16", "if l_name = 'a' then null; end if;", False),
    ("E16", "if l_name = 'it''s' then null; end if;", False),
    # E17 GROUP BY with a number (G-3182)
    ('E17', 'select a, count(*) into x, n from t group by 1;', True),
    ('E17', 'select a, b, count(*) into x, y, n from t group by a, 2;', True),
    ('E17', 'select a, count(*) into x, n from t group by a order by 1;', False),
    ('E17', 'select a, count(*) into x, n from t group by a having count(*) > 1;', False),
    ('E17', 'select substr(a, 1, 2), count(*) into x, n from t group by substr(a, 1, 2);', False),
    # E18 own exception named like a predefined one (G-5030)
    ('E18', 'declare no_data_found exception; begin null; end;', True),
    ('E18', 'declare e_not_found exception; begin raise e_not_found; end;', False),
    ('E18', 'select a into x from t; exception when no_data_found then null;', False),
    # E19 autonomous transaction without COMMIT / ROLLBACK
    ('E19', 'declare procedure log_it(m varchar2) is pragma autonomous_transaction; begin insert into l (m) values (m); '
            'end log_it; begin log_it(1); end;', True),
    ('E19', 'declare procedure log_it(m varchar2) is pragma autonomous_transaction; begin insert into l (m) values (m); '
            'commit; end log_it; begin log_it(1); end;', False),
    ('E19', 'declare function f return number is pragma autonomous_transaction; begin return 1; end f; begin null; end;',
     False),
    # E20 EXIT WHEN %NOTFOUND right after a BULK COLLECT LIMIT fetch (G-4120)
    ('E20', 'open c; loop fetch c bulk collect into l_rows limit 100; exit when c%notfound; f(l_rows); end loop;', True),
    ('E20', 'open c; loop fetch c bulk collect into l_rows limit 100; exit when l_rows.count = 0; f(l_rows); end loop;',
     False),
    ('E20', 'open c; loop fetch c into l_row; exit when c%notfound; f(l_row); end loop;', False),
    # E21 a PL/SQL reserved word as a name (11 Dec 2026, "function share" in an APEX region)
    ('E21', 'declare function share (p_n in pls_integer) return varchar2 is begin return null; end; begin null; end;', True),
    ('E21', 'declare procedure desc is begin null; end; begin null; end;', True),
    ('E21', 'declare procedure p (start in number) is begin null; end; begin null; end;', True),
    ('E21', 'declare size number; begin null; end;', True),
    ('E21', 'declare l_size pls_integer := 1; begin x := l_size; end;', False),
    ('E21', 'declare function pct_of (p_n in pls_integer) return varchar2 is begin return null; end; begin null; end;', False),
    ('E21', 'declare type t_tab is table of number; l_tab t_tab; begin l_tab := t_tab(); end;', False),
    ('E21', 'declare cursor c is select a from t; begin open c; close c; end;', False),
    ('E21', "select cast(a as number), cast(b as date) into x, y from t;", False),
    ('E21', "select count(*) into n from t where a in (1, 2) and d > date '2026-01-01';", False),
    ('E21', "for r in (select a from t order by a desc) loop null; end loop;", False),
    ('E21', 'x := "SHARE";', False),
    ('E21', "select count(*) into n from user_errors where name = 'X' and type in ('PACKAGE', 'PACKAGE BODY');", False),
    ('E21', "select count(*) into n from t where function in (1, 2);", False),
    # E22 UNISTR() in a CASE / NVL next to plain text (12 Dec 2026, APP transcript view: ORA-12704)
    ('E22', "select case when a is null then 'Pending' else unistr('\\200B') || b end into x from t;", True),
    ('E22', "select nvl(unistr('\\00e9'), 'x') into x from dual;", True),
    ('E22', "select coalesce(a, unistr('\\200B') || 'x') into x from t;", True),
    ('E22', "select case when a is null then 'Pending' else to_char(unistr('\\200B')) || b end into x from t;", False),
    ('E22', "select unistr('\\200B') || b into x from t;", False),
    ('E22', "select case when a = 1 then 'y' end || unistr('\\200B') into x from t;", False),
    ('E22', "select nvl(a, 'x') || unistr('\\200B') into x from t;", False),
    # E24 a number / date straight after a CLOB in a || chain (14 Dec 2026, APP certificate list: ORA-06502)
    ('E24', "declare l_rows clob; begin for c in (select id from t) loop l_rows := l_rows || '<b data-id=\"' || c.id || '\">'; end loop; end;", True),
    ('E24', "declare l_rows clob; n number; begin l_rows := l_rows || 'x' || n; end;", True),
    ('E24', "declare l_rows clob; begin l_rows := l_rows || 'at ' || sysdate; end;", True),
    ('E24', "function f (p_body in clob, p_n in pls_integer) return clob is begin return p_body || '<i>' || p_n || '</i>'; end;", True),
    ('E24', "declare l_rows clob; begin for c in (select id from t) loop l_rows := l_rows || '<b>' || to_char(c.id); end loop; end;", False),
    ('E24', "declare l_rows clob; n number; begin l_rows := l_rows || case when n > 0 then 'x' || n end; end;", False),
    ('E24', "declare l_rows clob; n number; begin l_rows := l_rows || ('x' || n); end;", False),
    ('E24', "declare l_rows clob; n number; begin l_rows := n || 'x' || l_rows; end;", False),
    ('E24', "declare l_rows varchar2(4000); n number; begin l_rows := l_rows || 'x' || n; end;", False),
    ('E24', "declare l_rows clob; l_name varchar2(100); begin l_rows := l_rows || 'x' || l_name; end;", False),
    # E28 aggregate next to a scalar subquery, no GROUP BY (15 Dec 2026, APP DRV_JOB_API.CHANGE_TOKEN: ORA-00937)
    ('E28', "select max(l.updated) || '.' || (select count(p.id) from p where p.r = 1) into x from l;", True),
    ('E28', 'select count(*), (select a from u where rownum = 1) into n, y from t;', True),
    ('E28', 'select (select count(*) from u) into n from t;', False),
    ('E28', 'select max((select 1 from dual)) into n from t;', False),
    ('E28', 'select a, count(*), (select b from u where u.a = t.a) into x, n, y from t group by a;', False),
    ('E28', 'select count(*) over (), (select b from u) into n, y from t;', False),
    ('E28', 'select count(*) into n from t where a in (select a from u);', False),
    ('E28', 'select max(a) into x from t where b = (select max(b) from t);', False),
    ('E28', 'for r in (select x.n, (select 1 from dual) y from (select count(*) n from t) x) loop null; end loop;', False),
    # E25 MAX / MIN of a LOB into a LOB variable (15 Dec 2026, APP page 180: ORA-00932 got BLOB)
    ('E25', "declare l_logo blob; begin select max(logo) into l_logo from t where id = 1; end;", True),
    ('E25', "declare l_n number; l_doc clob; begin select count(*), min(body) into l_n, l_doc from t; end;", True),
    ('E25', "declare l_logo blob; begin select logo into l_logo from t where id = 1; end;", False),
    ('E25', "declare l_key varchar2(400); begin select max(k) into l_key from t; end;", False),
    ('E25', "declare l_n number; l_doc clob; begin select max(id), body into l_n, l_doc from t; end;", False),
    # E30 DBMS_LOB.SUBSTR of a whole LOB (17 Dec 2026, APP LICENCE_API, caught before install)
    ('E30', "declare c clob; b blob; begin b := apex_web_service.clobbase642blob(dbms_lob.substr(c, dbms_lob.getlength(c), 5)); end;", True),
    ('E30', "declare c clob; v varchar2(100); begin v := dbms_lob.substr(c, 40000, 1); end;", True),
    ('E30', "declare c clob; v varchar2(100); begin v := dbms_lob.substr(c, 150, 1); end;", False),
    ('E30', "declare c clob; d clob; begin d := substr(c, 5); end;", False),
    ('E30', "declare b blob; r raw(4); begin r := dbms_lob.substr(b, 4, 17); end;", False),
    # W30 a request header cut with SUBSTR (22 Dec 2026, sign-in logs)
    ('W30', "declare a varchar2(400) := substr(cgi('HTTP_USER_AGENT'), 1, 400); begin null; end;", True),
    ('W30', "declare a varchar2(400); begin a := substr(owa_util.get_cgi_env('HTTP_REFERER'), 1, 400); end;", True),
    ('W30', "declare a varchar2(400) := substrb(cgi('HTTP_USER_AGENT'), 1, 400); begin null; end;", False),
    ('W30', "declare a varchar2(64) := substr(cgi('REMOTE_ADDR'), 1, 64); begin null; end;", False),
    # E26 APEX_ZIP.GET_FILES into a variable of another type (15 Dec 2026, APP BZ_PRINT: PLS-00382)
    ('E26', "declare l_files apex_t_varchar2; b blob; begin l_files := apex_zip.get_files(p_zipped_blob => b); end;", True),
    ('E26', "declare l_files apex_zip.t_files; b blob; begin l_files := apex_zip.get_files(p_zipped_blob => b); end;", False),
    ('E26', "declare l_files APEX_ZIP.T_FILES; b blob; begin l_files := APEX_ZIP.GET_FILES(b); end;", False),
    # W11 LIKE without a wildcard (G-3195)
    ("W11", "select count(*) into n from t where a like 'abc';", True),
    ("W11", "select count(*) into n from t where a like 'abc%';", False),
    ("W11", "select count(*) into n from t where a like 'a_c';", False),
    ("W11", "select count(*) into n from t where a like '%' || :P1_X || '%';", False),
    ("W11", "select count(*) into n from t where a like l_pattern;", False),
    ("W11", "select count(*) into n from t where a like 'Consolidation ' || l_n || '%';", False),
    # W12 a variable assigned to itself (G-2145)
    ('W12', 'l_a := l_a;', True),
    ('W12', ':new.a := :new.a;', True),
    ('W12', 'l_a := l_b;', False),
    ('W12', 'l_a := l_a + 1;', False),
    ('W12', 'r.a := s.a;', False),
    # W13 GOTO (G-4310)
    ('W13', 'goto done; <<done>> null;', True),
    ('W13', 'x := l_goto_count;', False),
    # W14 NATURAL JOIN (G-3190)
    ('W14', 'select a into x from t natural join u;', True),
    ('W14', 'select a into x from t natural left outer join u;', True),
    ('W14', 'select a into x from t join u using (id);', False),
    # W15 FOR i IN t.FIRST .. t.LAST (G-4350)
    ('W15', 'for i in l_tab.first .. l_tab.last loop null; end loop;', True),
    ('W15', 'for i in 1 .. l_tab.count loop null; end loop;', False),
    ('W15', 'for i in a.first .. b.last loop null; end loop;', False),
    # W16 SQL% attribute read after another call (G-4140)
    ('W16', "update t set a = 1 where id = 2; log_it('done'); if sql%rowcount = 0 then null; end if;", True),
    ('W16', 'update t set a = 1 where id = 2; commit; n := sql%rowcount;', True),
    ('W16', 'update t set a = 1 where id = 2; n := sql%rowcount; log_it(n);', False),
    ('W16', 'update t set a = 1 where id = 2; if sql%rowcount = 0 then insert into t (id) values (2); end if;', False),
    ('W16', 'update t set a = 1 where id = 2; n := sql%rowcount; f := sql%found;', False),
    ('W16', 'if x then update t set a = 1 where id = 2; end if; n := sql%rowcount;', False),
    # W17 RETURN NULL in a BOOLEAN function (G-7450)
    ('W17', 'declare function ok(a number) return boolean is begin if a is null then return null; end if; '
            'return a > 0; end ok; begin null; end;', True),
    ('W17', 'declare function n(a number) return number is begin return null; end n; begin null; end;', False),
    ('W17', 'declare function ok(a number) return boolean is begin return a > 0; end ok; begin null; end;', False),
    # W18 the same condition twice in one IF / ELSIF chain (G-4250)
    ("W18", "if a = 1 then x := 1; elsif a = 2 then x := 2; elsif a  =  1 then x := 3; end if;", True),
    ("W18", "if a = 1 then x := 1; elsif a = 2 then x := 2; end if;", False),
    ("W18", "if a = 'A' then x := 1; elsif a = 'B' then x := 2; end if;", False),
    ("W18", "if a = 'A' then x := 1; elsif a = 'A' then x := 2; end if;", True),
    ("W18", "if a = 1 then if b then null; end if; elsif b then null; end if;", False),
    ("W18", "if a = 1 then null; end if; if a = 1 then null; end if;", False),
    # W19 declared and never used (G-1030)
    ('W19', 'declare l_unused number; l_used number; begin l_used := 1; end;', True),
    ('W19', 'declare l_a t.a%type; begin select a into l_a from t; end;', False),
    ('W19', 'declare e_bad exception; begin raise e_bad; end;', False),
    ('W19', 'declare type t_tab is table of number; l_tab t_tab; begin l_tab := t_tab(); end;', False),
    ('W19', 'declare cursor c is select a from t; r c%rowtype; begin open c; fetch c into r; close c; end;', False),
    ('W19', 'declare l_x number; begin f(r.l_x); end;', True),
    ('W19', "declare l_sql varchar2(99) := 'select 1 from dual'; begin execute immediate l_sql; end;", False),
    # lint-ok silences a W rule for one statement
    ('W11', "select count(*) into n from t where a like 'abc'; -- lint-ok W11: exact match meant\n", False),
    # W20-W26 (15 Dec 2026, from SQLcl 26.3 CODESCAN)
    # W20 COUNT(*) only to test existence (G-8110)
    ('W20', 'select count(*) into l_n from t where a = 1; if l_n > 0 then x := 1; end if;', True),
    ('W20', 'select count(*) into l_n from t where a = 1; if l_n = 0 then raise e; end if;', True),
    ('W20', 'select count(*) into l_n from t where a = 1; x := l_n;', False),
    ('W20', 'select count(*) into l_n from t where a = 1; if l_n > 0 then f(l_n); end if;', False),
    ('W20', 'select count(*) into l_n from t where a = 1; if l_n > 10 then x := 1; end if;', False),
    # already stops at the first row, the fix the rule itself suggests (15 Dec 2026)
    ('W20', 'select count(*) into l_n from t where a = 1 and rownum = 1; if l_n = 0 then raise e; end if;', False),
    ('W20', 'select count(*) into l_n from t where a = 1 fetch first 1 row only; if l_n > 0 then x := 1; end if;', False),
    ('W20', 'select count(*) into l_n from t where rownum = 10; if l_n > 0 then x := 1; end if;', True),
    ('W20', 'select count(*) into l_n from dual where exists (select 1 from t where a = 1); if l_n = 0 then raise e; end if;', False),
    ('W20', 'select count(*) into l_n from dual_list where a = 1; if l_n = 0 then raise e; end if;', True),
    # W21 SELECT * from a table (G-3145)
    ('W21', 'select * into l_row from t where id = 1;', False),
    ('W21', 'declare cursor c is select * from t; begin null; end;', True),
    ('W21', 'for r in (select * from emp) loop null; end loop;', True),
    ('W21', 'if exists (select * from t) then null; end if; select 1 into x from dual where exists (select * from t);', False),
    ('W21', 'for r in (select * from (select a from t)) loop null; end loop;', False),
    ('W21', 'for r in (select * from table(f(1))) loop null; end loop;', False),
    ('W21', 'select a into x from t;', False),
    # W22 cursor opened and never closed (G-4130)
    ('W22', 'open c; fetch c into r;', True),
    ('W22', 'open c; fetch c into r; close c;', False),
    ('W22', 'declare function f(p_rc out sys_refcursor) return number is begin open p_rc for select 1 from dual; '
            'return 1; end f; begin null; end;', False),
    ('W22', 'declare function f return sys_refcursor is l_rc sys_refcursor; begin open l_rc for select 1 from dual; '
            'return l_rc; end f; begin null; end;', False),
    # W23 OUT parameter never set (G-7330)
    ('W23', 'declare procedure p(a in number, b out number) is begin null; end p; begin null; end;', True),
    ('W23', 'declare procedure p(a in number, b out number) is begin b := a; end p; begin null; end;', False),
    ('W23', 'declare procedure p(a in number, b in out number) is begin null; end p; begin null; end;', False),
    ('W23', 'declare procedure p(a in number, b out number) is begin select 1 into b from dual; end p; begin null; end;',
     False),
    ('W23', 'declare procedure p(a in number, b out number); begin null; end;', False),
    # W24 SQLERRM logged without the backtrace (G-5080)
    ('W24', 'x := 1; exception when others then log_error(sqlerrm); raise;', True),
    ('W24', "x := 1; exception when others then insert into err_log (msg) values (l_m); l_m := sqlerrm;", True),
    ('W24', 'x := 1; exception when others then log_error(sqlerrm || dbms_utility.format_error_backtrace); raise;',
     False),
    ('W24', "x := 1; exception when others then raise_application_error(-20001, sqlerrm);", False),
    ('W24', 'l_m := sqlerrm; log_error(l_m);', False),
    # W25 SELECT SYSDATE / NEXTVAL FROM DUAL (G-7810)
    ('W25', 'select sysdate into l_d from dual;', True),
    ('W25', 'select my_seq.nextval into l_id from dual;', True),
    ('W25', 'l_d := sysdate; l_id := my_seq.nextval;', False),
    ('W25', 'select sysdate - 1 into l_d from dual;', False),
    # W26 a function on a column in a WHERE / ON (PSR-105)
    ('W26', 'select count(*) into n from t where trunc(created) = trunc(sysdate);', True),
    ('W26', 'select a into x from t where id = 1 and upper(t.name) = upper(p_name);', True),
    ('W26', 'select a into x from t where created >= trunc(sysdate) and created < trunc(sysdate) + 1;', False),
    ('W26', 'select a into x from t where name = upper(p_name);', False),
    ('W26', 'if upper(l_name) = l_x then null; end if;', False),
    ('W26', 'select a into x from t where upper(p_mode) = 1;', False),
    ('W26', 'select a into x from t, u where t.id = u.id and upper(t.name) = upper(u.name);', False),
    ('W26', "select a into x from t where nvl(active_yn, 'Y') = 'Y';", False),
    ('W26', 'select a into x from t where lower(email) = lower(trim(:P1_EMAIL));', True),
    # W28 an FM mask that leaves the decimal point behind (19 Dec 2026)
    ('W28', "l_s := 'VAT ' || to_char(l_rate, 'fm990.99') || '%';", True),
    ('W28', "l_s := rtrim(to_char(l_rate, 'fm990.99'), '.');", False),
    ('W28', "l_s := to_char(l_amount, 'fm990.00');", False),
    ('W28', "l_s := 'x'; -- to_char(l_rate, 'fm990.99')\n", False),
    ('W26', "select a into x from t where trunc(created) = trunc(sysdate); -- lint-ok W26: small table\n", False),
]
for rule, code, want in GUIDE_CASES:
    findings.clear()
    check_plsql('begin ' + code + ' end;', 'test')
    if any(f[2] == rule for f in findings) != want:
        failed += 1
        print('FAIL', rule, want, code, [f[2] for f in findings])
CASES += GUIDE_CASES
# E23 a declaration after a subprogram body (14 Dec 2026, APP REGISTRY_API: constants in the middle of the body)
E23_CASES = [
    ("create or replace package body p as\n  function a return number is begin return 1; end a;\n"
     "  c_x constant number := 1;\n  procedure b is begin null; end b;\nend p;", True),
    ("create or replace package body p as\n  c_x constant number := 1;\n  function a return number is\n"
     "    l_y number;\n  begin l_y := case when 1 = 1 then 1 else 2 end; return l_y; end a;\n"
     "  procedure b is begin if 1 = 1 then null; end if; loop exit; end loop; end b;\nend p;", False),
    ("create or replace package body p as\n  procedure a is begin null; end a;\n"
     "  cursor c is select 1 from dual;\n  pragma serially_reusable;\n  procedure b;\nbegin\n  null;\nend p;", False),
    ("declare\n  procedure a is begin null; end;\n  l_n number;\nbegin\n  a;\nend;", True),
    ("declare\n  procedure a is\n    procedure inner is begin null; end;\n    l_n number;\n  begin inner; end;\n"
     "begin\n  a;\nend;", True),
    ("declare\n  l_n number := case when 1 = 1 then 1 end;\n  procedure a is begin case l_n when 1 then null; "
     "else null; end case; end;\nbegin\n  a;\nend;", False),
    # page code that starts with a statement is the inside of a block, not a declaration section (18 Dec 2026)
    ("pkg.check_owner(:P1_ID);\ndeclare\n  l_n number;\nbegin\n  null;\nend;\npkg.save(:P1_ID);\n"
     "declare\n  l_m number;\nbegin\n  null;\nend;", False),
    # page code: a DECLARE block, then statements and another block (18 Dec 2026)
    ("declare\n  l_n number;\nbegin\n  null;\nexception when others then return;\nend;\npkg.save(:P1_ID);\n"
     "declare\n  l_m number;\nbegin\n  null;\nend;", False),
    # still caught: in a DECLARE block, after a subprogram that has its own variables and a nested one
    ("declare\n  procedure a is\n    l_n number;\n    function b return number is begin return 1; end b;\n  begin\n"
     "    l_n := b;\n  end a;\n  l_x number;\nbegin\n  a;\nend;", True),
    ("create or replace trigger t for insert on x compound trigger\n  before statement is begin null; end before "
     "statement;\n  after statement is begin null; end after statement;\nend t;", False),
]
for code, want in E23_CASES:
    findings.clear()
    check_plsql(code, 'test')
    if any(f[2] == 'E23' for f in findings) != want:
        failed += 1
        print('FAIL E23', want, code[:80], [f[2] for f in findings])
CASES += E23_CASES
# W27 a trigger created enabled in a script that checks user_errors afterwards (18 Dec 2026)
W27_TRG = "create or replace trigger t_aiu\nafter insert on t\nfor each row\n%sbegin\n  null;\nend t_aiu;\n/\n"
W27_CHK = "begin\n  for r in (select 1 from user_errors where name = 'T_AIU') loop p_stop; end loop;\nend;\n/\n"
W27_CASES = [
    (W27_TRG % '' + W27_CHK, True),
    (W27_TRG % "when (new.a = 1)\ndeclare\n  l_n number;\n" + W27_CHK, True),
    (W27_TRG % 'disable\n' + W27_CHK, False),
    (W27_TRG % '', False),
    ("create table t (id number);\n" + W27_TRG % '' + W27_CHK, False),
    ("-- lint-ok W27: nobody uses t yet\n" + W27_TRG % '' + W27_CHK, False),
]
for text_, want in W27_CASES:
    findings.clear()
    lint_object_file(pathlib.Path('test.sql'), text_)
    if any(f[2] == 'W27' for f in findings) != want:
        failed += 1
        print('FAIL W27', want, text_[:80], [f[2] for f in findings])
CASES += W27_CASES
# W29 triggers made disabled, and an error can stop a re-run before they are enabled (20 Dec 2026)
W29_ON = "begin\n  execute immediate 'alter trigger t_aiu enable';\nend;\n/\n"
W29_STOP = "begin\n  raise_application_error(-20000, 'compile errors');\nend;\n/\n"
W29_TRG = "-- Safe to run again.\n" + W27_TRG % 'disable\n'
W29_CASES = [
    (W29_TRG + W29_STOP + W29_ON, True),
    (W29_TRG + W29_STOP, True),
    (W29_TRG + W29_ON + W29_STOP, False),
    # not meant to be run again; a trigger made enabled; only the trigger's own body raises
    (W27_TRG % 'disable\n' + W29_STOP + W29_ON, False),
    ("-- Safe to run again.\n" + W27_TRG % '' + W29_STOP + W29_ON, False),
    (W29_TRG.replace('null;', "raise_application_error(-20001, 'no');") + W29_ON, False),
    ("-- Safe to run again.\n-- lint-ok W29: nobody uses t yet\n" + W27_TRG % 'disable\n' + W29_STOP + W29_ON, False),
]
for text_, want in W29_CASES:
    findings.clear()
    lint_object_file(pathlib.Path('test.sql'), text_)
    if any(f[2] == 'W29' for f in findings) != want:
        failed += 1
        print('FAIL W29', want, text_[:80], [f[2] for f in findings])
CASES += W29_CASES
# E31 a comment line that lost its -- (22 Dec 2026, TURNSTILE_API, failed at install)
E31_P = "create or replace package body p as\n    -- Y when it failed.\n    %s\n    -- The log is read.\n    procedure x is begin null; end;\nend p;\n/\n"
E31_CASES = [
    (E31_P % 'Else N. Called by RENDER and VERIFY, so on every view and every', True),
    (E31_P % '-- Else N. Called by RENDER and VERIFY', False),
    (E31_P % "c_note constant varchar2(40) := 'Else N. Called by X';", False),
    (E31_P % 'when others then', False),
    ("-- one.\nprompt Pages done. Next the package\n-- two\nselect 1 from dual;\n", False),
]
for text_, want in E31_CASES:
    findings.clear()
    lint_object_file(pathlib.Path('test.sql'), text_)
    if any(f[2] == 'E31' for f in findings) != want:
        failed += 1
        print('FAIL E31', want, text_[:120], [f[2] for f in findings])
CASES += E31_CASES
# W31 WRITEAPPEND with LENGTH (23 Dec 2026)
W31_P = "create or replace procedure p (c in out nocopy clob, b in out nocopy blob, x varchar2, r raw) is\nbegin\n    %s\nend p;\n/\n"
W31_CASES = [
    (W31_P % 'dbms_lob.writeappend(c, length(x), x);', True),
    (W31_P % 'DBMS_LOB.WriteAppend( c , LENGTH( x ), x );', True),
    (W31_P % 'dbms_lob.writeappend(c, length2(x), x);', False),
    (W31_P % 'dbms_lob.append(c, to_clob(x));', False),
    (W31_P % 'dbms_lob.writeappend(b, utl_raw.length(r), r);', False),
]
for text_, want in W31_CASES:
    findings.clear()
    lint_object_file(pathlib.Path('test.sql'), text_)
    if any(f[2] == 'W31' for f in findings) != want:
        failed += 1
        print('FAIL W31', want, text_[:120], [f[2] for f in findings])
CASES += W31_CASES
# W33 a short VARCHAR2 that grows in a loop (28 Dec 2026)
W33_P = ("create or replace function f return varchar2 is\n    l_list varchar2(%s);\n    l_n number := 0;\nbegin\n    for %s loop\n"
         "        l_n := l_n + 1;\n        %s\n    end loop;\n    l_list := l_list || '.';\n    return l_list;\nend f;\n/\n")
W33_ROWS = '(select name from people)'
W33_CASES = [
    (W33_P % (4000, 'r in ' + W33_ROWS, "l_list := l_list || ', ' || r.name;"), True),
    (W33_P % (500, 'r in ' + W33_ROWS, "if l_n > 1 then L_LIST := l_list || ', '; end if;"), True),
    (W33_P % (32767, 'r in ' + W33_ROWS, "l_list := l_list || ', ' || r.name;"), False),
    (W33_P % (4000, 'i in 1..10', "l_list := l_list || ', ' || i;"), False),
    (W33_P % (4000, 'r in ' + W33_ROWS, "if length(l_list) < 3000 then l_list := l_list || ', ' || r.name; end if;"), False),
    (W33_P % (4000, 'r in ' + W33_ROWS, "l_list := substr(l_list || ', ' || r.name, 1, 4000);"), False),
    (W33_P % (4000, 'r in ' + W33_ROWS, "-- lint-ok W33: at most seven days\n        l_list := l_list || ', ' || r.name;"), False),
]
for text_, want in W33_CASES:
    findings.clear()
    lint_object_file(pathlib.Path('test.sql'), text_)
    if any(f[2] == 'W33' for f in findings) != want:
        failed += 1
        print('FAIL W33', want, text_[:200], [f[2] for f in findings])
CASES += W33_CASES
# W38 LOCK TABLE ... WAIT handled for ORA-30006 only (29 Dec 2026)
W38_S = ("create or replace procedure p is\n  e_busy exception;\n  pragma exception_init(e_busy, %s);\n%sbegin\n  %s\n"
         "exception\n  when e_busy then raise_application_error(-20001, 'busy');\nend p;\n/\n")
W38_CASES = [
    (W38_S % ('-30006', '', 'lock table t in share row exclusive mode wait 10;'), True),
    (W38_S % ('-54', '', 'lock table t in share row exclusive mode wait 10;'), False),
    (W38_S % ('-30006', '  e2 exception;\n  pragma exception_init(e2, -54);\n', 'lock table t in exclusive mode wait 5;'), False),
    (W38_S % ('-30006', '', 'for r in (select id from t for update wait 10) loop null; end loop;'), False),
    (W38_S % ('-30006', '', 'lock table t in exclusive mode nowait;'), False),
]
for text_, want in W38_CASES:
    findings.clear()
    lint_object_file(pathlib.Path('test.sql'), text_)
    if any(f[2] == 'W38' for f in findings) != want:
        failed += 1
        print('FAIL W38', want, text_[:200], [f[2] for f in findings])
CASES += W38_CASES
# W32 USER_ERRORS counted without ATTRIBUTE = 'ERROR' (28 Dec 2026)
W32_S = ("declare\n  l_n number;\nbegin\n  select count(*) into l_n from user_errors where name = 'P'%s;\n"
         "  if l_n > 0 then\n    %s;\n  end if;\nend;\n/\n")
W32_STOP = "raise_application_error(-20001, 'P has errors')"
W32_CASES = [
    (W32_S % ('', W32_STOP), True),
    (W32_S % (" and attribute = 'ERROR'", W32_STOP), False),
    (W32_S % (" and Attribute <> 'WARNING'", W32_STOP), False),
    (W32_S % ('', "dbms_output.put_line('P has errors')"), False),
    ("-- lint-ok W32: warnings must stop it too\n" + W32_S.replace('declare\n  l_n number;\n', '') % ('', W32_STOP), False),
    ("select line, text from user_errors where name = 'P';\n" + W32_S % (" and attribute = 'ERROR'", W32_STOP), False),
]
for text_, want in W32_CASES:
    findings.clear()
    lint_object_file(pathlib.Path('test.sql'), text_)
    if any(f[2] == 'W32' for f in findings) != want:
        failed += 1
        print('FAIL W32', want, text_[:120], [f[2] for f in findings])
CASES += W32_CASES
# W39 a greedy negated class before an optional group (29 Dec 2026)
W39_S = "create or replace function f(p in varchar2) return varchar2 is\nbegin\n  return regexp_substr(p, %s, 1, 1, null, 2);\nend;\n/\n"
W39_CASES = [
    (W39_S % "'is ([0-9]+)[^0-9]*( and [0-9]+)?'", True),
    (W39_S % "'is ' || c_n || '[^0-9]*( and ' || c_n || ')?'", True),
    (W39_S % "'is ([0-9]+)[^0-9 ]*( and [0-9]+)?'", False),
    (W39_S % "'is ([0-9]+)[^0-9]*?( and [0-9]+)?'", False),
    (W39_S % "'is ([0-9]+)[^0-9]*( and [0-9]+)'", False),
    (W39_S % "'<p[^>]*(>x)?'", False),
    (W39_S % "'is ([0-9]+)[^0-9]*([0-9]+)?'", False),
    (W39_S.replace('  return', '  -- lint-ok W39: the group is a comment here\n  return') % "'is ([0-9]+)[^0-9]*( and [0-9]+)?'", False),
]
for text_, want in W39_CASES:
    findings.clear()
    lint_object_file(pathlib.Path('test.sql'), text_)
    if any(f[2] == 'W39' for f in findings) != want:
        failed += 1
        print('FAIL W39', want, text_[:200], [f[2] for f in findings])
CASES += W39_CASES
# W40 a job at a fixed hour without a start date (31 Dec 2026)
W40_S = "begin\n  %sdbms_scheduler.create_job(job_name => 'J', job_type => 'STORED_PROCEDURE', job_action => 'P.X',\n    %s enabled => true);\nend;\n/\n"
W40_CASES = [
    (W40_S % ('', "repeat_interval => 'FREQ=DAILY;BYHOUR=3',"), True),
    (W40_S % ('', "start_date => systimestamp at time zone 'Etc/UTC', repeat_interval => 'FREQ=DAILY;BYHOUR=3',"), False),
    (W40_S % ('', "repeat_interval => 'FREQ=MINUTELY;INTERVAL=5',"), False),
    (W40_S % ('-- lint-ok W40: any hour will do\n  ', "repeat_interval => 'FREQ=DAILY;BYHOUR=3',"), False),
]
for text_, want in W40_CASES:
    findings.clear()
    lint_object_file(pathlib.Path('test.sql'), text_)
    if any(f[2] == 'W40' for f in findings) != want:
        failed += 1
        print('FAIL W40', want, text_[:200], [f[2] for f in findings])
CASES += W40_CASES
# W41 USER_ERRORS after ALTER SESSION SET CURRENT_SCHEMA (1 Jan 2027)
W41_S = "%sdeclare\n  l_n number;\nbegin\n  select count(*) into l_n from %s where name = 'P' and attribute = 'ERROR';\n  if l_n > 0 then raise_application_error(-20001, 'x'); end if;\nend;\n/\n"
SET_ = 'alter session set current_schema = APP;\n'
W41_CASES = [(W41_S % (SET_, 'user_errors'), True), (W41_S % (SET_, 'user_objects'), True), (W41_S % ('', 'user_errors'), False),
             (W41_S % (SET_, 'all_errors'), False), (W41_S % ('-- ' + SET_, 'user_errors'), False)]
for text_, want in W41_CASES:
    findings.clear()
    lint_object_file(pathlib.Path('test.sql'), text_)
    if any(f[2] == 'W41' for f in findings) != want:
        failed += 1
        print('FAIL W41', want, text_[:200], [f[2] for f in findings])
CASES += W41_CASES
# W42 CURRENT_SCHEMA not set back, W43 CREATE_SESSION without a clean start (1 Jan 2027)
RESET_ = "begin\n    execute immediate 'alter session set current_schema = ' || dbms_assert.enquote_name(user, false);\nend;\n/\n"
CS_ = "begin\n    apex_session.create_session(p_app_id => 1, p_page_id => 1, p_username => 'X');\nend;\n/\n"
CLEAN_ = "exec dbms_session.modify_package_state(dbms_session.reinitialize)\n"
D47_ = "declare\n  l_n number;\n  l_a number;\nbegin\n  %s\n  select count(*) into l_n from apex_application_page_proc where application_id = 1;\n  if l_n = 0 then execute immediate 'drop view x'; end if;\nend;\n/\n"
D46_ = "begin\n  for r in (select object_name n from dba_objects where status = 'INVALID' and owner = 'A') loop\n    %s\n    execute immediate 'drop view ' || r.n;\n  end loop;\nend;\n/\n"
G45_ = ("declare\n  l_n number;\nbegin\n  select count(*) into l_n from all_source where owner = 'A' and name = 'P' and type in (%s);\n  if l_n <> 9 then raise_application_error(-20001, 'x'); end if;\nend;\n/\n"
        "create or replace package p as\n  procedure x;\nend p;\n/\n")
W42_CASES = [('W42', SET_ + 'create table t (id number);\n', True), ('W42', SET_ + 'create table t (id number);\n' + RESET_, False),
             ('W42', 'create table t (id number);\n', False), ('W42', '-- lint-ok W42: the last script of the run\n' + SET_, False), ('W42', '-- ' + SET_, False),
             ('W44', CLEAN_ + CS_ + CS_.replace('end;', "  if apex_authorization.is_authorized('A') then null; end if;\nend;"), True),
             ('W44', CLEAN_ + CS_ + CS_.replace('end;', "  apex_authorization.reset_cache;\n  if apex_authorization.is_authorized('A') then null; end if;\nend;"), False),
             ('W44', CLEAN_ + CS_ + CS_, False),
             ('W45', G45_ % "'PACKAGE BODY'", True), ('W45', G45_ % "'PACKAGE BODY', 'PACKAGE'", False), ('W45', (G45_ % "'PACKAGE BODY'").replace('create or replace package p', 'create or replace package body p'), False),
             ('W46', D46_ % '', True), ('W46', D46_ % "execute immediate 'alter view ' || r.n || ' compile';", False), ('W46', (D46_ % '').replace("'INVALID'", "'VALID'"), False),
             ('W47', D47_ % '', True), ('W47', D47_ % 'select count(*) into l_a from apex_applications where application_id = 1;', False), ('W47', (D47_ % '').replace("'drop view x'", "'grant select on x to y'"), False),
             ('W43', CS_, True), ('W43', CLEAN_ + CS_, False), ('W43', CS_.replace('apex_session.create_session(', 'my_log.add('), False)]
for rule, text_, want in W42_CASES:
    findings.clear()
    lint_object_file(pathlib.Path('test.sql'), text_)
    if any(f[2] == rule for f in findings) != want:
        failed += 1
        print('FAIL', rule, want, text_[:200], [f[2] for f in findings])
CASES += W42_CASES
# E32 / E33 / E3 wider / W34 (28 Dec 2026, the offline kit, all found in review)
J = ("create or replace package body p as\n    procedure x(p_in in json_object_t) is\n        l_o json_object_t := json_object_t();\n"
     "        l_c clob;\n        l_n number;\n    begin\n        %s\n    end x;\nend p;\n/\n")
NEW_CASES = [
    ('E32', J % "insert into t (a) values (l_o.to_clob);", True),
    ('E32', J % "update t set a = p_in.get_string('x') where id = 1;", True),
    ('E32', J % "select count(*) into l_n from t where a = l_o.get_string('x');", True),
    ('E32', J % "l_c := l_o.to_clob; insert into t (a) values (l_c);", False),
    ('E32', J % "for r in (select a from t) loop l_o.put('a', r.a); end loop;", False),
    ('E32', J % "if l_n = 1 then l_c := l_o.to_clob; end if;", False),
    ('E33', J % "if app.definition.has('x') then l_n := 1; end if;", True),
    ('E33', J % "l_n := app.definition.get_array('x').get_size;", True),
    ('E33', J % "if app.definition().has('x') then l_n := 1; end if;", False),
    ('E33', J % "for r in (select o from t) loop l_n := r.o.get_number('x'); end loop;", False),
    ('E3', "create or replace package p as\n    procedure x;\nend p;\n/\ncreate or replace package body p as\n    function me return varchar2 is\n"
           "    begin\n        return user;\n    end me;\n    procedure x is\n        l_n number;\n    begin\n        select count(*) into l_n "
           "from t where created_by = me;\n    end x;\nend p;\n/\n", True),
    ('E3', "create or replace package p as\n    procedure x;\n    function me return varchar2;\nend p;\n/\ncreate or replace package body p as\n"
           "    function me return varchar2 is\n    begin\n        return user;\n    end me;\n    procedure x is\n        l_n number;\n    begin\n"
           "        select count(*) into l_n from t where created_by = me;\n    end x;\nend p;\n/\n", False),
    ('W34', "begin\n  execute immediate 'alter package p compile body';\nend;\n/\n", True),
    ('W34', "begin\n  execute immediate 'alter package p compile body';\nexception when others then dbms_output.put_line(sqlerrm);\nend;\n/\n", False),
    ('W34', "declare\n  e exception;\n  pragma exception_init(e, -24344);\nbegin\n  execute immediate 'alter view v compile';\nend;\n/\n", False),
    ('W34', "begin\n  execute immediate 'alter table t add (c number)';\nend;\n/\n", False),
    # W36 / W37 code that depends on one APEX release (29 Dec 2026, the upgrade from 24.2 to 26.1)
    ('W36', "create or replace function f return varchar2 is\n  l varchar2(99);\nbegin\n  select max(attribute_04) into l from apex_appl_plugin_settings where application_id = 1;\n  return l;\nend;\n/\n", True),
    ('W36', "create or replace view v as\nselect a.attribute_01 x from apex_application_authorization a;\n", True),
    ('W36', "create or replace view v as\nselect coalesce(attribute_01, json_value(attributes, '$.plsql_function_body')) x from apex_application_authorization;\n", False),
    ('W36', "create or replace view v as\nselect authorization_scheme_name x from apex_application_authorization;\n", False),
    ('W36', "create or replace function f(p_item in apex_plugin.t_item) return varchar2 is\nbegin\n  return p_item.attribute_01;\nend;\n/\n", False),
    ('W36', "begin\n  select count(*) into l_n from apex_application_authorization;\n  l_x := p_plugin.attribute_01;\nend;\n/\n", False),
    ('W37', "create or replace package body p as\n  procedure x is\n  begin\n    wwv_flow_imp.import_begin(p_version_yyyy_mm_dd => '2024.11.30', p_release => '24.2.4');\n  end;\nend p;\n/\n", True),
    ('W37', "create or replace package body p as\n  procedure x is\n  begin\n    wwv_flow_imp.component_begin(p_version_yyyy_mm_dd => apex_in_use('API'));\n  end;\nend p;\n/\n", False),
    ('W37', "begin\nwwv_flow_imp.component_begin (\n p_version_yyyy_mm_dd=>'2024.11.30'\n,p_release=>'24.2.4'\n);\nend;\n/\n", False),
    ('W37', "create or replace procedure q is\nbegin\n  null;\nend;\n/\nbegin\nwwv_flow_imp.component_begin(p_version_yyyy_mm_dd=>'2024.11.30');\nend;\n/\n", False),
    # W35 INSTR of a possible NULL = 0 as a guard (29 Dec 2026)
    ('W35', "begin\n  if instr(actions(1, 2), ':' || 'X' || ':') = 0 then\n    raise_application_error(-20001, 'no');\n  end if;\nend;\n/\n", True),
    ('W35', "begin\n  if 1 = 1 and instr(pkg.actions(1), ':X:') = 0 then\n    raise_application_error(-20001, 'no');\n  end if;\nend;\n/\n", True),
    ('W35', "begin\n  if nvl(instr(actions(1, 2), ':X:'), 0) = 0 then\n    raise_application_error(-20001, 'no');\n  end if;\nend;\n/\n", False),
    ('W35', "begin\n  if instr(nvl(actions(1), '-'), ':X:') = 0 then\n    raise_application_error(-20001, 'no');\n  end if;\nend;\n/\n", False),
    ('W35', "begin\n  if instr(':' || actions(1) || ':', ':X:') = 0 then\n    raise_application_error(-20001, 'no');\n  end if;\nend;\n/\n", False),
    ('W35', "begin\n  if instr(actions(1), ':X:') > 0 then\n    null;\n  end if;\nend;\n/\n", False),
    ('W35', "declare\n  l_n number;\nbegin\n  select count(*) into l_n from t where instr(upper(name), 'X') = 0;\nend;\n/\n", False),
    ('W35', "declare\n  l_a varchar2(9) := 'a';\nbegin\n  if instr(l_a, 'X') = 0 then\n    l_a := 'b';\n  end if;\nend;\n/\n", False),
]
for rule, text_, want in NEW_CASES:
    findings.clear()
    lint_object_file(pathlib.Path('test.sql'), text_)
    if any(f[2] == rule for f in findings) != want:
        failed += 1
        print('FAIL', rule, want, text_[:240], [f[2] for f in findings])
CASES += NEW_CASES
# E34 (29 Dec 2026, a package that copies records to another year, found in review)
B = ("create or replace package body p as\n    procedure x(p_all in boolean default false) is\n        l_later boolean := true;\n        l_n number;\n"
     "    begin\n        %s\n    end x;\nend p;\n/\n")
E34_CASES = [
    ('E34', B % "insert into t (a, b) values (1, case when l_later then 2 end);", True),
    ('E34', B % "select count(*) into l_n from t where a = 1 and p_all;", True),
    ('E34', B % "update t set a = case when not l_later then 1 else 2 end where id = 5;", True),
    ('E34', B % "l_n := case when l_later then 2 end; insert into t (a) values (l_n);", False),
    ('E34', B % "for r in (select a from t) loop if l_later and r.a = 1 then l_n := 1; end if; end loop;", False),
    ('E34', B % "select count(*) into l_n from t where l_later = 'Y' and t.l_later is not null;", False),
]
for rule, text_, want in E34_CASES:
    findings.clear()
    lint_object_file(pathlib.Path('test.sql'), text_)
    if any(f[2] == rule for f in findings) != want:
        failed += 1
        print('FAIL', rule, want, text_[:300], [f[2] for f in findings])
CASES += E34_CASES
# E35 (29 Dec 2026, a Save process that had never worked, found by APEX's own code checker)
E35_CASES = [
    # STANDARD_HASH belongs to E1 (2 Jan 2027, a test script)
    ('E1', B % "l_h := rawtohex(standard_hash(l_t, 'SHA256'));", True),
    ('E1', B % "select rawtohex(standard_hash(l_t, 'SHA256')) into l_h from dual;", False),
    ('E35', B % "insert into t (a) values (case when :P1_FREE = 'Y' then 0 else nvl(:P1_AMOUNT, 0) end);", True),
    ('E35', B % "update t set a = case when :P1_FREE = 'Y' then :P1_AMOUNT else 0 end where id = :P1_ID;", True),
    ('E35', B % "insert into t (a) values (case when :P1_FREE = 'Y' then 0 else to_number(:P1_AMOUNT) end);", False),
    ('E35', B % "insert into t (a) values (case when :P1_FREE = 'Y' then 0 else nvl(to_number(:P1_AMOUNT), 0) end);", False),
    ('E35', B % "l_n := case when :P1_FREE = 'Y' then 0 else nvl(:P1_AMOUNT, 0) end;", False),
    ('E35', B % "insert into t (a) values (case when :P1_FREE = 'Y' then 'x' else :P1_NAME end);", False),
    ('E35', B % "update t set a = case when b = 1 then 0 else c end where id = :P1_ID;", False),
]
for rule, text_, want in E35_CASES:
    findings.clear()
    lint_object_file(pathlib.Path('test.sql'), text_)
    if any(f[2] == rule for f in findings) != want:
        failed += 1
        print('FAIL', rule, want, text_[:300], [f[2] for f in findings])
CASES += E35_CASES
# which validations of a page are read (29 Dec 2026): two in live apps had a subquery in the RETURN and were never looked at, as
# a validation has its own names for a function body and its code usually stands in wwv_flow_string.join(...)
V = ("wwv_flow_imp_page.create_page_validation(\n p_id=>1\n,p_validation_name=>'V'\n,p_validation=>wwv_flow_string.join(wwv_flow_t_varchar2(\n"
     "'-- a note',\n%s))\n,p_validation2=>'PLSQL'\n,p_validation_type=>'%s'\n);\n")
VALIDATION_CASES = [
    ('E5', V % ("'return not exists (select 1 from t where id = :P1_ID);'", 'FUNC_BODY_RETURNING_BOOLEAN'), True),
    ('E5', V % ("'return to_number(:P1_A) >= nvl((select b from t where id = :P1_ID), 0);'", 'FUNC_BODY_RETURNING_BOOLEAN'), True),
    ('E5', V % ("'return case when (select b from t) = 1 then ''No'' end;'", 'FUNC_BODY_RETURNING_ERR_TEXT'), True),
    ('E5', V % ("'declare l_n number; begin select count(*) into l_n from t where id = :P1_ID; return l_n = 0; end;'", 'FUNC_BODY_RETURNING_BOOLEAN'), False),
    ('E5', V % ("'select 1 from t where id = (select max(id) from t)'", 'NOT_EXISTS'), False),
]
for rule, text_, want in VALIDATION_CASES:
    findings.clear()
    lint_apex_file(pathlib.Path('page_test.sql'), text_)
    if any(f[2] == rule for f in findings) != want:
        failed += 1
        print('FAIL validation', rule, want, text_[:300], [f[2] for f in findings])
CASES += VALIDATION_CASES
# which checks a file gets (29 Dec 2026): a package that calls APEX's import, or a script that only names it, is ordinary code; an
# export, with its import calls at the start of a line, is not
import tempfile  # noqa: E402
BAD = "create or replace function f return number is\nbegin\n  return nvl2(1, 2, 3);\nend;\n/\n"
ROUTE_CASES = [
    ('E1', BAD + "begin\n  wwv_flow_imp.component_end;\nend;\n/\n", True),
    ('E1', "-- names wwv_flow_imp.import_begin only\n" + BAD, True),
    ('W37', "create or replace package body p as\n  procedure x is\n  begin\n    wwv_flow_imp.import_begin(p_version_yyyy_mm_dd => '2024.11.30');\n  end;\nend p;\n/\n", True),
    ('W37', "begin\nwwv_flow_imp.component_begin (\n p_version_yyyy_mm_dd=>'2024.11.30'\n);\nend;\n/\n", False),
]
with tempfile.TemporaryDirectory() as folder:
    for i, (rule, text_, want) in enumerate(ROUTE_CASES):
        findings.clear()
        file = pathlib.Path(folder) / f'route_{i}.sql'
        file.write_text(text_, encoding='utf-8')
        lint(file)
        if any(f[2] == rule for f in findings) != want:
            failed += 1
            print('FAIL route', rule, want, text_[:120], [f[2] for f in findings])
CASES += ROUTE_CASES
print(f'{len(CASES) - failed} of {len(CASES)} cases right')
sys.exit(1 if failed else 0)
