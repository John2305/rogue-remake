# 02 Dungeon generation

> Sources: `new_level.c` (`new_level`, `rnd_room`, `put_things`, `treas_room`), `rooms.c` (`do_rooms`, `draw_room`, `vert`, `horiz`, `do_maze`, `dig`, `accnt_maze`, `rnd_pos`, `find_floor`), `passages.c` (`do_passages`, `conn`, `putpass`, `door`, `passnum`, `numpass`), `move.c` (`be_trapped`).
> Statement order in the pseudo-code is the source order; wherever `rnd`/`roll` appears, the call order must match the pseudo-code. `a && b` short-circuits: when the left side is false, the `rnd` on the right is **not called**.

## 1. Overall flow `new_level()`

```
player.t_flags &= ~ISHELD
if level > max_level: max_level = level
every map cell: p_ch=' ', p_flags=F_REAL, p_monst=NULL
clear the screen (the player's map memory is wiped)
free all monsters of the previous level (with their packs) and the objects on the floor
do_rooms()                      # section 2: rooms, gold, monsters in rooms
do_passages()                   # section 4: passages, doors, passage numbers
no_food++
put_things()                    # section 5: objects, treasure room, the Amulet
place traps                     # section 6
place stairs                    # section 7
seenstairs = FALSE
for each monster tp (mlist order): tp.t_room = roomin(tp.t_pos)
find_floor(NULL, &hero, limit=0, monst=TRUE)      # player start position, section 3.2
enter_room(&hero)               # set proom, wake check, draw lit room (spec 08)
draw '@' on the screen
if player has SEEMONST: turn_see(FALSE)
if player has ISHALU:   visuals()
```

Things not reset by a level change: all player state, all daemons and fuses, `no_move` (remaining bear trap turns), `vf_hit` (see quirks Q-28), `between`, `quiet`, `group`, `no_food`.

## 2. Rooms `do_rooms()`

### 2.1 The 3x3 grid

The screen is divided into 3x3 "cells", each `bsze.x = 80/3 = 26` wide and `bsze.y = 24/3 = 8` high. Top-left corner of the cell for room slot `i` (0..8):

```
top.x = (i % 3) * 26 + 1        # 1, 27, 53
top.y = (i / 3) * 8             # 0, 8, 16
```

```
        x: 1..26        27..52        53..78
y: 0..7    slot 0        slot 1        slot 2
y: 8..15   slot 3        slot 4        slot 5
y: 16..23  slot 6        slot 7        slot 8
```

### 2.2 Pseudo-code

```
for each room rp: r_goldval = 0; r_nexits = 0; r_flags = 0

left_out = rnd(4)                                   # 0..3 "gone" rooms
repeat left_out times:
    rooms[rnd_room()].r_flags |= ISGONE             # rnd_room see below

for i in 0..8:   rp = rooms[i]
    compute top
    if rp has ISGONE:
        do:
            rp.r_pos.x = top.x + rnd(24) + 1        # bsze.x-2 = 24
            rp.r_pos.y = top.y + rnd(6) + 1         # bsze.y-2 = 6
            rp.r_max = (x=-80, y=-24)
        until 0 < rp.r_pos.y < 23                   # in practice always true the first time
        continue                                    # gone room: no walls, gold or monsters

    if rnd(10) < level - 1:                         # chance of a dark room = min(level-1, 10)/10
        rp.r_flags |= ISDARK
        if rnd(15) == 0:
            rp.r_flags = ISMAZE                     # plain assignment: a maze room does not have ISDARK

    if rp has ISMAZE:
        rp.r_max = (x=25, y=7)                      # bsze-1
        rp.r_pos.x = top.x;  if rp.r_pos.x == 1: rp.r_pos.x = 0
        rp.r_pos.y = top.y;  if rp.r_pos.y == 0: rp.r_pos.y = 1; rp.r_max.y = 6
    else:
        do:
            rp.r_max.x = rnd(22) + 4                # width 4..25 (including walls)
            rp.r_max.y = rnd(4) + 4                 # height 4..7 (including walls)
            rp.r_pos.x = top.x + rnd(26 - rp.r_max.x)
            rp.r_pos.y = top.y + rnd(8 - rp.r_max.y)
        until rp.r_pos.y != 0                       # line 0 is the message line

    draw_room(rp)                                   # 2.3 / 2.4

    # gold
    if rnd(2) == 0 and (not amulet or level >= max_level):
        value = rnd(50 + 10*level) + 2              # GOLDCALC
        rp.r_goldval = value
        find_floor(rp, &rp.r_gold, 0, FALSE)
        new object gold: o_type=GOLD, o_goldval=value, o_pos=rp.r_gold, o_flags=ISMANY, o_group=1
        chat(rp.r_gold) = '*'
        attach(lvl_obj, gold)

    # monster in the room
    if rnd(100) < (80 if rp.r_goldval > 0 else 25):
        find_floor(rp, &mp, 0, TRUE)
        new_monster(tp, randmonster(FALSE), &mp)    # spec 05
        give_pack(tp)
```

