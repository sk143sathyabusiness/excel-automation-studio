"""Windows native Excel adapter, CSV adapter and reports. Excel macros never run."""
from contextlib import contextmanager
from pathlib import Path
import csv, json, os, sys, tempfile, shutil, math
from functools import lru_cache
from zipfile import ZipFile, BadZipFile
from datetime import date,datetime
from engine import norm,blank
EXCEL={'.xlsx','.xlsm','.xlsb','.xls','.xltx','.xltm','.xlt'}
SUPPORTED=EXCEL|{'.csv'}
WRITABLE={'.xlsx','.xlsm','.xlsb','.xls','.csv'}
MAX_CELLS=5_000_000
# Legacy COM reading is opt-in; never fall back to COM for OOXML/XLSB.
ALLOW_LEGACY_COM_READ=False

OLE_MAGIC=b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
MODERN_XML={'.xlsx','.xlsm','.xltx','.xltm'}
LEGACY={'.xls','.xlt'}

def validate_format(path, extension=None):
    """Validate container before discovery or native Excel opening; never execute macros."""
    p=Path(path);ext=(extension or p.suffix).lower()
    if ext not in SUPPORTED:raise ValueError(f'Unsupported workbook extension: {ext}')
    with p.open('rb') as f:head=f.read(4096)
    if not head:raise ValueError(f'{p.name}: empty workbook; download the complete attachment again.')
    if ext=='.csv':
        if head.startswith((b'PK\x03\x04',b'PK\x05\x06',OLE_MAGIC)) or b'\x00' in head:raise ValueError(f'{p.name}: not a UTF-8 CSV file. Export as CSV UTF-8 in Excel.')
        return 'csv'
    if head.startswith(OLE_MAGIC):
        if ext in LEGACY:return 'legacy'
        raise ValueError(f'{p.name}: encrypted/password-protected Excel container or mismatched extension. Open it in desktop Excel with authorized access and save a permitted readable copy with the correct file type; Studio cannot preview encrypted workbooks.')
    if head.startswith(b'PK'):
        try:
            with ZipFile(p) as z:names=set(z.namelist())
        except (BadZipFile,OSError) as e:raise ValueError(f'{p.name}: incomplete or damaged Excel ZIP container; download again or open a copy in Excel.') from e
        kind='xlsb' if 'xl/workbook.bin' in names else 'ooxml' if 'xl/workbook.xml' in names else None
        if not kind:raise ValueError(f'{p.name}: ZIP archive is not an Excel workbook.')
        if (kind=='xlsb' and ext=='.xlsb') or (kind=='ooxml' and ext in MODERN_XML):return kind
        raise ValueError(f'{p.name}: the contents are {"XLSB" if kind=="xlsb" else "XLSX-family"} but the extension is {ext}. Use Excel Save As with the correct file format; do not merely rename the extension.')
    text=head.lstrip(b'\xef\xbb\xbf \t\r\n').lower()
    if text.startswith((b'<html',b'<!doctype',b'<?xml',b'<table')):raise ValueError(f'{p.name}: HTML/XML report, not a native Excel workbook. Open the report in Excel and save as .xlsx or export CSV UTF-8.')
    if ext in LEGACY and head[:2] in (b'\x09\x00',b'\x09\x02',b'\x09\x04',b'\x09\x08'):return 'legacy'
    raise ValueError(f'{p.name}: unrecognized or damaged workbook content. Re-download the file or save a valid copy in Excel.')

def reader_info(path):
    p=Path(path).resolve();kind=validate_format(p)
    readers={'csv':'CSV text reader','ooxml':'Direct OOXML reader (no Excel COM)','xlsb':'Direct XLSB reader (no Excel COM)','legacy':'Legacy Excel COM (explicit opt-in only)'}
    if kind=='legacy' and not ALLOW_LEGACY_COM_READ:
        raise ValueError(f'{p.name}: legacy XLS/XLT requires an authorized Save As XLSX copy, or launch Studio with --legacy-excel-read. Automatic COM discovery is disabled to avoid Excel Open failures.')
    return {'format':kind,'reader':readers[kind],'path':str(p),'bytes':p.stat().st_size}

def open_failure(path,writable,exc):
    p=Path(path);mode='write' if writable else 'read'
    return RuntimeError(f'Excel could not open the workbook for {mode}: {p}. '
        'Check that the exact file opens normally in desktop Excel, that you have permission, and that it is not encrypted, damaged, or blocked by your organization. '
        'For legacy .xls/.xlt input, save an authorized .xlsx copy and select that copy for preview. '
        'For direct updates, close the destination in Excel and other sessions; use the original accessible path. '
        'If the full path is very long, try a shorter approved folder with a test copy. '
        f'Excel detail: {exc}')

