# -*- coding: utf-8 -*-
"""Build PackModelStudio.exe with PyInstaller (run: python build.py)."""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    args = [
        sys.executable, '-m', 'PyInstaller',
        'main.py',
        '--noconfirm', '--clean', '--onefile', '--windowed',
        '--name', 'PackModelStudio',
        '--icon', os.path.join(HERE, 'assets', 'app.ico'),
        '--add-data', 'pms/gallery_template.html;pms',
        '--add-data', 'pms/ui.html;pms',
        '--add-data', 'assets/app.ico;assets',
        '--add-data', 'assets/app.png;assets',
        '--hidden-import', 'PIL.WebPImagePlugin',
        '--hidden-import', 'PIL._webp',
        '--hidden-import', 'PIL.PngImagePlugin',
        '--exclude-module', 'tkinter',
        '--exclude-module', 'matplotlib',
        '--exclude-module', 'unittest',
        '--exclude-module', 'pytest',
        '--exclude-module', 'IPython',
        '--distpath', os.path.join(HERE, 'dist'),
        '--workpath', os.path.join(HERE, 'build'),
        '--specpath', HERE,
    ]
    print(' '.join(args))
    r = subprocess.call(args, cwd=HERE)
    exe = os.path.join(HERE, 'dist', 'PackModelStudio.exe')
    if r == 0 and os.path.isfile(exe):
        print('BUILD OK:', exe, '%.1f MB' % (os.path.getsize(exe) / 1048576.0))
        return 0
    print('BUILD FAILED rc=%s' % r)
    return 1


if __name__ == '__main__':
    sys.exit(main())
