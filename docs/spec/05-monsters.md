# 05 Monsters

> Sources: `extern.c` (`monsters[]`), `monsters.c` (all), `chase.c` (all), `move.c` (`rndmove`, `door_open`), `misc.c` (`rnd_thing`, `aggravate`), `fight.c` (special attacks, see spec 04).

## 1. Data tables

### 1.1 `monsters[26]` (`extern.c`, copied verbatim)

Every monster has strength `s_str = 10` (macro `XX`); the hit point placeholder `___ = 1` in the table is not used, actual hit points are rolled at creation.

| Letter | Name | `m_carry` | Flags | Experience | Level | Armor | Damage string |
|---|---|---|---|---|---|---|---|
| A | aquator | 0 | ISMEAN | 20 | 5 | 2 | `0x0/0x0` |
| B | bat | 0 | ISFLY | 1 | 1 | 3 | `1x2` |
| C | centaur | 15 | - | 17 | 4 | 4 | `1x2/1x5/1x5` |
| D | dragon | 100 | ISMEAN | 5000 | 10 | -1 | `1x8/1x8/3x10` |
| E | emu | 0 | ISMEAN | 2 | 1 | 7 | `1x2` |
| F | venus flytrap | 0 | ISMEAN | 80 | 8 | 3 | `%%%x0` (5 characters: three percent signs, `x`, `0`) |
| G | griffin | 20 | ISMEAN, ISFLY, ISREGEN | 2000 | 13 | 2 | `4x3/3x5` |
| H | hobgoblin | 0 | ISMEAN | 3 | 1 | 5 | `1x8` |
| I | ice monster | 0 | - | 5 | 1 | 9 | `0x0` |
| J | jabberwock | 70 | - | 3000 | 15 | 6 | `2x12/2x4` |
| K | kestrel | 0 | ISMEAN, ISFLY | 1 | 1 | 7 | `1x4` |
| L | leprechaun | 0 | - | 10 | 3 | 8 | `1x1` |
| M | medusa | 40 | ISMEAN | 200 | 8 | 2 | `3x4/3x4/2x5` |
| N | nymph | 100 | - | 37 | 3 | 9 | `0x0` |
| O | orc | 15 | ISGREED | 5 | 1 | 6 | `1x8` |
| P | phantom | 0 | ISINVIS | 120 | 8 | 3 | `4x4` |
| Q | quagga | 0 | ISMEAN | 15 | 3 | 3 | `1x5/1x5` |
| R | rattlesnake | 0 | ISMEAN | 9 | 2 | 3 | `1x6` |
| S | snake | 0 | ISMEAN | 2 | 1 | 5 | `1x3` |
| T | troll | 50 | ISREGEN, ISMEAN | 120 | 6 | 4 | `1x8/1x8/2x6` |
| U | black unicorn | 0 | ISMEAN | 190 | 7 | -2 | `1x9/1x9/2x9` |
| V | vampire | 20 | ISREGEN, ISMEAN | 350 | 8 | 1 | `1x10` |
| W | wraith | 0 | - | 55 | 5 | 4 | `1x6` |
| X | xeroc | 30 | - | 100 | 7 | 7 | `4x4` |
| Y | yeti | 30 | - | 50 | 4 | 6 | `1x6/1x6` |
| Z | zombie | 0 | ISMEAN | 6 | 2 | 8 | `1x8` |

- `m_carry`: percentage chance of carrying one object when created; it is also the probability parameter for whether the monster "goes to pick up objects on the floor" (section 5.5).
- No code reads `ISREGEN`: **monsters do not regenerate hit points** (Q-45).
- The venus flytrap's damage string is rewritten during play (spec 04 §5.1, Q-28).

### 1.2 Level ranges (`monsters.c`)

```
lvl_mons  = [K, E, B, S, H, I, R, O, Z, L, C, Q, A, N, Y, F, T, W, P, X, U, M, V, G, J, D]     # index 0..25
wand_mons = [K, E, B, S, H, -, R, O, Z, -, C, Q, A, -, Y, -, T, W, P, -, U, M, V, G, J, -]     # '-' is 0: not a wandering monster

randmonster(wander):
    mons = wand_mons if wander else lvl_mons
    do:
        d = level + (rnd(10) - 6)           # level-6 .. level+3
        if d < 0:  d = rnd(5)               # 0..4
        if d > 25: d = rnd(5) + 21          # 21..25
    while mons[d] == 0                      # empty slot in the wandering table: draw again
    return mons[d]
```

