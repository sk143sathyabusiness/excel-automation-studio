import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import setup_preflight as P

class InstallationChecks(unittest.TestCase):
    def test_short_windows_path(self):
        self.assertIsNone(P.path_problem(r'C:\EAS','win32'))
    def test_long_windows_path(self):
        self.assertIn('120-character',P.path_problem('C:\\'+('folder\\'*27),'win32'))
    def test_boundary(self):
        self.assertIsNone(P.path_problem('x'*120,'win32'))
        self.assertIsNotNone(P.path_problem('x'*121,'win32'))
    def test_linux_not_blocked(self):
        self.assertIsNone(P.path_problem('x'*200,'linux'))
    def test_imports_windows(self):
        seen=[]
        self.assertIsNone(P.dependency_problem(seen.append,'win32'))
        self.assertEqual(seen,['PIL._imaging','reportlab.platypus','pyxlsb','pythoncom','win32com.client'])
    def test_dll_longpath_diagnostic(self):
        def fail(module):
            raise ImportError('DLL load failed while importing _imaging: The filename or extension is too long.')
        self.assertIn('short installation directory',P.dependency_problem(fail,'win32'))
    def test_missing_dependency_diagnostic(self):
        def fail(module):
            raise ImportError('module missing')
        self.assertIn('rename only .venv',P.dependency_problem(fail,'linux'))
    def test_real_imports_here(self):
        self.assertIsNone(P.dependency_problem())
