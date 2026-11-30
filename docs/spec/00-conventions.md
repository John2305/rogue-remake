# 00 Shared conventions: coordinates, map cells, symbols, flags, constants

> Sources: `rogue.h`, `extern.c`, `extern.h`. This file is the shared vocabulary of the other spec files.
> All numbers are copied verbatim from the source. Octal constants (starting with `0`) are also given in hexadecimal.

## 1. Screen and coordinates

| Item | Value | Source |
|---|---|---|
| Screen | 80 columns x 24 lines (`NUMCOLS`=80, `NUMLINES`=24) | `rogue.h` |
| Line 0 | Message line | `io.c msg()` |
| Line 23 (`STATLINE`) | Status line | `io.c status()` |
| Usable map lines | y = 1..22 (`y > 0 && y < NUMLINES-1`) | `misc.c look()`, `chase.c diag_ok()`, etc. |
| Usable map columns | x = 0..79 | as above |

- The coordinate type is `coord {x, y}`; source function arguments are almost always in **(y, x)** order. This spec writes `(y, x)`.
- The map array is `places[MAXLINES*MAXCOLS]` (32x80), indexed by `(x << 5) + y`, i.e. **stored by column**. An implementation may use any container, but wherever a rule "iterates over the whole map" it must use the loop order written in the source (given in the pseudo-code in each place).

## 2. Map cell PLACE

Each cell has three fields (`rogue.h` `PLACE`):

| Field | Meaning |
|---|---|
| `p_ch` | The cell's map character (terrain or the character of an object on the floor; **never a monster or the player**) |
| `p_flags` | Flags, see below |
| `p_monst` | The monster standing on the cell (null if none) |

`p_flags` (`rogue.h` "Flags for level map"):

| Name | Value | Meaning |
|---|---|---|
| `F_PASS` | 0x80 | Is a passage cell (including the paths of maze rooms and the centre point of a gone room) |
| `F_SEEN` | 0x40 | Has been seen (in practice only set in `turnref()`, trap identification and magic mapping; almost never read) |
| `F_DROPPED` | 0x20 | The player dropped something here (written, never read) |
| `F_LOCKED` | 0x20 | Same value as above, unused |
| `F_REAL` | 0x10 | "What you see is what you get". **Cleared** means the cell hides something: a secret door / hidden passage / undiscovered trap |
| `F_PNUM` | 0x0f | Passage number mask (passage cells, door cells) |
| `F_TMASK` | 0x07 | Trap kind mask (room floor cells). Shares the low bits with `F_PNUM`, so traps can only be placed on room floors |

At the start of a new level every cell is `p_ch=' '`, `p_flags=F_REAL`, `p_monst=NULL` (`new_level.c new_level()`).

Three common access macros: `chat(y,x)`=p_ch, `flat(y,x)`=p_flags, `moat(y,x)`=p_monst.

`winat(y,x)`: if a monster is on the cell, returns the monster's **disguise character** `t_disguise`, otherwise `chat(y,x)`. Note that it ignores whether the player can see the monster.

## 3. Screen characters

| Character | Name | Meaning |
|---|---|---|
| `' '` | - | Solid rock / unknown |
| `\|` `-` | - | Room wall |
| `+` | `DOOR` | Door |
| `.` | `FLOOR` | Room floor |
| `#` | `PASSAGE` | Passage |
| `@` | `PLAYER` | Player |
| `^` | `TRAP` | Discovered trap |
| `%` | `STAIRS` | Stairs |
| `*` | `GOLD` | Gold |
| `!` | `POTION` | Potion |
| `?` | `SCROLL` | Scroll |
| `:` | `FOOD` | Food |
| `)` | `WEAPON` | Weapon |
| `]` | `ARMOR` | Armor |
| `,` | `AMULET` | The Amulet of Yendor |
| `=` | `RING` | Ring |
| `/` | `STICK` | Wand / staff |
| `$` | `MAGIC` | Marker shown by the potion of magic detection |
| `A`-`Z` | - | Monsters |

`step_ok(ch)` (`io.c`): returns false for `' '`, `'|'`, `'-'`; for every other character returns `!isalpha(ch)`. That is, walls, rock and any letter (monster) cannot be stepped on; everything else (floor, passage, door, trap, stairs, all object characters) can.

## 4. Room `struct room`

| Field | Meaning |
|---|---|
| `r_pos` | Top-left (corner wall) coordinate |
| `r_max` | Size (including walls), `x`=width, `y`=height |
| `r_gold` | Coordinate of the gold |
| `r_goldval` | Amount of gold (0 means no gold / already taken) |
| `r_flags` | `ISDARK`=1 dark room; `ISGONE`=2 the room does not exist (only a passage junction); `ISMAZE`=4 maze room |
| `r_nexits`, `r_exit[12]` | Number and coordinates of exits (doors). The original array has only 12 entries and no bounds check: a room with at most one door per wall cannot overflow, but the doors registered for one passage network can in theory exceed 12 (quirks Q-68) |

