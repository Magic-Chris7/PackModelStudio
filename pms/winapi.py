# -*- coding: utf-8 -*-
"""Native Windows dialogs (no tkinter required) via ctypes."""
import ctypes
import os
from ctypes import wintypes

IS_WIN = os.name == 'nt'
_ARCH = ctypes.sizeof(ctypes.c_void_p)

if IS_WIN:
    _comdlg = ctypes.WinDLL('comdlg32', use_last_error=True)
    _shell = ctypes.WinDLL('shell32', use_last_error=True)
    _ole = ctypes.WinDLL('ole32', use_last_error=True)
    _user = ctypes.WinDLL('user32', use_last_error=True)

    class OPENFILENAMEW(ctypes.Structure):
        _fields_ = [
            ('lStructSize', wintypes.DWORD),
            ('hwndOwner', wintypes.HWND),
            ('hInstance', wintypes.HINSTANCE),
            ('lpstrFilter', wintypes.LPCWSTR),
            ('lpstrCustomFilter', wintypes.LPWSTR),
            ('nMaxCustFilter', wintypes.DWORD),
            ('nFilterIndex', wintypes.DWORD),
            ('lpstrFile', wintypes.LPWSTR),
            ('nMaxFile', wintypes.DWORD),
            ('lpstrFileTitle', wintypes.LPWSTR),
            ('nMaxFileTitle', wintypes.DWORD),
            ('lpstrInitialDir', wintypes.LPCWSTR),
            ('lpstrTitle', wintypes.LPCWSTR),
            ('Flags', wintypes.DWORD),
            ('nFileOffset', wintypes.WORD),
            ('nFileExtension', wintypes.WORD),
            ('lpstrDefExt', wintypes.LPCWSTR),
            ('lCustData', wintypes.LPARAM),
            ('lpfnHook', ctypes.c_void_p),
            ('lpTemplateName', wintypes.LPCWSTR),
            ('pvReserved', ctypes.c_void_p),
            ('dwReserved', wintypes.DWORD),
            ('FlagsEx', wintypes.DWORD),
        ]

    class BROWSEINFOW(ctypes.Structure):
        _fields_ = [
            ('hwndOwner', wintypes.HWND),
            ('pidlRoot', ctypes.c_void_p),
            ('pszDisplayName', wintypes.LPWSTR),
            ('lpszTitle', wintypes.LPCWSTR),
            ('ulFlags', wintypes.UINT),
            ('lpfn', ctypes.c_void_p),
            ('lParam', wintypes.LPARAM),
            ('iImage', ctypes.c_int),
        ]

    _comdlg.GetOpenFileNameW.argtypes = [ctypes.POINTER(OPENFILENAMEW)]
    _comdlg.GetOpenFileNameW.restype = wintypes.BOOL
    _shell.SHBrowseForFolderW.argtypes = [ctypes.POINTER(BROWSEINFOW)]
    _shell.SHBrowseForFolderW.restype = ctypes.c_void_p
    _shell.SHGetPathFromIDListW.argtypes = [ctypes.c_void_p, wintypes.LPWSTR]
    _shell.SHGetPathFromIDListW.restype = wintypes.BOOL
    _shell.SHParseDisplayName.argtypes = [wintypes.LPCWSTR, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p),
                                          wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
    _shell.SHParseDisplayName.restype = ctypes.HRESULT
    _ole.CoTaskMemFree.argtypes = [ctypes.c_void_p]
    _ole.CoTaskMemFree.restype = None
    _ole.CoInitializeEx.argtypes = [ctypes.c_void_p, wintypes.DWORD]
    _ole.CoInitializeEx.restype = ctypes.c_long
    _ole.CoUninitialize.argtypes = []
    _ole.CoUninitialize.restype = None
    _user.GetForegroundWindow.restype = wintypes.HWND

