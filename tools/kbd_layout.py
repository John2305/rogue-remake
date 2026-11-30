"""Reads the key tables in Windows keyboard layout DLLs (kbdus.dll, kbd106.dll, ...): physical key (scancode) + Shift
-> the character produced. Read-only: LoadLibrary, then the table from the DLL's exported KbdLayerDescriptor(); no
layout is installed or switched.

Purpose: checking that the frontend's key recognition (frontend/keys.py) gets the character printed on the key cap
with the US and Japanese JIS layouts (tests/test_keys.py). The table structures are described in kbd.h of the Windows
DDK.

    .venv\\Scripts\\python.exe tools\\kbd_layout.py kbd106.dll
"""

from __future__ import annotations

import ctypes
import sys
from ctypes import POINTER, Structure, c_ubyte, c_uint32, c_ushort, c_void_p

WCH_NONE = 0xF000
WCH_DEAD = 0xF001
WCH_LGTR = 0xF002
SHFT_INVALID = 0x0F
KBDSHIFT = 1


class KBDTABLES(Structure):
    _fields_ = [
        ("pCharModifiers", c_void_p),
        ("pVkToWcharTable", c_void_p),
        ("pDeadKey", c_void_p),
        ("pKeyNames", c_void_p),
        ("pKeyNamesExt", c_void_p),
        ("pKeyNamesDead", c_void_p),
        ("pusVSCtoVK", POINTER(c_ushort)),
        ("bMaxVSCtoVK", c_ubyte),
        ("pVSCtoVK_E0", c_void_p),
        ("pVSCtoVK_E1", c_void_p),
        ("fLocaleFlags", c_uint32),
        ("nLgMax", c_ubyte),
        ("cbLgEntry", c_ubyte),
        ("pLigature", c_void_p),
        ("dwType", c_uint32),
        ("dwSubType", c_uint32),
    ]


class VK_TO_BIT(Structure):
    _fields_ = [("Vk", c_ubyte), ("ModBits", c_ubyte)]


class VK_TO_WCHAR_TABLE(Structure):
    _fields_ = [("pVkToWchars", c_void_p), ("nModifications", c_ubyte), ("cbSize", c_ubyte)]


def _read(addr: int, n: int) -> bytes:
    return ctypes.string_at(addr, n)


def load_layout(dll: str) -> dict:
    """Returns {scancode: (character without Shift, character with Shift)}; None where the combination produces no
    character; a dead key's character is recorded as ('dead', character). Only keys that produce characters are listed."""
    if sys.platform != "win32":
        raise OSError("Windows only")
    lib = ctypes.WinDLL(dll)
    fn = lib.KbdLayerDescriptor
    fn.restype = POINTER(KBDTABLES)
    t = fn().contents
    # modifier bits -> column number
    mods = t.pCharModifiers
    max_bits = c_ushort.from_address(mods + ctypes.sizeof(c_void_p)).value
    modnum = _read(mods + ctypes.sizeof(c_void_p) + 2, max_bits + 1)
    col_plain = modnum[0] if modnum[0] != SHFT_INVALID else None
    col_shift = modnum[KBDSHIFT] if max_bits >= KBDSHIFT and modnum[KBDSHIFT] != SHFT_INVALID else None
    # VK -> (no modifier, Shift)
    vk_chars: dict[int, tuple] = {}
    p = t.pVkToWcharTable
    while True:
        tab = VK_TO_WCHAR_TABLE.from_address(p)
        if not tab.pVkToWchars:
            break
        n, size = tab.nModifications, tab.cbSize
        q = tab.pVkToWchars
        prev = None
        while True:
            vk = _read(q, 1)[0]
            if vk == 0:
                break
            wch = [c_ushort.from_address(q + 2 + 2 * i).value for i in range(n)]
            if vk == 0xFF and prev is not None:      # the character of the dead key on the previous row
                pvk, pw = prev
                cur = list(vk_chars[pvk])
                for j, i in enumerate((col_plain, col_shift)):
                    if i is not None and i < n and pw[i] == WCH_DEAD:
                        cur[j] = ("dead", chr(wch[i]))
                vk_chars[pvk] = tuple(cur)
            else:
                def ch(i):
                    if i is None or i >= n:
                        return None
                    w = wch[i]
                    if w in (WCH_NONE, WCH_LGTR) or w < 0x20:
                        return None
                    if w == WCH_DEAD:
                        return ("dead", "?")
                    return chr(w)
                vk_chars[vk] = (ch(col_plain), ch(col_shift))
                prev = (vk, wch)
            q += size
        p += ctypes.sizeof(VK_TO_WCHAR_TABLE)
    out = {}
    for sc in range(t.bMaxVSCtoVK):
        vk = t.pusVSCtoVK[sc] & 0xFF
        if vk in vk_chars and any(vk_chars[vk]):
            out[sc] = vk_chars[vk]
    return out


if __name__ == "__main__":
    name = sys.argv[1] if len(sys.argv) > 1 else "kbdus.dll"
    for sc, (a, b) in sorted(load_layout(name).items()):
        print("%02x  %r  %r" % (sc, a, b))
