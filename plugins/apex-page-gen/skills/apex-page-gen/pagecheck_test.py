"""
pagecheck_test.py: the test cases of pagecheck.py (apex-page-gen skill, 5 Dec 2026).

What:  builds small APEX import files in a temporary folder, runs pagecheck's check on each and compares the rules it
       reports with the rules expected (each G rule is caught, and its look-alikes are not).
Who:   run by hand after every change to pagecheck.py: python -I pagecheck_test.py
Output: one line per case (ok / WRONG), then "all N cases right" (exit 0) or the count of wrong cases (exit 1).
"""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pagecheck  # noqa: E402

HEAD = "begin\nwwv_flow_imp_page.remove_page (p_flow_id=>wwv_flow.g_flow_id, p_page_id=>5);\nend;\n/\nbegin\n"

# G22: the start of an import file, and the block that names its target
IMPORT = "begin\nwwv_flow_imp.import_begin (\n p_default_workspace_id=>1\n,p_default_application_id=>2\n);\nend;\n/\n"
TARGET = ("begin\napex_application_install.clear_all;\napex_application_install.set_workspace_id(1);\n"
          "apex_application_install.set_application_id(2);\napex_application_install.set_schema('A');\n"
          "apex_application_install.set_offset(0);\nend;\n/\n")


def page(alias='NEWS', template_param='p_step_template'):
    """A create_page call (alias and the template parameter's name can be varied)."""
    return (f"wwv_flow_imp_page.create_page(\n p_id=>5\n,p_name=>'What''s New'\n,p_alias=>'{alias}'\n"
            f",{template_param}=>123\n);\n")


def plug(name, extra=''):
    """A create_page_plug call with optional extra parameter lines."""
    return f"wwv_flow_imp_page.create_page_plug(\n p_id=>wwv_flow_imp.id(1)\n,p_plug_name=>'{name}'\n{extra});\n"


WS = "wwv_flow_imp_page.create_worksheet(\n p_id=>wwv_flow_imp.id(2)\n,p_max_row_count=>'1000000'\n);\n"
IR = ",p_plug_source_type=>'NATIVE_IR'\n"

# a query region's source (G7 reads p_plug_source only in a region with query type SQL)
JOIN = ",p_query_type=>'SQL'\n,p_plug_source=>wwv_flow_string.join(wwv_flow_t_varchar2(\n"
# a faceted search that filters region id(1) (G7 checks only filtered regions)
FS = ("wwv_flow_imp_page.create_page_plug(\n p_id=>wwv_flow_imp.id(9)\n,p_plug_name=>'Search'\n"
      ",p_filtered_region_id=>wwv_flow_imp.id(1)\n);\n")
END = 'end;\n/\n'

# G9: a map region (region id(1) with a SQL query), its map settings id(3), and a layer with a value column
MAP_REGION = ("wwv_flow_imp_page.create_map_region(\n p_id=>wwv_flow_imp.id(3)\n,p_region_id=>wwv_flow_imp.id(1)\n"
              ",p_height=>640\n);\n")


def layer(name, extra):
    """A map layer of map id(3) with extra parameter lines."""
    return (f"wwv_flow_imp_page.create_map_region_layer(\n p_id=>wwv_flow_imp.id(4)\n"
            f",p_map_region_id=>wwv_flow_imp.id(3)\n,p_name=>'{name}'\n{extra});\n")


MAP_PLUG = JOIN + "'select lat, lng, total_count',\n'  from v'))\n,p_plug_source_type=>'NATIVE_MAP_REGION'\n"

def item(name, seq, span, new_line=True, extra=''):
    """A create_page_item in region id(1): sequence, width and row start can be varied."""
    return (f"wwv_flow_imp_page.create_page_item(\n p_id=>wwv_flow_imp.id({seq})\n,p_name=>'{name}'\n"
            f",p_item_sequence=>{seq}\n,p_item_plug_id=>wwv_flow_imp.id(1)\n"
            + ('' if new_line else ",p_begin_on_new_line=>'N'\n")
            + f",p_display_as=>'NATIVE_TEXT_FIELD'\n,p_colspan=>{span}\n{extra});\n")


