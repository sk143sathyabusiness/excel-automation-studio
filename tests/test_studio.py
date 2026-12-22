import unittest,tempfile,sys,json,csv,shutil,uuid
from pathlib import Path
from datetime import date
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
import engine as E, workbooks as W, studio as S

def rec(row,vals,formulas=()):return dict(row=row,values=vals,formulas=list(formulas))
def table(rows):return dict(headers=[{'col':i+1,'name':x} for i,x in enumerate(['ID','Qty','Date','Status'])],rows=rows,epoch1904=False)
def config(**extra):return dict(matches=[{'source':1,'destination':1}],operations=[{'source':2,'destination':2,'op':'max','blank':'keep'}],**extra)
class Rules(unittest.TestCase):
 def test_week(self):
  for d,prev in [(7,5),(8,7),(9,8),(10,9),(11,10),(12,11),(13,12),(14,12)]:self.assertEqual(E.previous_workday(date(2026,12,d),{}),date(2026,12,prev))
 def test_holiday(self):self.assertEqual(E.previous_workday(date(2026,12,14),{'days':[0,1,2,3,4,5],'holidays':['2026-12-12']}),date(2026,12,11))
 def test_year(self):self.assertEqual(E.previous_workday(date(2027,1,1),{}),date(2026,12,31))
 def test_serial(self):self.assertEqual(E.day(46364),date(2026,12,8));self.assertEqual(E.day(1,True),date(1904,1,2))
 def test_dates(self):self.assertEqual(E.day('08/12/2026'),date(2026,12,8));self.assertIsNone(E.day('not a date'))
 def test_transform(self):
  for op,result in [('replace',2),('add',12),('subtract',8),('multiply',20),('divide',5),('max',10),('min',2),('fill_blank',10)]:self.assertEqual(E.transform(10,2,op),result)
 def test_blank(self):self.assertEqual(E.transform(7,None,'replace'),7);self.assertIsNone(E.transform(7,None,'replace','clear'));self.assertEqual(E.transform(7,None,'replace','zero'),0)
 def test_zero_division(self):
  with self.assertRaises(ValueError):E.transform(7,0,'divide')
 def test_filters(self):
  r={'logic':'AND','rules':[{'col':1,'op':'in','value':[' A ','B']},{'logic':'OR','rules':[{'col':2,'op':'gt','value':20},{'col':3,'op':'previous_workday'}]}]}
  self.assertTrue(E.filter_ok(r,['a',10,'08-12-2026'],None,date(2026,12,9),{}));self.assertFalse(E.filter_ok(r,['c',30,'08-12-2026'],None,date(2026,12,9),{}))
 def test_plan(self):
  s=table([rec(2,[' A ',15,'08-12-2026','']),rec(3,['b',30,'09-12-2026','']),rec(4,['c',4,'08-12-2026',''])]);d=table([rec(2,['a',5,'','RUNNING']),rec(3,['b',5,'','RUNNING']),rec(4,['c',8,'','RUNNING'])]);p=config(source_filter={'col':3,'op':'previous_workday'},destination_filter={'side':'destination','col':4,'op':'eq','value':'RUNNING'});r=E.plan(s,d,p,date(2026,12,9));self.assertEqual([(c['row'],c['new']) for c in r['changes']],[(2,15)])
 def test_protect(self):
  s=table([rec(2,['a',8,'',''])]);d=table([rec(2,['a',1,'',''],[2])]);r=E.plan(s,d,config(),date.today());self.assertFalse(r['changes']);self.assertEqual(r['exceptions'][0]['reason'],'Formula protected')
 def test_duplicate(self):
  s=table([rec(2,['a',8,'','']),rec(3,['a',9,'',''])]);d=table([rec(2,['a',1,'',''])]);self.assertFalse(E.plan(s,d,config(),date.today())['changes']);self.assertEqual(E.plan(s,d,config(duplicates='sum'),date.today())['changes'][0]['new'],17)
 def test_append(self):
  s=table([rec(2,['b',9,'',''])]);d=table([rec(2,['a',1,'',''])]);r=E.plan(s,d,config(unmatched='append',template_row=2),date.today());self.assertEqual(r['appends'][0]['values'],{1:'b',2:9})
 def test_cross_condition(self):
  s=table([rec(2,['a',9,'',''])]);d=table([rec(2,['a',1,'',''])]);p=config();p['operations'][0]['condition']={'col':2,'op':'gt','other':{'side':'destination','col':2}};self.assertEqual(len(E.plan(s,d,p,date.today())['changes']),1)
 def test_arithmetic_replay(self):
  s=table([rec(2,['a',9,'',''])]);d=table([rec(2,['a',1,'',''])]);p=config();p['operations'][0]['op']='add';a=E.plan(s,d,p,date.today());self.assertEqual(a['changes'][0]['new'],10);self.assertFalse(E.plan(s,d,p,date.today(),{a['changes'][0]['event']})['changes'])
