"""Natívny dialóg Windows na výber súboru (comdlg32) bez okna aplikácie.

Používa ho záložný režim v prehliadači: prehliadač z bezpečnostných dôvodov neprezradí cestu k súboru,
preto dialóg otvorí Python. Nepotrebuje tkinter ani .NET, funguje z ľubovoľného vlákna a otvorí sa
nad oknom prehliadača (vlastníkom je okno v popredí).
"""
from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes

OFN_OVERWRITEPROMPT = 0x00000002
OFN_HIDEREADONLY = 0x00000004
OFN_NOCHANGEDIR = 0x00000008
OFN_PATHMUSTEXIST = 0x00000800
OFN_FILEMUSTEXIST = 0x00001000
OFN_EXPLORER = 0x00080000
BUF = 32768


class OPENFILENAMEW(ctypes.Structure):
    _fields_ = [
        ("lStructSize", wintypes.DWORD), ("hwndOwner", wintypes.HWND), ("hInstance", wintypes.HINSTANCE),
        ("lpstrFilter", wintypes.LPCWSTR), ("lpstrCustomFilter", wintypes.LPWSTR), ("nMaxCustFilter", wintypes.DWORD),
        ("nFilterIndex", wintypes.DWORD), ("lpstrFile", wintypes.LPWSTR), ("nMaxFile", wintypes.DWORD),
        ("lpstrFileTitle", wintypes.LPWSTR), ("nMaxFileTitle", wintypes.DWORD), ("lpstrInitialDir", wintypes.LPCWSTR),
        ("lpstrTitle", wintypes.LPCWSTR), ("Flags", wintypes.DWORD), ("nFileOffset", wintypes.WORD),
        ("nFileExtension", wintypes.WORD), ("lpstrDefExt", wintypes.LPCWSTR), ("lCustData", wintypes.LPARAM),
        ("lpfnHook", ctypes.c_void_p), ("lpTemplateName", wintypes.LPCWSTR), ("pvReserved", ctypes.c_void_p),
        ("dwReserved", wintypes.DWORD), ("FlagsEx", wintypes.DWORD),
    ]


def filter_string(file_types) -> str:
    """("Názov (*.a;*.b)", …) -> "Názov\\0*.a;*.b\\0…\\0\\0" (formát filtra pre comdlg32)."""
    parts = []
    for ft in file_types:
        name, _, pat = ft.partition("(")
        parts += [name.strip() or "Files", pat.rstrip(")").strip() or "*.*"]
    return "\0".join(parts) + "\0\0" if parts else ""


def available() -> bool:
    return sys.platform == "win32"


def ask(kind: str, file_types=(), save_filename: str = "") -> str | None:
    """kind: "open" | "save". Vráti cestu alebo None (zrušené)."""
    ole32 = ctypes.windll.ole32
    inited = ole32.CoInitializeEx(None, 0x2) in (0, 1)  # COINIT_APARTMENTTHREADED; dialóg Prieskumníka potrebuje COM
    try:
        return _ask(kind, file_types, save_filename)
    finally:
        if inited:
            ole32.CoUninitialize()


def _ask(kind: str, file_types, save_filename: str) -> str | None:
    buf = ctypes.create_unicode_buffer(save_filename if kind == "save" else "", BUF)
    flt = filter_string(file_types)
    flt_buf = ctypes.create_unicode_buffer(flt, len(flt) + 1) if flt else None  # s vnorenými \0
    ofn = OPENFILENAMEW()
    ofn.lStructSize = ctypes.sizeof(OPENFILENAMEW)
    ofn.hwndOwner = ctypes.windll.user32.GetForegroundWindow()
    ofn.lpstrFilter = ctypes.cast(flt_buf, wintypes.LPCWSTR) if flt_buf else None
    ofn.nFilterIndex = 1
    ofn.lpstrFile = ctypes.cast(buf, wintypes.LPWSTR)
    ofn.nMaxFile = BUF
    ofn.Flags = OFN_EXPLORER | OFN_NOCHANGEDIR | OFN_HIDEREADONLY | OFN_PATHMUSTEXIST
    if kind == "open":
        ofn.Flags |= OFN_FILEMUSTEXIST
        ok = ctypes.windll.comdlg32.GetOpenFileNameW(ctypes.byref(ofn))
    else:
        ofn.Flags |= OFN_OVERWRITEPROMPT
        ext = (save_filename.rsplit(".", 1)[-1] if "." in save_filename else "")
        ofn.lpstrDefExt = ext or None
        ok = ctypes.windll.comdlg32.GetSaveFileNameW(ctypes.byref(ofn))
    return (buf.value or None) if ok else None
