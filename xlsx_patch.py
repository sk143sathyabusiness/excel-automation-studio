"""Update XLSX/XLSM workbooks with the standard library only.

Used for approved saves when Windows desktop Excel is not available (hosted Linux
backend). It changes approved cell values, appends rows from a formula-free
template row and can add a new worksheet. Formulas in destination cells are never
overwritten. The whole ZIP package is copied, so styles, macros and other parts
stay intact.
"""
import math, os, posixpath, re
from pathlib import Path
from zipfile import ZipFile
from xml.sax.saxutils import escape
import portable

BAD=re.compile('[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x84\x86-\x9f\ufffe\uffff]')
ROW_RE=re.compile(r'<row\b[^>]*?(?:/>|>.*?</row>)',re.S)
CELL_RE=re.compile(r'<c\b[^>]*?\br="([A-Z]+)(\d+)"[^>]*?(?:/>|>.*?</c>)',re.S)
MAIN='http://schemas.openxmlformats.org/spreadsheetml/2006/main'
OD='http://schemas.openxmlformats.org/officeDocument/2006/relationships'
RELS='http://schemas.openxmlformats.org/package/2006/relationships'

def colname(n):
    s=''
    while n:n,r=divmod(n-1,26);s=chr(65+r)+s
    return s

def _col(ref):
    n=0
    for ch in ref:n=n*26+ord(ch)-64
    return n

def _attrs(tag):
    """Return the attribute text of a <c ...> or <row ...> start tag without r/t."""
    m=re.match(r'<[a-zA-Z]+\b([^>]*?)/?>',tag)
    raw=m.group(1) if m else ''
    raw=re.sub(r'\s+(?:r|t|spans)="[^"]*"','',raw)
    return ' '.join(raw.split())

def _cell_xml(ref,attrs,value):
    base=f' r="{ref}"'+((' '+attrs) if attrs else '')
    if value is None or value=='':return f'<c{base}/>'
    if isinstance(value,bool):return f'<c{base} t="b"><v>{"1" if value else "0"}</v></c>'
    if isinstance(value,(int,float)):
        if not math.isfinite(value):raise ValueError('Cannot write a non-finite number to Excel')
        return f'<c{base}><v>{value}</v></c>'
    text=BAD.sub('',str(value))
    return f'<c{base} t="inlineStr"><is><t xml:space="preserve">{escape(text)}</t></is></c>'

def _find_cell(row_xml,ref):
    return re.search(r'<c\b[^>]*?\br="'+re.escape(ref)+r'"[^>]*?(?:/>|>.*?</c>)',row_xml,re.S)

def _open_row(row_xml):
    """Make a self-closing <row .../> writable."""
    if row_xml.rstrip().endswith('/>'):
        return re.sub(r'/>(\s*)$',r'></row>',row_xml,count=1)
    return row_xml

def _set_cell(row_xml,row,col,value):
    ref=colname(col)+str(row)
    row_xml=_open_row(row_xml)
    m=_find_cell(row_xml,ref)
    if m:
        cell=m.group(0)
        if '<f' in cell:raise ValueError(f'Formula protected: {ref} cannot be overwritten')
        attrs=_attrs(cell)
        return row_xml[:m.start()]+_cell_xml(ref,attrs,value)+row_xml[m.end():]
    new=_cell_xml(ref,'',value)
    for c in CELL_RE.finditer(row_xml):
        if _col(c.group(1))>col:
            return row_xml[:c.start()]+new+row_xml[c.start():]
    pos=row_xml.rfind('</row>')
    return row_xml[:pos]+new+row_xml[pos:]

def _row_attr(row_xml,num):
    """Set the r attribute of the row start tag."""
    m=re.match(r'<row\b([^>]*?)(/?)>',row_xml)
    if not m:raise ValueError('Unreadable worksheet row')
    attrs=' '.join(re.sub(r'\s*r="[^"]*"','',m.group(1)).split())
    tail='</row>' if m.group(2) else row_xml[m.end():]
    return f'<row r="{num}"'+((' '+attrs) if attrs else '')+'>'+tail

def _rows(xml):
    """Split sheet XML into prefix, rows and suffix around <sheetData>."""
    m=re.search(r'<sheetData\b[^>]*?(?:/>|>(.*?)</sheetData>)',xml,re.S)
    if not m:raise ValueError('Worksheet has no sheet data')
    body=m.group(1) or ''
    rows={}
    for r in ROW_RE.finditer(body):
        rm=re.search(r'\br="(\d+)"',r.group(0))
        if not rm:raise ValueError('Worksheet row has no row number')
        rows[int(rm.group(1))]=r.group(0)
    return xml[:m.start()],m.end(),body,rows

def _write_rows(xml,rows):
    m=re.search(r'<sheetData\b[^>]*?(?:/>|>(.*?)</sheetData>)',xml,re.S)
    body=''.join(rows[n] for n in sorted(rows))
    open_tag=re.match(r'<sheetData\b[^>]*?>',m.group(0)).group(0) if not m.group(0).endswith('/>') else m.group(0)[:-2]+'>'
    return xml[:m.start()]+open_tag+body+'</sheetData>'+xml[m.end():]

