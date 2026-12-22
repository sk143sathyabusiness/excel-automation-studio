import tempfile, unittest, zipfile, json
from pathlib import Path
from unittest.mock import patch
import workbooks as W

class NoCOMDiscovery(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
    def tearDown(self):self.tmp.cleanup()
    def sample(self):
        p=self.root/'349ceade-WIP A5 TOWEL...._copy only the cutting sweing and packing from here to overall sheet.xlsx'
        ns='http://schemas.openxmlformats.org/spreadsheetml/2006/main';rel='http://schemas.openxmlformats.org/officeDocument/2006/relationships'
        with zipfile.ZipFile(p,'w') as z:
            z.writestr('xl/workbook.xml',f'<workbook xmlns="{ns}" xmlns:r="{rel}"><sheets><sheet name="Production" sheetId="1" r:id="rId1"/><sheet name="Hidden" sheetId="2" state="hidden" r:id="rId2"/></sheets></workbook>')
            z.writestr('xl/_rels/workbook.xml.rels','<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Target="worksheets/sheet2.xml"/></Relationships>')
            body=f'<worksheet xmlns="{ns}"><dimension ref="A1:XFD1048576"/><sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>Order</t></is></c><c r="B1" t="inlineStr"><is><t>Qty</t></is></c></row><row r="2"><c r="A2" t="inlineStr"><is><t>O1</t></is></c><c r="B2"><v>500</v></c></row></sheetData></worksheet>'
            z.writestr('xl/worksheets/sheet1.xml',body);z.writestr('xl/worksheets/sheet2.xml',body)
        return p
    def test_long_wip_name_with_com_broken(self):
        p=self.sample();before=p.read_bytes()
        with patch.object(W,'excel',side_effect=AssertionError('COM unavailable')) as com:
            self.assertEqual(W.reader_info(p)['format'],'ooxml')
            sheets=W.discover(p);self.assertEqual([s['name'] for s in sheets],['Production','Hidden']);self.assertTrue(sheets[1]['hidden'])
            table=W.load(p,'Production',1);self.assertEqual([h['name'] for h in table['headers']],['Order','Qty']);self.assertEqual(table['rows'][0]['values'],['O1',500]);com.assert_not_called()
        self.assertEqual(p.read_bytes(),before)
    def test_legacy_default_no_com(self):
        p=self.root/'old.xls';p.write_bytes(W.OLE_MAGIC+b'fake')
        with patch.object(W,'ALLOW_LEGACY_COM_READ',False),patch.object(W,'excel',side_effect=AssertionError('COM unavailable')) as com:
            for fn,args in [(W.discover,(p,)),(W.load,(p,'Sheet1',1))]:
                with self.assertRaisesRegex(ValueError,'Automatic COM discovery is disabled'):fn(*args)
            com.assert_not_called()
    def test_no_fallback_from_broken_modern(self):
        p=self.root/'broken.xlsx'
        with zipfile.ZipFile(p,'w') as z:z.writestr('xl/workbook.xml','bad XML')
        with patch.object(W,'excel',side_effect=AssertionError('COM unavailable')) as com:
            with self.assertRaises(Exception):W.discover(p)
            with self.assertRaises(Exception):W.load(p,'Sheet1',1)
            com.assert_not_called()
    def test_legacy_opt_in_identified(self):
        p=self.root/'old.xls';p.write_bytes(W.OLE_MAGIC+b'fake')
        with patch.object(W,'ALLOW_LEGACY_COM_READ',True):self.assertIn('explicit opt-in',W.reader_info(p)['reader'])
