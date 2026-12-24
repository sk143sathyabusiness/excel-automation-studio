"""Pure rule engine; no spreadsheet writes. All column identifiers are 1-based."""
from datetime import date, datetime, timedelta
from collections import defaultdict, Counter
from decimal import Decimal, InvalidOperation
from difflib import get_close_matches
import math, hashlib, json

def norm(v):
    if v is None: return ''
    if isinstance(v, bool): return str(v).lower()
    if isinstance(v,(int,float)) and math.isfinite(v): return format(v,'.15g')
    return ' '.join(str(v).split()).casefold()

def display_value(v):
    if v is None:return ''
    if isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v):return format(v,'.15g')
    return str(v)

def blank(v): return v is None or isinstance(v,str) and not v.strip()
def num(v):
    if isinstance(v,bool) or blank(v): raise ValueError('Expected a number')
    try: n=Decimal(str(v).strip().replace(',',''))
    except InvalidOperation: raise ValueError('Expected a number')
    if not n.is_finite(): raise ValueError('Non-finite number')
    return n

def day(v, epoch1904=False):
    if isinstance(v,datetime): return v.date()
    if isinstance(v,date): return v
    if isinstance(v,(int,float)) and not isinstance(v,bool):
        try: return date(1904,1,1)+timedelta(days=math.floor(v)) if epoch1904 else date(1899,12,30)+timedelta(days=math.floor(v)+(1 if 0<v<60 else 0))
        except (OverflowError,ValueError): return None
    if isinstance(v,str):
        try: return datetime.fromisoformat(v.strip()).date()
        except ValueError: pass
        for f in ('%d/%m/%Y','%d-%m-%Y','%d-%b-%Y','%d/%m/%Y %H:%M:%S'):
            try:return datetime.strptime(v.strip(),f).date()
            except ValueError: pass
    return None

def previous_workday(today, cal):
    days=set(cal.get('days',[0,1,2,3,4,5])); holidays=set(cal.get('holidays',[]))
    if not days or not days <= set(range(7)): raise ValueError('Select valid working days')
    for i in range(1,3670):
        d=today-timedelta(days=i)
        if d.weekday() in days and d.isoformat() not in holidays: return d
    raise ValueError('No working day found')

def val(row,col):
    if row is None: return None
    i=int(col)-1
    if i<0 or i>=len(row): raise ValueError(f'Invalid column {col}')
    return row[i]

def filter_ok(rule,s,d,today,cal,epochs=(False,False), default='source'):
    if not rule: return True
    if 'rules' in rule:
        group=rule.get('logic','AND'); rs=rule['rules']
        if group not in ('AND','OR'): raise ValueError('Invalid filter group')
        return (all if group=='AND' else any)(filter_ok(r,s,d,today,cal,epochs,default) for r in rs) if rs else True
    side=rule.get('side',default)
    if side not in ('source','destination'): raise ValueError('Invalid filter side')
    a=val(s if side=='source' else d,rule['col']); b=rule.get('value'); op=rule['op']
    if 'other' in rule:
        other=rule['other']; b=val(s if other['side']=='source' else d,other['col'])
    if op=='blank': return blank(a)
    if op=='not_blank': return not blank(a)
    if op in ('in','not_in'):
        ok=norm(a) in {norm(x) for x in (b if isinstance(b,list) else [b])};return ok if op=='in' else not ok
    if op in ('eq','ne','contains','starts','ends'):
        x,y=norm(a),norm(b)
        return {'eq':x==y,'ne':x!=y,'contains':y in x,'starts':x.startswith(y),'ends':x.endswith(y)}[op]
    if op in ('gt','ge','lt','le','between'):
        try:
            x=num(a)
            if op=='between':return num(b[0])<=x<=num(b[1])
            y=num(b);return {'gt':x>y,'ge':x>=y,'lt':x<y,'le':x<=y}[op]
        except (ValueError,TypeError,IndexError): return False
    if op.startswith('date_') or op in ('today','yesterday','previous_workday','this_week','this_month'):
        x=day(a,epochs[0 if side=='source' else 1]);
        if not x:return False
        if op=='today':return x==today
        if op=='yesterday':return x==today-timedelta(days=1)
        if op=='previous_workday':return x==previous_workday(today,cal)
        if op=='this_week':return today-timedelta(days=today.weekday())<=x<=today+timedelta(days=6-today.weekday())
        if op=='this_month':return (x.year,x.month)==(today.year,today.month)
        if op=='date_between':return bool(day(b[0]) and day(b[1]) and day(b[0])<=x<=day(b[1]))
        if op=='date_eq':return x==day(b)
    raise ValueError(f'Unknown filter {op}')

