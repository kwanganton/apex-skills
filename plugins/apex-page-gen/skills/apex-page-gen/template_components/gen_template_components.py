"""
gen_template_components.py: installs our own template components in an APEX 24.2 or 26.1 app (19 Dec 2026).

What:   writes one install file for one app with
          - template component ROW_ACTIONS ("Row Actions"): View / Edit / Delete icons and a "more" menu, used as the
            display type of a report column (TMPL_ROW_ACTIONS);
          - template component PROGRESS_STEPS ("Progress Steps"): numbered circles for the steps of a process, used as
            a region with one row per step (TMPL_PROGRESS_STEPS);
          - static application files template_components.css and template_components.js, which both need.
        Attributes and how to use them on a page: features/other_features.md, "Row actions" and "Progress steps".
Who:    run by hand, once per app; run again after a change here (the file replaces the same ids, REPLACE mode).
Usage:  python -I gen_template_components.py --app 101 --workspace-id 123 --schema DEMO --out <folder> [--release 24.2.4]
        python -I gen_template_components.py --preview page.html [--dark]    a page that shows both with APEX's own library
Output: <folder>/template_components_<YYYYMMDD_HHMM>.sql (never overwrites a file). Run it as the schema owner.
"""
import argparse
import datetime
import json
import pathlib
import re

HERE = pathlib.Path(__file__).resolve().parent
FILES = {'template_components.css': 'text/css', 'template_components.js': 'text/javascript'}

# ---- ROW_ACTIONS -----------------------------------------------------------------------------------------------------
# View and Edit are link positions and the menu a template position: the page gives them native actions (link, label,
# icon, condition per row, authorization scheme). A link not given on a row leaves its place empty, so the icons stay
# lined up; a report without View or Edit turns that icon off (SHOW_...). !ATTR makes every value safe in an attribute.
LINK = ('{{if SHOW_{a}/}}{{if ?{a}/}}<a class="ra-btn ra-icon" href="#{a}!ATTR#" #{a}_ATTR!RAW# title="{t}" '
        'aria-label="{t} #ROW_NAME!ATTR#"><span class="fa {i}" aria-hidden="true"></span></a>'
        '{{else/}}<span class="ra-gap"></span>{{endif/}}{{endif/}}')
ROW_PARTIAL = '\n'.join([
    '<span class="row-actions{if ?MORE/} has-menu{endif/}" data-id="#ROW_ID!ATTR#" data-name="#ROW_NAME!ATTR#" '
    'data-data="#ROW_DATA!ATTR#" data-note="#DELETE_NOTE!ATTR#">',
    LINK.format(a='VIEW', t='View', i='fa-eye'),
    LINK.format(a='EDIT', t='Edit', i='fa-pencil'),
    '{if ?CAN_DELETE%assigned/}{if CAN_DELETE/}<button type="button" class="ra-btn ra-icon ra-delete" title="Delete" '
    'aria-label="Delete #ROW_NAME!ATTR#"><span class="fa fa-trash-o" aria-hidden="true"></span></button>'
    '{else/}<span class="ra-gap"></span>{endif/}{endif/}',
    '{if ?MORE/}#MORE#{endif/}',
    '</span>'])
# data-menu makes it an APEX menu button; #MENU# is the list of entries APEX writes
ROW_MENU = ('<button type="button" class="ra-btn ra-more #CSS_CLASSES#" data-menu="#MENU_ID#" aria-haspopup="menu" '
            'title="#LABEL!ATTR#" aria-label="#LABEL!ATTR#">'
            '<span class="fa fa-ellipsis-h" aria-hidden="true"></span></button>#MENU#')
