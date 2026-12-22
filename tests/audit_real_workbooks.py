"""Read-only audit of the Atlas template on user-supplied original workbooks.
Usage: python tests/audit_real_workbooks.py SOURCE.xlsb DESTINATION.xlsx
No files are copied or written. Historical date regression only; normal app uses current run date.
"""
import sys,time,json,hashlib
from pathlib import Path
from datetime import date
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
import engine as E, workbooks as W

def sha(path):
 h=hashlib.sha256()
 with open(path,'rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()

def main(source,destination):
 cfg=json.loads((Path(__file__).resolve().parents[1]/'templates'/'atlas-ppc.json').read_text());p=cfg['pairs'][0];p['calendar']=cfg['calendar'];paths=[Path(source),Path(destination)];hashes=[sha(f) for f in paths];tables=[]
 for side,f in zip(('source','destination'),paths):
  start=time.perf_counter();sheets=W.discover(f);discovery=time.perf_counter()-start
  assert any(s['name']==p[side+'_sheet'] for s in sheets),side
  start=time.perf_counter();t=W.load(f,p[side+'_sheet'],p[side+'_header']);elapsed=time.perf_counter()-start
  for col,name in p[side+'_required_headers'].items():assert E.norm(t['headers'][int(col)-1]['name'])==E.norm(name),(side,col,name)
  tables.append(t);print(f'{side}: {len(sheets)} worksheets; {len(t["headers"])} field positions; {len(t["rows"])} populated data rows; discovery {discovery:.2f}s; cold field loading {elapsed:.2f}s',flush=True)
 historical=date(2026,12,9);start=time.perf_counter();r=E.plan(*tables,p,historical);print(f'Historical run {historical.isoformat()}, DPR {E.previous_workday(historical,p["calendar"])}: {r["summary"]["source_rows"]} dated source rows, {r["summary"]["updates"]} eligible cell updates; planning {time.perf_counter()-start:.2f}s',flush=True)
 expected={1222:605,2783:2750,2915:1250,3422:150,3693:1005,3708:125,3710:700,3718:650,3734:925,4020:300}
 assert r['summary']['source_rows']==23 and {c['row']:c['new'] for c in r['changes']}==expected and all(c['col']==87 for c in r['changes']), 'Historical expected values differ; this regression expects the original Dec 2026 input pair'
 today=date.today();current=E.plan(*tables,p,today);print(f'Current system run {today}, DPR {E.previous_workday(today,p["calendar"])}: {current["summary"]["source_rows"]} dated source rows, {current["summary"]["updates"]} eligible updates',flush=True)
 assert hashes==[sha(f) for f in paths];print('PASS: required headers, historical exact 10-cell preview, current date logic and unchanged original file hashes.')
if __name__=='__main__':
 if len(sys.argv)!=3:raise SystemExit(__doc__)
 main(*sys.argv[1:])
