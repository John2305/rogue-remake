**English** | [简体中文](README.zh.md) | [日本語](README.ja.md)

# Rogue 5.4.4: a pixel-art remake and a computer player

**Rogue** (1980) is the dungeon crawler the word *roguelike* comes from. This repository contains two things:

- **A remake** of its last official release, Rogue 5.4.4 (RogueForge, 2007). The rules follow the original C
  source code: monsters, items, combat, hunger, traps and dungeon generation work the way they do in 5.4.4.
  The presentation is new: 32×32 pixel art, animations, modern key bindings, mouse support, an in-game
  encyclopedia (the "Codex"), and an English / Simplified Chinese interface that can be switched at any time.
- **A computer player** that plays it on its own and sees only what a person at the screen would see. It decides
  with explicit rules and calculated odds. It has won three times, on 26 and 27 December 2026 and on 2 January 2027:
  down to level 26, the Amulet of Yendor in hand, and all the way back up. That is three wins in 2.14 million games.
  Rogue is famous for being hard to win.

![The computer player on level 25 of the first game it won](docs/images/ai-thought.png)

*Level 25 of the first game it won. A griffin and a medusa, 26 of 65 hit points left. The box in the corner says what
the computer player is thinking.*

[Running it](#running-it-windows) · [The computer player](#the-computer-player) · [How to play](#how-to-play) ·
[Technical notes](#technical-notes)

Written in Python 3.14 with pygame-ce, and in Rust.

| | |
|---|---|
| ![A fight in a lit room](docs/images/gameplay.png) | ![Codex: monster page](docs/images/codex.png) |
| A fight in a lit room | The Codex: entries unlock as you meet monsters and identify items |
| ![Inventory](docs/images/inventory.png) | ![Chinese interface](docs/images/chinese-ui.png) |
| Inventory list (the bottom panel always shows equipment and the pack) | The same game in Chinese (switch with F2) |

## Running it (Windows)

The easiest way: download `ROGUE-v0.4.1-windows.zip` from the
[Releases page](https://github.com/John2305/rogue-remake/releases), unzip it, and double-click
`ROGUE.exe` in the `ROGUE-v0.4.1-windows` folder. No Python needed. **Watch the AI** on the title screen shows
the first game the computer won, or lets it play a new one.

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

4. Only if the computer player is to play new games: install **Rust** from [rustup.rs](https://rustup.rs/)
   (on Windows it asks for the Visual Studio C++ build tools), open a new terminal and compile the player.
   This takes a few minutes:

   ```powershell
   .venv\Scripts\python.exe -m pip install ./native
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

## The computer player

### Watch it

The first game it won, recorded with every key and every thought (needs no Rust):

```powershell
.venv\Scripts\python.exe -m ai replay
```

The second game it won. Given only the seed, the version of that day plays it again, key for key, and then it is shown
(this and everything below needs step 4):

```powershell
.venv\Scripts\python.exe -m ai play --recipe second-win --seed 2100344265
```

The third game it won, with three dragons killed by one wand, and a game in which a cursed bow kept a hero on level 3
with the Amulet in his pack until that fault was repaired ([both stories](docs/ai.md#the-third-win)):

```powershell
.venv\Scripts\python.exe -m ai play --seed 2027284696
.venv\Scripts\python.exe -m ai play --seed 2023539302
```

A new game:

```powershell
.venv\Scripts\python.exe -m ai play
```

Most games end early, so `-m ai play --best-of 20` plays twenty and shows the one that got deepest. During
playback Space pauses, `+` and `-` change the speed, `L` picks a level, `T` hides the thoughts.

<!-- The won games on video: https:// -->
An earlier stage of the computer player on video (Bilibili): https://www.bilibili.com/video/BV1tKy8zdE5B/

### What it sees

The character screen and which squares are in view, the status line, the pack, the list of discoveries, the
messages, and the turn counter and hunger estimate that the pixel version shows as well. Nothing else: not the
unexplored part of the map, not the hit points of a monster or whether it is asleep, not what an unknown potion
really is, not the seed. It answers with the same keys a person would press.

The compiler checks this. During every build the player is compiled a second time on its own, without the game, and
a rule that reaches into the game does not compile. What the player is told passes through two short files,
`project.rs` and `step.rs` in [`native/src/ai/senses`](native/src/ai/senses).

### How it decides

It is a set of explicit rules, not a neural network. From what it sees it keeps an estimate of the whole
situation: the map, where which monster was last seen and how much it can still take, what each unknown item could
be. Then it asks the rules in a fixed order, and the first one with an answer wins:

1. Can the next blow kill me? Get out: stairs, a scroll, a wand, a potion.
2. A monster next to me: calculate the chance of winning, then fight, retreat to the stairs, or run.
3. A monster on its way: shoot it, or wait for it at a good spot.
4. Nobody around: wear better armour, test unknown items, rest, explore, look for hidden doors, move on.

The chances are calculated exactly from the game's dice. A few last checks can still replace the answer, for
example by drinking a potion before the blow. Every step is logged with the reason for it.

### How it was built

1. **First with full knowledge.** The first version was allowed to read everything inside the game. That showed
   whether the strategy itself was any good.
2. **Then the knowledge was taken away**, piece by piece: the map, the monsters, the hero's own hidden state, at
   last the identity of the items. Each time the player had to learn to work it out from the screen.
3. **Then it was made fast.** Rules and player were ported from Python to Rust. One desktop PC now plays about
   120,000 games an hour, enough to measure small differences.
4. **Then improved by experiment.** Old and new version play from the same position with the same dice, thousands
   of times. Every new rule came with a switch and was kept only if it held up in dungeons it had not been tuned
   on. In the end there were 428 switches, 138 of them on in the player that won first. Most ideas made no difference.

### Results

On 26 December 2026 it played new games until it won one. From the next day on an improved version played, first on
the same PC, then on two cloud machines. It won on 27 December too. On 1 January 2027 the newest version began, on the
PC again, and won in the night after seven and a half hours:

| | Games | Level 17 | Level 26 | Amulet | Came home |
|---|---:|---:|---:|---:|---:|
| 26 December, `first-win` | 618,901 | 33,786 | 61 | 26 | **1** |
| from 27 December, `second-win` | 1,137,202 | 64,942 | 96 | 38 | **1** |
| 1 and 2 January, `final` | 384,749 | 26,241 | 88 | 36 | **1** |

The second row was counted on 28 December, 00:13 Japan time, while one of the machines was still playing.

It is far from winning regularly, and one win for each version is too few to say how often it wins. The estimates were
made before the games: one win in 8.5 million games for `first-win`, in 2.2 million for `second-win` and in 1.1 million
for `final`, all with wide margins ([how](docs/ai.md#after-the-first-win)). The first win came early, with a chance of
about 7%. So did the third, with about 30%. What the numbers do show is how many get far: in as many games as `final`
played, `second-win` would have brought 32 heroes to level 26 instead of 88. A quarter of the games end on level 1.

The player comes in three versions, chosen with `--recipe`. `first-win` is the one that won first, unchanged.
`second-win`, the one that won second, has two changes that came from watching the first win:

- It no longer searches for hidden doors inside mazes it has already walked completely.
- From level 17 on, a wounded hero does not stand and fight when the odds are bad. A monster that has to follow him
  cannot strike, so he walks on over known ground and heals on the way. In a test 1,571 heroes in heavy armour were
  played on from level 17: 10.9% came home with this rule, 6.9% without it.

`final`, the default, is the newest. It came out of going through everything the two winners, and 34 heroes who nearly
won, had carried:

- A wand of slow monster now wins fights. A slowed monster acts only every other turn. The hero strikes in the turn it
  sits out and steps out of its reach in the other.
- From level 13 on he first picks up what lies a few steps away, food above all, and then goes on looking for the stairs.
- On the upper levels he puts on better armour and takes better weapons at once, even if they make no difference there yet.
- With the Amulet in the pack he tries no more unknown potions.

The last change came out of its own games. A weapon that is known to be cursed stays in the hand. Before, he tried to
change it in every turn.

Of 10,000 new games played by both, `final` got to level 17 in 6.5% and `second-win` in 5.4%. Of 1,533 heroes in heavy
armour who were played on from level 17, 15.4% came home instead of 11.4%. The estimate for `final` is one win in
1.1 million games ([how](docs/ai.md#after-the-second-win)).

This command plays one long game with each version and compares it with what the finished players did, key by key:

```powershell
.venv\Scripts\python.exe -m ai check
```

### Many games, or a server without a screen

The computer player needs neither a screen nor pygame. On Linux, with Python 3.14, [Rust](https://rustup.rs/) and a C
compiler installed:

```sh
git clone https://github.com/John2305/rogue-remake.git
cd rogue-remake
python3.14 -m venv .venv
.venv/bin/python -m pip install ./native
.venv/bin/python -m ai check
```

`check` must say `ok` three times. One game, written to a text file with the reason for every step:

```sh
.venv/bin/python -m ai play --no-watch --seed 2013932568
```

New games in four processes, until one is won:

```sh
.venv/bin/python -m ai batch --first 1 --workers 4
```

They take the seeds one after the other, starting with `--first`. The results go to `userdata/ai-batch`: a line for
every game, and all keys of the games that got to level 17. The keys of a won game are saved before anything else and
checked by playing them again. Ctrl+C stops after the games in hand, and the same command goes on from there. It works
the same way on Windows, with `.venv\Scripts\python.exe`.

More about the inside, the measurements and the two won games: **[docs/ai.md](docs/ai.md)**.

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
  decision taken: keep the original behaviour (the default), fix it behind an option that is off by
  default, or, where the C code is undefined, settle on one behaviour.
- **Input model.** The original reads the keyboard in the middle of its functions. Here every
  function that reads a key is a Python generator that `yield`s a request for input, which lets the
  C control flow be translated almost line by line while the caller decides where keys come from.
- **Text mode.** `core` keeps the same 80×24 character screen as the original. For example,
  `.venv\Scripts\python.exe tools\gen_level.py --seed 12345 --level 5` prints a generated level as
  text.
- **The rules exist twice**, in Python (`core/`, easy to read next to the C source) and in Rust (`native/`,
  fast enough for the computer player). The tests play games in both and compare the complete state after
  every single input.
- **Tests.** `.venv\Scripts\python.exe -m unittest` runs 535 tests of the rules, the interface and the
  computer player (no window is opened; the ones that need the Rust module are skipped until it is built).
  `cargo test` in `native/` runs another 202 (Python must be on the PATH).

Repository layout:

```
core/        game rules (no pygame)
frontend/    pygame-ce interface: rendering, animation, input, codex, languages, playback of game logs
  assets/    32×32 sprites and icons, pixel fonts, music folder (empty)
native/      the rules and the computer player in Rust, as the Python module rogue_native
ai/          the computer player from Python: play, batch, replay, check; games/ holds the first game it won
docs/ai.md   how the computer player works and how it was measured
docs/spec/   rules specification written from the original source
docs/i18n-glossary.md   English–Chinese names of monsters and items (read by the game)
tools/       font generator, text-mode level printer, helpers for the tests
tests/       unit tests
LICENSES/    licenses of the original Rogue, the Chinese font, pygame-ce and the Rust libraries
```

## How this was made

The code was written together with AI coding assistants. The author set the goal and the conditions (win from
level 1 with only what the screen shows, and leave the rules of the game alone), decided what to build and what to
leave out, and made the trade-offs. The first change after the first win began with the author watching that game: it
kept searching for doors where a maze cannot have any.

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
- **Rust libraries** compiled into the computer player (PyO3 and what it needs), MIT / Apache 2.0:
  [`LICENSES/rust/`](LICENSES/rust/).

See [`LICENSES/README.md`](LICENSES/README.md) for details.
