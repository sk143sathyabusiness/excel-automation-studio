"""Read-only standalone diagnosis. No Excel COM, no writes to workbook."""
import sys, json, time, traceback
from pathlib import Path
import workbooks as W

def main():
    W.ALLOW_LEGACY_COM_READ=False
    if len(sys.argv)>1:p=Path(sys.argv[1].strip('"')).expanduser().resolve()
    else:p=Path(input('Paste the full workbook path (or drag the file here), then Enter: ').strip().strip('"')).expanduser().resolve()
    report={'version':'2.8.0','path':str(p),'mode':'read-only, no COM','stages':[]}
    code=0
    try:
        start=time.perf_counter();info=W.reader_info(p);report.update(info);print(info['reader'],flush=True)
        sheets=W.discover(p);report['stages'].append({'stage':'discover','seconds':round(time.perf_counter()-start,2),'sheets':sheets})
        for i,s in enumerate(sheets,1):print(f'{i}. {s["name"]} (suggested header {s.get("header")})'+(' - '+s['error'] if s.get('error') else ''))
        usable=[s for s in sheets if not s.get('empty') and not s.get('error')]
        if not usable:raise ValueError('No worksheet with readable non-empty header sample; inspect the sheet errors in the report.')
        best=max(usable,key=lambda x:(not x.get('hidden'),x.get('columns',0)))
        if len(sys.argv)>2:
            best=next(s for s in sheets if s['name']==sys.argv[2])
        hr=int(sys.argv[3]) if len(sys.argv)>3 else int(best['header'])
        print(f'Loading {best["name"]!r}, header row {hr}...',flush=True);start=time.perf_counter();t=W.load(p,best['name'],hr)
        report['stages'].append({'stage':'fields','sheet':best['name'],'header_row':hr,'seconds':round(time.perf_counter()-start,2),'columns':len(t['headers']),'rows':len(t['rows'])})
        print(f'SUCCESS: {len(t["headers"])} fields, {len(t["rows"])} rows. No Excel COM used. Workbook unchanged.');report['status']='passed'
    except Exception as e:
        code=1;report.update(status='failed',error=str(e),traceback=traceback.format_exc());print(f'FAILED: {e}')
    root=Path(__file__).resolve().parent.parent/'Workspace';root.mkdir(exist_ok=True);out=root/'Workbook-Diagnosis.json';out.write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8');print('Diagnostic report:',out);return code
if __name__=='__main__':raise SystemExit(main())