def _unescape(s):
    return s.replace('&lt;','<').replace('&gt;','>').replace('&quot;','"').replace('&apos;',"'").replace('&amp;','&')

def _read_cell(row_xml,ref):
    m=_find_cell(row_xml,ref)
    if not m:return None
    cell=m.group(0)
    t=re.search(r'\bt="([^"]*)"',cell)
    kind=t.group(1) if t else 'n'
    if kind=='inlineStr':
        texts=re.findall(r'<t\b[^>]*>(.*?)</t>',cell,re.S)
        return _unescape(''.join(texts))
    v=re.search(r'<v\b[^>]*>(.*?)</v>',cell,re.S)
    if not v:return None
    raw=_unescape(v.group(1))
    if kind=='b':return raw=='1'
    if kind=='n':
        try:
            f=float(raw);return int(f) if f.is_integer() else f
        except ValueError:return raw
    return raw

def _same(a,b):
    if isinstance(a,bool) or isinstance(b,bool):return isinstance(a,bool) and isinstance(b,bool) and a==b
    if isinstance(a,(int,float)) and isinstance(b,(int,float)):return float(a)==float(b)
    return a==b or (a in (None,'') and b in (None,''))

def _new_sheet_xml(heads,rows):
    def cref(c):
        s=''
        while c:c,r=divmod(c-1,26);s=chr(65+r)+s
        return s
    data=[heads]+list(rows)
    if not heads or len(heads)>16384 or len(data)>1048576:raise ValueError('Output exceeds Excel limits')
    out=['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',f'<worksheet xmlns="{MAIN}"><sheetData>']
    for r,row in enumerate(data,1):
        cells=[]
        for c,v in enumerate(row[:len(heads)],1):
            if v is None or v=='':continue
            ref=f'{cref(c)}{r}'
            if isinstance(v,bool):cells.append(f'<c r="{ref}" t="b"><v>{1 if v else 0}</v></c>')
            elif isinstance(v,(int,float)) and math.isfinite(v):cells.append(f'<c r="{ref}"><v>{v}</v></c>')
            else:cells.append(f'<c r="{ref}" t="inlineStr"><is><t xml:space="preserve">{escape(BAD.sub("",str(v)))}</t></is></c>')
        if cells:out.append(f'<row r="{r}">'+''.join(cells)+'</row>')
    out.append('</sheetData></worksheet>')
    return ''.join(out)

def _max_sheet_num(names):
    nums=[int(x.group(1)) for x in (re.fullmatch(r'xl/worksheets/sheet(\d+)\.xml',n) for n in names) if x]
    return max(nums,default=0)+1

def _max_rel_id(xml):
    ids=[int(x) for x in re.findall(r'Id="rId(\d+)"',xml)]
    return max(ids,default=0)+1

def _force_calc(workbook_xml):
    if '<calcPr' in workbook_xml:
        if 'fullCalcOnLoad=' in workbook_xml:
            return re.sub(r'fullCalcOnLoad="[^"]*"','fullCalcOnLoad="1"',workbook_xml,count=1)
        return re.sub(r'<calcPr\b([^>]*?)/>',r'<calcPr\1 fullCalcOnLoad="1"/>',workbook_xml,count=1)
    return workbook_xml.replace('</workbook>','<calcPr fullCalcOnLoad="1"/></workbook>',1)