def transform(old,source,op,blank_rule='keep'):
    if blank(source):
        if blank_rule=='keep':return old
        if blank_rule=='clear':return None
        if blank_rule=='zero':source=0
        else:raise ValueError('Unknown blank rule')
    if op in ('copy','replace'):return source
    if op=='fill_blank':return source if blank(old) else old
    if op not in ('add','subtract','multiply','divide','max','min'):raise ValueError('Unknown operation')
    b=num(source)
    if blank(old) and op in ('max','min'):return float(b)
    a=Decimal(0) if blank(old) else num(old)
    if op=='divide' and b==0:raise ValueError('Division by zero')
    result={'add':lambda:a+b,'subtract':lambda:a-b,'multiply':lambda:a*b,'divide':lambda:a/b,'max':lambda:max(a,b),'min':lambda:min(a,b)}[op]()
    if not blank(old) and result==a:return old
    result=float(result)
    if not math.isfinite(result):raise ValueError('Numeric overflow')
    return result

def key(row, mappings, side, mode='normalized'):
    values=[val(row,m[side]) for m in mappings]
    if any(blank(v) for v in values):return None
    return tuple(norm(v) if mode=='normalized' else str(v) for v in values)

def digest(obj):return hashlib.sha256(json.dumps(obj,sort_keys=True,default=str,ensure_ascii=False).encode()).hexdigest()

def suggest(src,dst):
    aliases={'design':'design name','design no':'design number','order no':'order number','buyer no':'buyer number','po qty':'po quantity','colour':'color'}
    def canonical(x):
        x=norm(x).replace('_',' ');return '' if x.startswith('(column ') else aliases.get(x,x)
    d=defaultdict(list)
    for c in dst:d[canonical(c['name'])].append(c['col'])
    counts=Counter(canonical(c['name']) for c in src)
    return [{'source':c['col'],'destination':d[canonical(c['name'])][0]} for c in src if counts[canonical(c['name'])]==1 and len(d[canonical(c['name'])])==1 and canonical(c['name'])]