OFN_ALLOWMULTISELECT = 0x00000200
OFN_EXPLORER = 0x00080000
OFN_FILEMUSTEXIST = 0x00001000
OFN_PATHMUSTEXIST = 0x00000800
OFN_NOCHANGEDIR = 0x00000008
OFN_HIDEREADONLY = 0x00000004
BIF_RETURNONLYFSDIRS = 0x00000001
BIF_EDITBOX = 0x00000010
BIF_NEWDIALOGSTYLE = 0x00000040


def pick_files(title='选择资源包文件', initial_dir=None, multi=True):
    """Multi-select file dialog. Returns list of absolute paths ([] if cancelled)."""
    if not IS_WIN:
        return []
    maxc = 65536
    buf = ctypes.create_unicode_buffer(maxc)
    filt = ('资源包文件 (*.zip;*.jar)\0*.zip;*.jar\0所有文件 (*.*)\0*.*\0\0')
    filt_buf = ctypes.create_unicode_buffer(filt, len(filt) + 2)
    ofn = OPENFILENAMEW()
    ofn.lStructSize = ctypes.sizeof(OPENFILENAMEW)
    ofn.hwndOwner = _user.GetForegroundWindow()
    ofn.lpstrFilter = ctypes.cast(filt_buf, wintypes.LPCWSTR)
    ofn.nFilterIndex = 1
    ofn.lpstrFile = ctypes.cast(buf, wintypes.LPWSTR)
    ofn.nMaxFile = maxc
    ofn.lpstrTitle = title
    ofn.lpstrInitialDir = initial_dir if (initial_dir and os.path.isdir(initial_dir)) else None
    ofn.lpstrDefExt = 'zip'
    ofn.Flags = (OFN_EXPLORER | OFN_FILEMUSTEXIST | OFN_PATHMUSTEXIST | OFN_NOCHANGEDIR
                 | OFN_HIDEREADONLY | (OFN_ALLOWMULTISELECT if multi else 0))
    try:
        ok = _comdlg.GetOpenFileNameW(ctypes.byref(ofn))
    except Exception:
        return []
    if not ok:
        return []
    raw = ctypes.string_at(buf, maxc * 2).decode('utf-16-le', 'ignore')
    parts = [p for p in raw.split('\x00') if p]
    if not parts:
        return []
    if len(parts) == 1:
        return [os.path.abspath(parts[0])]
    base = parts[0]
    return [os.path.abspath(os.path.join(base, fn)) for fn in parts[1:]]


def pick_folder(title='选择文件夹', initial_dir=None):
    """Folder picker dialog. Returns absolute path or None."""
    if not IS_WIN:
        return None
    try:
        _ole.CoInitializeEx(None, 0x2)  # COINIT_APARTMENTTHREADED
    except Exception:
        pass
    pidl_root = None
    try:
        disp = ctypes.create_unicode_buffer(260)
        bi = BROWSEINFOW()
        bi.hwndOwner = _user.GetForegroundWindow()
        bi.pszDisplayName = ctypes.cast(disp, wintypes.LPWSTR)
        bi.lpszTitle = title
        bi.ulFlags = BIF_RETURNONLYFSDIRS | BIF_NEWDIALOGSTYLE | BIF_EDITBOX
        if initial_dir and os.path.isdir(initial_dir):
            try:
                root = ctypes.c_void_p()
                attrs = wintypes.DWORD()
                _shell.SHParseDisplayName(initial_dir, None, ctypes.byref(root), 0, ctypes.byref(attrs))
                if root.value:
                    pidl_root = root
                    bi.pidlRoot = root
            except Exception:
                pass
        pidl = _shell.SHBrowseForFolderW(ctypes.byref(bi))
        if not pidl:
            return None
        path = ctypes.create_unicode_buffer(32768)
        _shell.SHGetPathFromIDListW(pidl, path)
        _ole.CoTaskMemFree(pidl)
        return path.value or None
    except Exception:
        return None
    finally:
        if pidl_root:
            try:
                _ole.CoTaskMemFree(pidl_root)
            except Exception:
                pass
        try:
            _ole.CoUninitialize()
        except Exception:
            pass
