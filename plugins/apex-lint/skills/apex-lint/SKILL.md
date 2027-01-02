---
name: apex-lint
description: A static check for Oracle SQL / PL/SQL and APEX code (plsql_lint.py) and the catalogue of mistakes it catches (E1 NVL2/DECODE in PL/SQL, E2 END label, E3 private function in SQL, E4 text in double quotes, E5 subquery in a PL/SQL expression, E6 APEX_MAIL.SEND text and CLOB bodies, E7 comparison with NULL, E8 COMMIT in a trigger, E9 RAISE_APPLICATION_ERROR number, E10 a column compared with itself, E11 quotes in an XMLTABLE PATH, E15 ROWNUM with ORDER BY, E16 comparison with '', E17 GROUP BY a number, E18 own exception named like a predefined one, E19 autonomous transaction without COMMIT, E20 EXIT WHEN %NOTFOUND after BULK COLLECT LIMIT, E21 reserved word as a name, E22 UNISTR in a CASE/NVL (ORA-12704), E28 aggregate next to a scalar subquery (ORA-00937), W1 WHEN OTHERS THEN NULL, W2 TO_DATE without a mask, W3 INSERT without columns, W4 VARCHAR, W5 code after RETURN, W6 UPDATE/DELETE without WHERE, W7 COMMIT in a loop, W8 SELECT INTO in a loop, W9 NOT IN subquery, W10 dynamic SQL built from input, W11 LIKE without wildcard, W12 self-assignment, W13 GOTO, W14 NATURAL JOIN, W15 FIRST..LAST loop, W16 SQL%ROWCOUNT read late, W17 RETURN NULL in a BOOLEAN function, W18 repeated IF condition, W19 unused variable, W20 COUNT(*) for existence, W21 SELECT *, W22 cursor never closed, W23 OUT parameter never set, W24 SQLERRM logged without backtrace, W25 SELECT SYSDATE FROM DUAL, W26 function on an indexed column). Use before handing over or committing any .sql / PL/SQL script, APEX page or component file, or generator output; when an APEX page fails with "Error processing condition" or "Error during rendering of region", or code fails with PLS- / ORA- compile errors; and whenever a new kind of SQL / PL/SQL mistake turns up, to add it as a rule.
---

# apex-lint: catch the PL/SQL mistakes before they reach a page

APEX page code (region PL/SQL, processes, conditions, validations) only compiles when the page runs, and a database
login used for review often cannot compile at all. So a mistake in page code is first seen by the user, as "Error
processing condition" or "Error during rendering of region". This skill is the gate in between: a static check,
`plsql_lint.py`, plus the list of every mistake it knows (`rules.md`).

Files in this skill's folder (the base directory shown when the skill loads):

| File | What it is |
|---|---|
| `SKILL.md` | how to use the lint and how to grow it |
| `rules.md` | every rule: the mistake, why Oracle refuses it, wrong and right examples, the fix |
| `plsql_lint.py` | the check (Python 3.8+, no packages) |
| `plsql_lint_test.py` | its test cases: `python -I plsql_lint_test.py` |

## 1. Run it on everything you generate

```
python -I <this skill's folder>/plsql_lint.py <files or folders>
```

- Run it on the files you wrote or generated: object scripts, packages, triggers, views, install scripts, APEX page
  and component export files. A folder is read recursively. Install scripts are followed into the files they
  `@`-call (add `--no-follow` to stop that).
- Output: one line per finding, `RULE  file:line  message` (for APEX files the component instead of the line, e.g.
  `page_00071 create_page_button "COMPLETE"`), then `N file(s) checked: clean` or the counts. Exit 1 on an E finding.
- **Fix every E finding before handing over or committing.** W findings are reported; fix them in code you write.
- A good place for it is a git pre-commit hook on staged `.sql` files:
  ```sh
  files=$(git diff --cached --name-only --diff-filter=ACM -- '*.sql')
  [ -z "$files" ] || echo "$files" | tr '\n' '\0' | xargs -0 python -I path/to/plsql_lint.py --no-follow
  ```
- To check what is installed in an app, lint the newest version of each page file (older versions may hold mistakes
  fixed later).
- Fix generated code in its **generator**, then regenerate; never hand-edit generated output.

## 2. What it reads

- **Object scripts** (`*.sql` without `wwv_flow_imp`): every `CREATE ... PACKAGE BODY / PROCEDURE / FUNCTION /
  TRIGGER` and anonymous block, each up to its `/` line. E3 needs the package spec in the same file.
- **APEX export / import files** (`wwv_flow_imp...` calls): process code, PL/SQL dynamic-content region code,
  authorization schemes, and every condition, read by its **type**: `EXISTS` / `NOT_EXISTS` as a SQL query,
  `SQL_EXPRESSION` (or `EXPRESSION` with language SQL) as a SQL expression, `EXPRESSION` in PL/SQL /
  `PLSQL_EXPRESSION` as a PL/SQL expression, `FUNCTION_BODY` as a function body. Multi-line values
  (`wwv_flow_string.join(wwv_flow_t_varchar2(...))`) are read to their end.

## 3. What it cannot tell you

- A clean lint is not proof the code runs: it checks known mistakes only, not names, privileges, data or logic. After
  an install, open the changed pages and check the APEX activity log:
  `select view_date, page_id, error_message from apex_workspace_activity_log where application_id = :app and
  error_message is not null order by view_date desc`.
- Strings and comments are blanked before checking, so code built inside a string (dynamic SQL) is not checked.
- It is regex-based, not a parser. When it is wrong (a false finding or a miss), that is a lint bug: fix the lint and
  add the case to the tests (section 4).

## 4. When a new kind of mistake turns up: add a rule

