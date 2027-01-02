# apex-lint rules

Each rule: the mistake, why Oracle refuses it, a bad and a good example, how to fix it (hand-written code and in a
Python page generator), and where it came from. Newest rules last. Template for a new rule at the end.

Words used here:
- **SQL statement**: SELECT, INSERT, UPDATE, DELETE, MERGE, a cursor's query, or a FOR loop's `(select ...)`.
- **PL/SQL expression**: any value computed in PL/SQL code outside a SQL statement: the right side of `:=`, an IF or
  CASE condition, a function argument, and an APEX condition of type "Expression" in PL/SQL.
- **Generator**: the Python script that writes a project's APEX page files (`App<id>/pages/_generator/gen_app_*.py`).

---

## E1: NVL2 or DECODE in PL/SQL outside a SQL statement

**Why it fails.** NVL2 and DECODE exist only in SQL. In PL/SQL code Oracle answers PLS-00201 (NVL2 "must be
declared") or PLS-00204 (DECODE "may be used inside a SQL statement only"). In a package that is a compile error; in
APEX page code it is an error when the page runs.

```sql
-- wrong
l_text := nvl2(r.phone, 'Phone: ' || r.phone, null);
l_kind := decode(p_type, 'A', 'Annual', 'Other');
-- right
l_text := case when r.phone is not null then 'Phone: ' || r.phone end;
l_kind := case p_type when 'A' then 'Annual' else 'Other' end;
-- fine: inside SQL they are allowed
select nvl2(phone, 'Y', 'N') into l_has from pc_customer where id = p_id;
```

**Fix.** CASE, or a small public helper function (e.g. `my_pkg.nn`).

`STANDARD_HASH` is the same (2 Jan 2027, a test script, PLS-00201): `select standard_hash(l_x, 'SHA256') into l_h from dual;`, or `dbms_crypto.hash` in PL/SQL.

## E2: END label does not match

**Why it fails.** `END name;` must name the unit (procedure, function, package, trigger) or a `<<label>>` it closes:
PLS-00113.

```sql
procedure save_visit is begin ... end save_plan;   -- wrong
procedure save_visit is begin ... end save_visit;  -- right
```

**Fix.** Rename the END, or drop the name (`end;`).
**Not flagged.** Names in double quotes (`"APP"."F_X"` ... `end f_x;`, 3 Dec 2026) and an indented
`  CREATE OR REPLACE EDITIONABLE ...` as `DBMS_METADATA.GET_DDL` writes it (4 Dec 2026: the lint read such a unit
from its column-1 `BEGIN`, so `END P_NOTIFY;` on a live procedure was a false E2).

## E3: a package-private function called inside SQL

**Why it fails.** A function declared only in the package body (not in the spec) cannot be called from a SQL
statement, even one inside the same package: PLS-00231.

```sql
-- in the body only:  function svc(p_code varchar2) return number;
insert into pc_service_plan (service_type_id) values (svc('GPC'));   -- wrong
l_svc := svc('GPC');                                                    -- right: the value first
insert into pc_service_plan (service_type_id) values (l_svc);
```

**Fix.** Put the value in a variable before the statement, or declare the function in the spec (only if it should
be public).
**Without brackets.** A function with no parameters is called by its bare name, and that fails the same way:
`set unlocked_by = who` or `values (..., who)` with `function who return varchar2` in the body only. A bare name can
also be a column of the table (Oracle then reads the column), so the lint flags it only inside an INSERT's
`VALUES (...)`, and right of `=` in an UPDATE's SET when the unit never uses the name as a column.
**Limit.** The lint knows the spec only when it is in the same file as the body.

## E4: text in double quotes in PL/SQL

**Why it fails.** In Oracle, double quotes make a **name** (a quoted identifier), never text. `"Today's visits"` is
read as a column or variable called `Today's visits`: PLS-00201. In APEX region code the whole region then fails
("Error during rendering of region").

```sql
card(70, 'My Day', "Today's visits on your phone", 'fa-mobile');     -- wrong
card(70, 'My Day', 'Today''s visits on your phone', 'fa-mobile');    -- right ('' is one apostrophe)
card(70, 'My Day', q'[Today's visits on your phone]', 'fa-mobile');  -- right (q-quote)
```

**Generator trap.** In a Python string that holds PL/SQL, do not switch to double quotes to dodge an apostrophe;
write `'Today''s ...'` in the PL/SQL.
**Not flagged.** Quoted names without spaces (`"MY_PKG".f`) and quoted column aliases inside SQL
(`select a "Total Hours"`).

## E5: a subquery inside a PL/SQL expression

**Also in a validation's function body** (`return not exists (select ...);`), read since 29 Dec 2026: two such validations were in live apps since
November, because the lint did not know the type names `FUNC_BODY_RETURNING_BOOLEAN` / `..._ERR_TEXT` and skipped code written on several lines.
APEX's own code checker found them. Saving on such a page fails for everybody. Use a validation of type *No Rows returned*, or select into a variable first.

**Why it fails.** PL/SQL allows a query only as a SQL statement, never inside an expression: PLS-00405. An APEX
condition of type "Expression" in PL/SQL is such an expression, so the page fails with "Error processing condition"
when it opens.

```sql
-- wrong: button condition, Expression, language PL/SQL
:P71_ID is not null and (select status from pc_visit where id = :P71_ID) in ('SCHEDULED', 'MISSED')
-- right: the same text as a SQL expression (Expression, language SQL), or a function that does the select
-- wrong in code
if not (... and exists (select null from pc_visit_material where visit_id = :P71_ID)) then
-- right in code
select count(*) into l_n from dual where ... and exists (select null from pc_visit_material where visit_id = :P71_ID);
if l_n = 0 then
```

**Fix.** APEX condition: set its language to SQL (every function it calls must be public and must not change data),
or call a function that selects. Code: select into a variable first.
**Generator.** A generator can pick the language itself: `expr_lang(expr)` returns `'SQL'` when the expression
holds `(select`, and every condition helper (`cond_plsql`, `region_when`, `plug_cond`, `report_cond`,
`read_only_unless`, validations, item `display_when`) uses it. Give every generator that helper.
**Not flagged.** Subqueries inside SQL statements, FOR loop cursors, and conditions of type EXISTS / NOT_EXISTS /
SQL expression (all SQL).

## E6: APEX_MAIL.SEND with one body as text and the other a CLOB

**Why it fails.** `APEX_MAIL.SEND` has a version with VARCHAR2 bodies and one with CLOB bodies. Text in one body and
a CLOB in the other matches both, so the unit does not compile: PLS-00307 "too many declarations of 'SEND' match
this call".

```sql
-- wrong: p_body is text, l_html is a CLOB
l_mail := apex_mail.send(p_to => l_to, p_from => l_from, p_subj => l_subj,
                         p_body => 'Found ' || l_n || ' rows', p_body_html => l_html);
-- right: both CLOBs
l_text := 'Found ' || l_n || ' rows';                 -- l_text clob
l_mail := apex_mail.send(p_to => l_to, p_from => l_from, p_subj => l_subj,
                         p_body => l_text, p_body_html => l_html);
-- also right: p_body => to_clob('Found ' || l_n || ' rows')
```

**Fix.** Give both bodies the same type: a CLOB variable, or `to_clob(...)` around the text.
**Not flagged.** Both bodies text, or both CLOB; `to_clob(...)`; a concatenation with a CLOB variable in it (that is
a CLOB); a bare `null` (matches either); a body whose type the lint cannot tell (a function call). `''` IS
text: `p_body => ''` with a CLOB html body fails too (parse-checked on APEX 24.2).

## E0: an install script calls a missing file

**Why it fails.** SQL Developer stops (or skips) at `@<path>` when the file is not there: SP2-0310.
**Fix.** Correct the path; give full absolute paths (SQL Developer does not resolve relative `@` paths).

## W1: WHEN OTHERS THEN NULL

**Why it matters.** It swallows every error, so a failure is never seen or logged (the db skill's code-quality
checklist).
**Fix.** Log and re-raise, or catch only the errors you expect (`when no_data_found then ...`). Where swallowing is
deliberate (e.g. a mail failure must never stop a sign-in), log it instead of `null`.

## Rules from the common PL/SQL rule sets (5 Dec 2026)

The
ideas come from the well-known rule sets: the Trivadis PL/SQL & SQL Coding Guidelines (checked by db* CODECOP in VS
Code), ZPA and SonarQube's PL/SQL rules. Only rules that catch real bugs and that a pattern can check without false
findings were taken; most of those sets are naming and layout style, which this lint leaves out. No rule text or code
was copied. E7-E10 do not always stop a compile, but they are never what was meant, so they count as errors.

## E7: comparison with NULL

**Why it fails.** NULL is unknown, so `x = null`, `x != null` and `x <> null` are never true: the IF never runs, the
WHERE finds no rows. No error is raised.

```sql
-- wrong
if l_phone = null then ...
select count(*) into n from t where closed_on = null;
-- right
if l_phone is null then ...
select count(*) into n from t where closed_on is null;
-- fine: assignments
l_x := null;  f(p_a => null);  update t set a = null where id = p_id;
```

**Fix.** `IS NULL` / `IS NOT NULL`.
**Not flagged.** `:=`, `=>`, `DEFAULT NULL`, and `col = null` in an UPDATE's (or MERGE's) SET list.