COL = 'SESSION STATE VALUE'          # the attribute names a column of the report
# static id, prompt, type, required, column data types, help
ROW_ATTRS = [
    ('ROW_ID', 'Row ID', COL, True, 'VARCHAR2:NUMBER', 'Column with the key of the row, sent with the rowaction event.'),
    ('ROW_NAME', 'Row Name', COL, True, 'VARCHAR2', 'Column that names the row, for screen readers and the delete question.'),
    ('CAN_DELETE', 'Can Delete', COL, False, 'VARCHAR2', 'Column with Y or N. The delete icon asks first, then raises the rowaction event.'),
    ('ROW_DATA', 'Row Data', COL, False, 'VARCHAR2', 'Column with anything the page shows with the event, such as the status. Readable in the page source: nothing confidential.'),
    ('SHOW_VIEW', 'View Icon', 'CHECKBOX', False, None, 'Off when the report has no View action, so its place is not kept.'),
    ('SHOW_EDIT', 'Edit Icon', 'CHECKBOX', False, None, 'Off when the report has no Edit action, so its place is not kept.'),
    ('DELETE_NOTE', 'Delete Note', 'TEXT', False, None, 'Sentence after the delete question, e.g. This cannot be undone.'),
]
# the import format of each APEX release we have checked against a real export of that release
VERSIONS = {'24.2': '2024.11.30', '26.1': '2026.03.30'}
ESCAPES = {'STATE': 'ATTR'}          # attributes whose escape mode is not the component's usual one
DEFAULTS = {'SHOW_VIEW': 'Y', 'SHOW_EDIT': 'Y', 'DELETE_NOTE': 'This cannot be undone.'}
# static id, name, type: where the page puts its native actions
ROW_POSITIONS = [('VIEW', 'View', 'LINK'), ('EDIT', 'Edit', 'LINK'), ('MORE', 'More Menu', 'TEMPLATE')]

# ---- PROGRESS_STEPS --------------------------------------------------------------------------------------------------
# The number, the tick and the "!" are drawn by the style sheet; the hidden words say the same to a screen reader.
STEP_PARTIAL = ('<span class="ps-dot" aria-hidden="true"></span>#LABEL!HTML#'
                '{case STATE/}{when done/}<span class="u-VisuallyHidden"> (done)</span>'
                '{when reached/}<span class="u-VisuallyHidden"> (current step, done)</span>'
                '{when todo/}<span class="u-VisuallyHidden"> (not started)</span>'
                '{when stop/}<span class="u-VisuallyHidden"> (current step, refused)</span>'
                '{when now/}<span class="u-VisuallyHidden"> (current step)</span>'
                '{when warn/}<span class="u-VisuallyHidden"> (current step, needs attention)</span>{endcase/}'
                '{if ?NOTE/}<span class="ps-note">#NOTE!HTML#</span>{endif/}')
STEP_BODY = '<ol role="list" class="prog-steps #APEX$COMPONENT_CSS_CLASSES#">#APEX$ROWS#</ol>'
# APEX fills a plain #NAME# in a row template but leaves #NAME!FILTER# as it stands (L48): STATE is made safe by its own
# escape mode (ESCAPES) instead
STEP_ROW = '<li class="prog-step{if ?STATE/} is-#STATE#{endif/}" #APEX$ROW_IDENTIFICATION#>#APEX$PARTIAL#</li>'
STEP_ATTRS = [
    ('LABEL', 'Label', COL, True, 'VARCHAR2', 'Column with the name of the step.'),
    ('STATE', 'State', COL, True, 'VARCHAR2', 'Column with one of these, in lower case: done, todo, and for the current step now, reached (done, e.g. Approved), warn (someone must act) or stop (refused).'),
    ('NOTE', 'Note', COL, False, 'VARCHAR2', 'Column with a short line under the name, such as a date or what to do next.'),
]


def q(text):
    """A value as APEX exports it: one quoted line, or a joined list of quoted lines (lesson L3)."""
    lines = [line.replace("'", "''") for line in text.split('\n')]
    if len(lines) == 1:
        return f"'{lines[0]}'"
    return 'wwv_flow_string.join(wwv_flow_t_varchar2(\n' + ',\n'.join(f"'{line}'" for line in lines) + '))'


def call(proc, **params):
    """One import call, a parameter per line, in the layout of an APEX export (G1, G2)."""
    return f'wwv_flow_imp_shared.{proc}(\n ' + '\n,'.join(f'p_{k}=>{v}' for k, v in params.items()) + '\n);\n'


def camel(name):
    """A name as APEXlang (26.1) writes it: ROW_ACTIONS or "Row Actions" becomes rowActions."""
    words = re.split(r'[ _]+', name.lower())
    return words[0] + ''.join(w.capitalize() for w in words[1:])


