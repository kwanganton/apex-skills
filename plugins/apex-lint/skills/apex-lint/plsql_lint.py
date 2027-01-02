"""
plsql_lint.py: a static check of PL/SQL before handing scripts over (2 Dec 2026, after SQL-only NVL2 in PL/SQL reached
an install twice; the read-only login cannot compile, and APEX page code only compiles when the page runs).

What it checks (from the db skill's code-review checklist and the mistakes actually made):
  E1  SQL-only functions (NVL2, DECODE, STANDARD_HASH) in PL/SQL outside a SQL statement (PLS-00201 / PLS-00204 at compile or run time)
  E2  END <name>; where <name> is not a procedure, function, package, trigger or label declared in the same unit
  E3  a package-private function (in the body, not in the spec of the same file) called inside a SQL statement of the
      body (PLS-00231; added 3 Dec 2026: the rule "a package-private function cannot be called inside SQL")
  E4  double-quoted text with a space or apostrophe in PL/SQL outside a SQL statement: "..." is a name in Oracle,
      not text (PLS-00201 when the unit compiles; added 3 Dec 2026 after card(70, 'My Day', "Today's visits ...") broke
      APP's Home page; text is '...' with '' for an apostrophe, or q'[...]')
  E5  a subquery inside a PL/SQL expression, e.g. a condition "(select status from t where id = :P1_ID) = 'X'" or
      "exists (select ...)" outside a SQL statement (PLS-00405; added 3 Dec 2026 after APP pages 51 / 54 / 71
      failed with "Error processing condition"): select into a variable, or make the condition a SQL expression
  E6  APEX_MAIL.SEND with one body as text and the other as a CLOB, e.g. p_body => 'text' with p_body_html => l_html
      (a CLOB variable): SEND has a VARCHAR2 and a CLOB version and the mix matches both (PLS-00307 "too many
      declarations of 'SEND'"; added 4 Dec 2026 after APP P_ALERT_MAIL failed to compile): give both the same
      type, e.g. put the text in a CLOB variable too
  W1  WHEN OTHERS THEN NULL (never swallow every error silently)
  From the common rule sets (Trivadis guidelines / db* CODECOP, ZPA, SonarQube; ideas only, 5 Dec 2026):
  E7  comparison with NULL ("x = null", "!=", "<>"): never true; IS [NOT] NULL
  E8  COMMIT / ROLLBACK in a (non-autonomous) trigger: ORA-04092 when it fires
  E9  RAISE_APPLICATION_ERROR with a number outside -20000 .. -20999: ORA-21000
  E10 a column compared with itself in SQL ("where id = id"): always true, a variable named like the column
  E11 doubled single quotes inside an XMLTABLE / XMLQUERY PATH string (path '*[local-name()=''a'']'):
      Oracle refuses them (ORA-00907 "missing right parenthesis"); use double quotes in the XPath instead
      (added 6 Dec 2026 after APP BSH_FEED_API would have failed on every feed)
  E12 INSERT ... SELECT ... RETURNING ... INTO: RETURNING INTO works only with INSERT ... VALUES (ORA-00933 "SQL
      command not properly ended" when the unit compiles; added 7 Dec 2026 after APP COURSERA_CFG_API.QUEUE_REPORT
      stopped an install): select into variables first, then INSERT ... VALUES ... RETURNING ... INTO
  E13 SQLERRM / SQLCODE inside a SQL statement, e.g. an UPDATE of an error log in an exception handler (ORA-00904;
      added 7 Dec 2026, APP COURSERA_CFG_API): put it in a variable first. Also since 7 Dec 2026, E3 catches a
      private function without parameters used by its bare name in SQL ("set unlocked_by = who").
  E14 static SQL using a table or column that the same block creates with dynamic DDL ('create table X ...',
      'alter table T add (C ...)' in a string): the block compiles before it runs, so ORA-00942 / ORA-00904 and
      nothing runs (added 7 Dec 2026, APP lecturer_title_dept_hod install script): EXECUTE IMMEDIATE that statement
      too, or do the DDL in an earlier block
  W2  TO_DATE / TO_TIMESTAMP without a format mask (depends on NLS settings)
  W3  INSERT ... VALUES (...) without a column list
  W4  VARCHAR instead of VARCHAR2
  W5  a statement right after RETURN / RAISE in the same block (never runs)
  From the pllint project's rule list (ideas only, 8 Dec 2026):
  W6  UPDATE / DELETE without WHERE (changes every row)
  W7  COMMIT inside a loop
  W8  SELECT ... INTO inside a loop (one query per row)
  W9  NOT IN (SELECT ...): no rows at all when the subquery returns a NULL; NOT EXISTS
  W10 EXECUTE IMMEDIATE / OPEN ... FOR built with || from input (an APEX item, V(), a p_ parameter): SQL injection;
      binds (USING) for values, DBMS_ASSERT for names
  From the Trivadis PL/SQL & SQL Coding Guidelines (Apache 2.0, the rule set dbLinter checks; bug rules only, our own
  code, 10 Dec 2026):
  E15 ROWNUM and ORDER BY in the same query level (G-3185): ROWNUM is taken before the sort
  E16 comparison with '' (G-2330): '' is NULL, so never true
  E17 GROUP BY with a number (G-3182): groups by the constant on 19c
  E18 an own exception named like a predefined one (G-5030): hides Oracle's
  E19 PRAGMA AUTONOMOUS_TRANSACTION changing data with no COMMIT / ROLLBACK in its unit: ORA-06519
  E20 EXIT WHEN c%NOTFOUND right after FETCH ... BULK COLLECT ... LIMIT (G-4120): the last batch is skipped
  E21 a PL/SQL reserved word as a name (function share, procedure desc, a parameter or variable start): PLS-00103
  E22 UNISTR() unwrapped in a CASE / NVL / COALESCE / DECODE with plain text: ORA-12704 character set mismatch
  E23 a variable / constant / type / exception declared after a procedure or function body: PLS-00103
  E24 a number or date joined straight after a CLOB in a || chain: ORA-06502 past 32,767 characters
  E25 MAX / MIN of a LOB selected INTO a BLOB / CLOB variable: ORA-00932 inconsistent datatypes at run time
  E26 APEX_ZIP.GET_FILES assigned to a variable not of type APEX_ZIP.T_FILES: PLS-00382 expression is of wrong type
  E27 one name created as two kinds of object in a script (a table and a package): ORA-00955 at install
  E28 an aggregate (MAX, COUNT ...) next to a scalar subquery in one select list with no GROUP BY: ORA-00937 not a
      single-group group function, every time it runs (APP DRV_JOB_API.CHANGE_TOKEN, failing since November)
  E29 a function of the same package / script that reads table T, called inside an UPDATE / DELETE / INSERT / MERGE on
      T: ORA-04091 table is mutating at run time (APP LICENCE_API.SET_TEMPLATE, 17 Dec 2026). Work it out first
  E30 DBMS_LOB.SUBSTR asked for a whole LOB (amount GETLENGTH / LENGTH) or over 32,767: ORA-06502 once longer
  E31 a line of prose between two -- comment lines that lost its own --: PLS-00103, the unit does not compile
  E32 a JSON_OBJECT_T / JSON_ARRAY_T method called inside a SQL statement (insert ... values (l_obj.to_clob)): compiles,
      then ORA-40573 every time it runs; put the result in a variable first
  E33 a method straight on a package function without its brackets (app.definition.has('x')): PLS-00225; write
      app.definition().has('x'), or keep the object in a variable
  E34 a PL/SQL BOOLEAN used as a condition inside a SQL statement (case when l_later then ...): ORA-00920, before Oracle 23
      the unit does not compile
  E35 a CASE in a SQL statement that gives a number in one branch and a page item (text) in another: ORA-00932, every time
  W31 DBMS_LOB.WRITEAPPEND(lob, LENGTH(x), x): an emoji counts double in a CLOB, so the end of x is cut off
  W11 LIKE with a literal without % or _ (G-3195)       W12 a variable assigned to itself (G-2145)
  W13 GOTO (G-4310)                                      W14 NATURAL JOIN (G-3190)
  W15 FOR i IN t.FIRST .. t.LAST (G-4350): ORA-06502 on an empty collection
  W16 SQL%ROWCOUNT / %FOUND read after another call or COMMIT, not right after the DML (G-4140)
  W17 RETURN NULL in a BOOLEAN function (G-7450)         W18 the same condition twice in an IF / ELSIF chain (G-4250)
  W19 a variable / constant / exception declared and never used (G-1030)
  From SQLcl 26.3 CODESCAN (Trivadis guidelines + Oracle's PSR rules) that this lint lacked (15 Dec 2026):
  W20 SELECT COUNT(*) INTO n only to test that a row exists (G-8110)
  W21 SELECT * from a table or view (G-3145)
  W22 an explicit cursor opened and never closed (G-4130)
  W23 an OUT parameter never set in the body (G-7330)
  W24 SQLERRM / FORMAT_ERROR_STACK logged without FORMAT_ERROR_BACKTRACE (G-5080)
  W25 SELECT SYSDATE / seq.NEXTVAL INTO x FROM DUAL (G-7810)
  W26 TRUNC / TO_CHAR on a column, or UPPER / LOWER on a column matched to an input, in a WHERE / ON (PSR-105)
  W27 a trigger created ENABLED on an existing table, in a script that checks USER_ERRORS afterwards (ORA-04098)
  W28 TO_CHAR(n, 'fm..0.99') without RTRIM(..., '.'): a whole number prints with a dot at the end ("14.")
  W29 a re-runnable script makes triggers DISABLED and can stop (RAISE) before it enables them: a re-run leaves them off
  W30 a request header (HTTP_USER_AGENT ...) cut with SUBSTR: characters, while the variable / column counts bytes
  W32 USER_ERRORS counted without ATTRIBUTE = 'ERROR': a compiler warning stops the install of code that is fine
  W33 a VARCHAR2 of at most 4000 that grows by || in a loop over rows: ORA-06502 once there are enough rows
  W34 EXECUTE IMMEDIATE 'alter ... compile' without a handler for ORA-24344: a unit with errors stops the script before it
      lists them
  W35 a guard "if instr(f(x), ...) = 0 then" without NVL: when the list is NULL the test is never true and nothing is refused
  W36 ATTRIBUTE_nn read from an APEX view that no longer fills it (from APEX 26.1): nothing is found, no error
  W37 an APEX release written into stored code that imports a component: refused after the next upgrade
  W38 LOCK TABLE ... WAIT n with a handler for ORA-30006 only: a table lock that times out raises ORA-00054
  W39 a pattern "[^0-9]*( and ...)?": the greedy class takes the start of the optional group, which then never matches
  W40 CREATE_JOB with BYHOUR and no start_date: the hour then follows the time zone of whoever installs it
  W41 USER_ERRORS read in a script that sets CURRENT_SCHEMA: it shows the login's own errors, not that schema's
  W42 a script that sets CURRENT_SCHEMA and does not set it back: the next script in the connection works in that schema
  W43 APEX_SESSION.CREATE_SESSION in a script that does not reset the package state first (lesson L89): false refusals
  W47 a script that drops something when an APEX_APPLICATION_* view shows no use, without checking that the login sees the app (APEX_APPLICATIONS)
  W46 a script that drops objects because DBA_OBJECTS says INVALID, without compiling them first: INVALID can also mean "not used since a change"
  W45 a script that compares the live PACKAGE BODY in ALL_SOURCE before it replaces a package, but not the live PACKAGE (the header)
  W44 a script that opens APEX sessions for more than one user and never calls APEX_AUTHORIZATION.RESET_CACHE: the next user gets the last one's rights
  A W finding (W6 and up) that is meant is silenced by a comment "lint-ok W<n>: why" on or before the statement.
Where:
  *.sql object files: the PL/SQL units (CREATE ... PACKAGE BODY / PROCEDURE / FUNCTION / TRIGGER, anonymous blocks)
  APEX page / component files: process code (p_process_sql_clob), PL/SQL dynamic content (p_plug_source of
  NATIVE_DYNAMIC_CONTENT regions), authorization scheme code and every PL/SQL expression condition
  (p_button_condition, p_display_when, p_read_only_when, p_plug_display_when_condition, p_validation,
  p_branch_condition, p_display_when_condition).
Usage:  python -I plsql_lint.py <file or folder> [...]   (exit code 1 when an E-rule fails)
Output: file, line (or component) and rule for every finding; "clean" when there is none.
"""
import pathlib
import re
import sys

SQL_ONLY = re.compile(r'\b(NVL2|DECODE|STANDARD_HASH)\s*\(', re.I)
KEYWORDS_END = {'if', 'loop', 'case', 'begin', 'end'}
findings = []


def unq(s):
    return s.replace("''", "'")


SQL_STARTS = {'select', 'insert', 'update', 'delete', 'merge', 'with', 'cursor', 'open', 'values'}


def in_sql_statement(code, pos):
    """True when position pos (in code whose strings and comments are blanked) lies inside a SQL statement.
    Walks back over the statement boundaries since the last ';' (BEGIN, LOOP, THEN, ELSE, IS, AS, DECLARE, EXCEPTION,
    and the ';' itself): pos is in SQL when one of them opens a statement whose first word is a SQL keyword (SELECT,
    INSERT, UPDATE, DELETE, MERGE, WITH, CURSOR, OPEN ... FOR), or a FOR ... IN ( whose bracket is still open at pos.
    So "select case when a then nvl2(...) end" is SQL, "for r in (select ...) loop x := nvl2(...)" and
    "x := case when a then nvl2(...) end" are PL/SQL."""
    start = code.rfind(';', 0, pos) + 1
    # every place a statement can begin between the last ';' and pos, nearest first
    candidates = [start] + [start + m.end() for m in
                            re.finditer(r'\b(begin|loop|then|else|is|as|declare|exception)\b', code[start:pos], re.I)]
    for b in sorted(set(candidates), reverse=True):
        seg = code[b:pos]
        first = re.match(r'\s*(\w+)', seg)
        if not first:
            continue
        word = first.group(1).lower()
        if word in SQL_STARTS:
            return True
        m = re.match(r'\s*for\s+\w+\s+in\s*\(', seg, re.I)
        if m:
            # in SQL only while the cursor's own bracket is still open at pos (its depth never returns to 0);
            # "for r in (select ...) loop f(... g(" has the cursor closed although more brackets are open
            depth = 0
            for ch in seg[m.end() - 1:]:
                depth += (ch == '(') - (ch == ')')
                if depth == 0:
                    break
            if depth > 0:
                return True
    return False