## E8: COMMIT or ROLLBACK in a trigger

**Why it fails.** A trigger runs inside the statement that fired it; ending the transaction there raises ORA-04092
when the trigger fires.

**Fix.** Leave COMMIT to the caller. A trigger that must save something regardless (a log) uses
`pragma autonomous_transaction` (then COMMIT is required there).
**Not flagged.** Autonomous triggers; COMMIT in procedures.

## E9: RAISE_APPLICATION_ERROR number out of range

**Why it fails.** Only -20000 .. -20999 are allowed; any other number raises ORA-21000 instead of your message.

**Fix.** A number in the range, ideally a named constant per error in the package spec.
**Not flagged.** A constant or variable (the lint cannot see its value).

## E10: a column compared with itself

**Why it fails.** `where id = id` is true for every row with an id, so a DELETE or UPDATE hits the whole table. It
happens when a PL/SQL variable or parameter has the column's name: inside SQL the column wins.

```sql
-- wrong (parameter named like the column)
procedure del(id number) is begin delete from t where id = id; end;
-- right
procedure del(p_id number) is begin delete from t where id = p_id; end;
```

**Fix.** Prefix variables (`l_`, `p_`), or qualify them with the unit's name (`del.id`).
**Not flagged.** Two different names or aliases (`t.id = s.id`), binds (`:new.id`), comparisons outside SQL, and
`set a = a` in an UPDATE (an assignment, e.g. touching a row so its trigger runs).

## E11: doubled single quotes in an XMLTABLE PATH

**Why it fails.** Inside a SQL string, `''` is a quote, so `path '*[local-name()=''author'']'` looks right, but
Oracle's XMLTABLE (and XMLQUERY) refuses it: ORA-00907 "missing right parenthesis" when the statement is parsed, in a
package at compile time or, in dynamic SQL, when it runs. XPath strings take double quotes as well, and those work.

```sql
-- wrong
select t.a from xmltable('/rss/channel' passing l_xml
                columns a varchar2(4000) path '*[local-name()=''author''][1]') t;
-- right
select t.a from xmltable('/rss/channel' passing l_xml
                columns a varchar2(4000) path '*[local-name()="author"][1]') t;
```

**Fix.** Write the XPath's own strings in double quotes. A namespace check works the same way:
`*[local-name()="author" and namespace-uri()="http://www.itunes.com/dtds/podcast-1.0.dtd"]`.
**Not flagged.** PATH strings without doubled quotes, `''` in other strings, and PATH inside a comment.

## E12: INSERT ... SELECT with RETURNING INTO

**Why it fails.** `RETURNING ... INTO` hands back the values of the row an `INSERT ... VALUES` just added. Oracle does
not allow it on `INSERT ... SELECT` (which may add any number of rows): the unit does not compile, ORA-00933 "SQL
command not properly ended".

```sql
-- wrong
insert into uploaded_file (file_name, file_blob)
select filename, blob_content from apex_application_temp_files where name = p_name
returning id into l_id;
-- right
select filename, blob_content into l_name, l_blob
from   apex_application_temp_files where name = p_name;
insert into uploaded_file (file_name, file_blob)
values (l_name, l_blob)
returning id into l_id;
```
**Not flagged.** `INSERT ... VALUES ... RETURNING INTO` (also with a scalar subquery inside VALUES), and
`INSERT ... SELECT` without RETURNING.

## E13: SQLERRM / SQLCODE inside a SQL statement

**Why it fails.** `SQLERRM` and `SQLCODE` exist only in PL/SQL. Used inside a SQL statement, typically an UPDATE
that records the error in an exception handler, the unit does not compile: ORA-00904 "SQLERRM": invalid identifier.

```sql
-- wrong
exception when others then
    update job_log set status = 'FAILED', message = substr(sqlerrm, 1, 4000) where id = l_id;
-- right
exception when others then
    l_err := substr(sqlerrm || chr(10) || dbms_utility.format_error_backtrace, 1, 4000);
    rollback;
    update job_log set status = 'FAILED', message = l_err where id = l_id;
```
Read it before a ROLLBACK as well, so nothing in between can change it.
**Not flagged.** SQLERRM / SQLCODE in PL/SQL assignments and calls.

## E14: static SQL on a table or column made by dynamic DDL in the same block

**Why it fails.** A PL/SQL block (or unit) is compiled as a whole before any of it runs. A table created with
`execute immediate 'create table X ...'`, or a column added with `'alter table T add (C ...)'`, does not exist yet
when the block compiles. Any static SQL in the same block that names X, or C on T, stops the block with
ORA-00942 (table) or ORA-00904 (column), and none of it runs. That includes DDL passed as a string to a helper
procedure.

