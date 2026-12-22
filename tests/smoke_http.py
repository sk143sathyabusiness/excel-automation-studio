"""HTTP API smoke test without a graphical browser."""
import sys,subprocess,time,json,urllib.request,urllib.error,tempfile,shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];port=18766;base=f'http://127.0.0.1:{port}/api/';token='';run=None;original_run=None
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
    with urllib.request.urlopen(base.removesuffix('/api/')+'/eta.js',timeout=10) as asset:assert b'StudioETA' in asset.read()
    with urllib.request.urlopen(base.removesuffix('/api/')+'/excel-view.js',timeout=10) as asset:assert b'gridApply' in asset.read()
    try:call('discover',{'path':'invalid'});raise AssertionError('Missing token accepted')
    except urllib.error.HTTPError as e:assert e.code==400
    token=b['token'];s=call('upload?name=source-smoke.csv',raw=b'ID,Qty,Status\na,15,RUNNING\nb,25,RUNNING\n')['path'];d=call('upload?name=destination-smoke.csv',raw=b'ID,Qty,Status\na,5,RUNNING\nb,10,RUNNING\n')['path']
    assert call('discover',{'path':s})[0]['name']=='CSV'
    headers=call('sheet',{'path':s,'sheet':'CSV','header':1});assert len(headers['headers'])==3
    values=call('values',{'path':s,'sheet':'CSV','header':1,'col':3,'search':'RUN'});assert values['values']==[{'value':'RUNNING','count':2}]
    rows=call('row-page',{'path':d,'sheet':'CSV','header':1,'columns':[2],'start_row':3});assert rows['rows']==[{'row':3,'values':['10'],'formulas':[]}]
    grid=call('grid-page',{'path':s,'sheet':'CSV','header':1,'columns':[1,2],'side':'source','sort':{'col':1,'direction':'desc'},'filter':{'side':'source','col':3,'op':'in','value':['RUNNING']}});assert grid['total']==2 and grid['rows'][0]['row']==3
    assert call('grid-values',{'path':s,'sheet':'CSV','header':1,'col':3,'search':'RUN'})['values']==[{'value':'RUNNING','count':2}]
    pair={'destination_cells':[[2,2]],'source':s,'destination':d,'source_sheet':'CSV','destination_sheet':'CSV','source_header':1,'destination_header':1,'matches':[{'source':1,'destination':1}],'source_filter':{'side':'source','col':3,'op':'in','value':['RUNNING']},'operations':[{'source':2,'destination':2,'op':'max','blank':'keep'}]}
    result=call('preview',{'config':{'pairs':[pair],'outputs':['original','csv','json','pdf']}});run=result['id'];assert result['pairs'][0]['summary']['updates']==1;before=Path(d).read_bytes();assert b'a,5,' in before
    assert call('page?id='+run+'&pair=0&kind=changes&offset=0')['rows'][0]['new']==15
    assert call('page?id='+run+'&pair=0&kind=source_filtered')['total']==2
    assert call('page?id='+run+'&pair=0&kind=final')['rows'][0][2]==15
    assert call('page?id='+run+'&pair=0&kind=comparison')['rows'][0][3:5]==['5',15]
    before=Path(d).read_bytes();original_run=run
    revised=call('revise',{'id':run,'selection':[{}],'outputs':['original','csv','json','pdf']});run=revised['id'];assert revised['pairs'][0]['summary']['updates']==1;assert Path(d).read_bytes()==before
    try:call('approve',{'id':original_run});raise AssertionError('Superseded preview approved')
    except urllib.error.HTTPError:pass
    assert call('prompt-library',{'kind':'template','name':'HTTP smoke template','data':{'input':'Match ID'}})[0]['data']['input']=='Match ID'
    assert any(x['name']=='HTTP smoke template' for x in call('prompt-library'))
    r=call('approve',{'id':run});assert r['status']=='verified',r;assert b'a,15.0,' in Path(d).read_bytes();assert b'b,10,' in Path(d).read_bytes()
    assert call('restore',{'id':run})['status']=='restored';assert Path(d).read_bytes()==before
    print('PASS: HTTP API upload, workbook discovery, headers, selective values, preview snapshots, revision, superseded approval rejection, prompt library, approved save, export, verification and restore')
finally:
    p.terminate();p.wait(timeout=10)
    for f in [locals().get('s'),locals().get('d')]:
        if f:Path(f).unlink(missing_ok=True)
    import sqlite3
    with sqlite3.connect(ROOT/'Workspace'/'studio.db') as c:
        c.execute("DELETE FROM prompt_library WHERE kind='template' AND name='HTTP smoke template'")
        for rid in [run,original_run]:
            if rid:
                for n in ['Reports','Backups']:shutil.rmtree(ROOT/'Workspace'/n/rid,ignore_errors=True)
                c.execute('DELETE FROM runs WHERE id=?',(rid,));c.execute('DELETE FROM events WHERE run=?',(rid,))
    c.close()