def check_plsql(code, where, line_of=lambda p: None, private_fns=()):
    """Run the rules on one piece of PL/SQL. where: file / component label; line_of: position -> line number;
    private_fns: names of functions private to this package body (E3), lower case."""
    # strings and comments in one pass, in reading order (a '--' inside a string is not a comment, a quote inside a
    # comment is not a string): q'[...]' style literals, ordinary '...' literals, -- and /* */ comments are blanked
    # "..." (a quoted name) is read too, first, so an apostrophe inside it does not start a string
    token = re.compile(r"[qQ]'(?:\[.*?\]|\{.*?\}|\(.*?\)|<.*?>|(?P<d>[^\s\[{(<]).*?(?P=d))'"
                       r"|\"[^\"\n]*\"|'(?:[^']|'')*'|--[^\n]*|/\*.*?\*/", re.S)
    quoted = []                                             # (position, text) of every "..." name, for E4

    def blank(m):
        s = m.group(0)
        if s.startswith('"'):
            # a quoted name stays a name (same length, no spaces or quotes inside, so the other rules read on)
            quoted.append((m.start(), s))
            return '"' + 'x' * (len(s) - 2) + '"'
        keep = "''" if s.startswith(("'", 'q', 'Q')) else ''
        body = re.sub(r'[^\n]', ' ', s)                      # keep line breaks so line numbers stay right
        return (keep[:1] + body[1:-1] + keep[1:]) if keep else body
    clean = token.sub(blank, code)
    # E11: an XMLTABLE column PATH with doubled single quotes inside (''name''): Oracle refuses it with
    #      ORA-00907 although it is a valid SQL string; XPath takes double quotes ("name"). Read in the raw code
    #      (the strings are blanked in clean), and only where the word PATH itself is code, not a comment.
    for m in re.finditer(r"\bpath\s+'((?:[^']|'')*)'", code, re.I):
        if "''" in m.group(1) and clean[m.start():m.start() + 4].lower() == 'path':
            findings.append((where, line_of(m.start()), 'E11',
                             'XMLTABLE PATH with doubled single quotes inside fails (ORA-00907): write the XPath '
                             'strings in double quotes, e.g. *[local-name()="author"]'))
    # E12: INSERT ... SELECT with RETURNING ... INTO (only INSERT ... VALUES may return values): the statement from
    #      INSERT to its ';', with no VALUES keyword, a SELECT and a RETURNING ... INTO
    for m in re.finditer(r'\binsert\s+into\b[^;]*;', clean, re.I):
        stmt = m.group(0)
        if (not re.search(r'\bvalues\b', stmt, re.I) and re.search(r'\bselect\b', stmt, re.I)
                and re.search(r'\breturning\b[^;]*\binto\b', stmt, re.I)):
            findings.append((where, line_of(m.start()), 'E12',
                             'INSERT ... SELECT with RETURNING INTO fails (ORA-00933): select into variables first, '
                             'then INSERT ... VALUES ... RETURNING ... INTO'))
    # E1
    for m in SQL_ONLY.finditer(clean):
        if not in_sql_statement(clean, m.start()):
            findings.append((where, line_of(m.start()), 'E1', f'{m.group(1).upper()} in PL/SQL outside a SQL statement'))
    # E2
    declared = {n.lower() for n in re.findall(r'\b(?:procedure|function|package\s+body|package|trigger)\s+(?:"?\w+"?\.)?"?(\w+)', clean, re.I)}
    declared |= {n.lower() for n in re.findall(r'<<\s*(\w+)\s*>>', clean)}
    # a name in double quotes, as DBMS_METADATA / SQL Developer write it ("APP"."F_KPIS"): blanked in clean, so
    # read from the original code (3 Dec 2026)
    declared |= {n.lower() for n in re.findall(r'\b(?:procedure|function|package\s+body|package|trigger)\s+'
                                                r'(?:"?\w+"?\.)?"(\w+)"', code, re.I)}
    for m in re.finditer(r'\bend\s+(\w+)\s*;', clean, re.I):
        name = m.group(1).lower()
        if name not in KEYWORDS_END and name not in declared:
            findings.append((where, line_of(m.start()), 'E2', f'END {m.group(1)}; matches no declared name'))
    # E3: a private function called (not declared) inside a SQL statement; "pkg.f(" and "x.f(" are not this function
    for name in private_fns:
        for m in re.finditer(r'(?<![\w.$#])' + re.escape(name) + r'\s*\(', clean, re.I):
            before = clean[max(0, m.start() - 40):m.start()]
            if re.search(r'\bfunction\s+$', before, re.I):
                continue                                    # the declaration itself
            if in_sql_statement(clean, m.start()):
                findings.append((where, line_of(m.start()), 'E3',
                                 f'private function {name.upper()} called inside SQL (PLS-00231): '
                                 'put its value in a variable first, or declare it in the spec'))
        # a function without parameters ("function who return ...") is called without brackets too: its bare name
        # inside SQL (added 7 Dec 2026 after APP COURSERA_CFG_API "unlocked_by = who" failed with PLS-00231).
        # A bare name may also be a column of the table (Oracle then reads the column), so only two places count:
        # inside an INSERT's VALUES (...), and right of '=' in an UPDATE's SET when the unit never uses the name
        # as a column (t.name, "name =" on the left, or in an INSERT column list).
        n_ = re.escape(name)
        if re.search(r'\bfunction\s+' + n_ + r'\s+return\b', clean, re.I):
            as_column = (re.search(r'\.' + n_ + r'\b', clean, re.I)
                         or re.search(r'(?<![\w.$#:])' + n_ + r'\s*(=|<>|!=|\bin\b|\bis\b)', clean, re.I)
                         or any(re.search(r'\b' + n_ + r'\b', cols.group(1), re.I) for cols in
                                re.finditer(r'\binsert\s+into\s+[\w.$#"]+\s*\(([^()]*)\)', clean, re.I)))
            for m in re.finditer(r'(?<![\w.$#:])' + n_ + r'(?![\w$#]|\s*\()', clean, re.I):
                before = clean[max(0, m.start() - 40):m.start()]
                if re.search(r'\b(function|end)\s+$', before, re.I):
                    continue                                # the declaration and its END
                if not in_sql_statement(clean, m.start()):
                    continue
                seg = clean[statement_start(clean, m.start()):m.start()]
                vals = list(re.finditer(r'\bvalues\s*\(', seg, re.I))
                in_values = bool(vals) and seg[vals[-1].end():].count('(') >= seg[vals[-1].end():].count(')')
                set_rhs = (re.match(r'\s*update\b', seg, re.I) and re.search(r'\bset\b', seg, re.I)
                           and re.search(r'=\s*$', seg) and not as_column)
                # (28 Dec 2026: "and created_by = me" in a WHERE, the same mistake: right of a comparison, not a column)
                compared = not as_column and re.search(r'(?:=|<>|!=|<|>)\s*$', seg)
                if in_values or set_rhs or compared:
                    findings.append((where, line_of(m.start()), 'E3',
                                     f'private function {name.upper()} used inside SQL (PLS-00231): '
                                     'put its value in a variable first, or declare it in the spec'))
    # E32 (28 Dec 2026, an entry store, found in review: every insert would have failed at run time): a method of a JSON
    #     object type called inside SQL. Read: variables and parameters of the types JSON_OBJECT_T / JSON_ARRAY_T /
    #     JSON_ELEMENT_T in this unit, then "name.method" inside a SQL statement (an alias.column of the same name is not
    #     followed by one of the type's methods).
    json_vars = {n.lower() for n in re.findall(r'\b(\w+)\s+(?:in\s+|out\s+|nocopy\s+)*json_(?:object|array|element|scalar)_t\b',
                                               clean, re.I)}
    methods = r'(?:to_clob|to_string|to_blob|get_\w+|has|put|append|get|is_\w+|stringify|parse)'
    for name in json_vars:
        for m in re.finditer(r'(?<![\w.$#])' + re.escape(name) + r'\s*\.\s*' + methods + r'\b', clean, re.I):
            if in_sql_statement(clean, m.start()):
                findings.append((where, line_of(m.start()), 'E32',
                                 f'{m.group(0)} inside SQL fails at run time (ORA-40573): put it in a variable first'))
    # E33 (28 Dec 2026, a page region, found in review): package.function.method( without brackets after the function.
    #     Only the JSON types' own method names, and only when the first name is no record, cursor row or object of this unit.
    local_names = json_vars | {n.lower() for n in re.findall(r'\bfor\s+(\w+)\s+in\b', clean, re.I)}
    local_names |= {n.lower() for n in re.findall(r'\b(\w+)\s+(?:in\s+|out\s+|nocopy\s+)*[\w$#."]+%rowtype', clean, re.I)}
    local_names |= {n.lower() for n in re.findall(r'(?m)^\s*(\w+)\s+t_\w+\b', clean, re.I)}
    for m in re.finditer(r'(?<![\w.$#:"])([a-z]\w*)\.([a-z]\w*)\.(to_clob|to_string|get_(?:string|number|object|array|clob|size|keys|'
                         r'boolean|date)|has)\b(?!\s*=)', clean, re.I):
        if m.group(1).lower() not in local_names and not in_sql_statement(clean, m.start()):
            findings.append((where, line_of(m.start()), 'E33',
                             f'{m.group(1)}.{m.group(2)}.{m.group(3)}: a function needs its brackets before a method '
                             f'(PLS-00225): {m.group(1)}.{m.group(2)}().{m.group(3)}, or keep the object in a variable'))
    # E34 (29 Dec 2026, a package that copies records to another year, found in review): "case when l_later then ... end" inside
    #     INSERT ... VALUES, where L_LATER is a BOOLEAN: SQL has no booleans before Oracle 23, so the unit does not compile
    #     (ORA-00920). Read: names declared BOOLEAN in this unit (variables, constants, parameters), standing alone after WHEN / AND /
    #     OR / NOT / WHERE / ON in a SQL statement. Not flagged: a column of the same name (compared, or alias.name).
    bools = {n.lower() for n in re.findall(r'(?<![\w$#.])([a-z]\w*)\s+(?:constant\s+|in\s+|out\s+)*boolean\b', clean, re.I)}
    for name in bools - {'return', 'returning', 'as', 'is'}:
        for m in re.finditer(r'\b(?:when|and|or|not|where|on)\s+\(?\s*(' + re.escape(name) + r')(?![\w$#]|\s*(?:=|<|>|!=|\.|\(|\bis\b|\bin\b|\blike\b|\bbetween\b))',
                             clean, re.I):
            if in_sql_statement(clean, m.start(1)):
                findings.append((where, line_of(m.start(1)), 'E34',
                                 f'{m.group(1).upper()} is a PL/SQL BOOLEAN used inside SQL (ORA-00920): work the value out in a variable first, '
                                 "or compare a 'Y' / 'N' text"))
    # E35 (29 Dec 2026, a Save process that had failed for everybody since November, found by APEX's own code checker):
    #     "case when :P37_FREE_YN = 'Y' then 0 else nvl(:P37_AMOUNT, 0) end" in an INSERT / UPDATE. A page item is text, NVL gives
    #     the type of its first argument, and SQL wants one type for all branches of a CASE: ORA-00932 expected NUMBER got CHAR.
    #     Read: a CASE without another CASE in it, in a SQL statement, with one branch that is a bare number and another that is
    #     a bind variable, alone or in NVL / COALESCE. Not flagged: TO_NUMBER(:ITEM), :new / :old columns, a CASE in PL/SQL.
    for m in re.finditer(r'(?<![\w$#])case\b((?:(?!\bcase\b|\bend\b).)*)\bend\b', clean, re.I | re.S):
        if not in_sql_statement(clean, m.start()):
            continue
        values = [v.strip() for v in re.findall(r'\b(?:then|else)\b(.*?)(?=\bwhen\b|\belse\b|\Z)', m.group(1), re.I | re.S)]
        number = any(re.fullmatch(r'-?\s*\d+(?:\.\d+)?', v) for v in values)
        item = next((v for v in values if re.fullmatch(r'(?:(?:nvl|coalesce)\s*\(\s*)?:[a-z]\w*(?:\s*,[^()]*\))?', v, re.I)), None)
        if number and item:
            findings.append((where, line_of(m.start()), 'E35',
                             f'CASE in SQL with a number in one branch and {item} in another: a page item is text, so this is ORA-00932 '
                             'every time it runs. Write to_number(:ITEM)'))
    # E13: SQLERRM / SQLCODE inside a SQL statement (ORA-00904: only PL/SQL knows them), e.g. in an UPDATE of an
    #      error log in an exception handler (added 7 Dec 2026, APP COURSERA_CFG_API)
    for m in re.finditer(r'\b(sqlerrm|sqlcode)\b', clean, re.I):
        if in_sql_statement(clean, m.start()):
            findings.append((where, line_of(m.start()), 'E13',
                             f'{m.group(1).upper()} inside a SQL statement (ORA-00904): put it in a variable first '
                             '(l_err := sqlerrm;) and use the variable in the SQL'))
    # E14: static SQL that uses a table or column the same unit creates with dynamic DDL (a string holding
    #      "create table X" or "alter table T add (C"): the whole unit compiles before any of it runs, so it stops with
    #      ORA-00942 / ORA-00904 before the DDL is made (added 7 Dec 2026, APP lecturer_title_dept_hod install script)
    ddl_tables, ddl_cols = set(), set()
    for lit in token.finditer(code):
        s = lit.group(0)
        if not s.startswith(("'", 'q', 'Q')):
            continue                                        # comments and quoted names hold no DDL
        s = unq(s[1:-1]) if s.startswith("'") else s[3:-2]
        for m in re.finditer(r'\bcreate\s+(?:global\s+temporary\s+)?table\s+(?:"?\w+"?\.)?"?(\w+)"?', s, re.I):
            ddl_tables.add(m.group(1).lower())
        for m in re.finditer(r'\balter\s+table\s+(?:"?\w+"?\.)?"?(\w+)"?\s+add\s*\(?\s*"?(\w+)"?', s, re.I):
            if m.group(2).lower() not in ('constraint', 'primary', 'foreign', 'unique', 'check', 'supplemental'):
                ddl_cols.add((m.group(1).lower(), m.group(2).lower()))
    for t in ddl_tables:
        for m in re.finditer(rf'\b(from|join|into|update)\s+(?:"?\w+"?\.)?"?{t}\b', clean, re.I):
            if in_sql_statement(clean, m.start()):
                findings.append((where, line_of(m.start()), 'E14',
                                 f'{t.upper()} is created by dynamic DDL in this same block, but static SQL uses it: '
                                 'the block does not compile (ORA-00942). Use EXECUTE IMMEDIATE for this statement '
                                 'too, or create the table in an earlier block'))
    for t, c in ddl_cols:
        for m in re.finditer(rf'\b{c}\b', clean, re.I):
            if not in_sql_statement(clean, m.start()):
                continue
            stmt = clean[clean.rfind(';', 0, m.start()) + 1: (clean.find(';', m.start()) + 1) or len(clean)]
            if re.search(rf'\b{t}\b', stmt, re.I):
                findings.append((where, line_of(m.start()), 'E14',
                                 f'{t.upper()}.{c.upper()} is added by dynamic DDL in this same block, but static SQL '
                                 'uses it: the block does not compile (ORA-00904). Use EXECUTE IMMEDIATE for this '
                                 'statement too, or add the column in an earlier block'))
    # E4: "..." with a space or an apostrophe outside SQL is text written with the wrong quotes (in SQL it can be
    # a column alias such as "Total Hours", so SQL is left alone)
    for pos, s in quoted:
        if re.search(r"[\s']", s[1:-1]) and not in_sql_statement(clean, pos):
            findings.append((where, line_of(pos), 'E4',
                             f'{s[:40]} is a quoted name, not text: use single quotes (\'\' for an apostrophe)'))
    # E5: a subquery where PL/SQL expects an expression (only SQL statements may hold one)
    for m in re.finditer(r'\(\s*select\b', clean, re.I):
        # read just inside the bracket, where a FOR loop's cursor counts as SQL
        if not in_sql_statement(clean, m.start() + 1):
            findings.append((where, line_of(m.start()), 'E5',
                             'subquery inside a PL/SQL expression (PLS-00405): select into a variable first, or '
                             'make the condition a SQL expression'))
    # E6: APEX_MAIL.SEND with one body text and the other a CLOB variable (PLS-00307)
    for m in re.finditer(r'\bapex_mail\s*\.\s*send\s*\(', clean, re.I):
        # the call's arguments, up to its own closing bracket
        depth, i = 1, m.end()
        while i < len(clean) and depth:
            depth += (clean[i] == '(') - (clean[i] == ')')
            i += 1
        args = clean[m.end():i - 1]
        kinds = {}
        for name in ('p_body', 'p_body_html'):
            a = re.search(r'\b' + name + r'\s*=>\s*', args, re.I)
            if not a:
                continue
            # the value: up to the next ',' outside brackets
            depth, j = 0, a.end()
            while j < len(args) and not (args[j] == ',' and depth == 0):
                depth += (args[j] == '(') - (args[j] == ')')
                j += 1
            value = args[a.end():j].strip()
            top = re.sub(r'\([^()]*\)', '', value)
            while top != re.sub(r'\([^()]*\)', '', top):       # what is outside every bracket
                top = re.sub(r'\([^()]*\)', '', top)
            def var_kind(var):
                # a variable's type from its nearest declaration before the call (other units may reuse the name)
                decls = list(re.finditer(r'\b' + re.escape(var) + r'\s+(clob|n?varchar2|varchar|char)\b',
                                         clean[:m.start()], re.I))
                if decls:
                    return 'clob' if decls[-1].group(1).lower() == 'clob' else 'text'
                return None
            if re.match(r'to_clob\s*\(', value, re.I) and re.fullmatch(r'to_clob\s*', top, re.I):
                kinds[name] = 'clob'                        # to_clob(...): the usual fix
            elif '||' in top:
                # a concatenation is a CLOB when one part is a CLOB variable (or to_clob), else text
                parts = [p.strip() for p in value.split('||')]
                if any(re.match(r'to_clob\s*\(', p, re.I) or (re.fullmatch(r'\w+', p) and var_kind(p) == 'clob')
                       for p in parts):
                    kinds[name] = 'clob'
                elif not any(re.search(r'\w\s*\(', p) for p in parts):
                    kinds[name] = 'text'                    # literals and text variables only
            elif value.startswith("'"):
                # a literal is VARCHAR2, '' included: '' with a CLOB html body is PLS-00307 (parse-checked on
                # 24.2, APP NOTIFY_API 8 Dec 2026); only a bare NULL matches either version
                kinds[name] = 'text'
            elif re.fullmatch(r'\w+', value):
                kind = var_kind(value)
                if kind:
                    kinds[name] = kind
        if len(set(kinds.values())) == 2:
            findings.append((where, line_of(m.start()), 'E6',
                             'APEX_MAIL.SEND with one body as text and the other a CLOB (PLS-00307): '
                             'give p_body and p_body_html the same type, e.g. both CLOB variables'))
    # W1
    for m in re.finditer(r'when\s+others\s+then\s+null\s*;', clean, re.I):
        findings.append((where, line_of(m.start()), 'W1', 'WHEN OTHERS THEN NULL'))
    check_common_bugs(clean, where, line_of, code)
    check_decl_order(clean, where, line_of)


