# 08 Player interface and visible information

> Sources: `command.c`, `move.c`, `misc.c` (`look`, `trip_ch`, `erase_lamp`, `show_floor`, `get_dir`), `rooms.c` (`enter_room`, `leave_room`), `chase.c` (`see_monst`, `cansee`, `set_oldch`, `relocate`), `io.c` (`msg`, `status`), `pack.c` (`get_item`, `inventory`), `potions.c` (`turn_see`, `invis_on`, `seen_stairs`), `daemons.c` (`visuals`, `come_down`), `fight.c` (`set_mname`), `options.c`, `extern.c` (`helpstr`).

## 1. Screen model

The original keeps "the map the player has seen and remembers" directly in the curses screen: there is no separate "explored" array; **whatever is on the screen is what the player remembers**. The remake's core must maintain an equivalent 24x80 character buffer (called "the screen" below), plus a "reverse video" attribute for each cell (used for monster detection).

| Row | Contents |
|---|---|
| 0 | Message line |
| 1..22 | Map |
| 23 | Status line |

- The screen is cleared on entering a new level.
- Every "draw ... on the screen" in the rules writes to this buffer; `look()`, `enter_room()` etc. update it according to the rules; cells that are not updated keep their old contents (that is, "memory", which may be stale).
- A monster's `t_oldch` records "the screen character that was originally under it", and is drawn back when the monster leaves or disappears. It affects only the display, not the rules.
- There is also a temporary overlay window (the original's `hw`) used for the inventory, help, magic detection and food detection; when it is closed the screen is restored, and it does not become part of the memory.

Text-mode output is simply this buffer, output as it is.

## 2. Commands

### 2.1 Command table

The "Time" column: 1 = takes one action; 0 = takes no time (`after = FALSE`). Failure cases are noted separately.

| Key | Effect | Time |
|---|---|---|
| `h` `j` `k` `l` `y` `u` `b` `n` | Move one cell left / down / up / right / up-left / up-right / down-left / down-right; if the target cell holds a monster, attack it (section 3) | 1; 0 when bumping into a wall / for an illegal diagonal / when staying in place while confused |
| `H` `J` `K` `L` `Y` `U` `B` `N` | Run in that direction (section 3.3) | 1 per step |
| `Ctrl`+the eight keys above | Run until next to "something interesting" (section 3.3); when blind, the same as uppercase | 1 per step |
| `f`+direction | Attack the monster in that direction until one side is near death (spec 04 §10) | 1 per blow; 0 with no target / when cancelled |
| `F`+direction | Same, but fight until one side dies | Same |
| `t`+direction | Throw an object (spec 04 §4) | 1; 0 when cancelled |
| `m`+direction | Move without picking up the object underfoot | As for moving |
| `z`+direction | Use a wand / staff (spec 06 §6.2) | 1; 0 when cancelled or the object chosen is not a wand |
| `^`+direction | Name the kind of an adjacent trap (section 5.5) | 0 |
| `s` | Search the 8 neighbouring cells for secret doors / hidden passages / traps (section 4.8) | 1 |
| `>` | Go down (must stand on `%`; not while levitating): `level++`, generate a new level. Otherwise `I see no way down` | 0 (Q-17) |
| `<` | Go up (must stand on `%` and carry the Amulet; spec 07 §5.1). Otherwise `I see no way up` / `your way is magically blocked` | 0 |
| `.` | Rest for one turn | 1 |
| `,` | Pick up the object underfoot; if there is none, `there is nothing here to pick up` | 1 (also 1 when there is no object) |
| `i` | Inventory | 0 |
| `I` | Look at a single object | 0 |
| `q` | Quaff a potion | 1; 0 for a potion of haste self; 0 when cancelled |
| `r` | Read a scroll | 1; 0 when cancelled |
| `e` | Eat food | 1; 0 when cancelled |
| `w` | Wield a weapon | 1; 0 when cancelled / armor chosen / an object already in use chosen |
| `W` | Wear armor | 2 (including `waste_time`); 0 when already wearing armor; 1 when the object chosen is not armor; 0 when cancelled |
| `T` | Take armor off | 2; 0 when not wearing any; 1 when it is cursed |
| `P` | Put on a ring | 1; 0 when the object selection is cancelled |
| `R` | Remove a ring | 1 |
| `d` | Drop an object | 1; 0 when the cell underfoot is not bare floor / when cancelled |
| `c` | Name an object | 0 |
| `a` | Repeat the last command (section 2.4) | Depends on the command repeated |
| `)` `]` `=` | Show the current weapon / armor / rings | 0 |
| `@` | Show the status line contents on the message line | 0 |
| `D` | List of discovered objects (the original consumes random numbers; the remake uses `ui_rng`, Q-02) | 0 |
| `o` | View / set options | 0 |
| `?` | Help | 0 |
| `/` | Ask what a character on the screen means (uppercase letters give the monster name) | 0 |
| `Ctrl-R` | Redraw the screen | 0 |
| `Ctrl-P` | Repeat the last message | 0 |
| `ESC` | Cancel a prefix / count | 0 |
| `S` | Save the game | 0 |
| `Q` | Quit (spec 07 §6) | 0 |
| `!` | Shell escape (not needed in the remake) | 0 |
| `v` | Version: `version 5.4.4. (mctesq was here)` | 0 |
| Space | No-op | 0 |
| Anything else | `illegal command '<key>'`, clears the count | 0 |

Notes:

- "Cancelled" means pressing ESC at an object or direction prompt.
- An empty pack when choosing an object (`you aren't carrying anything`) does not set `after = FALSE`, so it still takes time (Q-19).
- Choosing an object of the wrong kind (e.g. quaffing a sword) gives a refusal message and takes time (except for particular branches of `w`, `z` and `W`, see the table above).
- Commands that take no time are still followed by a `look(TRUE)` (Q-61).

### 2.2 Numeric prefix (count)

Digits typed before a command (at most 255) give a repeat count. Only the following commands keep the count; every other command resets the count to zero and runs once:

```
h j k l y u b n   H J K L Y U B N   Ctrl-H/J/K/L/Y/U/B/N
.  a  m  q  r  s  t  z  C  I
```

(`C` and `I` are in the list exactly as in the source; `f`, `e`, `d` etc. are not in the list.)

While a count is active, `command()` does not read the keyboard but repeats `countch` directly; `count--` before each execution (not decremented while running). Being attacked, being breathed on by fire, stepping on a trap, being teleported, finding something by searching, a change of hunger state, an illegal command and ESC all reset `count` to zero.

### 2.3 Direction `get_dir()`

Prompt `which direction? ` (terse: `direction: `). Accepts `hjklyubn` (upper or lower case); ESC cancels; any other key prompts again. The result is stored in `delta` (dy, dx) and `dir_ch` (a lowercase letter).

When confused: `if player has ISHUH and rnd(5) == 0: do { delta.y = rnd(3)-1; delta.x = rnd(3)-1 } while delta.y == 0 and delta.x == 0` - a 20% chance that the direction is replaced with a random one. This applies to `t`, `z`, `^` and `f`/`F` (only for deciding the "target cell"); the actual movement of `m` and after `f` uses `dir_ch` and is not affected by this (movement has its own confusion rule, section 3.1).

### 2.4 Repeat `a`

Repeats `last_comm` (the last command key that was not `a`, not ESC and not an automatic repeat), and sets `again = TRUE`:

- `get_dir()` reuses the previous direction directly (the confusion check applies as usual).
- `get_item()` returns `last_pick` directly - **the stack that was left** after the last time one was taken from a stack; if the last use took the final one, or nothing was ever taken, it says `you ran out` and returns nothing (takes time).
- No command yet: `you haven't typed a command yet` (takes no time).

When a command is cancelled with ESC at the object / direction selection stage, `last_comm` and the related values are restored to the command before it (`reset_last()`).

### 2.5 Choosing an object `get_item(purpose, type)`

Prompt `which object do you want to <purpose>? (* for list): ` (terse: `<purpose> what? (* for list): `).

- A pack letter -> returns that object (**the kind is not checked**; each command decides for itself).
- `*` -> lists the objects of that kind (`type = 0` lists all; `CALLABLE` lists everything except food and the Amulet; `R_OR_S` lists rings and wands), then prompts again; if there is nothing suitable at all, `you don't have anything appropriate` (terse: `nothing appropriate`) and the selection is cancelled (takes no time).
- An invalid letter -> `'<key>' is not a valid item`, prompts again.
- ESC -> cancel (takes no time).
- Empty pack -> `you aren't carrying anything`, returns nothing (takes time).

### 2.6 Options (`o` command / environment variable `ROGUEOPTS`)

| Option | Default | Effect | Affects rules / random numbers |
|---|---|---|---|
| `terse` | off | Short messages | In the original it affects the random numbers consumed by `hit()`/`miss()`; in the remake it only affects `ui_rng` (Q-02) |
| `flush` | off | Flush the keyboard buffer after combat | No |
| `jump` | off | Show only the end point while running | In the original it affects the random numbers consumed by `visuals()` while hallucinating; in the remake it only affects `ui_rng` (Q-02) |
| `seefloor` | on | Show the floor next to the player in dark rooms | Display only |
| `passgo` | off | Turn automatically at passage corners while running | Affects the running path |
| `tombstone` | on | Show a tombstone on death | No |
| `inven` | overwrite | Inventory style (overwrite / slow / clear) | No |
| `name` | user name | Character name | No |
| `fruit` | `slime-mold` | Fruit name | Text only |
| `file` | `~/rogue.save` | Save file name | No |

(On terminals slower than 1200 baud the original defaults to `terse` and `jump` on and `seefloor` off. The remake always uses the defaults in the table above.)

## 3. Movement

### 3.1 `do_move(dy, dx)`

```
firstmove = FALSE
if no_move > 0:                                     # bear trap
    no_move--; msg("you are still stuck in the bear trap"); return          # takes time

if player has ISHUH and rnd(5) != 0:                # confused: moves randomly 80% of the time
    nh = rndmove(&player)                           # spec 05 §5.3
    if nh == hero: after = FALSE; running = FALSE; to_death = FALSE; return # takes no time
else:
    nh = hero + (dy, dx)

re-entry point over:
if nh is out of bounds (x < 0 or x >= 80 or y <= 0 or y >= 23): go to "bump into wall"
if not diag_ok(hero, nh): after = FALSE; running = FALSE; return            # diagonal blocked by a wall corner: takes no time
if running and nh == hero: after = running = FALSE

fl = flat(nh); ch = winat(nh)
if fl lacks F_REAL and ch == '.':                   # hidden trap
    if player not levitating: chat(nh) = ch = '^'; flat(nh) |= F_REAL       # revealed, then handled as '^'
elif player has ISHELD and ch != 'F':
    msg("you are being held"); return               # takes time. Note that this is an elif: see Q-22

switch ch:
  ' ', '|', '-':                                    # bump into wall
      if passgo and running and proom is ISGONE and not blind: try to turn (section 3.3); on success go back to over
      running = FALSE; after = FALSE                # takes no time
  '+':
      running = FALSE
      if flat(hero) has F_PASS: enter_room(&nh)      # stepping onto a door from a passage: enter the room
      do "move"
  '^':
      tr = be_trapped(&nh)                          # spec 02 §6.3
      if tr is T_DOOR or T_TELEP: return
      do "move"
  '#':
      proom = roomin(&hero)                         # uses the position before the move
      do "move"
  '.':
      if fl lacks F_REAL: be_trapped(&hero)          # only reached while levitating; be_trapped returns at once
      do "move"
  '%':
      seenstairs = TRUE; then as "other"
  other (object characters, monster letters, etc.):
      running = FALSE
      if ch is an uppercase letter or moat(nh) != NULL:
          fight(&nh, cur_weapon, FALSE)             # attack; no movement
      else:
          if ch != '%': take = ch                   # picked up automatically after the action (with the m prefix only reported)
          do "move"

"move":
    draw floor_at() at hero on the screen            # the map character underfoot (floor drawn as a space in a dark room with seefloor off)
    if fl has F_PASS and chat(oldpos) == '+': leave_room(&nh)                 # stepping from a door into a passage: leave the room
    hero = nh
```

Key points:

- The player can move diagonally, but cannot cut diagonally past a wall corner / rock (`diag_ok`, spec 05 §5.2); so doors cannot be entered or left diagonally.
- Walking into a monster that cannot be seen (invisible, or the player is blind) also attacks; walking onto a disguised xeroc is an attack as well (and unmasks it; that blow is wasted).
- While held by a venus flytrap, the player can only move towards the cell shown as `F` (that is, attack).

### 3.2 Stairs

`>`/`<` check `chat(hero) == '%'`. Walking onto the stairs does not take the player down automatically. Nothing can be dropped on a staircase cell.

### 3.3 Running

```
do_run(ch):  running = TRUE; after = FALSE; runch = ch
```

After this, every action automatically performs `do_move` in the `runch` direction until `running` becomes false.

**Uppercase (Shift) running** stops only in these cases: bumping into a wall / rock (stops without taking time); stepping onto a door; stepping on a trap (not while levitating: `move.c be_trapped` does `return T_RUST` first when levitating and never reaches `running = FALSE`); the target cell is an object, a staircase or a monster (the "other" branch: stop first, then pick up / attack); being attacked, being breathed on by fire, being teleported, a change of hunger state.

**Ctrl running** (`door_stop = TRUE`, `firstmove = TRUE`): in addition to the above, from the second step on, each `look()` also checks the visible cells of the 3x3 neighbourhood that are "not behind" the player:

```
cells behind (skipped):
  runch 'h': x == hero.x+1      'l': x == hero.x-1
        'j': y == hero.y-1      'k': y == hero.y+1
        'y': (y + x) - (hero.y + hero.x) >= 1       'n': ... <= -1
        'u': (y - x) - (hero.y - hero.x) >= 1       'b': ... <= -1
for the other cells (ch is the display character computed by look):
  '+':  in the same row or column as the player -> stop
  '#':  in the same row or column as the player -> passcount++
  '.', '|', '-', ' ': nothing
  other (objects, stairs, traps, monsters): stop
after the loop: passcount > 1 -> stop (passage fork)
also: with SEEMONST, an invisible monster appearing next to the player -> stop
```

**`passgo` turning** (when bumping into a wall, conditions in 3.1):

```
runch is 'h'/'l': b1 = hero.y != 1  and turn_ok(hero.y-1, hero.x);  b2 = hero.y != 22 and turn_ok(hero.y+1, hero.x)
                  if exactly one of b1, b2 is true: change direction to 'k' (b1) or 'j' (b2), dx = 0, go back to over
runch is 'j'/'k': b1 = hero.x != 0  and turn_ok(hero.y, hero.x-1);  b2 = hero.x != 79 and turn_ok(hero.y, hero.x+1)
                  if exactly one is true: change direction to 'h' (b1) or 'l' (b2), dy = 0, go back to over
Diagonal running never turns.
turn_ok(y, x) = chat(y, x) == '+' or (flat(y, x) has F_REAL and F_PASS together)
```

## 4. Field of view and map memory

### 4.1 `proom`: the room the player is "in"

`proom` points to a room in `rooms[]` or a passage in `passages[]`, and is updated by the following events (it is not recomputed every step):

| Event | Update |
|---|---|
| `enter_room(cp)` (stepping onto a door from a passage, arriving on a new level, teleporting into another room, recovering sight, lighting a room) | `proom = roomin(cp)` |
| `leave_room(cp)` (stepping from a door into a passage, teleporting away) | `proom = passages[flat(cp) & F_PNUM]` |
| `do_move` target cell is `'#'` | `proom = roomin(position before the move)` |

When standing on a door: coming from the passage side, `proom` is the room; walking onto the door from inside the room, `proom` is still the room. In a maze, `proom` is the passage the maze belongs to.

### 4.2 `look(wakeup)`: the 3x3 neighbourhood

Called before each command is read (`wakeup = TRUE`), and after a number of events.

```
if oldpos != hero:
    erase_lamp(oldpos, oldrp)                       # 4.4
    oldpos = hero; oldrp = proom
pch = chat(hero); pfl = flat(hero)
passcount = 0
for y in hero.y-1 .. hero.y+1:
    if not (0 < y < 23): continue
    for x in hero.x-1 .. hero.x+1:
        if x < 0 or x >= 80: continue
        if not blind and (y, x) == hero: continue
        ch = chat(y, x)
        if ch == ' ': continue
        fl = flat(y, x)
        # rule A: passage cells and non-passage cells cannot see each other, unless one of them is a door
        if pch != '+' and ch != '+' and (pfl & F_PASS) != (fl & F_PASS): continue
        # rule B: when each side is a "passage cell or door", a diagonal cell that is blocked on the two flanks cannot be seen
        if ((fl & F_PASS) or ch == '+') and ((pfl & F_PASS) or pch == '+'):
            if x != hero.x and y != hero.y
               and not step_ok(chat(y, hero.x)) and not step_ok(chat(hero.y, x)): continue

        tp = moat(y, x)
        if tp == NULL:
            ch = trip_ch(y, x, ch)                  # 4.6: object characters are randomised while hallucinating
        elif player has SEEMONST and tp has ISINVIS:
            if door_stop and not firstmove: running = FALSE
            continue
        else:
            if wakeup: wake_monster(y, x)           # spec 05 §2.1 (consumes random numbers)
            if see_monst(tp):
                ch = rnd(26) + 'A' if hallucinating else tp.t_disguise
            # cannot be seen (invisible): ch stays the map character

        if blind and (y, x) != hero: continue       # blind: only the cell underfoot is updated (but the waking above still happens)
        if proom is dark and not see_floor and ch == '.': ch = ' '
        if tp != NULL or ch != screen(y, x): screen(y, x) = ch
        (stop check of Ctrl running, section 3.3)
if door_stop and not firstmove and passcount > 1: running = FALSE
if not running or not jump: screen(hero) = '@'
```

`look()` draws the map character `p_ch`: a secret door shows as wall, a hidden passage cell is `' '` (skipped), a hidden trap shows as floor - **hidden things cannot be told apart on the display**.

### 4.3 What can be seen: `see_monst(mp)` and `cansee(y, x)` (`chase.c`)

```
see_monst(mp):
    if player is blind: return FALSE
    if mp has ISINVIS and player lacks CANSEE: return FALSE
    if dist(mp.t_pos, hero) < 3:                    # adjacent (diagonals included)
        if diagonal and not step_ok(chat(mp.y, hero.x)) and not step_ok(chat(hero.y, mp.x)): return FALSE
        return TRUE
    if mp.t_room != proom: return FALSE
    return mp.t_room is not dark

cansee(y, x):
    if player is blind: return FALSE
    if dist((y, x), hero) < 3:
        if flat(y, x) has F_PASS and diagonal and blocked on the two flanks (as above): return FALSE
        return TRUE
    return roomin((y, x)) == proom and that room is not dark
```

Summary:

| Player position | Monsters / object changes that can be seen |
|---|---|
| Inside a lit room | Everything in the whole room (walls and doors included) |
| Inside a dark room | Only the 8 adjacent cells |
| Passage / maze | Only adjacent cells, subject to rules A and B of 4.2 |
| Blind | Nothing |

Passage pseudo-rooms are always "dark" (except `passages[12]`, Q-07).

### 4.4 Entering and leaving rooms

```
enter_room(cp):
    rp = proom = roomin(cp)
    door_open(rp)                                   # wake_monster for every monster in the room shown as an uppercase letter (spec 05 §2.2)
    if rp is not dark and not blind:
        for y in rp.r_pos.y .. rp.r_pos.y + rp.r_max.y - 1:
            for x in rp.r_pos.x .. rp.r_pos.x + rp.r_max.x - 1:
                tp = moat(y, x); ch = chat(y, x)
                if tp == NULL: screen(y, x) = ch     # the whole room (walls, doors, objects included) is drawn at once; not through trip_ch
                else:
                    tp.t_oldch = ch
                    if see_monst(tp): screen = tp.t_disguise
                    elif player has SEEMONST: screen = reverse-video tp.t_disguise
                    else: screen = ch

leave_room(cp):
    rp = proom
    if rp is ISMAZE: return
    floor = '#' if rp is ISGONE else ('.' if rp is not dark or blind else ' ')
    proom = passages[flat(cp) & F_PNUM]
    for each cell (y, x) within rp:
        ch = screen(y, x)
        if ch == '.':
            if floor == ' ': screen = ' '            # leaving a dark room: erase the floor that is shown
        elif ch is an uppercase letter:              # a monster on the screen
            if player has SEEMONST: screen = reverse-video ch
            else: screen = '+' if chat(y, x) == '+' else floor    # erase the monster (the object under it is not restored)
    door_open(rp)

erase_lamp(pos, rp):                                # when moving in a dark room, erase the floor next to the old position
    if not (see_floor and rp is dark and not ISGONE and not blind): return
    for each cell of the 3x3 block centred on pos (except the player's current cell):
        if screen == '.': screen = ' '
```

Summary (map memory):

- **Lit room**: drawn whole on entering and kept; after leaving, floor, walls, doors and objects stay on the screen, and monsters are erased to floor. Later changes in the room (a monster picking up an object, etc.) update the screen only when the player "can see" them.
- **Dark room**: only the ring of cells next to the player is drawn; once the player has walked past, the floor is erased, but walls, doors, objects, traps and stairs stay on the screen; on leaving, all floor and monsters shown are erased. With `seefloor` off, not even the floor next to the player is drawn.
- **Passages**: passage cells walked through and doors seen stay on the screen.
- Whether a room is lit or dark the player can only infer from "whether the whole room was shown on entering".

### 4.5 Displaying monsters

- `relocate()` (a monster moves): the old position is redrawn with `t_oldch`; at the new position, if `see_monst`, `t_disguise` is drawn; otherwise, if the player has `SEEMONST`, `t_type` is drawn in reverse video.
- `set_oldch(tp, cp)`: `t_oldch = screen(cp)`; when not blind: if (the old `t_oldch` or the new value is `'.'`) and the monster's room is dark -> `' '`; otherwise if `dist(cp, hero) <= 3` and `see_floor` -> `chat(cp)`.
- A monster dies / disappears: `t_oldch` is drawn back.
- **Monster detection** (`SEEMONST`, `turn_see(FALSE)`): draws every monster on the level on the screen, those that cannot be seen in reverse video; what is shown is `t_type` (**the real kind**; a disguised xeroc shows as `X` as well). While it lasts, monster movement updates it. When it ends (`turn_see(TRUE)`), the monsters that cannot be seen are redrawn with `t_oldch`.
- **See invisible** (`CANSEE`, `invis_on()`): immediately draws the invisible monsters in view. When it ends (`unsee()`), `t_oldch` is drawn back.
- Once a motionless monster in a dark room has been seen, its letter stays on the screen after the player walks away (stale memory), until it moves or the player leaves the room.

### 4.6 Hallucination

- `trip_ch(y, x, ch)` (in `look()`, for cells without a monster): if hallucinating and `after` is true, and `ch` is not terrain (`.`, space, `#`, `-`, `|`, `+`, `^`): unless the cell is the stairs and `seenstairs` is true, `ch = rnd_thing()` (spec 05 §1.3).
- In `look()`, visible monsters are drawn as `rnd(26) + 'A'`.
- `visuals()` (a BEFORE daemon, every turn; not run when `after` is false or when "running with `jump`"):

```
for obj in lvl_obj: if cansee(obj.o_pos): screen = rnd_thing()
if not seenstairs and cansee(stairs): screen(stairs) = rnd_thing()
for tp in mlist:
    if see_monst(tp): screen = rnd_thing() if (tp is a disguised xeroc) else rnd(26) + 'A'
    elif player has SEEMONST: screen = reverse-video rnd(26) + 'A'
```

- `seenstairs`: decided by `seen_stairs()` when a potion of hallucination is quaffed (the stairs are already shown on the screen, or are underfoot, or a visible awake monster stands on them, etc.); set to true when stepping onto the stairs; cleared on changing level. While it is true the stairs are not randomised.
- `come_down()`: redraws the objects in view with their real class characters and the monsters with their real letters.
- Hallucination also affects: monster names in messages (`set_mname`: the name is taken from the letter on the screen at that cell, or `rnd(26)` if it is not a letter), colours (`pick_color`: `rainbow[rnd(27)]`), trap names (`tr_name[rnd(8)]`), the wording of several messages, and the success rate of searching.

### 4.7 Blindness

`see_monst` and `cansee` are always false; `look()` only updates the cell underfoot; `enter_room()` does not draw the room; monster names are always `something` (terse: `it`); the `f` command reports that it sees no monster; xerocs are not unmasked; searching is harder. The wake check for adjacent monsters applies as usual. Reading scrolls is not affected. On recovering sight (`sight()`), `enter_room` is run again if the player is in a room.

### 4.8 Searching `search()` (`s`; automatic every turn with a ring of searching)

```
probinc = (3 if hallucinating else 0) + (2 if blind else 0)
for y in hero.y-1 .. hero.y+1:
    for x in hero.x-1 .. hero.x+1:
        if (y, x) == hero: continue
        if flat(y, x) has F_REAL: continue
        switch chat(y, x):
          '|', '-':                                 # secret door
              if rnd(5 + probinc) != 0: skip
              chat = '+'; msg("a secret door"); set F_REAL; found
          '.':                                      # hidden trap
              if rnd(2 + probinc) != 0: skip
              chat = '^'
              msg((not terse: "you found ") + (hallucinating? tr_name[rnd(8)] : real trap name))      # sets F_SEEN when not hallucinating
              set F_REAL; found
          ' ':                                      # hidden passage cell
              if rnd(3 + probinc) != 0: skip
              chat = '#'; set F_REAL; found
on each found: count = 0; running = FALSE
if anything was found: look(FALSE)
```

Each search checks every adjacent hidden thing independently: secret door 1/5, hidden trap 1/2, hidden passage 1/3 (the denominators grow when hallucinating / blind).

## 5. Messages and the status line

### 5.1 Status line `status()`

Format (row 23):

```
Level: %d  Gold: %-5d  Hp: %*d(%*d)  Str: %2d(%d)  Arm: %-2d  Exp: %d/%d  %s
```

| Field | Value |
|---|---|
| Level | `level` |
| Gold | `purse` |
| Hp | `pstats.s_hpt` (`max_hp`); the width of each of the two numbers is the number of decimal digits of `max_hp` |
| Str | `pstats.s_str` (`max_stats.s_str`) |
| Arm | `10 - (cur_armor ? cur_armor.o_arm : pstats.s_arm)`; rings of protection are not included (Q-56) |
| Exp | `pstats.s_lvl` / `pstats.s_exp` |
| End | `""` / `Hungry` / `Weak` / `Faint` according to `hungry_state` |

Example: `Level: 1  Gold: 0      Hp: 12(12)  Str: 16(16)  Arm: 4   Exp: 1/0`.

Redraw condition (the static cache of `io.c status()`, quirks Q-69): the line is redrawn only when one of Hp, Exp, Gold, armor, Str, Level or the hunger state differs from what was last shown; changing only `max_hp` or the highest strength reached does not trigger a redraw. The width of the two Hp numbers, `hpwidth` (the number of decimal digits of `max_hp`), is recomputed only when "the Hp last shown != the current `max_hp`".

### 5.2 Message line `msg()`

- Before the second and every later message of one action appears, `--More--` is shown after the previous one and the game waits for a space.
- The first letter of a message is capitalised automatically (except for messages that start with "pack letter + `)`").
- The most recent message is kept so that `Ctrl-P` can show it again (the illegal command message is not kept).
- Tabs in messages (the single-key help `?` + key: `command.c` `msg("%s%s", unctrl(h_ch), h_desc)`, where `h_desc` starts with `\t`, `extern.c helpstr[]`) are displayed by curses `waddch`: spaces are added up to the next column that is a multiple of 8 (if that column is past the end of the line, the line is cleared to the end and the output wraps to the start of the next line); the length of `msgbuf` and `mpos` still count `\t` as one character, so a later `--More--` is written at column `mpos` and covers part of the text (the remake: `core/state.py` `Screen.addstr_wrap`).
- Message line breaking (`io.c doadd`): `MAXMSG = NUMCOLS - sizeof "--More--"` = 71; before each `addmsg` / `msg` appends a piece of text, if "the length of this piece + the current `newpos`" >= 71, `endmsg()` is called first (showing `--More--` if there is content). So lines break only between two addmsg calls, and a piece of text is never split; when a piece is itself >= 71 long, an endmsg is first done on the empty message buffer (if `mpos` is not 0, a `--More--` is shown and the line cleared), then the whole piece is shown (wrapping to row 1 at >= 80 columns).
- Typing a line of text (`options.c get_str()`: naming, the save file name; when on stdscr): it starts at the cursor position at the time of the call (the end of the prompt message); for each key read, the text typed so far is written there character by character and the line is cleared to the end (backspace goes back one character, Ctrl-U back to the start); at the end `mvwprintw(oy, ox, "%s\n", opt)` writes the final value (the original value if nothing was typed) and clears to the end of the line. So the prompt and the typed text stay on row 0 until the next message. These are writes to the screen and belong to the screen buffer (section 1).
- At `--More--` only a space is accepted (`wait_for(' ')`, other keys are discarded); only when `msg_esc` is true (only while the slow inventory style lists objects) does ESC abort. In raw mode, Ctrl-C is read by `readchar()` as character 3, which calls `quit()`: when the answer is not `y`, `count = 0` and `to_death = FALSE` - this is the only way in the original to stop a multi-turn command (a repeat count, `f`/`F`) midway; running is not affected (for the remake's handling see `core/io.py` and `core.actions.interrupt_keys`). When `msg_esc` is true, `endmsg` uses `while ((ch = readchar()) != ' ') if (ch == ESCAPE) ...`, and `readchar()` returns 27 after `quit()` is answered with something other than `y`, so at a `--More--` of the slow inventory, Ctrl-C + a non-`y` answer is the same as pressing ESC: the list is aborted (the remake follows the original).

**Recommendation for the remake**: the core returns the messages produced by each action, in order, as a list; waiting at `--More--` belongs to the frontend. Interactions that need an answer from the player (choosing an object, a direction, a hand, naming, choosing what to identify, confirming quitting, etc.) are modelled as a "waiting for input" state of the core.

### 5.3 Monster names `set_mname(tp)`

```
if not see_monst(tp) and player lacks SEEMONST: return "it" if terse else "something"
if hallucinating:
    ch = the character on the screen at tp.t_pos
    name = monsters[ch - 'A'].m_name if ch is an uppercase letter else monsters[rnd(26)].m_name
else:
    name = monsters[tp.t_type - 'A'].m_name
return "the " + name
```

### 5.4 Message text

The original text of each message is given in the pseudo-code of the relevant spec file (traps: 02; hunger / states: 03; combat: 04; items: 06; endings: 07). Implementations take the strings in the source as authoritative and copy them verbatim (including original spellings such as `missle`, `tripy`, `Onenes`, `capabilites`).

### 5.5 `^` identify trap

```
get_dir(); target = hero + delta
prefix (not terse): "You have found "
if chat(target) != '^': msg("no trap there")
elif hallucinating: msg(tr_name[rnd(8)])
else: msg(tr_name[flat(target) & F_TMASK]); set F_SEEN
```

Only adjacent traps already shown as `^` can be asked about; this can be done at any time and takes no time.

### 5.6 Inventory

`i` lists `<letter>) <inv_name>` in pack order (format in spec 06 §12.5). `I` shows a single object. `)`, `]` and `=` show the current weapon / armor / rings: `you are wielding (c) a +1,+1 mace` etc.

## 6. Information the player can see / cannot see

This section lists the information item by item. "Source" is the channel through which the core provides that item via its public interface.

### 6.1 What the player can see

| Category | Information | Source |
|---|---|---|
| Status line | Level number, gold, current hit points / maximum hit points, strength / highest strength reached, armor value (rings not included), experience level / experience points, hunger state (4 states) | Section 5.1 |
| Map | Rows 1..22 of the screen buffer: one character + a reverse-video flag per cell. It holds the true situation within the current field of view and **old memory** outside it | Sections 1, 4 |
| Own position | The cell with the `@` | Screen |
| Current field of view | The whole of a lit room; only the adjacent cells in a dark room / passage | Section 4.3 |
| Monsters | The **displayed letter** (`t_disguise`; a xeroc shows as an object) and position of the monsters in view; the kind name for a letter (`/` command) | Screen |
| Objects on the floor | The **class character** and position of the objects in view (not what exactly they are, nor how many); the full name of an object when standing on it (the message of an `m` move, or the message after picking it up) | Screen, messages |
| Terrain | Walls, doors, passages and stairs seen, traps discovered (`^`); the kind of an adjacent discovered trap (`^` command) | Screen, section 5.5 |
| Messages | All message text produced by each action | Section 5.2 |
| Pack | The letter of each object, its `inv_name` text (appearance or real name, quantity, known bonuses / charges), which objects are in use | Spec 06 §12.5 |
| Identification state | Which kinds are identified / named (`D` command); this game's appearance name of each kind is visible in object names | Spec 06 §12 |
| Own state (indirectly) | The start and end of states such as confusion, blindness, hallucination, levitation, haste and sleep **mostly** come with a message; there is no continuous display while they last (blindness and hallucination can be told from how the screen behaves). **Without a message**: the start of being held by a venus flytrap (`fight.c attack()` only sets `ISHELD`, with just the ordinary hit message) and its end (the flytrap dies / teleporting away); the end of the effect of a potion of see invisible (`daemons.c unsee()`); the start of a potion of monster detection (when monsters are visible it only marks them; the "feeling" message appears only when none were seen) and its end (`turn_see(TRUE)`); the end of being caught in a bear trap (`no_move` running out); the end of hallucination while blind (`come_down()` returns early when blind, and later `sight()` says "the veil of darkness lifts" via `choose_str`) | Messages |
| Rule knowledge | Static rules such as the monster table, item tables and formulas (the player can consult the manual / source) | The spec |
| Options | Current option values | `o` command |

### 6.2 What the player cannot see

| Category | Information |
|---|---|
| Random numbers | The `seed` and future random outcomes |
| True map | The layout of unexplored areas; which room slots are gone rooms / mazes; the positions of secret doors, hidden passages and untriggered traps (on the display they look no different from ordinary wall / rock / floor); the position of stairs not yet seen; whether rooms are lit or dark (can only be inferred) |
| Current state outside the field of view | Position and number of monsters out of view; whether objects out of view are still there (the screen shows old memory); objects lying under monsters |
| Internal monster state | Hit points, level, armor class (which changes with the bonus beyond level 26), experience points; whether asleep / held / confused / hasted / slowed / cancelled (can only be inferred from behaviour); the chase target `t_dest`; what it carries; the existence of invisible monsters (without `CANSEE`); the true identity of a disguised xeroc |
| True objects | The mapping from appearance names to real kinds (random for each game); the real kind of unidentified objects; the to-hit / damage / armor bonuses of objects without `ISKNOW`, ring bonuses, wand charges; **whether an object is cursed** (never shown directly in any case); the amount of gold on the floor; whether a scroll of scare monster has already been picked up (`ISFOUND`) |
| Timers | The remaining turns of each state (confusion, hallucination, blindness, levitation, haste, monster detection, see invisible); the remaining values of `no_command` and `no_move`; the wandering monster countdowns `swander` and `between`; `quiet` (the healing counter) |
| Hunger | The exact value of `food_left` (only the hunger state is known) |
| Internal combat values | The actual armor class including ring modifiers (the player knows what they wear and can work it out); `vf_hit`; `max_hit`; whether the monsters' +4 against the player applies (the player's `ISRUN`) |
| Internal generation values | `no_food`, `group`, `max_level` (the player can keep track of it), the number of traps on the level `ntraps`, whether a treasure room exists |
| Turn count | The game neither shows nor records the number of turns |
