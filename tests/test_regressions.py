"""Regression cases discovered during the V2.1 audit; fixture files are synthetic."""
import sys, tempfile, unittest, zipfile, json
from pathlib import Path
from datetime import date
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
import engine as E, workbooks as W, studio as S
from test_studio import table,rec,config,Integration

class Reader(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.p=Path(self.tmp.name)/'large-dimension.xlsx'
  ns='http://schemas.openxmlformats.org/spreadsheetml/2006/main';rel='http://schemas.openxmlformats.org/officeDocument/2006/relationships';pkg='http://schemas.openxmlformats.org/package/2006/relationships'
  with zipfile.ZipFile(self.p,'w') as z:
   z.writestr('xl/workbook.xml',f'<workbook xmlns="{ns}" xmlns:r="{rel}"><workbookPr date1904="1"/><sheets><sheet name="Data " sheetId="1" r:id="rId1"/><sheet name="Empty" state="hidden" sheetId="2" r:id="rId2"/></sheets></workbook>')
   z.writestr('xl/_rels/workbook.xml.rels',f'<Relationships xmlns="{pkg}"><Relationship Id="rId1" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Target="worksheets/sheet2.xml"/></Relationships>')
   z.writestr('xl/sharedStrings.xml',f'<sst xmlns="{ns}"><si><t>Order</t></si><si><r><t>Quanti</t></r><r><t>ty</t></r></si></sst>')
   z.writestr('xl/worksheets/sheet1.xml',f'<worksheet xmlns="{ns}"><dimension ref="A1:XFD1048576"/><sheetData><row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row><row r="4"><c r="A4" t="inlineStr"><is><t>001</t></is></c><c r="B4"><v>12</v></c></row><row r="1000000"><c r="A1000000" t="inlineStr"><is><t>002</t></is></c><c r="B1000000"><f>1+2</f><v>3</v></c><c r="C1000000" t="e"><v>#REF!</v></c><c r="D1000000"><f>1+2</f></c></row></sheetData></worksheet>')
   z.writestr('xl/worksheets/sheet2.xml',f'<worksheet xmlns="{ns}"><dimension ref="A1:XFD1048576"/><sheetData/></worksheet>')
 def tearDown(self):self.tmp.cleanup()
 def test_sparse_dimensions(self):
  t=W.load(self.p,'Data ',1);self.assertEqual(t['last_row'],1000000);self.assertEqual([r['row'] for r in t['rows']],[4,1000000]);self.assertEqual(len(t['headers']),4);self.assertEqual(t['headers'][1]['name'],'Quantity');self.assertEqual(t['rows'][0]['values'][0],'001')
 def test_formula_and_error_detection(self):
  t=W.load(self.p,'Data ',1);self.assertEqual(t['rows'][1]['formulas'],[2,4]);self.assertEqual(t['rows'][1]['errors'],[3,4]);self.assertTrue(t['epoch1904'])
 def test_hidden_empty_discovery(self):
  d=W.discover(self.p);self.assertEqual(d[0]['name'],'Data ');self.assertTrue(d[1]['hidden']);self.assertTrue(d[1]['empty'])
 def test_invalid_header(self):
  for row in [0,2,1000001]:
   with self.assertRaises(ValueError):W.load(self.p,'Data ',row)
 def test_invalid_sheet(self):
  with self.assertRaises(ValueError):W.load(self.p,'missing',1)
class RulesRegression(unittest.TestCase):
 def setUp(self):self.s=table([rec(2,['a',15,'2026-12-08',''])]);self.d=table([rec(2,['a',5,'','RUNNING'])])
 def test_numeric_value_picker(self):
  for value in [123,123.0]:
   self.assertEqual(E.display_value(value),'123');self.assertTrue(E.filter_ok({'col':1,'op':'in','value':['123']},[value],None,date.today(),{}))
 def test_invalid_filters(self):
  for r in [{'col':0,'op':'eq','value':'a'},{'col':1,'op':'in','value':[]},{'col':2,'op':'between','value':[3,1]},{'col':3,'op':'date_eq','value':'not a date'},{'col':1,'op':'bogus'}]:
   with self.assertRaises(ValueError):E.plan(self.s,self.d,config(source_filter=r),date.today())
 def test_no_source_status_required(self):
  p=config(source_filter={'col':3,'op':'previous_workday'},destination_filter={'col':4,'side':'destination','op':'eq','value':'RUNNING'});self.assertEqual(len(E.plan(self.s,self.d,p,date(2026,12,9))['changes']),1)
 def test_no_fallback(self):
  p=config(source_filter={'col':3,'op':'previous_workday'});self.assertEqual(E.plan(self.s,self.d,p,date(2026,12,11))['summary']['source_rows'],0)
 def test_source_formula_error(self):
  self.s['rows'][0]['errors']=[2];self.assertEqual(E.plan(self.s,self.d,config(),date.today())['changes'],[])
 def test_duplicate_destination(self):
  self.d['rows'].append(rec(3,['a',7,'','RUNNING']));self.assertEqual(E.plan(self.s,self.d,config(),date.today())['changes'],[])
 def test_no_placeholder_suggestions(self):
  h=[{'col':1,'name':'(Column A)'},{'col':2,'name':'ID'}];self.assertEqual(E.suggest(h,h),[{'source':2,'destination':2}])
 def test_match_key_protection(self):
  p=config();p['operations'][0]['destination']=1
  with self.assertRaises(ValueError):E.plan(self.s,self.d,p,date.today())
 def test_formula_template(self):
  s=table([rec(2,['b',9,'',''])]);d=table([rec(2,['a',1,'',''],[2])]);self.assertEqual(E.plan(s,d,config(unmatched='append',template_row=2),date.today())['appends'],[])
class WorkflowRegression(Integration):
 def test_locked(self):
  p=self.preview();before=self.d.read_bytes();lock=self.d.with_name('~$'+self.d.name);lock.touch()
  with self.assertRaises(PermissionError):S.approve(p['id'],self.owner)
  self.assertEqual(self.d.read_bytes(),before)
 def test_double_approval(self):
  p=self.preview();S.approve(p['id'],self.owner)
  with self.assertRaises(ValueError):S.approve(p['id'],self.owner)
 def test_restore_changed(self):
  p=self.preview();S.approve(p['id'],self.owner);self.d.write_text('ID,Qty,Date,Status\na,99,,RUNNING\n')
  with self.assertRaises(ValueError):S.restore(p['id'],self.owner)
 def test_duplicate_output_formats(self):
  with self.assertRaises(ValueError):self.preview(['original','original'])
 def test_overlap(self):
  with self.assertRaisesRegex(ValueError,'Overlapping'):S.preview({'pairs':[self.p,self.p],'outputs':['original']},self.owner)
# Avoid repeating base tests through the imported/inherited Integration suite.
for name in list(Integration.__dict__):
 if name.startswith('test_'):setattr(WorkflowRegression,name,None)
del Integration
