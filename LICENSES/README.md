# Licenses of third-party parts

| What | Where it is used | License | File here |
|---|---|---|---|
| **Rogue 5.4.4** by Michael Toy, Ken Arnold and Glenn Wichman (portability work by Nicholas J. Kisseberth; `xcrypt.c` by David Burren), as released by RogueForge in `rogue5.4.4-src.tar.gz` (2007-09-05) | The game rules in `core/` and `native/src/` are re-implementations that follow this source code. The original C source is not included in this repository. | 3-clause BSD | [`Rogue-5.4.4-LICENSE.TXT`](Rogue-5.4.4-LICENSE.TXT) — the `LICENSE.TXT` of the original source package, byte-for-byte unchanged |
| **Fusion Pixel Font** 12px monospaced, Simplified Chinese build (`frontend/assets/fonts/fusion-pixel-12px-monospaced-zh_hans.ttf`) by TakWolf, release 2026.11.10, unmodified | Chinese interface text | SIL Open Font License 1.1 | [`fusion-pixel-font/OFL.txt`](fusion-pixel-font/OFL.txt), plus the licenses of the fonts it merges: [`ark-pixel/`](fusion-pixel-font/ark-pixel/OFL.txt), [`cubic-11/`](fusion-pixel-font/cubic-11/OFL.txt), [`galmuri/`](fusion-pixel-font/galmuri/LICENSE.txt). The same files also sit next to the font in `frontend/assets/fonts/`. |
| **pygame-ce 2.5.8** | Graphics, sound and input | GNU LGPL 2.1 or later | [`pygame-ce/LGPL-2.1.txt`](pygame-ce/LGPL-2.1.txt), see [`pygame-ce/NOTICE.md`](pygame-ce/NOTICE.md) |
| **PyO3 0.27.2** and the other Rust libraries of the computer player | `native/`, compiled into `rogue_native` | MIT / Apache 2.0, see the list | [`rust/README.md`](rust/README.md) |

This project's own code and artwork are released under the 3-clause BSD license, the same license as
the original Rogue: see [`../LICENSE`](../LICENSE). The parts listed above keep their own licenses.