The monster at index k can be drawn directly on levels `k-3 .. k+6` (on each level the 10 candidate indexes are equally likely); in addition, on the first 5 levels a negative index is redrawn among indexes 0..4, and from level 23 on an index >25 is redrawn among indexes 21..25. Kinds that are never wandering monsters: I, L, N, F, X, D.

| Index | Monster | Levels drawn directly | Index | Monster | Levels drawn directly |
|---|---|---|---|---|---|
| 0 | K | 1-6 | 13 | N | 10-19 |
| 1 | E | 1-7 | 14 | Y | 11-20 |
| 2 | B | 1-8 | 15 | F | 12-21 |
| 3 | S | 1-9 | 16 | T | 13-22 |
| 4 | H | 1-10 | 17 | W | 14-23 |
| 5 | I | 2-11 | 18 | P | 15-24 |
| 6 | R | 3-12 | 19 | X | 16-25 |
| 7 | O | 4-13 | 20 | U | 17-26 |
| 8 | Z | 5-14 | 21 | M | 18 on |
| 9 | L | 6-15 | 22 | V | 19 on |
| 10 | C | 7-16 | 23 | G | 20 on |
| 11 | Q | 8-17 | 24 | J | 21 on |
| 12 | A | 9-18 | 25 | D | 22 on |

(Indexes 21..25 remain possible from level 23 on through the ">25 redraw". Treasure rooms draw monsters for `level+1`.)

### 1.3 Creation `new_monster(tp, type, cp)`

```
lev_add = max(0, level - 26)
attach(mlist, tp)                           # inserted at the head of the monster list
tp.t_type = tp.t_disguise = type
tp.t_pos = cp
tp.t_oldch = the character currently shown on the screen at cp
tp.t_room = roomin(cp)
moat(cp) = tp
tp.s_lvl   = table.level + lev_add
tp.s_maxhp = tp.s_hpt = roll(tp.s_lvl, 8)   # * level d8
tp.s_arm   = table.armor - lev_add
tp.s_dmg   = a copy of table.damage string
tp.s_str   = 10
tp.s_exp   = table.experience + lev_add * 10 + exp_add(tp)
tp.t_flags = table.flags
if level > 29: tp.t_flags |= ISHASTE
tp.t_turn = TRUE
tp.t_pack = NULL
if player wears R_AGGR: runto(cp)           # wakes up and chases at once (may consume random numbers, see find_dest)
if type == 'X': tp.t_disguise = rnd_thing() # * the xeroc's disguise

exp_add(tp):
    mod = tp.s_maxhp / 8  if tp.s_lvl == 1  else  tp.s_maxhp / 6        # integer division
    if tp.s_lvl > 9:   mod *= 20
    elif tp.s_lvl > 6: mod *= 4
    return mod
```

A new monster is **asleep** by default (no `ISRUN`), and `t_dest` is not set.

```
rnd_thing():                                # misc.c
    list = ['!', '?', '=', '/', ':', ')', ']', '%', '*', ',']
    return list[rnd(10)] if level >= 26 else list[rnd(9)]      # no Amulet before level 26
```

### 1.4 Carried objects `give_pack(tp)`

```
if level >= max_level and rnd(100) < table[tp.t_type].m_carry:
    attach(tp.t_pack, new_thing())          # spec 06 §2
```

When `level < max_level` (on the way back up with the Amulet) monsters carry nothing, and `rnd(100)` is not consumed. Callers: monsters in rooms from `do_rooms()`, treasure room monsters. Wandering monsters, monsters created by a scroll and monsters produced by polymorph do not call it.

## 2. Sleeping and waking

### 2.1 `wake_monster(y, x)`

