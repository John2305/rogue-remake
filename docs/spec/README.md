# docs/spec - Rogue 5.4.4 rules specification (index)

This directory is the **rules reference** for the remake: the implementation follows this specification, and the specification follows the original Rogue 5.4.4 source. Where the spec and the source disagree, the source wins and the spec is corrected.

- It describes the behaviour of the regular game, **compiled without `MASTER`**; wizard mode is only listed in the appendix.
- Everything here was derived from reading the source; **it has not been checked against a running copy of the original**.
- Format: data tables + formulas + pseudo-code; every rule names its origin (source file, function). Numbers are copied verbatim from the source.
- Statement order in the pseudo-code is the source order; the order of `rnd`/`roll` calls and the short-circuiting of `&&` are to be executed exactly as the pseudo-code reads.

## Files

| File | Contents | Main source files |
|---|---|---|
| [00-conventions.md](00-conventions.md) | Shared conventions: coordinates, map cells and flags, screen characters, room / creature / object data structures, constants, distance, saving throw types | `rogue.h`, `extern.c` |
| [01-rng-and-init.md](01-rng-and-init.md) | Exact definition of the random number functions (`RN`, `rnd`, `roll`, `spread`) with reference vectors; call order of game initialisation; random assignment of scroll names / potion colours / ring stones / wand materials | `extern.h`, `main.c`, `init.c` |
| [02-dungeon-generation.md](02-dungeon-generation.md) | Level generation: 3x3 rooms, dark rooms, mazes, gone rooms, passages and doors, secret doors / hidden passages, passage numbering, objects and treasure rooms, traps (kinds, probabilities, effects), stairs, starting position, going up | `new_level.c`, `rooms.c`, `passages.c`, `move.c` |
| [03-time-and-turns.md](03-time-and-turns.md) | Turn structure, daemons and fuses, player / monster speed, hunger, natural healing, wandering monsters, states that prevent acting, teleportation, durations of each state | `command.c`, `daemon.c`, `daemons.c`, `misc.c` |
| [04-combat.md](04-combat.md) | To-hit and damage, strength modifiers, player attacks, throwing and landing, monster attacks and special attacks, bolts, saving throws, monster death, rusting, combat messages, `f`/`F` | `fight.c`, `weapons.c`, `sticks.c`, `monsters.c` |
| [05-monsters.md](05-monsters.md) | The 26 monster data entries, level ranges, creation, sleeping and waking, wandering monsters, movement and chase algorithm, target selection, special rules for each monster, monster states | `extern.c`, `monsters.c`, `chase.c` |
| [06-items.md](06-items.md) | Object generation and probability tables; potions, scrolls, rings, wands / staffs, weapons, armor, food, the Amulet, gold; the pack; curses and enchantment; scare monster; naming and identification; object name format | `things.c`, `pack.c`, `potions.c`, `scrolls.c`, `sticks.c`, `rings.c`, `weapons.c`, `armor.c` |
| [07-player-progression.md](07-player-progression.md) | Starting attributes, strength, experience table and levelling up, maximum hit points, death, winning and the final valuation, quitting, the score file, saving (one sentence) | `extern.c`, `misc.c`, `rip.c` |
| [08-interface-and-visibility.md](08-interface-and-visibility.md) | Screen model, every command and its time cost, counts / repeat / object selection / direction selection, options, moving and running, field of view and map memory, hallucination, blindness, searching, status line and messages; **"what the player can and cannot see"** | `command.c`, `move.c`, `misc.c`, `rooms.c`, `chase.c`, `io.c` |
| [quirks.md](quirks.md) | Quirks and suspected bugs (Q-01 ... Q-78), each with location, original behaviour, the problem, and a recommendation (as original / fix toggle / must specify); discrepancies between the manual and the source | all |
| [appendix-wizard.md](appendix-wizard.md) | Appendix: wizard mode commands and other `MASTER`-only behaviour (not part of the remake) | `command.c`, `wizard.c`, etc. |

## Suggested reading order

For the core: 00 -> 01 -> 02 -> 03 -> 08 (screen model and movement) -> 04 -> 05 -> 06 -> 07, with quirks.md alongside throughout.

## Out of scope

`mdport.c`, `state.c`, `save.c`, `xcrypt.c`, `scedit.c`, `scmisc.c`, autoconf and the VC project files. Saving is described in a single sentence in spec 07 §8. The score file format and locking, shell escapes and terminal signal handling are likewise out of scope.

## General requirements for the implementation (scattered across the files, collected here)

1. **The order of random number calls must match the pseudo-code**; `rnd(0)` does not advance the seed. Calls that only affect the display (message wording, hallucination display, shuffling for the `D` command, etc.) use a separate interface generator `ui_rng` by design (quirks Q-02, spec 01 §1.5); all other calls use the game generator.
2. The core maintains a 24x80 **screen buffer** (it is the player's map memory, spec 08 §1). This is not screen I/O but part of the game state, and it is also the source of information for text-mode output.
3. `mlist`, `lvl_obj` and the pack are ordered linked lists with new elements inserted at the head (except the pack, see spec 06 §10); the daemon table runs in slot index order. Every rule that iterates depends on these orders.
4. The entries marked "must specify" in quirks.md are undefined behaviour or potential infinite loops in the original; the remake adopts the spec's recommended behaviour for all of them. The individual decisions are summarised in the appendix at the end of quirks.md.
5. The points marked "unconfirmed" (quirks Q-03, Q-10(3), Q-37) are derived from reading the source and have not been verified against the running original.

## Verification

The tables in this specification were compared entry by entry against the source:

- The 7 probability tables (`things`, potions, scrolls, rings, wands, weapons, armor): every row's name / probability / value matches `extern.c`, and each table's probabilities sum to 100.
- For all 26 monsters, carry chance, flags, experience, level, armor and damage string match `extern.c`; the `lvl_mons` / `wand_mons` orders and the level range table match `monsters.c`.
- The experience table `e_levels` and the level thresholds, the armor classes `a_class`, the weapon damage table (`weapons.c init_dam`), the strength modifier tables (`fight.c`) and the ring food cost table (`rings.c`) match.
- The syllable table (147 entries), colours (27), stones (26, with values), woods (33) and metals (22) match `init.c`.

The tables in `core/tables.py` were compared the same way against `extern.c`, `init.c` and `monsters.c`, and match.
