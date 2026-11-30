# Quirks and suspected bugs

> This list collects what was found while reading the original Rogue 5.4.4 source: suspected bugs, quirks, inconsistencies, places that depend on undefined behaviour (UB) in C, and discrepancies between the manual and the source. Sections 8 to 13 hold additional entries, grouped by topic.
> All conclusions come from **working through the source on paper**; none of them has been checked against a running copy of the original. Entries whose chain of reasoning is particularly long are additionally marked "unconfirmed".
>
> The "Recommendation" field takes one of three values:
> - **as original**: implement the original's actual behaviour (the default).
> - **fix toggle**: follow the original by default, and provide a toggle that switches to the corrected behaviour.
> - **must specify**: the original behaviour depends on UB or can loop forever / crash, so it cannot be followed "as original"; the spec fixes one definite behaviour for each such entry.
>
> The default policy is to follow the original in every case. So wherever an entry says "fix toggle", it means "still as original by default, but a toggle is recommended".

## 1. Random numbers and initialisation

### Q-01 Signed overflow of the random seed
- **Location:** `extern.h` macro `RN`; `main.c rnd()`.
- **Original behaviour:** `seed = seed*11109+13849`, where `seed` is an `int`; on overflow it wraps as 32-bit two's complement.
- **Why it looks like a bug:** signed integer overflow is undefined behaviour in the C standard; it merely wraps on every common platform.
- **Recommendation:** as original (implement 32-bit wrapping, see spec 01 §1.1).
- **Reason:** this is the basis of "same seed, same result", and wrapping is the de facto behaviour.
- **Decision:** as original.

### Q-02 Display, messages and interface commands also consume random numbers
- **Location:** `misc.c look()`, `trip_ch()`; `daemons.c visuals()`; `fight.c hit()`, `miss()`, `set_mname()`, `fight()`, `attack()`; `init.c pick_color()`; `things.c set_order()` (the `D` command); `command.c` (the `^` command, the trap name in `search()`); `potions.c turn_see()`; `monsters.c wanderer()`; `move.c be_trapped()` (mysterious trap messages); `rip.c score()`.
- **Original behaviour:**
  1. `hit()`/`miss()`: when not `terse`, each hit / miss message picks its wording with `rnd(4)`; with `terse` it is not called (in `miss` neither); during `to_death` (`f`/`F` automatic fighting) the whole function returns at once without calling it.
  2. While hallucinating: `look()` calls `rnd(26)` for each visible adjacent monster and `rnd_thing()` for each object cell; `visuals()` draws a random number each turn for every object, staircase and monster in view, and is skipped entirely when "`after` is false" or "running with the `jump` option on"; `set_mname()`, `pick_color()` and trap names also draw random numbers.
  3. The `D` command (takes no time) shuffles once for each item class it lists, consuming 14 or 18 `rnd` calls.
  4. The message of a mysterious trap uses `rnd(11)`, and 4 of the variants another `rnd(27)`.
  5. `score()` fills empty places in the score list with `rnd`/`RN` after the game ends.
- **Why it looks like a bug:** the outcome of the game depends on display options (`terse`, `jump`) and on pure query commands; logic and interface are coupled.
- **Recommendation:** as original, but **keep these calls in the core**, and make `terse` and `jump` core configuration options (default `terse=off`, `jump=off`); item 5 is not reproduced.
- **Reason:** they must be kept to stay step for step in sync with the original for the same seed; the core has to maintain a screen buffer anyway, so keeping these calls costs little. The alternative is a fix toggle `ui_rng=off` that moves interface random numbers to a separate generator: the `D` command and message wording then no longer affect the game, which is cleaner, but the random sequence diverges from the original's.
- **Decision:** **deviate from the original**. Every random call that only affects the display and not the rules uses a separate "interface random number generator" (`ui_rng`), whose seed is derived from the game seed (derivation formula in spec 01 §1.5). Calls moved to the interface generator: the wording `rnd(4)` in `hit()`/`miss()`; while hallucinating, `rnd(26)` in `look()`, `rnd_thing()` in `trip_ch()`, every call in `visuals()`, `rnd(26)` in `turn_see()`, `rnd(26)` for the standout display in `wanderer()`, `rnd(26)` in `fight()` when a xeroc is unmasked, `rnd(26)` in `set_mname()`, `rnd(27)` in `pick_color()`, and the trap name `rnd(8)` of the `^` command and `search()`; the `set_order()` shuffle of the `D` command; `rnd(11)` and the colour `rnd(27)` of the mysterious trap message. Item 5 (`score()`) is not reproduced. The random sequence used by the game rules is therefore unaffected by display options such as `terse` and `jump` and by pure query commands; the xeroc's disguise `rnd_thing()` (`new_monster`) does affect the rules (`winat`/`step_ok`) and stays on the game generator. Reason: the remake cannot be compared seed by seed against a running original anyway, and the same seed must give the same game with graphics and headless, so that replays match.

### Q-03 Unspecified evaluation order of food use by two rings
- **Location:** `daemons.c stomach()`: `ring_eat(LEFT) + ring_eat(RIGHT) + 1 - amulet`.
- **Original behaviour:** either `ring_eat` call may call `rnd`; C does not specify the order in which the operands of an addition are evaluated, so the result depends on the compiler.
- **Why it looks like a bug:** relies on unspecified behaviour.
- **Recommendation:** must specify: left hand first, then right.
- **Reason:** common compilers mostly evaluate such an expression left to right; it only makes a difference when the player wears a ring that uses food with some probability on each hand. Unconfirmed (deciding it would require checking specific compiled code).
- **Decision:** must specify; left hand first, then right.

### Q-04 Scroll names may have trailing spaces, and still consume random numbers once over length
- **Location:** `init.c init_names()`.
- **Original behaviour:** once the name exceeds 40 characters in total, only the syllable loop of the current word is left; every later word still draws its syllable count and one syllable (discarded at once) and appends a space, and at the end only one space is removed.
- **Why it looks like a bug:** the length check was presumably meant to "stop generating".
- **Recommendation:** as original.
- **Reason:** it affects the random sequence and must be followed; trailing spaces only affect the display.
- **Decision:** as original.

## 2. Dungeon generation

### Q-05 Several traps can land on the same cell; their kinds are ORed together
- **Location:** `new_level.c new_level()`, the trap placement loop.
- **Original behaviour:** a hidden trap cell's `p_ch` is still `'.'`, so a later trap may pick it again and execute `flags |= rnd(8)`, e.g. arrow (1) | sleeping gas (2) = bear trap (3). The actual number of traps can therefore be lower than `ntraps`.
- **Why it looks like a bug:** cells that already hold a trap should be avoided.
- **Recommendation:** as original.
- **Reason:** small impact, and changing it would alter the random number consumption.
- **Decision:** as original.

### Q-06 Trap placement loops forever on a level with only maze rooms; traps never appear in mazes or passages
- **Location:** as above, `do ... while (chat(...) != FLOOR)`.
- **Original behaviour:** in a maze room `find_floor` finds a passage cell, which the outer condition rejects, so it retries; if every room that is not gone is a maze, it never ends.
- **Why it looks like a bug:** missing exit condition (a source comment admits that trap numbers and passage numbers share bits, so traps cannot be put in passages).
- **Recommendation:** must specify: add a check: if the level has no ordinary room at all, place no traps.
- **Reason:** extremely unlikely (6 to 9 rooms would all have to roll the 1/15), but the core must not hang.
- **Decision:** must specify; if the level has no ordinary room (not a maze, not gone), no traps are placed (the `rnd` for the number of traps is not called; the `rnd(10) < level` check is still made).

### Q-07 The 13th entry of `passages[]` is not initialised to "dark, gone"
- **Location:** `extern.c`: `struct room passages[MAXPASS]` (`MAXPASS`=13) has only 12 initialisers.
- **Original behaviour:** `passages[12].r_flags == 0` (the others are `ISGONE|ISDARK`). When a level has exactly 12 mutually disconnected passages, passage 12 is treated as a "lit, existing room": `cansee`/`see_monst` return true for its more distant cells, and every `ISGONE`/`ISDARK` check in `drain()`, the wand of light, `floor_ch()`, `leave_room()` etc. takes the room branch (its extent is (0,0) with size 0, so `enter_room` draws nothing).
- **Why it looks like a bug:** one initialiser line is missing.
- **Recommendation:** as original (initialise the flags of `passages[12]` to 0). A fix toggle `fix_passage12` can be added.
- **Reason:** 12 mutually disconnected passages require all 12 edges to be connected with no two passages crossing, which is rare; following the original costs nothing.
- **Decision:** as original (`passages[12].r_flags = 0`), with fix toggle `fix_passage12` (default off; when on, the entry is initialised to `ISGONE|ISDARK`).