```sql
-- wrong
begin
    execute immediate 'create table name_bkp as select id, name from lecturer';
    select count(*) into l_n from name_bkp;                         -- ORA-00942: the block never runs
end;
-- right: dynamic for this statement too (or create the table in an earlier block)
begin
    execute immediate 'create table name_bkp as select id, name from lecturer';
    execute immediate 'select count(*) from name_bkp' into l_n;
end;
```
**Not flagged.** The same names inside strings (dynamic SQL), statements on other tables, `add constraint` /
`add primary key`, and plain SQL statements outside a PL/SQL block (they run one by one, after the DDL).

## W2: TO_DATE / TO_TIMESTAMP without a format mask

**Why it matters.** Without a mask the text is read with the session's NLS date format, so the same code works on one
server or browser session and fails (ORA-01861 / ORA-01843) or reads the wrong date on another.
**Fix.** Always give the mask: `to_date(:P1_DATE, 'DD-MON-YYYY')`.

## W3: INSERT without a column list

**Why it matters.** `insert into t values (...)` depends on the table's column order and count: adding a column
breaks it (ORA-00947) or, worse, fills the wrong columns.
**Fix.** Name the columns. **Not flagged.** `insert into t values l_rec` (a whole record).

## W4: VARCHAR instead of VARCHAR2

**Why it matters.** Oracle reserves VARCHAR for a possible future meaning (NULL and '' handled differently).
**Fix.** VARCHAR2.

## W5: code after RETURN or RAISE

**Why it matters.** A statement right after RETURN / RAISE in the same block never runs: usually a misplaced line or
a missing END IF.
**Fix.** Move or remove the line. **Not flagged.** The next branch (`ELSE`, `ELSIF`, `WHEN`, `EXCEPTION`, `END`),
`RAISE_APPLICATION_ERROR`, and a function's declared `RETURN type`.

## W6-W10: ideas from the pllint project's rule list (8 Dec 2026)

Added 8 Dec 2026 after a look at github.com/koustapp/pllint: ideas only, no code copied.
All five can be meant, so they are warnings. When one is meant, say so in a comment that the lint reads:
`-- lint-ok W7: the outside service has already acted, so each row is committed` placed just before the statement
(after the previous `;`) or on the statement's first line. The comment names the rule and says why; it silences that
rule for that statement only.

## W6: UPDATE / DELETE without WHERE

**Why it matters.** It changes every row of the table. Usually a lost WHERE (a line deleted, a condition moved).
**Fix.** Add the WHERE. If every row is meant (clearing a work table), add a `lint-ok W6` comment saying so.
**Not flagged.** `SELECT ... FOR UPDATE`, a trigger's `BEFORE UPDATE ON`, a MERGE's `UPDATE SET`, a collection's
`.DELETE`, `WHERE CURRENT OF`. A WHERE inside a subquery of the SET list does not count as the statement's WHERE.

## W7: COMMIT inside a loop