def colname(n):
    s=''
    while n:n,r=divmod(n-1,26);s=chr(65+r)+s
    return s

def matrix(x,rows,cols):
    if rows==cols==1:return [[x]]
    return [list(r) for r in x]

def clean(v):
    if v is None or isinstance(v,(str,bool,int)):return v
    if isinstance(v,float):return v if math.isfinite(v) else None
    if isinstance(v,(date,datetime)):return v.isoformat()
    return str(v)

def equal(a,b):return a==b or blank(a) and blank(b)
def formula(v):return isinstance(v,str) and v.startswith('=')
def literal(v):return "'"+v if isinstance(v,str) and v else v

def error(v):return isinstance(v,int) and -2146826300 <= v <= -2146826200

@contextmanager
def excel(path=None,writable=False):
    if path:validate_format(path)
    if sys.platform!='win32':raise RuntimeError('Native Excel operations require Windows and Microsoft Excel desktop. XLSX, XLSM and CSV saves and all previews work without Excel.')
    import pythoncom
    import win32com.client
    pythoncom.CoInitialize(); app=None; wb=None
    try:
        app=win32com.client.DispatchEx('Excel.Application');app.Visible=False;app.DisplayAlerts=False;app.EnableEvents=False;app.AskToUpdateLinks=False;app.AutomationSecurity=3
        if path:
            if writable and Path(path).suffix.lower() not in WRITABLE:raise ValueError('Excel templates cannot be modified in place')
            try:
                wb=app.Workbooks.Open(str(Path(path).resolve()),UpdateLinks=0,ReadOnly=not writable,IgnoreReadOnlyRecommended=True,Notify=False,AddToMru=False)
            except Exception as e:raise open_failure(Path(path).resolve(),writable,e) from e
            if writable and wb.ReadOnly:raise PermissionError('Workbook is read-only or locked by another user')
        else:wb=app.Workbooks.Add()
        yield app,wb
    finally:
        if wb is not None:
            try:wb.Close(SaveChanges=False)
            except Exception:pass
        if app is not None:
            try:app.Quit()
            except Exception:pass
        pythoncom.CoUninitialize()

def csv_rows(path):
    with open(path,encoding='utf-8-sig',newline='') as f:
        data=list(csv.reader(f))
    width=max(map(len,data),default=1)
    if width*len(data)>MAX_CELLS:raise ValueError('Workbook exceeds cell limit')
    return [r+['']*(width-len(r)) for r in data]

def headers(values,hr):
    if hr<1 or hr>len(values):raise ValueError('Invalid header row')
    return [{'col':i,'letter':colname(i),'name':str(v).strip() if not blank(v) else f'(Column {colname(i)})'} for i,v in enumerate(values[hr-1],1)]

def detect(values):
    # Suggest a text-rich header among the first 25 rows, favor uniqueness and row density.
    def score(r):
        texts=[norm(x) for x in r if isinstance(x,str) and not blank(x)]
        return (len(set(texts))*1.5+len(texts)*.3-sum(not blank(x) and not isinstance(x,str) for x in r)*.7) if len(texts)>=2 else len(texts)
    return max(range(min(25,len(values))),key=lambda i:score(values[i])-i*.10)+1 if values else 1

def get_extent(ws):
    # UsedRange includes formatting on entire rows/columns. Search actual formulas/values instead.
    # Specify every persistent Find setting to avoid dependence on the user's last Excel search.
    def last(order):
        return ws.Cells.Find(What="*", After=ws.Cells(1,1), LookIn=-4123,
                             LookAt=2, SearchOrder=order, SearchDirection=2,
                             MatchCase=False, MatchByte=False, SearchFormat=False)
    row=last(1);col=last(2)
    nr=int(row.Row) if row is not None else 1;nc=int(col.Column) if col is not None else 1
    if nr*nc>MAX_CELLS:raise ValueError(f'{ws.Name}: actual populated rectangle {nr:,} × {nc:,} exceeds {MAX_CELLS:,} cells; split the data or remove stray values')
    return nr,nc

def _cache_key(path):
    p=Path(path).resolve();st=p.stat();return str(p),st.st_size,st.st_mtime_ns,st.st_ctime_ns

@lru_cache(maxsize=3)
def _portable_sheet(key,sheet):
    from portable import read_sheet
    return read_sheet(key[0],sheet,MAX_CELLS)

