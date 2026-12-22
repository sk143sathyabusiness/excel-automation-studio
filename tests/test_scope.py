import unittest
from datetime import date
from test_studio import rec,table,config
import engine as E
class ScopeTests(unittest.TestCase):
 def setUp(self):
  self.s=table([rec(2,['a',15,'','']),rec(3,['b',25,'','']),rec(4,['c',35,'',''])]);self.d=table([rec(2,['a',5,'','']),rec(3,['b',10,'','']),rec(4,['c',12,'',''],[2])]);self.today=date.today()
 def changes(self,**kw):return E.plan(self.s,self.d,config(**kw),self.today)['changes']
 def test_source_rows(self):self.assertEqual([x['row'] for x in self.changes(source_rows=[3])],[3])
 def test_destination_rows(self):self.assertEqual([x['row'] for x in self.changes(destination_rows=[2])],[2])
 def test_source_cells(self):self.assertEqual([x['row'] for x in self.changes(source_cells=[[3,2]])],[3])
 def test_destination_cells(self):self.assertEqual([x['row'] for x in self.changes(destination_cells=[[2,2],[4,2]])],[2])
 def test_intersection(self):self.assertFalse(self.changes(source_rows=[2],destination_cells=[[3,2]]))
 def test_wrong_column(self):self.assertFalse(self.changes(source_cells=[[2,1]]))
 def test_bad_rows(self):
  for v in [[],[1],[999],[True],['2']]:
   with self.subTest(v=v),self.assertRaises(ValueError):self.changes(destination_rows=v)
 def test_bad_cells(self):
  for v in [[],[[1,2]],[[2,0]],[[2,5]],[[2]],[[True,2]]]:
   with self.subTest(v=v),self.assertRaises(ValueError):self.changes(destination_cells=v)
 def test_auto_refused(self):
  with self.assertRaisesRegex(ValueError,'fixed file'):self.changes(source_rows=[2],source_auto=True)
 def test_append_refused(self):
  with self.assertRaisesRegex(ValueError,'Appending'):self.changes(destination_cells=[[2,2]],unmatched='append',template_row=2)
 def test_duplicate_not_hidden_by_cell_selection(self):
  self.s['rows'].append(rec(5,['a',55,'','']))
  self.assertFalse(self.changes(source_cells=[[2,2]],destination_cells=[[2,2]]))
 def test_sum_requires_all_source_cells(self):
  self.s['rows'].append(rec(5,['a',55,'','']))
  self.assertFalse(self.changes(source_cells=[[2,2]],destination_cells=[[2,2]],duplicates='sum'))
  self.assertEqual(self.changes(source_cells=[[2,2],[5,2]],destination_cells=[[2,2]],duplicates='sum')[0]['new'],70)
if __name__=='__main__':unittest.main()