- `rooms[9]`: the 9 room slots of the 3x3 grid, numbered 0..8; `i%3` is the column, `i/3` the row.
- `passages[13]`: one "pseudo-room" per connected passage, indexed by passage number (1..12; 0 is never assigned). Initial value `r_flags = ISGONE|ISDARK`, **but the source has only 12 initialisers, so the 13th entry (index 12) has `r_flags` 0**, see quirks Q-07.
- `roomin(cp)` (`chase.c`): if the cell has `F_PASS`, returns `passages[flat & F_PNUM]`; otherwise returns the first room, in order 0..8, satisfying
  `r_pos.x <= x <= r_pos.x + r_max.x` and `r_pos.y <= y <= r_pos.y + r_max.y` (note that the upper bounds use `<=`, which includes one extra row and column beyond the room, see Q-16); if none matches it prints `in some bizarre place (y, x)` and returns null.
- Door cells do not have `F_PASS` (`door()` does not set it), so a door belongs to its room; but the `F_PNUM` bits of a door cell record which passage it connects to.

## 5. Creature `THING` (shared by monsters and the player)

| Field | Meaning |
|---|---|
| `t_pos` | Position |
| `t_turn` | Whether it gets to move when slowed (toggled every turn) |
| `t_type` | Monster kind letter `'A'..'Z'` |
| `t_disguise` | What it is displayed as (normally equal to `t_type`; a xeroc disguises itself as an object character) |
| `t_oldch` | The character "originally shown on screen" under it, drawn back when it leaves (display only) |
| `t_dest` | Chase target (points to a coordinate: the player's position, an object's position, or a room's `r_gold`) |
| `t_flags` | State flags, see below |
| `t_stats` | `s_str` strength, `s_exp` experience, `s_lvl` level, `s_arm` armor class, `s_hpt` current hit points, `s_dmg` damage string, `s_maxhp` maximum hit points |
| `t_room` | Room it is in |
| `t_pack` | Linked list of carried objects |

Creature flags (`rogue.h` "flags for creatures", octal / hexadecimal):

| Name | Octal | Hex | Used by | Meaning |
|---|---|---|---|---|
| `CANHUH` | 0000001 | 0x0001 | player | The next hit confuses the monster (after reading monster confusion) |
| `CANSEE` | 0000002 | 0x0002 | player | Can see invisible monsters |
| `ISBLIND` | 0000004 | 0x0004 | player | Blind |
| `ISCANC` | 0000010 | 0x0008 | monster | Special ability cancelled |
| `ISLEVIT` | 0000010 | 0x0008 | player | Levitating (same value as `ISCANC`) |
| `ISFOUND` | 0000020 | 0x0010 | monster / object | Monster: the medusa has already used her gaze on the player; object: has been picked up before |
| `ISGREED` | 0000040 | 0x0020 | monster | Greedy, goes to guard gold |
| `ISHASTE` | 0000100 | 0x0040 | both | Hasted |
| `ISTARGET` | 0000200 | 0x0080 | monster | Target of the `f`/`F` command |
| `ISHELD` | 0000400 | 0x0100 | both | Player: held by a venus flytrap; monster: held by a scroll of hold monster |
| `ISHUH` | 0001000 | 0x0200 | both | Confused |
| `ISINVIS` | 0002000 | 0x0400 | monster | Invisible |
| `ISMEAN` | 0004000 | 0x0800 | monster | Mean: may start chasing when the player comes near |
| `ISHALU` | 0004000 | 0x0800 | player | Hallucinating (same value as `ISMEAN`) |
| `ISREGEN` | 0010000 | 0x1000 | monster | Regenerates (**the flag exists but no code in the source ever reads it**, see Q-45) |
| `ISRUN` | 0020000 | 0x2000 | both | Monster: awake and moving; player: see Q-26 |
| `SEEMONST` | 0040000 | 0x4000 | player | Can detect all monsters |
| `ISFLY` | 0040000 | 0x4000 | monster | Flies (same value as `SEEMONST`) |
| `ISSLOW` | 0100000 | 0x8000 | monster | Slowed |

Implementation advice: use separate enums for the player and for monsters; there is no need to reproduce the "shared values". On every pass `command()` checks whether any of `ISSLOW|ISGREED|ISINVIS|ISREGEN|ISTARGET` is set on the player and calls `exit(1)` if so (protection against memory editing); the remake may omit this.

## 6. Object `THING` (object view)

| Field | Meaning |
|---|---|
| `o_type` | Class character (`POTION` etc., see section 3) |
| `o_which` | Kind number within the class |
| `o_pos` | Coordinate when on the floor |
| `o_count` | Count (stackable objects) |
| `o_group` | Group number (grouped weapons, e.g. a bundle of arrows); 0 means not grouped |
| `o_packch` | Pack letter `'a'..'z'` |
| `o_damage` / `o_hurldmg` | Melee / thrown damage string (e.g. `"2x4"`) |
| `o_launch` | Which weapon is needed to launch it (weapon kind number; `-1` means none needed) |
| `o_hplus` / `o_dplus` | To-hit / damage bonus |
| `o_arm` | Armor: armor class; ring: bonus; this is **the same field** as `o_charges` (wand charges) and `o_goldval` (amount of gold) |
| `o_flags` | `ISCURSED`=0x01 cursed; `ISKNOW`=0x02 player knows its details; `ISMISL`=0x04 missile; `ISMANY`=0x08 comes in groups; `ISFOUND`=0x10 has been picked up; `ISPROT`=0x20 armor is permanently protected |
| `o_label` | Name the player gave this individual object (for weapons, armor and other objects not named by kind) |

`new_item()` allocates with `calloc`, so every field starts at 0 (`o_launch`=0, `o_damage`=empty string, etc.).

Linked lists: `attach(list, item)` inserts the element at the **head**; therefore `mlist` (monsters on the level) and `lvl_obj` (objects on the level floor) are both "newest first". Every rule that iterates over these two lists (monster move order, object lookup, etc.) depends on this order.

## 7. Limits

| Constant | Value | Meaning |
|---|---|---|
| `MAXROOMS` | 9 | Room slots |
| `MAXOBJ` | 9 | Number of attempts to place an object per level |
| `MAXPACK` | 23 | Pack count limit (counting rule in `06-items.md`) |
| `MAXTRAPS` | 10 | Trap limit per level |
| `AMULETLEVEL` | 26 | Level on which the Amulet appears |
| `MAXPASS` | 13 | Number of passage pseudo-rooms |
| `BORE_LEVEL` | 50 | Maximum number of consecutive turns frozen by an ice monster; beyond that the player freezes to death |
| `MAXDAEMONS` | 20 | Number of daemon / fuse slots |
| `MAXSTR` | 1024 | String buffer |

## 8. Time constants

`spread(nm) = nm - nm/20 + rnd(nm/10)` (integer division, `misc.c`). The "Expanded" column below is the result after substitution; `rnd(0)` is always 0 and **does not consume a random number** (see `01-rng-and-init.md`).

| Constant | Definition | Expanded | Range |
|---|---|---|---|
| `BEARTIME` | `spread(3)` | 3 + rnd(0) | 3 |
| `SLEEPTIME` | `spread(5)` | 5 + rnd(0) | 5 |
| `HOLDTIME` | `spread(2)` | 2 | 2 (unused) |
| `WANDERTIME` | `spread(70)` | 67 + rnd(7) | 67..73 |
| `BEFORE` | `spread(1)` | 1 | 1 |
| `AFTER` | `spread(2)` | 2 | 2 |
| `HEALTIME` | 30 | - | `spread(30)` = 29 + rnd(3) = 29..31 |
| `HUHDURATION` | 20 | - | `spread(20)` = 19 + rnd(2) = 19..20 |
| `SEEDURATION` | 850 | - | `spread(850)` = 808 + rnd(85) = 808..892 |
| `HUNGERTIME` | 1300 | - | |
| `MORETIME` | 150 | - | |
| `STOMACHSIZE` | 2000 | - | |
| `STARVETIME` | 850 | - | |
| `BOLT_LENGTH` | 6 | - | Range of lightning / fire / cold bolts |
| `LAMPDIST` | 3 | - | "Lamp" distance, compared with the **squared distance** |

`BEFORE`/`AFTER` are both "times" and daemon type codes (values 1 and 2), see `03-time-and-turns.md`.

## 9. Distance

`dist(y1,x1,y2,x2) = (x2-x1)^2 + (y2-y1)^2` (`chase.c`, **the squared distance**). Throughout the spec "dist" always means squared distance. `dist < LAMPDIST` (<3) is equivalent to "adjacent (including diagonally) or the same cell".

## 10. Saving throw types

| Constant | Value |
|---|---|
| `VS_POISON` / `VS_PARALYZATION` / `VS_DEATH` | 0 |
| `VS_BREATH` | 2 (unused) |
| `VS_MAGIC` | 3 |

The saving throw formula is in `04-combat.md` section 6.