`rnd_room()` (`new_level.c`): `do rm = rnd(9) while rooms[rm] has ISGONE; return rm`.

Key points:
- Level 1 has no dark rooms (`rnd(10) < 0` is always false); from level 11 on every non-maze room is dark.
- A maze room can only appear, with chance 1/15, when the room "would have been dark", so level 1 has no mazes.
- Each room that is not gone: 50% chance of gold (none when carrying the Amulet on an old level); a room with gold has a monster 80% of the time, otherwise 25%.
- Consequence of the value ranges: an ordinary room's right wall is <= `top.x+24` and its bottom wall <= `top.y+6`, so rooms in adjacent cells are at least 1 cell apart, and the two rightmost columns (78, 79) and the last line of each cell never contain the wall of an ordinary room.

### 2.3 Ordinary rooms `draw_room()` / `vert()` / `horiz()`

```
left and right walls: for y = r_pos.y+1 .. r_pos.y+r_max.y-1 (inclusive), chat(y, wall x) = '|'
top and bottom walls: for x = r_pos.x .. r_pos.x+r_max.x-1 (inclusive), chat(wall y, x) = '-'   # drawn last, so the corners are '-'
interior:             for y = r_pos.y+1 .. r_pos.y+r_max.y-2, x = r_pos.x+1 .. r_pos.x+r_max.x-2: chat = '.'
```

Consumes no random numbers. The interior is `(r_max.x-2) x (r_max.y-2)`, from 2x2 up to 23x5.

### 2.4 Maze rooms `do_maze()` / `dig()`

A maze is a random depth-first dig on a grid with a spacing of 2 cells. Let `Starty = r_pos.y`, `Startx = r_pos.x`, `Maxy = r_max.y`, `Maxx = r_max.x`.

```
do_maze(rp):
    starty = (rnd(rp.r_max.y) / 2) * 2              # even offset
    startx = (rnd(rp.r_max.x) / 2) * 2
    putpass((starty+Starty, startx+Startx))         # section 4.4; may create a hidden passage cell
    dig(starty, startx)

dig(y, x):                                          # y, x are relative offsets
    loop:
        cnt = 0
        for (dy, dx) in [(0,+2), (0,-2), (+2,0), (-2,0)]:     # order: right, left, down, up
            newy = y+dy; newx = x+dx
            if newy < 0 or newy > Maxy or newx < 0 or newx > Maxx: continue
            if flat(newy+Starty, newx+Startx) has F_PASS: continue
            if rnd(++cnt) == 0: (nexty, nextx) = (newy, newx)   # reservoir sampling, picks one uniformly
        if cnt == 0: return
        mid = midpoint of (y,x) and (nexty,nextx)
        putpass(mid + (Starty, Startx))
        putpass((nexty+Starty, nextx+Startx))
        dig(nexty, nextx)                           # recursion; continue the loop after it returns
```