### Q-08 Stairs, the player and monsters can land on a hidden trap cell
- **Location:** `new_level.c new_level()`; `rooms.c find_floor()`.
- **Original behaviour:** a hidden trap cell looks like ordinary floor, and `find_floor` does not exclude it. If the stairs land on it, the cell's character becomes `%` while `F_REAL` stays cleared, and the trap can never be triggered or found by searching. A player who starts the level on a hidden trap does not trigger it; only walking off and back on triggers it.
- **Why it looks like a bug:** traps are placed before the stairs, but there is no exclusion check.
- **Recommendation:** as original.
- **Reason:** harmless, and changing it would affect the random sequence.
- **Decision:** as original.
- **Note:** objects can land on a hidden trap too (`fall` / `fallpos` and `drop` only look at the map character `'.'`). While an object lies on it, the trap does not trigger (stepping there, `winat` gives the object character), cannot be found by searching (`search` only accepts `'.'`), and does not show on magic mapping; once the object is picked up, the map character goes back to `'.'` and the trap works normally. The remake follows the original.

### Q-09 The treasure room does not check whether `find_floor` succeeded when placing objects
- **Location:** `new_level.c treas_room()`.
- **Original behaviour:** `find_floor(rp, &mp, 20, FALSE)` returns false when 20 attempts find no empty floor, but the code still puts the object on the last random cell `mp`: in an ordinary room it lands on another object / gold (the map character is overwritten, and the one below becomes a "ghost" object, invisible but still in `lvl_obj`); in a maze room it may end up in a rock cell (for which `roomin()` later reports `in some bizarre place`).
- **Why it looks like a bug:** the return value is ignored.
- **Recommendation:** as original; a fix toggle `fix_treasure_overlap` can be added (no place found, no object).
- **Reason:** this happens fairly often in treasure rooms that are small (a 2x2 room gets up to 4 objects plus gold). Following the original requires handling "several objects on one cell" correctly: `find_obj` takes the one nearer the front of `lvl_obj`; a covered object is not displayed after the one above it is picked up.
- **Decision:** as original, with fix toggle `fix_treasure_overlap` (default off; when on, an object is not placed if `find_floor` fails: the object is still generated, to keep the random sequence, but it is not put on the floor).

### Q-10 Several problems with maze rooms
- **Location:** `rooms.c do_maze()`, `dig()`, `accnt_maze()`; `passages.c conn()`.
- **Original behaviour:**
  1. `accnt_maze()` never increments `nexits`, and nothing reads `maze[][]`: dead code.
  2. `dig()` uses the bounds `> Maxy`/`> Maxx`; a maze in the top row (`r_pos.y=1`, `r_max.y=6`) digs into line 7, one line beyond the room's nominal extent.
  3. When a top-row maze is the start of a downward passage, `conn()` requires the start to be on line `r_pos.y + r_max.y - 1 = 6` with `F_PASS`, but this line is an "odd offset line" of the maze, where only the vertical connections are passage cells, and the random x only takes offsets 1..23. If all vertical connections happen to lie in the columns at offset 0 or 24, the `do...while` loops forever.
- **Why it looks like a bug:** 1 is leftover code; 2 and 3 are inconsistent special handling of the top row.
- **Recommendation:** 1 not implemented; 2 as original; 3 must specify: loop as in the original, but if that line has no passage cell in the selectable range, choose from the whole line (offsets 0..24) instead. **Unconfirmed** (point 3 is worked out on paper).
- **Reason:** 3 is very unlikely but not impossible, and the core must not hang.
- **Decision:** 1 not implemented; 2 as original; 3 must specify, as recommended: when the start is a maze room and that line has no `F_PASS` cell in the range `r_pos.x+1 .. r_pos.x+r_max.x-2`, draw `spos.x = r_pos.x + rnd(r_max.x)` (the whole line, offsets 0..24) in a loop instead; when the range does contain a passage cell, every draw matches the original.

### Q-11 Gold and monsters in a maze room belong to the "passage", not to the maze room
- **Location:** `rooms.c do_rooms()`; `chase.c roomin()`; `monsters.c wake_monster()`; `pack.c pick_up()`.
- **Original behaviour:** a maze room rolls for gold and monsters as usual, and `r_goldval`/`r_gold` are recorded in the maze's entry in `rooms[]`; but every cell of a maze is a passage cell, so `roomin()` returns a `passages[]` pseudo-room (whose `r_goldval` is always 0). Result: orcs in a maze do not guard gold (`rer->r_goldval == 0` -> they go straight for the player); when the player picks up gold in a maze, it is the passage pseudo-room's `r_goldval` that is cleared; a maze room can also be chosen as the treasure room (together with Q-09).
- **Why it looks like a bug:** maze rooms were added later, and the two representations of room membership were never unified.
- **Recommendation:** as original.
- **Reason:** a literal translation of the pseudo-code reproduces this naturally. (Also: each pair of adjacent rooms is connected at most once, so each wall has at most one door, and doors never coincide.)
- **Decision:** as original.

### Q-12 Hidden passage cells can appear inside mazes and at passage corners; the "connectivity problem" message is unreachable
- **Location:** `passages.c putpass()`, `conn()`.
- **Original behaviour:** `putpass` rolls the hidden chance independently for each passage cell, including maze cells and the centre point of gone rooms. A hidden cell cuts the passage and must be found by searching before it can be passed; when `putpass` runs twice on the same cell, the cell can end up "displayed as `#` but with `F_REAL` cleared". The warning at the end of `conn()` never fires for valid input.
- **Why it looks like a bug:** hidden cells in a maze make it locally disconnected, which can cut the stairs or the player's starting point off in an area that can only be reached by searching.
- **Recommendation:** as original.
- **Reason:** this is part of the original's difficulty: a dead end may be a hidden passage.
- **Decision:** as original.

### Q-13 From level 26 down the Amulet is generated on every level, and generated again after it is dropped
- **Location:** `new_level.c put_things()`; `things.c drop()`; `pack.c add_pack()`.
- **Original behaviour:** with `level >= 26 && !amulet`, one Amulet is placed on every level. `amulet` is a "has picked up the Amulet" flag, **not** "the Amulet is in the pack": it is set only on pickup (`pack.c add_pack()`) and cleared only when the Amulet is dropped with `d` (`things.c drop()`); throwing it (`t`) or having it stolen by a nymph does **not** clear it. After dropping the Amulet and changing level (downwards), the new level generates another one; several can be held at once (each is worth 1000 on winning). After it is thrown or stolen the flag remains, and every place that checks the flag still treats the player as carrying it: no new Amulet is generated deeper down (`new_level.c`), the levels above get no new objects / gold on the way back (`new_level.c`, `rooms.c`), food use is 1 lower per turn (`daemons.c stomach()`), the player can go up (`command.c u_level()`; reaching the surface wins), and the death record says "killed with Amulet" (`rip.c`).
- **Why it looks like a bug:** the Amulet should be unique.
- **Recommendation:** as original.
- **Reason:** it does not affect normal play.
- **Decision:** as original.

### Q-14 Going up with the Amulet, the levels above are freshly generated at random
- **Location:** `command.c u_level()`; `new_level.c`.
- **Original behaviour:** old levels are not saved. On the way back each level is generated anew, without objects or gold, and monsters carry nothing; the stairs are in new places too.
- **Why it looks like a bug:** not a bug but a design decision (from an era of limited memory). Listed because it is counter-intuitive: the way back cannot rely on the old maps.
- **Recommendation:** as original.
- **Decision:** as original.

### Q-15 The `no_food` food guarantee "hijacks" any object generation
- **Location:** `things.c new_thing()`; `new_level.c new_level()`.
- **Original behaviour:** `no_food` goes up by 1 on each level; once it is > 3, the next `new_thing()` (whether a floor object, a treasure room object or an object carried by a monster) is always food. If no object at all is generated for several levels in a row, the count keeps growing.
- **Why it looks like a bug:** food in a monster's pack may never reach the player, so the guarantee can come to nothing.
- **Recommendation:** as original.
- **Decision:** as original.

### Q-16 `roomin()` covers one more row and column than the room
- **Location:** `chase.c roomin()`: `cp->x <= rp->r_pos.x + rp->r_max.x` (should be `<`).
- **Original behaviour:** the row / column just outside the room's right wall and bottom wall (cells that are not passages) also count as inside the room.
- **Why it looks like a bug:** off-by-one error.
- **Recommendation:** as original.
- **Reason:** these cells are rock and normally hold nothing; it only affects misplaced objects such as those of Q-09. Copying the comparison is enough.
- **Decision:** as original.

## 3. Turns, commands and states

### Q-17 Taking the stairs takes no time
- **Location:** `command.c`: `when '>': after = FALSE; d_level();`
- **Original behaviour:** after a level change the AFTER phase is not run: no digestion, no healing, timers do not advance, and the monsters of the new level do not move first.
- **Why it looks like a bug:** changing level is a real action.
- **Recommendation:** as original.
- **Decision:** as original.

### Q-18 The potion of haste self takes no time; drinking another while hasted makes the player faint and lose the haste
- **Location:** `potions.c quaff()` (`P_HASTE`: `after = FALSE`); `misc.c add_haste()`.
- **Original behaviour:** see spec 03 §3.1. The faint duration `rnd(8)` can be 0; in that case the player does not faint, but the player's `ISRUN` has already been cleared and is never set again (it is only set when `no_command` goes from positive to 0), which in turn triggers Q-26.
- **Why it looks like a bug:** the intent of `after = FALSE` is unclear; clearing and restoring `ISRUN` are not paired.
- **Recommendation:** as original.
- **Decision:** as original.

