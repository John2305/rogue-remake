"""Generates the frontend's pixel font (the ASCII dot-matrix font of the English interface).

    .venv\\Scripts\\python.exe tools\\gen_font.py

Output (overwritten; rerunning reproduces it byte for byte):
    frontend/assets/font/font.png         the pixel font (white glyphs on transparent; ASCII 32..126)
    frontend/assets/font/font.json        font cell size

Uses only the Python standard library (zlib to write PNG), no pygame. The glyph data is in tools/font_data.py.
"""

from __future__ import annotations

import json
import os
import struct
import sys
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from frontend.palette import RGB  # noqa: E402
import font_data  # noqa: E402


def write_png(path: str, w: int, h: int, pixels) -> None:
    """pixels[y][x] = (r, g, b, a)."""
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        for x in range(w):
            raw.extend(pixels[y][x])

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff))
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)


def build_font():
    first, last = 32, 126
    cw, chh = font_data.GLYPH_W + 1, font_data.GLYPH_H + 1
    n = last - first + 1
    cols = 16
    rows = (n + cols - 1) // cols
    w, h = cols * cw, rows * chh
    px = [[(0, 0, 0, 0)] * w for _ in range(h)]
    white = RGB[15] + (255,)
    for k in range(n):
        ch = chr(first + k)
        g = font_data.glyph_rows(ch)
        ox, oy = (k % cols) * cw, (k // cols) * chh
        for y, row in enumerate(g):
            for x, c in enumerate(row):
                if c == "#":
                    px[oy + y][ox + x] = white
    meta = {"first": first, "last": last, "cols": cols, "cell_w": cw, "cell_h": chh,
            "glyph_w": font_data.GLYPH_W, "glyph_h": font_data.GLYPH_H, "baseline": 7}
    return w, h, px, meta


def main(out_root: str = ROOT) -> None:
    w, h, px, fmeta = build_font()
    fdir = os.path.join(out_root, "frontend", "assets", "font")
    write_png(os.path.join(fdir, "font.png"), w, h, px)
    with open(os.path.join(fdir, "font.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(fmeta, f, indent=1, sort_keys=True)
        f.write("\n")
    print("%d glyphs written" % (fmeta["last"] - fmeta["first"] + 1))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ROOT)