```
tp = moat(y, x)
if tp lacks ISRUN and rnd(3) != 0 and tp has ISMEAN and tp lacks ISHELD
   and player does not wear R_STEALTH and player lacks ISLEVIT:
    tp.t_dest = &hero
    tp.t_flags |= ISRUN

# the medusa's gaze
if tp.t_type == 'M' and player not blind and player not hallucinating and tp lacks ISFOUND and tp lacks ISCANC and tp has ISRUN:
    if (proom is not dark) or dist(y, x, hero) < 3:
        tp.t_flags |= ISFOUND               # each medusa gazes only once
        if not save(VS_MAGIC):
            if player already confused: lengthen(unconfuse, spread(20))
            else:          fuse(unconfuse, 0, spread(20), AFTER)
            player.t_flags |= ISHUH
            msg("<monster name>'s gaze has confused you")        # when the monster name is "it", written "its gaze..."

# greedy monsters go to guard the gold
if tp has ISGREED and tp lacks ISRUN:
    tp.t_flags |= ISRUN
    tp.t_dest = &proom.r_gold if proom.r_goldval != 0 else &hero        # note: the gold of the room the player is in (Q-41)
return tp
```

- The conditions short-circuit in source order: as long as the monster lacks `ISRUN`, `rnd(3)` is called (whether or not it is `ISMEAN`).
- A mean (`ISMEAN`) monster wakes up with probability 2/3 each time it is "seen"; non-mean monsters do not wake up this way (except the orc: it always wakes and goes to guard the gold).
- A ring of stealth or levitation keeps mean monsters from waking up this way; so does being held by a hold monster scroll.

### 2.2 When `wake_monster` is called

| When | Scope | Where |
|---|---|---|
| `look(TRUE)` before each command is read; after reading a scroll; when `teleport()` lands in the same room | monsters on the cells in the 3x3 centred on the player that "can be seen" (filtering rules in spec 08 §4.2), including invisible monsters that cannot be seen; but skipped if the player has `SEEMONST` and the monster is invisible | `misc.c look()` |
| `door_open(rp)` called by `enter_room()`, `leave_room()` | every cell inside the room (walls included) whose `winat` is an uppercase letter (a xeroc disguised as an object does not count); gone rooms / passages are not processed | `move.c door_open()` |

### 2.3 `runto(runner)`: forced wake-up and chase

```
tp = moat(runner)
tp.t_flags |= ISRUN
tp.t_flags &= ~ISHELD
tp.t_dest = find_dest(tp)                   # section 5.5
```

Callers: a player attack (`fight()`, before rolling), `aggravate()` (the aggravate monsters scroll, putting on a ring of aggravate monster: for every monster in `mlist`), creation of a new monster while wearing a ring of aggravate monster, creation of a wandering monster, being grazed by the player's bolt (when the save succeeds), a hit by a wand of haste monster / slow monster, a monster not killed by a wand of drain life.

## 3. Wandering monsters `wanderer()`

```
tp = new_item()
do:
    find_floor(NULL, &cp, 0, TRUE)
while roomin(cp) == proom                   # never appears in the player's room / passage
new_monster(tp, randmonster(TRUE), &cp)
(if the player has SEEMONST: draw it in reverse video on the screen; when hallucinating draw rnd(26)+'A')
runto(tp.t_pos)                             # awake on creation, chases the player
```

When it triggers: see spec 03 §6. Wandering monsters carry no objects.

## 4. Monster actions: `runners()` and `move_monst()`

```
runners():                                  # the AFTER phase of every turn
    for tp in mlist (head to tail = newest first; next is fetched before the loop body):
        if tp lacks ISHELD and tp has ISRUN:
            orig_pos = tp.t_pos
            wastarget = tp has ISTARGET
            if move_monst(tp) == -1: continue                   # the monster is gone
            if tp has ISFLY and dist(hero, tp.t_pos) >= 3:        # flies and not adjacent to the player: one more pass
                move_monst(tp)
            if wastarget and tp.t_pos != orig_pos:
                tp.t_flags &= ~ISTARGET; to_death = FALSE
    (end the pending hit message)

move_monst(tp):
    if tp lacks ISSLOW or tp.t_turn:
        if do_chase(tp) == -1: return -1
    if tp has ISHASTE:
        if do_chase(tp) == -1: return -1
    tp.t_turn = not tp.t_turn
    return 0
```

