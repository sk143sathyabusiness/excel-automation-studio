import unittest,sys,tempfile,shutil,json,csv,uuid
from pathlib import Path
from datetime import date
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
import engine as E, workbooks as W, studio as S

def rec(row,vals,formulas=()):return dict(row=row,values=vals,formulas=list(formulas))
def table(rows,heads=None):return dict(headers=[{'col':i+1,'name':x} for i,x in enumerate(heads or ['ID','Qty','Date','Status'])],rows=rows,epoch1904=False)
def cfg(**extra):
    c=dict(matches=[{'source':1,'destination':1}],operations=[{'source':2,'destination':2,'op':'replace','aggregate':'sum','blank':'keep'}]);c.update(extra);return c
def run(src,dst,today=date(2026,12,21),**extra):return E.plan_grouped(src,dst,cfg(**extra),today)

class AggregateEngine(unittest.TestCase):
    def test_sum_many_to_one(self):
        s=table([rec(2,['a',10,'','']),rec(3,['a',15,'','']),rec(4,['b',7,'',''])]);d=table([rec(2,['a',1,'','']),rec(3,['b',1,'',''])])
        r=run(s,d);self.assertEqual([(c['row'],c['new'],c['group_count']) for c in r['changes']],[(2,25,2),(3,7,1)])
        self.assertEqual(r['changes'][0]['source_rows'],[2,3]);self.assertEqual(r['changes'][0]['source_row'],2);self.assertEqual(r['summary']['groups'],2)
    def test_sum_integral_int(self):
        s=table([rec(2,['a',1.5,'','']),rec(3,['a',2.5,'',''])]);d=table([rec(2,['a',1,'',''])])
        r=run(s,d);self.assertIsInstance(r['changes'][0]['new'],int);self.assertEqual(r['changes'][0]['new'],4)
    def test_max_min_count(self):
        s=table([rec(2,['a',10,'','']),rec(3,['a',25,'','']),rec(4,['a',3,'',''])])
        for agg,expect in [('max',25),('min',3),('count',3)]:
            d=table([rec(2,['a',1,'',''])]);r=run(s,d,operations=[{'source':2,'destination':2,'op':'replace','aggregate':agg,'blank':'keep'}]);self.assertEqual(r['changes'][0]['new'],expect,agg)
    def test_non_numeric_skipped(self):
        s=table([rec(2,['a',10,'','']),rec(3,['a','n/a','','']),rec(4,['a','','',''])])
        d=table([rec(2,['a',1,'',''])])
        r=run(s,d);self.assertEqual([c['new'] for c in r['changes']],[10]);self.assertEqual(r['changes'][0]['group_count'],3);self.assertEqual(r['changes'][0]['source_rows'],[2])
    def test_all_blank_keeps_destination(self):
        s=table([rec(2,['a','','','']),rec(3,['a','x','',''])]);d=table([rec(2,['a',5,'',''])])
        r=run(s,d);self.assertFalse(r['changes']);self.assertEqual(r['summary']['unchanged'],1)
        r=run(s,d,operations=[{'source':2,'destination':2,'op':'replace','aggregate':'sum','blank':'zero'}]);self.assertEqual(r['changes'][0]['new'],0)
        r=run(s,d,operations=[{'source':2,'destination':2,'op':'replace','aggregate':'sum','blank':'clear'}]);self.assertIsNone(r['changes'][0]['new'])
    def test_first_last(self):
        s=table([rec(2,['a','x','','']),rec(3,['a','y','',''])]);d=table([rec(2,['a','z','',''])])
        for agg,expect in [('first','x'),('last','y')]:
            r=run(s,d,operations=[{'source':2,'destination':2,'op':'replace','aggregate':agg,'blank':'keep'}]);self.assertEqual(r['changes'][0]['new'],expect)
    def test_latest_earliest_date(self):
        s=table([rec(2,['a','01/12/2026','','']),rec(3,['a','15/12/2026','','']),rec(4,['a','08/12/2026','','']),rec(5,['a','bad','',''])])
        d=table([rec(2,['a','','',''])])
        r=run(s,d,operations=[{'source':2,'destination':2,'op':'replace','aggregate':'latest','blank':'keep'}]);self.assertEqual(r['changes'][0]['new'],'15/12/2026');self.assertEqual(r['changes'][0]['source_rows'],[2,3,4])
        r=run(s,d,operations=[{'source':2,'destination':2,'op':'replace','aggregate':'earliest','blank':'keep'}]);self.assertEqual(r['changes'][0]['new'],'01/12/2026')
    def test_serial_date(self):
        s=table([rec(2,['a',46364,'','']),rec(3,['a',46360,'',''])]);d=table([rec(2,['a','','',''])])
        r=run(s,d,operations=[{'source':2,'destination':2,'op':'replace','aggregate':'latest','blank':'keep'}]);self.assertEqual(r['changes'][0]['new'],46364)
    def test_add_operation(self):
        s=table([rec(2,['a',10,'','']),rec(3,['a',15,'',''])]);d=table([rec(2,['a',1,'',''])])
        r=run(s,d,operations=[{'source':2,'destination':2,'op':'add','aggregate':'sum','blank':'keep'}]);self.assertEqual(r['changes'][0]['new'],26)
    def test_nonnegative_integer(self):
        s=table([rec(2,['a',-5,'',''])]);d=table([rec(2,['a',1,'',''])])
        r=run(s,d,operations=[{'source':2,'destination':2,'op':'replace','aggregate':'sum','blank':'keep','nonnegative_integer':True}]);self.assertIn('Expected nonnegative integer quantity',[e['reason'] for e in r['exceptions']])
    def test_formula_protected(self):
        s=table([rec(2,['a',10,'',''])]);d=table([rec(2,['a',1,'',''],[2])])
        r=run(s,d);self.assertFalse(r['changes']);self.assertEqual(r['exceptions'][0]['reason'],'Formula protected')
    def test_destination_error_protected(self):
        s=table([rec(2,['a',10,'',''])]);d=table([rec(2,['a',1,'',''])])
        d['rows'][0]['errors']=[2];r=run(s,d);self.assertEqual(r['exceptions'][0]['reason'],'Destination Excel error')
    def test_source_error_rejected(self):
        s=table([rec(2,['a',10,'',''])]);s['rows'][0]['errors']=[2];d=table([rec(2,['a',1,'',''])])
        r=run(s,d);self.assertEqual(r['exceptions'][0]['reason'],'Source Excel error')
    def test_incomplete_and_unmatched(self):
        s=table([rec(2,['',10,'','']),rec(3,['z',5,'',''])]);d=table([rec(2,['a',1,'','']),rec(3,['',1,'',''])])
        r=run(s,d);reasons=[e['reason'] for e in r['exceptions']]
        self.assertIn('Incomplete source key',reasons);self.assertIn('Incomplete key',reasons);self.assertIn('Unmatched source',reasons);self.assertIn('No source match',reasons)
    def test_duplicate_destination_key(self):
        s=table([rec(2,['a',10,'',''])]);d=table([rec(2,['a',1,'','']),rec(3,['a',2,'',''])])
        r=run(s,d);self.assertFalse(r['changes']);self.assertEqual(r['exceptions'][0]['reason'],'Duplicate destination key')
    def test_guard(self):
        s=table([rec(2,['a',1,'x','']),rec(3,['a',2,'x',''])]);d=table([rec(2,['a',5,'x',''])])
        r=run(s,d,duplicate_guard=[{'source':1,'destination':1},{'source':3,'destination':3}]);self.assertEqual(r['exceptions'][0]['reason'],'Duplicate guard (source)')
    def test_unmatched_skip(self):
        s=table([rec(2,['z',5,'',''])]);d=table([rec(2,['a',1,'',''])])
        r=run(s,d,unmatched='skip');self.assertEqual([e['reason'] for e in r['exceptions']],['No source match'])
    def test_append_rejected(self):
        s=table([rec(2,['a',10,'',''])]);d=table([rec(2,['a',1,'',''])])
        with self.assertRaisesRegex(ValueError,'cannot append'):run(s,d,unmatched='append')
    def test_unknown_aggregate(self):
        s=table([rec(2,['a',10,'',''])]);d=table([rec(2,['a',1,'',''])])
        with self.assertRaisesRegex(ValueError,'Unknown aggregate'):run(s,d,operations=[{'source':2,'destination':2,'op':'replace','aggregate':'median'}])
    def test_one_op_per_destination(self):
        s=table([rec(2,['a',10,'',''])]);d=table([rec(2,['a',1,'',''])])
        with self.assertRaises(ValueError):run(s,d,operations=[{'source':2,'destination':2,'op':'replace','aggregate':'sum'},{'source':2,'destination':2,'op':'replace','aggregate':'max'}])
    def test_filter_before_group(self):
        s=table([rec(2,['a',10,'','']),rec(3,['a',15,'',''])]);d=table([rec(2,['a',1,'',''])])
        r=run(s,d,source_filter={'side':'source','col':2,'op':'gt','value':12});self.assertEqual(r['changes'][0]['new'],15);self.assertEqual(r['summary']['source_rows'],1)
    def test_destination_filter(self):
        s=table([rec(2,['a',10,'',''])]);d=table([rec(2,['a',1,'','']),rec(3,['b',0,'',''])])
        r=run(s,d,destination_filter={'side':'destination','col':2,'op':'gt','value':0});self.assertEqual([c['row'] for c in r['changes']],[2])
    def test_unchanged_not_emitted(self):
        s=table([rec(2,['a',5,'',''])]);d=table([rec(2,['a',5,'',''])])
        r=run(s,d);self.assertFalse(r['changes']);self.assertEqual(r['summary']['unchanged'],1)
    def test_arithmetic_replay(self):
        s=table([rec(2,['a',5,'',''])]);d=table([rec(2,['a',1,'',''])])
        r=run(s,d,operations=[{'source':2,'destination':2,'op':'add','aggregate':'sum'}]);ev=r['changes'][0]['event'];self.assertTrue(ev)
        s2=table([rec(2,['a',5,'',''])]);d2=table([rec(2,['a',6,'',''])])
        r2=E.plan_grouped(s2,d2,cfg(operations=[{'source':2,'destination':2,'op':'add','aggregate':'sum'}]),date(2026,12,21),used={ev})
        self.assertFalse(r2['changes']);self.assertTrue(any('already applied' in e['reason'] for e in r2['exceptions']))
    def test_old_plan_unchanged(self):
        s=table([rec(2,['a',10,'',''])]);d=table([rec(2,['a',1,'',''])])
        r=E.plan(s,d,{'matches':[{'source':1,'destination':1}],'operations':[{'source':2,'destination':2,'op':'replace','blank':'keep'}]},date(2026,12,21))
        self.assertEqual(r['changes'][0]['new'],10);self.assertNotIn('aggregate',r['changes'][0])

