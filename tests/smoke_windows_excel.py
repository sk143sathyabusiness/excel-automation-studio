"""Optional Windows-only native COM smoke test. Creates temporary synthetic XLSB/XLSX files."""
import sys,tempfile
from pathlib import Path
from datetime import date
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
import workbooks as W,engine as E
if sys.platform!='win32':raise SystemExit('Windows desktop Excel is required')
with tempfile.TemporaryDirectory() as t:
    d=Path(t);source=d/'Source.xlsb';dest=d/'Destination.xlsx'
    for file,fmt,rows in [(source,50,[['Order','Quantity','Date'],['A',20,46364],['B',40,46364]]),(dest,51,[['Order','Quantity','Status'],['A',10,'RUNNING'],['B',0,'RUNNING']])]:
        with W.excel() as (_,wb):
            ws=wb.Worksheets(1);ws.Name='Data';W.excel_table(ws,rows[0],rows[1:]);
            if file==dest:ws.Cells(3,2).Formula='=1+2'
            wb.SaveAs(str(file),FileFormat=fmt)
    s=W.load(source,'Data',1);r=W.load(dest,'Data',1)
    assert W.discover(source)[0]['name']=='Data';assert 2 in r['rows'][1]['formulas']
    cfg={'matches':[{'source':1,'destination':1}],'source_filter':{'col':3,'op':'previous_workday'},'destination_filter':{'side':'destination','col':3,'op':'eq','value':'RUNNING'},'operations':[{'source':2,'destination':2,'op':'max','blank':'keep'}]}
    p=E.plan(s,r,cfg,date(2026,12,9));assert len(p['changes'])==1,p
    W.apply_group(dest,[{'sheet':'Data','changes':p['changes'],'appends':[],'new_sheet':'Result','heads':['Order','Quantity'],'rows':[['A',20]]}])
    with W.excel(dest) as (_,wb):assert wb.Worksheets('Data').Cells(2,2).Value2==20;assert wb.Worksheets('Data').Cells(3,2).HasFormula;assert wb.Worksheets('Result').Cells(2,2).Value2==20
    W.export_table(d/'Export.xlsx',['Order','Quantity'],[['A',20]]);W.full_pdf(dest,'Data',[],[],d/'Sheet.pdf')
    assert (d/'Export.xlsx').exists() and (d/'Sheet.pdf').exists()
    print('PASS: native XLSB input, XLSX direct save, formula protection, new worksheet, XLSX and full-sheet PDF export')