CASES = [
    # (name, file text, rules expected)
    ('G7 apostrophe in a filtered query comment',
     HEAD + page() + plug('A', JOIN + "'select id',\n'  -- the passenger''s bookings',\n'  from t'))\n") + FS + END,
     {'G7'}),
    ('G7 apostrophe in a one-line filtered query comment',
     HEAD + page() + plug('A', ",p_query_type=>'SQL'\n,p_plug_source=>'select id -- the view''s id'\n") + FS + END,
     {'G7'}),
    ('G10 row overflows when laid out by sequence (file order fits)',
     HEAD + page() + plug('Form') + item('P5_A', 10, 3) + item('P5_C', 240, 6, False) + item('P5_B', 20, 3)
     + item('P5_D', 30, 3, False) + item('P5_E', 40, 3, False) + END,
     {'G10'}),
    ('G10 not: sequences in screen order',
     HEAD + page() + plug('Form') + item('P5_A', 10, 3) + item('P5_B', 20, 3, False) + item('P5_C', 30, 6, False)
     + item('P5_D', 40, 3) + item('P5_E', 50, 3, False) + END,
     set()),
    ('G10 not: hidden item and a stacked item take no width',
     HEAD + page() + plug('Form') + item('P5_A', 10, 6) + item('P5_B', 20, 6, False)
     + item('P5_H', 30, 6, False, ",p_display_as=>'NATIVE_HIDDEN'\n").replace(",p_display_as=>'NATIVE_TEXT_FIELD'\n,p_colspan=>6\n,p_display_as=>'NATIVE_HIDDEN'", ",p_display_as=>'NATIVE_HIDDEN'\n,p_colspan=>6")
     + item('P5_S', 40, 6, False, ",p_begin_on_new_field=>'N'\n") + END,
     set()),
    ('G9 value column of an own-query layer not in the region query',
     HEAD + page() + plug('Map', MAP_PLUG) + MAP_REGION
     + layer('Sites', ",p_location=>'LOCAL'\n,p_layer_type=>'HEATMAP'\n,p_fill_value_column=>'SITE_COUNT'\n") + END,
     {'G9'}),
    ('G9 not: value column in the region query',
     HEAD + page() + plug('Map', MAP_PLUG) + MAP_REGION
     + layer('Heat', ",p_location=>'REGION_SOURCE'\n,p_layer_type=>'HEATMAP'\n,p_fill_value_column=>'TOTAL_COUNT'\n") + END,
     set()),
    ('G9 not: region reads a table (columns unknown)',
     HEAD + page() + plug('Map', ",p_query_type=>'TABLE'\n,p_query_table=>'V'\n,p_plug_source_type=>'NATIVE_MAP_REGION'\n")
     + MAP_REGION + layer('Sites', ",p_fill_value_column=>'SITE_COUNT'\n") + END,
     set()),
    ('G9 not: layer without a value column',
     HEAD + page() + plug('Map', MAP_PLUG) + MAP_REGION + layer('Sites', ",p_location=>'LOCAL'\n") + END,
     set()),
    ('G8 fetch first inside a filtered query',
     HEAD + page() + plug('A', JOIN + "'select r.id, st.s',\n'  from r outer apply (select s from t where t.r = r.id',\n"
                               "'  order by t.id desc fetch first 1 row only) st'))\n") + FS + END,
     {'G8'}),
    ('G8 not: fetch first in a query no search filters',
     HEAD + page() + plug('A', JOIN + "'select r.id from r order by r.id fetch first 5 rows only'))\n") + END,
     set()),
    ('G8 not: the max(id) form',
     HEAD + page() + plug('A', JOIN + "'select r.id, (select s from t where t.id = (select max(id) from t t2 where t2.r = r.id)) s',\n"
                               "'  from r'))\n") + FS + END,
     set()),
    ('G7 not: no faceted search on the region',
     HEAD + page() + plug('A', JOIN + "'select id',\n'  -- the passenger''s bookings',\n'  from t'))\n") + END,
     set()),
    ('G7 not: a PL/SQL region (no query type)',
     HEAD + page() + plug('A', ",p_plug_source=>'null; -- the view''s id'\n") + FS + END, set()),
    ('G7 not: -- inside a text value (CSS class)',
     HEAD + page() + plug('A', JOIN + "'select ''<b class=\"t-Button--small\">'' x',\n'  from t'))\n") + FS + END,
     set()),
    ('an apostrophe in a header comment does not hide the calls',
     "-- the passenger's page\n" + HEAD + page(template_param='p_page_template') + END, {'G3'}),
    ('G6 not: create_page named inside a text value',
     "begin\nx := 'wwv_flow_imp_page.create_page(';\nend;\n/\n", set()),
    ('G7 not: paired quotes in a comment',
     HEAD + page() + plug('A', JOIN + "'select id',\n'  --F_STATUS(id,''JOB'')',\n'  from t'))\n") + FS + END,
     set()),
    ('G7 not: apostrophe in a literal, no comment',
     HEAD + page() + plug('A', JOIN + "'select ''it''''s'' x',\n'  from t'))\n") + FS + END, set()),
    ('G7 not: an HTML comment',
     HEAD + page() + plug('A', ",p_plug_source=>'<!-- the page''s header -->'\n") + FS + END, set()),
    ('G7 not: outside a query (header text)',
     HEAD + page() + plug('A', ",p_plug_header=>'-- the passenger''s'\n") + FS + END, set()),
    ('clean page', HEAD + page() + plug('A') + 'end;\n/\n', set()),
    ('G1 = without >', HEAD + page() + plug('A', ",p_plug_source='x'\n") + 'end;\n/\n', {'G1'}),
    ('G1 not inside a literal', HEAD + page() + plug('A', ",p_plug_source=>wwv_flow_string.join(wwv_flow_t_varchar2(\n"
                                                    "'l_x := 1;',\n'p_fake=1'))\n") + 'end;\n/\n', set()),
    ('G2 duplicate condition', HEAD + page() + plug('A', ",p_plug_display_condition_type=>'EXPRESSION'\n"
                                                    ",p_plug_display_condition_type=>'ITEM_IS_NULL'\n") + 'end;\n/\n',
     {'G2'}),
    ('G3 p_page_template', HEAD + page(template_param='p_page_template') + 'end;\n/\n', {'G3'}),
    ('G4 IR then worksheet is fine', HEAD + page() + plug('Report', IR) + WS + 'end;\n/\n', set()),
    ('G4 region between', HEAD + page() + plug('Report', IR) + plug('New') + WS + 'end;\n/\n', {'G4'}),
    ('G6 no remove_page', 'begin\n' + page() + 'end;\n/\n', {'G6'}),
    ('G6 not: a whole-app install (remove_flow deletes the app first)',
     'begin\nwwv_flow_imp.remove_flow(wwv_flow.g_flow_id);\nend;\n/\nbegin\n' + page() + 'end;\n/\n', set()),
    ('G11 a text line without its closing quote',
     HEAD + page() + plug('A', ",p_plug_source=>wwv_flow_string.join(wwv_flow_t_varchar2(\n"
                               "'var flow = ''#a, #b'',\n'    x = 1;',\n'end'))\n") + END,
     {'G11'}),
    ('G11 not: quotes doubled inside whole lines, last line with ))',
     HEAD + page() + plug('A', ",p_plug_source=>wwv_flow_string.join(wwv_flow_t_varchar2(\n"
                               "'var flow = ''#a, #b'',',\n'x = ''it''''s'';',\n''))\n") + END,
     set()),
    ('G11 not: a long string split by APEX with ||',
     HEAD + page() + plug('A', ",p_plug_source=>wwv_flow_string.join(wwv_flow_t_varchar2(\n"
                               "'In partnership with the Ministry'\n||' of Human Services',\n'<br>'))\n") + END,
     set()),
    ('G11 not: unistr lines and a list inside plug-in attributes',
     HEAD + page() + plug('A', ",p_plug_source=>wwv_flow_string.join(wwv_flow_t_varchar2(\n"
                               "'a<br>',\nunistr('Schools\\2019 Welfare<br>'),\n'b'))\n"
                               ",p_attributes=>wwv_flow_t_plugin_attributes(wwv_flow_t_varchar2(\n"
                               "  'info', wwv_flow_string.join(wwv_flow_t_varchar2(\n    'Vehicle:<br>',\n"
                               "    'Person(s)')),\n  'x', 'y')).to_clob\n") + END,
     set()),
    ('G11 not: the last plug-in attribute is a list, closed with )))).to_clob',
     HEAD + page() + plug('A', ",p_attributes=>wwv_flow_t_plugin_attributes(wwv_flow_t_varchar2(\n"
                               "  'x', 'y',\n  'info', wwv_flow_string.join(wwv_flow_t_varchar2(\n    '<div>',\n"
                               "    '')))).to_clob\n") + END,
     set()),
    ('G11 still: an unclosed line before )))).to_clob',
     HEAD + page() + plug('A', ",p_attributes=>wwv_flow_t_plugin_attributes(wwv_flow_t_varchar2(\n"
                               "  'info', wwv_flow_string.join(wwv_flow_t_varchar2(\n    '<div>,\n"
                               "    '')))).to_clob\n") + END,
     {'G11'}),
    ('G12 buttons in the dialog footer of a normal page',
     HEAD + "wwv_flow_imp_page.create_page(\n p_id=>5\n,p_name=>'Period'\n);\n"
     + plug('Buttons', ",p_plug_display_point=>'REGION_POSITION_03'\n") + END, {'G12'}),
    ('G12 not: the same region on a modal dialog',
     HEAD + "wwv_flow_imp_page.create_page(\n p_id=>5\n,p_name=>'Period'\n,p_page_mode=>'MODAL'\n);\n"
     + plug('Buttons', ",p_plug_display_point=>'REGION_POSITION_03'\n") + END, set()),
    ('G12 not: a page with its own template (it may have a right column at 03)',
     HEAD + page() + plug('Side', ",p_plug_display_point=>'REGION_POSITION_03'\n") + END, set()),
    ('G12 not: buttons in the body of a normal page',
     HEAD + "wwv_flow_imp_page.create_page(\n p_id=>5\n,p_name=>'Period'\n);\n" + plug('Buttons') + END, set()),
    # G13: a branch back to the page without its per-request key item (APP 131, 16 Dec 2026)
    ('G13 branch back without the key item',
     HEAD + "wwv_flow_imp_page.create_page(\n p_id=>5\n,p_name=>'Doc'\n,p_step_template=>1\n);\n" + "wwv_flow_imp_page.create_page_item(\n p_id=>wwv_flow_imp.id(51)\n,p_name=>'P5_ID'\n,p_is_primary_key=>true\n,p_is_persistent=>'N'\n);\n" + "wwv_flow_imp_page.create_page_branch(\n p_id=>wwv_flow_imp.id(52)\n,p_branch_name=>'Back'\n,p_branch_action=>'f?p=&APP_ID.:5:&SESSION.::&DEBUG.:::&success_msg=#SUCCESS_MSG#'\n);\n" + END, {'G13'}),
    ('G13 not: a public form, which comes back empty on purpose',
     HEAD + "wwv_flow_imp_page.create_page(\n p_id=>5\n,p_name=>'Doc'\n,p_step_template=>1\n,p_page_is_public_y_n=>'Y'\n);\n" + "wwv_flow_imp_page.create_page_item(\n p_id=>wwv_flow_imp.id(51)\n,p_name=>'P5_ID'\n,p_is_primary_key=>true\n,p_is_persistent=>'N'\n);\n" + "wwv_flow_imp_page.create_page_branch(\n p_id=>wwv_flow_imp.id(52)\n,p_branch_name=>'Back'\n,p_branch_action=>'f?p=&APP_ID.:5:&SESSION.::&DEBUG.:::&success_msg=#SUCCESS_MSG#'\n);\n" + END, set()),
    ('G13 not: the key passed in the URL',
     HEAD + "wwv_flow_imp_page.create_page(\n p_id=>5\n,p_name=>'Doc'\n,p_step_template=>1\n);\n" + "wwv_flow_imp_page.create_page_item(\n p_id=>wwv_flow_imp.id(51)\n,p_name=>'P5_ID'\n,p_is_primary_key=>true\n,p_is_persistent=>'N'\n);\n" + "wwv_flow_imp_page.create_page_branch(\n p_id=>wwv_flow_imp.id(52)\n,p_branch_name=>'Back'\n,p_branch_action=>'f?p=&APP_ID.:5:&SESSION.::&DEBUG.::P5_ID:&P5_ID.&success_msg=#SUCCESS_MSG#'\n);\n" + END, set()),
    ('G13 not: a branch to another page (a list)',
     HEAD + "wwv_flow_imp_page.create_page(\n p_id=>5\n,p_name=>'Doc'\n,p_step_template=>1\n);\n" + "wwv_flow_imp_page.create_page_item(\n p_id=>wwv_flow_imp.id(51)\n,p_name=>'P5_ID'\n,p_is_primary_key=>true\n,p_is_persistent=>'N'\n);\n" + "wwv_flow_imp_page.create_page_branch(\n p_id=>wwv_flow_imp.id(52)\n,p_branch_name=>'Back'\n,p_branch_action=>'f?p=&APP_ID.:4:&SESSION.::&DEBUG.:::'\n);\n" + END, set()),
    ('G13 not: the key item kept in session state',
     HEAD + "wwv_flow_imp_page.create_page(\n p_id=>5\n,p_name=>'Doc'\n,p_step_template=>1\n);\n" + "wwv_flow_imp_page.create_page_item(\n p_id=>wwv_flow_imp.id(51)\n,p_name=>'P5_ID'\n,p_is_primary_key=>true\n);\n" + "wwv_flow_imp_page.create_page_branch(\n p_id=>wwv_flow_imp.id(52)\n,p_branch_name=>'Back'\n,p_branch_action=>'f?p=&APP_ID.:5:&SESSION.::&DEBUG.:::'\n);\n" + END, set()),
    ('G13 not: the page sets its key itself (one-record page)',
     HEAD + "wwv_flow_imp_page.create_page(\n p_id=>5\n,p_name=>'Doc'\n,p_step_template=>1\n);\n" + "wwv_flow_imp_page.create_page_item(\n p_id=>wwv_flow_imp.id(51)\n,p_name=>'P5_ID'\n,p_is_primary_key=>true\n,p_is_persistent=>'N'\n);\n" + "wwv_flow_imp_page.create_page_process(\n p_id=>wwv_flow_imp.id(53)\n,p_process_sql_clob=>'begin :P5_ID := 1; end;'\n);\n" + "wwv_flow_imp_page.create_page_branch(\n p_id=>wwv_flow_imp.id(52)\n,p_branch_name=>'Back'\n,p_branch_action=>'f?p=&APP_ID.:5:&SESSION.::&DEBUG.:::'\n);\n" + END, set()),
    ('G13 not: the page sets its key with set_session_state (own profile)',
     HEAD + "wwv_flow_imp_page.create_page(\n p_id=>5\n,p_name=>'Doc'\n,p_step_template=>1\n);\n" + "wwv_flow_imp_page.create_page_item(\n p_id=>wwv_flow_imp.id(51)\n,p_name=>'P5_ID'\n,p_is_primary_key=>true\n,p_is_persistent=>'N'\n);\n" + "wwv_flow_imp_page.create_page_process(\n p_id=>wwv_flow_imp.id(53)\n,p_process_sql_clob=>'apex_util.set_session_state(''''P5_ID'''', :USER_ID);'\n);\n" + "wwv_flow_imp_page.create_page_branch(\n p_id=>wwv_flow_imp.id(52)\n,p_branch_name=>'Back'\n,p_branch_action=>'f?p=&APP_ID.:5:&SESSION.::&DEBUG.:5::'\n);\n" + END, set()),
    # G14: a template component in a classic report column (19 Dec 2026)
    ('G14 template component in a classic report column',
     HEAD + page() + plug('List') + "wwv_flow_imp_page.create_report_columns(\n p_id=>wwv_flow_imp.id(61)\n,p_column_alias=>'ROW_ACTIONS'\n,p_display_as=>'TMPL_ROW_ACTIONS'\n);\n" + END, {'G14'}),
    ('G14 not: a plain classic report column',
     HEAD + page() + plug('List') + "wwv_flow_imp_page.create_report_columns(\n p_id=>wwv_flow_imp.id(61)\n,p_column_alias=>'NAME'\n,p_display_as=>'PLAIN_TEXT'\n,p_attribute_01=>'x'\n);\n" + END, set()),
    # G15: a value that keeps its quotes inside an attribute of a plug-in template (19 Dec 2026)
    ('G15 STRIPHTML inside an attribute',
     "begin\nwwv_flow_imp_shared.create_plugin(\n p_id=>wwv_flow_imp.id(62)\n,p_name=>'X'\n,p_partial_template=>'<b title=\"#LABEL!STRIPHTML#\">#LABEL!STRIPHTML#</b>'\n);\nend;\n/\n", {'G15'}),
    ('G15 not: ATTR inside, RAW outside an attribute',
     "begin\nwwv_flow_imp_shared.create_plugin(\n p_id=>wwv_flow_imp.id(62)\n,p_name=>'X'\n,p_partial_template=>'<a href=\"#URL!ATTR#\" #URL_ATTR!RAW#>#LABEL!STRIPHTML#</a>'\n);\nend;\n/\n", set()),
    # G16: the session state data type of a region column in a 26.1 file (19 Dec 2026)
    ('G16 session state type on a display column, 26.1',
     "-- p_version_yyyy_mm_dd=>'2026.03.30'\n" + HEAD + page() + plug('List') + "wwv_flow_imp_page.create_region_column(\n p_id=>wwv_flow_imp.id(63)\n,p_name=>'LABEL'\n,p_session_state_data_type=>'VARCHAR2'\n,p_display_sequence=>10\n);\n" + END, {'G16'}),
    ('G16 item type without a session state type, 26.1',
     "-- p_version_yyyy_mm_dd=>'2026.03.30'\n" + HEAD + page() + plug('List') + "wwv_flow_imp_page.create_region_column(\n p_id=>wwv_flow_imp.id(63)\n,p_name=>'LABEL'\n,p_item_type=>'NATIVE_HIDDEN'\n,p_display_sequence=>10\n);\n" + END, {'G16'}),
    ('G16 not: both, 26.1',
     "-- p_version_yyyy_mm_dd=>'2026.03.30'\n" + HEAD + page() + plug('List') + "wwv_flow_imp_page.create_region_column(\n p_id=>wwv_flow_imp.id(63)\n,p_name=>'LABEL'\n,p_session_state_data_type=>'VARCHAR2'\n,p_item_type=>'NATIVE_HIDDEN'\n,p_display_sequence=>10\n);\n" + END, set()),
    ('G16 not: neither, 26.1',
     "-- p_version_yyyy_mm_dd=>'2026.03.30'\n" + HEAD + page() + plug('List') + "wwv_flow_imp_page.create_region_column(\n p_id=>wwv_flow_imp.id(63)\n,p_name=>'LABEL'\n,p_display_sequence=>10\n);\n" + END, set()),
    ('G16 not: a display column in a 24.2 file',
     HEAD + page() + plug('List') + "wwv_flow_imp_page.create_region_column(\n p_id=>wwv_flow_imp.id(63)\n,p_name=>'LABEL'\n,p_session_state_data_type=>'VARCHAR2'\n,p_display_sequence=>10\n);\n" + END, set()),
    # G17: a column value in a row template (19 Dec 2026)
    ('G17 column value in the row template',
     "begin\nwwv_flow_imp_shared.create_plugin(\n p_id=>wwv_flow_imp.id(62)\n,p_name=>'X'\n,p_partial_template=>'#STATE#'\n,p_report_row_template=>'<li class=\"is-#STATE#\">#APEX$PARTIAL#</li>'\n,p_api_version=>1\n);\nwwv_flow_imp_shared.create_plugin_attribute(\n p_id=>wwv_flow_imp.id(63)\n,p_static_id=>'STATE'\n,p_attribute_type=>'SESSION STATE VALUE'\n);\nend;\n/\n", {'G17'}),
    ('G17 column value with a filter in the row template',
     "begin\nwwv_flow_imp_shared.create_plugin(\n p_id=>wwv_flow_imp.id(62)\n,p_name=>'X'\n,p_partial_template=>'#STATE#'\n,p_report_row_template=>'<li class=\"is-#STATE!ATTR#\">#APEX$PARTIAL#</li>'\n,p_api_version=>1\n);\nwwv_flow_imp_shared.create_plugin_attribute(\n p_id=>wwv_flow_imp.id(63)\n,p_static_id=>'STATE'\n,p_attribute_type=>'SESSION STATE VALUE'\n);\nend;\n/\n", {'G17'}),
    ('G17 not: a fixed setting (Text) in the row template',
     "begin\nwwv_flow_imp_shared.create_plugin(\n p_id=>wwv_flow_imp.id(62)\n,p_name=>'X'\n,p_partial_template=>'#STATE#'\n,p_report_row_template=>'<li class=\"is-#STATE#\">#APEX$PARTIAL#</li>'\n,p_api_version=>1\n);\nwwv_flow_imp_shared.create_plugin_attribute(\n p_id=>wwv_flow_imp.id(63)\n,p_static_id=>'STATE'\n,p_attribute_type=>'TEXT'\n);\nend;\n/\n", set()),
    ('G17 not: the column value in the partial only',
     "begin\nwwv_flow_imp_shared.create_plugin(\n p_id=>wwv_flow_imp.id(62)\n,p_name=>'X'\n,p_partial_template=>'#STATE#'\n,p_report_row_template=>'#APEX$PARTIAL#'\n,p_api_version=>1\n);\nwwv_flow_imp_shared.create_plugin_attribute(\n p_id=>wwv_flow_imp.id(63)\n,p_static_id=>'STATE'\n,p_attribute_type=>'SESSION STATE VALUE'\n);\nend;\n/\n", set()),
    # G18: a dynamic content region without a template (19 Dec 2026)
    ('G18 dynamic content without a template',
     HEAD + page() + "wwv_flow_imp_page.create_page_plug(\n p_id=>wwv_flow_imp.id(64)\n,p_plug_name=>'Note'\n,p_plug_source_type=>'NATIVE_DYNAMIC_CONTENT'\n);\n" + END, {'G18'}),
    ('G18 dynamic content with template null',
     HEAD + page() + "wwv_flow_imp_page.create_page_plug(\n p_id=>wwv_flow_imp.id(64)\n,p_plug_name=>'Note'\n,p_plug_template=>null\n,p_plug_source_type=>'NATIVE_DYNAMIC_CONTENT'\n);\n" + END, {'G18'}),
    ('G18 not: dynamic content with a template',
     HEAD + page() + "wwv_flow_imp_page.create_page_plug(\n p_id=>wwv_flow_imp.id(64)\n,p_plug_name=>'Note'\n,p_plug_template=>4502917002193490937\n,p_plug_source_type=>'NATIVE_DYNAMIC_CONTENT'\n);\n" + END, set()),
    ('G18 not: a region that never shows',
     HEAD + page() + "wwv_flow_imp_page.create_page_plug(\n p_id=>wwv_flow_imp.id(64)\n,p_plug_name=>'Note'\n,p_plug_display_condition_type=>'NEVER'\n,p_plug_source_type=>'NATIVE_DYNAMIC_CONTENT'\n);\n" + END, set()),
    ('G20 cascading list handles a blank parent, optimize refresh on',
     HEAD + page() + "wwv_flow_imp_page.create_page_item(\n p_id=>wwv_flow_imp.id(70)\n,p_name=>'P5_CHILD'\n,p_lov=>wwv_flow_string.join(wwv_flow_t_varchar2(\n'select d, r from t',\n'where nvl(:P5_PARENT, ''X'') <> ''D'''))\n,p_lov_cascade_parent_items=>'P5_PARENT'\n,p_ajax_optimize_refresh=>'Y'\n);\n" + END, {'G20'}),
    ('G20 not: optimize refresh off',
     HEAD + page() + "wwv_flow_imp_page.create_page_item(\n p_id=>wwv_flow_imp.id(70)\n,p_name=>'P5_CHILD'\n,p_lov=>wwv_flow_string.join(wwv_flow_t_varchar2(\n'select d, r from t',\n'where nvl(:P5_PARENT, ''X'') <> ''D'''))\n,p_lov_cascade_parent_items=>'P5_PARENT'\n,p_ajax_optimize_refresh=>'N'\n);\n" + END, set()),
    ('G20 not: query needs the parent',
     HEAD + page() + "wwv_flow_imp_page.create_page_item(\n p_id=>wwv_flow_imp.id(70)\n,p_name=>'P5_CHILD'\n,p_lov=>wwv_flow_string.join(wwv_flow_t_varchar2(\n'select d, r from t',\n'where parent = :P5_PARENT'))\n,p_lov_cascade_parent_items=>'P5_PARENT'\n,p_ajax_optimize_refresh=>'Y'\n);\n" + END, set()),
    ('G20 is null form',
     HEAD + page() + "wwv_flow_imp_page.create_page_item(\n p_id=>wwv_flow_imp.id(70)\n,p_name=>'P5_CHILD'\n,p_lov=>wwv_flow_string.join(wwv_flow_t_varchar2(\n'select d, r from t',\n'where :P5_PARENT is null or parent = :P5_PARENT'))\n,p_lov_cascade_parent_items=>'P5_PARENT'\n,p_ajax_optimize_refresh=>'Y'\n);\n" + END, {'G20'}),
    ('G21 saved report after an item',
     HEAD + page() + "wwv_flow_imp_page.create_page_plug(\n p_id=>wwv_flow_imp.id(20)\n,p_plug_name=>'R'\n,p_plug_source_type=>'NATIVE_IR'\n);\nwwv_flow_imp_page.create_worksheet(\n p_id=>wwv_flow_imp.id(21)\n);\nwwv_flow_imp_page.create_worksheet_column(\n p_id=>wwv_flow_imp.id(22)\n,p_db_column_name=>'A'\n);\n" + "wwv_flow_imp_page.create_page_item(\n p_id=>wwv_flow_imp.id(30)\n,p_name=>'P5_X'\n);\n" + "wwv_flow_imp_page.create_worksheet_rpt(\n p_id=>wwv_flow_imp.id(23)\n,p_application_user=>'U'\n);\n" + END, {'G21'}),
    ('G21 not: reports in the worksheet block',
     HEAD + page() + "wwv_flow_imp_page.create_page_plug(\n p_id=>wwv_flow_imp.id(20)\n,p_plug_name=>'R'\n,p_plug_source_type=>'NATIVE_IR'\n);\nwwv_flow_imp_page.create_worksheet(\n p_id=>wwv_flow_imp.id(21)\n);\nwwv_flow_imp_page.create_worksheet_column(\n p_id=>wwv_flow_imp.id(22)\n,p_db_column_name=>'A'\n);\n" + "wwv_flow_imp_page.create_worksheet_rpt(\n p_id=>wwv_flow_imp.id(23)\n,p_application_user=>'U'\n);\n" + "wwv_flow_imp_page.create_page_item(\n p_id=>wwv_flow_imp.id(30)\n,p_name=>'P5_X'\n);\n" + END, set()),
    ('G21 not: two interactive reports, each one block',
     HEAD + page() + "wwv_flow_imp_page.create_page_plug(\n p_id=>wwv_flow_imp.id(20)\n,p_plug_name=>'R'\n,p_plug_source_type=>'NATIVE_IR'\n);\nwwv_flow_imp_page.create_worksheet(\n p_id=>wwv_flow_imp.id(21)\n);\nwwv_flow_imp_page.create_worksheet_column(\n p_id=>wwv_flow_imp.id(22)\n,p_db_column_name=>'A'\n);\n" + "wwv_flow_imp_page.create_worksheet_rpt(\n p_id=>wwv_flow_imp.id(23)\n,p_application_user=>'U'\n);\n" + "wwv_flow_imp_page.create_page_plug(\n p_id=>wwv_flow_imp.id(20)\n,p_plug_name=>'R'\n,p_plug_source_type=>'NATIVE_IR'\n);\nwwv_flow_imp_page.create_worksheet(\n p_id=>wwv_flow_imp.id(21)\n);\nwwv_flow_imp_page.create_worksheet_column(\n p_id=>wwv_flow_imp.id(22)\n,p_db_column_name=>'A'\n);\n".replace('id(2', 'id(4') + "wwv_flow_imp_page.create_worksheet_rpt(\n p_id=>wwv_flow_imp.id(23)\n,p_application_user=>'U'\n);\n".replace('id(23)', 'id(43)') + END, set()),
    ('G22 import_begin with no target', IMPORT + HEAD + page() + END, {'G22'}),
    ('G22 target without the offset', TARGET.replace('apex_application_install.set_offset(0);\n', '') + IMPORT + HEAD + page() + END, {'G22'}),
    ('G22 target only in a comment', '-- ' + TARGET.replace('\n', '\n-- ') + '\n' + IMPORT + HEAD + page() + END, {'G22'}),
    ('G22 not: the full target', TARGET + IMPORT + HEAD + page() + END, set()),
    # a plug-in to share: imported in App Builder, which replaces the placeholders and names the target
    ('G22 not: a component export with placeholders', '--   Export Type:     Component Export\n'
     + IMPORT.replace('workspace_id=>1', 'workspace_id=>1000000000000000') + HEAD + page() + END, set()),
    ('G22 still: a component export of a real app', '--   Export Type:     Component Export\n' + IMPORT + HEAD + page() + END, {'G22'}),
    ('G23 list query starting with a comment',
     HEAD + page() + "wwv_flow_imp_page.create_page_item(\n p_id=>wwv_flow_imp.id(70)\n,p_name=>'P5_A'\n,p_lov=>wwv_flow_string.join(wwv_flow_t_varchar2(\n'-- the active ones',\n'select d, r from t'))\n);\n" + END, {'G23'}),
    ('G23 list query on one line, starting with a comment',
     HEAD + page() + "wwv_flow_imp_page.create_page_item(\n p_id=>wwv_flow_imp.id(70)\n,p_name=>'P5_A'\n,p_lov=>'/* x */ select d, r from t'\n);\n" + END, {'G23'}),
    ('G23 not: comment after the first line, static list',
     HEAD + page() + "wwv_flow_imp_page.create_page_item(\n p_id=>wwv_flow_imp.id(70)\n,p_name=>'P5_A'\n,p_lov=>wwv_flow_string.join(wwv_flow_t_varchar2(\n'select d, r',\n'-- the active ones',\n'  from t'))\n);\nwwv_flow_imp_page.create_page_item(\n p_id=>wwv_flow_imp.id(71)\n,p_name=>'P5_B'\n,p_lov=>'STATIC2:--;1'\n);\n" + END, set()),
    ('G6 still: remove_flow only named in a text value',
     "begin\nx := 'wwv_flow_imp.remove_flow(';\n" + page() + 'end;\n/\n', {'G6'}),
]