1. **Find the cause** and fix the code (in the generator, if generated).
2. **Add the rule** to `plsql_lint.py`: the next free number (E for mistakes that fail at compile or run time, or are
   never what was meant; W for bad practice), the check inside `check_plsql` (or the reader, for a file-format
   problem), its line in the docstring.
3. **Add test cases** to `plsql_lint_test.py`: at least one that must be caught and the look-alikes that must not.
   Run `python -I plsql_lint_test.py` until every case is right.
4. **Check for false findings** on all your projects' code. A finding there is either a real bug or a lint bug (fix
   the lint, add the case).
5. **Add the rule to `rules.md`** (template at its end).

## 5. Rules at a glance (details, examples and fixes in `rules.md`)

| Rule | The mistake | Fails with |
|---|---|---|
| E0 | an install script calls a file that does not exist | SP2-0310 |
| E1 | `NVL2` / `DECODE` / `STANDARD_HASH` in PL/SQL outside a SQL statement | PLS-00201 / PLS-00204 |
| E2 | `END name;` where the name is not the unit's or a label's | PLS-00113 |
| E3 | a package-private function called inside a SQL statement of the body | PLS-00231 |
| E4 | text in double quotes in PL/SQL (`"Today's visits"`) | PLS-00201 (a name, not text) |
| E5 | a subquery inside a PL/SQL expression (an APEX condition `(select ...) = 'X'`) | PLS-00405 |
| E6 | `APEX_MAIL.SEND` with one body as text and the other a CLOB | PLS-00307 |
| E7 | `x = null` / `!=` / `<>` null | never true, no error |
| E8 | COMMIT / ROLLBACK in a trigger | ORA-04092 when it fires |
| E9 | RAISE_APPLICATION_ERROR outside -20000..-20999 | ORA-21000 |
| E10 | a column compared with itself (`where id = id`) | every row matches |
| E11 | doubled single quotes in an XMLTABLE PATH (`path '*[local-name()=''a'']'`) | ORA-00907 |
| E15 | ROWNUM and ORDER BY in the same query (G-3185) | wrong rows, no error |
| E16 | comparison with `''` (`x = ''`): `''` is NULL (G-2330) | never true, no error |
| E17 | GROUP BY with a number (`group by 1`) (G-3182) | ORA-00979 or one group |
| E18 | own exception named like a predefined one (`no_data_found exception;`) (G-5030) | handlers miss the real error |
| E19 | autonomous transaction that changes data without COMMIT / ROLLBACK | ORA-06519 |
| E20 | `EXIT WHEN c%NOTFOUND` right after `FETCH ... BULK COLLECT ... LIMIT` (G-4120) | last batch skipped |
| E21 | a PL/SQL reserved word as a name (`function share`, a parameter `start`) | PLS-00103 |
| E22 | `unistr()` unwrapped in a CASE / NVL / COALESCE / DECODE next to plain text | ORA-12704 |
| E28 | an aggregate next to a scalar subquery in one select list, no GROUP BY (`max(a) \|\| (select ...)`) | ORA-00937 every time it runs |
| W1 | `WHEN OTHERS THEN NULL` | hides every error |
| W2 | TO_DATE / TO_TIMESTAMP without a format mask | ORA-01861 on another session |
| W3 | INSERT ... VALUES without a column list | breaks when a column is added |
| W4 | VARCHAR instead of VARCHAR2 | reserved type |
| W5 | a statement right after RETURN / RAISE | never runs |
| W6 | UPDATE / DELETE without WHERE | changes every row |
| W7 | COMMIT inside a loop | slow, half-done work on failure |
| W8 | SELECT ... INTO inside a loop | one query per row |
| W9 | NOT IN (SELECT ...) | no rows when the subquery has a NULL |
| W10 | dynamic SQL built with `\|\|` from input (`:P1_X`, `V()`, `p_` parameter) | SQL injection |
| W11 | LIKE with a literal that has no `%` or `_` (G-3195) | a lost wildcard? |
| W12 | a variable assigned to itself (`x := x;`) (G-2145) | does nothing |
| W13 | GOTO (G-4310) | hard to follow |
| W14 | NATURAL JOIN (G-3190) | result changes when a column is added |
| W15 | `FOR i IN t.FIRST .. t.LAST` (G-4350) | ORA-06502 on an empty collection |
| W16 | `SQL%ROWCOUNT` / `%FOUND` read after a call or COMMIT, not right after the DML (G-4140) | wrong count |
| W17 | `RETURN NULL` in a BOOLEAN function (G-7450) | IF and IF NOT both skip |
| W18 | the same condition twice in one IF / ELSIF chain (G-4250) | second branch never runs |
| W19 | a variable, constant or exception declared and never used (G-1030) | dead code or a typo |
| W20 | `SELECT COUNT(*) INTO n` only to test that a row exists (G-8110) | counts every matching row |
| W21 | `SELECT *` from a table or view in a cursor or loop (G-3145) | result changes when a column is added |
| W22 | an explicit cursor opened and never closed (G-4130) | ORA-01000 maximum open cursors |
| W23 | an OUT parameter never set in the body (G-7330) | the caller always gets NULL |
| W24 | SQLERRM / FORMAT_ERROR_STACK logged without FORMAT_ERROR_BACKTRACE (G-5080) | log has no line number |
| W25 | `SELECT SYSDATE / seq.NEXTVAL INTO x FROM DUAL` (G-7810) | needless SQL round trip |
| W26 | TRUNC / TO_CHAR on a column, or UPPER / LOWER on a column matched to an input, in a WHERE (PSR-105) | no index use, every row read |
| W35 | a guard `if instr(f(x), ...) = 0 then raise` without NVL | for an empty (NULL) list nothing is refused, no error |

Found a mistake the lint should catch? Open an issue or pull request on the repository this skill came from.