- The bounds use `> Maxy` and `> Maxx` (cells at the bound itself can be dug). An ordinary maze (`Maxy=7`) digs to offsets 0,2,4,6; a maze in the top row (`r_pos.y=1, Maxy=6`) also digs to offset 6, i.e. line 7, one line beyond its nominal extent (Q-10). In x the offsets are 0..24.
- The `maze[][]` exit table maintained by `accnt_maze()` is never read and has a counting bug; the remake does not need to implement it (Q-10).
- All paths in a maze room are passage cells with `F_PASS`, with no wall or door characters; later they are numbered as part of the same "passage" as the corridors connected to them.

## 3. Finding a location

### 3.1 `rnd_pos(rp, cp)`

```
cp.x = rp.r_pos.x + rnd(rp.r_max.x - 2) + 1         # x first
cp.y = rp.r_pos.y + rnd(rp.r_max.y - 2) + 1         # then y
```

### 3.2 `find_floor(rp, cp, limit, monst)`

```
pickroom = (rp == NULL)
if not pickroom: compchar = '#' if rp is a maze else '.'
cnt = limit
loop:
    if limit != 0 and cnt-- == 0: return FALSE      # limit=0 means unlimited attempts
    if pickroom:
        rp = rooms[rnd_room()]                      # draws a new room on every attempt
        compchar = '#' if rp is a maze else '.'
    rnd_pos(rp, cp)
    if monst:
        if no monster on the cell and step_ok(chat(cp)): return TRUE
    else:
        if chat(cp) == compchar: return TRUE
```

- `monst=FALSE`: lands only on "bare" floor (or maze passage), never on an existing object, gold or the stairs; **a hidden trap cell's `p_ch` is still `'.'`, so it can land on a hidden trap**.
- `monst=TRUE`: can land on any character that can be stepped on (floor, objects, gold, stairs; doors are not in the interior, so never a door), as long as there is no monster; **it does not check whether the player is there** (teleportation and `WS_TELAWAY` exclude that themselves).
- When it fails and returns FALSE, `cp` keeps the last random coordinate drawn.

## 4. Passages `do_passages()`

### 4.1 Connection graph

Adjacency `conn[a][b]`: room slots that are horizontally or vertically adjacent in the 3x3 grid (12 edges):
0-1, 1-2, 3-4, 4-5, 6-7, 7-8 (horizontal); 0-3, 1-4, 2-5, 3-6, 4-7, 5-8 (vertical).

```
all isconn[a][b] = FALSE; all ingraph[a] = FALSE

roomcount = 1
r1 = rnd(9); ingraph[r1] = TRUE
do:
    j = 0
    for i in 0..8:
        if conn[r1][i] and not ingraph[i] and rnd(++j) == 0: r2 = i     # pick a neighbour not yet in the graph uniformly
    if j == 0:
        do: r1 = rnd(9) until ingraph[r1]           # continue from another room already in the graph
    else:
        ingraph[r2] = TRUE
        conn(r1, r2)                                # section 4.2
        isconn[r1][r2] = isconn[r2][r1] = TRUE
        roomcount++                                 # note that r1 stays the same
while roomcount < 9

for roomcount = rnd(5) downto 1:                    # 0..4 extra attempts
    r1 = rnd(9)
    j = 0
    for i in 0..8:
        if conn[r1][i] and not isconn[r1][i] and rnd(++j) == 0: r2 = i
    if j != 0:
        conn(r1, r2); isconn[r1][r2] = isconn[r2][r1] = TRUE

passnum()                                           # section 4.5
```

Result: the 9 room slots (including gone rooms) form a connected graph with 8..12 passage connections. A gone room is just a point the passages pass through.

### 4.2 Drawing a passage `conn(r1, r2)`