def component(new_id, apexlang, name, title, types, partial, attrs, help_text, menu=None, positions=(), **templates):
    """The calls that create one template component, its attributes, and its menu template and action positions.
    APEXLANG: True for APEX 26.1, whose exports also give every part an APEXlang name."""
    lang = lambda text: {'apexlang_name': q(camel(text))} if apexlang else {}
    pid = new_id()
    out = call('create_plugin', id=pid, plugin_type=q('TEMPLATE COMPONENT'),
               theme_id="nvl(wwv_flow_application_install.get_theme_id, '')", name=q(name), display_name=q(title), **lang(name),
               supported_component_types=q(types),
               image_prefix=f"nvl(wwv_flow_application_install.get_static_plugin_file_prefix('TEMPLATE COMPONENT','{name}'),'')",
               partial_template=q(partial), default_escape_mode=q('HTML'), translate_this_template='false',
               api_version='1', **{k: q(v) for k, v in templates.items()},
               **({'standard_attributes': q('REGION_TEMPLATE')} if 'REPORT' in types else {}),
               substitute_attributes='true', version_scn='1', subscribe_plugin_settings='true', help_text=q(help_text))
    for n, (static_id, prompt, kind, required, data_types, text) in enumerate(attrs, 1):
        params = dict(id=new_id(), plugin_id=pid, attribute_scope=q('COMPONENT'), attribute_sequence=n,
                      display_sequence=n * 10, static_id=q(static_id), prompt=q(prompt), attribute_type=q(kind),
                      is_required=str(required).lower(), escape_mode=q(ESCAPES.get(static_id, 'ATTR' if types == 'PARTIAL' else 'HTML')))
        if data_types:
            params['column_data_types'] = q(data_types)
        params.update(lang(static_id))
        if static_id in DEFAULTS:
            params['default_value'] = q(DEFAULTS[static_id])
        out += call('create_plugin_attribute', **params, is_translatable='false', help_text=q(text))
    if menu:
        out += call('create_plugin_act_template', id=new_id(), plugin_id=pid, name=q('Menu'),
                    **(dict(lang('Menu'), static_id=q('menu')) if apexlang else {}), type=q('MENU'), template=q(menu))
    for n, (static_id, title_, kind) in enumerate(positions, 1):
        out += call('create_plugin_act_position', id=new_id(), plugin_id=pid, name=q(title_), static_id=q(static_id),
                    display_sequence=n * 10, type=q(kind), **lang(static_id))
    return out


def static_file(file_id, name, mime):
    """The call that stores one file of this folder as a static application file."""
    data = (HERE / name).read_bytes().replace(b'\r\n', b'\n').hex().upper()
    rows = ''.join(f"wwv_flow_imp.g_varchar2_table({i + 1}) := '{data[p:p + 400]}';\n"
                   for i, p in enumerate(range(0, len(data), 400)))
    return ('wwv_flow_imp.g_varchar2_table := wwv_flow_imp.empty_varchar2_table;\n' + rows
            + call('create_app_static_file', id=file_id, file_name=q(name), mime_type=q(mime), file_charset=q('utf-8'),
                   file_content='wwv_flow_imp.varchar2_to_blob(wwv_flow_imp.g_varchar2_table)'))


def install_sql(a, stamp):
    """The whole install file for one app."""
    ids = iter(range(800001, 800900))                 # our block of the shared components' ids (page 900)
    new_id = lambda: f'wwv_flow_imp.id({int(f"7{a.app:03d}900{next(ids):09d}")})'
    version = VERSIONS[a.release.rsplit('.', 1)[0]]
    apexlang = version >= '2026'
    env = (f" p_version_yyyy_mm_dd=>'{version}'\n,p_release=>'{a.release}'\n,p_default_workspace_id=>{a.workspace_id}\n"
           f",p_default_application_id=>{a.app}\n,p_default_id_offset=>0\n,p_default_owner=>'{a.schema}'\n")
    blocks = [
        ('plugins/template_component/row_actions', component(
            new_id, apexlang, 'ROW_ACTIONS', 'Row Actions', 'PARTIAL', ROW_PARTIAL, ROW_ATTRS,
            'View, Edit and Delete icons and a menu with the other actions of a report row.',
            menu=ROW_MENU, positions=ROW_POSITIONS)),
        ('plugins/template_component/progress_steps', component(
            new_id, apexlang, 'PROGRESS_STEPS', 'Progress Steps', 'PARTIAL:REPORT', STEP_PARTIAL, STEP_ATTRS,
            'The steps of a process as numbered circles, one row per step.',
            report_body_template=STEP_BODY, report_row_template=STEP_ROW)),
    ] + [(f'files/{name}', static_file(new_id(), name, mime)) for name, mime in FILES.items()]
    if a.only:                                         # the ids above stay the same whichever blocks are written
        blocks = [b for b in blocks if b[0].endswith('/' + a.only)]
    what = ('template components Row Actions and Progress Steps and the\n-- static files template_components.css / .js they need'
            if not a.only else f'only {a.only}')
    out = f"""prompt --application/set_environment
-- template_components_{stamp}.sql: app {a.app} ({a.schema}), {what}. Written by gen_template_components.py: do not edit by hand.
-- Run as {a.schema} in SQL Developer (F5). Running it again replaces the same components.
set define off verify off feedback off
whenever sqlerror exit sql.sqlcode rollback
-- the target app: these settings last for the whole session, so they are reset first (lesson L12)
begin
apex_application_install.clear_all;
apex_application_install.set_workspace_id({a.workspace_id});
apex_application_install.set_application_id({a.app});
apex_application_install.set_schema('{a.schema}');
apex_application_install.set_offset(0);
end;
/
begin
wwv_flow_imp.import_begin (
{env});
end;
/
"""
    for path, code in blocks:
        out += (f'prompt --application/shared_components/{path}\nbegin\nwwv_flow_imp.component_begin (\n{env});\n'
                "-- REPLACE: the component may already exist under this id\nwwv_flow_imp.g_mode := 'REPLACE';\n"
                f"{code}-- back to the default mode for anything that runs after this\nwwv_flow_imp.g_mode := 'CREATE';\n"
                'wwv_flow_imp.component_end;\nend;\n/\n')
    return out + """prompt --application/end_environment
begin
wwv_flow_imp.import_end(p_auto_install_sup_obj => nvl(wwv_flow_application_install.get_auto_install_sup_obj, false));
commit;
end;
/
set verify on feedback on define on
prompt  ...done
"""