def statement_start(clean, pos):
    """Where the statement holding pos begins: after the last ';' or BEGIN / THEN / ELSE / LOOP / IS / AS / DECLARE /
    EXCEPTION before it. Used to tell an UPDATE's SET list and a declaration from an expression."""
    base = clean.rfind(';', 0, pos) + 1
    start = base
    for m in re.finditer(r'\b(begin|loop|then|else|is|as|declare|exception)\b', clean[base:pos], re.I):
        start_kw = base + m.end()                           # m counts from base (8 Dec 2026: was from the moving start)
        if not in_sql_statement(clean, start_kw):
            start = start_kw
    return start


def in_set_list(clean, pos):
    """True when pos is in the SET list of an UPDATE (or a MERGE's UPDATE SET): the last SET / WHERE / ON of the
    statement before pos is SET. Read at the statement's own level: brackets (subqueries) and CASE ... END blocks are
    taken out first, so "set a = case when x then 1 end, b = null" and "set a = (select .. where ..), b = null" are
    still in the SET list. (5 Dec 2026: a CASE's WHEN made E7 misread an object script.) Called by E7 and E10."""
    seg = clean[statement_start(clean, pos):pos]
    # innermost brackets first, until none is left
    prev = None
    while prev != seg:
        prev, seg = seg, re.sub(r'\([^()]*\)', ' ', seg)
    # then CASE ... END pairs, innermost first (a CASE with no CASE inside it)
    prev = None
    while prev != seg:
        prev, seg = seg, re.sub(r'\bcase\b(?:(?!\bcase\b).)*?\bend\b', ' ', seg, flags=re.I | re.S)
    kws = list(re.finditer(r'\b(set|where|on)\b', seg, re.I))
    return bool(kws) and kws[-1].group(1).lower() == 'set'


def call_args(clean, open_pos):
    """The text inside the brackets that open at open_pos (the '(' itself), up to its own closing bracket."""
    depth, i = 1, open_pos + 1
    while i < len(clean) and depth:
        depth += (clean[i] == '(') - (clean[i] == ')')
        i += 1
    return clean[open_pos + 1:i - 1]


def top_level_commas(args):
    """How many ',' the argument text has outside inner brackets (0 = one argument)."""
    depth, n = 0, 0
    for ch in args:
        depth += (ch == '(') - (ch == ')')
        n += (ch == ',' and depth == 0)
    return n


def check_decl_order(clean, where, line_of):
    """E23: a declaration (variable, constant, type, exception) after a procedure or function BODY in the same
    declaration section. PL/SQL wants every such item before the first subprogram body (only cursors, pragmas and
    other subprograms may follow), else PLS-00103 "Encountered the symbol X when expecting one of the following:
    begin end function pragma procedure". Seen 14 Dec 2026: APP REGISTRY_API, three constants added in the middle
    of the package body; the body failed to compile and app 101 page 41 stopped rendering.
    Called by check_plsql. Input: one unit with strings and comments blanked. Output: findings.
    How: walks BEGIN / CASE ... END pairs; when a subprogram body's END brings the depth back to 0, every statement
    after it at depth 0 must start a subprogram, a cursor, a pragma, BEGIN or END, until the next subprogram body
    header resets it. Compound triggers are skipped (their timing sections are not declarations)."""
    if re.search(r'\bcompound\s+trigger\b', clean, re.I):
        return
    # page code that starts with a statement ("pkg.check(:P1_ID); declare ... begin ... end; pkg.save(...);") is the
    # inside of a block, not a declaration section: nothing at depth 0 is a declaration there (18 Dec 2026)
    first_word = re.match(r'\W*(\w+)', clean)
    if first_word and first_word.group(1).lower() not in ('create', 'declare', 'procedure', 'function', 'package', 'type'):
        return
    # code that starts with DECLARE: when that block's own END is reached its declarations are over, and in page code
    # plain statements may follow ("declare ... begin ... end; pkg.save(...); declare ... end;"), so the walk stops there
    is_block = bool(first_word and first_word.group(1).lower() == 'declare')
    open_subs = 0                    # subprograms whose header was read and whose body has not ended yet
    stack = []                       # open BEGIN / CASE blocks
    after_body = False               # a subprogram body ended at depth 0 in this section
    stmt_start = 0                   # where the current depth-0 statement starts
    skip_to = -1                     # the CASE / IF / LOOP word right after an END (not an opener)
    closing = False                  # the ';' ending the subprogram body that just closed is next
    for tok in re.finditer(r"\b(begin|end|case|procedure|function)\b|;", clean, re.I):
        if tok.start() < skip_to:
            continue
        word = (tok.group(1) or '').lower()
        if not word:                 # a ';'
            if not stack and closing:
                # the end of the body itself ("end name;"): its statement began with the subprogram's header
                closing = False
                stmt_start = tok.end()
                continue
            if not stack:
                text = clean[stmt_start:tok.start()].strip()
                first = re.match(r'\w+', text)
                first = first.group(0).lower() if first else ''
                if after_body and text and first not in ('procedure', 'function', 'cursor', 'pragma', 'begin', 'end'):
                    findings.append((where, line_of(stmt_start + clean[stmt_start:].find(text[:1])), 'E23',
                                     f'"{text[:40]}" is declared after a procedure / function body: PL/SQL allows no '
                                     'variable, constant, type or exception after the first subprogram body '
                                     '(PLS-00103). Move it above the first procedure / function.'))
                stmt_start = tok.end()
            continue
        if word == 'end':
            nxt = re.match(r'\s+(if|loop|case)\b', clean[tok.end():], re.I)
            if nxt and nxt.group(1).lower() in ('if', 'loop'):
                skip_to = tok.end() + nxt.end()
                continue
            if nxt:                  # END CASE closes a CASE statement
                skip_to = tok.end() + nxt.end()
            if stack:
                opened = stack.pop()
                if opened == 'begin' and not stack:
                    if is_block and not open_subs:
                        return       # the DECLARE block itself ended
                    open_subs = max(open_subs - 1, 0)
                    after_body = True
                    closing = True
            continue
        if word in ('procedure', 'function') and not stack:
            # a header with a body says IS / AS before its ';' (a forward declaration does not)
            if re.match(r'[^;]*?\b(is|as)\b', clean[tok.end():], re.I):
                open_subs += 1
        if word in ('begin', 'case'):
            stack.append(word)
            continue
        # procedure / function at depth 0: a body (IS / AS before the next ';') starts a new declaration section
        if not stack:
            rest = clean[tok.end():]
            semi = rest.find(';')
            isas = re.search(r'\b(is|as)\b', rest, re.I)
            if isas and (semi < 0 or isas.start() < semi):
                after_body = False


def check_common_bugs(clean, where, line_of, raw=None):
    """Rules E7-E10, W2-W5 (5 Dec 2026). The ideas come from the common PL/SQL rule sets (Trivadis coding guidelines / db* CODECOP,
    ZPA, SonarQube), keeping only the ones that catch real bugs and that a pattern can check without false findings;
    no rule text or code is copied. Input: the code with strings and comments blanked (clean). Output: findings."""
    # E7: "x = null" / "x != null" / "x <> null" is never true (null compares as unknown): IS [NOT] NULL.
    #     Not ":= null" (assignment), "=> null" (named argument), "default null", or "col = null" in an UPDATE's SET list.
    for m in re.finditer(r'(?<![:<>!=^~])(=|<>|!=|\^=|~=)\s*null\b', clean, re.I):
        # in an UPDATE / MERGE, a SET list (SET seen and no WHERE after it yet) assigns, it does not compare
        if m.group(1) == '=' and in_set_list(clean, m.start()):
            continue
        findings.append((where, line_of(m.start()), 'E7',
                         f'comparison "{m.group(0)}" is never true: use IS NULL / IS NOT NULL'))
    # E8: COMMIT / ROLLBACK in a trigger (ORA-04092 when it fires), unless the trigger is an autonomous transaction
    if re.match(r'\s*create\s+(or\s+replace\s+)?(editionable\s+)?trigger\b', clean, re.I) \
            and not re.search(r'pragma\s+autonomous_transaction', clean, re.I):
        for m in re.finditer(r'\b(commit|rollback)\b\s*(work\s*)?;', clean, re.I):
            findings.append((where, line_of(m.start()), 'E8',
                             f'{m.group(1).upper()} in a trigger (ORA-04092 when it fires): let the caller end the '
                             'transaction'))
    # E9: RAISE_APPLICATION_ERROR takes only -20000 .. -20999 (ORA-21000 when it runs)
    for m in re.finditer(r'\braise_application_error\s*\(\s*(-?)\s*(\d+)\s*[,)]', clean, re.I):
        n = int(m.group(2)) * (-1 if m.group(1) else 1)
        if not -20999 <= n <= -20000:
            findings.append((where, line_of(m.start()), 'E9',
                             f'RAISE_APPLICATION_ERROR({n}, ...): the number must be -20000 .. -20999 (ORA-21000)'))
    # E10: a column compared with itself in SQL ("where id = id"): always true for every non-null row, so the
    #      statement reads or changes every row. Usually a PL/SQL variable named like the column.
    for m in re.finditer(r'(?<![\w.$#:"])([a-z_][\w$#]*(?:\.[a-z_][\w$#]*)?)\s*=\s*([a-z_][\w$#]*(?:\.[a-z_][\w$#]*)?)'
                         r'(?![\w.$#(])', clean, re.I):
        if m.group(1).lower() == m.group(2).lower() and in_sql_statement(clean, m.start()):
            # "set a = a" in an UPDATE's SET list assigns (e.g. touching a row so its trigger runs)
            # : only comparisons count
            if in_set_list(clean, m.start()):
                continue
            findings.append((where, line_of(m.start()), 'E10',
                             f'"{m.group(0)}" compares a column with itself (always true): a variable named like '
                             'the column? Prefix variables (l_, p_) or qualify them (proc_name.param)'))
    # W2: TO_DATE / TO_TIMESTAMP with no format mask: depends on the session's NLS settings
    for m in re.finditer(r'\b(to_date|to_timestamp|to_timestamp_tz)\s*\(', clean, re.I):
        if top_level_commas(call_args(clean, m.end() - 1)) == 0:
            findings.append((where, line_of(m.start()), 'W2',
                             f'{m.group(1).upper()} without a format mask: give one (e.g. \'YYYY-MM-DD\')'))
    # W3: INSERT ... VALUES (...) without a column list: breaks (or fills the wrong columns) when the table changes
    for m in re.finditer(r'\binsert\s+into\s+[\w$#".]+(\s+\w+)?\s+values\s*\(', clean, re.I):
        findings.append((where, line_of(m.start()), 'W3', 'INSERT without a column list: name the columns'))
    # W4: VARCHAR is reserved for a future meaning; use VARCHAR2
    for m in re.finditer(r'\bvarchar\s*\(', clean, re.I):
        findings.append((where, line_of(m.start()), 'W4', 'VARCHAR: use VARCHAR2'))
    # W5: a statement right after RETURN / RAISE in the same block never runs
    for m in re.finditer(r'\b(return|raise)\b([^;]*);\s*(<<\s*\w+\s*>>\s*)?(\w+)', clean, re.I):
        nxt = m.group(4).lower()
        if nxt in ('end', 'exception', 'when', 'else', 'elsif', 'pragma'):
            continue
        # "function f return number;" / "return number is": a declaration, not a statement
        seg = clean[clean.rfind(';', 0, m.start()) + 1:m.start()]
        if re.search(r'\bfunction\b', seg, re.I) or (m.group(1).lower() == 'raise' and
                                                    re.search(r'\bexception\b', m.group(2), re.I)):
            continue
        findings.append((where, line_of(m.start()), 'W5',
                         f'code after {m.group(1).upper()} in the same block never runs ({nxt.upper()} ...)'))
    check_loop_and_dynamic_sql(clean, where, line_of, raw)


def loop_depth(clean, pos):
    """How many LOOP ... END LOOP blocks are open at pos (0 = not inside a loop). END LOOP is read first, so its LOOP
    word is not counted as an opening. Used by W7 and W8."""
    depth = 0
    for m in re.finditer(r'\bend\s+loop\b|\bloop\b', clean[:pos], re.I):
        depth += -1 if m.group(0).lower().startswith('end') else 1
    return max(depth, 0)


def statement_text(clean, pos):
    """The statement from pos up to its ';' (strings and comments are blanked, so a ';' in a string does not count)."""
    end = clean.find(';', pos)
    return clean[pos:end if end >= 0 else len(clean)]


# operands that bring outside input into dynamic SQL (W10): an APEX item or bind (:P1_X), V('...') / NV('...'),
# APEX_UTIL.GET_SESSION_STATE, or a parameter named p_...
INPUT_OPERAND = re.compile(r':[a-z]\w*|\bn?v\s*\(|\bapex_util\.get_session_state\s*\(|\bp_\w+', re.I)