FILTER_OPS={'blank','not_blank','in','not_in','eq','ne','contains','starts','ends','gt','ge','lt','le','between','date_eq','date_between','today','yesterday','previous_workday','this_week','this_month'}
OPERATIONS={'copy','replace','fill_blank','add','subtract','multiply','divide','max','min'}
AGGREGATES={'sum','max','min','first','last','latest','earliest','count'}
def validate_config(src,dst,cfg):
    tabs={'source':src['headers'],'destination':dst['headers']}
    def column(side,c):
        if side not in tabs or isinstance(c,bool) or c is None:raise ValueError('Select a valid filter/mapping field')
        try:n=int(c)
        except (TypeError,ValueError):raise ValueError('Select a valid filter/mapping field') from None
        if str(n)!=str(c) or not 1<=n<=len(tabs[side]):raise ValueError(f'Invalid {side} column {c}')
        return n
    def rule(r,default,cross=False):
        if not r:return
        if not isinstance(r,dict):raise ValueError('Invalid filter')
        if 'rules' in r:
            if r.get('logic','AND') not in ('AND','OR') or not isinstance(r['rules'],list):raise ValueError('Invalid filter group')
            for x in r['rules']:rule(x,default,cross)
            return
        side=r.get('side',default);column(side,r.get('col'))
        if not cross and side!=default:raise ValueError('Source/destination filters must use their own workbook')
        op=r.get('op');v=r.get('value')
        if op not in FILTER_OPS:raise ValueError('Unknown filter operation')
        if 'other' in r:
            if not cross or op not in {'eq','ne','contains','starts','ends','gt','ge','lt','le'}:raise ValueError('Invalid cross-field comparison')
            column(r['other'].get('side'),r['other'].get('col'));return
        if op in ('in','not_in') and (not isinstance(v,list) or not v):raise ValueError('Select at least one filter value')
        if op in ('gt','ge','lt','le'):num(v)
        if op=='between':
            if not isinstance(v,list) or len(v)!=2 or num(v[0])>num(v[1]):raise ValueError('Invalid numeric range')
        if op=='date_eq' and not day(v):raise ValueError('Enter a valid date')
        if op=='date_between' and (not isinstance(v,list) or len(v)!=2 or not day(v[0]) or not day(v[1]) or day(v[0])>day(v[1])):raise ValueError('Invalid date range')
    for name in ('matches','duplicate_guard','append_fields'):
        maps=cfg.get(name,[])
        for m in maps:column('source',m.get('source'));column('destination',m.get('destination'))
        if len({int(m['destination']) for m in maps})!=len(maps):raise ValueError(f'Duplicate destination mapping in {name}')
    if {int(m['destination']) for m in cfg.get('matches',[])} & {int(m['destination']) for m in cfg.get('append_fields',[])}:raise ValueError('Append fields cannot overwrite matching fields')
    for o in cfg.get('operations',[]):
        column('source',o.get('source'));column('destination',o.get('destination'))
        if o.get('op') not in OPERATIONS or o.get('blank','keep') not in ('keep','zero','clear'):raise ValueError('Invalid column operation or blank policy')
        if int(o['destination']) in {int(m['destination']) for m in cfg.get('matches',[])}:raise ValueError('An operation cannot overwrite a match-key field; use a different key')
        rule(o.get('condition'),'source',True)
    rule(cfg.get('source_filter'),'source');rule(cfg.get('destination_filter'),'destination')
    if cfg.get('unmatched','report') not in ('report','skip','append'):raise ValueError('Invalid unmatched policy')
    for side,t in [('source',src),('destination',dst)]:
        rs=cfg.get(side+'_rows');cs=cfg.get(side+'_cells')
        valid_rows={r['row'] for r in t['rows']}
        if rs is not None:
            if not isinstance(rs,list) or not rs or any(type(r) is not int or r not in valid_rows for r in rs):raise ValueError(f'Invalid or empty {side} row selection; select populated data rows')
        if cs is not None:
            if not isinstance(cs,list) or not cs or any(not isinstance(c,list) or len(c)!=2 or type(c[0]) is not int or c[0] not in valid_rows or type(c[1]) is not int or not 1<=c[1]<=len(t['headers']) for c in cs):raise ValueError(f'Invalid or empty {side} cell selection')
        if (rs is not None or cs is not None) and cfg.get(side+'_auto'):raise ValueError('Exact row/cell selections require a fixed file, not automatic latest-file selection')
    if cfg.get('unmatched')=='append' and any(cfg.get(side+'_'+kind) is not None for side in ('source','destination') for kind in ('rows','cells')):raise ValueError('Appending is not available with exact row/cell selections; use filters instead')
    cal=cfg.get('calendar',{});previous_workday(date.today(),cal)
    for h in cal.get('holidays',[]):
        if not isinstance(h,str) or not day(h) or day(h).isoformat()!=h:raise ValueError('Invalid holiday date; use YYYY-MM-DD')