def preview_html(dark=False):
    """A page that draws both components through APEX's own template engine, menu and theme, with sample rows."""
    # the list of entries as APEX's menu code reads it (li data-icon, separator links)
    entry = lambda label, icon, href: f'<li data-icon="fa {icon}"><a href="{href}">{label}</a></li>'
    line = '<li><a href="separator"></a></li>'
    full = (entry('Send email', 'fa-envelope-o', '#action$row-action?do=EMAIL') + entry('Copy email', 'fa-copy', '#action$row-action?do=COPY')
            + line + entry('Export', 'fa-download', '#action$row-action?do=EXPORT') + line
            + entry('Archive', 'fa-archive', '#action$row-action?do=ARCHIVE&amp;ask=Archive'))
    short = entry('Export', 'fa-download', '#action$row-action?do=EXPORT')

    def more(n, entries):
        """The menu button of row n, filled in as APEX would."""
        out = ROW_MENU.replace('#MENU#', f'<div id="m{n}" style="display:none"><ul>{entries}</ul></div>')
        return out.replace('#MENU_ID#', f'm{n}').replace('#CSS_CLASSES#', '').replace('#LABEL!ATTR#', 'More actions')
    rows = [dict(ROW_ID='1', ROW_NAME='Jane "JJ" O\'Neil <b>', VIEW='#v1', EDIT='#e1', CAN_DELETE='Y', MORE=more(1, full), ROW_DATA='ACTIVE'),
            dict(ROW_ID='2', ROW_NAME='Ravi Persaud', VIEW='#v2', EDIT='', CAN_DELETE='N', MORE=more(2, short), ROW_DATA='ARCHIVED'),
            dict(ROW_ID='3', ROW_NAME='No Menu', VIEW='#v3', EDIT='#e3', CAN_DELETE='Y', MORE='', ROW_DATA='')]
    for r in rows:
        r.update(VIEW_ATTR='', EDIT_ATTR='', SHOW_VIEW='Y', SHOW_EDIT='Y', DELETE_NOTE=DEFAULTS['DELETE_NOTE'])
    steps = [[('Draft', 'done', ''), ('In review', 'now', 'Since 12 Dec'), ('Approved', 'todo', ''), ('Signed', 'todo', '')],
             [('Draft', 'done', ''), ('Changes requested', 'warn', 'Upload a new version'), ('Approved', 'todo', ''), ('Signed', 'todo', '')],
             [(s, 'done', '') for s in ('Draft', 'In review', 'Approved')] + [('Signed', 'reached', '')],
             [('Application received', 'done', ''), ('Documents requested', 'done', ''), ('Assessment', 'stop', 'Refused on 12 Dec'),
              ('Approved', 'todo', ''), ('Certificate issued', 'todo', '')]]
    # the browser engine has no %assigned: every attribute is assigned here, so the test is simply true
    def js(text):
        return re.sub(r'\{if \?\w+%assigned/\}(.*?)\{endif/\}(?=\n|\{if \?\w+%|$)', r'\1', text, flags=re.S) if '%assigned' in text else text
    data = json.dumps(dict(row=js(ROW_PARTIAL).replace('#MORE#', '#MORE!RAW#'), rows=rows, step=STEP_PARTIAL, li=STEP_ROW, ol=STEP_BODY,
                           steps=[[dict(LABEL=a, STATE=b, NOTE=c) for a, b, c in s] for s in steps])).replace('<', '\\u003c')
    cdn = 'https://static.oracle.com/cdn/apex/24.2.4/'
    css = ''.join(f'<link rel="stylesheet" href="{cdn}{p}">' for p in (
        'app_ui/css/Core.min.css', 'themes/theme_42/24.2/css/Core.min.css', 'libraries/font-apex/2.4/css/font-apex.min.css',
        'themes/theme_42/24.2/css/Vita' + ('-Dark' if dark else '') + '.min.css'))
    return f"""<!DOCTYPE html><html lang="en" class="u-scheme"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Template components preview</title>{css}<style>{(HERE / 'template_components.css').read_text(encoding='utf-8')}
body {{ padding: 20px; }} td, th {{ padding: 8px 12px; border-bottom: 1px solid #ddd; text-align: left; }}</style></head><body class="t-PageBody">
<div style="overflow-x:auto"><table id="report"><thead><tr><th>Name</th><th>Telephone</th><th>Address</th><th>Programme</th><th>Balance</th><th>Actions</th></tr></thead><tbody></tbody></table></div><p><a id="link" href="#action$row-action?do=DELETE">A link elsewhere on the page (must do nothing)</a></p><pre id="log"></pre><div id="steps"></div>
<script>var apex_img_dir = "{cdn}";</script>
<script src="{cdn}libraries/jquery/3.6.4/jquery-3.6.4.min.js"></script><script src="{cdn}libraries/apex/minified/desktop_all.min.js"></script>
<script>{(HERE / 'template_components.js').read_text(encoding='utf-8')}</script>
<script>
var D = {data};
// what the server does with a template, done here by apex.util.applyTemplate
function draw(t, v) {{
  return apex.util.applyTemplate(t, {{ placeholders: v, defaultEscapeFilter: "HTML" }});
}}
apex.jQuery(function ($) {{
  D.rows.forEach(function (r) {{
    $("<tr><td></td><td>555-0100</td><td>12 Sample Street</td><td>Nursing Assistant</td><td>120,000.00</td><td></td></tr>").find("td").first().text(r.ROW_NAME).end().last().html(draw(D.row, r)).end().end().appendTo("#report tbody");
  }});
  $("#report").trigger("apexafterrefresh");                  // as APEX does when a report has new rows
  D.steps.forEach(function (set) {{
    var lis = set.map(function (s) {{
      var v = Object.assign({{ "APEX$ROW_IDENTIFICATION": "", "APEX$PARTIAL": "@@" }}, s);
      return draw(D.li, v).replace("@@", function () {{ return draw(D.step, s); }});
    }}).join("");
    $("#steps").append(D.ol.replace("#APEX$COMPONENT_CSS_CLASSES#", "").replace("#APEX$ROWS#", function () {{ return lis; }}));
  }});
  $("#report").on("rowaction", function (e, d) {{ $("#log").append(document.createTextNode(JSON.stringify(d) + "\\n")); }});
}});
</script></body></html>"""


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--app', type=int)
    p.add_argument('--workspace-id', type=int)
    p.add_argument('--schema')
    p.add_argument('--out', type=pathlib.Path, default=pathlib.Path('.'))
    p.add_argument('--release', default='24.2.4')
    p.add_argument('--only', choices=['row_actions', 'progress_steps', *FILES], help='write one part, to replace it alone')
    p.add_argument('--preview', type=pathlib.Path)
    p.add_argument('--dark', action='store_true', help='the preview in the dark theme')
    a = p.parse_args()
    if a.preview:
        a.preview.write_text(preview_html(a.dark), encoding='utf-8', newline='\n')
        print('wrote', a.preview)
        return
    if not (a.app and a.workspace_id and a.schema):
        p.error('--app, --workspace-id and --schema are needed')
    if a.release.rsplit('.', 1)[0] not in VERSIONS:
        p.error(f'release {a.release} is not checked yet: compare an export of it and add it to VERSIONS')
    stamp = datetime.datetime.now().strftime('%Y%m%d_%H%M')
    dest = a.out / f'template_components_{stamp}.sql'
    with dest.open('x', encoding='utf-8', newline='\n') as f:       # 'x': never overwrite a file
        f.write(install_sql(a, stamp))
    print('wrote', dest)


if __name__ == '__main__':
    main()
