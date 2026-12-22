"""Read saved workbook values without Excel or expanding phantom UsedRange.
XLSB uses pinned pyxlsb 1.0.10's sparse BIFF record iterator; never writes files.
OOXML reads worksheet XML and shared strings directly, retaining physical row/column addresses.
"""
from pathlib import Path
from zipfile import ZipFile
from xml.etree import ElementTree as ET
import posixpath, re, math, struct
from collections import OrderedDict
from functools import lru_cache

NS='{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
REL='{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'

def _index(a):
    n=0
    for c in a:n=n*26+ord(c)-64
    return n

def _xlsx_meta(z):
    wb=ET.fromstring(z.read('xl/workbook.xml'))
    rels={x.get('Id'):x.get('Target') for x in ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))}
    sheets=[]
    for x in wb.findall(NS+'sheets/'+NS+'sheet'):
        target=rels[x.get(REL+'id')];target=target.lstrip('/') if target.startswith('/') else posixpath.normpath(posixpath.join('xl',target))
        # Chart sheets are not tabular worksheets.
        if '/worksheets/' not in target:continue
        sheets.append(dict(name=x.get('name'),hidden=x.get('state','visible')!='visible',target=target))
    pr=wb.find(NS+'workbookPr');epoch=pr is not None and pr.get('date1904','0') in ('1','true','True')
    return sheets,epoch

def _records(data):
    # XLSB record ID uses up to four 8-bit groups, length uses 7-bit groups.
    # Only the small workbook metadata stream is read here.
    i=0
    while i<len(data):
        kind=0
        for shift in range(0,32,8):
            b=data[i];i+=1;kind|=b<<shift
            if b<128:break
        n=0
        for shift in range(0,28,7):
            b=data[i];i+=1;n|=(b&127)<<shift
            if b<128:break
        if i+n>len(data):raise ValueError('Truncated XLSB metadata')
        yield kind,data[i:i+n];i+=n

def _xlsb_meta(path):
    import pyxlsb
    from pyxlsb import biff12 as B
    with pyxlsb.open_workbook(str(path)) as w: names=w.sheets
    with ZipFile(path) as z:
        raw=z.read('xl/workbook.bin');states=[];epoch=False
        for kind,payload in _records(raw):
            if kind==B.WORKBOOKPR and len(payload)>=4:epoch=bool(struct.unpack_from('<I',payload)[0]&1)
            if kind==B.SHEET and len(payload)>=4:states.append(struct.unpack_from('<I',payload)[0]!=0)
    return [dict(name=n,hidden=states[i] if i<len(states) else False) for i,n in enumerate(names)],epoch

def list_sheets(path):
    if Path(path).suffix.lower()=='.xlsb':return _xlsb_meta(path)[0]
    with ZipFile(path) as z:return [dict(name=x['name'],hidden=x['hidden']) for x in _xlsx_meta(z)[0]]

def _xlsb_rows(path,sheet,limit=None):
    import pyxlsb
    from pyxlsb import biff12 as B
    if pyxlsb.__version__!='1.0.10':raise RuntimeError('Install the pinned pyxlsb==1.0.10 dependency')
    with pyxlsb.open_workbook(str(path)) as wb,wb.get_sheet(sheet) as ws:
        ws._reader.seek(ws._data_offset);row=0;cells={};fs=[];es=[]
        for typ,x in ws._reader:
            if typ==B.ROW:
                if row and (cells or fs or es):yield row,cells,fs,es
                row=x.r+1
                if limit is not None and row>limit:return
                cells={};fs=[];es=[]
            elif B.BLANK<typ<=B.FORMULA_BOOLERR:
                c=x.c+1;v=x.v
                if typ==B.STRING:v=ws._stringtable[v]
                if B.FORMULA_STRING<=typ<=B.FORMULA_BOOLERR:fs.append(c)
                if typ in (B.BOOLERR,B.FORMULA_BOOLERR):es.append(c)
                if v is not None and v!='':cells[c]=v
            elif typ==B.SHEETDATA_END:break
        if row and (cells or fs or es):yield row,cells,fs,es

def _xlsx_rows(path,sheet,limit=None):
    with ZipFile(path) as z:
        sheets,_=_xlsx_meta(z);meta=next((x for x in sheets if x['name']==sheet),None)
        if not meta:raise ValueError(f'Worksheet not found: {sheet!r}')
        strings=[]
        if 'xl/sharedStrings.xml' in z.namelist():
            with z.open('xl/sharedStrings.xml') as f:
                for _,x in ET.iterparse(f,events=('end',)):
                    if x.tag==NS+'si':strings.append(''.join(t.text or '' for t in x.iter(NS+'t')));x.clear()
        with z.open(meta['target']) as f:
            for _,x in ET.iterparse(f,events=('end',)):
                if x.tag!=NS+'row':continue
                row=int(x.get('r','0'));cells={};fs=[];es=[]
                if limit is not None and row>limit:return
                for cell in x.findall(NS+'c'):
                    addr=cell.get('r','');m=re.match(r'([A-Z]+)',addr)
                    if not m:continue
                    c=_index(m[1]);kind=cell.get('t','n');v=cell.findtext(NS+'v');formula=cell.find(NS+'f')
                    if formula is not None:fs.append(c)
                    if kind=='inlineStr':v=''.join(t.text or '' for t in cell.iter(NS+'t'))
                    elif kind=='s' and v is not None:v=strings[int(v)]
                    elif kind=='b' and v is not None:v=v=='1'
                    elif kind=='e':es.append(c)
                    elif kind=='n' and v is not None:
                        try:v=float(v);v=int(v) if v.is_integer() else v
                        except (ValueError,OverflowError):es.append(c)
                    if formula is not None and v is None:es.append(c)
                    if v is not None and v!='':cells[c]=v
                if row and (cells or fs or es):yield row,cells,fs,es
                x.clear()

def sample_sheet(path,sheet):
    iterator=_xlsb_rows if Path(path).suffix.lower()=='.xlsb' else _xlsx_rows
    records=list(iterator(path,sheet,25));width=max((max([*cells,*fs,*es],default=1) for _,cells,fs,es in records),default=1)
    nr=max((r for r,*_ in records),default=1);data=[[None]*width for _ in range(nr)]
    for r,cells,_,_ in records:
        for c,v in cells.items():data[r-1][c-1]=v
    return data,nr,width

def read_sheet(path,sheet,max_cells=5_000_000):
    binary=Path(path).suffix.lower()=='.xlsb'
    if binary:_,epoch=_xlsb_meta(path)
    else:
        with ZipFile(path) as z:_,epoch=_xlsx_meta(z)
    rows={};last=0;width=0
    for r,cells,fs,es in (_xlsb_rows if binary else _xlsx_rows)(path,sheet):
        rows[r]=(cells,fs,es);last=max(last,r);width=max(width,max([*cells,*fs,*es],default=0))
        # Actual content, not the advertised rectangular dimension. Sparse physical row numbers are retained.
        if len(rows)*max(width,1)>max_cells:raise ValueError(f'{sheet}: populated data exceeds {max_cells:,} cells; split the worksheet or remove stray values')
    return dict(records=rows,last_row=last,width=width,epoch1904=epoch)