**Why it matters.** One commit per row is slow, and a failure halfway leaves part of the work saved and part not, with
no clean point to rerun from (and ORA-01555 risk on the loop's own cursor).
**Fix.** Commit once after the loop. Keep it per row only when each row must survive on its own (an outside service
has already acted on it, or one row's failure must not undo the others), with a `lint-ok W7` comment.
**Not flagged.** A COMMIT after `END LOOP`.

## W8: SELECT ... INTO inside a loop

**Why it matters.** One query per loop row (the "N+1" pattern): fine for 10 rows, slow for 10,000.
**Fix.** Join the lookup into the loop's cursor (`for r in (select a.*, b.name from a join b ...)`), or read it once
before the loop.
**Not flagged.** A SELECT INTO before or after the loop; `INSERT ... SELECT` in a loop.

## W9: NOT IN (subquery)

**Why it matters.** `a not in (select b from u)` returns no rows at all when any `b` is NULL (NULL makes the NOT IN
unknown for every row). No error: the report is simply empty.
**Fix.** `not exists (select 1 from u where u.b = t.a)`, or `where b is not null` inside the subquery.
**Not flagged.** `NOT IN (1, 2)` with a list of values.

## W10: dynamic SQL built with || from input

**Why it matters.** `execute immediate 'delete from t where a = ' || :P1_X` runs whatever the user typed as SQL
(SQL injection).
**Fix.** Values as binds: `execute immediate 'delete from t where a = :1' using :P1_X`. Names (table, column) through
`DBMS_ASSERT.ENQUOTE_NAME` / `SQL_OBJECT_NAME` / `SIMPLE_SQL_NAME`.
**Flagged.** EXECUTE IMMEDIATE / OPEN ... FOR text, or a variable it runs (`l_sql := ... || ...`), concatenating an
APEX item or bind (`:P1_X`), `V('...')` / `NV('...')`, `APEX_UTIL.GET_SESSION_STATE`, or (in a stored unit, CREATE
...) a parameter named `p_...`.
**Not flagged.** Operands wrapped in DBMS_ASSERT; dictionary values (`r.table_name`); a `p_` parameter of a helper
inside an anonymous block (an install script's local procedure, fed literals).

## E15-E20, W11-W19: the Trivadis guidelines (10 Dec 2026)

Added 10 Dec 2026, when the question was whether to bring in dbLinter and utPLSQL. dbLinter checks the Trivadis PL/SQL & SQL Coding Guidelines (Apache 2.0). Of its 124
guidelines, these are the ones that catch a real bug and that a pattern can check; each names its G- number. Our own
wording and code. Already covered before: G-2150 (E7), G-2320 (W4), G-3110 (W3), G-3310 (W7), G-9010 (W2),
G-1020 / G-7120 (E2), G-4220 / G-4240 in PL/SQL (E1), G-1080 in SQL (E10). Left out: style and naming guidelines, and
the ones that need a parser (OUT parameter never set, cursor never closed, unused parameter). utPLSQL is not a lint
rule: it runs tests in the database, so it is a separate step if it is ever installed.

## E15: ROWNUM and ORDER BY in the same query (G-3185)

**Why it fails.** ROWNUM is given to rows as they are read, before ORDER BY sorts them. `where rownum = 1 order by
created desc` returns any one row, then sorts that one row: not the newest. No error, just the wrong row.

```sql
select id into l_id from orders where rownum = 1 order by created desc;            -- wrong
select id into l_id from orders order by created desc fetch first 1 rows only;     -- right
select id into l_id from (select id from orders order by created desc) where rownum = 1;  -- right
```

**Not flagged.** ROWNUM in an outer query over a sorted inner query; `row_number() over (order by ...)`.

## E16: comparison with '' (G-2330)

**Why it fails.** In Oracle an empty string is NULL, so `x = ''`, `x <> ''` and `x != ''` are never true (like E7).

```sql
if l_name = '' then ...        -- wrong: never runs
if l_name is null then ...     -- right
```

**Not flagged.** `x := ''` (assignment), `p => ''` (named argument), `'' || x`, `set a = ''` in an UPDATE.

## E17: GROUP BY with a number (G-3182)

**Why it fails.** On 19c, `group by 1` groups by the constant 1, not by the first column: ORA-00979 when the select
list has other columns, or every row in one group.
**Fix.** Name the column or expression. (ORDER BY 1 is fine: ORDER BY does take positions.)

## E18: an own exception named like a predefined one (G-5030)

**Why it fails.** `no_data_found exception;` declares a new exception that hides Oracle's: in that scope `when
no_data_found` catches only the new one, so the real "no data found" error goes past the handler.
**Fix.** Name it `e_...`.

## E19: autonomous transaction without COMMIT / ROLLBACK

**Why it fails.** A unit with `pragma autonomous_transaction` that changes data must commit or roll back before it
returns: ORA-06519 "active autonomous transaction detected and rolled back".
**Flagged.** The pragma's procedure / function (or trigger, block) has INSERT / UPDATE / DELETE / MERGE but no COMMIT or
ROLLBACK. **Not flagged.** An autonomous function that only reads.

## E20: EXIT WHEN %NOTFOUND straight after a BULK COLLECT ... LIMIT fetch (G-4120)

**Why it fails.** The last fetch returns fewer rows than the limit and sets %NOTFOUND, so the loop exits before those
rows are processed: the last batch is lost, no error.

```sql
loop fetch c bulk collect into l_rows limit 100; exit when c%notfound; process(l_rows); end loop;        -- wrong
loop fetch c bulk collect into l_rows limit 100; exit when l_rows.count = 0; process(l_rows); end loop;  -- right
```

## E21: a PL/SQL reserved word as a name

**Why it fails.** PL/SQL reserved words (Oracle's "PL/SQL Reserved Words" list: SHARE, SIZE, START, DESC, MODE, TYPE,
VIEW, OPTION, RESOURCE, INDEX ...) cannot name a function, procedure, cursor, type, parameter or variable:
PLS-00103 "Encountered the symbol SHARE". In APEX region code that is only seen when the page draws.

```sql
function share (p_n in pls_integer) return varchar2 is ...    -- wrong: PLS-00103
function pct_of (p_n in pls_integer) return varchar2 is ...   -- right
procedure p (start in date) ...                               -- wrong
procedure p (p_start in date) ...                             -- right
```

**Read:** the name after FUNCTION / PROCEDURE / CURSOR / TYPE / SUBTYPE where a declaration starts, and a parameter or
variable name followed by a mode, CONSTANT or a data type. **Not flagged:** a column named TYPE in `where type in
(...)`, `cast(x as date)`, `order by a desc`, a quoted name (`"SHARE"`). **Fix:** a prefixed name (`p_`, `l_`) or
another word. In a generator, fix the source file it reads and regenerate.


## E22: UNISTR() next to plain text in a CASE / NVL / COALESCE / DECODE

**Why it fails.** `UNISTR()` returns national-character text (NVARCHAR2). When one branch of a CASE, or one argument
of NVL / NVL2 / COALESCE / DECODE / GREATEST / LEAST, is NVARCHAR2 and another is ordinary text (a literal like
`'Pending'`, a VARCHAR2 column), the database cannot pick one character set: ORA-12704 character set mismatch. A
view with it is not created; in PL/SQL it fails at compile time.

```sql
case when x is null then 'Pending' else unistr('\200B') || to_char(x) end            -- wrong: ORA-12704
case when x is null then 'Pending' else to_char(unistr('\200B')) || to_char(x) end   -- right
```

**Read:** each `unistr(` not wrapped in TO_CHAR / TO_CLOB / CAST, with an open CASE before it in the same statement,
or inside the brackets of NVL / NVL2 / COALESCE / DECODE / GREATEST / LEAST. Views are read too (since this rule).
**Not flagged:** `to_char(unistr(...))`, `unistr(...)` concatenated outside any CASE or function (`'a' ||
unistr('\00e9')` is fine). **Fix:** `to_char(unistr(...))`: ordinary text in the database character set (with
AL32UTF8 every character survives).


## E23: a declaration after a procedure or function body

**Why it fails.** In a declaration section (a package body, a DECLARE block, a procedure's own section) every
variable, constant, type and exception comes before the first procedure or function **body**. After one, only
cursors, pragmas and more subprograms may follow. Otherwise the unit does not compile: PLS-00103 "Encountered the
symbol C_X when expecting one of the following: begin end function pragma procedure". A package body that fails
this way breaks everything that calls it (ORA-04063 / "Error during rendering of region").

```sql
create or replace package body p as
    function a return number is begin return 1; end a;
    c_x constant number := 1;          -- wrong: after a function body (PLS-00103)
    procedure b is begin null; end b;
end p;
-- right: c_x above function a
```

**Read:** BEGIN / CASE ... END pairs are walked; once a subprogram body closes at the section's level, each later
statement there must start with PROCEDURE, FUNCTION, CURSOR, PRAGMA, BEGIN or END, until the next subprogram body
begins its own section. **Not flagged:** forward declarations, cursors and pragmas after a body; declarations inside
a later subprogram; compound triggers (their timing sections are skipped); page code where a DECLARE block is followed by statements; page code that starts with a statement
(it is the inside of a block, so a nested `declare ... end;` after another one is fine). **Fix:** move the declaration above the
first procedure / function of that section.


## E24: a number or date joined straight after a CLOB

**Why it fails.** When a `||` chain starts with a CLOB (a list built row by row) and a NUMBER or DATE is joined at
its top level after it, Oracle converts and joins as VARCHAR2. That works while the list is short, then fails with
ORA-06502 "numeric or value error" once the list passes 32,767 characters. Tests with a few rows pass, so the error
shows only when the data grows. Text, `to_char(...)`, and a number inside a CASE or brackets are fine (tested on 19c).

```sql
-- wrong: c.id is a NUMBER, joined straight after the CLOB l_rows
l_rows := l_rows || '<button data-id="' || c.id || '">Email</button>';
-- right
l_rows := l_rows || '<button data-id="' || to_char(c.id) || '">Email</button>';
```

**Read:** the CLOB variables and parameters the file declares, and its NUMBER / PLS_INTEGER / INTEGER / DATE /
TIMESTAMP ones; then each assignment or RETURN whose top-level `||` operands (brackets and CASE ... END count as one)
include one of those CLOBs, followed by a declared number or date, a record field named `id`, `*_id` or `*_count`, a
number literal, or SYSDATE / SYSTIMESTAMP. A record field is a guess from its name, so the message says "a number or
date?". **Fix:** `to_char(x)` (with a format mask for a date).


## E25: MAX / MIN of a BLOB or CLOB selected into a LOB variable

**Why it fails.** Aggregate functions (MAX, MIN) do not take LOBs. The PL/SQL still compiles when it sits in an APEX
region or process (APEX compiles it only when the page runs), so the page opens with "Error during rendering of
region" and the debug log shows ORA-00932 "inconsistent datatypes: expected - got BLOB". `select max(x) into ...` is a
common way to avoid no_data_found, which is why it is easy to write for a LOB too.

```sql
-- wrong: logo is a BLOB
select max(logo) into l_logo from bz_companies where id = bz_tenant.company_id;
-- right: the row itself, with no row meaning "no logo"
begin
    select logo into l_logo from bz_companies where id = bz_tenant.company_id;
exception
    when no_data_found then
        l_logo := null;
end;
```

**Read:** the BLOB / CLOB / NCLOB variables the file declares; then each SELECT ... INTO whose select items are
matched to the INTO targets by position: an item starting with MAX( or MIN( that goes into one of those variables.
**Fix:** select the column itself (one row) and catch no_data_found.


## E26: APEX_ZIP.GET_FILES into a variable of the wrong type

**Why it fails.** `apex_zip.get_files` returns `apex_zip.t_files`, APEX_ZIP's own collection type. A variable
declared as another string collection (APEX_T_VARCHAR2 is the natural guess) does not compile: PLS-00382 "expression
is of wrong type".

```sql
-- wrong
l_files apex_t_varchar2;
l_files := apex_zip.get_files(p_zipped_blob => l_zip);
-- right
l_files apex_zip.t_files;
l_files := apex_zip.get_files(p_zipped_blob => l_zip);
```

**Read:** each `x := apex_zip.get_files(` and the type the file declares x with. **Fix:** declare it `apex_zip.t_files`.


## E27: one name created as two kinds of object in a script

**Why it fails.** Tables, views, sequences, synonyms, packages, procedures, functions, types and materialized views
share one namespace per schema: a name can be only one of them. A script that creates table `BZ_RECURRING` and then
package `BZ_RECURRING` stops at the package with ORA-00955 "name is already used by an existing object". (Indexes,
triggers and constraints have namespaces of their own; a package and its body are one object.)

```sql
-- wrong
create table bz_recurring (...);
create or replace package bz_recurring as ...
-- right
create table bz_recurring (...);
create or replace package bz_recur as ...
```

**Read:** every CREATE of those kinds in the file, inside strings too (a table made by EXECUTE IMMEDIATE), comments
left out; flagged at the second CREATE. **Not flagged:** the same kind twice (CREATE OR REPLACE again), a package and
its body. **Fix:** give one of them another name; a package is usually named for what it does (BZ_RECUR), the table
for what it holds.


## E28: an aggregate next to a scalar subquery, no GROUP BY

**Why it fails.** Without GROUP BY, a select list that has an aggregate (MAX, COUNT, SUM ...) makes the query one
group, and every other item must then be an aggregate or a constant. A scalar subquery `(select ...)` is neither, so
Oracle refuses the statement with ORA-00937 "not a single-group group function", whether the two are separate columns
or joined with `||`. In PL/SQL it compiles (the SQL is checked when it runs), so it fails at run time, every time; an
exception handler can hide it completely.

```sql
-- wrong
select to_char(max(l.updated), 'YYYYMMDDHH24MISS') || '.' || count(l.id) || '.'
       || (select count(p.id) from passenger p where p.trip_id = l_trip)
  into l_parts
  from location l
 where l.trip_id = l_trip;
-- right: two queries, joined after
select to_char(max(l.updated), 'YYYYMMDDHH24MISS') || '.' || count(l.id)
  into l_parts
  from location l
 where l.trip_id = l_trip;
select count(p.id) into l_pax from passenger p where p.trip_id = l_trip;
l_parts := l_parts || '.' || l_pax;
```

**Read:** each query level's select list (to its FROM) at its own bracket depth: an aggregate call there and a
`(select` there, and no GROUP BY at that level. **Not flagged:** an aggregate inside the subquery (`(select count(*)
...)`), a subquery inside the aggregate (`max((select ...))`), an analytic `count(*) over (...)`, `IN` / `EXISTS`
subqueries, a query with GROUP BY. **Fix:** two SELECTs, or the aggregate in an inline view
(`select x.n, (select ...) from (select count(*) n from t) x`), or the GROUP BY that is meant.


## E29: a function that reads table T, called inside DML on T

**Why it fails.** A PL/SQL function called from an UPDATE / DELETE / INSERT / MERGE may not query the table that
statement is changing: Oracle stops it with ORA-04091 "table is mutating, trigger/function may not see it". It
compiles; it fails at run time, every time that statement runs.

```sql
-- wrong: default_template selects from REGISTRATION
update registration
   set licence_template = case when p_code = default_template(p_id) then null else p_code end
 where id = p_id;
-- right: work it out first, use the variable
l_default := default_template(p_id);
update registration
   set licence_template = case when p_code = l_default then null else p_code end
 where id = p_id;
```

**Read:** the functions defined in the same file and the tables each one reads (FROM / JOIN), including through the
other functions of the file it calls; then each UPDATE / DELETE / INSERT / MERGE up to its `;`: a call to one of those
functions that reads the statement's table is flagged. **Not flagged:** built-in functions, a function reading other
tables, a function from another file (its tables are not known here). **Fix:** call the function before the
statement and use a variable.


## E30: DBMS_LOB.SUBSTR of a whole LOB

**Why it fails.** `DBMS_LOB.SUBSTR` returns a VARCHAR2 (CLOB) or RAW (BLOB), at most 32,767 in PL/SQL. Asked for the
whole LOB, or for more than 32,767, it fails with ORA-06502 as soon as the LOB is longer. It compiles and works on
short test data.

```sql
-- wrong: the base64 of a Word file is hundreds of thousands of characters
l_docx := apex_web_service.clobbase642blob(dbms_lob.substr(l_tpl, dbms_lob.getlength(l_tpl), l_comma + 1));
-- right: SUBSTR of a CLOB gives a CLOB
l_docx := apex_web_service.clobbase642blob(substr(l_tpl, l_comma + 1));
```

**Read:** `DBMS_LOB.SUBSTR(x, DBMS_LOB.GETLENGTH(...) | LENGTH(...) | a number over 32767, ...)`. **Not flagged:** a
small literal amount. **Fix:** `SUBSTR(lob, start)` (CLOB in, CLOB out), or `DBMS_LOB.COPY` / `APPEND` into a
temporary LOB.


## E31: a comment line that lost its --

**Why it fails.** The line is read as code: PLS-00103, and the package body (and every page that calls it) is invalid.

```sql
-- wrong: the second line has no --
    -- Y when the address had a failed sign-in.
    Else N. Called by RENDER and VERIFY.
    -- The logs are read with dynamic SQL.
```

**Read:** a line directly between two `--` lines that reads as a sentence (a full stop, a space, a capital) and holds none
of `;`, `:=`, `(`, `)`, `=`, a quote. **Not flagged:** code lines, PROMPT / REM, a lost `--` on the last comment line.
**Fix:** put the `--` back; when a generator rewords a comment, end the new text with the next line's `--`. For a new or
changed package, also let Oracle parse the body as an anonymous block (`declare <body's units> begin null; end;`)
through a read-only login: nothing is created and syntax errors show.


## W30: a request header cut with SUBSTR

A header such as `HTTP_USER_AGENT` is whatever the visitor sends. `SUBSTR(x, 1, 400)` keeps 400 characters, up to 1,600
bytes, while a `VARCHAR2(400)` usually holds 400 bytes: ORA-06502. In a log writer that swallows errors the row is just
missing. **Fix:** `SUBSTRB`. **Not flagged:** REMOTE_ADDR and other values the server sets.


## W11: LIKE without a wildcard (G-3195)

`a like 'abc'` is `a = 'abc'`: usually a lost `%`. **Not flagged:** a literal followed by `||` (`'x' || :P1_X ||
'%'`), a variable or item as the pattern. If an exact match is meant, use `=`.

## W12: a variable assigned to itself (G-2145)

`l_total := l_total;` does nothing: usually a typo for another name (`l_total := l_subtotal;`).

## W13: GOTO (G-4310)

Use a loop with EXIT / CONTINUE, or a procedure.

## W14: NATURAL JOIN (G-3190)

It joins on every column with the same name in both tables, so adding e.g. CREATED_BY to both changes the result.
Use `JOIN ... ON` or `USING (col)`.

## W15: FOR i IN t.FIRST .. t.LAST (G-4350)

On an empty collection FIRST and LAST are NULL, and a FOR loop with a NULL bound raises ORA-06502. For a dense
collection use `1 .. t.count` (an empty one runs zero times); for a sparse one, a WHILE loop with `t.next(i)`.

## W16: SQL%ROWCOUNT read after another call (G-4140)

SQL% attributes describe the last SQL statement run in the session. A call between the DML and the read (a logger, a
helper) may run SQL of its own, and COMMIT resets them, so `if sql%rowcount = 0` reads the wrong statement.
**Fix.** `l_n := sql%rowcount;` straight after the DML. **Not flagged:** a read right after the DML, after an
assignment, after `end if` / `end loop`, or after another read.

## W17: RETURN NULL in a BOOLEAN function (G-7450)

Callers write `if f(x) then` / `if not f(x) then`; NULL is neither true nor false, so both skip. Return TRUE or FALSE.

## W18: the same condition twice in one IF / ELSIF chain (G-4250)

The second branch can never run: a copied branch whose condition was not changed. Compared on the original code, so
`a = 'A'` and `a = 'B'` differ. Nested IFs are separate chains.

## W19: declared and never used (G-1030)

A variable, constant or exception in a declare section whose name appears nowhere else in the code: dead code from a
copy, or a typo in the name that is used. Remove it. (A name that appears only in a comment, e.g. commented-out code,
counts as unused.)

## W20-W26: from SQLcl CODESCAN (15 Dec 2026)

SQLcl 26.3 has a CODESCAN command (Trivadis guidelines, Oracle's PSR performance rules, APEX- security rules for
APEXlang). Run on our code it gave mostly style findings; these seven were the ones worth a warning that this lint
did not have. Each was run on every app folder first and narrowed until its hits were real.

## W20: COUNT(*) only to test that a row exists (G-8110)

`select count(*) into l_n from t where ...; if l_n > 0 then` counts every matching row when one is enough.
**Fix.** `select count(*) into l_n from t where ... and rownum = 1;` or a `select 1 ... where exists (...)` query.
**Not flagged.** The count used for anything else (shown, compared with 10, passed on); data-dictionary checks
(`from user_tables`, `all_`, `dba_`, `v$`) in install scripts, which read a row or two; a count that already stops
at the first row (`rownum = 1`, `rownum <= 1`, `fetch first 1 row`: the fix itself, which the first version still
flagged; 15 Dec 2026).

## W21: SELECT * from a table or view (G-3145)

A cursor or loop on `select * from t` changes when a column is added (more data fetched, a record of other columns
no longer matches). **Fix.** Name the columns the code uses.
**Not flagged.** `select * into l_rec` (a %ROWTYPE record follows the table by itself), `exists (select * ...)`,
`from (subquery)`, `from table(...)` / JSON_TABLE / XMLTABLE, `from dual`.

## W22: a cursor opened and never closed (G-4130)

`open c; fetch c into r;` with no `close c` keeps the cursor open until the session ends: ORA-01000 maximum open
cursors on a busy APEX pool. **Fix.** CLOSE it after the loop and in the exception handler, or use a cursor FOR loop.
**Not flagged.** A REF CURSOR handed back: an OUT parameter, a `return rc;`, or passed on by name (`p_rc => rc`).

## W23: an OUT parameter never set (G-7330)

`procedure p(a in number, b out number)` whose body never mentions `b`: the caller always gets NULL (often a renamed
variable). **Fix.** Assign it on every path, or make it IN. **Not flagged.** IN OUT parameters, specs without a body.

## W24: SQLERRM logged without the backtrace (G-5080)

An exception handler that logs SQLERRM / FORMAT_ERROR_STACK (an INSERT, a `*log*` call, APEX_DEBUG) without
`dbms_utility.format_error_backtrace`: the log says what failed, not on which line.
**Fix.** `log_error(sqlerrm || chr(10) || dbms_utility.format_error_backtrace);`
**Not flagged.** SQLERRM outside a handler, or a handler that only re-raises (`raise_application_error(-20001, sqlerrm)`).

## W25: SELECT SYSDATE / seq.NEXTVAL INTO x FROM DUAL (G-7810)

A round trip to the SQL engine for what PL/SQL assigns directly. **Fix.** `l_d := sysdate; l_id := my_seq.nextval;`

## W26: a function on a column in a WHERE (PSR-105)

`where trunc(created) = trunc(sysdate)` or `where upper(email) = upper(:P1_EMAIL)`: no index on the column can be
used, so every row is read. Harmless on a small table; on a big one it is the slow query.
**Fix.** Dates: `created >= trunc(:d) and created < trunc(:d) + 1`. Text: store the column in one case, or add a
function-based index on `upper(email)`. Silence a meant one with `-- lint-ok W26: small table`.
**Not flagged.** NVL, and UPPER / LOWER not matched to an input (two columns, a constant): the first version flagged
those too and gave ~700 hits on Y/N flags and small lookup tables.

## W27: a trigger created enabled, checked only afterwards

A script creates a trigger, then looks in USER_ERRORS and stops when it did not compile. By then the invalid trigger is
on the table and enabled: every insert, update or delete there fails with ORA-04098 until someone fixes it, in every app.
**Fix.** Create it with `disable` (after FOR EACH ROW, before WHEN / DECLARE / BEGIN), check USER_ERRORS, then
`execute immediate 'alter trigger t_aiu enable'`. A package that the trigger calls has the same risk: when its script
finds compile errors, it switches the trigger off before it stops.
**Not flagged.** A script that does not check USER_ERRORS, and a trigger on a table created in the same script.

## W29: a re-run can leave working triggers switched off

`create or replace trigger ... disable` (the fix for W27) also switches off a trigger that was already working. When the
script is run again and stops with an error before its ENABLE step, the triggers stay off and nobody notices: what they
checked is no longer checked.
**Fix.** After the triggers, first enable every one that compiled (USER_OBJECTS status VALID), and only then check
USER_ERRORS and raise. Check a package they call before the first trigger is made. Say in the header that a re-run that
stops must be run again until it finishes (a lock error half-way cannot be caught).
**Not flagged.** A script that does not say it can be run again, and a RAISE inside the trigger itself. Silence a meant
one with `-- lint-ok W29: why`.

---

## Review lessons (not checkable one file at a time)

Mistakes a reviewer caught that span two files (a table script and the code writing to it), so the lint cannot see
both. Check them by hand when adding a column.

- **A new text column sized in bytes, checked in characters** (17 Dec 2026, caught in review).
  `alter table registration add (certificate_qual varchar2(200))` takes the database's
  default, bytes; the package checked `length(x) > 200`, characters. A 200-character text with an accent or a curly
  apostrophe passed the check and then failed with a raw ORA-12899 instead of the friendly message. Fix: declare text
  columns that take typed input as `varchar2(N char)`, or check `lengthb(x) > N`. Also declare the local variable
  that receives the input larger than the column (`varchar2(32767)`), assigned in the body, so a long value reaches
  the check instead of failing with ORA-06502 in the declaration.

- **A web-service read that does not raise** (17 Dec 2026, caught in review). An S3 helper's `get_object_blob`
  returns S3's error XML as the blob on 403 / 404 instead of raising, so a download served an XML file as a `.zip`
  and a PDF step failed with a misleading "Not a PDF". Fix: after every web-service read check
  `apex_web_service.g_status_code = 200` and raise your own message, as for writes.
- **High bytes written through a character-set conversion** (17 Dec 2026). `chr(226)` and other bytes over 127,
  joined into text that is then turned into RAW from AL32UTF8, are not valid UTF-8 and come out as `?`. Fix: write
  fixed bytes with `hextoraw('...')`.
- **A job chain's status change not guarded** (17 Dec 2026). A background step read the status, worked, then
  `update ... set status = 'JOINING' where id = :id`: a Cancel made in between was overwritten and the cancelled run
  finished. Fix: every status change names the status it expects (`and status = 'RUNNING'`), and when
  `sql%rowcount = 0` the step stops. Also: a new run must wait while the cancelled run's last job is still in
  `user_scheduler_jobs`, if the work must be one at a time.
- **HTML built in PL/SQL with a value left unescaped because it was "already checked"** (17 Dec 2026, security
  review). A year validated as 4 digits on the way in was concatenated raw into HTML; a row written another way
  would be stored XSS. Fix: `apex_escape.html` on every value concatenated into HTML, and a check constraint for the
  format.
- **A public procedure that opens an APEX session from its own arguments** (17 Dec 2026, security review). A
  scheduler job's procedure took `p_app_id` and `p_username` and passed them to `apex_session.create_session`: any
  caller could open a session as anyone. Fix: read the user from the stored row (who started it), use a constant app
  id, and check their rights again in the new session.
- **An AJAX error answer that returns any SQLERRM, or broken JSON** (17 Dec 2026). Errors from other packages (S3, the
  scheduler) reached the browser as raw text; and a callback that had already started writing JSON then wrote a
  second object on error. Fix: your own error range without its code, a fixed sentence for anything else (the full
  text to `apex_debug`); build a long answer with `apex_json.initialize_clob_output` and print it only on success.

**A compile-error check that is never reached (19 Dec 2026, a fix run over 18 schemas).** `execute immediate` of a
`create or replace` package, procedure, function, trigger or view raises ORA-24344 when the unit compiles with errors, so
a check of USER_ERRORS / DBA_ERRORS after it (and the "put the old version back" step) is skipped. Wrap the call in its own block and let only
that error through: `exception when others then if sqlcode != -24344 then raise; end if;`, then check the errors view.

## Template for a new rule

```
## E<n>: <the mistake in a few words>

**Why it fails.** <what Oracle does, with the error code, and where it shows: compile, page open, button press>

<wrong / right examples>

**Fix.** <hand-written code>
**Generator.** <how the generator avoids it, if it can>
**Not flagged.** <look-alikes that are correct>
**Origin.** <date: project, page or object, and what was seen>
```

## W28: an FM number mask that leaves the decimal point

- **Why:** `FM` drops the zeros after the point that the mask writes as 9, but not the point: `to_char(14, 'fm990.99')` is `14.`.
- **Fix:** `rtrim(to_char(n, 'fm990.99'), '.')`, or a mask ending in `0.00` where the decimals should always show (money).
  Silence a meant one with `-- lint-ok W28: why`.

## W31: DBMS_LOB.WRITEAPPEND with LENGTH

- **Why:** `LENGTH` counts an emoji (any character above U+FFFF) as 1; a CLOB counts it as 2, so `WRITEAPPEND(c, length(x), x)` writes too little.
- **Fix:** `dbms_lob.append(c, to_clob(x))`, or `length2(x)`. Positions mixed with `DBMS_LOB.INSTR` / `SUBSTR` need `INSTR2` / `SUBSTR2` too.
- **Not flagged:** `LENGTH2`, and a BLOB with `UTL_RAW.LENGTH`.

## W32: USER_ERRORS counted with its warnings

- **Why:** with PL/SQL warnings on (`PLSQL_WARNINGS`, a setting of the session or of SQL Developer), `USER_ERRORS` also lists warnings
  (`PLW-...`). A script that counts its rows and raises then stops on valid code, and a trigger it made `DISABLE`d stays off.
- **Fix:** `select count(*) into l_n from user_errors where name = '...' and attribute = 'ERROR'`, the same in the loop that prints them.
- **Not flagged:** a script that only shows the rows. Silence a meant one with `-- lint-ok W32: why`.

## E32: a JSON object's method inside SQL

- **Fix:** `l_clob := l_values.to_clob;` first, then use `l_clob` in the SQL. The same for `get_string` in a WHERE.
- **Lesson for tests:** a test of a "receive" unit needs at least one entry that is accepted, not only the refusals.

## E33: a method on a function without brackets

- **Fix:** `my_app.definition().has('forms')`; when it is used more than once, keep the object in a variable.

## E34: a PL/SQL BOOLEAN inside SQL

- **Fix:** work it out in PL/SQL first (`l_hours := case when l_later then e.budget_hours end;`) and use the variable in the SQL.
- **Lesson for tests:** the read-only test run had replaced every INSERT with a printout, so exactly this statement was never looked at. Have every
  statement that writes at least PARSED (`dbms_sql.parse` of an INSERT / UPDATE / DELETE / MERGE runs nothing; never do it with DDL, which it does run).
- **Not flagged:** the variable in PL/SQL itself, and a column with the same name.

## E35: a CASE in SQL of a number and a page item

- **Why:** a page item is text, `NVL` gives the type of its first argument, and SQL wants one type for all branches of a CASE.
- **Fix:** `to_number(:P37_AMOUNT)`.
- **Not flagged:** the same CASE in PL/SQL (it converts), `TO_NUMBER(:ITEM)`, `:new.` / `:old.` columns, branches that are all text.

## E3, wider since 28 Dec 2026

- The specification may be in another file of the same folder (one file with all specs, a file per body), and a private function without
  parameters is also seen right of a comparison (`and created_by = me`), not only in VALUES and SET.

## W34: ALTER ... COMPILE that stops the script

- **Fix:** run it in a small procedure that handles -24344, then read USER_ERRORS.

## W35: INSTR of an empty value as the test that refuses

- **Why:** `INSTR(NULL, ...)` is NULL, and `NULL = 0` is not true, so the IF is skipped. No error, no log entry.
- **Fix:** `if nvl(instr(allowed_actions(...), ':APPROVE:'), 0) = 0 then`. The other way round (`> 0` to allow) is safe.
- **Lesson for tests:** the page hid the buttons and the function that lists the actions was right, so every test passed. Test the action itself
  with somebody who has no right at all.
- **Not flagged:** `> 0`, NVL / COALESCE around or inside, a first argument joined to a text with `||`, a plain variable, SQL statements.

## W36: ATTRIBUTE_nn from an APEX view

- **Why nobody notices:** the columns are still there, so the code stays VALID and the upgrade reports nothing.
- **Fix:** the values are in the CLOB column `ATTRIBUTES`: `json_value(attributes, '$.plsql_function_body')`. Read it in **one** view of your own;
  everything else reads that view, so the next change of APEX is repaired in one place.
- **Not flagged:** a statement that also reads `ATTRIBUTES`; `p_item.attribute_01` and the like in plug-in code, which still works.
- **Refuse when unsure:** code that decides who may do something must refuse when the rule comes back empty or the query fails, not fall back on a
  usual role name.

## W37: an APEX release written into stored code

- **Fix:** `select api_compatibility, version_no from apex_release`. The form of the component can change too (26.1: `p_attributes` with JSON in
  place of `p_attribute_01`), so test it once after every upgrade.
- **Not flagged:** page files and install scripts, which are made for one release.

## W38: a table lock that waits, handled for the wrong error

- **Why:** ORA-30006 is raised by `select ... for update wait n`. `lock table ... wait n` raises ORA-00054 when the wait runs out.
- **Fix:** `pragma exception_init(e_busy, -54)`, or handle both when the unit also locks rows.

## W39: a greedy class in front of an optional group

- **Why:** `[^0-9]*` takes everything up to the next digit, " and " included. The group is optional, so nothing makes the pattern step back.
- **Fix:** leave the group's first character out of the class: `[^0-9 ]*( and ([0-9]+))?`. Test the pattern on a text that has the second value.

## W40: a job at a fixed hour, without a start date

- **Why:** with no `start_date`, the Scheduler reads `BYHOUR` in the time zone of the session that creates the job. "03:30 UTC" in the
  comment becomes 03:30 local time when it is installed from a PC with another zone.
- **Fix:** `start_date => systimestamp at time zone 'Etc/UTC'` (or the zone that is meant). Silence with `-- lint-ok W40: why`.

## W41: USER_ERRORS in a script that sets the schema

- **Why:** CURRENT_SCHEMA only changes where names are looked up and made. `USER_ERRORS` and `USER_OBJECTS` stay those of the login, so the
  check finds nothing and a package that does not compile passes as installed.
- **Fix:** `from all_errors where owner = '<SCHEMA>' and name = ... and attribute = 'ERROR'`: right for both logins. Silence with `-- lint-ok W41: why`.

## W42: CURRENT_SCHEMA not set back

- **Why:** `alter session set current_schema` stays until the connection ends. The next script with unqualified names makes or reads its objects in
  that schema, without an error.
- **Fix:** last lines of the script: `begin execute immediate 'alter session set current_schema = ' || dbms_assert.enquote_name(user, false); end;` and `/`.
  Silence with `-- lint-ok W42: why`.

## W43: an APEX session opened without a clean start

- **Why:** a page import earlier in the same connection leaves APEX open without a session. Every right is then refused, and a test gives false
  answers.
- **Fix:** first line: `exec dbms_session.modify_package_state(dbms_session.reinitialize)`. Silence with `-- lint-ok W43: why`.

## W44: rights remembered from the user before

- **Why:** APEX keeps the result of an authorization scheme in the connection, also when the script opens a new session for somebody else.
- **Fix:** `apex_authorization.reset_cache` right after every `create_session`. Silence with `-- lint-ok W44: why`.

## W45: only half of the live package is compared

- **Why:** a change made live in the header only (a constant, a default) is overwritten without a word.
- **Fix:** compare `type = 'PACKAGE'` and `type = 'PACKAGE BODY'`, and let the order of the lines count. Silence with `-- lint-ok W45: why`.

## W46: dropped because it says INVALID

- **Why:** Oracle marks an object INVALID when something it uses has changed, and compiles it again only at its next use. Without an error in
  `DBA_ERRORS` it may be fine.
- **Fix:** `alter ... compile` first (catch ORA-24344), then read the status; drop only what is still INVALID and used by nothing. Silence with `-- lint-ok W46: why`.

## W47: "no page calls it" from a login that sees no page

- **Why:** the APEX views show only the workspaces the login may see. Without that right every count is 0, and the check passes.
- **Fix:** first count the app in `APEX_APPLICATIONS`; go on only when it is there. Silence with `-- lint-ok W47: why`.

## Lessons for scripts that patch live code (reviews of 29 Dec 2026, no rule possible)

- **"Already done" needs two proofs:** the new text is there AND the unit is VALID. A run cut short leaves the right text in a broken package, and a
  second run then calls it done.
- **A test of a repair looks at the unit, not only at its helper:** a new view was right even in schemas where the package had got its old code back.
  Name the expected things as fixed values: a loop over what a query finds passes when it finds nothing.
- **`dbms_scheduler.run_job(..., use_current_session => true)`** can run as the caller: name the package with its schema in the job's action.
- **A key or password in a WHERE bind** stays readable in `V$SQL_BIND_CAPTURE` for a while: copy it with one `MERGE ... USING (SELECT ...)`.
- **A comment line that ends in `;`** inside CREATE VIEW ends the statement in SQL*Plus.
- **The lint itself had a hole until this day:** a file that named `wwv_flow_imp` anywhere was read as an APEX export only, so packages that call the
  import never got the ordinary checks. "Clean" says only what was looked at: when a new kind of file turns up, plant a mistake in it first.

## W33: a short text variable that grows in a loop

- **Why:** `l_list := l_list || ...` in a loop over rows has no limit; the variable has one. `ORA-06502: character string buffer too small`.
- **Fix:** name the first few and count the rest ("... and 35 more"), which also reads better; or a CLOB when all of it is needed.
- **Not flagged:** `varchar2(32767)`, a loop over fixed numbers (`for i in 1..10`), an `if length(x) < ...` before adding, `substr(x || ..., 1, n)`.
  Silence a meant one with `-- lint-ok W33: why`.