| State | `do_chase` calls per turn |
|---|---|
| Normal | 1 |
| `ISHASTE` | 2 |
| `ISSLOW` | 1 every other turn (the turns where `t_turn` is true) |
| `ISSLOW` + `ISHASTE` | never both at once (the wands cancel each other, spec 06) |
| `ISFLY` (B, K, G) | if not adjacent to the player after the first pass, one more pass of `move_monst` (so `t_turn` flips twice) |
| `ISFLY` + `ISSLOW` | when not adjacent to the player, exactly one of the two passes of `move_monst` has `t_turn` true: **it still moves one cell every turn** (slowing has no effect on it); when adjacent there is only one pass, 1 every other turn |

## 5. Chasing

### 5.1 `do_chase(th)`: one action

```
rer = th.t_room                                         # the chaser's room
if th has ISGREED and rer.r_goldval == 0: th.t_dest = &hero      # the gold is gone: chase the player instead
ree = proom if th.t_dest == &hero else roomin(th.t_dest)        # the target's room
door = (chat(th.t_pos) == '+')
mindist = 32767

loop:
    if rer != ree:                                      # not in the same room: first head for the exit closest to the target
        for cp in rer.r_exit[0 .. rer.r_nexits-1]:
            curdist = dist(th.t_dest, cp)
            if curdist < mindist: this = cp; mindist = curdist
        if door:                                        # standing on a door: also consider the exits of the passage outside it
            rer = passages[flat(th.t_pos) & F_PNUM]
            door = FALSE
            continue loop                               # mindist is not reset
    else:
        this = the coordinate th.t_dest points to
        # dragon fire breath
        if th.t_type == 'D'
           and (th and hero on the same row or same column or the same 45-degree diagonal)
           and dist(th.t_pos, hero) <= 36               # BOLT_LENGTH squared
           and th lacks ISCANC
           and rnd(5) == 0:                             # DRAGONSHOT; rolled only if all the conditions before it hold
            delta = (sign(hero.y - th.y), sign(hero.x - th.x))
            fire_bolt(th.t_pos, delta, "flame")         # spec 04 §6
            running = FALSE; count = 0; quiet = 0
            if to_death and th lacks ISTARGET: to_death = FALSE; kamikaze = FALSE
            return 0                                    # breathing fire uses up this action
    break

if not chase(th, this):                                 # 5.2; FALSE = arrived / the next step is the player
    if this == hero:
        return attack(th)                               # spec 04 §5
    elif this == the coordinate th.t_dest points to:
        for obj in lvl_obj:
            if th.t_dest points exactly at obj.o_pos:   # the target is this object: pick it up
                detach from lvl_obj, attach(th.t_pack, obj)
                chat(obj.o_pos) = '#' if th.t_room is ISGONE else '.'
                th.t_dest = find_dest(th)
                break
        if th.t_type != 'F': stoprun = TRUE
else:
    if th.t_type == 'F': return 0                       # the flytrap does not move

relocate(th, ch_ret)                                    # 5.4; ch_ret is the destination cell computed by chase()
if stoprun and th.t_pos == the coordinate th.t_dest points to:
    th.t_flags &= ~ISRUN                                # reached a target other than the player: stops (equivalent to falling asleep again)
return 0
```

Notes:

- `this` is a static variable. When `rer != ree` and `rer` has no exits at all (`r_nexits == 0`, only possible for a passage that connects only to mazes / gone rooms), `this` keeps the value from the previous call (possibly for another monster) (Q-40).
- A monster standing on a door counts as being in the room (door cells have no `F_PASS`), which is why the exits on the passage side are also looked at.
- The orc's target is `&room.r_gold` (a coordinate in the room structure), not the gold object's `o_pos`, so when it walks onto the gold it does not pick it up but `stoprun`s: it stops on the gold and falls asleep. When the player comes closer, `wake_monster` sends it "to guard the gold" again; it is already there, so it stops again. Only when the gold is taken (`r_goldval == 0`) or it is attacked / aggravated does it chase the player.
- A monster whose target is an object on the floor walks onto the object and picks it up into its own pack (dropped when it dies), then `find_dest` finds the next target.
- `chase()` may choose the player's cell as the destination while the target is not the player; the monster then `relocate`s onto the player's cell (Q-37, unconfirmed).

### 5.2 `chase(tp, ee)`: choosing the next step