def plan(src,dst,cfg,today,used=None):
    """src,dst: {rows:[{row,values,formulas}],headers,epoch1904}; pure plan."""
    used=used or set(); keys=cfg.get('matches',[]); ops=cfg.get('operations',[]); cal=cfg.get('calendar',{})
    if not keys or not ops:raise ValueError('At least one match and one operation are required')
    validate_config(src,dst,cfg)
    mode=cfg.get('matching','normalized'); duplicate=cfg.get('duplicates','review')
    if mode not in ('normalized','exact') or duplicate not in ('review','first','last','sum'):raise ValueError('Invalid matching policy')
    if len({int(o['destination']) for o in ops})!=len(ops):raise ValueError('Only one operation per destination column in a pair')
    for m in keys:
        val(src['headers'],m['source']);val(dst['headers'],m['destination'])
    for o in ops:
        val(src['headers'],o['source']);val(dst['headers'],o['destination'])
    epochs=(src.get('epoch1904',False),dst.get('epoch1904',False))
    sr=set(cfg['source_rows']) if cfg.get('source_rows') is not None else None
    dr=set(cfg['destination_rows']) if cfg.get('destination_rows') is not None else None
    scells={tuple(c) for c in cfg['source_cells']} if cfg.get('source_cells') is not None else None
    dcells={tuple(c) for c in cfg['destination_cells']} if cfg.get('destination_cells') is not None else None
    ss=[r for r in src['rows'] if (sr is None or r['row'] in sr) and filter_ok(cfg.get('source_filter'),r['values'],None,today,cal,epochs)]
    dd=[r for r in dst['rows'] if (dr is None or r['row'] in dr) and filter_ok(cfg.get('destination_filter'),None,r['values'],today,cal,epochs,'destination')]
    si=defaultdict(list); di=defaultdict(list)
    for r in ss:si[None if any(int(m['source']) in r.get('errors',[]) for m in keys) else key(r['values'],keys,'source',mode)].append(r)
    for r in dst['rows']:di[None if any(int(m['destination']) in r.get('errors',[]) for m in keys) else key(r['values'],keys,'destination',mode)].append(r)
    guard=cfg.get('duplicate_guard',[]); sg=Counter(); dg=Counter()
    if guard:
        sg.update(key(r['values'],guard,'source',mode) for r in ss);dg.update(key(r['values'],guard,'destination',mode) for r in dst['rows'])
    changes=[]; exceptions=[]; appends=[]; results=[]; matched=0; unchanged=0; clears={}
    def exc(reason,r=None,source=None,**kw):exceptions.append(dict(reason=reason,destination_row=r['row'] if r else None,source_row=source['row'] if source else None,**kw))
    for r in dd:
        k=None if any(int(m['destination']) in r.get('errors',[]) for m in keys) else key(r['values'],keys,'destination',mode); candidates=si.get(k,[]) if k else []
        if not k:exc('Incomplete key',r);continue
        if len(di[k])>1:exc('Duplicate destination key',r);continue
        if guard and dg[key(r['values'],guard,'destination',mode)]>1:exc('Duplicate guard (destination)',r);continue
        if not candidates:
            if cfg.get('approximate'):
                # Suggestions are never used for writes; bound work on large datasets.
                sample=[' | '.join(x) for x in list(si)[:2000] if x]
                near=get_close_matches(' | '.join(k),sample,n=3,cutoff=.8)
            else:near=[]
            exc('No source match',r,suggestions=near);continue
        if guard and any(sg[key(s['values'],guard,'source',mode)]>1 for s in candidates):exc('Duplicate guard (source)',r);continue
        if len(candidates)>1 and duplicate=='review':exc('Duplicate source key',r);continue
        if duplicate=='sum' and len(candidates)>1 and any(o.get('condition') for o in ops):exc('Conditional aggregation requires manual review',r);continue
        s=candidates[-1] if duplicate=='last' else candidates[0]; matched+=1; output=list(r['values']); count=0
        for o in ops:
            dc=int(o['destination']); sc=int(o['source']); old=val(r['values'],dc); srcval=val(s['values'],sc)
            if dcells is not None and (r['row'],dc) not in dcells:continue
            if scells is not None and any((z['row'],sc) not in scells for z in (candidates if duplicate=='sum' else [s])):continue
            if dc in r.get('formulas',[]):exc('Formula protected',r,s,column=dc);continue
            if dc in r.get('errors',[]):exc('Destination Excel error',r,s,column=dc);continue
            if sc in s.get('errors',[]) or (duplicate=='sum' and any(sc in z.get('errors',[]) for z in candidates)):exc('Source Excel error',r,s,column=dc);continue
            if not filter_ok(o.get('condition'),s['values'],r['values'],today,cal,epochs):continue
            try:
                if duplicate=='sum' and len(candidates)>1:
                    vs=[val(z['values'],sc) for z in candidates if not blank(val(z['values'],sc))]; srcval=float(sum((num(v) for v in vs),Decimal(0))) if vs else None
                if o.get('nonnegative_integer') and not blank(srcval):
                    q=num(srcval)
                    if q<0 or q!=q.to_integral_value():raise ValueError('Expected nonnegative integer quantity')
                new=transform(old,srcval,o['op'],o.get('blank','keep'))
                event=digest([cfg.get('destination'),cfg.get('destination_sheet'),k,dc,o['op'],[z['values'] for z in (candidates if duplicate=='sum' else [s])]]) if o['op'] in ('add','subtract','multiply','divide') else None
                if event and event in used:exc('Arithmetic event already applied',r,s,column=dc);continue
                if old==new or (blank(old) and blank(new)):continue
                changes.append(dict(row=r['row'],col=dc,old=old,new=new,source_row=s['row'],source_col=sc,source_value=srcval,source_rows=[z['row'] for z in candidates] if duplicate=='sum' else [s['row']],operation=o['op'],event=event));output[dc-1]=new;count+=1
                if cfg.get('move'):
                    # Move: clear each source cell that fed this copy, never a formula.
                    for z in (candidates if duplicate=='sum' else [s]):
                        if sc in z.get('formulas',[]):continue
                        ok=(z['row'],sc);clears.setdefault(ok,{'row':z['row'],'col':sc,'old':val(z['values'],sc),'rows':[]})
                        if r['row'] not in clears[ok]['rows']:clears[ok]['rows'].append(r['row'])
            except (ValueError,ArithmeticError) as e:exc(str(e),r,s,column=dc)
        if not count:unchanged+=1
        results.append({'row':r['row'],'values':output})
    for k, candidates in si.items():
        if not k:
            for s in candidates:exc('Incomplete source key',source=s)
            continue
        if k in di:continue
        s=candidates[0]
        if cfg.get('unmatched')!='append':
            if cfg.get('unmatched','report')=='report':exc('Unmatched source',source=s)
            continue
        if len(candidates)!=1 or (guard and sg[key(s['values'],guard,'source',mode)]>1):exc('Ambiguous append',source=s);continue
        template=cfg.get('template_row')
        tr=next((r for r in dst['rows'] if r['row']==template),None)
        if not tr:exc('Append requires approved template row',source=s);continue
        # Copy formatting/formulas only. Never copy unrelated constants from template.
        mapped={int(m['destination']):val(s['values'],m['source']) for m in keys+cfg.get('append_fields',[])}
        if any(int(m['source']) in s.get('errors',[]) for m in keys+cfg.get('append_fields',[])):
            exc('Append mapping contains source error',source=s);continue
        try:
            for o in ops:
                dc,sc=int(o['destination']),int(o['source'])
                if sc in s.get('errors',[]):raise ValueError('Append operation contains source error')
                if o.get('condition') and not filter_ok(o['condition'],s['values'],[mapped.get(i) for i in range(1,len(dst['headers'])+1)],today,cal,epochs):continue
                v=val(s['values'],sc)
                if o.get('nonnegative_integer') and not blank(v):
                    q=num(v)
                    if q<0 or q!=q.to_integral_value():raise ValueError('Expected nonnegative integer quantity')
                mapped[dc]=transform(mapped.get(dc),v,o['op'],o.get('blank','keep'))
        except (ValueError,ArithmeticError) as e:exc('Append rejected: '+str(e),source=s);continue
        if any(c in tr.get('formulas',[]) for c in mapped):exc('Append mapping conflicts with template formula',source=s);continue
        appends.append({'source_row':s['row'],'template_row':template,'values':mapped})
    return dict(changes=changes,exceptions=exceptions,appends=appends,results=results,clears=[clears[k] for k in sorted(clears)],filtered_source_rows=[r['row'] for r in ss],filtered_destination_rows=[r['row'] for r in dd],summary={'source_rows':len(ss),'destination_rows':len(dd),'matched':matched,'updates':len(changes),'unchanged':unchanged,'exceptions':len(exceptions),'appends':len(appends),'source_clears':len(clears)})

