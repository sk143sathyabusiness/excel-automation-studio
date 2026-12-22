"""HTTP smoke for the grouped (sum-by-key) mode and the read-only compare endpoint."""
import sys,subprocess,time,json,urllib.request,urllib.error,shutil,sqlite3
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];port=18767;base=f'http://127.0.0.1:{port}/api/';token='';run=None
p=subprocess.Popen([sys.executable,str(ROOT/'backend'/'studio.py'),'--port',str(port),'--no-browser'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
def call(route,obj=None,raw=None):
    body=raw if raw is not None else json.dumps(obj).encode() if obj is not None else None
    req=urllib.request.Request(base+route,data=body,headers={'X-Studio-Token':token,'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=15) as r:return json.load(r)
try:
    for _ in range(40):
        try:b=call('bootstrap');break
        except (OSError,urllib.error.URLError):time.sleep(.2)
    else:raise RuntimeError('Server unavailable')
    token=b['token']
    s=call('upload?name=agg-source.csv',raw=b'Buyer,PO,Qty,Sew\n39,11830,10,4\n39,11830,20,6\nT1,11912,7,1\n')['path']
    d=call('upload?name=agg-dest.csv',raw=b'Buyer,PO,Qty,Sew\n39,11830,1,1\nT1,11912,2,2\n')['path']
    pair={'source':s,'destination':d,'source_sheet':'CSV','destination_sheet':'CSV','source_header':1,'destination_header':1,'mode':'grouped',
        'matches':[{'source':1,'destination':1},{'source':2,'destination':2}],
        'operations':[{'source':3,'destination':3,'op':'replace','aggregate':'sum','blank':'keep'},{'source':4,'destination':4,'op':'replace','aggregate':'sum','blank':'keep'}],
        'duplicate_guard':[],'append_fields':[]}
    before=Path(d).read_bytes()
    cmp=call('compare',{'config':{'pairs':[dict(pair,mode='row')],'outputs':['original']}})
    x=cmp['pairs'][0];assert cmp['read_only'] and x['summary']['old']['updates']==2 and x['summary']['new']['updates']==4,x
    assert x['summary']['diff']['only_new']==2 and x['diff'][0]['cell']=='C2' and x['diff'][0]['new_plan']==30,x['diff']
    assert Path(d).read_bytes()==before
    with sqlite3.connect(ROOT/'Workspace'/'studio.db') as c:
        n=c.execute('SELECT COUNT(*) FROM runs WHERE status LIKE ?',('%awaiting%',)).fetchone()[0]
    res=call('preview',{'config':{'pairs':[pair],'outputs':['original']}});run=res['id'];assert res['pairs'][0]['mode']=='grouped' and res['pairs'][0]['summary']['updates']==4,res
    assert Path(d).read_bytes()==before
    page=call('page?id='+run+'&pair=0&kind=changes&offset=0');assert page['total']==4
    r=call('approve',{'id':run});assert r['status']=='verified',r
    rows=Path(d).read_text(encoding='utf-8-sig').splitlines();assert rows[1].startswith('39,11830,30'),rows
    assert call('restore',{'id':run})['status']=='restored';assert Path(d).read_bytes()==before
    print('PASS: compare read-only (no run created), grouped preview, approval sums by key, verified save and restore')
finally:
    p.terminate();p.wait(timeout=10)
    for f in [locals().get('s'),locals().get('d')]:
        if f:Path(f).unlink(missing_ok=True)
    if run:
        for n in ['Reports','Backups']:shutil.rmtree(ROOT/'Workspace'/n/run,ignore_errors=True)
        with sqlite3.connect(ROOT/'Workspace'/'studio.db') as c:
            c.execute('DELETE FROM runs WHERE id=?',(run,));c.execute('DELETE FROM events WHERE run=?',(run,))