def check_loop_and_dynamic_sql(clean, where, line_of, raw=None):
    """Rules W6-W10 (8 Dec 2026, after a look at the pllint project's rules; ideas only, no
    code copied). Called by check_common_bugs. Input: the code with strings and comments blanked (clean) and the
    original code (raw, for lint-ok comments). Output: findings.
    A W6-W10 finding that is meant (e.g. a commit per row because an outside service has already acted) is silenced
    by a comment "lint-ok W7: why" in the statement's lead-in (after the previous ';') or on its own line."""
    raw = raw if raw is not None else clean
    stored = bool(re.match(r'\s*create\b', clean, re.I))    # a stored unit: its p_ parameters come from callers

    def add(pos, rule, msg):
        # skip it when a "lint-ok <rule>" comment sits between the previous ';' and the end of this line
        a = clean.rfind(';', 0, pos) + 1
        b = raw.find('\n', pos)
        if re.search(r'lint-ok\b[^\n]*\b' + rule + r'\b', raw[a:b if b >= 0 else len(raw)], re.I):
            return
        findings.append((where, line_of(pos), rule, msg))
    # W6: UPDATE / DELETE with no WHERE changes every row. Only a statement that starts with UPDATE / DELETE (not
    #     SELECT ... FOR UPDATE, a trigger's "before update on", a MERGE's UPDATE SET, or a collection's .DELETE)
    for m in re.finditer(r'(?<![.\w$#])(update|delete)\b', clean, re.I):
        st = statement_start(clean, m.start())
        if clean[st:m.start()].strip():
            continue                                        # not the statement's first word
        stmt = statement_text(clean, m.start())
        if m.group(1).lower() == 'update' and not re.search(r'\bset\b', stmt, re.I):
            continue                                        # not an UPDATE statement (e.g. a name "update")
        flat, prev = stmt, None
        while prev != flat:                                 # a WHERE inside a subquery does not count
            prev, flat = flat, re.sub(r'\([^()]*\)', ' ', flat)
        if not re.search(r'\bwhere\b', flat, re.I):
            add(m.start(), 'W6',
                             f'{m.group(1).upper()} without WHERE changes every row of the table: add the WHERE '
                             '(or say why in a comment if every row is meant)')
    # W7: COMMIT inside a loop: slow, and a failure halfway leaves part of the work committed (ORA-01555 risk too)
    for m in re.finditer(r'\bcommit\b\s*(work\s*)?;', clean, re.I):
        if loop_depth(clean, m.start()):
            add(m.start(), 'W7',
                             'COMMIT inside a loop: commit once after the loop (or every N rows on purpose)')
    # W8: SELECT ... INTO inside a loop runs one query per row (N+1): join it into the loop's cursor instead
    for m in re.finditer(r'\bselect\b', clean, re.I):
        st = statement_start(clean, m.start())
        if clean[st:m.start()].strip() or not loop_depth(clean, m.start()):
            continue
        head = re.split(r'\bfrom\b', statement_text(clean, m.start()), maxsplit=1, flags=re.I)[0]
        if re.search(r'\binto\b', head, re.I):
            add(m.start(), 'W8',
                             'SELECT INTO inside a loop runs one query per row: join it into the loop\'s cursor')
    # W33 (28 Dec 2026, a written overview that listed every late record, found in review with real numbers of rows): a text
    #     variable of at most 4000 characters that grows by || in a loop fails with ORA-06502 once there are enough rows; with
    #     test data it never does. Read: "x := x || ..." inside a loop, and the VARCHAR2 size x is declared with. Not
    #     flagged: a loop over fixed numbers (FOR i IN 1..10), and an IF in the loop that looks at LENGTH before adding.
    for m in re.finditer(r'(?<![\w$#.:])([a-z_][\w$#]*)\s*:=\s*\1\s*\|\|', clean, re.I):
        if not loop_depth(clean, m.start()):
            continue
        d = re.search(r'(?<![\w$#.])' + re.escape(m.group(1)) + r'\s+varchar2\s*\(\s*(\d+)', clean[:m.start()], re.I)
        if not d or int(d.group(1)) > 4000:
            continue
        # the innermost loop still open here: its LOOP word, and what stands before it
        depth, at = 0, None
        for k in reversed(list(re.finditer(r'\bend\s+loop\b|\bloop\b', clean[:m.start()], re.I))):
            depth += -1 if k.group(0).lower().startswith('end') else 1
            if depth == 1:
                at = k.start()
                break
        if re.search(r'\bin\s+(?:reverse\s+)?\d+\s*\.\.\s*\d+\s*$', clean[max(0, at - 60):at], re.I):
            continue
        if re.search(r'\blengthb?\s*\(\s*' + re.escape(m.group(1)) + r'\b', clean[at:m.start()], re.I):
            continue
        add(m.start(), 'W33', f'{m.group(1)} is VARCHAR2({d.group(1)}) and grows with every row of the loop: ORA-06502 once there '
            'are enough rows. Name the first few and count the rest, or use a CLOB')
    # W38 (29 Dec 2026, an approval that hands out the next number, found in review): LOCK TABLE ... WAIT n that times out
    #     raises ORA-00054; ORA-30006 is what SELECT ... FOR UPDATE WAIT n raises. With a handler for -30006 only, the
    #     friendly message never shows. Read: LOCK TABLE ... WAIT and -30006 in the unit, and no -54 in it.
    for m in re.finditer(r'\block\s+table\b[^;]*?\bwait\s+\d+', clean, re.I):
        if re.search(r'-\s*30006\b', clean) and not re.search(r'-\s*0*54\b', clean):
            add(m.start(), 'W38', 'LOCK TABLE ... WAIT raises ORA-00054 when the wait runs out, not ORA-30006 (that is SELECT ... '
                'FOR UPDATE WAIT): handle -54 too')
            break
    # W35 (29 Dec 2026, a "may this person do it" check, found in review): "if instr(allowed_actions(...), ':APPROVE:') = 0 then
    #     raise ..." lets everybody through whose list is NULL (nothing allowed): INSTR(NULL, ...) is NULL, and NULL = 0 is not
    #     true. Read: IF / ELSIF ... INSTR whose first argument is a function call or a bind variable, compared with = 0. Not
    #     flagged: NVL / COALESCE around it or inside it, a first argument joined with || to a text, and "... is null or".
    for m in re.finditer(r'(?<![\w$#.])instr\s*\(', clean, re.I):
        args = call_args(clean, m.end() - 1)
        if args is None or not re.match(r'\)\s*=\s*0\b', clean[m.end() + len(args):]):
            continue
        # the first argument: up to the first comma outside inner brackets
        first = next((args[:i] for i, ch in enumerate(args) if ch == ',' and args[:i].count('(') == args[:i].count(')')), args)
        if '||' in first or re.match(r'\s*(?:nvl|coalesce)\s*\(', first, re.I) or not re.search(r'\(|^\s*:', first):
            continue
        before = clean[statement_start(clean, m.start()):m.start()]
        if not re.search(r'(?:^|\b)(?:if|elsif)\b(?:(?!\bthen\b).)*$', before, re.I | re.S) or re.search(r'\bis\s+null\s+or\b', before, re.I):
            continue
        add(m.start(), 'W35', 'INSTR of a value that can be NULL, compared with 0: for NULL the test is never true, so the refusal is '
            'skipped. Write nvl(instr(...), 0) = 0')
    # W9: NOT IN (subquery) returns no rows at all when the subquery returns one NULL: use NOT EXISTS
    for m in re.finditer(r'\bnot\s+in\s*\(\s*(select|with)\b', clean, re.I):
        add(m.start(), 'W9',
                         'NOT IN (SELECT ...) finds nothing if the subquery returns a NULL: use NOT EXISTS (or '
                         'filter the NULLs out in the subquery)')
    # W10: dynamic SQL built with || from outside input (an APEX item, V(), a p_ parameter): SQL injection.
    #      Read the EXECUTE IMMEDIATE / OPEN ... FOR text, and the assignments to a variable it runs
    #      (l_sql := '...' || p_x; execute immediate l_sql;). DBMS_ASSERT-wrapped operands are safe.
    pieces = []
    run_vars = set()
    for m in re.finditer(r'\b(execute\s+immediate|open\s+\w+\s+for)\b', clean, re.I):
        expr = re.split(r'\b(using|into|bulk|returning)\b', statement_text(clean, m.end()), maxsplit=1,
                        flags=re.I)[0]
        pieces.append((m.start(), expr))
        v = re.fullmatch(r'\s*\(?\s*([a-z]\w*)\s*\)?\s*', expr, re.I)
        if v:
            run_vars.add(v.group(1).lower())
    for var in run_vars:
        for m in re.finditer(r'(?<![\w.$#])' + re.escape(var) + r'\s*:=', clean, re.I):
            pieces.append((m.start(), statement_text(clean, m.end())))
    for pos, expr in pieces:
        if '||' not in expr:
            continue
        safe = re.sub(r'\b(sys\.)?dbms_assert\.\w+\s*\((?:[^()]|\([^()]*\))*\)', ' ', expr, flags=re.I)
        bad = next((b for b in INPUT_OPERAND.finditer(safe)
                    if stored or not b.group(0).lower().startswith('p_')), None)
        if bad:
            add(pos, 'W10',
                             f'dynamic SQL built with || from input ({bad.group(0).strip()}): SQL injection risk. '
                             'Pass values as binds (USING), wrap names in DBMS_ASSERT')
    check_guidelines(clean, where, line_of, raw)


def query_levels(clean):
    """Every query level of the code, as (position, text) with the brackets nested inside it blanked to spaces (same
    length, so positions stay right): each bracket group, innermost first, then each ';' statement of the top level.
    So "select * from (select a from t order by a) where rownum <= 5" gives the inner query (ORDER BY, no ROWNUM) and
    the outer one (ROWNUM, no ORDER BY) as two levels. Used by E15 and E17."""
    s, levels = clean, []
    while True:
        groups = list(re.finditer(r'\([^()]*\)', s))
        if not groups:
            break
        for g in groups:
            levels.append((g.start(), g.group(0)))
        # blank the groups just read, so their parents become innermost in the next round
        s = re.sub(r'\([^()]*\)', lambda g: ' ' * len(g.group(0)), s)
    pos = 0
    for part in s.split(';'):
        levels.append((pos, part))
        pos += len(part) + 1
    return levels


PREDEFINED_EXCEPTIONS = ('no_data_found|too_many_rows|zero_divide|value_error|invalid_number|dup_val_on_index|'
                         'cursor_already_open|invalid_cursor|login_denied|not_logged_on|program_error|storage_error|'
                         'timeout_on_resource|rowtype_mismatch|case_not_found|collection_is_null|subscript_beyond_count|'
                         'subscript_outside_limit|sys_invalid_rowid|self_is_null|access_into_null|no_data_needed')
# PL/SQL reserved words (Oracle Database PL/SQL Language Reference, "PL/SQL Reserved Words"): never a name (E21)
PLSQL_RESERVED = ('all|alter|and|any|as|asc|at|begin|between|by|case|check|clusters|cluster|colauth|columns|compress|'
                  'connect|crash|create|cursor|decimal|declare|default|desc|distinct|drop|else|end|exception|'
                  'exclusive|fetch|for|from|function|goto|grant|group|having|identified|if|in|index|indexes|insert|'
                  'intersect|into|is|like|lock|minus|mode|nocompress|not|nowait|null|of|on|option|or|order|'
                  'overlaps|procedure|public|resource|revoke|select|share|size|sql|start|subtype|tabauth|table|then|'
                  'to|type|union|unique|update|values|view|views|when|where|with')
# what follows a parameter or variable name in a declaration (E21): a mode, CONSTANT or a data type
DECL_TYPE = (r'(?:in|out|constant|number|varchar2|varchar|char|nchar|nvarchar2|pls_integer|binary_integer|integer|int|'
             r'simple_integer|natural|positive|date|timestamp|boolean|clob|blob|nclob|raw|rowid|xmltype|float|'
             r'binary_double|binary_float|sys_refcursor|[a-z_][\w$#]*(?:\.[a-z_][\w$#]*)*\s*%\s*(?:row)?type)\b')
# words that start a statement, not a declaration (W19 reads "name type;" lines in a declare section)
NOT_A_DECLARATION = {'type', 'subtype', 'cursor', 'pragma', 'procedure', 'function', 'begin', 'end', 'raise', 'return',
                     'exit', 'goto', 'open', 'close', 'fetch', 'commit', 'rollback', 'savepoint', 'null', 'execute',
                     'pipe', 'continue', 'insert', 'update', 'delete', 'merge', 'select', 'with', 'if', 'for', 'while',
                     'loop', 'case', 'declare', 'lock', 'set', 'forall', 'package', 'create', 'exception', 'when'}


# aggregate functions for E28 (an analytic use, with OVER, is not one)
AGGREGATES = {'count', 'sum', 'min', 'max', 'avg', 'listagg', 'stddev', 'variance', 'median', 'json_arrayagg',
              'json_objectagg', 'xmlagg', 'collect', 'any_value'}