def main():
    wrong = 0
    with tempfile.TemporaryDirectory() as tmp:
        for name, text, expected in CASES:
            got = {f[0] for f in pagecheck.check_file(Path(tmp) / 'x.sql', text)[0]}
            ok = got == expected
            wrong += not ok
            print(('ok     ' if ok else 'WRONG  ') + f'{name}: expected {sorted(expected)}, got {sorted(got)}')
        # G5: two pages, one alias (run through main, as it is checked across files)
        folder = Path(tmp) / 'pages'
        folder.mkdir()
        (folder / 'page_00005_20261205_0900.sql').write_text(HEAD + page('CUSTOMER') + 'end;\n/\n')
        (folder / 'page_00006_20261205_0900.sql').write_text(HEAD + page('CUSTOMER') + 'end;\n/\n')
        rc = pagecheck.main([str(folder)])
        ok = rc == 1
        wrong += not ok
        print(('ok     ' if ok else 'WRONG  ') + 'G5 same alias on two pages')
        # G19: item ids across two versions of one page
        for label, old_body, new_body, want in [
            ('G19 item id kept', item('P5_A', 10, 12), item('P5_A', 10, 12), 0),
            ('G19 item moved id, old id unused', item('P5_A', 10, 12), item('P5_A', 10, 12).replace('id(10)', 'id(99)', 1), 0),
            ('G19 old item id reused', item('P5_A', 10, 12),
             item('P5_A', 10, 12).replace('id(10)', 'id(99)', 1) + item('P5_B', 10, 12), 1),
        ]:
            d = Path(tmp) / label.replace(' ', '_')
            d.mkdir()
            (d / 'page_00005_20261205_0900.sql').write_text(HEAD + page('A5') + old_body + 'end;\n/\n')
            (d / 'page_00005_20261205_1000.sql').write_text(HEAD + page('A5') + new_body + 'end;\n/\n')
            f = d / 'page_00005_20261205_1000.sql'
            got = len(pagecheck.check_item_ids(f, f.read_text()))
            ok = (got > 0) == (want > 0)
            wrong += not ok
            print(('ok     ' if ok else 'WRONG  ') + f'{label}: expected {want}, got {got}')
        # G25 and G26: processes against the page's and the items' attributes
        def proc_(point, code):
            return f"wwv_flow_imp_page.create_page_process(\n p_id=>1\n,p_process_point=>'{point}'\n,p_process_type=>'NATIVE_PLSQL'\n,p_process_name=>'X'\n,p_process_sql_clob=>'{code}'\n);\n"

        def page_(extra=''):
            return f"wwv_flow_imp_page.create_page(\n p_id=>5\n,p_name=>'A'{extra}\n);\n"

        def hid(extra=''):
            return f"wwv_flow_imp_page.create_page_item(\n p_id=>2\n,p_name=>'P5_X'{extra}\n,p_display_as=>'NATIVE_HIDDEN'\n);\n"
        no_ = "\n,p_use_cache_before_default=>'NO'"
        for label, text_, want in [
            ('G25 export after submit', page_() + proc_('AFTER_SUBMIT', 'my_ui.export(1);'), 1), ('G25 page always reloads', page_("\n,p_reload_on_submit=>'A'") + proc_('AFTER_SUBMIT', 'my_ui.export(1);'), 0),
            ('G25 download before the header', page_() + proc_('BEFORE_HEADER', 'my_files.download(1);'), 0), ('G25 only named in a comment', page_() + proc_('AFTER_SUBMIT', '-- my_ui.export(1)\nnull;'), 0),
            ('G26 filled by select into', page_() + hid(no_) + proc_('BEFORE_HEADER', 'select max(a) into :P5_X from t;'), 1), ('G26 filled by :=', page_() + hid(no_) + proc_('BEFORE_HEADER', ':P5_X := 1;'), 1),
            ('G26 a select list too', page_() + hid(no_).replace('NATIVE_HIDDEN', 'NATIVE_SELECT_LIST') + proc_('BEFORE_HEADER', ':P5_X := 1;'), 1),
            ('G30 fields without a place', "p_version_yyyy_mm_dd=>'2026.03.30'\n" + page_('') + "wwv_flow_imp_page.create_page_plug(\n p_id=>wwv_flow_imp.id(7)\n,p_plug_name=>'R'%s\n);\nwwv_flow_imp_page.create_page_item(\n p_id=>wwv_flow_imp.id(8)\n,p_name=>'P5_X'\n,p_item_plug_id=>wwv_flow_imp.id(7)\n);\n" % '', 1), ('G30 with a place', "p_version_yyyy_mm_dd=>'2026.03.30'\n" + page_('') + "wwv_flow_imp_page.create_page_plug(\n p_id=>wwv_flow_imp.id(7)\n,p_plug_name=>'R'%s\n);\nwwv_flow_imp_page.create_page_item(\n p_id=>wwv_flow_imp.id(8)\n,p_name=>'P5_X'\n,p_item_plug_id=>wwv_flow_imp.id(7)\n);\n" % "\n,p_plug_item_display_point=>'ABOVE'", 0),
            ('G30 a 24.2 file', page_('') + "wwv_flow_imp_page.create_page_plug(\n p_id=>wwv_flow_imp.id(7)\n,p_plug_name=>'R'%s\n);\nwwv_flow_imp_page.create_page_item(\n p_id=>wwv_flow_imp.id(8)\n,p_name=>'P5_X'\n,p_item_plug_id=>wwv_flow_imp.id(7)\n);\n" % '', 0),
            ('G29 key column not in the browser', page_('') + "wwv_flow_imp_page.create_worksheet_column(\n p_id=>wwv_flow_imp.id(5)\n,p_db_column_name=>'ID'\n%s,p_available_clientside=>'N'\n);\n" % ",p_is_primary_key=>'Y'\n", 1), ('G29 another column', page_('') + "wwv_flow_imp_page.create_worksheet_column(\n p_id=>wwv_flow_imp.id(5)\n,p_db_column_name=>'ID'\n%s,p_available_clientside=>'N'\n);\n" % '', 0),
            ('G28 weak page colour', page_("\n,p_inline_css=>'body.t-PageBody { background: #fff; }'"), 1), ('G28 strong page colour', page_("\n,p_inline_css=>'body.t-PageBody.t-PageBody { background: #fff; }'"), 0),
            ('G28 no colour', page_("\n,p_inline_css=>'body.t-PageBody { margin: 0; } .x { background: #fff; }'"), 0), ('G28 a part of the page', page_("\n,p_inline_css=>'body.t-PageBody .t-Body { background: #fff; }'"), 0),
            ('G27 long script', page_() + "wwv_flow_imp_page.create_page_da_action(\n p_id=>1\n,p_event_id=>2\n,p_action=>'NATIVE_JAVASCRIPT_CODE'\n,p_attribute_01=>'" + 'x' * 4100 + "'\n);\n", 1),
            ('G27 short script', page_() + "wwv_flow_imp_page.create_page_da_action(\n p_id=>1\n,p_event_id=>2\n,p_action=>'NATIVE_JAVASCRIPT_CODE'\n,p_attribute_01=>'" + 'x' * 3900 + "'\n);\n", 0),
            ('G26 keeps its value', page_() + hid() + proc_('BEFORE_HEADER', ':P5_X := 1;'), 0), ('G26 only read', page_() + hid(no_) + proc_('BEFORE_HEADER', 'select max(a) into :P5_Y from t where b = :P5_X;'), 0),
        ]:
            got = len(pagecheck.check_page_processes(text_))
            ok = got == want
            wrong += not ok
            print(('ok     ' if ok else 'WRONG  ') + f'{label}: expected {want}, got {got}')
        # G24: the release a file is for, against the database's
        rel = Path(tmp) / 'release'
        rel.mkdir()
        (rel / 'page_00005_20261205_0900.sql').write_text(TARGET + IMPORT.replace('p_default_workspace_id=>1', "p_release=>'24.2.4'\n,p_default_workspace_id=>1", 1)
                                                          + HEAD + page('A5') + 'end;\n/\n')
        for label, extra, want in [('G24 same release, other patch', ['--apex', '24.2.9'], 0), ('G24 newer database', ['--apex', '26.1.6'], 1),
                                   ('G24 not asked', [], 0), ('G24 no version given', ['--apex'], 2)]:
            rc = pagecheck.main([str(rel)] + extra)
            ok = rc == want
            wrong += not ok
            print(('ok     ' if ok else 'WRONG  ') + f'{label}: expected {want}, got {rc}')
    total = len(CASES) + 16
    print(f'all {total} cases right' if not wrong else f'{wrong} of {total} cases WRONG')
    return 1 if wrong else 0


if __name__ == '__main__':
    sys.exit(main())