```
er = tp.t_pos
if (tp has ISHUH and rnd(5) != 0)                       # confused: 80% random move
   or (tp.t_type == 'P' and rnd(5) == 0)                # phantom: 20% random move
   or (tp.t_type == 'B' and rnd(2) == 0):               # bat: 50% random move        (the three conditions short-circuit in order)
    ch_ret = rndmove(tp)                                # 5.3
    curdist = dist(ch_ret, ee)
    if rnd(20) == 0: tp.t_flags &= ~ISHUH               # each random move has a 1/20 chance to end confusion (also rolled for P, B)
else:
    curdist = dist(er, ee)
    ch_ret = er                                         # default: stay in place
    plcnt = 1
    ey = min(er.y + 1, 22); ex = min(er.x + 1, 79)
    for x in er.x-1 .. ex:                              # outer loop x
        if x < 0: continue
        for y in er.y-1 .. ey:                          # inner loop y
            if not diag_ok(er, (y, x)): continue        # out of bounds, or a diagonal step blocked by a wall corner
            ch = winat(y, x)
            if not step_ok(ch): continue                # wall, rock, another monster (letter)
            if ch == '?':                               # may be a scare monster scroll
                obj = the first object in lvl_obj located at (y, x)
                if obj exists and obj.o_which == S_SCARE: continue
            if moat(y, x) exists and it is a xeroc: continue   # does not step on a disguised xeroc
            thisdist = dist((y, x), ee)
            if thisdist < curdist:
                plcnt = 1; ch_ret = (y, x); curdist = thisdist
            elif thisdist == curdist and rnd(++plcnt) == 0:      # equal distance: replace at random
                ch_ret = (y, x)
return curdist != 0 and ch_ret != hero
```

- Greedy: among the 8 neighbouring cells (plus staying in place) it picks the steppable cell with the smallest squared distance to the target; **it never takes a detour**, and when blocked it may stay put or slide sideways.
- Randomness on ties: `plcnt` starts at 1, the current cell counts as the first candidate; after that each equally distant cell replaces the choice with probability `1/plcnt`.
- The monster's own cell has its own letter as `winat` -> not steppable -> skipped (a disguised xeroc is skipped by the "is a xeroc" check instead).
- The player's cell is not excluded: its `winat` is the terrain character under the player, which is steppable. When the target is the player that cell has distance 0, so FALSE is returned and an attack is triggered.
- `diag_ok(sp, ep)`: `ep` must lie within `0 <= x < 80`, `0 < y < 23`; same row or same column is always allowed; a diagonal step requires the **map characters** of both cells `(ep.y, sp.x)` and `(sp.y, ep.x)` to be `step_ok` (no cutting diagonally past a wall corner / rock; monsters and objects do not block). Player movement uses the same rule.

### 5.3 `rndmove(who)` (`move.c`): one random step

```
y = who.y + rnd(3) - 1                                  # * y first
x = who.x + rnd(3) - 1                                  # * then x
if (y, x) == who.t_pos: return stay in place
if not diag_ok(who.t_pos, (y, x)): return stay in place
ch = winat(y, x)
if not step_ok(ch): return stay in place
if ch == '?' and the first object on that cell is a scare monster scroll: return stay in place
return (y, x)
```

A confused player uses it too (`do_move()`).

### 5.4 `relocate(th, new_loc)`

```
if new_loc != th.t_pos:
    draw th.t_oldch back at the old position on the screen
    th.t_room = roomin(new_loc)
    set_oldch(th, new_loc)                              # display only: records the character previously shown at the new position (spec 08)
    moat(old position) = NULL
    # the original meant to recompute the target here when changing rooms, but it compares the same, already updated value, so this never triggers (Q-38)
    th.t_pos = new_loc
    moat(new_loc) = th
if see_monst(th): draw th.t_disguise on the screen
elif player has SEEMONST: draw th.t_type in reverse video
```

### 5.5 `find_dest(tp)`: deciding what to chase

```
prob = table[tp.t_type].m_carry
if prob <= 0 or tp.t_room == proom or see_monst(tp):
    return &hero
for obj in lvl_obj (head to tail):
    if obj is a scare monster scroll: continue
    if roomin(obj.o_pos) == tp.t_room and rnd(100) < prob:      # rolled only for the same room
        if no monster's t_dest points exactly at this object: return &obj.o_pos
        # some monster already has its eye on it: go on to the next object.
        # the original changes the loop variable tp to "that monster" here, so later comparisons use its room (Q-39)
return &hero
```

