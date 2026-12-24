import unittest,sys,tempfile,shutil
from pathlib import Path
from datetime import date
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
import engine as E, workbooks as W

def rec(row,vals,formulas=()):return dict(row=row,values=vals,formulas=list(formulas))
def table(rows,heads=None):return dict(headers=[{'col':i+1,'name':x} for i,x in enumerate(heads or ['ID','Qty'])],rows=rows,epoch1904=False)
def cfg(**extra):
    c=dict(matches=[{'source':1,'destination':1}],operations=[{'source':2,'destination':2,'op':'copy'}]);c.update(extra);return c
def run(src,dst,today=date(2026,12,21),**extra):return E.plan(src,dst,cfg(**extra),today)

class MoveEngine(unittest.TestCase):
    def test_clears_copy_source(self):
        s=table([rec(2,['a',5]),rec(3,['b',7])]);d=table([rec(2,['a',0]),rec(3,['b',0])])
        r=run(s,d,move=True)
        self.assertEqual([(c['new'],c['old']) for c in r['changes']],[(5,0),(7,0)])
        self.assertEqual(sorted((c['row'],c['col'],c['old']) for c in r['clears']),[(2,2,5),(3,2,7)])
        self.assertEqual(r['summary']['source_clears'],2)
        self.assertEqual(sorted(r['clears'][0]['rows']),[2])
    def test_no_clears_without_move(self):
        s=table([rec(2,['a',5])]);d=table([rec(2,['a',0])])
        r=run(s,d);self.assertEqual(r['clears'],[]);self.assertEqual(r['summary']['source_clears'],0)
    def test_formula_source_never_cleared(self):
        s=table([rec(2,['a',5],[2])]);d=table([rec(2,['a',0])])
        r=run(s,d,move=True);self.assertEqual([c['new'] for c in r['changes']],[5]);self.assertEqual(r['clears'],[])
    def test_unchanged_value_is_not_cleared(self):
        s=table([rec(2,['a',5])]);d=table([rec(2,['a',5])])
        r=run(s,d,move=True);self.assertEqual(r['changes'],[]);self.assertEqual(r['clears'],[])
    def test_one_clear_for_shared_source_cell(self):
        s=table([rec(2,['a',5,''])],['ID','Qty','Extra']);d=table([rec(2,['a',0,0])],['ID','Qty','Extra'])
        r=run(s,d,move=True,operations=[{'source':2,'destination':2,'op':'copy'},{'source':2,'destination':3,'op':'copy'}])
        self.assertEqual(len(r['changes']),2);self.assertEqual(len(r['clears']),1);self.assertEqual(r['clears'][0]['rows'],[2])
    def test_unmatched_source_still_reported(self):
        s=table([rec(2,['a',5]),rec(3,['z',9])]);d=table([rec(2,['a',0])])
        r=run(s,d,move=True)
        self.assertIn('Unmatched source',[e['reason'] for e in r['exceptions']]);self.assertEqual([(c['row'],c['col']) for c in r['clears']],[(2,2)])
    def test_grouped_mode_refuses_move(self):
        s=table([rec(2,['a',5])]);d=table([rec(2,['a',0])])
        with self.assertRaises(ValueError):E.plan_grouped(s,d,cfg(move=True,operations=[{'source':2,'destination':2,'op':'replace','aggregate':'sum'}]),date(2026,12,21))

class MoveWriter(unittest.TestCase):
    def test_csv_clear_and_verify(self):
        d=Path(tempfile.mkdtemp());p=d/'d.csv';p.write_text('ID,Qty\na,5\n',encoding='utf-8')
        try:
            checks=W.apply_group(p,[dict(sheet='CSV',changes=[dict(row=2,col=2,old='5',new=None)],appends=[])])
            self.assertEqual(checks,[('CSV',2,2,'')])
            self.assertEqual(W.csv_rows(p),[['ID','Qty'],['a','']])
        finally:shutil.rmtree(d,ignore_errors=True)
    def test_xlsx_clear(self):
        import xlsx_patch
        d=Path(tempfile.mkdtemp());p=d/'d.xlsx'
        try:
            W.xlsx_export(p,['ID','Qty'],[['a',5]])
            checks=xlsx_patch.apply_group(p,[dict(sheet='Results',changes=[dict(row=2,col=2,old=5,new=None)],appends=[])])
            self.assertEqual(checks,[('Results',2,2,None)])
            self.assertEqual(W.load(str(p),'Results',1)['rows'][0]['values'],[ 'a',None])
        finally:shutil.rmtree(d,ignore_errors=True)

if __name__=='__main__':unittest.main()