def apply_group(path,items):
    """Apply approved changes, appends and new sheets to one XLSX/XLSM file.

    Returns a list of (sheet,row,col,value) checks verified from the saved file.
    """
    path=Path(path)
    if path.suffix.lower() not in ('.xlsx','.xlsm'):raise ValueError('Direct save without Excel is available for XLSX and XLSM files only')
    original=path.read_bytes()
    tmp=path.with_name(path.name+'.studio.tmp')
    checks=[];sheet_edits={};extra={}
    try:
        with ZipFile(path) as z:
            sheets,_=portable._xlsx_meta(z)
            targets={s['name']:s['target'] for s in sheets}
            names=set(z.namelist())
            parts={n:z.read(n) for n in names}
        def target(name):
            if name not in targets:raise ValueError(f'Worksheet not found: {name}')
            return targets[name]
        for item in items:
            sh=item['sheet'];t=target(sh)
            sheet_edits.setdefault(t,{'changes':[],'appends':[]})
            sheet_edits[t]['changes'].extend(item['changes'])
            sheet_edits[t]['appends'].extend(item['appends'])
        for t,edit in list(sheet_edits.items()):
            xml=parts[t].decode('utf-8');pre,end,body,rows=_rows(xml)
            for c in edit['changes']:
                r,co=c['row'],c['col']
                if not isinstance(r,int) or not isinstance(co,int) or r<1 or co<1 or r>1048576 or co>16384:raise ValueError('Invalid cell address')
                if r not in rows:rows[r]=f'<row r="{r}"></row>'
                rows[r]=_set_cell(rows[r],r,co,c['new'])
            last=max(rows,default=0)
            for a in edit['appends']:
                tr=a.get('template_row');nr=last+1
                if not isinstance(tr,int) or tr<1:raise ValueError('Append needs a template row')
                if nr>1048576:raise ValueError('Excel row limit reached')
                trow=rows.get(tr)
                if trow is None:raise ValueError(f'Append template row {tr} not found')
                if '<f' in trow:raise ValueError('Append template row has formulas; this save needs Windows desktop Excel. Use report exports instead.')
                newrow=_row_attr(trow,nr)
                # Copy cell styles, clear all contents, then write mapped values.
                rebuilt=[];pos=0
                for c in CELL_RE.finditer(newrow):
                    rebuilt.append(newrow[pos:c.start()])
                    ref=c.group(1)+str(nr);rebuilt.append(_cell_xml(ref,_attrs(c.group(0)),None));pos=c.end()
                rebuilt.append(newrow[pos:]);newrow=''.join(rebuilt)
                for k,v in a['values'].items():
                    co=int(k)
                    if not 1<=co<=16384:raise ValueError('Invalid append column')
                    newrow=_set_cell(newrow,nr,co,v)
                rows[nr]=newrow;last=nr
                for k,v in a['values'].items():checks.append((sh,nr,int(k),v))
            parts[t]=_write_rows(xml,rows).encode('utf-8')
            for c in edit['changes']:checks.append((sh,c['row'],c['col'],c['new']))
        # New worksheets, if approved.
        wb=parts['xl/workbook.xml'].decode('utf-8');rels=parts['xl/_rels/workbook.xml.rels'].decode('utf-8');ct=parts['[Content_Types].xml'].decode('utf-8')
        new_count=0
        for item in items:
            n=item.get('new_sheet')
            if not n:continue
            if not isinstance(n,str) or not n.strip() or len(n)>31 or re.search(r'[\[\]:*?/\\]',n):raise ValueError('Invalid worksheet name')
            if any(s['name'].casefold()==n.casefold() for s in sheets) or any(x['name'].casefold()==n.casefold() for x in extra.get('_names',[])):raise ValueError(f'Worksheet already exists: {n}')
            extra.setdefault('_names',[]).append({'name':n})
            num=_max_sheet_num(names);part=f'xl/worksheets/sheet{num}.xml'
            while part in names:num+=1;part=f'xl/worksheets/sheet{num}.xml'
            names.add(part)
            parts[part]=_new_sheet_xml(item['heads'],item['rows']).encode('utf-8')
            rid=f'rId{_max_rel_id(rels)}'
            rels=rels.replace('</Relationships>',f'<Relationship Id="{rid}" Type="{OD}/worksheet" Target="worksheets/sheet{num}.xml"/></Relationships>')
            sid=max([int(x) for x in re.findall(r'\bsheetId="(\d+)"',wb)]+[0])+1
            esc=escape(n,{'"':'&quot;'})
            if '</sheets>' not in wb:raise ValueError('Workbook has no sheets list')
            wb=wb.replace('</sheets>',f'<sheet name="{esc}" sheetId="{sid}" r:id="{rid}"/></sheets>',1)
            if f'PartName="/{part}"' not in ct:
                ct=ct.replace('</Types>',f'<Override PartName="/{part}" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>',1)
            new_count+=1
        if new_count:
            parts['xl/workbook.xml']=wb.encode('utf-8');parts['xl/_rels/workbook.xml.rels']=rels.encode('utf-8');parts['[Content_Types].xml']=ct.encode('utf-8')
        if checks:parts['xl/workbook.xml']=_force_calc(parts['xl/workbook.xml'].decode('utf-8')).encode('utf-8')
        with ZipFile(path) as zin,ZipFile(tmp,'w') as zout:
            for info in zin.infolist():
                data=parts.get(info.filename)
                if data is None:data=zin.read(info.filename)
                zout.writestr(info,data)
            existing=set(zin.namelist())
            for name in parts:
                if name not in existing:zout.writestr(name,parts[name])
        os.replace(tmp,path)
        # Verify every written cell from the saved file.
        with ZipFile(path) as z:
            sheet_list,_=portable._xlsx_meta(z)
            tmap={s['name']:s['target'] for s in sheet_list}
            cache={}
            for sh,r,c,v in checks:
                t=tmap.get(sh)
                if t is None:raise RuntimeError(f'Save verification failed: worksheet {sh} missing')
                if t not in cache:
                    pre,end,body,rows=_rows(z.read(t).decode('utf-8'));cache[t]=rows
                row=cache[t].get(r,'');actual=_read_cell(row,colname(c)+str(r))
                if not _same(actual,v):raise RuntimeError(f'Save verification failed: {sh}!{colname(c)}{r}: {actual!r} != {v!r}')
            if new_count:
                for n in [x['name'] for x in extra.get('_names',[])]:
                    if n not in tmap:raise RuntimeError(f'Save verification failed: new worksheet {n} missing')
        return checks
    except Exception:
        # Put the original file back if anything failed after the replace.
        try:
            if path.read_bytes()!=original:path.write_bytes(original)
        except OSError:pass
        raise
    finally:
        tmp.unlink(missing_ok=True)