```
rm = min(r1, r2)
direc = 'r' if rm + 1 == max(r1, r2) else 'd'       # right neighbour or lower neighbour
rpf = rooms[rm]

if direc == 'd':
    rpt = rooms[rm + 3]
    del = (dy=1, dx=0)
    spos = rpf.r_pos;  epos = rpt.r_pos             # a gone room just uses its coordinate point
    if rpf is not ISGONE:
        do:
            spos.x = rpf.r_pos.x + rnd(rpf.r_max.x - 2) + 1
            spos.y = rpf.r_pos.y + rpf.r_max.y - 1                  # bottom wall
        while rpf is a maze and flat(spos) lacks F_PASS
    if rpt is not ISGONE:
        do:
            epos.x = rpt.r_pos.x + rnd(rpt.r_max.x - 2) + 1         # epos.y stays = rpt.r_pos.y (top wall)
        while rpt is a maze and flat(epos) lacks F_PASS
    distance      = abs(spos.y - epos.y) - 1
    turn_delta    = (dy=0, dx = +1 if spos.x < epos.x else -1)
    turn_distance = abs(spos.x - epos.x)
else:  # 'r'
    rpt = rooms[rm + 1]
    del = (dy=0, dx=1)
    spos = rpf.r_pos;  epos = rpt.r_pos
    if rpf is not ISGONE:
        do:
            spos.x = rpf.r_pos.x + rpf.r_max.x - 1                  # right wall
            spos.y = rpf.r_pos.y + rnd(rpf.r_max.y - 2) + 1
        while rpf is a maze and flat(spos) lacks F_PASS
    if rpt is not ISGONE:
        do:
            epos.y = rpt.r_pos.y + rnd(rpt.r_max.y - 2) + 1         # epos.x stays = rpt.r_pos.x (left wall)
        while rpt is a maze and flat(epos) lacks F_PASS
    distance      = abs(spos.x - epos.x) - 1
    turn_delta    = (dy = +1 if spos.y < epos.y else -1, dx=0)
    turn_distance = abs(spos.y - epos.y)

turn_spot = rnd(distance - 1) + 1                   # when distance==1, rnd(0) consumes no random number

if rpf is not ISGONE: door(rpf, spos) else: putpass(spos)
if rpt is not ISGONE: door(rpt, epos) else: putpass(epos)

curr = spos
while distance > 0:
    curr += del
    if distance == turn_spot:
        repeat turn_distance times:
            putpass(curr)
            curr += turn_delta
    putpass(curr)
    distance--
curr += del
if curr != epos: msg("warning, connectivity problem on this level")     # never happens normally
```

Passage shape: from the start point go along the main direction, make one right-angle turn at a random spot to cover the sideways (or vertical) difference, then continue along the main direction to the end point. `distance >= 1` always holds (guaranteed by the value ranges in 2.2).

When a maze in the top row is the start of a `'d'` connection, `spos.y` lands on an odd offset line of the maze, which may take many retries; in theory an infinite loop is possible, see Q-10.

### 4.3 Doors `door(rm, cp)`

```
rm.r_exit[rm.r_nexits++] = cp                       # record the exit (maze rooms too)
if rm is a maze: return                             # mazes have no door characters; consumes no random numbers
if rnd(10) + 1 < level and rnd(5) == 0:             # secret door
    chat(cp) = '-' if cp is on the room's top or bottom wall line else '|'
    flat(cp) &= ~F_REAL
else:
    chat(cp) = '+'
```

Chance of a secret door: 0 on level 1; on level L (L>=2) it is `min(L-1, 10)/10 x 1/5` (`rnd(10) + 1` gives 1..10, of which min(L-1, 10) values are less than L): 1/10 x 1/5 on level 2, and always 1/5 from level 11 on.
Each pair of adjacent rooms is connected at most once, so each wall of a room has at most one door (the bottom wall leads to the lower neighbour, the right wall to the right neighbour, the top / left walls come from the upper / left neighbour), and doors never coincide. For the ownership of gold and monsters in maze rooms see Q-11.