def validate_grouped_config(src,dst,cfg):
    """Grouped (many-to-one) copy: same checks as plan plus aggregate rules."""
    c=dict(cfg);c['operations']=[dict(o,op=o.get('op','replace')) for o in cfg.get('operations',[])]
    validate_config(src,dst,c)
    for o in cfg.get('operations',[]):
        if o.get('aggregate','sum') not in AGGREGATES:raise ValueError('Unknown aggregate operation')
    if cfg.get('unmatched','report')=='append':raise ValueError('Grouped copy cannot append unmatched source rows; report them instead')
    if cfg.get('move'):raise ValueError('Move (clear source) is not available in sum by key mode')

def _aggregate(candidates,sc,agg,epoch1904=False):
    """Return (value,used_rows). Numeric aggregates skip blank/non-numeric cells."""
    rows=sorted(candidates,key=lambda r:r['row'])
    if agg=='count':
        used=[r for r in rows if sc not in r.get('errors',[]) and not blank(val(r['values'],sc))]
        return len(used),used
    if agg in ('sum','max','min'):
        nums=[]
        for r in rows:
            if sc in r.get('errors',[]):continue
            v=val(r['values'],sc)
            if blank(v):continue
            try:n=num(v)
            except (ValueError,TypeError):continue
            nums.append((n,r))
        if not nums:return None,[]
        if agg=='sum':
            t=sum((n for n,_ in nums),Decimal(0));f=float(t)
            return (int(f) if f.is_integer() else f),[r for _,r in nums]
        pick=(max if agg=='max' else min)(nums,key=lambda x:x[0]);f=float(pick[0])
        return (int(f) if f.is_integer() else f),[r for _,r in nums]
    if agg in ('first','last'):
        used=[r for r in rows if sc not in r.get('errors',[]) and not blank(val(r['values'],sc))]
        if not used:return None,[]
        r=used[0] if agg=='first' else used[-1]
        return val(r['values'],sc),used
    if agg in ('latest','earliest'):
        picks=[]
        for r in rows:
            if sc in r.get('errors',[]):continue
            v=val(r['values'],sc)
            if blank(v):continue
            d=day(v,epoch1904)
            if d is None:continue
            picks.append((d,r,v))
        if not picks:return None,[]
        pick=(max if agg=='latest' else min)(picks,key=lambda x:x[0])
        return pick[2],[r for _,r,_ in picks]
    raise ValueError(f'Unknown aggregate {agg}')