def check_guidelines(clean, where, line_of, raw=None):
    """Rules E15-E20 and W11-W19 (10 Dec 2026). Each one is a guideline of the Trivadis PL/SQL & SQL
    Coding Guidelines (Apache 2.0, the rule set dbLinter checks), named by its G- number; only the ones that catch real
    bugs and that a pattern can check, our own wording and code. Called by check_loop_and_dynamic_sql.
    Input: the code with strings and comments blanked (clean), the original code (raw: literals for W11, lint-ok
    comments). Output: findings. A W finding that is meant is silenced by a "lint-ok W<n>: why" comment, as for W6."""
    raw = raw if raw is not None else clean

    def add(pos, rule, msg):
        # a W rule is skipped when a "lint-ok <rule>" comment sits between the previous ';' and the end of this line
        if rule.startswith('W'):
            a = clean.rfind(';', 0, pos) + 1
            b = raw.find('\n', pos)
            if re.search(r'lint-ok\b[^\n]*\b' + rule + r'\b', raw[a:b if b >= 0 else len(raw)], re.I):
                return
        findings.append((where, line_of(pos), rule, msg))
    levels = query_levels(clean)
    # E15 (G-3185): ROWNUM and ORDER BY in the same query level. ROWNUM is given before the rows are sorted, so
    #      "where rownum = 1 order by created desc" returns any one row, then sorts it: not the newest
    for pos, text in levels:
        if re.search(r'\bselect\b', text, re.I) and re.search(r'\border\s+by\b', text, re.I):
            m = re.search(r'\brownum\b', text, re.I)
            if m:
                add(pos + m.start(), 'E15',
                    'ROWNUM and ORDER BY in the same query: ROWNUM is taken before the sort, so the rows are not the '
                    'first ones in that order. Use FETCH FIRST n ROWS ONLY, or sort in an inner query')
    # E16 (G-2330): comparison with '' (an empty string is NULL in Oracle, so the comparison is never true).
    #      In clean an empty literal stays '' and every other literal keeps its length ('abc' -> '   ').
    #      Not ":= ''" (assignment), "=> ''" (named argument), "'' || x" (concatenation), or an UPDATE's SET list.
    for m in re.finditer(r"(?<![:<>!=^~])(=|<>|!=|\^=|~=)\s*''(?!')(?!\s*\|\|)", clean):
        if m.group(1) == '=' and in_set_list(clean, m.start()):
            continue
        add(m.start(), 'E16', f'comparison "{m.group(0)}" is never true: \'\' is NULL in Oracle. Use IS NULL / '
                              'IS NOT NULL')
    for m in re.finditer(r"(?<!')(?<!\|\|\s)''\s*(=|<>|!=|\^=|~=)(?!>)", clean):
        if not re.search(r"\|\|\s*$", clean[:m.start()]):
            add(m.start(), 'E16', 'comparison with \'\' is never true: \'\' is NULL in Oracle. Use IS NULL / '
                                  'IS NOT NULL')
    # E17 (G-3182): GROUP BY with a number ("group by 1"): Oracle 19c groups by the constant 1, not by the first
    #      column, so every row falls in one group (or ORA-00979 when the select list has other columns)
    for pos, text in levels:
        m = re.search(r'\bgroup\s+by\b(.*?)(?=\bhaving\b|\border\b|\bunion\b|\bintersect\b|\bminus\b|$)', text,
                      re.I | re.S)
        if m and any(re.fullmatch(r'\s*\d+\s*', item) for item in m.group(1).split(',')):
            add(pos + m.start(), 'E17', 'GROUP BY with a number groups by that constant, not by the column in that '
                                        'place (ORA-00979 or one group): name the columns or expressions')
    # E28 (15 Dec 2026, APP DRV_JOB_API.CHANGE_TOKEN: the driver app's refresh check failed on every call since
    #      at least 27 Nov): an aggregate (MAX, COUNT ...) and a scalar subquery "(select ...)" side by side in one
    #      select list, with no GROUP BY at that query level. Oracle refuses it with ORA-00937 not a single-group
    #      group function, whether they are separate columns or joined with ||. Not caught: an aggregate inside the
    #      subquery, a subquery inside the aggregate (both one level down), an analytic "count(*) over (...)".
    #      Fix: two SELECTs (or wrap the aggregate part in an inline view), or add the GROUP BY that is meant.
    for pos, text in levels:
        sel = re.search(r'\bselect\b', text, re.I)
        if not sel:
            continue
        frm = re.search(r'\bfrom\b', text[sel.end():], re.I)
        end = sel.end() + frm.start() if frm else len(text)
        if re.search(r'\bgroup\s+by\b', text, re.I):
            continue
        # the select list as written (nested brackets not blanked), scanned at its own bracket depth 0
        lst = clean[pos + sel.end():pos + end]
        agg = sub = None
        depth = 0
        for i, ch in enumerate(lst):
            if ch == '(':
                if depth == 0:
                    before = re.search(r'([a-z_][\w$#]*)\s*$', lst[:i], re.I)
                    if re.match(r'\(\s*select\b', lst[i:], re.I) and not (before and before.group(1).lower()
                                                                           in ('in', 'exists', 'any', 'all', 'some')):
                        sub = sub if sub is not None else i
                    elif before and before.group(1).lower() in AGGREGATES:
                        # its closing bracket: analytic when OVER follows
                        d, j = 0, i
                        while j < len(lst):
                            d += 1 if lst[j] == '(' else -1 if lst[j] == ')' else 0
                            if d == 0:
                                break
                            j += 1
                        if not re.match(r'\s*over\b', lst[j + 1:], re.I):
                            agg = agg if agg is not None else i - len(before.group(1))
                depth += 1
            elif ch == ')':
                depth -= 1
        if agg is not None and sub is not None:
            add(pos + sel.end() + min(agg, sub), 'E28',
                'an aggregate (MAX, COUNT ...) and a scalar subquery side by side in one select list with no GROUP BY: '
                'ORA-00937 not a single-group group function every time it runs. Use two SELECTs, or move the '
                'aggregate into an inline view')
    # E18 (G-5030): a user exception named like a predefined one ("no_data_found exception;") hides the real one:
    #      a WHEN NO_DATA_FOUND handler in that scope then never catches Oracle's
    for m in re.finditer(r'(?<![\w.$#])(' + PREDEFINED_EXCEPTIONS + r')\s+exception\s*;', clean, re.I):
        add(m.start(), 'E18', f'{m.group(1).upper()} declared as your own exception: it hides Oracle\'s, so its '
                              'handlers stop catching the real error. Give it its own name (e_...)')
    # E19: PRAGMA AUTONOMOUS_TRANSACTION with no COMMIT / ROLLBACK in its unit: ORA-06519 when it ends with changes
    #      open. The unit: from the pragma to the END of the procedure / function declared last before it (or to the
    #      end of the code, for a trigger or block)
    for m in re.finditer(r'\bpragma\s+autonomous_transaction\b', clean, re.I):
        owner = list(re.finditer(r'\b(?:procedure|function)\s+(\w+)', clean[:m.start()], re.I))
        end = None
        if owner:
            end = re.search(r'\bend\s+' + re.escape(owner[-1].group(1)) + r'\s*;', clean[m.end():], re.I)
        unit = clean[m.end():m.end() + end.end()] if end else clean[m.end():]
        if (re.search(r'\b(insert|update|delete|merge)\b', unit, re.I)
                and not re.search(r'\b(commit|rollback)\b', unit, re.I)):
            add(m.start(), 'E19', 'autonomous transaction that changes data without COMMIT / ROLLBACK: ORA-06519 '
                                  'when it returns. Commit (or roll back) before every exit')
    # E20 (G-4120): EXIT WHEN c%NOTFOUND right after FETCH ... BULK COLLECT ... LIMIT: the last, short batch sets
    #      %NOTFOUND, so its rows are never processed. Exit at the end of the loop, or EXIT WHEN l_rows.COUNT = 0
    for m in re.finditer(r'\bfetch\s+\w+\s+bulk\s+collect\s+into\b[^;]*\blimit\b[^;]*;\s*exit\s+when\s+\w+\s*%\s*notfound',
                         clean, re.I):
        add(m.start(), 'E20', 'EXIT WHEN %NOTFOUND straight after a BULK COLLECT ... LIMIT fetch skips the last batch: '
                              'use EXIT WHEN <collection>.COUNT = 0, or test %NOTFOUND at the end of the loop')
    # E21: a PL/SQL reserved word used as a name. Seen 11 Dec 2026 (an APEX region helper "function share (...)":
    #      PLS-00103, the region would not draw). Read: the name after FUNCTION / PROCEDURE / CURSOR / TYPE /
    #      SUBTYPE, and a parameter or variable name (after "(", ",", ";", IS / AS / DECLARE) followed by a mode,
    #      CONSTANT or a data type. Quoted names ("SHARE") are blanked with the strings, so they are not read
    for m in re.finditer(r'\b(?:function|procedure|cursor|subtype|type)\s+(' + PLSQL_RESERVED + r')\b(?!\s*(?:%|\.))',
                         clean, re.I):
        # only where a declaration starts (after ";", IS / AS / DECLARE / BEGIN, CREATE [OR REPLACE] ...), so a
        # column named TYPE in "where type in (...)" is not read as "type IN"
        prev = clean[:m.start()].rstrip()
        if prev and not prev.endswith(';') and not re.search(
                r'\b(?:is|as|declare|begin|create|replace|editionable|noneditionable|member|static|constructor|'
                r'overriding|final|instantiable)$', prev, re.I):
            continue
        # "type ... is table of", "cursor ... is select": the keyword after the name is never the name itself
        if not re.match(r'\s*(?:\(|\bis\b|\bas\b|\breturn\b|;)', clean[m.end():], re.I):
            continue
        add(m.start(1), 'E21', f'"{m.group(1).upper()}" is a PL/SQL reserved word and cannot be a name (PLS-00103): '
                               'rename it (e.g. pct_of, l_share)')
    for m in re.finditer(r'(?:[(,;]|\bis\b|\bas\b|\bdeclare\b)\s*(' + PLSQL_RESERVED + r')\s+' + DECL_TYPE
                         + r'(?=\s*(?:\(|,|\)|;|:=|\bdefault\b|\bnot\b|\bnocopy\b|\bout\b|' + DECL_TYPE + r'))',
                         clean, re.I):
        add(m.start(1), 'E21', f'"{m.group(1).upper()}" is a PL/SQL reserved word and cannot be a parameter or '
                               'variable name (PLS-00103): rename it (e.g. p_start, l_size)')
    # E22: UNISTR() gives national-character text (NVARCHAR2). Inside a CASE, or as an argument of NVL / NVL2 /
    #      COALESCE / DECODE / GREATEST / LEAST next to plain text ('Pending'), the branches have different
    #      character sets: ORA-12704 character set mismatch. Seen 12 Dec 2026 (APP gr_transcript_views_20261212_0651.sql:
    #      case when ... then 'Pending' else unistr('\200B') || ... end). Fix: to_char(unistr(...)). Read: each
    #      unistr( not wrapped in TO_CHAR / TO_CLOB / CAST, with an open CASE before it in the same statement or an
    #      enclosing bracket of one of those functions
    for m in re.finditer(r'\bunistr\s*\(', clean, re.I):
        if re.search(r'\b(?:to_char|to_clob|cast)\s*\(\s*$', clean[:m.start()], re.I):
            continue
        seg_start = clean.rfind(';', 0, m.start()) + 1
        seg = clean[seg_start:m.start()]
        # an open CASE: walk back over CASE / END pairs
        depth, in_case = 0, False
        for t in reversed(re.findall(r'\b(case|end)\b', seg, re.I)):
            if t.lower() == 'end':
                depth += 1
            elif depth:
                depth -= 1
            else:
                in_case = True
                break
        # an enclosing NVL / COALESCE / DECODE ... bracket
        in_fn, level = False, 0
        for i in range(len(seg) - 1, -1, -1):
            ch = seg[i]
            if ch == ')':
                level += 1
            elif ch == '(':
                if level:
                    level -= 1
                    continue
                if re.search(r'\b(?:nvl|nvl2|coalesce|decode|greatest|least)\s*$', seg[:i], re.I):
                    in_fn = True
                    break
        if in_case or in_fn:
            add(m.start(), 'E22', 'UNISTR() returns NVARCHAR2: next to plain text in a CASE / NVL / COALESCE / DECODE it '
                                  'fails with ORA-12704 character set mismatch. Wrap it: to_char(unistr(...))')
    # E24: a number or date placed straight after a CLOB in a || chain (l_rows := l_rows || '...' || c.id): Oracle
    #      then joins as VARCHAR2 and fails with ORA-06502 numeric or value error once the CLOB passes 32,767
    #      characters. Text, to_char(...), and a number inside a CASE or brackets are fine (tested on 19c). Seen
    #      14 Dec 2026 (APP certificate list: a certificate id in each row's button, 312 rows). Fix: to_char(x).
    #      Read: the CLOB variables / parameters the file declares, and its NUMBER / PLS_INTEGER / DATE / TIMESTAMP
    #      ones; then each assignment or RETURN whose top-level || operands (outside brackets and CASE ... END)
    #      hold one of those CLOBs, and after it a declared number / date, a record field named id / *_id /
    #      *_count, a number literal, or SYSDATE / SYSTIMESTAMP
    clob_vars = {v.lower() for v in re.findall(
        r'(?<![\w$#.])([a-z_][\w$#]*)\s+(?:in\s+out\s+|in\s+|out\s+)?(?:nocopy\s+)?clob\s*(?=;|:=|,|\)|\bdefault\b)',
        clean, re.I)}
    if clob_vars:
        num_vars = {v.lower() for v in re.findall(
            r'(?<![\w$#.])([a-z_][\w$#]*)\s+(?:in\s+out\s+|in\s+|out\s+)?(?:constant\s+)?'
            r'(?:number|pls_integer|integer|binary_integer|simple_integer|natural|positive|date|timestamp)\b'
            r'(?!\s*\.)', clean, re.I)} - clob_vars
        for m in re.finditer(r'(?:(?<![\w$#.:])[a-z_][\w$#.]*\s*:=|\breturn\b)(?!\s*;)', clean, re.I):
            end = clean.find(';', m.end())
            if end < 0:
                continue
            expr = clean[m.end():end]
            # the top-level operands of the || chain (brackets and CASE ... END count as one operand)
            ops, depth, start, i = [], 0, 0, 0
            for t in re.finditer(r'\(|\)|\bcase\b|\bend\b|\|\|', expr, re.I):
                tok = t.group(0).lower()
                if tok in ('(', 'case'):
                    depth += 1
                elif tok in (')', 'end'):
                    depth -= 1
                elif depth == 0:
                    ops.append((start, expr[start:t.start()]))
                    start = t.end()
            ops.append((start, expr[start:]))
            if len(ops) < 2:
                continue
            seen_clob = False
            for pos, op in ops:
                word = op.strip().lower()
                if not seen_clob:
                    seen_clob = word in clob_vars
                    continue
                if (word in num_vars or re.fullmatch(r'[a-z_][\w$#]*\.(?:id|[\w$#]+_id|[\w$#]+_count)', word)
                        or re.fullmatch(r'\d+(?:\.\d+)?', word) or word in ('sysdate', 'systimestamp')):
                    add(m.end() + pos + (len(op) - len(op.lstrip())), 'E24',
                        f'"{op.strip()}" (a number or date?) joined straight after a CLOB: past 32,767 characters this '
                        f'fails with ORA-06502 numeric or value error. Wrap it: to_char({op.strip()})')
                    break
    # E25: MAX() / MIN() of a LOB (select max(logo) into l_logo, l_logo a BLOB): aggregates do not take LOBs, so the
    #      statement compiles in a page region but fails when it runs with ORA-00932 inconsistent datatypes:
    #      expected - got BLOB. Seen 15 Dec 2026 (APP page 180, the Logo region: "Error during rendering of
    #      region"). Read: the BLOB / CLOB / NCLOB variables the file declares, then each SELECT ... INTO whose
    #      select items are matched to the INTO targets by position; a MAX( / MIN( item going into a LOB variable is
    #      reported. Fix: select the column itself (one row) with an exception handler for no_data_found.
    lob_vars = {v.lower() for v in re.findall(
        r'(?<![\w$#.])([a-z_][\w$#]*)\s+(?:in\s+out\s+|out\s+)?(?:nocopy\s+)?(?:blob|clob|nclob)\s*(?=;|:=|,|\)|\bdefault\b)',
        clean, re.I)}
    if lob_vars:
        for m in re.finditer(r'\bselect\b(.*?)\binto\b(.*?)\bfrom\b', clean, re.I | re.S):
            # the select items, split on top-level commas
            items, depth, start = [], 0, 0
            body = m.group(1)
            for i, ch in enumerate(body):
                if ch == '(':
                    depth += 1
                elif ch == ')':
                    depth -= 1
                elif ch == ',' and depth == 0:
                    items.append(body[start:i])
                    start = i + 1
            items.append(body[start:])
            targets = [t.strip().lower() for t in m.group(2).split(',')]
            for item, target in zip(items, targets):
                if target in lob_vars and re.match(r'\s*(?:max|min)\s*\(', item, re.I):
                    add(m.start(1) + body.find(item) + (len(item) - len(item.lstrip())), 'E25',
                        f'{item.strip()[:40]} INTO {target}: MAX / MIN do not take a BLOB / CLOB, so this fails when it '
                        f'runs with ORA-00932 inconsistent datatypes. Select the column itself (one row) and catch '
                        f'no_data_found')
    # E26: APEX_ZIP.GET_FILES returns APEX_ZIP.T_FILES, its own collection type; a variable declared as another
    #      collection (APEX_T_VARCHAR2 is the usual guess) does not compile: PLS-00382 expression is of wrong type.
    #      Seen 15 Dec 2026 (APP BZ_PRINT.LOGO_IN_TEMPLATE). Read: each "x := apex_zip.get_files(" and the type
    #      the file declares x with.
    for m in re.finditer(r'(?<![\w$#.])([a-z_][\w$#]*)\s*:=\s*apex_zip\s*\.\s*get_files\s*\(', clean, re.I):
        var = m.group(1)
        d = re.search(r'(?<![\w$#.])' + re.escape(var) + r'\s+([a-z_][\w$#]*(?:\s*\.\s*[a-z_][\w$#]*)?)\s*(?=;|:=)',
                      clean, re.I)
        if d and re.sub(r'\s+', '', d.group(1)).lower() != 'apex_zip.t_files':
            add(m.start(), 'E26', f'{var} is declared {d.group(1)}, but APEX_ZIP.GET_FILES returns APEX_ZIP.T_FILES: '
                f'PLS-00382 expression is of wrong type. Declare {var} apex_zip.t_files')
    # W31 (23 Dec 2026, a rich-text cleaner, found by a security review): DBMS_LOB.WRITEAPPEND(lob, LENGTH(x), x). LENGTH counts an
    #     emoji as one character, a CLOB as two, so the end of x is cut off: lost words, and in generated HTML a tag cut
    #     short, which made a cleaned text executable again. LENGTH2 or DBMS_LOB.APPEND counts right.
    for m in re.finditer(r'\bdbms_lob\s*\.\s*writeappend\s*\(\s*[\w$#.]+\s*,\s*length\s*\(', clean, re.I):
        add(m.start(), 'W31', 'DBMS_LOB.WRITEAPPEND with LENGTH(x): a CLOB counts an emoji as two characters, so the end of the '
            'text is cut off. Use DBMS_LOB.APPEND(lob, TO_CLOB(x)), or LENGTH2(x)')
    # E30: DBMS_LOB.SUBSTR gives a VARCHAR2 / RAW, at most 32,767 in PL/SQL; asked for a whole LOB (amount =
    #      DBMS_LOB.GETLENGTH / LENGTH of it) or a literal amount over 32,767 it fails with ORA-06502 once the LOB is
    #      longer. Seen 17 Dec 2026 (APP LICENCE_API: the base64 of a Word template, several hundred thousand
    #      characters), caught before install. Use SUBSTR(lob, n) (a CLOB stays a CLOB) or DBMS_LOB.COPY.
    for m in re.finditer(r'\bdbms_lob\s*\.\s*substr\s*\(\s*[^,()]+(?:\([^()]*\))?\s*,\s*'
                         r'(?:(?:dbms_lob\s*\.\s*getlength|length)\s*\(|(\d+)\b)', clean, re.I):
        if m.group(1) is None or int(m.group(1)) > 32767:
            add(m.start(), 'E30', 'DBMS_LOB.SUBSTR returns at most 32,767 characters / bytes: asking for the whole LOB '
                'or more fails with ORA-06502 once it is longer. Use SUBSTR(lob, start) (a CLOB stays a CLOB) or '
                'DBMS_LOB.COPY / APPEND')
    # W30 (22 Dec 2026, sign-in logs of 18 schemas, found by the security review): a header the visitor sends, cut with
    #     SUBSTR (characters), overflows a VARCHAR2(n) measured in bytes when it holds accented letters: ORA-06502, and
    #     a log writer that swallows errors then writes nothing. SUBSTRB cuts by bytes.
    for m in re.finditer(r"(?<![\w$#.])substr\s*\(\s*(?:owa_util\s*\.\s*get_cgi_env|cgi)\s*\(\s*(?=')", clean, re.I):
        name = re.match(r"'([^']*)'", raw[m.end():])
        if name and name.group(1).upper() not in ('REMOTE_ADDR', 'REQUEST_METHOD', 'SERVER_NAME', 'SERVER_PORT'):
            add(m.start(), 'W30', f'{name.group(1)} is sent by the visitor and cut with SUBSTR (characters): accented '
                'letters overflow a size in bytes (ORA-06502). Use SUBSTRB')
    # W11 (G-3195): LIKE with a literal that has no % or _ is an "=" that reads as a pattern search (a lost %?)
    for m in re.finditer(r"\blike\s+(?=')", clean, re.I):
        lit = re.match(r"'(?:[^']|'')*'", raw[m.end():])
        # a literal followed by || is only the start of the pattern ('a' || :P1_X || '%'): not read
        if lit and not re.search(r'[%_]', lit.group(0)) and not re.match(r'\s*\|\|', raw[m.end() + lit.end():]):
            add(m.start(), 'W11', f'LIKE {lit.group(0)[:30]} has no wildcard: a missing %? (or use =)')
    # W12 (G-2145): a variable assigned to itself ("x := x;") does nothing: a typo for another name?
    for m in re.finditer(r'(?<![\w.$#])(:?[a-z_][\w$#]*(?:\.[a-z_][\w$#]*)*)\s*:=\s*(:?[a-z_][\w$#]*(?:\.[a-z_][\w$#]*)*)'
                         r'\s*;', clean, re.I):
        if m.group(1).lower() == m.group(2).lower():
            add(m.start(), 'W12', f'"{m.group(0)}" assigns a variable to itself (does nothing): a typo?')
    # W13 (G-4310): GOTO
    for m in re.finditer(r'\bgoto\s+\w+', clean, re.I):
        add(m.start(), 'W13', 'GOTO: use a loop with EXIT / CONTINUE, or a procedure')
    # W14 (G-3190): NATURAL JOIN joins on every column with the same name: adding a column (e.g. CREATED_BY) to
    #      both tables silently changes the result
    for m in re.finditer(r'\bnatural\s+(?:(?:left|right|full|inner)\s+)?(?:outer\s+)?join\b', clean, re.I):
        add(m.start(), 'W14', 'NATURAL JOIN: name the join columns (JOIN ... ON / USING)')
    # W15 (G-4350): FOR i IN t.FIRST .. t.LAST fails with ORA-06502 when the collection is empty (FIRST is NULL)
    for m in re.finditer(r'\bin\s+(?:reverse\s+)?([\w$#.]+)\.first\s*\.\.\s*\1\.last\b', clean, re.I):
        add(m.start(), 'W15', f'FOR ... IN {m.group(1)}.FIRST .. {m.group(1)}.LAST fails (ORA-06502) on an empty '
                              f'collection: use 1 .. {m.group(1)}.COUNT for a dense one')
    # W16 (G-4140): SQL%ROWCOUNT / %FOUND / %NOTFOUND read after another call or COMMIT, not right after the DML:
    #      the call may run SQL of its own and COMMIT resets them, so the value is not the DML's
    for m in re.finditer(r'\bsql\s*%\s*(rowcount|found|notfound|bulk_rowcount)\b', clean, re.I):
        st = statement_start(clean, m.start())
        prev_end = clean.rfind(';', 0, st)
        if prev_end < 0:
            continue
        prev = clean[statement_start(clean, prev_end):prev_end].strip()
        word = re.match(r'(\w+)', prev)
        if not word or ':=' in prev or re.search(r'\bsql\s*%', prev, re.I):
            continue                                        # an assignment, or another read of the same attribute
        if word.group(1).lower() in ('commit', 'rollback') or (
                word.group(1).lower() not in NOT_A_DECLARATION | {'forall', 'execute', 'fetch', 'open'}
                and re.fullmatch(r'[\w$#.]+\s*(\(.*\))?', prev, re.S)):
            add(m.start(), 'W16', f'SQL%{m.group(1).upper()} read after "{prev[:30]}" instead of right after the DML: '
                                  'save it in a variable straight after the DML')
    # W17 (G-7450): RETURN NULL in a BOOLEAN function (callers test TRUE / FALSE; NULL is neither, so IF NOT f(...)
    #      does not run either branch as meant)
    for f in re.finditer(r'\bfunction\s+(\w+)\b[^;]*?\breturn\s+boolean\s+(?:is|as)\b', clean, re.I):
        end = re.search(r'\bend\s+' + re.escape(f.group(1)) + r'\s*;', clean[f.end():], re.I)
        body = clean[f.end():f.end() + end.end()] if end else clean[f.end():]
        for r in re.finditer(r'\breturn\s+null\s*;', body, re.I):
            add(f.end() + r.start(), 'W17', f'BOOLEAN function {f.group(1).upper()} returns NULL: return TRUE or '
                                            'FALSE (NULL is neither, so IF / IF NOT both skip)')
    # W18 (G-4250): the same condition twice in one IF / ELSIF chain: the second branch never runs
    chains = []                                             # one entry per open IF: [conditions, pending start]
    for m in re.finditer(r'\bend\s+if\b|\belsif\b|\bif\b|\bthen\b', clean, re.I):
        tok = m.group(0).lower()
        if tok.startswith('end'):
            if chains:
                chains.pop()
        elif tok == 'if':
            chains.append([[], m.end()])
        elif tok == 'elsif':
            if chains:
                chains[-1][1] = m.end()
        elif chains and chains[-1][1] is not None:          # the THEN that closes an IF / ELSIF condition
            # compared in the original code (raw: same positions), so 'A' and 'B' differ; clean blanks both
            cond = ' '.join(raw[chains[-1][1]:m.start()].split()).lower()
            if cond in chains[-1][0]:
                add(m.start(), 'W18', f'condition "{cond[:40]}" appears twice in one IF / ELSIF chain: the second '
                                      'branch never runs')
            chains[-1][0].append(cond)
            chains[-1][1] = None
    # W19 (G-1030): a variable, constant or exception declared and never used: dead code, or a typo in the name
    #      that is used. Read from each declare section (DECLARE, or a procedure / function header's IS / AS, up to
    #      BEGIN); a name counts as used when it appears anywhere else in the code (not as r.name, a record field)
    for sec in re.finditer(r'\bdeclare\b|\b(?:procedure|function)\s+\w+[^;]*?\b(?:is|as)\b', clean, re.I):
        begin = re.search(r'\bbegin\b', clean[sec.end():], re.I)
        if not begin:
            continue
        body = clean[sec.end():sec.end() + begin.start()]
        off = sec.end()
        for item in re.finditer(r'[^;]+;', body):
            d = re.match(r'\s*([a-z][\w$#]*)\s+(?:constant\s+)?([a-z][\w$#.]*(?:%(?:row)?type)?|exception)\b',
                         item.group(0), re.I)
            if not d or d.group(1).lower() in NOT_A_DECLARATION or d.group(2).lower() in ('is', 'as'):
                continue
            name = d.group(1)
            if len(re.findall(r'(?<![\w.$#%])' + re.escape(name) + r'(?![\w$#])', clean, re.I)) == 1:
                add(off + item.start() + d.start(1), 'W19',
                    f'{name} is declared but never used: remove it (or a typo in the name that is used?)')
    check_codescan_rules(clean, where, line_of, raw)


