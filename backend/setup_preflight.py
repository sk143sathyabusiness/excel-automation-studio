"""Installation checks. Conservative Windows path budget, not an OS limit."""
import argparse
import importlib
import os
from pathlib import Path
import sys

MAX_ROOT = 120


def path_problem(root, platform=None):
    if (platform or sys.platform) != 'win32':
        return None
    n = len(os.fspath(root))
    if n > MAX_ROOT:
        return (f'Installation directory is {n} characters. Studio uses a conservative '
                f'{MAX_ROOT}-character directory budget on Windows to leave room for '
                'virtual-environment DLLs and reports. Use Install-Studio.bat or extract to C:\\EAS.')
    return None


def dependency_problem(importer=importlib.import_module, platform=None):
    modules = ['PIL._imaging', 'reportlab.platypus', 'pyxlsb']
    if (platform or sys.platform) == 'win32':
        modules.extend(['pythoncom', 'win32com.client'])
    for module in modules:
        try:
            importer(module)
        except Exception as exc:
            text = str(exc)
            if 'filename or extension is too long' in text.casefold() or getattr(exc, 'winerror', None) == 206:
                return (f'Cannot load {module}: {text}\n'
                        'Use a short installation directory. Do not copy or move an existing .venv. '
                        'Recreate it with Setup.bat in the short directory.')
            return (f'Cannot load {module}: {text}\n'
                    'Run Setup.bat in the installed folder. If the error continues, '
                    'close Studio, rename only .venv to .venv-old, and run Setup.bat again.')
    return None


def main():
    p = argparse.ArgumentParser()
    p.add_argument('mode', choices=['path', 'runtime'])
    args = p.parse_args()
    root = Path(__file__).resolve().parent.parent
    err = path_problem(root)
    if err:
        print('PATH CHECK FAILED: ' + err)
        return 10
    if args.mode == 'runtime':
        err = dependency_problem()
        if err:
            print('DEPENDENCY CHECK FAILED: ' + err)
            return 1
        print('Native Pillow, PDF and workbook dependency imports passed.')
    else:
        print('Installation path check passed.')
    return 0

if __name__ == '__main__':
    sys.exit(main())
