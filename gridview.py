"""Read-only worksheet views; use the same filter evaluator as the update planner."""
from datetime import date
from collections import Counter
import math
import engine as E


def filtered(table, side, rule, calendar, today=None):
    if side not in ('source','destination'): raise ValueError('Invalid workbook side')
    today=today or date.today()
    E.validate_config(table,table,{side+'_filter':rule,'calendar':calendar})
    epoch=table.get('epoch1904',False)
    return [r for r in table['rows'] if E.filter_ok(rule,r['values'] if side=='source' else None,r['values'] if side=='destination' else None,today,calendar,(epoch,epoch),side)]


def sort_rows(rows,col,direction):
    if direction not in ('asc','desc'):raise ValueError('Invalid sort direction')
    def key(r):
        v=E.val(r['values'],col)
        if isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v):return (0,v)
        return (1,E.norm(v))
    populated=[r for r in rows if not E.blank(E.val(r['values'],col))]
    return sorted(populated,key=key,reverse=direction=='desc')+[r for r in rows if E.blank(E.val(r['values'],col))]


def column(table,c):
    if type(c) is not int or not 1<=c<=len(table['headers']):raise ValueError('Invalid worksheet column')
    return c


def query(table,request,today=None):
    side=request.get('side','source');cal=request.get('calendar',{});rule=request.get('filter')
    rows=filtered(table,side,rule,cal,today)
    sort=request.get('sort')
    if sort: rows=sort_rows(rows,column(table,sort.get('col')),sort.get('direction'))
    start=max(0,int(request.get('offset',0)));columns=request.get('columns',[])
    if not isinstance(columns,list) or not 1<=len(columns)<=24:raise ValueError('Select 1–24 display columns')
    columns=[column(table,c) for c in columns]
    jump=request.get('start_row')
    if jump is not None:
        jump=int(jump)
        if sort:raise ValueError('Clear sorting before jumping to an Excel row')
        start=next((i for i,r in enumerate(rows) if r['row']>=jump),len(rows))
    if start>=len(rows):start=max(0,(len(rows)-1)//50*50) if rows else 0
    return {'offset':start,'total':len(rows),'unfiltered':len(table['rows']),'rows':[{'row':r['row'],'values':[E.display_value(E.val(r['values'],c)) for c in columns],'formulas':[c for c in columns if c in r.get('formulas',[])],'errors':[c for c in columns if c in r.get('errors',[])]} for r in rows[start:start+50]]}


def values(table,request,today=None):
    c=column(table,request.get('col')); rows=filtered(table,request.get('side','source'),request.get('filter'),request.get('calendar',{}),today)
    # Match the planner's normalized comparison; preserve representative display text.
    groups={};counts=Counter()
    for r in rows:
        if c in r.get('errors',[]):continue
        v=E.display_value(E.val(r['values'],c));k=E.norm(v);groups.setdefault(k,v);counts[k]+=1
    search=E.norm(request.get('search',''));ks=[k for k in groups if search in k or (not k and search in '(blank)')]
    ks.sort(key=lambda k:(not bool(k),k));offset=max(0,int(request.get('offset',0)))
    return {'total':len(ks),'values':[{'value':groups[k],'count':counts[k]} for k in ks[offset:offset+500]]}