def handler_text(clean, pos):
    """The exception handler holding pos: from its WHEN ... THEN to the next WHEN ... THEN or END (W24)."""
    starts = list(re.finditer(r'\bwhen\b[^;]*?\bthen\b', clean[:pos], re.I))
    a = starts[-1].start() if starts else 0
    nxt = re.search(r'\bwhen\s+[\w.$#]+(?:\s+or\s+[\w.$#]+)*\s+then\b|\bend\s*[\w$#]*\s*;', clean[pos:], re.I)
    return clean[a:pos + (nxt.start() if nxt else len(clean) - pos)]


def check_codescan_rules(clean, where, line_of, raw=None):
    """Rules W20-W26 (15 Dec 2026). SQLcl 26.3's CODESCAN runs the Trivadis guidelines and Oracle's PSR performance rules;
    these are the seven it has that this lint did not, worth a warning on our code. Our own wording and patterns.
    Called by check_guidelines. Input: the code with strings and comments blanked (clean), the original (raw, for
    lint-ok comments). Output: findings. Each is a W rule, silenced by "lint-ok W<n>: why" like W6."""
    raw = raw if raw is not None else clean

    def add(pos, rule, msg):
        # skipped when a "lint-ok <rule>" comment sits between the previous ';' and the end of this line
        a = clean.rfind(';', 0, pos) + 1
        b = raw.find('\n', pos)
        if re.search(r'lint-ok\b[^\n]*\b' + rule + r'\b', raw[a:b if b >= 0 else len(raw)], re.I):
            return
        findings.append((where, line_of(pos), rule, msg))
    # W28 (19 Dec 2026, APP tax codes named "VAT 14.%"): FM drops the zeros after the decimal point but not the
    #      point itself. Read in the raw text (the mask is a string); skipped when RTRIM is right around it
    for m in re.finditer(r"\bto_char\s*\([^;']*?,\s*'fm[^']*0[.d]9+'", raw, re.I):
        if clean[m.start():m.start() + 7].lower() != 'to_char' or re.search(r'\brtrim\s*\(\s*$', raw[:m.start()], re.I):
            continue
        add(m.start(), 'W28', "TO_CHAR with an FM mask ending in 0.99 prints a whole number with a dot at the end "
                              "(14 becomes \"14.\"): write rtrim(to_char(...), '.'), or a mask ending in 0.00")
    # W20 (G-8110): SELECT COUNT(*) INTO n only to test whether a row exists (n compared with 0 or 1, used for
    #      nothing else): the count reads every matching row; EXISTS stops at the first
    #      Not a data-dictionary check (USER_ / ALL_ / DBA_ views in install scripts): those read a row or two
    decl = re.compile(r'\s+(?:constant\s+)?[a-z_][\w$#.]*(?:%(?:row)?type)?(?:\s*\([^)]*\))?\s*(?:;|:=|\bdefault\b|\bnot\b)',
                      re.I)
    for m in re.finditer(r'\bselect\s+count\s*\(\s*(?:\*|1)\s*\)\s+into\s+([a-z_][\w$#]*)\b', clean, re.I):
        if re.match(r'\s+from\s+(?:sys\.)?(?:user|all|dba|v\$|gv\$)_?', clean[m.end():], re.I):
            continue
        # FROM DUAL WHERE EXISTS (...): one row at most, and EXISTS stops at the first (1 Jan 2027)
        if re.match(r'\s+from\s+(?:sys\.)?dual\b', clean[m.end():], re.I):
            continue
        # already stops at the first row (the fix this rule suggests): ROWNUM = 1 / <= 1 / < 2, or FETCH FIRST 1 ROW
        stmt = clean[m.end():].split(';', 1)[0]
        if re.search(r'\brownum\s*(?:=\s*1|<=\s*1|<\s*2)(?!\s*[\d.])|\bfetch\s+first\s+1\s+rows?\b', stmt, re.I):
            continue
        var = re.escape(m.group(1))
        # every mention of the variable except its declaration ("l_n pls_integer;")
        uses = [u for u in re.finditer(r'(?<![\w.$#])' + var + r'(?![\w$#])', clean, re.I)
                if not decl.match(clean[u.end():])]
        tests = [u for u in uses if re.match(r'\s*(?:>\s*0|>=\s*1|=\s*0|<\s*1|<>\s*0|!=\s*0|\^=\s*0)(?!\s*[\d.])',
                                             clean[u.end():])]
        # only the INTO and existence tests: nothing else reads the count
        if tests and len(uses) == 1 + len(tests):
            add(m.start(), 'W20', f'COUNT(*) INTO {m.group(1)} only to test whether a row exists: it counts every '
                                  'matching row. Use "select count(*) ... where ... and rownum = 1" or an EXISTS query')
    # W21 (G-3145): SELECT * from a table or view in code: a new column changes what the code gets (a SELECT * INTO a
    #      record of other columns fails, a cursor's record grows). Not: an EXISTS subquery, FROM (subquery), FROM
    #      TABLE(...) / JSON_TABLE / XMLTABLE, FROM DUAL, t.* in a select list with other columns, or SELECT * INTO
    #      one record (a %ROWTYPE record follows the table's columns by itself)
    for m in re.finditer(r'\bselect\s+(?:distinct\s+)?\*\s*(?!into\s+[\w$#.:]+\s+from\b)(?:into\b[^;]*?)?\bfrom\s+'
                         r'([\w$#.\"]+|\()', clean, re.I):
        src = m.group(1).lower()
        if src == '(' or src in ('table', 'json_table', 'xmltable', 'dual', 'sys.dual'):
            continue
        if re.search(r'\bexists\s*\(\s*$', clean[:m.start()], re.I):
            continue
        add(m.start(), 'W21', f'SELECT * from {m.group(1)}: name the columns the code uses (a new column in the '
                              'table changes the result)')
    # W22 (G-4130): an explicit cursor opened and never closed in this code: it stays open until the session ends
    #      (ORA-01000 maximum open cursors). Not a REF CURSOR handed back: an OUT parameter or a RETURN value
    for m in re.finditer(r'(?<![\w.$#])open\s+([a-z_][\w$#]*)\b', clean, re.I):
        name = re.escape(m.group(1))
        if re.search(r'(?<![\w.$#])close\s+' + name + r'\b', clean, re.I):
            continue
        if (re.search(r'(?<![\w.$#])' + name + r'\s+(?:in\s+)?out\b', clean, re.I)
                or re.search(r'\breturn\s+' + name + r'\s*;', clean, re.I)
                or re.search(r'(?<![\w.$#:])' + name + r'\s*=>', clean, re.I)):
            continue
        add(m.start(), 'W22', f'cursor {m.group(1)} is opened but never closed: CLOSE it after the loop and in the '
                              'exception handler (or use a cursor FOR loop)')
    # W23 (G-7330): an OUT parameter the procedure / function never mentions in its body: the caller gets NULL
    for f in re.finditer(r'\b(procedure|function)\s+([a-z_][\w$#]*)\s*\(', clean, re.I):
        params = call_args(clean, f.end() - 1)
        after = clean[f.end() - 1 + len(params) + 2:]
        hdr = re.match(r'[^;]*?\b(is|as)\b', after, re.I)
        if not hdr or re.search(r'\blanguage\b', after[:hdr.end()], re.I):
            continue                                        # a spec (no body) or an external routine
        end = re.search(r'\bend\s+' + re.escape(f.group(2)) + r'\s*;', after, re.I)
        body = after[hdr.end():end.start() if end else len(after)]
        # "name OUT type" only: in "name IN OUT type" the word after the name is IN, so it does not match
        for p in re.finditer(r'(?:^|,)\s*([a-z_][\w$#]*)\s+out\b', params, re.I):
            if not re.search(r'(?<![\w.$#])' + re.escape(p.group(1)) + r'(?![\w$#])', body, re.I):
                add(f.start(), 'W23', f'OUT parameter {p.group(1)} of {f.group(2).upper()} is never set: the caller '
                                      'always gets NULL. Assign it on every path (or make it IN)')
    # W24 (G-5080): an exception handler that logs SQLERRM / FORMAT_ERROR_STACK without FORMAT_ERROR_BACKTRACE: the
    #      log says what failed but not on which line. Only handlers that log (an INSERT, a *log* call, APEX_DEBUG)
    for m in re.finditer(r'\b(sqlerrm|(?:sys\.)?dbms_utility\.format_error_stack)\b', clean, re.I):
        h = handler_text(clean, m.start())
        if not re.match(r'\s*when\b', h, re.I):
            continue                                        # not in an exception handler
        if re.search(r'format_error_backtrace|utl_call_stack', h, re.I):
            continue
        if re.search(r'\binsert\b|\b[\w$#.]*log[\w$#]*\s*[.(]|\bapex_debug\.', h, re.I):
            add(m.start(), 'W24', f'{m.group(1).upper()} logged without DBMS_UTILITY.FORMAT_ERROR_BACKTRACE: add the '
                                  'backtrace so the log shows the line that failed')
    # W25 (G-7810): SELECT SYSDATE / SYSTIMESTAMP / seq.NEXTVAL INTO x FROM DUAL: a round trip to the SQL engine for
    #      what PL/SQL can assign directly (x := sysdate; x := seq.nextval;)
    for m in re.finditer(r'\bselect\s+(sysdate|systimestamp|current_date|current_timestamp|localtimestamp|'
                         r'[\w$#.]+\.(?:nextval|currval))\s+into\s+[\w$#.:]+\s+from\s+(?:sys\.)?dual\b', clean, re.I):
        add(m.start(), 'W25', f'SELECT {m.group(1).upper()} INTO ... FROM DUAL: assign it directly '
                              f'(x := {m.group(1).lower()};)')
    # W26 (PSR-105): a function on a column in a WHERE / ON condition (trunc(created) = ..., upper(name) = ...): no
    #      index on the column can be used, every row is read. Kept to the cases that hurt (a first version with NVL and
    #      every UPPER / LOWER gave ~700 hits on small lookup tables and Y/N flags): TRUNC / TO_CHAR around a plain
    #      column (a date range is the fix), and UPPER / LOWER around a column matched against an input (a bind :X, a
    #      p_ parameter, or UPPER(:x)): a login or e-mail lookup. Not a variable l_ / p_ / g_ / c_
    for m in re.finditer(r'\b(where|and|on)\s+(trunc|to_char|upper|lower)\s*\(\s*((?:[a-z_][\w$#]*\.)?'
                         r'([a-z_][\w$#]*))\s*(?:,[^()]*)?\)\s*(=|<>|!=|>=|<=|>|<|\bbetween\b|\bin\b|\blike\b)',
                         clean, re.I):
        col = m.group(4).lower()
        if m.group(2).lower() in ('upper', 'lower') and not re.match(
                r'\s*(?:(?:upper|lower|trim)\s*\(\s*)*(?::[a-z]\w*|p_\w+|v\s*\()', clean[m.end():], re.I):
            continue
        if (re.match(r'(?:l|p|g|c|v|gc|lc)_', col) or col in ('sysdate', 'systimestamp', 'current_date', 'user',
                                                              'current_timestamp', 'localtimestamp', 'null')
                or not in_sql_statement(clean, m.start())):
            continue
        if re.search(r'\bfrom\s+(?:sys\.)?dual\b', statement_text(clean, statement_start(clean, m.start())), re.I):
            continue
        fn = m.group(2).lower()
        fix = {'trunc': 'compare the bare column: col >= trunc(:d) and col < trunc(:d) + 1',
               'to_char': 'compare the bare column with a date range instead of its text'}.get(
                   fn, f'store the column in one case, or add a function-based index on {fn}({m.group(3)})')
        add(m.start(2), 'W26', f'{fn.upper()}({m.group(3)}) in a condition: an index on {m.group(3)} cannot be used, so '
                               f'every row is read. On a big table, {fix}')


