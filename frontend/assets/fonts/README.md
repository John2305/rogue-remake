# Chinese pixel font

| | |
|---|---|
| Font | Fusion Pixel Font, 12px, monospaced, Simplified Chinese build (`zh_hans`) |
| File | `fusion-pixel-12px-monospaced-zh_hans.ttf` (SHA-256 `31fc0fc4c7dd0250934e9e000d0c3d64958153d0308737adaf4bae09ac493537`), unmodified |
| Source | the official release https://github.com/TakWolf/fusion-pixel-font/releases/tag/2026.11.10 , archive `fusion-pixel-font-12px-monospaced-ttf-v2026.11.10.zip` (SHA-256 `2d13900c20b57a01c00eea13b1f050a96a3392d1db7fbf2b1b6b8aee59ca7859`, matching the digest on the release page); only the Simplified Chinese build and all license files were taken from it |
| License | SIL Open Font License 1.1: `OFL.txt` (Fusion Pixel Font itself); the fonts it merges have their own licenses in `LICENSES/` (`ark-pixel/OFL.txt` Ark Pixel Font, `cubic-11/OFL.txt` Cubic 11, `galmuri/LICENSE.txt` Galmuri), all OFL 1.1. Distributed together with the font; the font may not be sold on its own |
| Other languages | the same release also has a Japanese build (`fusion-pixel-12px-monospaced-ja.ttf`) and Traditional Chinese, Korean and Latin builds |

How it is used (`CJKFont` in `frontend/assets.py`): pygame renders it at 12 pixels with antialiasing off, so each
glyph is the font's own 12x12 bitmap (Latin letters half width, 6x12), then scaled up nearest-neighbour (2x on the
canvas, an integer factor in the window), which keeps the pixels sharp. All text in the Chinese interface (including
Latin letters and digits in it) uses this font; the English interface uses the ASCII pixel font in `font/`.
`tests/test_i18n_zh.py` checks that every character the Chinese language pack and the glossary can show is in the
font.