def _portable(path):
    return Path(path).suffix.lower() in {'.xlsx','.xlsm','.xltx','.xltm','.xlsb'}

def discover(path):
    path=Path(path);kind=reader_info(path)['format']
    if kind=='csv':
        v=csv_rows(path);h=detect(v);return [{'name':'CSV','rows':len(v),'columns':len(v[0]) if v else 0,'header':h,'hidden':False,'empty':not any(not blank(x) for row in v for x in row)}]
    if kind in ('ooxml','xlsb'):
        from portable import list_sheets, sample_sheet
        out=[]
        for meta in list_sheets(path):
            try:
                v,nr,nc=sample_sheet(path,meta['name']);h=detect(v)
                out.append(dict(meta,rows=nr,columns=nc,header=h,empty=not any(not blank(x) for row in v for x in row),extent_hint=True))
            except Exception as e:out.append(dict(meta,error=str(e),header=1))
        return out
    with excel(path) as (_,wb):
        out=[]
        for ws in wb.Worksheets:
            try:
                nr,nc=get_extent(ws);n=min(nr,25);v=matrix(ws.Range(ws.Cells(1,1),ws.Cells(n,nc)).Value2,n,nc);out.append(dict(name=ws.Name,rows=nr,columns=nc,header=detect(v),hidden=ws.Visible!=-1,empty=not any(not blank(x) for row in v for x in row)))
            except Exception as e:out.append(dict(name=ws.Name,error=str(e),header=1,hidden=ws.Visible!=-1))
        return out

def load(path,sheet,hr):
    path=Path(path);kind=reader_info(path)['format'];hr=int(hr)
    if kind=='csv':
        if sheet!='CSV':raise ValueError('CSV has only the CSV sheet')
        v=csv_rows(path);f=v;epoch=False
    elif kind in ('ooxml','xlsb'):
        raw=_portable_sheet(_cache_key(path),sheet)
        if hr<1 or hr>raw['last_row']:raise ValueError('Invalid header row; choose a non-empty worksheet or correct the header row')
        if not raw['records']:raise ValueError('Worksheet is empty; choose a worksheet containing headers')
        hv=raw['records'].get(hr,({},[],[]))[0];width=raw['width']
        if not any(not blank(v) for v in hv.values()):raise ValueError(f'Header row {hr} is blank; choose the correct header row')
        hs=headers([[hv.get(c) for c in range(1,width+1)]],1)
        rows=[dict(row=r,values=[clean(cells.get(c)) for c in range(1,width+1)],formulas=fs,errors=es) for r,(cells,fs,es) in raw['records'].items() if r>hr]
        return dict(headers=hs,rows=rows,epoch1904=raw['epoch1904'],last_row=raw['last_row'],cached_values=True)
    else:
        with excel(path) as (_,wb):
            ws=wb.Worksheets(sheet);nr,nc=get_extent(ws);rg=ws.Range(ws.Cells(1,1),ws.Cells(nr,nc));v=matrix(rg.Value2,nr,nc);f=matrix(rg.Formula,nr,nc);epoch=bool(wb.Date1904)
    hs=headers(v,hr);rows=[]
    for i in range(hr,len(v)):
        if all(blank(x) for x in v[i]) and not any(formula(x) for x in f[i]):continue
        rows.append(dict(row=i+1,values=[clean(x) for x in v[i]],formulas=[j for j,x in enumerate(f[i],1) if formula(x)],errors=[j for j,x in enumerate(v[i],1) if error(x)]))
    return {'headers':hs,'rows':rows,'epoch1904':epoch,'last_row':len(v)}

def csv_literal(v):
    if v is None:return ""
    if isinstance(v,str) and v.lstrip().startswith(("=","+","-","@")):
        try:float(v)
        except ValueError:raise ValueError("Formula-like text cannot be written into a CSV destination; use an Excel workbook or a safe export")
    return str(v)

def safe_csv(v):
    # Avoid spreadsheet formula injection including leading whitespace.
    return "'"+v if isinstance(v,str) and (v.lstrip().startswith(('=','+','-','@')) or v.startswith(('\t','\r','\n'))) else v