def lint_object_file(path, text):
    """PL/SQL units of an object script: CREATE ... units and anonymous blocks, each up to its '/' line."""
    def line_at(p):
        return text.count('\n', 0, p) + 1
    covered = 0
    # E3 needs each package's public functions: the specs in this file (a body whose spec is elsewhere is not checked)
    public = {}
    for m in re.finditer(r'(?is)^[ \t]*create\s+or\s+replace\s+(?:editionable\s+)?package\s+(?!body\b)(?:"?\w+"?\.)?"?(\w+)"?'
                         r'(.*?)^\s*/\s*$', text, re.M):
        public[m.group(1).lower()] = {n.lower() for n in re.findall(r'\bfunction\s+(\w+)', m.group(2), re.I)}
    # (28 Dec 2026: a kit with its specs in one file and each body in its own had a private function in SQL, not seen) the
    # spec in another .sql file of the same folder, when exactly one file there has it
    for body in {b.lower() for b in re.findall(r'(?im)^[ \t]*create\s+or\s+replace\s+(?:editionable\s+)?package\s+body\s+'
                                               r'(?:"?\w+"?\.)?"?(\w+)', text)} - set(public):
        specs = []
        for other in (path.parent.glob('*.sql') if path.parent.is_dir() else ()):
            if other.name == path.name or other.stat().st_size > 2_000_000:
                continue
            other_text = other.read_text(encoding='utf-8', errors='replace')
            m = re.search(r'(?is)^[ \t]*create\s+or\s+replace\s+(?:editionable\s+)?package\s+(?:"?\w+"?\.)?"?' + body
                          + r'"?\s(.*?)^\s*/\s*$', other_text, re.M)
            if m:
                specs.append({n.lower() for n in re.findall(r'\bfunction\s+(\w+)', m.group(1), re.I)})
        if len(specs) == 1:
            public[body] = specs[0]
    # top-level units only: CREATE ... or an anonymous block starting in column 1 (inner BEGINs are indented).
    # CREATE may be indented: DBMS_METADATA.GET_DDL writes "  CREATE OR REPLACE EDITIONABLE ...", which was read from
    # the unit's column-1 BEGIN instead, so "END P_NOTIFY;" was a false E2 (4 Dec 2026)
    for m in re.finditer(r'(?im)^(?:[ \t]*create\s+or\s+replace\s+(?:editionable\s+)?(?:package\s+body|procedure|function|trigger)\b'
                         r'|declare\b|begin\b)', text):
        if m.start() < covered:
            continue                                        # inside a unit already read (e.g. a trigger's BEGIN)
        end = re.search(r'(?m)^\s*/\s*$', text[m.start():])
        unit = text[m.start(): m.start() + (end.start() if end else len(text) - m.start())]
        base = m.start()
        covered = base + len(unit)
        private = ()
        body = re.match(r'(?is)create\s+or\s+replace\s+(?:editionable\s+)?package\s+body\s+(?:"?\w+"?\.)?"?(\w+)', unit)
        if body and body.group(1).lower() in public:
            private = {n.lower() for n in re.findall(r'\bfunction\s+(\w+)', unit, re.I)} - public[body.group(1).lower()]
        check_plsql(unit, str(path), lambda p, base=base: line_at(base + p), private)
    # E27 (15 Dec 2026, APP 25_bz_recurring.sql: table BZ_RECURRING, then package BZ_RECURRING, ORA-00955 name is
    #     already used by an existing object): tables, views, sequences, synonyms, packages, procedures, functions,
    #     types and materialized views share one namespace per schema, so one name may be only one of them. Read: every
    #     CREATE of those kinds in the file, inside strings too (a table made by EXECUTE IMMEDIATE), comments left out;
    #     the same name with two kinds is flagged at its second CREATE. A package and its body are one object; the same
    #     kind twice (CREATE OR REPLACE again) is not a clash.
    no_comments = re.sub(r'--[^\n]*', '', text)
    no_comments = re.sub(r'/\*.*?\*/', lambda c: re.sub(r'[^\n]', ' ', c.group(0)), no_comments, flags=re.S)
    kinds = {}
    for m in re.finditer(r'(?i)\bcreate\s+(?:or\s+replace\s+)?(?:(?:no)?force\s+)?(?:editionable\s+|noneditionable\s+)?'
                         r'(?:global\s+temporary\s+|public\s+)?(table|view|sequence|synonym|package(?!\s+body\b)|procedure|'
                         r'function|type(?!\s+body\b)|materialized\s+view)\s+(?:"?\w+"?\.)?"?([a-z][\w$#]*)"?', no_comments):
        kind = re.sub(r'\s+', ' ', m.group(1)).lower()
        name = m.group(2).lower()
        if name in kinds and kinds[name] != kind:
            findings.append((str(path), line_at(m.start()), 'E27',
                             f'{name.upper()} is created as a {kinds[name]} and as a {kind} in this script: they share '
                             f'one namespace, so the second fails with ORA-00955 name is already used by an existing '
                             f'object. Give one of them another name'))
        kinds.setdefault(name, kind)
    # E31 (22 Dec 2026, TURNSTILE_API: a generator reworded a comment and one of its lines lost the "--", so the package
    #     body stopped with PLS-00103 at install). Read: a line with no -- of its own, directly between two comment
    #     lines, that reads as a sentence: a full stop, a space and a capital outside quotes, and none of ; := ( ) =.
    rows = text.split('\n')
    for i in range(1, len(rows) - 1):
        row = rows[i].strip()
        if (rows[i - 1].lstrip().startswith('--') and rows[i + 1].lstrip().startswith('--')
                and re.match(r'[A-Za-z]', row) and not re.search(r"[;()='|]|--", row)
                and not re.match(r'(?i)(?:prompt|rem|remark)\b', row) and re.search(r'\w\. [A-Z]', row)):
            findings.append((str(path), i + 1, 'E31',
                             f'"{row[:50]}" stands between two comment lines and reads as text: it lost its --, so the '
                             f'unit does not compile (PLS-00103)'))
    # W27 (18 Dec 2026, a trigger on a contracts table, caught in review): a script that checks USER_ERRORS after creating a
    #     trigger stops when it did not compile, but the invalid trigger stays enabled, and every insert / update /
    #     delete on its table fails with ORA-04098 until someone fixes it. Only such scripts, and only a trigger on a
    #     table that this script does not create (a new table has no users yet).
    if re.search(r'(?i)\buser_errors\b', no_comments):
        new_tables = {n for n, kind in kinds.items() if kind == 'table'}
        for m in re.finditer(r'(?is)^[ \t]*create\s+or\s+replace\s+(?:(?:non)?editionable\s+)?trigger\s+(?:"?\w+"?\.)?'
                             r'"?([\w$#]+)"?(.*?)\b(?:declare|begin|compound\s+trigger)\b', no_comments, re.M):
            on = re.search(r'(?i)\bon\s+(?:"?\w+"?\.)?"?([\w$#]+)', m.group(2))
            if (not on or on.group(1).lower() in new_tables | {'schema', 'database'}
                    or re.search(r'(?i)\bdisable\b', m.group(2))):
                continue
            line = no_comments.count('\n', 0, m.start()) + 1
            if re.search(r'(?i)lint-ok\s+W27\b', '\n'.join(text.split('\n')[max(0, line - 4):line + 1])):
                continue
            findings.append((str(path), line, 'W27',
                             f'trigger {m.group(1).upper()} is created enabled: if it does not compile, every change to '
                             f'{on.group(1).upper()} fails with ORA-04098. Add DISABLE before WHEN / DECLARE / BEGIN, '
                             f'check USER_ERRORS, then ALTER TRIGGER ... ENABLE'))
    # W29 (20 Dec 2026, company-link triggers, caught in review): CREATE OR REPLACE TRIGGER ... DISABLE switches off a
    #     trigger that was working. In a script meant to be run again, an error raised between the last such trigger and
    #     the first ENABLE leaves them all off, silently. Only scripts that say "run again" in a comment.
    if re.search(r'(?i)\brun\s+(?:it\s+)?again\b', text):
        made = [m for m in re.finditer(r'(?is)^[ \t]*create\s+or\s+replace\s+(?:(?:non)?editionable\s+)?trigger\s+'
                                       r'(?:"?\w+"?\.)?"?([\w$#]+)"?(.*?)\b(?:declare|begin|compound\s+trigger)\b',
                                       no_comments, re.M) if re.search(r'(?i)\bdisable\b', m.group(2))]
        if made:
            rest = no_comments[made[-1].end():]
            on_again = re.search(r"(?is)\balter\s+trigger\b[^;]*?\benable\b", rest)
            # the trigger's own body may raise: look only after its end (the first "/" on a line of its own)
            body_end = re.search(r'(?m)^/[ \t]*$', rest)
            between = rest[body_end.end() if body_end else 0: on_again.start() if on_again else len(rest)]
            line = no_comments.count('\n', 0, made[0].start()) + 1
            meant = re.search(r'(?i)lint-ok\s+W29\b', '\n'.join(text.split('\n')[max(0, line - 4):line + 1]))
            if re.search(r'(?i)\braise(?:_application_error)?\b', between) and not meant:
                findings.append((str(path), line, 'W29',
                                 f'trigger {made[0].group(1).upper()} is made DISABLED and the script can stop with an '
                                 f'error before it is enabled: run again on a working schema, that leaves it off. Enable '
                                 f'the triggers that are VALID first, then check USER_ERRORS and raise'))
    # W34 (28 Dec 2026, an install check, found in review): "alter package x compile" run with EXECUTE IMMEDIATE raises
    #     ORA-24344 when the unit has errors, so the script stops before it lists them. Fine when the file handles -24344 or
    #     has a WHEN OTHERS after the statement in the same block.
    for m in re.finditer(r"(?is)\bexecute\s+immediate\s+'\s*alter\s+(?:package|procedure|function|trigger|view|type)\b[^;]*?"
                         r"\bcompile\b[^;]*;(.{0,400})", no_comments):
        line = no_comments.count('\n', 0, m.start()) + 1
        if (re.search(r'-\s*24344', no_comments) or re.search(r'(?i)\bwhen\s+others\b', m.group(1))
                or re.search(r'(?i)lint-ok\s+W34\b', '\n'.join(text.split('\n')[max(0, line - 4):line + 1]))):
            continue
        findings.append((str(path), line, 'W34',
                         "ALTER ... COMPILE of a unit with errors raises ORA-24344 and stops here: handle -24344, then list "
                         "USER_ERRORS"))
        break
    # W36 (29 Dec 2026, the upgrade from APEX 24.2 to 26.1): the ATTRIBUTE_nn columns of these APEX views are NULL in every row
    #     from 26.1; the values are in the JSON column ATTRIBUTES under names. Code that reads them stays valid and finds
    #     nothing. Read: one statement (between two ';') that names such a view and a bare or aliased ATTRIBUTE_nn, and not
    #     the column ATTRIBUTES. One finding per file: the first one.
    for m in re.finditer(r'(?i)\bapex_(?:application_auth(?:orization)?|appl_plugin_settings|application_page_(?:proc|da_acts))\b', no_comments):
        a, b = no_comments.rfind(';', 0, m.start()) + 1, no_comments.find(';', m.end())
        stmt = no_comments[a:b if b > 0 else len(no_comments)]
        line = no_comments.count('\n', 0, m.start()) + 1
        if (not re.search(r'(?i)(?<![\w.:$])(?:[a-z]\w*\.)?attribute_\d\d\b(?!\s*=>)', stmt) or re.search(r'(?i)\battributes\b', stmt)
                or re.search(r'(?i)lint-ok\s+W36\b', '\n'.join(text.split('\n')[max(0, line - 4):line + 1]))):
            continue
        findings.append((str(path), line, 'W36',
                         f'{m.group(0).upper()}: its ATTRIBUTE_nn columns are empty from APEX 26.1 on, without an error. Read '
                         f"json_value(attributes, '$.name'), in one view of your own that the rest of the code uses"))
        break
    # W37 (29 Dec 2026, the same upgrade): a stored unit that adds an APEX component as a small import, with the release
    #     written in it. APEX takes only components of its own release, so after an upgrade the call is refused. Install
    #     scripts and page files are made for one release and are not flagged: only code inside CREATE PACKAGE BODY /
    #     PROCEDURE / FUNCTION, up to its '/'.
    for m in re.finditer(r'(?is)\bcreate\s+(?:or\s+replace\s+)?(?:(?:non)?editionable\s+)?(?:package\s+body|procedure|function)\b.*?(?=\n/[ \t]*(?:\n|$)|\Z)', no_comments):
        x = re.search(r"(?is)\bwwv_flow_imp\s*\.\s*(?:import|component)_begin\s*\([^;]*?'20\d\d\.\d\d\.\d\d'", m.group(0))
        if x:
            line = no_comments.count('\n', 0, m.start() + x.start()) + 1
            if not re.search(r'(?i)lint-ok\s+W37\b', '\n'.join(text.split('\n')[max(0, line - 4):line + 1])):
                findings.append((str(path), line, 'W37',
                                 'an APEX release written into stored code: after the next upgrade APEX refuses this import. Take '
                                 'API_COMPATIBILITY and VERSION_NO from APEX_RELEASE'))
                break
    # W39 (29 Dec 2026, PKG_CONTRACT_FINALIZE, found in review): "[^0-9]*( and ([0-9]+))?" on "20% and 30%": the greedy class runs
    #     up to the next digit, over " and ", and as the group is optional nothing makes it step back: the group is always empty.
    #     Read: a line with a REGEXP_ call or a pattern, its literals joined where a variable stands between them; a negated class
    #     with a greedy * or + right before an optional group that starts with a character the class takes.
    for n, row in enumerate(no_comments.split('\n'), 1):
        if '[^' not in row or ')?' not in row:
            continue
        joined = re.sub(r"'\s*\|\|\s*[\w.$#]+\s*\|\|\s*'", '0', row)
        for m in re.finditer(r'\[\^([^\]]+)\][*+](?!\?)\(([^()|\[\\.*+?])', joined):
            depth, at = 1, m.end() - 1
            while depth and at < len(joined):
                depth += {'(': 1, ')': -1}.get(joined[at], 0)
                at += 1
            taken = re.sub(r'(.)-(.)', lambda r: ''.join(map(chr, range(ord(r[1]), ord(r[2]) + 1))), m.group(1))
            if joined[at:at + 1] == '?' and m.group(2) not in taken and not re.search(
                    r'(?i)lint-ok\s+W39\b', '\n'.join(text.split('\n')[max(0, n - 4):n + 1])):
                findings.append((str(path), n, 'W39',
                                 f'the pattern [^{m.group(1)}]* takes the first character of the optional group after it, so that group never '
                                 'matches. Leave that character out of the class too, e.g. [^0-9 ]*( and ...)?'))
                break
    # W40 (31 Dec 2026, a nightly purge job, found in review): without a start_date the Scheduler takes the session's time zone
    #     for BYHOUR, so the same script runs the job at another hour when somebody else installs it.
    #     Read: CREATE_JOB( ... ); with BYHOUR in it and neither start_date nor a schedule_name.
    for m in re.finditer(r'(?is)\bdbms_scheduler\s*\.\s*create_job\s*\(.*?\)\s*;', no_comments):
        line = no_comments.count('\n', 0, m.start()) + 1
        if (not re.search(r'(?i)\bbyhour\b', m.group(0)) or re.search(r'(?i)\b(?:start_date|schedule_name)\b', m.group(0)) or
                re.search(r'(?i)lint-ok\s+W40\b', '\n'.join(text.split('\n')[max(0, line - 4):line + 1]))):
            continue
        findings.append((str(path), line, 'W40',
                         "BYHOUR without a start_date: the hour follows the time zone of the session that installs the job. Add "
                         "start_date => systimestamp at time zone '<zone>'"))
    # W42 (1 Jan 2027, two object scripts in one administrator job, found in review): CURRENT_SCHEMA stays after the script; a later
    #     script with unqualified names then makes its objects in the wrong schema, without an error. Set back = a second statement.
    found = list(re.finditer(r'(?i)\balter\s+session\s+set\s+current_schema\b', text))
    plain = [m for m in re.finditer(r'(?i)^\s*alter\s+session\s+set\s+current_schema\b', no_comments, re.M)]
    if len(plain) == 1 and len(found) == 1:
        line = no_comments.count('\n', 0, plain[0].end()) + 1
        if not re.search(r'(?i)lint-ok\s+W42\b', '\n'.join(text.split('\n')[max(0, line - 4):line + 1])):
            findings.append((str(path), line, 'W42',
                             "CURRENT_SCHEMA is never set back: the next script in this connection works in that schema. End with  begin execute "
                             "immediate 'alter session set current_schema = ' || dbms_assert.enquote_name(user, false); end;"))
    # W43 (1 Jan 2027, a test script, found in review; L89 of apex-page-gen): a page import earlier in the connection leaves APEX open
    #     without a session, and every right is then refused. Read: CREATE_SESSION with no reset of the package state before it.
    m = re.search(r'(?i)\bapex_session\s*\.\s*create_session\b', no_comments)
    if m and re.search(r'(?im)^\s*(?:declare|begin)\b', no_comments[:m.start()]) and not re.search(r'(?i)\bcreate\s+(?:or\s+replace\s+)?package\b', no_comments) \
            and not re.search(r'(?i)modify_package_state|reset_package', no_comments[:m.start()]):
        line = no_comments.count('\n', 0, m.start()) + 1
        if not re.search(r'(?i)lint-ok\s+W43\b', '\n'.join(text.split('\n')[max(0, line - 4):line + 1])):
            findings.append((str(path), line, 'W43',
                             "a page import earlier in this connection makes every right look refused: start the script with  exec "
                             "dbms_session.modify_package_state(dbms_session.reinitialize)"))
    # W47 (1 Jan 2027, a removal script, found in review): the APEX views are empty for a login that may not see the workspace, so "no page calls
    #     it" can mean "I see no page". Read: a DROP built as text, an APEX_APPLICATION_<part> view, and APEX_APPLICATIONS nowhere.
    m = re.search(r'(?i)\bapex_application_(?:page|lov|list|process|item|computation|build|auth)\w*', no_comments)
    if m and re.search(r"(?i)'\s*drop\s", no_comments) and not re.search(r'(?i)\bapex_applications\b', no_comments):
        line = no_comments.count('\n', 0, m.start()) + 1
        if not re.search(r'(?i)lint-ok\s+W47\b', '\n'.join(text.split('\n')[max(0, line - 4):line + 1])):
            findings.append((str(path), line, 'W47', 'the APEX views are empty for a login that may not see the app: first check that APEX_APPLICATIONS shows it, then trust a count of 0'))
    # W46 (1 Jan 2027, a clean-up, found in review: 33 of 87 objects marked INVALID worked): read: a DROP built as text, the status INVALID
    #     in the same script, and no ALTER ... COMPILE, UTL_RECOMP or DBMS_UTILITY.COMPILE_SCHEMA.
    m = re.search(r"(?i)'\s*drop\s", no_comments)
    if m and re.search(r"(?i)'INVALID'", no_comments) and not re.search(r'(?i)\bcompile\b|utl_recomp|compile_schema', no_comments):
        line = no_comments.count('\n', 0, m.start()) + 1
        if not re.search(r'(?i)lint-ok\s+W46\b', '\n'.join(text.split('\n')[max(0, line - 4):line + 1])):
            findings.append((str(path), line, 'W46', 'INVALID can mean "not used since its table changed": compile the object first, and drop it only when it is still INVALID'))
    # W45 (1 Jan 2027, a guard against overwriting a newer live package, found in review): the script replaces header and body but checks
    #     only the body, so a change made live in the header alone is lost. Read: ALL_SOURCE with 'PACKAGE BODY' and never 'PACKAGE'.
    if (re.search(r'(?i)\b(?:all|user|dba)_source\b', no_comments) and re.search(r"(?i)'PACKAGE BODY'", no_comments) and not re.search(r"(?i)'PACKAGE'", no_comments)
            and re.search(r'(?im)^\s*create\s+(?:or\s+replace\s+)?(?:editionable\s+)?package\s+(?!body\b)', no_comments)
            and re.search(r'(?i)raise_application_error', no_comments[:re.search(r'(?im)^\s*create\s+(?:or\s+replace\s+)?(?:editionable\s+)?package\b', no_comments).start()])):
        line = no_comments.count('\n', 0, re.search(r"(?i)'PACKAGE BODY'", no_comments).start()) + 1
        if not re.search(r'(?i)lint-ok\s+W45\b', '\n'.join(text.split('\n')[max(0, line - 4):line + 1])):
            findings.append((str(path), line, 'W45', "only the live PACKAGE BODY is compared, but the script replaces the header too: compare type = 'PACKAGE' as well"))
    # W44 (1 Jan 2027, the same test script, seen live): APEX remembers the result of an authorization in the connection, also over a new
    #     CREATE_SESSION. Read: rights are asked, sessions are opened more than once (two calls, or one inside a local procedure or loop).
    made = list(re.finditer(r'(?i)\bapex_session\s*\.\s*create_session\b', no_comments))
    if made and not re.search(r'(?i)\breset_cache\b', no_comments) and re.search(r'(?i)\bis_authorized\b|\bis_component_used\b|\bcheck_submit\b|\bhas_role\b', no_comments) \
            and (len(made) > 1 or re.search(r'(?is)\b(?:procedure|for)\b[^;]*?\b(?:is|loop)\b', no_comments[:made[0].start()])) \
            and not re.search(r'(?i)\bcreate\s+(?:or\s+replace\s+)?package\b', no_comments):
        line = no_comments.count('\n', 0, made[0].start()) + 1
        if not re.search(r'(?i)lint-ok\s+W44\b', '\n'.join(text.split('\n')[max(0, line - 4):line + 1])):
            findings.append((str(path), line, 'W44',
                             "APEX remembers rights in this connection: the next user gets the last one's answers. Call "
                             "apex_authorization.reset_cache right after create_session"))
    # W41 (1 Jan 2027, a package script made to run as the administrator too): ALTER SESSION SET CURRENT_SCHEMA changes where
    #     objects are made, but USER_ERRORS / USER_OBJECTS keep showing the login's own. The check after the install then finds
    #     nothing, and a package that does not compile passes as installed.
    if re.search(r'(?i)\balter\s+session\s+set\s+current_schema\b', no_comments):
        for m in re.finditer(r'(?i)\bfrom\s+user_(?:errors|objects)\b', no_comments):
            line = no_comments.count('\n', 0, m.start()) + 1
            if re.search(r'(?i)lint-ok\s+W41\b', '\n'.join(text.split('\n')[max(0, line - 4):line + 1])):
                continue
            findings.append((str(path), line, 'W41',
                             "the script sets CURRENT_SCHEMA, but USER_ERRORS / USER_OBJECTS show the login's own objects: a package that "
                             "does not compile passes. Read ALL_ERRORS / ALL_OBJECTS with owner = '<SCHEMA>'"))
            break
    # W32 (28 Dec 2026, a trigger's install script, found in review): USER_ERRORS also lists compiler warnings (PLW-...)
    #     when the session has PLSQL_WARNINGS on. A script that counts its rows and raises then stops on valid code, and a
    #     trigger made DISABLED stays off. Read: SELECT COUNT(...) ... FROM USER_ERRORS up to its ';' without ATTRIBUTE,
    #     in a script that raises. One finding per script: the first one.
    if re.search(r'(?i)\braise(?:_application_error)?\b', no_comments):
        for m in re.finditer(r'(?is)\bselect\s+count\s*\([^;]*?\bfrom\s+(?:user|all|dba)_errors\b[^;]*', no_comments):
            line = no_comments.count('\n', 0, m.start()) + 1
            if (re.search(r'(?i)\battribute\b', m.group(0)) or
                    re.search(r'(?i)lint-ok\s+W32\b', '\n'.join(text.split('\n')[max(0, line - 4):line + 1]))):
                continue
            findings.append((str(path), line, 'W32',
                             "USER_ERRORS also holds compiler warnings: counted without attribute = 'ERROR', a warning "
                             "stops the install of code that compiled. Add  and attribute = 'ERROR'"))
            break
    # E29 (17 Dec 2026, APP LICENCE_API.SET_TEMPLATE: "update registration set licence_template = case when p_code =
    #     default_template(p_registration_id) ...", and DEFAULT_TEMPLATE selects from REGISTRATION: ORA-04091 table
    #     APP.REGISTRATION is mutating, trigger/function may not see it, on every call from page 41). A PL/SQL function
    #     called from a DML statement may not read the table that statement changes. Read: the functions defined in this
    #     file and the tables each one reads (FROM / JOIN, also through the other functions it calls here), then every
    #     UPDATE / DELETE / INSERT / MERGE up to its ';': a call to one of them that reads the target table is flagged.
    # (line numbers counted in the text without comments: removing a comment keeps its line break)
    check_mutating(no_comments, str(path), lambda p: no_comments.count('\n', 0, p) + 1)
    # views (12 Dec 2026): a CREATE VIEW up to its ';' at a line end is SQL, so only the SQL rules can find something
    # in it (e.g. E22, ORA-12704 in a view's CASE); before, views were never read
    for m in re.finditer(r'(?im)^[ \t]*create\s+(?:or\s+replace\s+)?(?:(?:no)?force\s+)?(?:editionable\s+)?view\b', text):
        end = re.search(r';[ \t]*$', text[m.start():], re.M)
        unit = text[m.start(): m.start() + (end.end() if end else len(text) - m.start())]
        check_plsql(unit, str(path), lambda p, base=m.start(): line_at(base + p))


