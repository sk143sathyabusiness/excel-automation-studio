"""Read-only historical V2.5 snapshot audit; never approve or write originals."""
import hashlib,json,shutil,sys,time
from datetime import date
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/'backend'))
import studio as S
class HistoricalDate(date):
 @classmethod
 def today(cls):return cls(2026,12,9)
if __name__=='__main__':
 paths=[Path(p).resolve() for p in sys.argv[1:]];assert len(paths)==2
 S.ROOTS.extend(p.parent for p in paths);S.date=HistoricalDate
 cfg=json.loads((ROOT/'templates/atlas-ppc.json').read_text());pair=cfg['pairs'][0]
 for side,f in zip(('source','destination'),paths):pair[side]=str(f);pair[side+'_auto']=False
 before=[S.fingerprint(p) for p in paths];r=None
 try:
  t=time.perf_counter();r=S.preview(cfg,'historical-real-audit');o=S.get_preview(r['id'],'historical-real-audit');assert r['pairs'][0]['summary']['updates']==10
  expected={1222:605,2783:2750,2915:1250,3422:150,3693:1005,3708:125,3710:700,3718:650,3734:925,4020:300}
  assert {c['row']:c['new'] for c in o['pairs'][0]['plan']['changes']}==expected
  assert S.review_page(o,0,'source_filtered',0)['total']==23
  snap=S.snapshots(r['id'],0);final=S.review_page(o,0,'final',0);assert final['total']==len(snap['destination']['rows']);assert S.review_page(o,0,'comparison',0)['total']==final['total']
  assert before==[S.fingerprint(p) for p in paths]
  print(f'PASS: real historical V2.5 preview, 23 filtered source rows, all ten exact CI values, {final["total"]} original/final destination data rows, unchanged hashes; {time.perf_counter()-t:.2f}s including snapshots')
 finally:
  if r:
   shutil.rmtree(S.DATA/'Reports'/r['id'],ignore_errors=True);S.PREVIEWS.pop(r['id'],None)
   with S.connect() as c:c.execute('DELETE FROM runs WHERE id=?',(r['id'],))