### 4.4 Passage cells `putpass(cp)`

```
flat(cp) |= F_PASS
if rnd(10) + 1 < level and rnd(40) == 0:
    flat(cp) &= ~F_REAL                             # hidden passage cell: p_ch is left as it was (usually ' ')
else:
    chat(cp) = '#'
```

Chance of a hidden passage cell: 0 on level 1; on level L (L>=2) it is `min(L-1, 10)/10 x 1/40`: 1/10 x 1/40 on level 2, and always 1/40 from level 11 on. The cells inside maze rooms also go through `putpass`, so mazes can contain hidden cells too (Q-12).

The above is the chance **per call**. When the same cell is drawn once by each of two passages (or by a passage and a maze), each call rolls separately: once either call takes the hidden branch, `F_REAL` is cleared and never set again (a later non-hidden call only writes `'#'` into `p_ch`), so the share of hidden cells on the final map is slightly higher than the formula above (from level 11 on, about 2.54% instead of 2.50%). This is the original behaviour, and the remake keeps it.

### 4.5 Passage numbering `passnum()` / `numpass()`

Purpose: give each connected passage (together with the doors connected to it) a number `pnum` (starting at 1), write it into the `F_PNUM` bits of its cells, and register the doors on the passage as exits of `passages[pnum]`.

```
passnum():
    pnum = 0; newpnum = FALSE
    for each passages[k]: r_nexits = 0
    for rp in rooms[0..8]:
        for i in 0..rp.r_nexits-1:
            newpnum = TRUE
            numpass(rp.r_exit[i].y, rp.r_exit[i].x)

numpass(y, x):
    if x >= 80 or x < 0 or y >= 24 or y <= 0: return
    if flat(y,x) & F_PNUM: return                   # already numbered
    if newpnum: pnum++; newpnum = FALSE
    ch = chat(y,x)
    if ch == '+' or (flat(y,x) lacks F_REAL and ch in ('|','-')):      # door or secret door
        append (y,x) as an exit of passages[pnum]
    elif flat(y,x) lacks F_PASS:
        return
    flat(y,x) |= pnum
    numpass(y+1, x); numpass(y-1, x); numpass(y, x+1); numpass(y, x-1)     # order: down, up, right, left
```

- A 4-connected flood fill starting from a door: it passes through passage cells, maze cells and other doors. If the passages between two rooms cross and connect, they share the same number.
- The "exits" of a maze room are ordinary passage cells (not door characters) and are not registered in `passages[].r_exit`. So a passage connected only to mazes / gone rooms may have 0 exits (this affects monster pathfinding, Q-40).
- At most 12 mutually disconnected passages -> `pnum` at most 12 -> `passages[12]` is used (Q-07).
- The number of doors registered for one passage network is not bounds-checked and can in theory exceed the capacity of `r_exit[12]` (Q-68).
- Consumes no random numbers.

## 5. Objects `put_things()`

```
if amulet and level < max_level: return             # going back up with the Amulet: no more objects

if rnd(20) == 0: treas_room()                       # 5.1; 1/20 per level

for i in 0..8:                                      # MAXOBJ = 9
    if rnd(100) < 36:
        obj = new_thing()                           # spec 06 section 2 (the object is generated first)
        attach(lvl_obj, obj)
        find_floor(NULL, &obj.o_pos, 0, FALSE)      # (the location is found afterwards)
        chat(obj.o_pos) = obj.o_type

if level >= 26 and not amulet:                      # AMULETLEVEL
    new object: o_type=AMULET, o_hplus=o_dplus=0, o_damage=o_hurldmg="0x0", o_arm=11
    attach(lvl_obj, obj)
    find_floor(NULL, &obj.o_pos, 0, FALSE)
    chat(obj.o_pos) = ','
```

