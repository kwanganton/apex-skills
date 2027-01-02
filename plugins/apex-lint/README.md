# apex-lint

A Claude Code plugin with one skill: a static check for **Oracle PL/SQL and APEX** code that catches the mistakes
that otherwise show up only when a page runs ("Error processing condition", "Error during rendering of region") or
when a package fails to compile. It reads plain SQL / PL/SQL scripts and APEX export files (page code, processes,
conditions by their type and language).

The rules are mistakes met on real projects (E1-E6) plus the bug-catching rules of the common PL/SQL rule sets
(E7-E10, W2-W5; ideas from the Trivadis coding guidelines, ZPA and SonarQube), the pllint project (W6-W10) and the
bug-catching Trivadis PL/SQL & SQL Coding Guidelines (E15-E20, W11-W19, named by their G- number; Apache 2.0), and the
rules of SQLcl 26.3's CODESCAN that flag real cases rather than style (W20-W26: G- and PSR- numbers), no
text or code copied. A meant W finding (W6 and up) is silenced for one statement with a comment `-- lint-ok W7: why`. Style rules
are left out: every rule here is a bug or a near-certain one.

## Install

In Claude Code:

```
/plugin marketplace add kwanganton/apex-skills
/plugin install apex-lint@apex-skills
```

Updates: `/plugin marketplace update apex-skills` (or turn on auto-update for the marketplace).

Without the plugin system: copy `skills/apex-lint` (in this folder) to `~/.claude/skills/apex-lint`.

## Use the lint on its own

Python 3.8+, no packages.

```
python -I plsql_lint.py path/to/scripts               # every .sql under it; install scripts followed into @ files
python -I plsql_lint.py --no-follow file1.sql file2.sql
python -I plsql_lint_test.py                          # its tests
```

Exit code 1 when there is an E finding, so it works as a git pre-commit hook.

| Rule | The mistake | Fails with |
|---|---|---|
| E0 | an install script calls a file that does not exist | SP2-0310 |
| E1 | `NVL2` / `DECODE` / `STANDARD_HASH` in PL/SQL outside a SQL statement | PLS-00201 / PLS-00204 |
| E2 | `END name;` where the name is not the unit's or a label's | PLS-00113 |
| E3 | a package-private function called inside SQL in the body | PLS-00231 |
| E4 | text in double quotes in PL/SQL | PLS-00201 |
| E5 | a subquery inside a PL/SQL expression | PLS-00405 |
| E6 | `APEX_MAIL.SEND` with one body text and the other a CLOB | PLS-00307 |
| E7 | `x = null` / `!=` / `<>` null | never true |
| E8 | COMMIT / ROLLBACK in a trigger | ORA-04092 |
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
| W2 | TO_DATE / TO_TIMESTAMP without a format mask | NLS-dependent |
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

Details, wrong / right examples and fixes: `skills/apex-lint/rules.md`.

## Contributing

A false finding, a miss, or a new mistake worth a rule? Open an issue with the code, or a pull request with the rule
and its test cases (one caught, the look-alikes not).

Companion plugin: [apex-page-gen](../apex-page-gen) (building APEX pages with Python
generators). MIT licence.