### Q-19 Inconsistent time cost of failed commands
- **Location:** `command.c`, `pack.c get_item()`, `armor.c`, `rings.c`, `potions.c`, `scrolls.c`, `weapons.c`, `things.c`, `move.c`.
- **Original behaviour** (examples): with an empty pack, every command that selects an item takes time; drinking / reading / eating / putting on an item "of the wrong class" takes time, but `z` with something other than a wand selected does not; `W` while already wearing armor takes no time, but selecting something that is not armor does; `w` while the current weapon is cursed takes time, selecting armor does not; `,` with nothing underfoot also takes time; ESC at the hand prompt of `P`/`R` takes time; when confused, a random "stay in place" takes no time (it can be retried endlessly while consuming random numbers); a wand with 0 charges takes time.
- **Why it looks like a bug:** every `after = FALSE` was written by hand, one by one, with no common rule.
- **Recommendation:** as original (per the table in spec 08 §2.1).
- **Reason:** players can exploit or avoid it; it is part of the feel of the original.
- **Decision:** as original.

### Q-20 The `kamikaze` flag is not reset reliably
- **Location:** `command.c` (`'F'`: sets `kamikaze = TRUE` and falls through to `'f'`); it is reset in `fight.c attack()`, `remove_mon()`, `chase.c do_chase()`.
- **Original behaviour:** if after pressing `F` the direction is cancelled, there is no monster in that direction, or the diagonal is not allowed, `kamikaze` stays true; a later `f` then also "fights to the death" and does not stop at low hit points. It is only cleared when some automatic fight is interrupted by a monster other than the target, or when the target is removed.
- **Why it looks like a bug:** it is set before the target is confirmed.
- **Recommendation:** as original; a fix toggle `fix_kamikaze` can be added (reset when `F` fails).
- **Reason:** there is a real risk (`f` may not stop as expected), so a toggle is worthwhile.
- **Decision:** as original, with fix toggle `fix_kamikaze` (default off).

### Q-21 `f`/`F` at a monster that cannot be reached diagonally does nothing, silently, and takes time
- **Location:** `command.c`: `else if (diag_ok(&hero, &delta))`, with no `else`.
- **Original behaviour:** when the monster is on a diagonal cell across a wall corner, the command does nothing and says nothing, but uses up a turn.
- **Why it looks like a bug:** missing else branch.
- **Recommendation:** as original.
- **Decision:** as original.

### Q-22 While held by a venus flytrap, moving onto a hidden trap cell bypasses the "held" check
- **Location:** `move.c do_move()`: `if (!(fl & F_REAL) && ch == FLOOR) {...} else if (on(player, ISHELD) && ch != 'F')`.
- **Original behaviour:** the "held" check hangs on the `else` of the "hidden trap" check. When the target cell is a hidden trap (and the player is not levitating), `ISHELD` is not checked: the player walks there as usual and triggers the trap, but the `ISHELD` flag stays. Also, the check uses the displayed character `'F'`: while held, the player can attack any cell displayed as `F`, but no other monster.
- **Why it looks like a bug:** the `else if` structure is plainly an oversight.
- **Recommendation:** as original.
- **Decision:** as original.

### Q-23 Potion of monster detection: drinking another one ends it early; it is never identified automatically
- **Location:** `potions.c quaff()` (`P_MFIND`).
- **Original behaviour:** each potion registers a new 20-turn `turn_see(TRUE)` fuse instead of extending the existing one. The first one to expire clears `SEEMONST`, so the later potion ends early; when the remaining fuse expires it clears it again (harmless). The duration is a fixed 20 and does not go through `spread`. Also, `P_MFIND` has no path to `oi_know = TRUE`: even when monsters clearly appear on screen the potion is not identified, and the player can only name it.
- **Why it looks like a bug:** the other status potions use "extend" logic; the identification was forgotten.
- **Recommendation:** as original; a fix toggle `fix_mfind` can be added.
- **Decision:** as original, with fix toggle `fix_mfind` (default off).

### Q-24 The ring and the potion of see invisible interfere with each other
- **Location:** `potions.c do_pot()`, `daemons.c unsee()`, `things.c dropcheck()`, `rings.c ring_on()`.
- **Original behaviour:** the two share one `CANSEE` flag. (1) If the potion expires while the ring is worn, `unsee()` clears the flag, and the ring has no effect from then on (until it is removed and put on again). (2) If the ring is removed while the potion is active, `dropcheck` calls `unsee()` and `extinguish(unsee)`, and the potion's effect is gone too. (3) Drinking the potion while wearing the ring: `do_pot` sees that the flag is already set and only calls `lengthen(unsee)`, but there is no fuse at that point, so the potion has no effect (though it still cures blindness).
- **Why it looks like a bug:** one boolean flag serves two sources.
- **Recommendation:** as original; a fix toggle `fix_seeinvis` can be added.
- **Decision:** as original, with fix toggle `fix_seeinvis` (default off).

### Q-25 The ring of regeneration disables natural healing
- **Location:** `daemons.c doctor()`.
- **Original behaviour:** the ring adds 1 hit point each turn -> the hit points changed -> `quiet = 0`. So the condition "natural healing after N quiet turns" is never met. Net effect: one ring always gives 1 point per turn; for a high-level player, putting it on can even slow down healing (from level 8 up, natural healing is otherwise 1..(lv-7) points every 3 turns).
- **Why it looks like a bug:** the ring's healing should not reset the quiet counter.
- **Recommendation:** as original; a fix toggle `fix_regen` can be added.
- **Decision:** as original, with fix toggle `fix_regen` (default off).

### Q-58 Inconsistent kind of the wandering monster fuse
- **Location:** `main.c` (`fuse(swander, 0, WANDERTIME, AFTER)`); `daemons.c rollwand()` (`fuse(swander, 0, WANDERTIME, BEFORE)`).
- **Original behaviour:** the first one is an AFTER fuse, all later ones are BEFORE fuses. The difference is only half a turn.
- **Recommendation:** as original.
- **Decision:** as original.

### Q-61 Commands that take no time also cause a wake check
- **Location:** `command.c command()`: `look(TRUE)` is at the start of the `while (ntimes--)` loop body, and commands that take no time go through the loop once more via `ntimes++`.
- **Original behaviour:** after every command that takes no time (looking at the inventory, `D`, `/`, a wrong key...) and before the next key is read, adjacent sleeping monsters get another `rnd(3)` (a mean monster wakes with probability 2/3). Standing next to a sleeping monster and looking at the inventory again and again will "look" it awake, and advances the random numbers.
- **Why it looks like a bug:** commands that take no time should have no consequences in the game.
- **Recommendation:** as original; a fix toggle `fix_free_look` can be added.
- **Reason:** the same kind of question as Q-02: whether to stay "step for step in sync with the original".
- **Decision:** as original (a `look(TRUE)` still follows each command that takes no time), no toggle.

## 4. Combat

### Q-26 The player's `ISRUN` is not set at the start: monsters almost always get +4 to hit
- **Location:** `fight.c roll_em()`: `if (!on(*thdef, ISRUN)) hplus += 4;`; `init.c init_player()` does not set `ISRUN` on the player.
- **Original behaviour:** the rule is meant as "+4 against a target that is asleep / held". For the player, `ISRUN` is only set when `no_command` goes from positive to 0 ("you can move again"), and it is cleared by the sleeping gas trap / scroll of sleep, the ice monster, haste overdose and **a change of hunger state**. So from the start of the game until the player first wakes from sleep, and after every time the player becomes hungry, every monster gets +4 (i.e. +20%) to hit the player.
- **Why it looks like a bug:** the player is awake but treated as "not moving".
- **Recommendation:** as original; provide a fix toggle `fix_player_isrun` (set at the start, and treated as unset only while `no_command > 0`).
- **Reason:** this is the entry with the largest effect on difficulty: the actual feel of the original is "monsters hit rather often", and following the original gives the Rogue that players know.
- **Decision:** as original, with fix toggle `fix_player_isrun` (default off); Q-62 shares this toggle.

### Q-62 The player never gets "+4 against a sleeping monster"
- **Location:** `fight.c fight()`: first `runto(mp)` (sets `ISRUN` on the target), then `roll_em()`.
- **Original behaviour:** the target is marked awake before the roll, so the +4 condition never holds.
- **Why it looks like a bug:** the order is reversed; together with Q-26, the rule only benefits monsters.
- **Recommendation:** as original; it can share the toggle with Q-26 (the fix records whether the target was awake before `runto`).
- **Decision:** as original, sharing fix toggle `fix_player_isrun` with Q-26 (default off).

### Q-27 A level drained by a wraith comes back at the next level check
- **Location:** `fight.c attack()`: `pstats.s_exp = e_levels[pstats.s_lvl-1]+1;` (`s_lvl` has already been decremented at this point).
- **Original behaviour:** drained from level L to L-1, the experience is set to `e_levels[L-2]+1`, which is exactly the threshold of **level L** plus 1. Any later `check_level()` (killing any monster, eating food that tastes awful) raises the level back to L and adds 1d10 to the maximum hit points. Net effect: one drain = maximum hit points -1d10 +1d10, and experience back to the start of the current level. The correct index would be `s_lvl-2`.
- **Why it looks like a bug:** off-by-one index. The same expression is correct in `raise_level()` for "up one level" and was copied here.
- **Recommendation:** as original; provide a fix toggle `fix_wraith_drain`.
- **Reason:** this clearly weakens the wraith.
- **Decision:** as original, with fix toggle `fix_wraith_drain` (default off).