Only the kinds with `m_carry > 0` (C, D, G, J, M, N, O, T, V, X, Y) go to pick up objects in their own room, and only when "in a different room from the player and the player cannot see it". Because `relocate` does not recompute the target (Q-38), the target is only updated by `runto()` and after picking up an object.

`pack.c add_pack()`: when the player picks up an object, every monster targeting it switches to chasing the player.

## 6. Summary of special rules per monster

| Monster | Rule | Where |
|---|---|---|
| A aquator | A hit rusts armor; does no damage itself | 04 §5.1 |
| B bat | Flies; 50% random flight at each step choice | §4, §5.2 |
| D dragon | When on the same row / column / diagonal as the player with squared distance <= 36, and the dragon is in the same "room" as its **target** (when the target is the player, that means in the same room as the player; when the target is an object, only the same room as that object is required and the player can be elsewhere, §6.1), each action has a 1/5 chance of breathing fire (6d6, can be saved against; also breathes when adjacent); immune to "flame" bolts | §5.1, §6.1, 04 §6 |
| F venus flytrap | Never moves; after a hit the player is held and cannot move; special damage rules | §5.1, 04 §5.1, Q-28 |
| G griffin | Flies | §4 |
| I ice monster | A hit freezes the player for 2..3 turns (cumulative, death by freezing above 50); does no damage itself; does not wake on its own | 04 §5.1 |
| K kestrel | Flies | §4 |
| L leprechaun | Vanishes after stealing gold on a hit; may drop a pile of gold when killed; does not wake on its own; never a wandering monster | 04 §5.1, §7 |
| M medusa | Gazes once when awake and "seen" by the player: if not saved, confusion for 19..20 turns (when entering or leaving a room the whole room counts as "seen", §6.1) | §2.1, §6.1 |
| N nymph | Vanishes after stealing a magic object on a hit; does no damage itself; does not wake on its own | 04 §5.1 |
| O orc | Greedy: on waking it first goes to guard the gold of the player's room | §2.1, §5.1 |
| P phantom | Invisible (needs "see invisible" to be seen); 20% random move at each step choice | §5.2, 08 §4.3 |
| R rattlesnake | On a hit, if the player fails the save against poison: strength -1 | 04 §5.1 |
| V vampire | 30% on a hit: maximum hit points -1d3 | 04 §5.1 |
| W wraith | 15% on a hit: level -1, maximum hit points -1d10 | 04 §5.1, Q-27 |
| X xeroc | Disguised as a random object character when created; revealed when the player bumps it in melee or it attacks the player; other monsters do not step on it; missiles and wand effects pass through it while it is disguised | §1.3, 04 §3, Q-46 |
| The rest (C E H J Q S T U Y Z) | No special abilities | |

### 6.1 Monsters that can hurt or affect the player without being adjacent (summary)