def plan_grouped(src,dst,cfg,today,used=None):
    """Aggregate many filtered source rows into one destination row per match key. Pure; no writes."""
    used=used or set();keys=cfg.get('matches',[]);cal=cfg.get('calendar',{})
    if not keys or not cfg.get('operations'):raise ValueError('At least one match and one operation are required')
    cfg=dict(cfg);cfg['operations']=[dict(o,op=o.get('op','replace'),aggregate=o.get('aggregate','sum')) for o in cfg['operations']]
    validate_grouped_config(src,dst,cfg)
    ops=cfg['operations'];mode=cfg.get('matching','normalized')
    if mode not in ('normalized','exact'):raise ValueError('Invalid matching policy')
    if len({int(o['destination']) for o in ops})!=len(ops):raise ValueError('Only one operation per destination column in a pair')
    epochs=(src.get('epoch1904',False),dst.get('epoch1904',False))
    sr=set(cfg['source_rows']) if cfg.get('source_rows') is not None else None
    dr=set(cfg['destination_rows']) if cfg.get('destination_rows') is not None else None
    scells={tuple(c) for c in cfg['source_cells']} if cfg.get('source_cells') is not None else None
    dcells={tuple(c) for c in cfg['destination_cells']} if cfg.get('destination_cells') is not None else None
    ss=[r for r in src['rows'] if (sr is None or r['row'] in sr) and filter_ok(cfg.get('source_filter'),r['values'],None,today,cal,epochs)]
    dd=[r for r in dst['rows'] if (dr is None or r['row'] in dr) and filter_ok(cfg.get('destination_filter'),None,r['values'],today,cal,epochs,'destination')]
    changes=[];exceptions=[];results=[];matched=0;unchanged=0
    def exc(reason,r=None,source=None,**kw):exceptions.append(dict(reason=reason,destination_row=r['row'] if r else None,source_row=source['row'] if source else None,**kw))
    groups=defaultdict(list)
    for r in ss:
        k=None if any(int(m['source']) in r.get('errors',[]) for m in keys) else key(r['values'],keys,'source',mode)
        if k is None:exc('Incomplete source key',source=r);continue
        groups[k].append(r)
    di=defaultdict(list)
    for r in dst['rows']:di[None if any(int(m['destination']) in r.get('errors',[]) for m in keys) else key(r['values'],keys,'destination',mode)].append(r)
    guard=cfg.get('duplicate_guard',[]);sg=Counter();dg=Counter()
    if guard:
        sg.update(key(r['values'],guard,'source',mode) for r in ss);dg.update(key(r['values'],guard,'destination',mode) for r in dst['rows'])
    for r in dd:
        k=None if any(int(m['destination']) in r.get('errors',[]) for m in keys) else key(r['values'],keys,'destination',mode)
        if not k:exc('Incomplete key',r);continue
        if len(di[k])>1:exc('Duplicate destination key',r);continue
        if guard and dg[key(r['values'],guard,'destination',mode)]>1:exc('Duplicate guard (destination)',r);continue
        candidates=groups.get(k,[])
        if not candidates:exc('No source match',r);continue
        if guard and any(sg[key(s['values'],guard,'source',mode)]>1 for s in candidates):exc('Duplicate guard (source)',r);continue
        matched+=1;output=list(r['values']);count=0
        for o in ops:
            dc=int(o['destination']);sc=int(o['source']);old=val(r['values'],dc)
            if dcells is not None and (r['row'],dc) not in dcells:continue
            cands=[s for s in candidates if scells is None or (s['row'],sc) in scells]
            if not cands:continue
            if dc in r.get('formulas',[]):exc('Formula protected',r,column=dc);continue
            if dc in r.get('errors',[]):exc('Destination Excel error',r,column=dc);continue
            if any(sc in s.get('errors',[]) for s in cands):exc('Source Excel error',r,column=dc);continue
            if o.get('condition'):
                cands=[s for s in cands if filter_ok(o['condition'],s['values'],r['values'],today,cal,epochs)]
                if not cands:continue
            try:
                srcval,used_rows=_aggregate(cands,sc,o['aggregate'],epochs[0])
                if o.get('nonnegative_integer') and not blank(srcval):
                    q=num(srcval)
                    if q<0 or q!=q.to_integral_value():raise ValueError('Expected nonnegative integer quantity')
                new=transform(old,srcval,o['op'],o.get('blank','keep'))
                event=digest([cfg.get('destination'),cfg.get('destination_sheet'),k,dc,o['op'],o['aggregate'],srcval,[z['row'] for z in used_rows]]) if o['op'] in ('add','subtract','multiply','divide') else None
                if event and event in used:exc('Arithmetic event already applied',r,column=dc);continue
                if old==new or (blank(old) and blank(new)):continue
                changes.append(dict(row=r['row'],col=dc,old=old,new=new,source_row=used_rows[0]['row'] if used_rows else None,source_col=sc,source_value=srcval,source_rows=[z['row'] for z in used_rows],operation=o['op'],aggregate=o['aggregate'],group_count=len(cands),event=event));output[dc-1]=new;count+=1
            except (ValueError,ArithmeticError) as e:exc(str(e),r,column=dc)
        if not count:unchanged+=1
        results.append({'row':r['row'],'values':output})
    for k,candidates in groups.items():
        if k in di:continue
        if cfg.get('unmatched','report')=='report':exc('Unmatched source',source=candidates[0])
    return dict(changes=changes,exceptions=exceptions,appends=[],results=results,clears=[],filtered_source_rows=[r['row'] for r in ss],filtered_destination_rows=[r['row'] for r in dd],summary={'source_rows':len(ss),'destination_rows':len(dd),'groups':len(groups),'matched':matched,'updates':len(changes),'unchanged':unchanged,'exceptions':len(exceptions),'appends':0,'source_clears':0})
