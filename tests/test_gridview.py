import unittest, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tests'))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from datetime import date
from test_studio import rec,table,config
import gridview as G
import engine as E
class GridTests(unittest.TestCase):
 def setUp(self):
  self.t=table([rec(2,['B',10,'RUNNING','2026-12-08']),rec(3,['A',2,'DONE','2026-12-08']),rec(4,['C',None,'running','2026-12-07']),rec(5,['D',100,'RUNNING','2026-12-08'])]);self.now=date(2026,12,9)
 def rule(self,op,col,value=None):return {'op':op,'col':col,'value':value,'side':'source'}
 def q(self,**kw):return G.query(self.t,{'columns':[1,2,3,4],**kw},self.now)
 def test_sort_numeric(self):self.assertEqual([r['row'] for r in self.q(sort={'col':2,'direction':'asc'})['rows']],[3,2,5,4])
 def test_sort_desc(self):self.assertEqual([r['row'] for r in self.q(sort={'col':2,'direction':'desc'})['rows']],[5,2,3,4])
 def test_normalized_values(self):self.assertEqual(G.values(self.t,{'col':3},self.now)['values'],[{'value':'DONE','count':1},{'value':'RUNNING','count':3}])
 def test_checklist(self):self.assertEqual(self.q(filter=self.rule('in',3,['RUNNING']))['total'],3)
 def test_exclusions(self):self.assertEqual(self.q(filter=self.rule('not_in',3,['DONE']))['total'],3)
 def test_date_and_status(self):self.assertEqual(self.q(filter={'logic':'AND','rules':[self.rule('previous_workday',4),self.rule('in',3,['RUNNING'])]})['total'],2)
 def test_blank(self):self.assertEqual(self.q(filter=self.rule('in',2,['']))['rows'][0]['row'],4)
 def test_zero_matches(self):self.assertEqual(self.q(filter=self.rule('in',3,['MISSING']))['total'],0)
 def test_search(self):self.assertEqual(G.values(self.t,{'col':3,'search':'run'},self.now)['total'],1)
 def test_jump(self):self.assertEqual(self.q(start_row=4)['rows'][0]['row'],4)
 def test_invalid_filter(self):
  with self.assertRaises(ValueError):self.q(filter=self.rule('in',3,[]))
 def test_invalid_column(self):
  with self.assertRaises(ValueError):self.q(columns=[0])
 def test_filter_plan_consistency(self):
  rule=self.rule('in',3,['RUNNING']);dst=table([rec(2,['B',1,'','']),rec(3,['A',1,'','']),rec(5,['D',1,'',''])]);p=E.plan(self.t,dst,config(source_filter=rule),self.now);self.assertEqual({r['row'] for r in p['changes']},{2,5});self.assertEqual(self.q(filter=rule)['total'],3)