In 5.4.4 almost everything monsters do to the player happens in `attack()` (`fight.c`), and `attack()` is only called when the monster's next step is the player's cell (§5.1 `do_chase`), i.e. only when adjacent. Below are **all** the exceptions (every place in `chase.c`, `monsters.c`, `fight.c`, `sticks.c`, `move.c`, `misc.c` that changes the player's hit points, state or objects was checked one by one):

| Monster | How | Conditions (all must hold) | Effect | Where |
|---|---|---|---|---|
| D dragon | Fire breath | Awake (`ISRUN`; `runners` only moves awake monsters); the dragon's "room" is the "room" of its **target** (`rer == ree` in `do_chase()`: when the target is the player, `ree = proom`, i.e. the same room / the same passage as the player; when the target is an object, `ree = roomin(object position)`, so **the player need not be in the same room**, only the line and distance conditions below must hold; when the dragon stands on a door and the first comparison fails, it compares again using the passage outside the door); on the same row or column as the player or on the same 45-degree diagonal; squared distance <= 36 (at most 6 cells along a row / column, at most 4 along a diagonal); no `ISCANC`; `rnd(5) == 0` | `fire_bolt(dragon position, direction towards the player, "flame")`: the bolt travels 6 cells (bouncing off walls / doors / rock, bounces do not count), at first it only looks for the player (monsters in between do not block it); if the player fails `save(VS_MAGIC)`, `roll(6, 6)` is subtracted (armor is ignored), which can kill (cause of death `D`); it also interrupts running / counts and clears `quiet`. Breathing fire uses up this action (no move, no melee) | §5.1; 04 §6 |
| M medusa | Gaze | When `wake_monster` is called on it (§2.2: `look()` only looks at the 3x3 centred on the player; **on entering or leaving a room `door_open()` calls it for the monsters of the whole room**, so it works across an entire room); the player is not blind and not hallucinating; the medusa has no `ISFOUND`, no `ISCANC`, and is awake at that moment (it may have just woken up in the same call); the player's room is lit, or the squared distance is < 3 | If the save fails, confusion for `spread(20)` = 19 to 20 turns (extended if already confused). Each medusa makes this check only once in its life (`ISFOUND`), regardless of how long the player stays | §2.1 |
| Any monster, when hasted (`ISHASTE`: all monsters from level 30 on have it; wand of haste monster) | Closes in and attacks in the same turn | Two `do_chase` calls per turn (§4): at distance 2 the first one moves next to the player, the second one calls `attack()` | Equivalent to attacking from distance 2; when adjacent it attacks twice per turn | §4 |

Not among the exceptions (results of the check):

- **The flying B, K, G** can move two cells per turn (§4: a second pass only if the squared distance to the player is >= 3 after the first), but the second pass only happens if they are still not adjacent after the first, so **they do not also attack in the turn they arrive next to the player**; they have no "ranged" attack.
- The leprechaun stealing gold, the nymph vanishing after a theft, the flytrap holding the player, the ice monster freezing, the aquator rusting armor, the rattlesnake's poison, the wraith / vampire draining: all are in `attack()` and only happen when adjacent.
- A source comment says the dragon breathes fire "outside of striking range", but the code **does not exclude adjacency**: an adjacent dragon also rolls `rnd(5)` first at each action, and on success breathes fire instead of attacking in melee.
- Arrows / darts from traps do not belong to monsters (spec 07).

## 7. States on monsters

| Flag | How it is gained | Effect | How it ends |
|---|---|---|---|
| `ISRUN` | Waking (§2) | Acts every turn | Reaching a target other than the player (§5.1); hold monster scroll; wand of polymorph (resets all flags) |
| `ISHELD` | Hold monster scroll (awake monsters within the 5x5 centred on the player: clears `ISRUN`, sets `ISHELD`) | Does not act, and is not woken by `wake_monster` | Only `runto()` (being attacked, aggravated, etc.); no time limit (Q-48) |
| `ISHUH` | Hit by the player while the player has `CANHUH` | 80% random moves | 1/20 at each random move |
| `ISHASTE` / `ISSLOW` | Wand of haste monster / slow monster; haste built in from level 30 on | §4 | The opposite wand |
| `ISINVIS` | Phantoms by nature; wand of invisibility | The player needs `CANSEE` to see it | Wand of cancellation |
| `ISCANC` | Wand of cancellation | Special attacks, dragon fire and the medusa's gaze all stop working; the disguise is removed | Permanent |
| `ISTARGET` | The `f`/`F` commands | See 04 §10 | Moving or dying |
| `ISFOUND` | The medusa has gazed | No further gaze | Permanent (polymorph resets it) |

**The wand of polymorph** resets **all** of a monster's state: `new_monster()` replaces `t_flags` with the innate flags of the new kind, so every flag in the table above, including `ISHELD` (held), `ISHUH` (confused), `ISHASTE` / `ISSLOW`, `ISINVIS`, `ISCANC` (cancelled), `ISTARGET`, `ISFOUND` and `ISRUN` (it becomes asleep), is cleared; hit points, level, experience, armor and damage are rolled afresh for the new kind; only the position, `t_oldch`, the carried objects and `t_dest` are kept (spec 06 §6.4).

Monsters do not trigger traps, do not use stairs, do not open or close doors (doors have no open/closed state), can stand on objects / stairs / traps, cannot cut diagonally past wall corners, and do not regenerate hit points.
