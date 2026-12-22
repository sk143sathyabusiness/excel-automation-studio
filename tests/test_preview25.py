import json, unittest
import test_studio as T
S=T.S; W=T.W

class PreviewTests(unittest.TestCase):
 setUp=T.Integration.setUp
 tearDown=T.Integration.tearDown
 preview=T.Integration.preview
 def revision(self, p, selection, outputs=['original']):
  r=S.revise(p['id'],self.owner,[selection],outputs);self.runs.append(r['id']);return r
 def page(self,p,kind):return S.review_page(S.get_preview(p['id'],self.owner),0,kind,0)
 def test_v25_original_filtered_final(self):
  self.p['source_filter']={'col':2,'op':'gt','value':20};before=self.d.read_bytes();p=self.preview();self.assertEqual(self.page(p,'source_original')['total'],2);self.assertEqual(self.page(p,'source_filtered')['total'],1);self.assertEqual(self.page(p,'destination_original')['total'],2);self.assertEqual(self.page(p,'matched')['total'],1);self.assertEqual(self.page(p,'final')['total'],2);self.assertEqual(self.d.read_bytes(),before)
 def test_v25_selective_revision(self):
  before=self.d.read_bytes();p=self.preview();self.assertEqual(self.page(p,'final')['rows'][0][2],15);r=self.revision(p,{'exclude_cells':['B2']},['csv','json']);self.assertEqual(r['pairs'][0]['summary']['updates'],0);self.assertEqual(self.page(r,'final')['rows'][0][2],'5');self.assertEqual(self.d.read_bytes(),before)
  with self.assertRaisesRegex(ValueError,'already'):S.approve(p['id'],self.owner)
  receipt=S.approve(r['id'],self.owner);self.assertEqual(receipt['status'],'exported / no original changes');self.assertEqual(self.d.read_bytes(),before)
 def test_v25_exclude_row_and_column(self):
  for selection in ({'exclude_rows':[2]},{'exclude_columns':[2]}):
   p=self.preview();r=self.revision(p,selection);self.assertEqual(r['pairs'][0]['summary']['updates'],0)
 def test_v25_injected_cell_rejected(self):
  p=self.preview()
  for selection in ({'exclude_cells':['A1']},{'exclude_rows':[999]},{'exclude_columns':[5]},{'exclude_appends':[99]}):
   with self.assertRaises(ValueError):self.revision(p,selection)
 def test_v25_revision_stale(self):
  p=self.preview();self.d.write_text('ID,Qty,Date,Status\na,11,,RUNNING\n')
  with self.assertRaisesRegex(ValueError,'changed'):self.revision(p,{})
 def test_v25_output_invalid(self):
  p=self.preview()
  for o in ([],['bad'],['new_sheet']):
   with self.assertRaises(ValueError):self.revision(p,{},o)
 def test_v25_comparison(self):
  p=self.preview();r=self.page(p,'comparison')['rows'][0];self.assertEqual(r[3:5],['5',15]);self.assertEqual(self.page(p,'final')['rows'][0][2],15)
 def test_v25_append_exclusion(self):
  self.s.write_text('ID,Qty,Date,Status\nz,99,,\n');self.p.update(unmatched='append',template_row=2);p=self.preview();self.assertEqual(p['pairs'][0]['summary']['appends'],1);r=self.revision(p,{'exclude_appends':[2]});self.assertEqual(r['pairs'][0]['summary']['appends'],0);self.assertEqual(self.page(r,'final')['total'],2)
 def test_v25_library_owner(self):
  try:
   S.prompt_library(self.owner,'template','Example',{'input':'Match ID'});self.assertEqual(S.prompt_library(self.owner)[0]['data']['input'],'Match ID');self.assertEqual(S.prompt_library(self.owner+'other'),[])
   with self.assertRaises(ValueError):S.prompt_library(self.owner,'unknown','Example',{})
  finally:
   with S.connect() as c:c.execute('DELETE FROM prompt_library WHERE owner=?',(self.owner,))