def check_mutating(text, where, line_at):
    """E29: a function of this file that reads table T, called inside DML on T (ORA-04091 at run time).
    text: the script with comments blanked (positions kept); where / line_at: for the findings."""
    # 1. each function body (FUNCTION name ... IS / AS ... END name;) and the tables it reads
    reads, calls = {}, {}
    for m in re.finditer(r'(?is)\bfunction\s+(\w+)\b[^;]*?\breturn\b[^;]*?\b(?:is|as)\b', text):
        name = m.group(1).lower()
        end = re.search(r'(?is)\bend\s+' + re.escape(m.group(1)) + r'\s*;', text[m.end():])
        if not end:
            continue
        body = text[m.end(): m.end() + end.start()]
        reads.setdefault(name, set()).update(t.lower() for t in re.findall(r'(?i)\b(?:from|join)\s+(?:\w+\.)?(\w+)', body))
        calls.setdefault(name, set()).update(c.lower() for c in re.findall(r'(?i)\b(\w+)\s*\(', body))
    # 2. through the functions each one calls here (until nothing more is added)
    changed = True
    while changed:
        changed = False
        for f in reads:
            for c in calls.get(f, ()):
                if c in reads and c != f and not reads[c] <= reads[f]:
                    reads[f] |= reads[c]
                    changed = True
    if not reads:
        return
    # 3. each DML statement on a table, up to its ';': a call to a function that reads that table
    for m in re.finditer(r'(?i)\b(?:update|delete\s+from|delete|insert\s+into|merge\s+into)\s+(?:\w+\.)?(\w+)', text):
        table = m.group(1).lower()
        stop = text.find(';', m.end())
        stmt = text[m.end(): stop if stop > 0 else len(text)]
        for c in re.finditer(r'(?i)\b(\w+)\s*\(', stmt):
            f = c.group(1).lower()
            if table in reads.get(f, ()):
                findings.append((where, line_at(m.end() + c.start()), 'E29',
                                 f'{f.upper()} reads {table.upper()} and is called inside a DML statement on '
                                 f'{table.upper()}: ORA-04091 table is mutating at run time. Call it first, keep the '
                                 f'result in a variable and use the variable in the statement'))
                break


# a component's text value: one literal, or wwv_flow_string.join(wwv_flow_t_varchar2('...', '...')). The join is read
# literal by literal up to its own closing brackets: the old '.*?\)\)' stopped at the first '))' inside the code
# (e.g. get_url(p_page => p_page))), so the rest of a region or process was never checked (fixed 3 Dec 2026).
# The literals must be separated by commas: with an optional comma, "'a''b'" could also be read as two literals, and on
# a value that does not match the regex tried every split (exponential: APP / APP page 26 hung the lint, 5 Dec 2026).
LIT = r"'(?:[^']|'')*'"
VALUE = (r"(wwv_flow_string\.join\(wwv_flow_t_varchar2\((?:\s*" + LIT + r"(?:\s*,\s*" + LIT + r")*)?\s*\)\)|"
         + LIT + ")")


def lint_apex_file(path, text):
    """PL/SQL pieces of an APEX export file."""
    def join_lits(s):
        return '\n'.join(unq(x) for x in re.findall(r"'((?:[^']|'')*)'", s))
    for call in re.finditer(r'wwv_flow_imp[_a-z]*\.(create_\w+)\((.*?)\n\);', text, re.S):
        kind, body = call.group(1), call.group(2)
        label = f'{path.name} {kind}'
        name = re.search(r",p_(?:name|process_name|plug_name|button_name|validation_name|branch_name)=>'([^']*)'", body)
        if name:
            label += f' "{unq(name.group(1))}"'
        pieces = []
        m = re.search(r',p_process_sql_clob=>' + VALUE, body, re.S)
        if m:
            pieces.append(join_lits(m.group(1)))
        if "p_plug_source_type=>'NATIVE_DYNAMIC_CONTENT'" in body:
            m = re.search(r',p_plug_source=>' + VALUE, body, re.S)
            if m:
                pieces.append(join_lits(m.group(1)))
        if kind == 'create_security_scheme':
            m = re.search(r',p_attribute_01=>' + VALUE, body, re.S)
            if m:
                pieces.append(join_lits(m.group(1)))
        # the language of each expression: p_<cond>2 (p_plug_display_when_cond2 for a region); 'SQL' = SQL expression
        # each condition by its type (p_<cond>_type) and, for EXPRESSION, its language (p_<cond>2):
        #   EXISTS / NOT_EXISTS: a SQL query; SQL_EXPRESSION, or EXPRESSION in SQL: a SQL expression (a WHERE clause);
        #   EXPRESSION in PL/SQL, PLSQL_EXPRESSION: a PL/SQL expression; FUNCTION_BODY / PLSQL_FUNCTION_BODY: a
        #   PL/SQL function body; any other type (item is null, request = ...) holds no code and is not read.
        #   (3 Dec 2026: before, every condition was read as PL/SQL, so APP's EXISTS queries looked like E5.)
        type_of = {'button_condition': 'button_condition_type', 'display_when': 'display_when_type',
                   'read_only_when': 'read_only_when_type', 'plug_display_when_condition': 'plug_display_condition_type',
                   'validation': 'validation_type', 'branch_condition': 'branch_condition_type',
                   'display_when_condition': 'display_condition_type'}
        lang_of = {'plug_display_when_condition': 'plug_display_when_cond2', 'display_when_condition': 'display_when_cond2'}
        for cond, type_param in type_of.items():
            # one string, or several lines in wwv_flow_string.join(...) (29 Dec 2026: the second kind was never read)
            m = re.search(rf",p_{cond}=>" + VALUE, body, re.S)
            if not m:
                continue
            code = join_lits(m.group(1))
            ctype = re.search(rf",p_{type_param}=>'(\w+)'", body)
            ctype = ctype.group(1).upper() if ctype else 'EXPRESSION'
            lang = re.search(rf",p_{lang_of.get(cond, cond + '2')}=>'(\w+)'", body)
            lang = lang.group(1).upper() if lang else 'PLSQL'
            if ctype in ('EXISTS', 'NOT_EXISTS'):
                pieces.append(code + ';')                                   # a query
            elif ctype == 'SQL_EXPRESSION' or (ctype == 'EXPRESSION' and lang == 'SQL'):
                pieces.append('select 1 into x from dual where ' + code + ';')
            elif ctype in ('EXPRESSION', 'PLSQL_EXPRESSION'):
                pieces.append('x := ' + code + ';')                          # wrapped so the rules see PL/SQL
            elif ctype == 'FUNC_BODY_RETURNING_ERR_TEXT':                    # a validation that gives the message to show
                pieces.append('declare function f return varchar2 is begin ' + code + ' end f; begin null; end;')
            # a validation's own name for a function body: until 29 Dec 2026 it was not read, and two validations with a
            # subquery in the RETURN (E5) went into live apps
            elif ctype in ('FUNCTION_BODY', 'PLSQL_FUNCTION_BODY', 'FUNC_BODY_RETURNING_BOOLEAN'):
                pieces.append('declare function f return boolean is begin ' + code + ' end f; begin null; end;')
        for piece in pieces:
            check_plsql(piece, label)


def lint(path):
    text = path.read_text(encoding='utf-8', errors='replace')
    # an APEX export (page, component, app) has its import calls at the start of a line. A package or script of ours that only
    # calls or names them is ordinary code and gets every check for ordinary code too (29 Dec 2026: until then such files were
    # read as exports only, so a sign-in package that calls the import was never really checked)
    if re.search(r'(?m)^wwv_flow_imp\w*\.\w+\s*\(', text):
        lint_apex_file(path, text)
    elif 'wwv_flow_imp' in text:
        lint_apex_file(path, text)
        lint_object_file(path, text)
    else:
        lint_object_file(path, text)


def with_called_scripts(paths):
    """The files plus every script they call with @ (install scripts), followed recursively, each once."""
    seen, order, todo = set(), [], list(paths)
    while todo:
        p = todo.pop(0)
        key = str(p.resolve()).lower()
        if key in seen:
            continue
        seen.add(key)
        if not p.is_file():
            findings.append((str(p), None, 'E0', 'file not found (called by an install script?)'))
            continue
        order.append(p)
        for ref in re.findall(r'(?m)^@@?\s*(\S+\.sql)\s*$', p.read_text(encoding='utf-8', errors='replace')):
            todo.append(pathlib.Path(ref))
    return order


if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if a != '--no-follow']
    targets = []
    for a in args:
        p = pathlib.Path(a)
        targets += sorted(p.rglob('*.sql')) if p.is_dir() else [p]
    if not targets:
        sys.exit('no files given: nothing was checked')
    # --no-follow (the git hook): only the files given, not the scripts they call
    if '--no-follow' not in sys.argv:
        targets = with_called_scripts(targets)
    for t in targets:
        lint(t)
    for where, line, rule, msg in findings:
        print(f'{rule}  {where}' + (f':{line}' if line else '') + f'  {msg}')
    errors = [f for f in findings if f[2].startswith('E')]
    print(f'{len(targets)} file(s) checked: '
          + ('clean' if not findings else f'{len(errors)} error(s), {len(findings) - len(errors)} warning(s)'))
    sys.exit(1 if errors else 0)