The number of ordinary objects per level follows B(9, 0.36), with an expected value of 3.24. The `no_food` mechanism (forcing food after several levels without any) lives in `new_thing()`, see spec 06.

### 5.1 Treasure room `treas_room()`

```
rp = rooms[rnd_room()]
spots = (rp.r_max.y - 2) * (rp.r_max.x - 2) - 2     # MINTREAS = 2
if spots > 8: spots = 8                             # MAXTREAS - MINTREAS
num_monst = nm = rnd(spots) + 2                     # 2..9 objects

repeat nm times:
    find_floor(rp, &mp, 20, FALSE)                  # at most 20 attempts; * return value not checked
    tp = new_thing()                                # (the location is found first, then the object generated)
    tp.o_pos = mp
    attach(lvl_obj, tp)
    chat(mp) = tp.o_type

nm = rnd(spots) + 2
if nm < num_monst + 2: nm = num_monst + 2           # at least 2 more monsters than objects
spots = (rp.r_max.y - 2) * (rp.r_max.x - 2)
if nm > spots: nm = spots

level++                                             # monsters are generated with the level "one deeper"
repeat nm times:
    if find_floor(rp, &mp, 10, TRUE):               # at most 10 attempts; on failure this monster is skipped
        new_monster(tp, randmonster(FALSE), &mp)
        tp.t_flags |= ISMEAN                        # every monster in a treasure room is mean
        give_pack(tp)
level--
```

When `find_floor` fails to find a place for an object, the object is still put on the last random cell drawn: it may lie on top of another object, and in a maze room it may even end up in rock (Q-09).

## 6. Traps

### 6.1 Placement (`new_level()`)

```
if rnd(10) < level:                                 # chance of having traps = min(level,10)/10
    ntraps = rnd(level / 4) + 1                     # for level<4, rnd(0)=0 consumes nothing -> 1 trap
    if ntraps > 10: ntraps = 10                     # MAXTRAPS
    repeat ntraps times:
        do:
            find_floor(NULL, &pos, 0, FALSE)
        while chat(pos) != '.'                      # must be room floor (excludes maze passages)
        flat(pos) &= ~F_REAL
        flat(pos) |= rnd(8)                         # trap kind, uniform 0..7
```

(The source borrows the global `stairs` as a temporary coordinate; it is overwritten when the stairs are placed.)