class Integration(unittest.TestCase):
 def setUp(self):
  self.tmp=Path(tempfile.mkdtemp(dir=S.ROOT/'Input'));self.s=self.tmp/'source.csv';self.d=self.tmp/'destination.csv';self.s.write_text('ID,Qty,Date,Status\na,15,2026-12-08,\nb,30,2026-12-08,\n',encoding='utf-8');self.d.write_text('ID,Qty,Date,Status\na,5,,RUNNING\nb,40,,RUNNING\n',encoding='utf-8');self.owner='test-'+uuid.uuid4().hex;self.runs=[]
  self.p=config(source=str(self.s),destination=str(self.d),source_sheet='CSV',destination_sheet='CSV',source_header=1,destination_header=1,destination_filter={'side':'destination','col':4,'op':'eq','value':'RUNNING'})
 def tearDown(self):
  for r in self.runs:
   for folder in ['Reports','Backups']:shutil.rmtree(S.DATA/folder/r,ignore_errors=True)
   S.PREVIEWS.pop(r,None)
   with S.connect() as c:c.execute('DELETE FROM events WHERE run=?',(r,));c.execute('DELETE FROM runs WHERE id=?',(r,))
  shutil.rmtree(self.tmp,ignore_errors=True)
 def preview(self,outputs=['original']):
  r=S.preview({'pairs':[self.p],'outputs':outputs},self.owner);self.runs.append(r['id']);return r
 def test_discovery(self):self.assertEqual(W.discover(self.s)[0]['name'],'CSV');self.assertEqual(W.load(self.s,'CSV',1)['headers'][1]['name'],'Qty')
 def test_preview_approval_restore(self):
  before=self.d.read_bytes();p=self.preview(['original','json','csv','pdf','pdf_custom']);self.assertEqual(p['pairs'][0]['summary']['updates'],1);self.assertEqual(self.d.read_bytes(),before);r=S.approve(p['id'],self.owner);self.assertEqual(r['status'],'verified',r);self.assertEqual(float(W.csv_rows(self.d)[1][1]),15);self.assertTrue((S.DATA/'Reports'/p['id']/'1-pdf.pdf').exists());S.restore(p['id'],self.owner);self.assertEqual(self.d.read_bytes(),before)
 def test_preview_export(self):
  p=self.preview(['original']);before=self.d.read_bytes();folder=S.DATA/'Reports'/p['id']
  out=S.export_preview(p['id'],self.owner,0,['xlsx','csv','json','pdf']);self.assertEqual(out['reports'],['1-results.xlsx','1-results.csv','1-results.json','1-results.pdf'])
  for n in out['reports']:self.assertTrue((folder/n).is_file() and (folder/n).stat().st_size>0,n)
  self.assertEqual(self.d.read_bytes(),before)
  t=W.load(folder/'1-results.xlsx','Results',1);self.assertEqual([h['name'] for h in t['headers']],['ID','Qty','Date','Status']);self.assertEqual([(r['row'],float(r['values'][1])) for r in t['rows']],[(2,15),(3,40)])
  with self.assertRaises(ValueError):S.export_preview(p['id'],self.owner,0,['exe'])
  with self.assertRaises(ValueError):S.export_preview(p['id'],self.owner,5,['csv'])
 def test_preview_export_zip(self):
  import zipfile
  p=self.preview(['original']);before=self.d.read_bytes();folder=S.DATA/'Reports'/p['id']
  out=S.export_preview(p['id'],self.owner,0,['zip']);self.assertEqual(out['reports'],['1-results.zip']);self.assertEqual(self.d.read_bytes(),before)
  with zipfile.ZipFile(folder/'1-results.zip') as z:
   names=sorted(z.namelist());self.assertEqual(names,['1-exceptions.csv','1-results.csv','1-results.json','1-results.pdf','1-results.xlsx'])
   self.assertTrue(z.read('1-results.csv').lstrip(b'\xef\xbb\xbf').startswith(b'ID,Qty,Date,Status'))
   self.assertGreater(len(z.read('1-results.pdf')),100)
  with self.assertRaises(ValueError):S.export_preview(p['id'],self.owner,0,['zip','csv'])
  with self.assertRaises(ValueError):S.export_preview(p['id'],self.owner,0,['a','b','c','d','e','f'])
 def test_xlsx_export_types(self):
  f=self.tmp/'plain.xlsx';W.xlsx_export(f,['Text','Number','Flag','Empty'],[['=1+1',2.5,True,None],['a<b & c\x00',7,False,'']])
  t=W.load(f,'Results',1);self.assertEqual([r['values'] for r in t['rows']],[['=1+1',2.5,True,None],['a<b & c',7,False,None]])
  self.assertEqual(W.discover(f)[0]['name'],'Results')
 def test_workflow_and_schedule_management(self):
  name='test-wf-'+uuid.uuid4().hex;owner='test-sched-'+uuid.uuid4().hex
  try:
   S.workflow_save(name,{'pairs':[self.p],'outputs':['original']})
   with S.connect() as c:c.execute('INSERT OR REPLACE INTO schedules VALUES (?,?,?,?,?)',(name,'09:00',1,'',owner))
   for builtin in ('Atlas PPC — Overall Meeting','A5 Towel — Sum by key copy'):
    with self.assertRaisesRegex(ValueError,'Built-in'):S.workflow_delete(builtin)
   with self.assertRaisesRegex(ValueError,'not found'):S.schedule_delete(name,'other-'+owner)
   r=S.schedule_run(name,owner);self.runs.append(r['id']);self.assertEqual(r['pairs'][0]['summary']['updates'],1)
   S.schedule_delete(name,owner)
   with self.assertRaisesRegex(ValueError,'not found'):S.schedule_run(name,owner)
   with S.connect() as c:c.execute('INSERT OR REPLACE INTO schedules VALUES (?,?,?,?,?)',(name,'09:00',1,'',owner))
   S.workflow_delete(name)
   with S.connect() as c:
    self.assertIsNone(c.execute('SELECT 1 FROM workflows WHERE name=?',(name,)).fetchone());self.assertIsNone(c.execute('SELECT 1 FROM schedules WHERE name=?',(name,)).fetchone())
   with self.assertRaisesRegex(ValueError,'not found'):S.workflow_delete(name)
  finally:
   with S.connect() as c:c.execute('DELETE FROM workflows WHERE name=?',(name,));c.execute('DELETE FROM schedules WHERE name=?',(name,))
 def test_stale(self):
  p=self.preview();self.d.write_text('ID,Qty,Date,Status\na,10,,RUNNING\n');
  with self.assertRaisesRegex(ValueError,'changed'):S.approve(p['id'],self.owner)
 def test_owner(self):
  p=self.preview()
  with self.assertRaises(PermissionError):S.get_preview(p['id'],'other')
 def test_header_validation(self):
  self.p['source_required_headers']={'2':'Wrong'}
  with self.assertRaisesRegex(ValueError,'header mismatch'):self.preview()
 def test_multi_pairs(self):
  d2=self.tmp/'other.csv';shutil.copy2(self.d,d2);p2=dict(self.p,destination=str(d2));r=S.preview({'pairs':[self.p,p2],'outputs':['original']},self.owner);self.runs.append(r['id']);a=S.approve(r['id'],self.owner);self.assertEqual(a['status'],'verified',a);self.assertEqual(len(a['files_saved']),2)
if __name__=='__main__':unittest.main(verbosity=2)