class GroupedIntegration(unittest.TestCase):
    def setUp(self):
        self.tmp=Path(tempfile.mkdtemp(dir=S.ROOT/'Input'));self.s=self.tmp/'source.csv';self.d=self.tmp/'destination.csv'
        self.s.write_text('ID,Qty,Date,Status\na,10,,RUNNING\na,15,,RUNNING\nb,7,,DONE\n',encoding='utf-8')
        self.d.write_text('ID,Qty,Date,Status\na,1,,RUNNING\nb,2,,RUNNING\n',encoding='utf-8')
        self.owner='test-'+uuid.uuid4().hex;self.runs=[]
        self.p={'source':str(self.s),'destination':str(self.d),'source_sheet':'CSV','destination_sheet':'CSV','source_header':1,'destination_header':1,'mode':'grouped',
            'matches':[{'source':1,'destination':1}],'operations':[{'source':2,'destination':2,'op':'replace','aggregate':'sum','blank':'keep'}],'duplicate_guard':[],'append_fields':[],
            'destination_filter':{'side':'destination','col':4,'op':'eq','value':'RUNNING'}}
    def tearDown(self):
        for r in self.runs:
            for folder in ['Reports','Backups']:shutil.rmtree(S.DATA/folder/r,ignore_errors=True)
            S.PREVIEWS.pop(r,None)
            with S.connect() as c:c.execute('DELETE FROM events WHERE run=?',(r,));c.execute('DELETE FROM runs WHERE id=?',(r,))
        shutil.rmtree(self.tmp,ignore_errors=True)
    def preview(self,outputs=['original','csv']):
        r=S.preview({'pairs':[self.p],'outputs':outputs},self.owner);self.runs.append(r['id']);return r
    def test_grouped_preview_approve_restore(self):
        before=self.d.read_bytes();r=self.preview();self.assertEqual(r['pairs'][0]['summary']['updates'],2);self.assertEqual(r['pairs'][0]['mode'],'grouped');self.assertEqual(self.d.read_bytes(),before)
        receipt=S.approve(r['id'],self.owner);self.assertEqual(receipt['status'],'verified',receipt);rows=W.csv_rows(self.d);self.assertEqual(float(rows[1][1]),25);self.assertEqual(float(rows[2][1]),7)
        S.restore(r['id'],self.owner);self.assertEqual(self.d.read_bytes(),before)
    def test_row_mode_unchanged(self):
        p=dict(self.p);p['mode']='row';r=S.preview({'pairs':[p],'outputs':['original']},self.owner);self.runs.append(r['id']);self.assertEqual(r['pairs'][0]['summary']['updates'],1);self.assertEqual(r['pairs'][0]['mode'],'row')
    def test_compare_readonly(self):
        before=self.d.read_bytes();r=S.compare({'pairs':[dict(self.p,mode='row')],'outputs':['original']});self.assertEqual(self.d.read_bytes(),before)
        x=r['pairs'][0];self.assertTrue(r['read_only']);self.assertEqual(x['summary']['old']['updates'],1);self.assertEqual(x['summary']['new']['updates'],2)
        self.assertEqual(x['summary']['diff']['only_new'],1);self.assertEqual(x['summary']['diff']['same'],1);self.assertEqual(x['diff'][0]['cell'],'B2');self.assertEqual(x['diff'][0]['new_plan'],25)
        with S.connect() as c:self.assertIsNone(c.execute('SELECT 1 FROM runs WHERE owner=?',(self.owner,)).fetchone())
    def test_compare_same(self):
        self.s.write_text('ID,Qty,Date,Status\na,25,,RUNNING\nb,7,,DONE\n',encoding='utf-8')
        x=S.compare({'pairs':[self.p]})['pairs'][0];self.assertEqual(x['summary']['diff']['same'],2);self.assertEqual(x['summary']['diff']['value_differs'],0)

if __name__=='__main__':unittest.main(verbosity=2)
