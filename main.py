# -*- coding: utf-8 -*-
"""PackModelStudio entry point (dev / PyInstaller)."""
import multiprocessing
import os
import sys


def _ensure_stdio():
    # windowed builds have no stdout/stderr; some libs still write to them
    if sys.stdout is None:
        sys.stdout = open(os.devnull, 'w', encoding='utf-8', errors='ignore')
    if sys.stderr is None:
        sys.stderr = open(os.devnull, 'w', encoding='utf-8', errors='ignore')


def main():
    multiprocessing.freeze_support()
    _ensure_stdio()
    args = [a for a in sys.argv[1:] if not a.startswith('-') and os.path.exists(a)]
    from pms.gui_server import run
    return run(args)


if __name__ == '__main__':
    sys.exit(main() or 0)
