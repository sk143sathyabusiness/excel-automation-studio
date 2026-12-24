"""Local browser server. Run python studio.py; no external web assets."""
import copy, gzip, argparse, base64, csv, fnmatch, hashlib, hmac, json, os, re, secrets, shutil, sqlite3, ssl, sys, threading, time, traceback, webbrowser, zipfile
from datetime import date,datetime
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlsplit,parse_qs,quote
from collections import Counter,defaultdict
from contextlib import contextmanager
import engine as E
import workbooks as W
import gridview as G
VERSION="2.8.0"
ROOT=Path(__file__).resolve().parent.parent
# Backend code lives in backend/, but data and templates stay at the project root.
# Cloud hosting: EAS_HOSTED=1 / EAS_ALLOWED_ORIGINS enable cross-origin API use.
HOSTED=os.environ.get('EAS_HOSTED','').lower() in ('1','true','yes')
ALLOWED_ORIGINS=[x.strip().rstrip('/') for x in os.environ.get('EAS_ALLOWED_ORIGINS','').split(',') if x.strip()]
if ALLOWED_ORIGINS:HOSTED=True
ACCESS_KEY=os.environ.get('EAS_ACCESS_KEY','')
GENERATED_KEY=False
if HOSTED and not ACCESS_KEY:ACCESS_KEY=secrets.token_urlsafe(24);GENERATED_KEY=True
DATA=Path(os.environ.get('EAS_DATA_DIR') or ROOT/'Workspace').expanduser().resolve(); DATA.mkdir(parents=True,exist_ok=True)
for n in ('Reports','Backups','Uploads','Workflows'): (DATA/n).mkdir(exist_ok=True)
if not HOSTED:(ROOT/'Input').mkdir(exist_ok=True)
# Frontend static files (Cloudflare Pages output) live in frontend/.
FRONTEND=ROOT/'frontend'
DB=DATA/'studio.db'; LOCK=threading.RLock(); PREVIEWS={}; TOKEN=secrets.token_urlsafe(32); LAN=False; USERS={}; ROOTS=[DATA/'Uploads'] if HOSTED else [ROOT/'Input',DATA/'Uploads']; HOSTPORT='127.0.0.1:8781'
class Denied(PermissionError):pass
def origin_allowed(origin):
    if not origin:return False
    origin=origin.rstrip('/')
    return any(origin==p or ('*' in p and fnmatch.fnmatch(origin,p)) for p in ALLOWED_ORIGINS)

@contextmanager
def connect():
    c=sqlite3.connect(DB);c.row_factory=sqlite3.Row
    try:
        with c:yield c
    finally:c.close()
with connect() as c:
    c.executescript('CREATE TABLE IF NOT EXISTS workflows(name TEXT PRIMARY KEY, config TEXT NOT NULL); CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, created TEXT, owner TEXT, status TEXT, detail TEXT); CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY, run TEXT); CREATE TABLE IF NOT EXISTS schedules(name TEXT PRIMARY KEY, at TEXT, enabled INTEGER, last TEXT, owner TEXT);')
    c.execute('CREATE TABLE IF NOT EXISTS prompt_library(owner TEXT, kind TEXT, name TEXT, data TEXT, PRIMARY KEY(owner,kind,name))')
    template=ROOT/'templates'/'atlas-ppc.json'
    if template.exists():c.execute('INSERT OR IGNORE INTO workflows VALUES (?,?)',('Atlas PPC — Overall Meeting',template.read_text(encoding='utf-8')))
    copy_template=ROOT/'templates'/'a5-towel-copy.json'
    if copy_template.exists():c.execute('INSERT OR IGNORE INTO workflows VALUES (?,?)',('A5 Towel — Sum by key copy',copy_template.read_text(encoding='utf-8')))

def now():return datetime.now().isoformat(timespec='seconds')
def safe_name(v):
    s=re.sub(r'[^\w. -]','_',str(v)).strip(' .')
    if not s or s in ('.','..'):raise ValueError('Invalid name')
    return s[:120]
def path(v):
    p=Path(v);p=(ROOT/p if not p.is_absolute() else p).resolve()
    if not any(p.is_relative_to(r.resolve()) for r in ROOTS):raise ValueError('File must be in Input, uploaded workspace, or an administrator-approved folder')
    if not p.is_file() or p.suffix.lower() not in W.SUPPORTED or p.name.startswith('~$'):raise ValueError(f'Not a supported workbook: {p}')
    return p
