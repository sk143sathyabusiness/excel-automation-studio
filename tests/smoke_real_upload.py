"""HTTP upload and discovery regression using existing workbook copies; no writes to originals."""
import sys, subprocess, time, json, urllib.request, urllib.error, hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
if len(sys.argv)!=3:raise SystemExit('Usage: python tests/smoke_real_upload.py source.xlsb destination.xlsx')
paths=[Path(x).resolve() for x in sys.argv[1:]];hashes=[hashlib.sha256(f.read_bytes()).hexdigest() for f in paths];port=18767;base=f'http://127.0.0.1:{port}/api/';token='';uploads=[]
p=subprocess.Popen([sys.executable,str(ROOT/'backend'/'studio.py'),'--port',str(port),'--no-browser'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
def call(route,obj=None,raw=None):
    body=raw if raw is not None else json.dumps(obj).encode() if obj is not None else None
    req=urllib.request.Request(base+route,data=body,headers={'X-Studio-Token':token,'X-Studio-Client':'2.8.0','Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=90) as r:
        assert r.headers.get('X-Studio-Version')=='2.8.0';return json.load(r)
try:
    for _ in range(50):
        try:b=call('bootstrap');break
        except OSError:time.sleep(.2)
    else:raise RuntimeError('Server unavailable')
    assert b['version']=='2.8.0';token=b['token']
    for f,sheet,hr,expected in [(paths[0],'Production Orders ',3,{60:'Date',61:'Sewing Completed (As per DPR)'}),(paths[1],'Sheet1',2,{87:'STITCHED QTY'})]:
        from urllib.parse import quote
        start=time.perf_counter();name=f.name if f.suffix=='.xlsb' else 'WIP A5 TOWEL...._copy only the cutting sweing and packing from here to overall sheet.xlsx';u=call('upload?name='+quote(name),raw=f.read_bytes());uploads.append(Path(u['path']));assert hashlib.sha256(uploads[-1].read_bytes()).hexdigest()==hashlib.sha256(f.read_bytes()).hexdigest()
        assert any(item['path']==u['path'] for item in call('files'))
        sheets=call('discover',{'path':u['path']});assert all('no Excel COM' in x['reader'] for x in sheets);assert sheet in [s['name'] for s in sheets]
        t=call('sheet',{'path':u['path'],'sheet':sheet,'header':hr});assert t['cached_values'] and 'no Excel COM' in t['reader']
        for c,n in expected.items():assert ' '.join(t['headers'][c-1]['name'].split()).casefold()==' '.join(n.split()).casefold(),(c,t['headers'][c-1])
        print(f'PASS: {f.suffix} HTTP upload → {len(sheets)} sheets → {len(t["headers"])} fields; {time.perf_counter()-start:.2f}s; portable reader',flush=True)
    # Check that incompatible cached browser builds are rejected.
    req=urllib.request.Request(base+'bootstrap',headers={'X-Studio-Client':'2.0'})
    try:urllib.request.urlopen(req,timeout=10);raise AssertionError('Old client accepted')
    except urllib.error.HTTPError as e:assert 'version mismatch' in json.load(e)['error']
    print('PASS: stale client rejected; workspace file selection and version headers verified',flush=True)
    before=set((ROOT/'Workspace'/'Uploads').iterdir())
    try:call('upload?name=wrong.xls',raw=b'<html><table>');raise AssertionError('HTML report accepted')
    except urllib.error.HTTPError as e:assert 'HTML/XML' in json.load(e)['error']
    assert before==set((ROOT/'Workspace'/'Uploads').iterdir());assert hashes==[hashlib.sha256(f.read_bytes()).hexdigest() for f in paths]
    print('PASS: invalid upload rejected and cleaned; original workbooks unchanged',flush=True)
finally:
    p.terminate();p.wait(timeout=10)
    for f in uploads:f.unlink(missing_ok=True)
