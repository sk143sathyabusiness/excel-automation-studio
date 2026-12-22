import tempfile, unittest, zipfile
from pathlib import Path
from unittest.mock import patch
import workbooks as W

class UploadValidation(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
    def tearDown(self):self.tmp.cleanup()
    def file(self,name,data):
        p=self.root/name;p.write_bytes(data);return p
    def package(self,name,member):
        p=self.root/name
        with zipfile.ZipFile(p,'w') as z:z.writestr(member,b'')
        return p
    def test_empty(self):
        with self.assertRaisesRegex(ValueError,'empty'):W.validate_format(self.file('a.xlsx',b''))
    def test_truncated(self):
        with self.assertRaisesRegex(ValueError,'damaged'):W.validate_format(self.file('a.xlsb',b'PK\x03\x04bad'))
    def test_html_masquerading_as_xls(self):
        with patch.object(W,'excel',side_effect=AssertionError('must not call COM')):
            with self.assertRaisesRegex(ValueError,'HTML/XML'):W.discover(self.file('report.xls',b'<html><table>'))
    def test_wrong_extension(self):
        with self.assertRaisesRegex(ValueError,'extension'):W.validate_format(self.package('a.xls','xl/workbook.xml'))
    def test_ordinary_zip(self):
        with self.assertRaisesRegex(ValueError,'not an Excel'):W.validate_format(self.package('a.xlsx','test.txt'))
    def test_encrypted_container(self):
        with self.assertRaisesRegex(ValueError,'encrypted'):W.validate_format(self.file('a.xlsx',W.OLE_MAGIC+b'fake'))
    def test_legacy_detection(self):self.assertEqual(W.validate_format(self.file('a.xls',W.OLE_MAGIC+b'fake')),'legacy')
    def test_part_suffix(self):self.assertEqual(W.validate_format(self.package('a.xlsb.part','xl/workbook.bin'),'.xlsb'),'xlsb')
    def test_csv_pk_prefix(self):self.assertEqual(W.validate_format(self.file('a.csv',b'PK,Qty\n1,2\n')),'csv')
    def test_error_contains_context(self):
        e=W.open_failure('C:/Input/report.xls',False,Exception('Open method of Workbooks class failed'))
        self.assertIn('report.xls',str(e));self.assertIn('read',str(e));self.assertIn('Open method',str(e))