def csv_export(path,heads,rows):
    with open(path,'w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow([safe_csv(x) for x in heads]);w.writerows([[safe_csv(x) for x in row] for row in rows])

def excel_table(ws,heads,rows):
    data=[heads]+rows
    if not heads or len(heads)>16384 or len(data)>1048576:raise ValueError('Output exceeds Excel limits')
    for start in range(0,len(data),1000):
        batch=tuple(tuple(literal(v) for v in r) for r in data[start:start+1000]);ws.Range(ws.Cells(start+1,1),ws.Cells(start+len(batch),len(heads))).Value2=batch
    h=ws.Range(ws.Cells(1,1),ws.Cells(1,len(heads)));h.Font.Bold=True;h.Interior.Color=0xEEE6D8
    ws.UsedRange.Columns.AutoFit()
    for i in range(1,len(heads)+1):
        if ws.Columns(i).ColumnWidth>55:ws.Columns(i).ColumnWidth=55

def apply_group(path,items):
    """Apply approved changes and new sheets to one existing workbook, save once, reopen verify."""
    path=Path(path); checks=[]; new_sheets=[]
    if path.suffix.lower()=='.csv':
        data=csv_rows(path)
        for item in items:
            if item.get('new_sheet'):raise ValueError('CSV cannot contain new worksheets')
            for c in item['changes']:
                r,k=c['row']-1,c['col']-1
                if formula(data[r][k]) or not equal(data[r][k],c['old']):raise ValueError('Destination changed or formula protected')
                data[r][k]=csv_literal(c['new']);checks.append(('CSV',c['row'],c['col'],data[r][k]))
            for a in item['appends']:
                row=['']*len(data[0]);
                for k,v in a['values'].items():row[int(k)-1]=csv_literal(v)
                data.append(row);checks.extend(('CSV',len(data),int(k),row[int(k)-1]) for k in a['values'])
        tmp=path.with_name(path.name+'.studio.tmp')
        try:
            with open(tmp,'w',encoding='utf-8-sig',newline='') as f:csv.writer(f).writerows(data)
            os.replace(tmp,path)
        finally:tmp.unlink(missing_ok=True)
        reread=csv_rows(path)
        if any(not equal(reread[r-1][c-1],v) for _,r,c,v in checks):raise RuntimeError('CSV save verification failed')
        return checks
    if sys.platform!='win32' and path.suffix.lower() in ('.xlsx','.xlsm'):
        import xlsx_patch
        return xlsx_patch.apply_group(path,items)
    with excel(path,True) as (app,wb):
        for item in items:
            ws=wb.Worksheets(item['sheet'])
            for c in item['changes']:
                cell=ws.Cells(c['row'],c['col'])
                if cell.HasFormula or not equal(clean(cell.Value2),c['old']):raise ValueError(f'Stale or formula-protected cell {cell.Address}')
                if c['new'] is None:cell.ClearContents()
                else:cell.Value2=literal(c['new'])
                checks.append((ws.Name,c['row'],c['col'],c['new']))
            for a in item['appends']:
                nr,nc=get_extent(ws);tr=a['template_row'];row=nr+1
                if row>1048576:raise ValueError('Excel row limit reached')
                source=ws.Range(ws.Cells(tr,1),ws.Cells(tr,nc));target=ws.Range(ws.Cells(row,1),ws.Cells(row,nc));source.Copy(Destination=target)
                for c in range(1,nc+1):
                    cell=ws.Cells(row,c)
                    if not cell.HasFormula:cell.ClearContents()
                for c,v in a['values'].items():
                    c=int(c);cell=ws.Cells(row,c)
                    if cell.HasFormula:raise ValueError('Append would overwrite formula')
                    cell.Value2=literal(v);checks.append((ws.Name,row,c,v))
            if item.get('new_sheet'):
                n=item['new_sheet']; names={str(x.Name).casefold() for x in wb.Sheets}
                if n.casefold() in names:raise ValueError(f'Worksheet already exists: {n}')
                sh=wb.Worksheets.Add(After=wb.Worksheets(wb.Worksheets.Count));sh.Name=n;excel_table(sh,item['heads'],item['rows']);new_sheets.append(n)
        app.Calculate();wb.Save()
    with excel(path) as (_,wb):
        for sh,r,c,v in checks:
            actual=clean(wb.Worksheets(sh).Cells(r,c).Value2)
            if not equal(actual,v):raise RuntimeError(f'Save verification failed: {sh}!{colname(c)}{r}: {actual!r} != {v!r}')
        for sh in new_sheets:wb.Worksheets(sh)
    return checks

def xlsx_export(path,heads,rows,sheet='Results'):
    """Write a plain result table as XLSX with the standard library only; values are text or numbers, never formulas."""
    import re
    from zipfile import ZipFile,ZIP_DEFLATED
    from xml.sax.saxutils import escape
    path=Path(path);data=[heads]+list(rows)
    if not heads or len(heads)>16384 or len(data)>1048576:raise ValueError('Output exceeds Excel limits')
    if not isinstance(sheet,str) or not sheet.strip() or len(sheet)>31 or re.search(r'[\[\]:*?/\\]',sheet):raise ValueError('Invalid worksheet name')
    bad=re.compile('[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x84\x86-\x9f\ufffe\uffff]')
    def txt(v):return escape(bad.sub('',str(v)))
    def cref(c):
        s=''
        while c:c,r=divmod(c-1,26);s=chr(65+r)+s
        return s
    xml=['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>','<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>']
    for r,row in enumerate(data,1):
        cells=[]
        for c,v in enumerate(row[:len(heads)],1):
            if v is None or v=='':continue
            ref=f'{cref(c)}{r}'
            if isinstance(v,bool):cells.append(f'<c r="{ref}" t="b"><v>{1 if v else 0}</v></c>')
            elif isinstance(v,(int,float)) and math.isfinite(v):cells.append(f'<c r="{ref}"><v>{v}</v></c>')
            else:cells.append(f'<c r="{ref}" t="inlineStr"><is><t xml:space="preserve">{txt(v)}</t></is></c>')
        if cells:xml.append(f'<row r="{r}">'+''.join(cells)+'</row>')
    xml.append('</sheetData></worksheet>')
    main='http://schemas.openxmlformats.org/spreadsheetml/2006/main';rels='http://schemas.openxmlformats.org/package/2006/relationships';od='http://schemas.openxmlformats.org/officeDocument/2006/relationships'
    parts={
        '[Content_Types].xml':f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>',
        '_rels/.rels':f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="{rels}"><Relationship Id="rId1" Type="{od}/officeDocument" Target="xl/workbook.xml"/></Relationships>',
        'xl/workbook.xml':f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="{main}" xmlns:r="{od}"><sheets><sheet name="{escape(sheet)}" sheetId="1" r:id="rId1"/></sheets></workbook>',
        'xl/_rels/workbook.xml.rels':f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="{rels}"><Relationship Id="rId1" Type="{od}/worksheet" Target="worksheets/sheet1.xml"/></Relationships>',
        'xl/worksheets/sheet1.xml':''.join(xml)}
    with ZipFile(path,'w',ZIP_DEFLATED) as z:
        for n,body in parts.items():z.writestr(n,body)

def export_table(path,heads,rows,title='Processed results'):
    path=Path(path);ext=path.suffix.lower()
    if ext=='.csv':csv_export(path,heads,rows)
    elif ext=='.json':path.write_text(json.dumps({'title':title,'columns':heads,'rows':rows},ensure_ascii=False,indent=2,default=str),encoding='utf-8')
    elif ext=='.xlsx':xlsx_export(path,heads,rows)
    elif ext=='.pdf':
        from reportlab.platypus import SimpleDocTemplate,LongTable,TableStyle,Paragraph,Spacer
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import landscape,A4
        from reportlab.lib.styles import getSampleStyleSheet,ParagraphStyle
        from xml.sax.saxutils import escape
        styles=getSampleStyleSheet();style=ParagraphStyle('cell',fontSize=7,leading=9,wordWrap='CJK')
        doc=SimpleDocTemplate(str(path),pagesize=landscape(A4),leftMargin=28,rightMargin=28,topMargin=28,bottomMargin=28)
        story=[Paragraph(escape(title),styles['Title']),Paragraph(f'{len(rows):,} matched / appended records',styles['Normal']),Spacer(1,12)]
        # Wide tables are split into horizontal bands so text remains legible.
        for start in range(0,len(heads),8):
            end=min(start+8,len(heads));cells=[[Paragraph(escape(str(x if x is not None else '')),style) for x in r[start:end]] for r in [heads]+rows]
            t=LongTable(cells,colWidths=[doc.width/(end-start)]*(end-start),repeatRows=1);t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#DCE8F1')),('VALIGN',(0,0),(-1,-1),'TOP'),('GRID',(0,0),(-1,-1),.25,colors.HexColor('#CCD5DD')),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#F3F6F9')])]))
            story.extend([t,Spacer(1,14)])
        doc.build(story)
    else:raise ValueError('Unsupported export format')

def full_pdf(source,sheet,changes,appends,output):
    if Path(source).suffix.lower() not in EXCEL:raise ValueError('Full sheet PDF requires Excel workbook')
    with tempfile.TemporaryDirectory() as td:
        copy=Path(td)/Path(source).name;shutil.copy2(source,copy)
        if changes or appends:apply_group(copy,[dict(sheet=sheet,changes=changes,appends=appends)])
        with excel(copy) as (_,wb):wb.Worksheets(sheet).ExportAsFixedFormat(0,str(Path(output).resolve()))