(`ntraps` is a global variable assigned only when `rnd(10) < level` holds; a level without traps keeps the previous level's value. It is used only in the loop above and has no effect on the game, so it must not be read as "the number of traps on this level".)

- Traps are only on empty floor in ordinary rooms; never in passages, mazes or doorways.
- A hidden trap cell's `p_ch` is still `'.'`, so a later trap may pick the same cell again, and the kind bits are ORed together (Q-05).
- If every room that is not gone is a maze, this loops forever (Q-06, extremely unlikely; the remake places no traps in that case). It also loops forever when the ordinary rooms are completely filled and no empty floor is left (Q-70; the remake gives up on the remaining traps).

### 6.2 Kinds

| Number | Constant | Name (`tr_name`) | Probability |
|---|---|---|---|
| 0 | `T_DOOR` | a trapdoor | 1/8 |
| 1 | `T_ARROW` | an arrow trap | 1/8 |
| 2 | `T_SLEEP` | a sleeping gas trap | 1/8 |
| 3 | `T_BEAR` | a beartrap | 1/8 |
| 4 | `T_TELEP` | a teleport trap | 1/8 |
| 5 | `T_DART` | a poison dart trap | 1/8 |
| 6 | `T_RUST` | a rust trap | 1/8 |
| 7 | `T_MYST` | a mysterious trap | 1/8 |

### 6.3 Triggering `be_trapped(tc)` (`move.c`)

When it triggers (`do_move()`): the cell the player is moving onto is a hidden trap ("`F_REAL` cleared and `winat` is `'.'`"), or a trap already shown as `'^'`. While levitating neither triggers (and a hidden trap is not revealed either). See the movement rules in spec 08.

```
if player has ISLEVIT: return T_RUST                 # nothing happens
running = FALSE; count = 0
chat(tc) = '^';  flat(tc) |= F_SEEN
tr = flat(tc) & F_TMASK
switch tr:
  T_DOOR:  level++; new_level(); msg("you fell into a trap!")
  T_BEAR:  no_move += 3 (BEARTIME); msg("you are caught in a bear trap")
  T_MYST:  switch rnd(11):                          # message only, no game effect
             0: "you are suddenly in a parallel dimension"
             1: "the light in here suddenly seems %s"   <- rainbow[rnd(27)]
             2: "you feel a sting in the side of your neck"
             3: "multi-colored lines swirl around you, then fade"
             4: "a %s light flashes in your eyes"       <- rainbow[rnd(27)]
             5: "a spike shoots past your ear!"
             6: "%s sparks dance across your armor"     <- rainbow[rnd(27)]
             7: "you suddenly feel very thirsty"
             8: "you feel time speed up suddenly"
             9: "time now seems to be going slower"
            10: "you pack turns %s!"                    <- rainbow[rnd(27)]
  T_SLEEP: no_command += 5 (SLEEPTIME); player.t_flags &= ~ISRUN
           msg("a strange white mist envelops you and you fall asleep")
  T_ARROW: if swing(pstats.s_lvl - 1, pstats.s_arm, 1):      # to-hit check see 04; note it uses pstats.s_arm (Q-29)
               pstats.s_hpt -= roll(1, 6)
               if pstats.s_hpt <= 0: msg("an arrow killed you"); death('a')
               else: msg("oh no! An arrow shot you")
           else:
               create 1 arrow (init_weapon(ARROW), then set o_count to 1), o_pos = hero
               fall(arrow, FALSE)                    # lands around the player, spec 06
               msg("an arrow shoots past you")
  T_TELEP: teleport()                                # spec 03; afterwards '^' is drawn at the old position
  T_DART:  if not swing(pstats.s_lvl + 1, pstats.s_arm, 1):
               msg("a small dart whizzes by your ear and vanishes")
           else:
               pstats.s_hpt -= roll(1, 4)
               if pstats.s_hpt <= 0: msg("a poisoned dart killed you"); death('d')
               if not wearing R_SUSTSTR and not save(VS_POISON): chg_str(-1)
               msg("a small dart just hit you in the shoulder")
  T_RUST:  msg("a gush of water hits you on the head"); rust_armor(cur_armor)     # spec 04
flush_type()
return tr
```

Traps are not single-use: once stepped on they are shown as `'^'`, and stepping on them again triggers them again. After `T_DOOR` or `T_TELEP` the player does not end up on the trap cell (`do_move` returns immediately). The arrow trap's `init_weapon(ARROW)` consumes one `rnd(8)` and takes a new group number.

## 7. Stairs and the player's start position

```
find_floor(NULL, &stairs, 0, FALSE)                 # empty room floor or maze passage cell
chat(stairs) = '%'
```

- Each level has a single staircase, used for both going down and going up (`>` goes down; `<` goes up while carrying the Amulet).
- The stairs can cover a hidden trap cell, which disables that trap for good (Q-08).
- Player start position `find_floor(NULL, &hero, 0, TRUE)`: any cell inside a room with no monster that can be stepped on; it may be on an object, gold, the stairs or a hidden trap (nothing is picked up / triggered automatically).

## 8. Going up

While carrying the Amulet, `<` does `level--` and calls `new_level()`: the level above is **newly generated at random**, not the old level the player walked through (Q-14). At that point `level < max_level`, so there are no objects and no gold, and monsters carry nothing (the `level >= max_level` condition in `give_pack`). Reaching `level` 0 wins the game (spec 07).
