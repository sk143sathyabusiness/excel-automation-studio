"""Fail when the release version differs between the backend, frontend, launchers and tools."""
import re, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class Version(unittest.TestCase):
    def test_version_is_consistent(self):
        studio = re.search(r'^VERSION="([^"]+)"', (ROOT / 'backend' / 'studio.py').read_text(encoding='utf-8'), re.M).group(1)
        expected = {
            'frontend/app.js': rf"CLIENT_VERSION='{re.escape(studio)}'",
            'Launch-Studio.bat': rf"V{re.escape(studio)}",
            'backend/diagnose_workbook.py': rf"'version':'{re.escape(studio)}'",
        }
        for name, pattern in expected.items():
            text = (ROOT / name).read_text(encoding='utf-8')
            self.assertRegex(text, pattern, f'{name} does not use studio.py VERSION {studio}')
        assets = set(re.findall(r'\?v=([0-9][0-9A-Za-z.\-]*)', (ROOT / 'frontend/index.html').read_text(encoding='utf-8')))
        self.assertEqual(assets, {studio}, 'frontend/index.html asset links must use the current version')
        self.assertIn(f'Wrong backend version. This page is V{studio} and needs the matching backend', (ROOT / 'frontend/app.js').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
