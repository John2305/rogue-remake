**English** | [简体中文](README.zh.md) | [日本語](README.ja.md)

# Rogue 5.4.4 — a pixel-art remake

A remake of **Rogue** (1980), the dungeon crawler the word *roguelike* comes from, based on its last
official release, **Rogue 5.4.4** (RogueForge, 2007).

The rules follow the original C source code: monsters, items, combat, hunger, traps and dungeon
generation work the way they do in 5.4.4. The presentation is new and aimed at today's players:
32×32 pixel art, animations, modern key bindings, mouse support, an in-game encyclopedia (the
"Codex"), and an English / Simplified Chinese interface that can be switched at any time.

Written in Python 3.14 with pygame-ce.

![A fight in a lit room](docs/images/gameplay.png)

| | |
|---|---|
| ![Inventory](docs/images/inventory.png) | ![Codex: monster page](docs/images/codex.png) |
| Inventory list (the bottom panel always shows equipment and the pack) | The Codex: entries unlock as you meet monsters and identify items |

![Chinese interface](docs/images/chinese-ui.png)

*The same game with the Chinese interface (switch with F2).*

## Running it (Windows)

The easiest way: download `ROGUE-v0.2.1-windows.zip` from the
[Releases page](https://github.com/John2305/rogue-remake/releases), unzip it, and double-click
`ROGUE.exe` in the `ROGUE-v0.2.1-windows` folder. No Python needed.

The steps below are for running from source.

1. Install **Python 3.14** from [python.org](https://www.python.org/downloads/).
2. In the repository folder, create a virtual environment and install the one dependency:

   ```powershell
   py -3.14 -m venv .venv
   .venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

3. Start the game:

   ```powershell
   .venv\Scripts\python.exe -m frontend
   ```

The game starts in English; press F2 at any time to switch to Simplified Chinese (the choice is
remembered). The first start asks which key layout to use (modern or original Rogue keys); it can be
changed later in Settings. Useful options: `--lang en` / `--lang zh`, `--fullscreen` (Alt+Enter
toggles it while playing), `--seed N` to start a game with a fixed seed.

Settings, saves, high scores and game logs are written to `userdata/` and `saves/` inside the
repository folder (both ignored by git).

Background music is optional: the repository contains no music. To have some, put your own
`game.ogg` into `frontend/assets/music/` (see the README there). Without it the game simply stays
silent.

## How to play

You go down through the Dungeons of Doom, picking up items and fighting monsters. The goal is to find
the Amulet of Yendor on level 26 or deeper and bring it back to the surface. Every game has a new
dungeon, and when your character dies the game is over. Nothing moves until you do, so you can take
your time.

Modern key layout (the default):

| Key | Action |
|---|---|
| W A S D, Q E Z C (or arrow keys / numpad) | Move; diagonals with Q E Z C. Hold the key to keep walking |
| X | Search (wait a turn and look for hidden doors); hold it to keep searching |
| V | Rest one turn |
| L | Go down the stairs |
| G | Pick up |
| I or Tab | Inventory |
| U | Use an item (quaff, read, eat, wear… whatever fits the item) |
| Right-click an item in the pack | List of everything you can do with it |
| F1 | Codex (how to play, monsters, items, terrain, rules) |
| F2 | Switch between English and Chinese |
| F5 / F6 | Look at the stairs / camera back to the hero |
| Esc | Close a window, cancel, or open the menu (save, quit, settings) |

All keys can be rebound in Settings. The "original" layout uses the classic Rogue keys
(`hjklyubn` to move, `s` to search, `q` to quaff, and so on).

## Technical notes

- **Game logic and graphics are completely separate.** `core/` holds all game rules and does not
  depend on pygame or do any screen or keyboard I/O. `frontend/` draws the game and handles input
  only through the public interface of `core` (`core/__init__.py`). Every button, mouse click and
  modern key is translated into the original Rogue keystroke before it reaches `core`.
- **Deterministic.** All randomness comes from a seeded random number generator inside `core`
  that reproduces the original's generator (the C expression, including 32-bit overflow). The same
  seed plus the same key sequence always produces the same game, so a save file is simply the seed
  and the recorded keys, and loading a game replays them. Random calls that only affect what is
  shown (for example the wording of "you hit" / "you miss") use a second generator, so display
  options cannot change the game itself.
- **Follows the original source closely.** The C code of 5.4.4 was read function by function and
  written down as a rules specification before implementing it (`docs/spec/`). The order
  of random calls is kept the same as in the C code. Places where the original has bugs or
  undefined behaviour are listed one by one in `docs/spec/quirks.md` (78 entries), each with the
  decision taken: keep the original behaviour (the default), or fix it behind an option that is off
  by default.
- **Input model.** The original reads the keyboard in the middle of its functions. Here every
  function that reads a key is a Python generator that `yield`s a request for input, which lets the
  C control flow be translated almost line by line while the caller decides where keys come from.
- **Text mode.** `core` keeps the same 80×24 character screen as the original. For example,
  `.venv\Scripts\python.exe tools\gen_level.py --seed 12345 --level 5` prints a generated level as
  text.
- **Tests.** `.venv\Scripts\python.exe -m unittest` runs 516 tests of the rules and the
  interface (no window is opened).

Repository layout:

```
core/        game rules (no pygame)
frontend/    pygame-ce interface: rendering, animation, input, codex, languages
  assets/    32×32 sprites and icons, pixel fonts, music folder (empty)
docs/spec/   rules specification written from the original source
docs/i18n-glossary.md   English–Chinese names of monsters and items (read by the game)
tools/       font generator, text-mode level printer
tests/       unit tests
LICENSES/    licenses of the original Rogue, the Chinese font and pygame-ce
```

## Also in progress

A second line of work, still in development and not part of this repository: a program that plays
Rogue on its own, built on the same game logic. Video (Bilibili):
https://www.bilibili.com/video/BV1tKy8zdE5B/

## License and credits

- **This project's own code and pixel art** are released under the 3-clause BSD license, the same
  license as the original Rogue: see [`LICENSE`](LICENSE). Both were made for this project and are not
  taken from other games (the Chinese font below is the only outside asset).
- **Rogue** was created by Michael Toy, Glenn Wichman and Ken Arnold. Version 5.4.4 is
  Copyright (C) 1980-1983, 1985, 1999 Michael Toy, Ken Arnold and Glenn Wichman, with portability work
  by Nicholas J. Kisseberth, released under the 3-clause BSD license. The full original copyright
  notice and license are in [`LICENSES/Rogue-5.4.4-LICENSE.TXT`](LICENSES/Rogue-5.4.4-LICENSE.TXT).
  The original source code itself is not included here.
- **Fusion Pixel Font** by TakWolf (used for Chinese text), SIL Open Font License 1.1:
  [`LICENSES/fusion-pixel-font/`](LICENSES/fusion-pixel-font/).
- **pygame-ce** 2.5.8, GNU LGPL 2.1 or later, installed separately through `requirements.txt`:
  [`LICENSES/pygame-ce/`](LICENSES/pygame-ce/).

See [`LICENSES/README.md`](LICENSES/README.md) for details.