### Q-28 The venus flytrap's damage logic
- **Location:** `fight.c attack()`, `killed()`; `monsters.c new_monster()`; `wizard.c teleport()`; `extern.c`.
- **Original behaviour:**
  1. On a hit, `sprintf` rewrites the damage string in the **global monster table**, but every monster copies its damage string to itself when it is created, so the one currently holding the player always keeps its initial `%%%x0` (0 damage). The rewrite only affects flytraps created afterwards (which start out with `Nx1`).
  2. Actual hit point loss: a hit always costs exactly 1 point (the code does `--pstats.s_hpt` directly); a miss costs `vf_hit` points (the number of hits so far): a miss hurts more than a hit.
  3. `vf_hit` and the table's damage string are only reset when a flytrap is killed or on "teleport". Falling through a trapdoor / changing level while held: `ISHELD` is cleared but `vf_hit` is not, so the next flytrap's first miss costs `vf_hit` points.
  4. A source comment says `%%%` is there to keep the compiler from merging the string with others, because "the program writes over it"; the length written does not exceed the buffer (`s_dmg[13]`).
- **Why it looks like a bug:** in early versions monsters shared the table data; when that was changed to a copy per monster, this logic was not updated.
- **Recommendation:** as original (implement the actual behaviour described above; keep the table's damage string as mutable core state). A fix toggle `fix_flytrap` can be added.
- **Decision:** as original, with fix toggle `fix_flytrap` (default off).

### Q-29 Arrow and dart traps use the player's "bare" armor class
- **Location:** `move.c be_trapped()`: `swing(pstats.s_lvl - 1, pstats.s_arm, 1)`.
- **Original behaviour:** `pstats.s_arm` is always 10, regardless of the armor worn or the rings on the hands. And the player's level is used as the attacker's level: the higher the level, the easier the player is to hit. At level 1 the arrow hits with `(0+10+1)/20 = 55%`, the dart with `(2+10+1)/20 = 65%`; at level 10 the arrow is already at 100%.
- **Why it looks like a bug:** the actual armor should be used; and the level works in the wrong direction.
- **Recommendation:** as original.
- **Decision:** as original.

### Q-30 Magic missile: always misses bare-handed; with something in hand it adds that item's bonuses
- **Location:** `sticks.c do_zap()` (`WS_MISSILE`); `fight.c roll_em()`.
- **Original behaviour:** `bolt` is a static object whose `o_damage` is never assigned (empty string); `if (cur_weapon != NULL) bolt.o_launch = cur_weapon->o_which;`. With something in hand the condition "fired from a launcher" holds -> damage `1x4`+1, plus the to-hit / damage bonuses of the item in hand (including negative ones). Bare-handed the condition fails and `o_launch >= 0` -> the empty `o_damage` is used -> no attack is rolled at all -> `you missed` is shown (the charge is still used up).
- **Why it looks like a bug:** "anything in hand" is treated as the missile's launcher; the bare-handed branch falls through.
- **Recommendation:** as original; a fix toggle `fix_magic_missile` can be added (always `1x4`+1, no bonuses added).
- **Decision:** as original, with fix toggle `fix_magic_missile` (default off).

### Q-31 The temporary weapon object of bolts (lightning / fire / cold / dragon flame) has uninitialised fields
- **Location:** `sticks.c fire_bolt()`: the local variable `THING bolt` only sets `o_type`, `o_which`, `o_hurldmg`, `o_hplus`, `o_dplus`.
- **Original behaviour:** `roll_em()` reads `bolt.o_flags`, `bolt.o_launch` and `bolt.o_damage`, which are garbage on the stack: UB. Following the code: if the garbage happens to make "`ISMISL` and the kind of the item in hand equals `o_launch`" true, `6x6` is used plus the bonuses of the item in hand; otherwise, if `o_launch < 0`, `6x6` is used; otherwise the garbage `o_damage` is used (most likely it parses to no attack at all -> no damage, shown as a miss).
- **Why it looks like a bug:** missing initialisation; the author obviously intended `6x6`.
- **Recommendation:** must specify: resolve with `o_hurldmg = "6x6"`, +100 to hit, and no launcher bonuses (equivalent to `o_launch = -1`, `o_flags = 0`).
- **Reason:** garbage values cannot be reproduced. Bolts that sometimes "do no damage" to monsters when the original runs on a real machine may well come from this.
- **Decision:** must specify; resolve with `o_hurldmg = "6x6"`, +100 to hit, and no launcher bonuses (equivalent to `o_launch = -1`, `o_flags = 0`).

### Q-32 The leftover `'M'` check in `fire_bolt`
- **Location:** `sticks.c fire_bolt()`: `else if (ch != 'M' || tp->t_disguise == 'M')`.
- **Original behaviour:** the condition is always true.
- **Why it looks like a bug:** in early versions the disguised monster (the mimic) was `M`, and the intent was "no message when the bolt passes a disguised mimic". Now the disguised monster is the xeroc (`X`) and `M` is the medusa, so the check has lost its meaning: a bolt passing a disguised xeroc shows `the bolt whizzes past the xeroc`, revealing its identity (but not ending the disguise).
- **Recommendation:** as original.
- **Decision:** as original.

### Q-65 Monsters burned by dragon flame after it passes the player count as the player's attack
- **Location:** `sticks.c fire_bolt()` -> `hit_monster()` -> `fight()`.
- **Original behaviour:** bolt damage to monsters always goes through `fight(...)` with the player as the attacker: the player's strength modifier is used, the target is set to chase the player, the experience for a kill goes to the player, and `the flame hits ...` is shown.
- **Recommendation:** as original.
- **Decision:** as original.

### Q-33 Equipment in use can be thrown; the `is_current` check is dead code
- **Location:** `weapons.c missile()`: `if (!dropcheck(obj) || is_current(obj)) return;`.
- **Original behaviour:** `dropcheck()` first takes off an uncursed item in use and returns true, so the following `is_current()` is always false. So the weapon in hand, the armor worn (costing an extra turn) and rings on the hands can be thrown directly. For a stack of grouped weapons (such as a bundle of darts in hand): one is thrown, and the rest stay in the pack but are no longer wielded.
- **Why it looks like a bug:** the two checks are in the wrong order.
- **Recommendation:** as original.
- **Decision:** as original.

### Q-34 The message for an object vanishing on landing looks up any object in the weapon name table
- **Location:** `weapons.c fall()`: `weap_info[obj->o_which].oi_name`.
- **Original behaviour:** when a thrown object that is not a weapon (a potion, a scroll, etc.) finds no place to land, its `o_which` is looked up in the weapon name table: indices 0..8 give some weapon name, 9 is a null pointer, and 10 and above are out of bounds (there are 18 kinds of scroll): UB.
- **Why it looks like a bug:** it assumes that whatever is thrown is a weapon.
- **Recommendation:** must specify: weapons use the weapon name; other objects use their class name (`potion`, `scroll`, etc.).
- **Reason:** it only affects the text of one message.
- **Decision:** must specify; weapons use the weapon name; other objects use their class name (`potion`, `scroll`, etc.).

### Q-35 Damage when wielding / throwing an object that is not a weapon
- **Location:** `fight.c roll_em()`; `things.c new_thing()`; `init.c init_player()`.
- **Original behaviour:** see spec 06 §7.4. An object with `0x0` does 0 + the strength damage modifier on a hit (+1 at strength 16); the starting food (empty damage string) never hits when thrown; food found later (`0x0`) can hit.
- **Recommendation:** as original.
- **Decision:** as original.

### Q-36 Charges of the wand of drain life, and wands with 0 charges
- **Location:** `sticks.c do_zap()`.
- **Original behaviour:** using a wand of drain life with fewer than 2 hit points: a message, then a direct `return`; no charge is used, but time is taken. With no monsters in the room: `you have a tingling feeling`, the charge is still used up, and **the hit points are not halved**. Any wand with 0 charges: `nothing happens`, and it takes time.
- **Recommendation:** as original.
- **Decision:** as original.

## 5. Monsters

### Q-37 A monster may step onto the player's cell (unconfirmed)
- **Location:** `chase.c chase()`, `do_chase()`.
- **Original behaviour** (worked out on paper): when `chase()` picks the cell to step to, it does not exclude the player's cell (the player is not in `moat`, and `winat` returns the terrain character under the player). When the monster's target is not the player (an orc going to guard gold, a monster that carries items going to pick one up, a monster heading for a door) and the player happens to stand on "the adjacent cell nearest the target": `chase()` returns FALSE (because `ch_ret == hero`), `do_chase()` finds `this != hero` and does not attack, and finally `relocate(th, &ch_ret)` moves the monster onto the player's cell. From then on the two overlap: `moat(hero)` is that monster, and its `t_oldch` is recorded as `@`; the player cannot attack it by moving; on its next step it carries on towards its target, and after it leaves, a false `@` may be left behind. The same applies when a confused monster steps onto the player's cell at random while its target is not the player. A worse variant: when the target is an object in the same room as the monster, the `this == *t_dest` branch holds, and the monster **picks up the object from a distance** (the object vanishes from the floor into its pack) and stands on the player's cell.
- **Why it looks like a bug:** the return value of `chase()` conflates "reached the target" with "the next step is the player", and `do_chase()` only handles the former.
- **Recommendation:** as original; provide a fix toggle `fix_monster_overlap` (when the target is not the player, exclude the player's cell when choosing a step).
- **Reason:** an orc guarding gold is a common sight on the early levels, and the overlap makes the front end show an abnormal state; but it really is part of the original's behaviour. Worked out on paper, not verified by running it.
- **Decision:** implement the original logic, neither provoking nor preventing the overlap (no toggle). The core must not crash when two creatures share a cell, and writes a log entry (seed, turn, position).
- **Note:** randomized testing (1500 games) found 3 overlaps. (1) One was exactly the case worked out above: an orc going to guard gold, the player in the way on the nearest step, and the orc stepping onto the player's cell (seed 2003, turn 1). (2) Two were a different case not covered above: a phantom (which moves at random on 20% of its steps) stepping at random onto a **disguised xeroc**: `chase()` skips xerocs, but the random move `rndmove()` only checks `step_ok(winat())`, and a disguised xeroc shows as an object character, so `step_ok` is true (the same goes for bats and confused monsters). From then on `moat` of that cell points to the newcomer, while the xeroc is still in `mlist` but no longer on the map pointer (it cannot be attacked, still acts, and reappears on the map once it moves). The remake keeps these states as in the original and only writes an `overlap` log entry; there were no crashes.

### Q-38 A monster changing rooms should pick a new target, but the condition never holds
- **Location:** `chase.c relocate()`: first `th->t_room = roomin(new_loc)`, then `oroom = th->t_room`, then `if (oroom != th->t_room)`.
- **Original behaviour:** `find_dest()` is never called during movement. A monster's target is only updated by `runto()` and after it picks up an object.
- **Why it looks like a bug:** `oroom` should be saved before the update.
- **Recommendation:** as original; a fix toggle `fix_relocate_dest` can be added.
- **Reason:** with the fix, the monsters that carry items (C, D, G, J, M, N, O, T, V, X, Y) would turn aside to pick up objects more often, which changes their behaviour and the random number consumption.
- **Decision:** as original, with fix toggle `fix_relocate_dest` (default off).

### Q-39 The inner loop of `find_dest()` overwrites its own parameter
- **Location:** `chase.c find_dest()`: `for (tp = mlist; tp != NULL; tp = next(tp)) if (tp->t_dest == &obj->o_pos) break;`.
- **Original behaviour:** the check "is some monster already after this object" reuses the variable `tp`. If there is one (the loop breaks early), `tp` becomes that monster, and the "same room" check for the following objects uses that monster's room.
- **Why it looks like a bug:** variable reuse.
- **Recommendation:** as original (implement literally).
- **Decision:** as original.

### Q-40 The static variable `this` in `do_chase()` may keep the previous monster's value
- **Location:** `chase.c do_chase()`: `static coord this;`.
- **Original behaviour:** when the monster and its target are not in the same "room" and the passage the monster is in has no registered exits (a passage that only connects to mazes / gone rooms, `r_nexits == 0`), the loop does not run, `this` keeps the coordinates left by the previous call, and the monster walks towards that unrelated position.
- **Why it looks like a bug:** uninitialised (relies on a leftover static value).
- **Recommendation:** as original (`this` is persistent core state, initially (0,0)).
- **Reason:** a literal implementation reproduces it deterministically.
- **Decision:** as original.

### Q-41 Orcs guard the gold of "the room the player is in"
- **Location:** `monsters.c wake_monster()`: `tp->t_dest = &proom->r_gold`.
- **Original behaviour:** it uses `proom` rather than the orc's own room. Usually the two are the same (the orc is woken when the player enters the room); but when the player sees the orc through a door from a passage, `proom` is the passage (no gold) -> the orc goes straight for the player. Also, an orc that reaches the gold does not pick it up but stops on it and "falls asleep" (spec 05 §5.1).
- **Recommendation:** as original.
- **Decision:** as original.

### Q-42 A nymph steals one item from a stack: use after free
- **Location:** `fight.c attack()` (`'N'`): `leave_pack(steal, FALSE, FALSE); ... discard(steal);`.
- **Original behaviour:** when the stolen item is a stack (potions / scrolls with a count > 1, or a group of enchanted weapons), `leave_pack` only decreases the count by 1 and returns the same object, **which is still in the pack's linked list**, and `discard()` then frees it, leaving a dangling pointer in the pack (UB). The message shows the count after the decrease (e.g. stealing 1 of 3 potions shows `she stole 2 pink potions!`). On a real machine the freed memory is usually not overwritten until the next `calloc`, at which point that pack entry turns into garbage or the list is cut short.
- **Why it looks like a bug:** `leave_pack(steal, TRUE, FALSE)` should be used to take out a copy.
- **Recommendation:** must specify; two candidates:
  - (a) "steal one": the count goes down by 1, the rest stays in the pack, and the message shows the count after the decrease, as in the original;
  - (b) "steal the whole stack": the whole stack is removed from the pack, and the message shows the count after the decrease.
  (a) is recommended.
- **Reason:** UB cannot be reproduced. (a) is closest to the literal intent of the code (the meaning of `leave_pack` is to take one).
- **Decision:** must specify; option (a) "steal one": the count goes down by 1, the rest stays in the pack, and the message shows the count after the decrease, as in the original.

### Q-43 Several oddities in the gold a leprechaun drops on death
- **Location:** `fight.c killed()` (`'L'`).
- **Original behaviour:** (1) `fallpos()` runs unconditionally and its result is written into the **room structure's `r_gold`** (if the leprechaun is in a passage, into the passage pseudo-room), overwriting the coordinates of the gold already in the room (orcs will walk to these new coordinates). (2) Gold is only dropped if `level >= max_level`. (3) If the **saving throw succeeds** the amount is 5 portions, if it fails only 1 (the opposite of stealing, where a failed save loses 4 more portions). (4) Where the pile actually lands is decided by another roll in `remove_mon -> fall()`, unrelated to the coordinates of (1); picking it up clears the `r_goldval` of the room the player is in.
- **Why it looks like a bug:** `r_gold` is used as a temporary variable.
- **Recommendation:** as original.
- **Decision:** as original.

### Q-44 The wand of polymorph resets the target completely
- **Location:** `sticks.c do_zap()` (`WS_POLYMORPH`).
- **Original behaviour:** `new_monster()` resets all flags: the new monster is **asleep** (unless the player wears a ring of aggravate monster), and any haste / slow / confusion / cancellation / `ISTARGET` is gone; all 26 kinds are equally likely, regardless of the level (a dragon can appear on level 1); `t_dest` keeps its old value; the pack is kept. Polymorphing the target of `f`/`F` does not end `to_death`: the player keeps attacking the new monster automatically (it has no `ISTARGET`, and this only ends once it strikes back).
- **Recommendation:** as original.
- **Decision:** as original.

### Q-45 The `ISREGEN` flag is never read: monsters do not regenerate
- **Location:** `extern.c` (G, T, V have this flag); nothing in the source reads it.
- **Original behaviour:** there is no code for monster regeneration at all.
- **Why it looks like a bug:** the feature was removed in some version, or never finished.
- **Recommendation:** as original (no regeneration).
- **Decision:** as original.

### Q-46 The disguised xeroc
- **Location:** `weapons.c do_motion()`; `sticks.c do_zap()`; `scrolls.c` (`S_CREATE`); `potions.c turn_see()`; `rooms.c enter_room()`.
- **Original behaviour:**
  1. Thrown objects and wands that "look for a target along a direction" test `step_ok(winat())`, so a xeroc disguised as an object character is not an obstacle: thrown objects fly past it, and wand effects pass through it and hit whatever is behind it.
  2. Scroll of create monster: if the `winat` of an adjacent cell is `?`, it executes `find_obj(y, x)->o_which`. If that is a xeroc disguised as a scroll and there is no object on that cell, `find_obj` returns a null pointer -> crash (UB).
  3. Monster detection shows the real kind `X` (`turn_see` uses `t_type`), while `enter_room`, on entering a lit room with detection active, highlights the disguise character: inconsistent.
  4. A xeroc disguised as stairs `%`: when the player steps onto it, it attacks and reveals itself.
- **Recommendation:** 1, 3, 4 as original; 2 must specify: when `find_obj` is null, treat the cell as "not a scroll of scare monster", so it is a candidate.
- **Decision:** 1, 3, 4 as original; 2 must specify, as recommended: when `find_obj` is null, treat the cell as "not a scroll of scare monster", so it is a candidate.

### Q-47 The medusa's gaze is used only once, and requires her to be awake already
- **Location:** `monsters.c wake_monster()`.
- **Original behaviour:** the condition includes `on(*tp, ISRUN)` and `!on(*tp, ISFOUND)`. Each medusa gazes only once in her life (whether or not the player saves); it is only checked at the moments when `wake_monster` is called (entering / leaving a room, adjacency); in a passage (`proom` is always dark) she must be adjacent; a blind or hallucinating player is immune, and this does not use up her one chance.
- **Recommendation:** as original.
- **Decision:** as original.

### Q-48 The scroll of hold monster has no time limit
- **Location:** `scrolls.c` (`S_HOLD`); `chase.c runners()`; `monsters.c wake_monster()`.
- **Original behaviour:** a held monster has `ISRUN` cleared and `ISHELD` set; it does not act and is not woken by the player coming near, until `runto()` is called on it (when it is attacked, aggravated, grazed by a wand, etc.). The constant `HOLDTIME` exists but is unused. Only **awake** monsters are held (sleeping ones are unaffected and can wake up later as usual).
- **Recommendation:** as original.
- **Decision:** as original.

## 6. Items and the pack

### Q-49 Picking something up with an empty pack does not remove it from the floor
- **Location:** `pack.c add_pack()`: `if (pack == NULL) { pack = obj; ... }`; this branch does not call `pack_room()` (the code that unlinks the object from `lvl_obj` and restores the floor character is in `pack_room()`).
- **Original behaviour:** the object hangs on the `lvl_obj` list and on the pack list at the same time (the two share the same pair of next / prev pointers), so the pack list is in effect joined to the rest of the floor object list; the map cell still shows the object character: memory corruption (a logic error at the level of UB).
- **Why it looks like a bug:** a missing branch. It is triggered by picking something up after the pack has been emptied completely (it starts with 5 items, all of which must be dropped / thrown / used up).
- **Recommendation:** must specify: with an empty pack, "remove from the floor" is performed as well.
- **Reason:** crossed linked lists cannot be reproduced in any meaningful way.
- **Decision:** must specify; with an empty pack, "remove from the floor" is performed as well.

### Q-63 When a picked-up object merges into an existing stack, monsters targeting it are left with a dangling target
- **Location:** `pack.c add_pack()`: after merging, `discard(obj); obj = op;`, and the subsequent `if (op->t_dest == &obj->o_pos)` compares against the address of the item in the pack.
- **Original behaviour:** monsters targeting the picked-up object are not switched to chasing the player; their `t_dest` points to freed memory (UB). On a real machine it most likely still reads the old coordinates; when the monster gets there, `do_chase` finds no match in `lvl_obj`, and the monster stops and falls asleep.
- **Recommendation:** must specify: when merging, also switch these monsters' target to the player (as in the case without merging).
- **Decision:** must specify; when merging into an existing stack, the monsters targeting the picked-up object also have their target switched to the player (as in the case without merging).

### Q-50 The way pack capacity is counted is not intuitive
- **Location:** `pack.c pack_room()`, `leave_pack()`, `add_pack()`.
- **Original behaviour:** the limit of 23 applies to the `inpack` count: potions / scrolls / food count 1 **each** (10 potions of the same kind take 10 places but only 1 letter); a bundle of arrows counts 1. So the pack holds at most 23 "units", and the letters never run out.
- **Why it looks like a bug:** it is not a bug but a rule that is easy to implement wrongly.
- **Recommendation:** as original.
- **Decision:** as original.

### Q-51 Drinking / reading / eating one of "the stack in hand" unwields it
- **Location:** `potions.c quaff()`, `scrolls.c read_scroll()`, `misc.c eat()`: `if (obj == cur_weapon) cur_weapon = NULL;`.
- **Original behaviour:** even if some of the stack remains, the player is now empty-handed.
- **Recommendation:** as original.
- **Decision:** as original.

### Q-52 The dagger's flags are written `ISMISL|ISMISL`
- **Location:** `weapons.c init_dam[]`.
- **Original behaviour:** this equals `ISMISL`. The dagger lacks `ISMANY`, but `init_weapon()` handles daggers separately and still generates them in groups (2..5). The `ISMANY` flag is not read anywhere else, so there is no practical difference.
- **Recommendation:** as original.
- **Decision:** as original.

### Q-53 Inconsistent responses to some "useless uses"
- **Location:** `scrolls.c`.
- **Original behaviour:** reading enchant armor with no armor worn: no message at all; reading protect armor (with no armor), enchant weapon with no weapon in hand, or hold monster when nothing is held: `you feel a strange sense of loss`. Reading scare monster: only a message about laughter, and the scroll is used up.
- **Recommendation:** as original.
- **Decision:** as original.

### Q-54 No (base) food use while carrying the Amulet
- **Location:** `daemons.c stomach()`: `... + 1 - amulet`.
- **Original behaviour:** when `amulet` is true the base use per turn is 0, leaving only the rings' use; with a ring of slow digestion `food_left` even goes up (there is no upper limit check, so it can exceed 2000).
- **Why it looks like a bug:** it may be deliberate (on the way back the player need not worry about food, since no more objects are generated), but it is written like an afterthought.
- **Recommendation:** as original.
- **Decision:** as original.

### Q-55 Side effects of the healing potions
- **Location:** `potions.c quaff()`.
- **Original behaviour:** the potions of healing, extra healing and see invisible all call `sight()`, curing blindness; extra healing and poison also call `come_down()`, ending hallucination (poison only when no ring of sustain strength is worn). Healing beyond the maximum raises the maximum hit points by 1 (extra healing by 1 or 2) and heals fully.
- **Recommendation:** as original. (Listed because the manual does not mention it.)
- **Decision:** as original.

### Q-56 The status line's `Arm` does not include rings of protection
- **Location:** `io.c status()`.
- **Original behaviour:** it shows `10 - cur_armor.o_arm` (0 with no armor), while the actual defence also subtracts the bonus of rings of protection.
- **Recommendation:** as original.
- **Decision:** as original.

### Q-57 Oddities of the final valuation formula on winning
- **Location:** `rip.c total_winner()`.
- **Original behaviour:** weapon value = base value x (3 x (to-hit + damage bonus) + count); negative bonuses can make it negative (it is then clamped to 0); a bundle of 30 +0 arrows is worth 30, a single +1 arrow 4. Armor = base + (9 - armor class) x 100 + 10 x enchantment. A ring with a bonus is worth a fixed 10 if the bonus is <= 0. Unidentified potions / scrolls / rings / wands are halved. Weapons and armor are not halved when unidentified.
- **Recommendation:** as original.
- **Decision:** as original.

### Q-64 Drinking raise level at level 21 drops the player back to level 1
- **Location:** `potions.c raise_level()`: `e_levels[pstats.s_lvl-1] + 1`, `e_levels[20] == 0`.
- **Original behaviour:** the experience becomes 1, and `check_level()` sets the level to 1 (hit points unchanged).
- **Why it looks like a bug:** the sentinel at the end of the table is treated as data.
- **Recommendation:** as original.
- **Reason:** level 21 requires 8 million experience points and cannot be reached in practice.
- **Decision:** as original.

### Q-66 Small flaws in the articles and format of object names
- **Location:** `things.c inv_name()`, `nameit()`.
- **Original behaviour:** for a single weapon with known bonuses, the article is chosen by the first letter of the weapon name: `An +0,+0 arrow`. Armor has no article. Gold is `N Gold pieces` (capital G). An identified wand is written `A staff of light [12 charges](oaken)`, with no space before the parenthesis.
- **Recommendation:** as original (message texts copied verbatim).
- **Decision:** as original.

## 7. Display and miscellaneous

### Q-60 Magic mapping and bolts overwrite screen content that should not change
- **Location:** `scrolls.c` (`S_MAP`); `sticks.c fire_bolt()`.
- **Original behaviour:** without monster detection, magic mapping draws the passage / door / wall cells where monsters stand directly as terrain, covering the monster letters on screen (the monsters are still there and reappear when they next move). After a bolt ends, every cell it passed is redrawn with the **map character** `chat()`: monster letters along the way are erased; floor and objects in dark rooms that the player cannot see are drawn; hidden trap cells are drawn as `.`.
- **Recommendation:** as original (the screen buffer is updated literally).
- **Decision:** as original.

### Q-67 `proom` lags one step behind in passages
- **Location:** `move.c do_move()`: `case PASSAGE: proom = roomin(&hero);` (the position before the move).
- **Original behaviour:** in a passage / maze, each step sets `proom` to the passage of the **cell being left**. Two passages with different numbers only meet through a door, so this usually makes no difference; a source comment explains that this is meant for mazes.
- **Recommendation:** as original.
- **Decision:** as original.

### Q-59 Discrepancies between the manual and the source
- **Location:** `rogue.me.in` / `rogue.doc.in` / `rogue.html.in` compared with the source.
- **Differences** (the source prevails):
  1. The manual says `f` fights until one side dies; in the source, `f` stops once the player's hit points are no higher than the largest single hit taken in this fight, and only `F` fights to the death. The manual does not list `F` or `a` (repeat the last command).
  2. The manual says most commands can be preceded by a count; the source only allows the ones listed in spec 08 §2.2.
  3. The manual says a search is quite likely to find nothing; in the source the chances are 1/5 for doors, 1/3 for passages and 1/2 for traps (per attempt, per cell).
  4. At the end of section 7.2 the manual describes wearing / taking off armor as "The commands to use weapons are W and T" (a typo); section 7.4 describes drinking potions as "The command to use a scroll is q" (a typo).
  5. The manual says a saved game is restored with `rogue -r`; that option is handled in `save.c restore()` (outside the scope of this spec).
  6. The manual's armor table agrees with `a_class` (10 - class); the status line example `Arm: 4` agrees with the starting +1 ring mail. No numeric conflicts were found.
  7. Rules the manual does not mention: the values of the hunger stages, food use by rings, healing potions curing blindness, the use of the scroll of scare monster on the floor, etc.; the source prevails.
- **Recommendation:** follow the source throughout.
- **Decision:** follow the source throughout.

## 8. Additional entries: dungeon generation and the status line

### Q-68 The passage exit table `r_exit[12]` can in theory overflow
- **Location:** `rogue.h struct room` (`coord r_exit[12]`); `passages.c numpass()`, `door()`.
- **Original behaviour:** `numpass()` registers every door on a connected passage as an exit of `passages[pnum]`, with no upper bound check. One passage network can connect to many doors through gone rooms (several passages meeting at one point) and crossing passages; beyond 12 the writes overrun `r_exit[12]` and overwrite fields such as `r_pos`/`r_max` of the next `passages[]` entry (UB). A room itself has at most one door per wall and cannot overflow.
- **Why it looks like a bug:** missing bounds check. It needs 7 or more passages merging into one network, which is extremely rare (it did not occur in 5 seeds x 26 levels of testing).
- **Recommendation:** must specify: the exit table has no upper limit (exits are appended as usual, without overwriting any other data), and a log entry `exit_overflow` is written.
- **In the remake:** implemented as recommended (`core/passages.py _add_exit`).
- **Decision:** must specify; as recommended.

### Q-69 The status line's redraw cache
- **Location:** `io.c status()`.
- **Original behaviour:** the status line is only redrawn when one of Hp, Exp, Gold, armor, Str, Level or the hunger state changes; changing only `max_hp` or the highest strength reached does not trigger a redraw (the old value is shown until some other value changes). The width of the Hp field, `hpwidth`, is only recomputed when "the Hp last shown != the current max_hp". On a level change, `new_level()` clears the screen, status line included, and the redraw is triggered by the change of `level`.
- **Why it looks like a bug:** the cache condition is incomplete; it only affects the display.
- **Recommendation:** as original (line 23 of the core's screen buffer is updated literally; `PlayerView.status` reports the values actually shown on screen).
- **In the remake:** implemented as in the original (`core/io.py status()`).
- **Decision:** as original.

### Q-70 Other theoretical infinite loops during generation
- **Location:** `new_level.c new_level()` (placing traps, stairs and the player), `put_things()`; `rooms.c find_floor()` (unlimited attempts when `limit = 0`).
- **Original behaviour:** besides Q-06, the trap loop also needs empty floor `.` inside an ordinary room: if every ordinary room is filled with gold, objects and stairs (e.g. only one 2x2 ordinary room is left and the rest are mazes / gone rooms), it loops forever as well. Placing the stairs, objects and the player with `find_floor(NULL, ..., 0, ...)` would also loop forever if no room had a suitable cell, but maze rooms always have plenty of passage cells and ordinary rooms at least 4 cells, so they cannot all be filled in practice.
- **Recommendation:** must specify: before placing a trap, check whether any ordinary room still has a `.` inside; if not, give up on the remaining traps (no random numbers consumed; when there is empty floor, every draw matches the original), and write a log entry `no_trap_floor`. The cases of the stairs / objects / player are not handled (they cannot occur).
- **In the remake:** the trap check is implemented as recommended (`core/new_level.py _has_free_floor`).
- **Decision:** must specify; as recommended.

## 9. Additional entries: commands, map edges and wandering monsters

### Q-71 Out-of-bounds access beyond the left and right edges of the map
- **Location:** `command.c search()` (the 3x3 loop does not check the x bounds), `^` and `f`/`F` in `command.c` (after adding `delta` to `hero` they call `chat()` / `moat()` directly), `weapons.c do_motion()` (a thrown object flies on until `!step_ok`), `weapons.c fallpos()`.
- **Original behaviour:** `places[]` is stored by column (index `(x << 5) + y`) with 8 extra rows allocated in y, so accesses at y = 0 and 23 fall inside the array (blank, `F_REAL`); but **at x = -1 or x = 80 they go past the start or the end of the array** (UB). The player can stand at x = 0: a maze room in the left column has its `r_pos.x` set to 0, with maze cells at offsets 0, 2, ... (spec 02 §2.4). Searching there, using `^`/`f`/`t` towards the left, or a thrown object flying out of the left edge along a maze passage in the left column, all read outside the array.
- **Recommendation:** must specify: outside the map counts as "rock `' '`, `F_REAL`, no monster": searching skips it, `^` answers `no trap there`, `f` answers `no monster there`, and a thrown object stops beyond the edge (then `fall()` runs as usual, landing only on floor / passage inside the map).
- **In the remake:** implemented as recommended (`GameState.chat_s / flat_s / moat_s / winat_s`).
- **Decision:** must specify; as recommended.

### Q-72 `Ctrl-P` uses the previous message as a printf format string
- **Location:** `command.c`: `when CTRL('P'): after = FALSE; msg(huh);`.
- **Original behaviour:** the first argument of `msg()` is a format string. When the previous message contains `%` (which can only come from a name the player gave an item), `Ctrl-P` interprets it as a format specifier and reads arguments that do not exist (UB), displaying garbage.
- **Recommendation:** must specify: display the previous message literally.
- **Similar places:** `msg(inv_name(obj, FALSE))` of the scroll of identify (`wizard.c whatis()`), `msg(prbuf)` of the potion of see invisible (the message contains the fruit name option), and `msg(choose_str(...))` in `do_pot()`: when a name the player gave an item, or the fruit name, contains `%`, these are UB too. The remake displays them all literally.
- **In the remake:** implemented as recommended.
- **Decision:** must specify; as recommended.

### Q-73 Infinite loop when a wandering monster finds no place to appear
- **Location:** `monsters.c wanderer()`: `do { find_floor(NULL, &cp, FALSE, TRUE); } while (roomin(&cp) == proom);`.
- **Original behaviour:** the chosen cell must not be in the player's room. If every room other than the player's is filled with monsters (or has no cell that can be stepped on), the loop never ends. In normal play this is almost impossible (monsters move about and get killed), but there is no exit condition at all. It was observed in randomized testing with monsters held stationary: in one game that stayed on level 26 for several thousand turns, wandering monsters filled every room and this loop was hit.
- **Recommendation:** must specify: draw in a loop as in the original; after 1000 consecutive draws in the player's room, do a full check: if there really is no suitable cell outside the player's room, give up on this wandering monster (log entry `no_wander_spot`); otherwise keep drawing as in the original. While free cells exist, the random sequence matches the original draw for draw.
- **In the remake:** implemented as recommended (`core/monsters.py wanderer`).
- **Decision:** must specify; as recommended.
- **Note:** the 1000-draw check above only covers "every draw lands in the player's room". If **no** room (the player's included) has any cell left where a monster can be placed, `find_floor(NULL, ..., 0, TRUE)` itself never finds one and never returns, and the outer check is never reached (the original loops forever here too). The remake gives this one search a very high attempt limit, `WANDER_FIND_LIMIT` = 100000: each attempt consumes exactly the same random numbers as without a limit, and only when the limit is used up is this wandering monster given up (also with log entry `no_wander_spot`). As long as a single cell is left, the chance of hitting it in one draw is at least about 1 in 1000 (at most 9 rooms with at most about 120 inner cells each), so the chance of missing it 100000 times is below e^-90; the random number consumption of a normal game is therefore identical, draw for draw, to that of an unlimited search (checked by comparing the two generators and the state hash step by step over 200 games of random key presses, and by replaying 952 game recordings: no differences). Test: `tests/test_combat.py TestWandererSaturated` (every room is filled by hand).
- **Similar places (recorded, not changed):** teleportation (`wizard.c teleport()`) and the wand of teleport away (`sticks.c`) also use `find_floor(NULL, ..., 0, TRUE)` and likewise loop forever when every room is full; these are not handled.

## 10. Additional entries: combat and monsters

### Q-74 The "next" monster is removed during the monster turn loop
- **Location:** `chase.c runners()`: `next = next(tp)` is saved first, then `move_monst(tp)` runs.
- **Original behaviour:** if, while the current monster acts, **the saved one** is removed (e.g. a dragon's flame passes the player and kills the monster after it in the list; `killed()` -> `discard()` frees the memory), the loop goes on to read `l_next` of a freed structure (UB). Other removed monsters (not `next`) have already been unlinked from the list and are naturally skipped.
- **Recommendation:** must specify: the loop follows the order of `mlist` at its start and skips monsters that were removed before their turn came (consistent with the original's behaviour for removed monsters other than `next`); monsters added during the loop (inserted at the head) do not act this turn (as in the original).
- **In the remake:** implemented as recommended (`core/chase.py runners`).
- **Decision:** must specify; as recommended.

### Meaning of the fix toggle `fix_flytrap` (Q-28)
- With the toggle on: after a hit, `sprintf("%dx1", ++vf_hit)` is written into the damage string of **the flytrap that is holding the player** (instead of the global monster table); everything else (a hit costs exactly 1 more point, a miss costs `vf_hit` points) is as in the original. Default off = the global table is rewritten as in the original.

## 11. Additional entries: items

### Q-75 The target array `drainee[40]` of the wand of drain life has no bounds check
- **Location:** `sticks.c drain()`: `static THING *drainee[40]`; the loop `*dp++ = mp` does not check the count, and writes one more `*dp = NULL` at the end.
- **Original behaviour:** with more than 39 monsters in the same room (or at the adjacent doorways, in a passage) the array overflows (UB). Almost impossible in normal play (a treasure room has at most a dozen or so).
- **Recommendation:** must specify: no upper limit; all targets are collected in `mlist` order.
- **In the remake:** implemented as recommended.
- **Decision:** must specify; as recommended.

### Meaning of the fix toggles for Q-23, Q-24 and Q-30
- `fix_mfind` (Q-23): if a monster detection timer already exists, it is extended by 20 turns instead (no second one is registered); if drinking the potion actually reveals monsters that could not be seen, the potion of monster detection is identified.
- `fix_seeinvis` (Q-24): potion and ring are tracked separately: if the ring of see invisible is still worn when the potion expires, the effect remains; removing the ring while the potion is active does not affect the potion; drinking the potion while wearing the ring still registers the potion's own timer.
- `fix_magic_missile` (Q-30): magic missile always resolves as `1x4` with +1 damage, without the bonuses of the item in hand (and it can also hit bare-handed).

### Note: aborting multi-turn commands at `--More--`
- In the original, ESC at `--More--` does **not** abort `f`/`F` automatic fighting (`msg_esc`): `msg_esc` is only set in `pack.c inventory()` (the slow inventory style), and during automatic fighting, running and counted repeats, ESC at `--More--` is discarded by `wait_for(' ')`. The actual way to abort a multi-turn command in the original is Ctrl-C at `--More--` (in raw mode `readchar()` reads it as character 3 -> `quit()` -> answering `n` sets `count = 0; to_death = FALSE`). The remake follows the source.

## 12. Deliberate deviations from the original

### Q-76 Name input accepts only ASCII (deviation from the original)
- **Location:** `options.c get_str()`: `if (... || !isprint(c))`: characters that are not accepted only ring the bell; the original's terminal input is single-byte, and `isprint` only accepts `' '..'~'`.
- **Original behaviour:** naming (the `c` command, naming after use with `call_it`) and the name / fruit / save file name in the `o` command accept ASCII only.
- **In the remake:** names can also be typed in Chinese and other non-ASCII scripts. When `GameOptions.unicode_input` (default True) is true, get_str also accepts characters with `ord(c) > 0x7f` for which `str.isprintable()` holds. The length limit `MAXINP` = 50 is **measured in display width**: full-width characters such as CJK ideographs (Unicode East Asian Width W / F) count 2, everything else counts 1 (`core/io.py disp_width`); with ASCII only this is exactly the original's byte count. The note box of the interface layer also measures display width (limit 60). Names only affect the display (`o_label`, `oi_guess`, character name, fruit name, save file name), never any check or random number. Recordings still store every key (the JSON holds UTF-8 text).
- **Recordings without the option:** a recording that has no `unicode_input` entry is read back with False (ASCII only), so its replay is unchanged; the same seed + the same input give the same result.
- The interface layer only enables the input method while the small naming box or the note box is open. In the English interface, names containing Chinese characters are drawn with the Chinese pixel font.
- This is a deliberate deviation, listed here for reference.

### Q-77 The timed event slots run out
- **Location:** `daemon.c d_slot()`; `potions.c`, potion of monster detection: `fuse(turn_see, TRUE, HUHDURATION, AFTER)`.
- **Original behaviour:** daemons and fuses share 20 slots. Each potion of monster detection **registers a new** 20-turn fuse (rather than `lengthen`); with the 4 permanent daemons, drinking about 16 of them within 20 turns fills the slots; `d_slot()` returns NULL, and `fuse()` dereferences the null pointer and crashes.
- **Why it looks like a bug:** the number of slots is fixed, and the caller does not check the return value.
- **In the remake** (`core/daemon.py d_slot`): when no slot is free, a log entry (`daemon_overflow`) is written and this one registration is dropped (the closest to the original intent: no crash, everything else as usual). In real play this is extremely unlikely (it takes a dozen or more potions of monster detection, all drunk within 20 turns). Spec 03 §2 accordingly says that a normal game almost never fills the table, but that it is not impossible.
- **Decision:** must specify; no crash, a log entry, and this one registration is dropped. Players are not warned about it in the manual or in hints.

## 13. Further fidelity notes

### Q-78 Armor stolen by a nymph during the turn it is being put on
- **Location:** `armor.c wear()`: `waste_time(); obj->o_flags |= ISKNOW; sp = inv_name(obj, TRUE); cur_armor = obj;`; the nymph branch of `fight.c attack()`: `leave_pack(steal, FALSE, FALSE); ... discard(steal);`.
- **Original behaviour:** putting on armor costs an extra turn (`waste_time()` runs the daemons and fuses once, and monsters act there). At that point the selected armor is not yet `cur_armor`, so a nymph stealing something treats it as a candidate (only items currently worn or wielded are excluded). Once it is stolen, `discard()` frees this armor, and `wear()` then goes on to set flags on the freed pointer, get its name and store it in `cur_armor`: **undefined behaviour** (use after free). The actual result depends on the memory allocator: the game may report the armor as worn, with the defence computed from whatever values are left in that memory, or something worse may happen.
- **Why the original cannot be followed:** there is no definite original result to follow; a literal port produces the contradictory state "the armor has been stolen, yet is still worn and still counts for defence".
- **In the remake** (must specify): after `waste_time()`, check whether the armor is still in the pack (by object identity). If it is not, it counts as not put on: the identified flag is not set, "you are now wearing ..." is not shown, and it does not become the current armor; the turn is still used up (the time has passed). All the player sees is the nymph's "She stole ...!" message.
- **Reason:** this is the closest to the original intent: the original means "put on this armor from the pack", and armor that is no longer there cannot be put on; no random numbers are consumed, and every other case matches the original step for step.
- **Impact:** only games in which the nymph steals the armor during the very turn it is being put on behave differently from a literal port (`core/armor.py wear()`, test `tests/test_items.py TestNymph.test_armor_stolen_while_putting_on`).

## Appendix A: entries by recommendation

| Category | Entries |
|---|---|
| Must specify (UB / infinite loop, the original cannot be followed) | Q-03, Q-06, Q-10(3), Q-31, Q-34, Q-42, Q-46(2), Q-49, Q-63, Q-77, Q-78 |
| Large impact, worth an explicit choice (default: as original) | Q-02, Q-26 (with Q-62), Q-27, Q-37, Q-61 |
| Fix toggle recommended (default: as original) | Q-07, Q-09, Q-20, Q-23, Q-24, Q-25, Q-28, Q-30, Q-38 |
| All others | As original, no toggle |

Unconfirmed (a long chain of reasoning on paper; to be verified against a running copy of the original): Q-03, Q-10(3), Q-37.

## Appendix B: summary of decisions

The **Decision** line under each entry is authoritative; this table only summarises them.

| Decision | Entries |
|---|---|
| **Deviation from the original**: random calls that only affect the display use a separate interface random number generator `ui_rng` (its seed derived from the game seed, spec 01 §1.5) | Q-02 |
| **Deviation from the original**: names also accept non-ASCII characters (`unicode_input`) | Q-76 |
| As original + fix toggle (default off), large impact | Q-26/Q-62 `fix_player_isrun`, Q-27 `fix_wraith_drain` |
| As original + fix toggle (default off) | Q-07 `fix_passage12`, Q-09 `fix_treasure_overlap`, Q-20 `fix_kamikaze`, Q-23 `fix_mfind`, Q-24 `fix_seeinvis`, Q-25 `fix_regen`, Q-28 `fix_flytrap`, Q-30 `fix_magic_missile`, Q-38 `fix_relocate_dest` |
| Original logic, neither provoked nor prevented; when two creatures share a cell, no crash, and a log entry (seed, turn, position) | Q-37 |
| As original | Q-61 |
| Must specify, the spec's recommendation adopted | Q-03, Q-06, Q-10(3), Q-31, Q-34, Q-42 (option a), Q-46(2), Q-49, Q-63 |
| As original (no toggle) | all other entries |

Also: the 24x80 screen buffer is part of the game state (the player's map memory) and lives in the core; it does not count as screen I/O.

Section 8 (Q-68 to Q-70): Q-68 and Q-70 are "must specify" entries and follow their recommendations; Q-69 follows the original.

Section 9 (Q-71 to Q-73): "must specify" entries; each follows its recommendation.

Section 10 (Q-74): a "must specify" entry that follows its recommendation; the section also defines the meaning of the `fix_flytrap` toggle. The randomized test statistics for Q-37 are in the note under Q-37.

Section 11 (Q-75): a "must specify" entry that follows its recommendation; the section also defines the meaning of the `fix_mfind`, `fix_seeinvis` and `fix_magic_missile` toggles (all default off).

Sections 12 and 13: Q-76 is a deliberate deviation; Q-77 and Q-78 are "must specify" entries.