def workbook_read(stage,requested,action):
    """All interactive workbook reads use one validated adapter and diagnostics."""
    p=None;info=None
    try:
        p=path(requested);info=W.reader_info(p)
        return action(p,info)
    except Exception as e:
        trace=secrets.token_hex(5)
        record={'time':now(),'id':trace,'version':VERSION,'stage':stage,'path':str(p or requested),'reader':info['reader'] if info else 'format validation','error':str(e),'traceback':traceback.format_exc()}
        try:
            with (DATA/'Workbook-Diagnostics.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(record,ensure_ascii=False)+'\n')
        except OSError:pass
        raise ValueError(f'Studio {VERSION} | {stage} | {Path(p or requested).name} | {record["reader"]} | diagnostic {trace}: {e}') from e

_GRID_CACHE={}
def grid_table(p,sheet,header):
    st=p.stat();key=(str(p),sheet,int(header),st.st_size,st.st_mtime_ns,st.st_ctime_ns)
    if key not in _GRID_CACHE:
        t=W.load(p,sheet,header)
        if len(_GRID_CACHE)>=2:_GRID_CACHE.pop(next(iter(_GRID_CACHE)))
        _GRID_CACHE[key]=t
    return _GRID_CACHE[key]

def fingerprint(p):
    h=hashlib.sha256()
    with open(p,'rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()
def latest(folder,pattern):
    d=Path(folder);d=(ROOT/d if not d.is_absolute() else d).resolve()
    if not any(d.is_relative_to(r.resolve()) for r in ROOTS):raise ValueError('Folder not approved')
    files=[p for p in d.iterdir() if p.is_file() and p.suffix.lower() in W.SUPPORTED and not p.name.startswith('~$') and fnmatch.fnmatch(p.name.casefold(),pattern.casefold())]
    if not files:raise ValueError(f'No files match {pattern} in {d}')
    return str(path(str(max(files,key=lambda p:(p.stat().st_mtime_ns,p.name)))))
def list_files():
    out=[]
    for r in ROOTS:
        if not r.exists():continue
        for p in r.iterdir():
            if p.is_file() and p.suffix.lower() in W.SUPPORTED and not p.name.startswith('~$'):out.append({'path':str(p.resolve()),'name':p.name,'size':p.stat().st_size,'modified':datetime.fromtimestamp(p.stat().st_mtime).isoformat(timespec='seconds')})
    return out

def file_copy(src,name=None):
    """Duplicate one workbook inside an approved folder. No workbook content changes."""
    s=path(src);folder=s.parent
    if not any(folder.is_relative_to(r.resolve()) for r in ROOTS):raise ValueError('Folder not approved')
    stem=safe_name(Path(str(name or s.stem)).stem)[:100].rstrip(' .') or 'copy';ext=s.suffix
    t=folder/(stem+ext);n=2
    while t.exists():t=folder/f'{stem} ({n}){ext}';n+=1
    shutil.copy2(s,t)
    if fingerprint(t)!=fingerprint(s):t.unlink(missing_ok=True);raise RuntimeError('Copy verification failed')
    return {'path':str(t),'name':t.name,'bytes':t.stat().st_size}

def read_pair(p,side):
    f=p.get(side); pattern=p.get(side+'_pattern')
    if p.get(side+'_auto') or not f and pattern:f=latest(p.get(side+'_folder',p.get('folder','Input')),pattern)
    return str(path(f))
def log(run,owner,status,detail):
    with connect() as c:c.execute('INSERT OR REPLACE INTO runs VALUES (?,?,?,?,?)',(run,now(),owner,status,json.dumps(detail,ensure_ascii=False,default=str)))
def get_used():
    with connect() as c:return {r[0] for r in c.execute('SELECT id FROM events')}
def table_for(plan,dst,p):
    cols=[int(x) for x in p.get('output_columns',[]) ] or list(range(1,len(dst['headers'])+1))
    heads=[E.val(dst['headers'],c)['name'] for c in cols];rows=[[E.val(r['values'],c) for c in cols] for r in plan['results']]
    for a in plan['appends']:rows.append([a['values'].get(c,a['values'].get(str(c))) for c in cols])
    return heads,rows

def preview(config,owner,scheduled=False):
    with LOCK:
        if not config.get('pairs'):raise ValueError('Add at least one sheet pair')
        if len(config['pairs'])>30:raise ValueError('Maximum 30 sheet pairs per workflow')
        outputs=config.get('outputs',['original']);valid={'original','new_sheet','xlsx','csv','json','pdf','pdf_full','pdf_custom'}
        if not outputs or len(outputs)!=len(set(outputs)) or not set(outputs)<=valid:raise ValueError('Select valid output formats')
        for p0 in config['pairs']:
            if p0.get('move') and 'original' not in outputs:raise ValueError('Move (clear source cells) needs the "Update original file" output')
            if p0.get('new_sheet_from')=='source' and 'new_sheet' not in outputs:raise ValueError('Copying source rows needs the "New sheet in destination" output')
        run=secrets.token_hex(10);today=date.today();fp={};pairs=[];seen=set();seen_sheets={};seen_new=set();used=get_used();event_set=set();cache={}
        for i,p0 in enumerate(config['pairs']):
            p=dict(p0);p['source']=read_pair(p,'source');p['destination']=read_pair(p,'destination')
            if p['source']==p['destination'] and p['source_sheet'].casefold()==p['destination_sheet'].casefold():raise ValueError('Source and destination cannot be the same sheet')
            for k in ('source','destination'):
                fp.setdefault(p[k],fingerprint(p[k]))
            for k in ('source','destination'):
                cachekey=(p[k],p[k+'_sheet'],int(p[k+'_header']))
                if cachekey not in cache:cache[cachekey]=workbook_read('preview '+k,p[k],lambda f,info:W.load(f,cachekey[1],cachekey[2]))
            src=cache[(p['source'],p['source_sheet'],int(p['source_header']))];dst=cache[(p['destination'],p['destination_sheet'],int(p['destination_header']))]
            for side,t in [('source',src),('destination',dst)]:
                expected=p.get(side+'_headers')
                if expected and [E.norm(h['name']) for h in t['headers']] != [E.norm(h) for h in expected]:raise ValueError(f'{side} header layout changed; reload headers and confirm mappings')
                for c,n in p.get(side+'_required_headers',{}).items():
                    actual=E.val(t['headers'],int(c))['name']
                    if E.norm(actual)!=E.norm(n):raise ValueError(f'{side} header mismatch at {W.colname(int(c))}: expected {n}, found {actual}')
            p['calendar']=p.get('calendar',config.get('calendar',{}));pl=E.plan_grouped(src,dst,p,today,used) if p.get('mode')=='grouped' else E.plan(src,dst,p,today,used)
            sheetkey=(p['destination'],p['destination_sheet'].casefold())
            if sheetkey in seen_sheets and 'original' in outputs and (seen_sheets[sheetkey] or pl['appends']):raise ValueError('Multiple pairs targeting one sheet with appends require manual consolidation')
            seen_sheets[sheetkey]=bool(pl['appends']) or seen_sheets.get(sheetkey,False)
            for c in pl['changes']:
                k=(*sheetkey,c['row'],c['col']);
                if k in seen:raise ValueError('Overlapping destination cell changes')
                seen.add(k)
                if c['event']:
                    if c['event'] in event_set:raise ValueError('Duplicate arithmetic event in workflow')
                    event_set.add(c['event'])
                c['cell']=W.colname(c['col'])+str(c['row']);c['field']=dst['headers'][c['col']-1]['name'];c['source_cell']=W.colname(c['source_col'])+str(c['source_row'])
            heads,rows=table_for(pl,dst,p)
            new=None
            if 'new_sheet' in outputs:
                if Path(p['destination']).suffix.lower() not in W.WRITABLE- {'.csv'}:raise ValueError('Destination format does not support new worksheets')
                new=p.get('new_sheet_name') or f'Studio_{run[:8]}_{i+1}'
                if len(new)>31 or re.search(r'[\[\]:*?/\\]',new) or not new.strip():raise ValueError('Invalid worksheet name')
                nk=(p['destination'],new.casefold())
                if nk in seen_new:raise ValueError('Duplicate output sheet name')
                seen_new.add(nk)
                if any(s['name'].casefold()==new.casefold() for s in W.discover(p['destination'])):raise ValueError('New sheet already exists')
            if 'original' in outputs and Path(p['destination']).suffix.lower() not in W.WRITABLE:raise ValueError('Destination format is read-only')
            if new and p.get('new_sheet_from')=='source':
                # Copy the source sheet rows as they are, with every source column.
                keep=set(pl['filtered_source_rows']);heads=[h['name'] for h in src['headers']]
                rows=[[E.val(r['values'],c) for c in range(1,len(src['headers'])+1)] for r in src['rows'] if r['row'] in keep]
            pairs.append(dict(config=p,plan=pl,heads=heads,rows=rows,new_sheet=new, snapshots={side:{'headers':[h['name'] for h in t['headers']], 'rows':[[r['row'], *r['values']] for r in t['rows']]} for side,t in [('source',src),('destination',dst)]}))
        for f,h in fp.items():
            if fingerprint(f)!=h:raise ValueError('A workbook changed during preview; scan again')
        obj=dict(id=run,owner=owner,created=now(),run_date=today.isoformat(),config=config,files=fp,pairs=pairs,scheduled=scheduled)
        # Full preview files; browser shows paged rows, never truncates approval data silently.
        report=DATA/'Reports'/run;report.mkdir()
        for i,x in enumerate(pairs):
            with gzip.open(report/f'{i}-snapshot.json.gz','wt',encoding='utf-8') as f:json.dump(x.pop('snapshots'),f,ensure_ascii=False,default=str)
        (report/'preview.json').write_text(json.dumps(obj,ensure_ascii=False,default=str,indent=2),encoding='utf-8')
        for i,x in enumerate(pairs,1):
            for n in ('changes','exceptions','appends'):
                rows=x['plan'][n];heads=list(dict.fromkeys(k for r in rows for k in r)) or ['reason'];W.csv_export(report/f'{i}-{n}.csv',heads,[[json.dumps(r.get(k),ensure_ascii=False) if isinstance(r.get(k),(dict,list)) else r.get(k) for k in heads] for r in rows])
        PREVIEWS[run]=obj;log(run,owner,'awaiting approval',{'pairs':[x['plan']['summary'] for x in pairs],'scheduled':scheduled});return public_preview(obj)

def public_preview(obj):
    return {k:obj[k] for k in ('id','created','run_date','scheduled')}|{'outputs':obj['config'].get('outputs',['original']),'prompt_context':obj['config'].get('prompt_context'),'pairs':[{'source':x['config']['source'],'destination':x['config']['destination'],'sheet':x['config']['destination_sheet'],'source_sheet':x['config']['source_sheet'],'mode':x['config'].get('mode','row'),'summary':x['plan']['summary'],'selection_options':{'rows':sorted({c['row'] for c in x['plan']['changes']}),'columns':[{ 'col':c,'name':next(v['field'] for v in x['plan']['changes'] if v['col']==c)} for c in sorted({v['col'] for v in x['plan']['changes']})],'appends':[a['source_row'] for a in x['plan']['appends']]},'new_sheet':x['new_sheet'],'heads':x['heads'],'selected_date':E.previous_workday(date.fromisoformat(obj['run_date']),x['config'].get('calendar',{})).isoformat()} for x in obj['pairs']]}

def _compare_tables(config):
    """Load the same tables the preview would use, read-only, without creating a run."""
    today=date.today();cache={};out=[]
    for p0 in config.get('pairs',[]):
        p=dict(p0);p['source']=read_pair(p,'source');p['destination']=read_pair(p,'destination')
        p['calendar']=p.get('calendar',config.get('calendar',{}))
        for k in ('source','destination'):
            key=(p[k],p[k+'_sheet'],int(p[k+'_header']))
            if key not in cache:cache[key]=workbook_read('compare '+k,p[k],lambda f,info:W.load(f,key[1],key[2]))
        out.append((p,cache[(p['source'],p['source_sheet'],int(p['source_header']))],cache[(p['destination'],p['destination_sheet'],int(p['destination_header']))]))
    return today,out

def _same_value(a,b):
    if a==b:return True
    if isinstance(a,bool) or isinstance(b,bool):return False
    try:return E.num(a)==E.num(b)
    except (ValueError,TypeError):return False

def compare(config):
    """Read-only side-by-side of the per-row plan and the grouped plan. Never writes or logs a run."""
    if not isinstance(config,dict) or not config.get('pairs'):raise ValueError('Add at least one sheet pair')
    if len(config['pairs'])>30:raise ValueError('Maximum 30 sheet pairs per workflow')
    today,tables=_compare_tables(config);result=[]
    for p,src,dst in tables:
        oldcfg=dict(p);oldcfg.pop('mode',None)
        for o in oldcfg.get('operations',[]):o.pop('aggregate',None)
        oldpl=E.plan(src,dst,oldcfg,today)
        newcfg=dict(p,mode='grouped')
        newcfg['operations']=[dict(o,aggregate=o.get('aggregate','sum')) for o in newcfg.get('operations',[])]
        newpl=E.plan_grouped(src,dst,newcfg,today)
        oldmap={(c['row'],c['col']):c for c in oldpl['changes']};newmap={(c['row'],c['col']):c for c in newpl['changes']}
        diff=[]
        for k in sorted(set(oldmap)|set(newmap)):
            a=oldmap.get(k);b=newmap.get(k);row,col=k
            status='same' if a and b and _same_value(a['new'],b['new']) else 'value_differs' if a and b else 'only_new' if b else 'only_old'
            diff.append({'row':row,'col':col,'cell':W.colname(col)+str(row),'field':dst['headers'][col-1]['name'],'status':status,'old_plan':a['new'] if a else None,'new_plan':b['new'] if b else None,'destination':next((r['values'][col-1] for r in dst['rows'] if r['row']==row),None),'old_source_row':a['source_row'] if a else None,'new_source_rows':b.get('source_rows') if b else None,'aggregate':b.get('aggregate') if b else None})
        counts=Counter(d['status'] for d in diff)
        result.append({'source':p['source'],'destination':p['destination'],'source_sheet':p['source_sheet'],'destination_sheet':p['destination_sheet'],'mode':p.get('mode','row'),'summary':{'old':oldpl['summary'],'new':newpl['summary'],'diff':{k:counts.get(k,0) for k in ('same','only_old','only_new','value_differs')}},'diff':diff[:2000],'diff_total':len(diff)})
    return {'run_date':today.isoformat(),'read_only':True,'pairs':result}

def export_preview(run,owner,pair,formats):
    """Write processed-result downloads for an existing preview. Never writes a workbook or creates a run."""
    with LOCK:
        obj=get_preview(run,owner)
        if type(pair) is not int or not 0<=pair<len(obj['pairs']):raise ValueError('Invalid sheet pair')
        if not isinstance(formats,list) or not formats or len(formats)>5 or any(f not in ('xlsx','csv','json','pdf','zip') for f in formats):raise ValueError('Choose valid download formats')
        x=obj['pairs'][pair];report=DATA/'Reports'/run;p=x['config'];title=p.get('report_title') or f'Processed results — {p["destination_sheet"]}'
        wanted=list(dict.fromkeys(formats))
        if 'zip' in wanted:
            if len(wanted)>1:raise ValueError('Choose ZIP alone or separate formats')
            files=[]
            for fmt in ('xlsx','csv','json','pdf'):
                name=f'{pair+1}-results.{fmt}';W.export_table(report/name,x['heads'],x['rows'],title);files.append(name)
            exc=f'{pair+1}-exceptions.csv'
            if (report/exc).is_file():files.append(exc)
            zipname=f'{pair+1}-results.zip'
            with zipfile.ZipFile(report/zipname,'w',zipfile.ZIP_DEFLATED) as z:
                for name in files:z.write(report/name,name)
            return {'id':run,'pair':pair,'reports':[zipname]}
        names=[]
        for fmt in wanted:
            name=f'{pair+1}-results.{fmt}';W.export_table(report/name,x['heads'],x['rows'],title);names.append(name)
        return {'id':run,'pair':pair,'reports':names}

def get_preview(run,owner):
    obj=PREVIEWS.get(run)
    if not obj:
        if not re.fullmatch('[0-9a-f]{20}',str(run)):raise ValueError('Invalid run ID')
        f=DATA/'Reports'/run/'preview.json'
        if not f.exists():raise ValueError('Preview not found')
        obj=json.loads(f.read_text(encoding='utf-8'));PREVIEWS[run]=obj
    if obj['owner']!=owner:raise PermissionError('Preview belongs to another user')
    return obj

def snapshots(run,i):
    fpath=DATA/'Reports'/run/f'{i}-snapshot.json.gz'
    if not fpath.exists():raise ValueError('This older preview has no worksheet snapshots. Create a new preview in V2.5.')
    with gzip.open(fpath,'rt',encoding='utf-8') as f:return json.load(f)

def review_page(obj,i,kind,start):
    if not 0<=i<len(obj['pairs']):raise ValueError('Invalid sheet pair')
    x=obj['pairs'][i];pl=x['plan'];heads=x['heads'];start=max(0,start)
    if kind=='results':rs=x['rows']
    elif kind in ('changes','exceptions','appends'):rs=pl[kind]
    elif kind in ('source_original','source_filtered','destination_original','destination_filtered','matched','final','comparison'):
        snap=snapshots(obj['id'],i);side='source' if kind.startswith('source') else 'destination';t=snap[side];heads=['Excel row',*[W.colname(i)+' · '+h for i,h in enumerate(t['headers'],1)]];rs=t['rows']
        if kind.endswith('_filtered'):
            ids=set(pl['filtered_'+side+'_rows']);rs=[r for r in rs if r[0] in ids]
        elif kind=='matched':
            ids={r['row'] for r in pl['results']};rs=[r for r in rs if r[0] in ids]
        elif kind in ('final','comparison'):
            updates={(c['row'],c['col']):c['new'] for c in pl['changes']}
            # Show all approved changes from pairs sharing this destination sheet.
            for other in obj['pairs']:
                if other is not x and all(other['config'][k]==x['config'][k] for k in ('destination','destination_sheet')):
                    updates.update({(c['row'],c['col']):c['new'] for c in other['plan']['changes']})
            if kind=='comparison':
                heads=['Excel row']+[f'{h} ({when})' for h in heads[1:] for when in ('before','after')]
                rs=[[r[0],*[v for c,old in enumerate(r[1:],1) for v in (old,updates.get((r[0],c),old))]] for r in rs]
            else:
                rs=[[r[0],*[updates.get((r[0],c),v) for c,v in enumerate(r[1:],1)]] for r in rs]
                for a in pl['appends']:
                    rs.append(['New row from '+str(a['source_row']),*[a['values'].get(str(c),a['values'].get(c)) for c in range(1,len(heads))]])
    else:raise ValueError('Unknown preview view')
    return {'total':len(rs),'rows':rs[start:start+100],'heads':heads,'matrix':kind not in ('changes','exceptions','appends')}

def revise(run,owner,selection,outputs):
    """Create a new immutable preview using ONLY a subset of previously planned changes."""
    with LOCK:
        obj=get_preview(run,owner)
        with connect() as c:status=c.execute('SELECT status FROM runs WHERE id=?',(run,)).fetchone()
        if not status or status[0]!='awaiting approval':raise ValueError('Preview is no longer pending')
        if obj['run_date']!=date.today().isoformat() or any(fingerprint(path(f))!=h for f,h in obj['files'].items()):raise ValueError('Workbook or run date changed; rescan')
        valid={'original','new_sheet','xlsx','csv','json','pdf','pdf_full','pdf_custom'}
        if not isinstance(outputs,list) or not outputs or len(set(outputs))!=len(outputs) or not set(outputs)<=valid:raise ValueError('Select valid output formats')
        if not isinstance(selection,list) or len(selection)!=len(obj['pairs']):raise ValueError('Invalid selection')
        new=copy.deepcopy(obj);newid=secrets.token_hex(10);new['id']=newid;new['created']=now();new['config']['outputs']=outputs;new['parent_preview']=run
        names=set();seen={}
        for i,(x,sel) in enumerate(zip(new['pairs'],selection)):
            pl=x['plan'];p=x['config'];allcells={c['cell'] for c in pl['changes']};allapp={a['source_row'] for a in pl['appends']}
            excluded=sel.get('exclude_cells',[]);ar=sel.get('exclude_appends',[]);er=sel.get('exclude_rows',[]);ec=sel.get('exclude_columns',[])
            if not isinstance(excluded,list) or not isinstance(ar,list):raise ValueError('Invalid cell or append selection')
            if not isinstance(er,list) or not set(er)<={c['row'] for c in pl['changes']} or not isinstance(ec,list) or not set(ec)<={c['col'] for c in pl['changes']}:raise ValueError('Invalid row or column selection')
            excluded=[*excluded,*[c['cell'] for c in pl['changes'] if c['row'] in er or c['col'] in ec]]
            if not isinstance(excluded,list) or not set(excluded)<=allcells or not isinstance(ar,list) or not set(ar)<=allapp:raise ValueError('Selection contains cells or rows outside the approved plan')
            # A revision can remove, never add changes. Revert excluded cells in matched results.
            removed={(c['row'],c['col']):c['old'] for c in pl['changes'] if c['cell'] in excluded};pl['changes']=[c for c in pl['changes'] if c['cell'] not in excluded];pl['appends']=[a for a in pl['appends'] if a['source_row'] not in ar]
            for r in pl['results']:
                for col in range(1,len(r['values'])+1):
                    if (r['row'],col) in removed:r['values'][col-1]=removed[r['row'],col]
            pl['summary'].update(updates=len(pl['changes']),appends=len(pl['appends']),unchanged=pl['summary']['matched']-len({c['row'] for c in pl['changes']}))
            if pl.get('clears'):
                keep_rows={c['row'] for c in pl['changes']};pl['clears']=[c for c in pl['clears'] if keep_rows.intersection(c.get('rows',[]))];pl['summary']['source_clears']=len(pl['clears'])
            sn=snapshots(run,i)['destination'];dst={'headers':[{'name':h} for h in sn['headers']]};x['heads'],x['rows']=table_for(pl,dst,p)
            if p.get('new_sheet_from')=='source':
                ss=snapshots(run,i)['source'];keep_rows=set(pl['filtered_source_rows']);x['heads']=ss['headers'];x['rows']=[[v for v in r[1:]] for r in ss['rows'] if r[0] in keep_rows]
            x['new_sheet']=None
            if 'original' in outputs and Path(p['destination']).suffix.lower() not in W.WRITABLE:raise ValueError('Destination format is read-only')
            sk=(p['destination'],p['destination_sheet'].casefold())
            if 'original' in outputs and sk in seen and (seen[sk] or pl['appends']):raise ValueError('Multiple pairs with appends require consolidation')
            seen[sk]=bool(pl['appends']) or seen.get(sk,False)
            if 'new_sheet' in outputs:
                if Path(p['destination']).suffix.lower() not in W.WRITABLE- {'.csv'}:raise ValueError('Destination format does not support new worksheets')
                n=p.get('new_sheet_name') or f'Studio_{newid[:8]}_{i+1}';nk=(p['destination'],n.casefold())
                if len(n)>31 or re.search(r'[\[\]:*?/\\]',n) or not n.strip() or nk in names or any(t['name'].casefold()==n.casefold() for t in W.discover(p['destination'])):raise ValueError('Invalid or duplicate new sheet name')
                names.add(nk);x['new_sheet']=n
        report=DATA/'Reports'/newid;report.mkdir()
        for i,x in enumerate(new['pairs']):
            shutil.copy2(DATA/'Reports'/run/f'{i}-snapshot.json.gz',report/f'{i}-snapshot.json.gz')
            for k in ('changes','exceptions','appends'):
                rs=x['plan'][k];heads=list(dict.fromkeys(h for r in rs for h in r)) or ['reason'];W.csv_export(report/f'{i+1}-{k}.csv',heads,[[json.dumps(r.get(h),ensure_ascii=False) if isinstance(r.get(h),(dict,list)) else r.get(h) for h in heads] for r in rs])
        (report/'preview.json').write_text(json.dumps(new,ensure_ascii=False,default=str),encoding='utf-8')
        PREVIEWS[newid]=new;log(newid,owner,'awaiting approval',{'parent':run});log(run,owner,'superseded',{'revision':newid});return public_preview(new)

def prompt_library(owner,kind=None,name=None,data=None):
    with connect() as c:
        if kind is not None:
            if kind not in ('history','template','synonym','pattern') or not isinstance(name,str) or not name.strip() or len(name)>200 or len(json.dumps(data))>100000:raise ValueError('Invalid prompt library entry')
            fields={'history':('input',),'template':('input',),'synonym':('signature','raw','letter','name'),'pattern':('phrase','command')}[kind]
            if not isinstance(data,dict) or any(not isinstance(data.get(f),str) or not data[f].strip() for f in fields):raise ValueError('Invalid prompt library data')
            c.execute('INSERT OR REPLACE INTO prompt_library VALUES (?,?,?,?)',(owner,kind,name,json.dumps(data,ensure_ascii=False)))
        return [dict(r)|{'data':json.loads(r['data'])} for r in c.execute("SELECT kind,name,data FROM prompt_library WHERE owner=? AND kind!='history' ORDER BY rowid DESC",(owner,))]+[dict(r)|{'data':json.loads(r['data'])} for r in c.execute("SELECT kind,name,data FROM prompt_library WHERE owner=? AND kind='history' ORDER BY rowid DESC LIMIT 100",(owner,))]

def approve(run,owner):
    with LOCK:
        obj=get_preview(run,owner)
        with connect() as c:
            status=c.execute('SELECT status FROM runs WHERE id=?',(run,)).fetchone()
        if not status or status[0]!='awaiting approval':raise ValueError('Preview has already been processed or cancelled')
        if obj['run_date']!=date.today().isoformat():raise ValueError('Preview is from another day; rescan')
        for f,h in obj['files'].items():
            if fingerprint(path(f))!=h:raise ValueError('Workbook changed since preview; rescan before approving')
        outputs=obj['config'].get('outputs',['original']);groups=defaultdict(list);report=DATA/'Reports'/run;backups=DATA/'Backups'/run;backups.mkdir(exist_ok=True)
        receipts=[];backup_index=[];applied=[];events=[];active=None
        for x in obj['pairs']:
            p=x['config'];pl=x['plan'];item=dict(sheet=p['destination_sheet'],changes=pl['changes'] if 'original' in outputs else [],appends=pl['appends'] if 'original' in outputs else [],new_sheet=x['new_sheet'],heads=x['heads'],rows=x['rows'])
            if item['changes'] or item['appends'] or item['new_sheet']:groups[p['destination']].append(item)
        # Move: clear the approved source cells in the same run, after the destination writes.
        work=defaultdict(list)
        for f,items in groups.items():work[f].extend(items)
        if 'original' in outputs:
            for x in obj['pairs']:
                p=x['config'];pl=x['plan']
                if pl.get('clears'):work[p['source']].append(dict(sheet=p['source_sheet'],changes=[dict(row=c['row'],col=c['col'],old=c['old'],new=None,event=None) for c in pl['clears']],appends=[]))
        # Recheck arithmetic events after other users' runs.
        used=get_used()
        if 'original' in outputs and any(c['event'] and c['event'] in used for x in obj['pairs'] for c in x['plan']['changes']):raise ValueError('An arithmetic event was already applied; rescan')
        for f in work:
            if Path(f).with_name('~$'+Path(f).name).exists():raise PermissionError('Workbook appears locked: '+f)
            if Path(f).suffix.lower() not in ('.csv','.xlsx','.xlsm') and sys.platform!='win32':raise RuntimeError('Native Excel saving for XLS/XLSB requires Windows desktop Excel; XLSX, XLSM, CSV saves, previews and report exports remain available')
        log(run,owner,'executing / verify if interrupted',{'files':list(groups)})
        try:
            # Produce reports from the approved preview before changing any original.
            for i,x in enumerate(obj['pairs'],1):
                p=x['config'];pl=x['plan'];title=p.get('report_title') or f'Studio results — {p["destination_sheet"]}'
                for fmt in outputs:
                    if fmt in ('xlsx','csv','json','pdf','pdf_custom'):
                        suffix='pdf' if fmt=='pdf_custom' else fmt;W.export_table(report/f'{i}-{fmt}.{suffix}',x['heads'],x['rows'],title if fmt=='pdf_custom' else f'Processed results — {p["destination_sheet"]}')
                    elif fmt=='pdf_full':W.full_pdf(p['destination'],p['destination_sheet'],pl['changes'],pl['appends'],report/f'{i}-full.pdf')
            for j,(f,items) in enumerate(work.items(),1):
                if fingerprint(f)!=obj['files'][f]:raise ValueError('Workbook changed before write')
                if Path(f).with_name('~$'+Path(f).name).exists():raise PermissionError('Workbook appears locked')
                backup=backups/f'{j}-{Path(f).name}';shutil.copy2(f,backup)
                if fingerprint(backup)!=obj['files'][f]:raise ValueError('Backup does not match approved workbook')
                backup_index.append({'original':f,'backup':str(backup),'before_hash':obj['files'][f],'after_hash':None});(backups/'manifest.json').write_text(json.dumps(backup_index,indent=2),encoding='utf-8')
                active=f;checks=W.apply_group(f,items);applied.append(f);backup_index[-1]['after_hash']=fingerprint(f);(backups/'manifest.json').write_text(json.dumps(backup_index,indent=2),encoding='utf-8')
                for sh,r,col,v in checks:receipts.append({'file':f,'sheet':sh,'cell':W.colname(col)+str(r),'verified_value':v,'verified_at':now()})
                ev=[c.get('event') for item in items for c in item['changes'] if c.get('event')]
                with connect() as c:c.executemany('INSERT OR IGNORE INTO events VALUES (?,?)',[(e,run) for e in ev])
                active=None
            status='verified' if work else 'exported / no original changes';detail={'files_saved':applied,'verified_cells':len(receipts),'reports':sorted(p.name for p in report.iterdir()),'backups':backup_index}
        except Exception as e:
            status='failed / inspect backups';detail={'error':str(e),'files_saved':applied,'possibly_modified':active,'backups':backup_index}
        (report/'receipt.json').write_text(json.dumps(detail,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
        W.csv_export(report/'verified-cells.csv',['file','sheet','cell','verified_value','verified_at'],[[r[k] for k in ('file','sheet','cell','verified_value','verified_at')] for r in receipts]);log(run,owner,status,detail)
        return {'status':status,**detail}

def restore(run,owner):
    with LOCK:
        get_preview(run,owner);m=DATA/'Backups'/run/'manifest.json'
        if not m.exists():raise ValueError('No backups for run')
        records=json.loads(m.read_text())
        # Refuse to roll back if a subsequent edit exists or an unverified save occurred.
        for r in records:
            p=path(r['original']);b=Path(r['backup']);
            if not r['after_hash'] or fingerprint(p)!=r['after_hash'] or fingerprint(b)!=r['before_hash']:raise ValueError('Restore blocked: original changed or save was unverified; use backup manually')
            if p.with_name('~$'+p.name).exists():raise PermissionError('Close workbook before restore')
        for r in records:
            p=path(r['original']);tmp=p.with_name(p.name+'.restore.tmp');shutil.copy2(r['backup'],tmp);os.replace(tmp,p)
            if fingerprint(p)!=r['before_hash']:raise RuntimeError('Restore verification failed')
        with connect() as c:c.execute('DELETE FROM events WHERE run=?',(run,))
        log(run,owner,'restored',{'restored':[r['original'] for r in records]});return {'status':'restored'}

BUILTIN_WORKFLOWS=('Atlas PPC — Overall Meeting','A5 Towel — Sum by key copy')
def workflow_save(name,config):
    if not isinstance(config,dict) or not config.get('pairs'):raise ValueError('Workflow needs sheet pairs')
    with connect() as c:c.execute('INSERT OR REPLACE INTO workflows VALUES (?,?)',(name, json.dumps(config,ensure_ascii=False)))
def workflow_delete(name):
    if not isinstance(name,str) or not name.strip():raise ValueError('Choose a saved workflow')
    if name in BUILTIN_WORKFLOWS:raise ValueError('Built-in templates cannot be deleted')
    with connect() as c:
        changed=c.execute('DELETE FROM workflows WHERE name=?',(name,)).rowcount
        c.execute('DELETE FROM schedules WHERE name=?',(name,))
    if changed!=1:raise ValueError('Workflow not found')
def schedule_delete(name,owner):
    with connect() as c:changed=c.execute('DELETE FROM schedules WHERE name=? AND owner=?',(name,owner)).rowcount
    if changed!=1:raise ValueError('Schedule not found')
def schedule_run(name,owner):
    with connect() as c:
        if not c.execute('SELECT 1 FROM schedules WHERE name=? AND owner=?',(name,owner)).fetchone():raise ValueError('Schedule not found')
        w=c.execute('SELECT config FROM workflows WHERE name=?',(name,)).fetchone()
    if not w:raise ValueError('Workflow not found')
    return preview(json.loads(w[0]),owner,True)

def schedule_loop():
    while True:
        try:
            d=datetime.now();stamp=d.date().isoformat()
            with connect() as c:jobs=c.execute('SELECT * FROM schedules WHERE enabled=1').fetchall()
            for j in jobs:
                if j['last']==stamp or d.strftime('%H:%M')<j['at']:continue
                with connect() as c:
                    c.execute('UPDATE schedules SET last=? WHERE name=?',(stamp,j['name']));w=c.execute('SELECT config FROM workflows WHERE name=?',(j['name'],)).fetchone()
                if w:
                    try:preview(json.loads(w[0]),j['owner'],True)
                    except Exception as e:log(secrets.token_hex(10),j['owner'],'scheduled preview failed',{'error':str(e),'workflow':j['name']})
        except Exception:traceback.print_exc()
        time.sleep(30)

class Handler(BaseHTTPRequestHandler):
    def cors(self):
        origin=self.headers.get('Origin')
        if origin and origin_allowed(origin):
            self.send_header('Access-Control-Allow-Origin',origin);self.send_header('Vary','Origin');self.send_header('Access-Control-Expose-Headers','X-Studio-Version, Content-Disposition')
    def do_OPTIONS(self):
        self.send_response(204);self.cors();self.send_header('Access-Control-Allow-Methods','GET, POST, OPTIONS');self.send_header('Access-Control-Allow-Headers','Content-Type, X-Studio-Token, X-Studio-Client, X-Studio-Key');self.send_header('Access-Control-Max-Age','86400');self.send_header('Content-Length','0');self.end_headers()
    def reply(self,obj,status=200):
        body=json.dumps(obj,ensure_ascii=False,default=str,allow_nan=False).encode();self.send_response(status);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.send_header('X-Studio-Version',VERSION);self.send_header('X-Content-Type-Options','nosniff');self.cors();self.end_headers();self.wfile.write(body)
    def file(self,p,download=False):
        data=p.read_bytes();types={'.html':'text/html; charset=utf-8','.js':'text/javascript; charset=utf-8','.css':'text/css; charset=utf-8','.pdf':'application/pdf','.json':'application/json','.csv':'text/csv; charset=utf-8'};self.send_response(200);self.send_header('Content-Type',types.get(p.suffix,'application/octet-stream'));self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store');self.send_header('X-Studio-Version',VERSION);self.send_header('X-Content-Type-Options','nosniff');self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        if download:self.send_header('Content-Disposition',"attachment; filename*=UTF-8''"+quote(p.name))
        self.cors();self.end_headers();self.wfile.write(data)
    def auth(self):
        client=self.headers.get('X-Studio-Client')
        if client and client!=VERSION:raise ValueError(f'Frontend/backend version mismatch: browser {client}, server {VERSION}. Open the new launcher URL and refresh.')
        # Hosted mode: check the browser origin and optional shared access key.
        if HOSTED:
            origin=self.headers.get('Origin')
            if origin and not origin_allowed(origin):raise Denied('Origin not allowed')
            if ACCESS_KEY:
                q=parse_qs(urlsplit(self.path).query);supplied=self.headers.get('X-Studio-Key','') or (q.get('key',[''])[0] if self.command=='GET' else '')
                if not hmac.compare_digest(supplied,ACCESS_KEY):raise Denied('Access key required')
            return 'local'
        # Host checks prevent DNS rebinding in local mode; CSRF token required for mutations.
        if not LAN:
            if self.headers.get('Host') not in (HOSTPORT,HOSTPORT.replace('127.0.0.1','localhost')):raise PermissionError('Invalid Host')
            return 'local'
        try:
            auth=self.headers.get('Authorization','');assert auth.startswith('Basic ');u,p=base64.b64decode(auth[6:]).decode().split(':',1);rec=USERS[u];actual=hashlib.pbkdf2_hmac('sha256',p.encode(),bytes.fromhex(rec['salt']),300000).hex();assert hmac.compare_digest(actual,rec['hash']);return u
        except Exception:
            self.send_response(401);self.send_header('WWW-Authenticate','Basic realm="Excel Studio", charset="UTF-8"');self.end_headers();return None
    def do_GET(self):
        try:
            u=urlsplit(self.path);q=parse_qs(u.query);p=u.path
            if p=='/healthz':return self.reply({'status':'ok','version':VERSION})
            user=self.auth()
            if user is None:return
            if p in ('/','/app.js','/config.js','/eta.js','/style.css','/excel-view.js','/prompt-parser.js','/prompt-assistant.js','/review-selection.js'):return self.file(FRONTEND/('index.html' if p=='/' else p[1:]))
            if p=='/api/bootstrap':return self.reply({'token':TOKEN,'user':user,'files':list_files(),'lan':LAN,'cloud':HOSTED,'accounts':False,'access_key_required':bool(ACCESS_KEY),'mode':'cloud' if HOSTED else ('lan' if LAN else 'local'),'windows':sys.platform=='win32','root':str(ROOT),'version':VERSION,'legacy_com_read':W.ALLOW_LEGACY_COM_READ,'read_mode':'portable-first, no automatic COM fallback'})
            if p=='/api/files':return self.reply(list_files())
            if p=='/api/workflows':
                with connect() as c:return self.reply([{'name':r['name'],'config':json.loads(r['config'])} for r in c.execute('SELECT * FROM workflows ORDER BY name')])
            if p=='/api/history':
                with connect() as c:return self.reply([dict(r)|{'detail':json.loads(r['detail'])} for r in c.execute('SELECT * FROM runs WHERE owner=? ORDER BY created DESC LIMIT 200',(user,))])
            if p=='/api/schedules':
                with connect() as c:return self.reply([dict(r) for r in c.execute('SELECT * FROM schedules WHERE owner=?',(user,))])
            if p=='/api/prompt-library':return self.reply(prompt_library(user))
            if p=='/api/preview':return self.reply(public_preview(get_preview(q['id'][0],user)))
            if p=='/api/page':
                return self.reply(review_page(get_preview(q['id'][0],user),int(q['pair'][0]),q['kind'][0],int(q.get('offset',['0'])[0])))
            if p=='/api/download':
                run=q['id'][0];get_preview(run,user);name=q['name'][0];f=(DATA/'Reports'/run/name).resolve()
                if f.parent!= (DATA/'Reports'/run).resolve() or not f.is_file():raise ValueError('Report not found')
                return self.file(f,True)
            if p=='/api/workbook':
                return self.file(path(q['path'][0]),True)
            self.reply({'error':'Not found'},404)
        except Denied as e:self.reply({'error':str(e),'access_required':True},401)
        except Exception as e:self.reply({'error':str(e)},400)
    def do_POST(self):
        try:
            user=self.auth()
            if user is None:return
            if not hmac.compare_digest(self.headers.get('X-Studio-Token',''),TOKEN):raise PermissionError('Invalid request token')
            p=urlsplit(self.path).path;n=int(self.headers.get('Content-Length',0));
            if n<0 or n>200*1024*1024:raise ValueError('Upload exceeds 200 MB limit')
            if p=='/api/upload':
                q=parse_qs(urlsplit(self.path).query);original=q['name'][0];ext=Path(original).suffix.lower()
                if ext not in W.SUPPORTED:raise ValueError('Unsupported workbook type')
                stem=safe_name(Path(original).stem)[:64].rstrip(' .') or 'workbook';name=stem+ext;f=DATA/'Uploads'/f'{secrets.token_hex(4)}-{name}'
                if f.suffix.lower() not in W.SUPPORTED:raise ValueError('Unsupported workbook type')
                tmp=f.with_suffix(f.suffix+'.part')
                try:
                    with tmp.open('xb') as out:
                        left=n
                        while left:
                            b=self.rfile.read(min(left,1024*1024))
                            if not b:raise ValueError('Incomplete upload')
                            out.write(b);left-=len(b)
                    if not n:raise ValueError('Empty upload')
                    kind=W.validate_format(tmp,extension=ext)
                    os.replace(tmp,f)
                finally:tmp.unlink(missing_ok=True)
                return self.reply({'path':str(f),'name':name,'format':kind,'version':VERSION})
            if n>8*1024*1024:raise ValueError('Request too large')
            d=json.loads(self.rfile.read(n) or b'{}')
            if p=='/api/latest':return self.reply({'path':latest(d.get('folder','Input'),d['pattern'])})
            if p=='/api/discover':
                with LOCK:return self.reply(workbook_read('worksheet discovery',d['path'],lambda f,info:[dict(x,reader=info['reader']) for x in W.discover(f)]))
            if p=='/api/sheet':
                with LOCK:
                    result=workbook_read('header and row loading',d['path'],lambda f,info: (grid_table(f,d['sheet'],d['header']),info))
                t,info=result
                return self.reply({'headers':t['headers'],'rows':len(t['rows']),'sample':t['rows'][:20],'cached_values':t.get('cached_values',False),'reader':info['reader']})
            if p in ('/api/grid-page','/api/grid-values'):
                with LOCK:
                    return self.reply(workbook_read('worksheet view',d['path'],lambda f,info:(G.query if p.endswith('page') else G.values)(grid_table(f,d['sheet'],d['header']),d)))
            if p=='/api/row-page':
                with LOCK:t=workbook_read('row and cell selection',d['path'],lambda f,info:W.load(f,d['sheet'],d['header']))
                start=max(0,int(d.get('offset',0)));columns=d.get('columns',[])
                if not isinstance(columns,list) or len(columns)>8 or any(type(c) is not int or c<1 or c>len(t['headers']) for c in columns):raise ValueError('Choose up to eight valid columns')
                rows=t['rows'];jump=d.get('start_row')
                if jump is not None:
                    jump=int(jump);start=next((i for i,r in enumerate(rows) if r['row']>=jump),len(rows))
                return self.reply({'offset':start,'total':len(rows),'rows':[{'row':r['row'],'values':[E.display_value(E.val(r['values'],c)) for c in columns],'formulas':[c for c in columns if c in r.get('formulas',[])]} for r in rows[start:start+25]]})
            if p=='/api/values':
                with LOCK:t=workbook_read('selectable value loading',d['path'],lambda f,info:W.load(f,d['sheet'],d['header']))
                E.val(t['headers'],d['col']);c=Counter(E.display_value(E.val(r['values'],d['col'])) for r in t['rows'] if int(d['col']) not in r.get('errors',[]));search=E.norm(d.get('search',''));v=[{'value':k,'count':n} for k,n in c.most_common() if search in E.norm(k)];offset=max(0,int(d.get('offset',0)));return self.reply({'values':v[offset:offset+500],'total':len(v)})
            if p=='/api/file-copy':
                with LOCK:return self.reply(file_copy(d['path'],d.get('name')))
            if p=='/api/preview':return self.reply(preview(d['config'],user))
            if p=='/api/compare':return self.reply(compare(d['config']))
            if p=='/api/preview-export':return self.reply(export_preview(d['id'],user,d.get('pair',0),d.get('formats',[])))
            if p=='/api/revise':return self.reply(revise(d['id'],user,d['selection'],d['outputs']))
            if p=='/api/prompt-library':return self.reply(prompt_library(user,d['kind'],d['name'],d['data']))
            if p=='/api/approve':return self.reply(approve(d['id'],user))
            if p=='/api/cancel':
                with LOCK:
                    get_preview(d['id'],user)
                    with connect() as c:
                        changed=c.execute("UPDATE runs SET status='cancelled' WHERE id=? AND status='awaiting approval'",(d['id'],)).rowcount
                        if changed!=1:raise ValueError('Preview is no longer awaiting approval')
                return self.reply({'status':'cancelled'})
            if p=='/api/restore':return self.reply(restore(d['id'],user))
            if p=='/api/save-workflow':workflow_save(str(d['name']).strip() or 'Untitled',d['config']);return self.reply({'status':'saved'})
            if p=='/api/delete-workflow':workflow_delete(str(d.get('name') or '').strip());return self.reply({'status':'deleted'})
            if p=='/api/delete-schedule':schedule_delete(d.get('name'),user);return self.reply({'status':'deleted'})
            if p=='/api/run-schedule':return self.reply(schedule_run(d.get('name'),user))
            if p=='/api/schedule':
                if not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',d['at']):raise ValueError('Use HH:MM')
                with connect() as c:
                    old=c.execute('SELECT owner FROM schedules WHERE name=?',(d['name'],)).fetchone()
                    if old and old[0]!=user:raise PermissionError('Schedule belongs to another user')
                    c.execute('INSERT OR REPLACE INTO schedules VALUES (?,?,?,?,?)',(d['name'],d['at'],int(bool(d['enabled'])),'',user))
                return self.reply({'status':'saved'})
            self.reply({'error':'Not found'},404)
        except Denied as e:self.reply({'error':str(e),'access_required':True},401)
        except Exception as e:self.reply({'error':str(e)},400)

def main():
    global LAN,USERS,ROOTS,HOSTPORT,HOSTED
    ap=argparse.ArgumentParser();ap.add_argument('--port',type=int,default=int(os.environ.get('PORT') or 8781));ap.add_argument('--host',default=os.environ.get('EAS_HOST') or ('0.0.0.0' if os.environ.get('PORT') else '127.0.0.1'));ap.add_argument('--legacy-excel-read',action='store_true',help='Explicitly allow legacy XLS/XLT COM reading; modern workbooks never use COM for reading');ap.add_argument('--no-browser',action='store_true');ap.add_argument('--lan-config');args=ap.parse_args();W.ALLOW_LEGACY_COM_READ=args.legacy_excel_read;host=args.host;HOSTPORT=f'127.0.0.1:{args.port}'
    if host not in ('127.0.0.1','localhost'):HOSTED=True
    config=ROOT/'settings.json'
    if config.exists():ROOTS.extend(Path(x).expanduser().resolve() for x in json.loads(config.read_text()) .get('allowed_folders',[]))
    if args.lan_config:
        cfg=json.loads(Path(args.lan_config).read_text());USERS=cfg['users'];host=cfg.get('bind','0.0.0.0');LAN=True
        if not USERS:raise ValueError('LAN requires users')
    try:server=ThreadingHTTPServer((host,args.port),Handler)
    except OSError as e:raise SystemExit(f'Studio {VERSION} could not start on port {args.port}: {e}. Close the previous Studio launcher, or use Launch-Studio.bat --port 8776. Do not close unrelated services.')
    if LAN:
        ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);ctx.load_cert_chain(cfg['certificate'],cfg['key']);server.socket=ctx.wrap_socket(server.socket,server_side=True)
    threading.Thread(target=schedule_loop,daemon=True).start();url=f'{"https" if LAN else "http"}://{host if HOSTED else "127.0.0.1"}:{args.port}';print(f'Excel Automation Studio V{VERSION}: {url} | installation: {ROOT} | data: {DATA}',flush=True)
    if HOSTED:
        print(f'Cloud mode: allowed origins: {", ".join(ALLOWED_ORIGINS) or "same-origin only"}',flush=True)
        if GENERATED_KEY:print(f'Access key (set EAS_ACCESS_KEY to keep it stable): {ACCESS_KEY}',flush=True)
    if not args.no_browser:webbrowser.open(url+'/?v='+VERSION)
    server.serve_forever()
if __name__=='__main__':main()
