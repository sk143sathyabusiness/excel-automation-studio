"""Read-only audit: legacy vs sum-by-key plan on temp copies of the real Input workbooks.
Never points writes at Input/; verifies original SHA-256 unchanged."""
import sys,tempfile,shutil,hashlib,json
from pathlib import Path
from datetime import date
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/'backend'))
import engine as E, workbooks as W

SRC=ROOT/'Input'/'WIP A5 TOWEL...._copy only the cutting sweing and packing from here to overall sheet.xlsx'
DST=ROOT/'Input'/'A5 Towel Status  NOV -2026.xlsx'

def sha(p):
    h=hashlib.sha256()
    with open(p,'rb') as f:
        for b in iter(lambda:f.read(1<<20),b''):h.update(b)
    return h.hexdigest()

def main():
    before={p.name:sha(p) for p in (SRC,DST)}
    td=Path(tempfile.mkdtemp(prefix='studio-audit-'));s=td/SRC.name;d=td/DST.name
    shutil.copy2(SRC,s);shutil.copy2(DST,d)
    try:
        src=W.load(s,'WIP-2026',3);dst=W.load(d,'NOV',2)
        base={'matches':[{'source':3,'destination':7},{'source':4,'destination':8}],
              'operations':[{'source':18,'destination':18,'op':'replace','blank':'keep','nonnegative_integer':True},
                            {'source':26,'destination':20,'op':'replace','blank':'keep','nonnegative_integer':True},
                            {'source':30,'destination':23,'op':'replace','blank':'keep','nonnegative_integer':True}],
              'unmatched':'report','duplicates':'review'}
        old=E.plan(src,dst,dict(base),date(2026,12,21))
        new=E.plan_grouped(src,dst,dict(base,mode='grouped',operations=[dict(o,aggregate='sum') for o in base['operations']]),date(2026,12,21))
        print('LEGACY row plan:',json.dumps(old['summary']))
        print('GROUPED sum plan:',json.dumps(new['summary']))
        om={(c['row'],c['col']):c['new'] for c in old['changes']};nm={(c['row'],c['col']):c['new'] for c in new['changes']}
        for k in sorted(set(om)|set(nm)):
            c=next((x for x in new['changes'] if (x['row'],x['col'])==k),None)
            print(f"  {W.colname(k[1])}{k[0]} legacy={om.get(k)!r} grouped={nm.get(k)!r} group_rows={c['group_count'] if c else None} sources={c['source_rows'][:5] if c else None}")
        assert len(nm)>=len(om),'grouped plan should cover at least the legacy cells'
        assert all((c['row'],c['col']) not in om or om[(c['row'],c['col'])]==c['new'] for c in new['changes']),'unexpected disagreement'
        print(f"CHECK grouped updates={len(nm)} legacy updates={len(om)} shared_agree=True")
    finally:
        shutil.rmtree(td,ignore_errors=True)
    after={p.name:sha(p) for p in (SRC,DST)}
    assert before==after,'Input workbooks changed!'
    print('CHECK original Input hashes unchanged:',all(before.values()))

if __name__=='__main__':main()
