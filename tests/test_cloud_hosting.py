"""Cloud hosting checks: hosted CORS/access key, health check, XLSX save without Excel."""
import json, shutil, tempfile, threading, types, unittest, urllib.error, urllib.parse, urllib.request, uuid
from pathlib import Path
from zipfile import ZipFile
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
import workbooks as W, xlsx_patch as X, studio as S

MAIN='http://schemas.openxmlformats.org/spreadsheetml/2006/main'

def formula_book(path):
    with ZipFile(path,'w') as z:
        z.writestr('[Content_Types].xml','<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>')
        z.writestr('_rels/.rels','<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        z.writestr('xl/workbook.xml',f'<?xml version="1.0"?><workbook xmlns="{MAIN}" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="S" sheetId="1" r:id="rId1"/></sheets></workbook>')
        z.writestr('xl/_rels/workbook.xml.rels','<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>')
        z.writestr('xl/worksheets/sheet1.xml',f'<?xml version="1.0"?><worksheet xmlns="{MAIN}"><sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>ID</t></is></c><c r="B1" t="inlineStr"><is><t>Qty</t></is></c></row><row r="2"><c r="A2" t="inlineStr"><is><t>a</t></is></c><c r="B2"><v>2</v></c></row><row r="3"><c r="A3" t="inlineStr"><is><t>b</t></is></c><c r="B3"><f>B2*2</f><v>4</v></c></row></sheetData></worksheet>')

class XlsxSave(unittest.TestCase):
    def setUp(self):
        self.tmp=Path(tempfile.mkdtemp());self.p=self.tmp/'book.xlsx'
        W.xlsx_export(self.p,['ID','Qty','Note'],[['a',1,'x'],['b',2,'y']])
    def tearDown(self):shutil.rmtree(self.tmp,ignore_errors=True)
    def test_changes_append_and_new_sheet(self):
        old=W.sys;W.sys=types.SimpleNamespace(platform='linux')
        try:
            checks=W.apply_group(self.p,[{'sheet':'Results','changes':[{'row':2,'col':2,'new':15},{'row':3,'col':3,'new':'hello & <world>'}],'appends':[{'template_row':3,'values':{1:'c',2:7}}],'new_sheet':'Extra','heads':['H1','H2'],'rows':[[1,2.5],[True,None]]}])
        finally:W.sys=old
        self.assertIn(('Results',2,2,15),checks);self.assertIn(('Results',4,1,'c'),checks)
        t=W.load(self.p,'Results',1);self.assertEqual([(r['row'],r['values']) for r in t['rows']],[(2,['a',15,'x']),(3,['b',2,'hello & <world>']),(4,['c',7,None])])
        self.assertIn('Extra',[s['name'] for s in W.discover(self.p)])
        e=W.load(self.p,'Extra',1);self.assertEqual([(r['row'],r['values']) for r in e['rows']],[(2,[1,2.5]),(3,[True,None])])
    def test_formula_protected(self):
        q=self.tmp/'f.xlsx';formula_book(q);before=q.read_bytes()
        with self.assertRaises(ValueError):X.apply_group(q,[{'sheet':'S','changes':[{'row':3,'col':2,'new':9}],'appends':[]}])
        self.assertEqual(q.read_bytes(),before)
        with self.assertRaises(ValueError):X.apply_group(q,[{'sheet':'S','changes':[],'appends':[{'template_row':3,'values':{1:'c'}}]}])
        self.assertEqual(q.read_bytes(),before)
        ok=X.apply_group(q,[{'sheet':'S','changes':[{'row':2,'col':2,'new':20}],'appends':[]}])
        self.assertEqual(ok,[('S',2,2,20)])
        self.assertEqual(W.load(q,'S',1)['rows'][0]['values'],[ 'a',20])

class HostedApi(unittest.TestCase):
    def setUp(self):
        self.tmp=Path(tempfile.mkdtemp());self.saved=(S.HOSTED,S.ALLOWED_ORIGINS,S.ACCESS_KEY,S.ROOTS,S.DATA)
        S.HOSTED=True;S.ALLOWED_ORIGINS=['https://demo.pages.dev'];S.ACCESS_KEY='secret-key';S.ROOTS=[self.tmp];S.DATA=self.tmp
        for n in ('Reports','Backups','Uploads','Workflows'):(self.tmp/n).mkdir()
        self.data=self.tmp
        self.server=S.ThreadingHTTPServer(('127.0.0.1',0),S.Handler);self.base=f'http://127.0.0.1:{self.server.server_address[1]}'
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
    def tearDown(self):
        self.server.shutdown();self.server.server_close();S.HOSTED,S.ALLOWED_ORIGINS,S.ACCESS_KEY,S.ROOTS,S.DATA=self.saved;shutil.rmtree(self.tmp,ignore_errors=True)
    def request(self,path,headers=None,method='GET'):
        req=urllib.request.Request(self.base+path,headers=headers or {},method=method)
        try:
            with urllib.request.urlopen(req,timeout=10) as r:return r.status,dict(r.headers),r.read()
        except urllib.error.HTTPError as e:return e.code,dict(e.headers),e.read()
    def test_healthz_is_open(self):
        code,h,body=self.request('/healthz');self.assertEqual(code,200);self.assertEqual(json.loads(body)['status'],'ok')
    def test_cors_and_access_key(self):
        origin={'Origin':'https://demo.pages.dev'}
        code,h,body=self.request('/api/bootstrap',origin);self.assertEqual(code,401);self.assertTrue(json.loads(body)['access_required']);self.assertEqual(h.get('Access-Control-Allow-Origin'),'https://demo.pages.dev');self.assertEqual(h.get('X-Studio-Version'),S.VERSION)
        code,h,body=self.request('/api/bootstrap',{'Origin':'https://demo.pages.dev','X-Studio-Key':'wrong'});self.assertEqual(code,401)
        code,h,body=self.request('/api/bootstrap',{'Origin':'https://evil.example','X-Studio-Key':'secret-key'});self.assertEqual(code,401);self.assertNotIn('Access-Control-Allow-Origin',h)
        code,h,body=self.request('/api/bootstrap',{**origin,'X-Studio-Key':'secret-key'});self.assertEqual(code,200);b=json.loads(body);self.assertTrue(b['cloud']);self.assertEqual(b['mode'],'cloud');self.assertEqual(b['token'],S.TOKEN);self.assertEqual(h.get('Access-Control-Allow-Origin'),'https://demo.pages.dev')
    def test_preflight_and_download_key(self):
        code,h,body=self.request('/api/preview-export',{'Origin':'https://demo.pages.dev','Access-Control-Request-Method':'POST','Access-Control-Request-Headers':'X-Studio-Key, Content-Type'},method='OPTIONS')
        self.assertEqual(code,204);self.assertEqual(h.get('Access-Control-Allow-Origin'),'https://demo.pages.dev');self.assertIn('X-Studio-Key',h.get('Access-Control-Allow-Headers',''))
        f=self.tmp/'sample.csv';f.write_text('ID,Qty\na,1\n',encoding='utf-8')
        q=urllib.parse.urlencode({'path':str(f)})
        code,h,body=self.request('/api/workbook?'+q);self.assertEqual(code,401)
        code,h,body=self.request('/api/workbook?'+q+'&key=secret-key');self.assertEqual(code,200);self.assertIn('attachment',h.get('Content-Disposition',''));self.assertIn(b'ID,Qty',body)
    def test_upload_with_token_and_key(self):
        src=self.tmp/'src.csv';src.write_text('ID,Qty\na,1\n',encoding='utf-8')
        req=urllib.request.Request(self.base+'/api/upload?name=up.csv',data=src.read_bytes(),method='POST',headers={'Origin':'https://demo.pages.dev','X-Studio-Key':'secret-key','X-Studio-Token':S.TOKEN,'X-Studio-Client':S.VERSION})
        with urllib.request.urlopen(req,timeout=10) as r:b=json.load(r);self.assertEqual(r.status,200)
        self.assertTrue(Path(b['path']).is_file());self.assertTrue(str(b['path']).startswith(str(self.tmp)))
        bad=urllib.request.Request(self.base+'/api/upload?name=up.csv',data=b'x',method='POST',headers={'X-Studio-Key':'secret-key','X-Studio-Token':'wrong'})
        with self.assertRaises(urllib.error.HTTPError) as cm:urllib.request.urlopen(bad,timeout=10)
        self.assertEqual(cm.exception.code,400)

if __name__=='__main__':unittest.main(verbosity=2)
