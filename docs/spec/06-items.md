# 06 Items

> Sources: `extern.c` (the `*_info` tables, `a_class`), `things.c`, `pack.c`, `potions.c`, `scrolls.c`, `sticks.c`, `rings.c`, `weapons.c`, `armor.c`, `wizard.c` (`whatis`, `set_know`), `misc.c` (`call_it`, `chg_str`, `add_str`), `init.c`.
> "Probability" in the tables is the raw percentage from the source (after `init_probs()` it becomes cumulative); each table sums to 100 (verified). "Value" is `oi_worth`, used for scoring when the game is won (formula in spec 07).

## 1. Classes

| Character | Class | Kinds | Stackable (`ISMULT`) |
|---|---|---|---|
| `!` | potion POTION | 14 | yes |
| `?` | scroll SCROLL | 18 | yes |
| `:` | food FOOD | 2 | yes |
| `)` | weapon WEAPON | 9 | only grouped ones (arrows, darts, shuriken, daggers merge by group) |
| `]` | armor ARMOR | 8 | no |
| `=` | ring RING | 14 | no |
| `/` | wand / staff STICK | 14 | no |
| `,` | Amulet AMULET | 1 | no |
| `*` | gold GOLD | - | does not go into the pack |

## 2. Generation `new_thing()` (`things.c`)

Class probabilities `things[]`:

| Index | Class | Probability |
|---|---|---|
| 0 | potion | 26 |
| 1 | scroll | 36 |
| 2 | food | 16 |
| 3 | weapon | 7 |
| 4 | armor | 7 |
| 5 | ring | 4 |
| 6 | wand / staff | 4 |

```
new_thing():
    cur = new_item()
    cur.o_hplus = cur.o_dplus = 0
    cur.o_damage = cur.o_hurldmg = "0x0"
    cur.o_arm = 11
    cur.o_count = 1; cur.o_group = 0; cur.o_flags = 0

    kind = 2 if no_food > 3 else pick_one(things, 7)        # no food for several levels in a row: food is forced (no class roll)
    switch kind:
      0: o_type = POTION; o_which = pick_one(pot_info, 14)
      1: o_type = SCROLL; o_which = pick_one(scr_info, 18)
      2: o_type = FOOD;   no_food = 0
         o_which = 0 if rnd(10) != 0 else 1                  # 90% food ration, 10% fruit
      3: init_weapon(cur, pick_one(weap_info, 9))            # section 7
         r = rnd(100)
         if r < 10:   o_flags |= ISCURSED; o_hplus -= rnd(3) + 1      # 10%: cursed, to-hit -1..-3
         elif r < 15: o_hplus += rnd(3) + 1                           # 5%: to-hit +1..+3
      4: o_type = ARMOR; o_which = pick_one(arm_info, 8)
         o_arm = a_class[o_which]
         r = rnd(100)
         if r < 20:   o_flags |= ISCURSED; o_arm += rnd(3) + 1        # 20%: cursed, armor class 1..3 worse
         elif r < 28: o_arm -= rnd(3) + 1                             # 8%: armor class 1..3 better
      5: o_type = RING; o_which = pick_one(ring_info, 14)
         if o_which in (R_ADDSTR, R_PROTECT, R_ADDHIT, R_ADDDAM):
             o_arm = rnd(3)                                           # 0..2
             if o_arm == 0: o_arm = -1; o_flags |= ISCURSED           # 1/3: -1 and cursed
         elif o_which in (R_AGGR, R_TELEPORT):
             o_flags |= ISCURSED
         # for the other rings o_arm stays 11 (meaningless)
      6: o_type = STICK; o_which = pick_one(ws_info, 14)
         fix_stick(cur)                                               # section 6
    return cur

pick_one(info, n):
    i = rnd(100)
    return the first k with i < info[k].cumulative probability; return 0 if none is found
```

`no_food`: +1 for every level generated (`new_level()`), reset to zero when food is generated. When `no_food > 3` the next `new_thing()` is always food, including objects carried by monsters and objects in treasure rooms.

A newly generated weapon always has `o_dplus` 0 (only to-hit is adjusted); `o_dplus` can only be gained through enchant weapon scrolls.

## 3. Potions

### 3.1 Table

| # | Constant | Name | Probability | Value |
|---|---|---|---|---|
| 0 | `P_CONFUSE` | confusion | 7 | 5 |
| 1 | `P_LSD` | hallucination | 8 | 5 |
| 2 | `P_POISON` | poison | 8 | 5 |
| 3 | `P_STRENGTH` | gain strength | 13 | 150 |
| 4 | `P_SEEINVIS` | see invisible | 3 | 100 |
| 5 | `P_HEALING` | healing | 13 | 130 |
| 6 | `P_MFIND` | monster detection | 6 | 130 |
| 7 | `P_TFIND` | magic detection | 6 | 105 |
| 8 | `P_RAISE` | raise level | 2 | 250 |
| 9 | `P_XHEAL` | extra healing | 5 | 200 |
| 10 | `P_HASTE` | haste self | 5 | 190 |
| 11 | `P_RESTORE` | restore strength | 13 | 130 |
| 12 | `P_BLIND` | blindness | 5 | 5 |
| 13 | `P_LEVIT` | levitation | 6 | 75 |

### 3.2 `quaff()` (command `q`)

```
obj = get_item("quaff", POTION); return if cancelled (takes no time)
if obj.o_type != POTION:
    msg(terse? "that's undrinkable" : "yuk! Why would you want to drink that?"); return      # takes time
if obj == cur_weapon: cur_weapon = NULL
trip = player has ISHALU
leave_pack(obj, FALSE, FALSE)               # takes 1 from a stack
apply the effect (table below)
status()
call_it(&pot_info[obj.o_which])             # section 12.3: if unidentified and unnamed, asks the player for a name
```

| Potion | Effect | Identified automatically |
|---|---|---|
| confusion | `do_pot(P_CONFUSE, !trip)`: confusion for 19..20 turns. Message: `wait, what's going on here. Huh? What? Who?` (hallucinating: `what a tripy feeling!`) | if not hallucinating when quaffed |
| hallucination | If not already hallucinating: if `SEEMONST` is set, `turn_see(FALSE)`; start the `visuals` daemon (BEFORE); `seenstairs = seen_stairs()`. Then `do_pot(P_LSD, TRUE)`: 808..892 turns. Message `Oh, wow!  Everything seems so cosmic!` | always |
| poison | Wearing `R_SUSTSTR`: `you feel momentarily sick`; otherwise `chg_str(-(rnd(3)+1))` (-1..-3), `you feel very sick now`, `come_down()` (ends hallucination) | always |
| gain strength | `chg_str(1)`; `you feel stronger, now.  What bulging muscles!` | always |
| see invisible | `show = already has CANSEE`; `do_pot(P_SEEINVIS, FALSE)` (808..892 turns, message `this potion tastes like <fruit> juice`); if `!show`, `invis_on()`; `sight()` (cures blindness) | never |
| healing | `hp += roll(level, 4)`; if above the maximum: `max_hp++`, `hp = max_hp`. `sight()` (cures blindness). `you begin to feel better` | always |
| monster detection | Sets `SEEMONST`; `fuse(turn_see, TRUE, 20, AFTER)`; `turn_see(FALSE)` draws all monsters on the screen; if there is no monster at all that "could not be seen before": `you have a strange feeling for a moment, then it passes` (hallucinating: `normal`) | never (Q-23) |
| magic detection | If there are objects on the floor of this level: on an overlay window, mark with `$` the position of every magic object (`is_magic`) on the floor and of every monster with a magic object in its pack. If anything is marked, show `You sense the presence of magic on this level.--More--` (closed with space, not written into map memory); otherwise `you have a strange feeling...` | when something is marked |
| raise level | `you suddenly feel much more skillful`; `raise_level()` (spec 07) | always |
| extra healing | `hp += roll(level, 8)`; if above the maximum: if `hp > max_hp + level + 1`, `max_hp++`; then `max_hp++`, `hp = max_hp`. `sight()`; `come_down()`. `you begin to feel much better` | always |
| haste self | **Takes no time** (`after = FALSE`); `add_haste(TRUE)` (spec 03 §3.1); on success `you feel yourself moving much faster` | always |
| restore strength | First subtract the bonus of any worn `R_ADDSTR`; if below the highest value reached, `max_stats.s_str`, restore it to the highest; then add the ring bonus back (each step is clamped to 3..31 by `add_str`). `hey, this tastes great.  It make you feel warm all over` | never |
| blindness | `do_pot(P_BLIND, TRUE)`: 808..892 turns. `a cloak of darkness falls around you` (hallucinating: `oh, bummer!  Everything is dark!  Help!`) | always |
| levitation | `do_pot(P_LEVIT, TRUE)`: 29..31 turns. `you start to float in the air` (hallucinating: `oh, wow!  You're floating in the air!`) | always |

For `do_pot` see spec 03 §2.4; for the display details of `turn_see`, `invis_on` and `seen_stairs` see spec 08.

A detail of magic detection: the whole logic is wrapped in `if (lvl_obj != NULL)`, so when there is not a single object on the floor, monster packs are not checked either.

## 4. Scrolls

### 4.1 Table

| # | Constant | Name | Probability | Value |
|---|---|---|---|---|
| 0 | `S_CONFUSE` | monster confusion | 7 | 140 |
| 1 | `S_MAP` | magic mapping | 4 | 150 |
| 2 | `S_HOLD` | hold monster | 2 | 180 |
| 3 | `S_SLEEP` | sleep | 3 | 5 |
| 4 | `S_ARMOR` | enchant armor | 7 | 160 |
| 5 | `S_ID_POTION` | identify potion | 10 | 80 |
| 6 | `S_ID_SCROLL` | identify scroll | 10 | 80 |
| 7 | `S_ID_WEAPON` | identify weapon | 6 | 80 |
| 8 | `S_ID_ARMOR` | identify armor | 7 | 100 |
| 9 | `S_ID_R_OR_S` | identify ring, wand or staff | 10 | 115 |
| 10 | `S_SCARE` | scare monster | 3 | 200 |
| 11 | `S_FDET` | food detection | 2 | 60 |
| 12 | `S_TELEP` | teleportation | 5 | 165 |
| 13 | `S_ENCH` | enchant weapon | 8 | 150 |
| 14 | `S_CREATE` | create monster | 4 | 75 |
| 15 | `S_REMOVE` | remove curse | 7 | 105 |
| 16 | `S_AGGR` | aggravate monsters | 3 | 20 |
| 17 | `S_PROTECT` | protect armor | 2 | 250 |

### 4.2 `read_scroll()` (command `r`)

```
obj = get_item("read", SCROLL); return if cancelled (takes no time)
if obj.o_type != SCROLL:
    msg(terse? "nothing to read" : "there is nothing on it to read"); return                 # takes time
if obj == cur_weapon: cur_weapon = NULL
leave_pack(obj, FALSE, FALSE)
apply the effect (table below)
look(TRUE); status()
call_it(&scr_info[obj.o_which])
```

Neither blindness nor confusion prevents reading scrolls (the source has no check at all).

| Scroll | Effect | Identified automatically |
|---|---|---|
| monster confusion | Sets `CANHUH` on the player; `your hands begin to glow <red>` (the colour goes through `pick_color`: random when hallucinating) | never |
| magic mapping | `oh, now this scroll has a map on it`; see 4.3 | always |
| hold monster | Every monster with `ISRUN` in the 5x5 centred on the player (`x` outer loop `hero.x-2..+2`, `y` inner loop): clear `ISRUN`, set `ISHELD`. If any: `the monster freezes` / `the monsters around you freeze`; if none: `you feel a strange sense of loss` | if at least one is held |
| sleep | `no_command += rnd(5) + 4` (4..8); clears the player's `ISRUN`; `you fall asleep` | always |
| enchant armor | If wearing armor: `o_arm--` (1 better), clear the curse, `your armor glows <silver> for a moment`. Not wearing armor: no message at all | never |
| identify x 5 | Identifies itself; `this scroll is an <name> scroll`; `whatis(TRUE, class)` (section 12.4) forces the player to pick an object of the matching class to identify | always |
| scare monster | Useless when read: `you hear maniacal laughter in the distance`. For its real use see section 11.4 | never |
| food detection | On an overlay window, marks every food object on the floor of this level with `:`. If any: `Your nose tingles and you smell food.--More--`; if none: `your nose tingles` | when there is food |
| teleportation | `teleport()` (spec 03 §8) | if the room changed after teleporting |
| enchant weapon | If what is wielded is of the weapon class: clear the curse; if `rnd(2) == 0` then `o_hplus++` else `o_dplus++`; `your <weapon name> glows <blue> for a moment`. Otherwise `you feel a strange sense of loss` | never |
| create monster | See 4.4 | never |
| remove curse | Clears `ISCURSED` on the armor worn, the wielded weapon and the left and right rings (equipment not in use in the pack is not affected). `you feel as if somebody is watching over you` (hallucinating: `you feel in touch with the Universal Onenes`) | never |
| aggravate monsters | `aggravate()`: `runto()` for every monster on the level; `you hear a high pitched humming noise` | never |
| protect armor | If wearing armor: set `ISPROT` (no more rusting), `your armor is covered by a shimmering <gold> shield`; otherwise `you feel a strange sense of loss` | never |

### 4.3 Magic mapping

```
for y in 1..22:
    for x in 0..79:
        pp = map cell (y, x); ch = pp.p_ch
        switch ch:
          '+', '%':  show ch
          '-', '|':  if no F_REAL: pp.p_ch = ch = '+'; set F_REAL          # a secret door permanently becomes a real door
                     show ch
          ' ':       if F_REAL: go to "other"
                     set F_REAL; pp.p_ch = '#'; set F_SEEN; show '#'          # a hidden passage cell becomes a real passage
          '#':       if no F_REAL: pp.p_ch = '#'
                     set F_SEEN|F_REAL; show '#'
          '.':       if F_REAL: not shown
                     else: pp.p_ch = '^'; set F_SEEN|F_REAL; show '^'        # a hidden trap becomes a known trap
          other:     if F_PASS: handled like the '#' branch (shows '#', p_ch unchanged)
                     else: not shown
        if shown:
            if a monster is on the cell: monster.t_oldch = shown character
            if no monster on the cell or player lacks SEEMONST: draw the shown character at screen (y, x)       # overwrites a monster letter already on the screen (Q-60)
```

Result: the walls, doors (including former secret doors), passages (including mazes and formerly hidden cells), stairs and traps of the whole level are drawn into map memory. Room floors, objects, gold and monsters are **not shown**.

### 4.4 Create monster

```
i = 0
for y in hero.y-1 .. hero.y+1:
    for x in hero.x-1 .. hero.x+1:
        if (y, x) == hero: continue
        ch = winat(y, x)
        if step_ok(ch):
            if ch == '?' and find_obj(y, x).o_which == S_SCARE: continue      # null pointer risk, see Q-46
            if rnd(++i) == 0: mp = (y, x)
if i == 0: msg("you hear a faint cry of anguish in the distance")
else: new_monster(new object, randmonster(FALSE), mp)                         # the monster created is asleep and carries no objects
```

## 5. Rings

### 5.1 Table

| # | Constant | Name | Probability | Base value | Bonus | Cursed when generated |
|---|---|---|---|---|---|---|
| 0 | `R_PROTECT` | protection | 9 | 400 | -1 / +1 / +2 | when -1 |
| 1 | `R_ADDSTR` | add strength | 9 | 400 | same | when -1 |
| 2 | `R_SUSTSTR` | sustain strength | 5 | 280 | - | no |
| 3 | `R_SEARCH` | searching | 10 | 420 | - | no |
| 4 | `R_SEEINVIS` | see invisible | 10 | 310 | - | no |
| 5 | `R_NOP` | adornment | 1 | 10 | - | no |
| 6 | `R_AGGR` | aggravate monster | 10 | 10 | - | yes |
| 7 | `R_ADDHIT` | dexterity | 8 | 440 | -1 / +1 / +2 | when -1 |
| 8 | `R_ADDDAM` | increase damage | 8 | 400 | same | when -1 |
| 9 | `R_REGEN` | regeneration | 4 | 460 | - | no |
| 10 | `R_DIGEST` | slow digestion | 9 | 240 | - | no |
| 11 | `R_TELEPORT` | teleportation | 5 | 30 | - | yes |
| 12 | `R_STEALTH` | stealth | 7 | 470 | - | no |
| 13 | `R_SUSTARM` | maintain armor | 5 | 380 | - | no |

Actual value = base value + the value of the stone assigned in this game (`init_stones()`, spec 01 §2.5). The bonus is stored in `o_arm`; each of the three values has probability 1/3.

### 5.2 Effects

| Ring | Effect | Where |
|---|---|---|
| protection | When attacked, the bonus is subtracted from armor class; the difficulty of saves against magic is reduced by the bonus | 04 §2, §6.1 |
| add strength | Putting it on: `chg_str(+bonus)`; removing it: `chg_str(-bonus)` | `ring_on`, `dropcheck` |
| sustain strength | Poison potions, rattlesnakes and poison darts do not lower strength | `ISWEARING(R_SUSTSTR)` in various places |
| searching | Automatically `search()` once at the end of every turn (per ring) | 03 §1 |
| see invisible | Putting it on: `invis_on()` (sets `CANSEE`); removing it: `unsee()` and `extinguish(unsee)` (Q-24) | `ring_on`, `dropcheck` |
| adornment | None | |
| aggravate monster | `aggravate()` when put on; afterwards every newly created monster is `runto`'d as soon as it is born | `ring_on`, `new_monster` |
| dexterity | To-hit bonus when attacking with the wielded weapon | 04 §2 |
| increase damage | Damage bonus when attacking with the wielded weapon | 04 §2 |
| regeneration | +1 hit point every turn (and disables natural healing, Q-25) | 03 §5 |
| slow digestion | Each turn a 1/2 chance of consuming 1 less point of food | 03 §4.3 |
| teleportation | Each turn a 1/50 chance of random teleportation | 03 §1 |
| stealth | Mean (`ISMEAN`) monsters do not wake up because the player comes near. **No effect on orcs (O, `ISGREED`)**: the gold-greed part of `wake_monster()` ignores the ring of stealth (it also ignores levitation and does not roll `rnd(3)`); the orc wakes as soon as the player is in view and goes to guard the gold or chases the player | 05 §2.1 |
| maintain armor | Armor does not rust | 04 §8 |

For the food cost of rings see spec 03 §4.3. The to-hit / damage rings only apply when "the object used to attack is the object currently wielded" (`weap == cur_weapon`), i.e. only to melee with the wielded object: bare hands get no bonus; throwing gets none either (before the wielded object is thrown, `dropcheck()` has already unwielded it) (04 §2).

### 5.3 Putting on `ring_on()` (`P`) / removing `ring_off()` (`R`)

```
ring_on():
    obj = get_item("put on", RING); return if cancelled
    if obj.o_type != RING:
        msg(terse? "not a ring" : "it would be difficult to wrap that around a finger"); return
    if is_current(obj): return                          # already in use: "That's already in use"
    if both hands empty: ring = gethand(); return if ESC is pressed         # prompt "left hand or right hand? ", answer l/L or r/R
    elif left hand empty: ring = LEFT
    elif right hand empty: ring = RIGHT
    else: msg(terse? "wearing two" : "you already have a ring on each hand"); return
    cur_ring[ring] = obj
    R_ADDSTR: chg_str(obj.o_arm);  R_SEEINVIS: invis_on();  R_AGGR: aggravate()
    msg((not terse: "you are now wearing ") + "<object name> (<letter>)")

ring_off():
    if both hands empty: msg(terse? "no rings" : "you aren't wearing any rings"); return
    if only one ring is worn it is that one; if both are worn, gethand(), return on ESC
    if dropcheck(obj): msg("was wearing <object name>(<letter>)")
```

All of the branches above (including the failing ones) take time; only a cancelled `get_item` takes no time (spec 08 §2). Putting on a ring does not identify it.

## 6. Wands and staffs

### 6.1 Table

| # | Constant | Name | Probability | Value | Initial charges |
|---|---|---|---|---|---|
| 0 | `WS_LIGHT` | light | 12 | 250 | rnd(10)+10 (10..19) |
| 1 | `WS_INVIS` | invisibility | 6 | 5 | rnd(5)+3 (3..7) |
| 2 | `WS_ELECT` | lightning | 3 | 330 | 3..7 |
| 3 | `WS_FIRE` | fire | 3 | 330 | 3..7 |
| 4 | `WS_COLD` | cold | 3 | 330 | 3..7 |
| 5 | `WS_POLYMORPH` | polymorph | 15 | 310 | 3..7 |
| 6 | `WS_MISSILE` | magic missile | 10 | 170 | 3..7 |
| 7 | `WS_HASTE_M` | haste monster | 10 | 5 | 3..7 |
| 8 | `WS_SLOW_M` | slow monster | 11 | 350 | 3..7 |
| 9 | `WS_DRAIN` | drain life | 9 | 300 | 3..7 |
| 10 | `WS_NOP` | nothing | 1 | 5 | 3..7 |
| 11 | `WS_TELAWAY` | teleport away | 6 | 340 | 3..7 |
| 12 | `WS_TELTO` | teleport to | 6 | 50 | 3..7 |
| 13 | `WS_CANCEL` | cancellation | 5 | 280 | 3..7 |

```
fix_stick(cur):
    cur.o_damage  = "2x3" if ws_type[cur.o_which] == "staff" else "1x1"       # damage when swung as a weapon
    cur.o_hurldmg = "1x1"
    cur.o_charges = rnd(10) + 10 if cur.o_which == WS_LIGHT else rnd(5) + 3
```

Whether each kind is a wand or a staff is random per game (spec 01 §2.6). The number of charges is stored in the `o_arm` field. There is no way to recharge (except in wizard mode).

### 6.2 `do_zap()` (command `z` + direction)

First `get_dir()` gets the direction `delta` (when confused, 20% chance it is replaced by a random direction; cancelling takes no time), then:

```
obj = get_item("zap with", STICK); return if cancelled
if obj.o_type != STICK: after = FALSE; msg("you can't zap with that!"); return        # takes no time
if obj.o_charges == 0: msg("nothing happens"); return                                 # takes time
apply by kind (below)
obj.o_charges--
```

"Find the target along the direction" (used for invisibility, polymorph, teleport, cancellation, haste, slow):

```
(y, x) = hero
while step_ok(winat(y, x)): (y, x) += delta
tp = moat(y, x)                             # the monster on the first cell that cannot be stepped on; no target if it is a wall / rock
```

There is no range limit. A xeroc disguised as an object is passed through (Q-46).

| Kind | Effect | Identified automatically |
|---|---|---|
| light | In a passage / maze (`proom` is `ISGONE`): `the corridor glows and then fades`. Otherwise clear the room's `ISDARK`, redraw with `enter_room(&hero)`, `the room is lit` (when not terse, plus ` by a shimmering <blue> light`) | always |
| drain life | If `hp < 2`: `you are too weak to use it`, **returns at once, no charge used**. Otherwise `drain()` (6.3) | never |
| invisibility | Sets `ISINVIS` on the target; if that cell is visible, draws `t_oldch` back on the screen | never |
| polymorph | See 6.4 (**all** of the monster's state and flags are reset: held, confused, hasted / slowed, cancelled and invisible are all cleared, and it becomes a new, sleeping monster) | if the new monster can be seen |
| cancellation | Sets `ISCANC` on the target, clears `ISINVIS` and `CANHUH`, `t_disguise = t_type`; redraws if visible | never |
| teleport away | `do find_floor(NULL, &pos, 0, TRUE) while pos == hero`; target `t_dest = &hero`, set `ISRUN`, `relocate(tp, pos)` | never |
| teleport to | Destination `pos = hero + delta` (the cell next to the player, not checked for occupancy); the rest as above | never |
| magic missile | See 6.5 | always |
| haste monster | If the target has `ISSLOW`, clear it, otherwise set `ISHASTE`; then `runto(target position)` | never |
| slow monster | If the target has `ISHASTE`, clear it, otherwise set `ISSLOW`; `t_turn = TRUE`; then `runto`. Flying monsters (B, K, G) still move one cell every turn after being slowed, when not adjacent to the player (spec 05 §4) | never |
| lightning / fire / cold | `fire_bolt(&hero, &delta, "bolt" / "flame" / "ice")` (spec 04 §6) | always |
| nothing | None | never |

For invisibility, polymorph, teleport and cancellation: if the target is a venus flytrap (`t_type == 'F'`), the player's `ISHELD` is cleared first.

### 6.3 `drain()`

```
corp = passages[flat(hero) & F_PNUM] if chat(hero) == '+' else NULL       # standing on a door: include the passage outside it
inpass = proom is ISGONE
target list = the monsters in mlist that satisfy one of the following (in mlist order; the original uses an array drainee[40] and does not check the count when writing, so more than 40 overflows it; the remake sets no limit, per Q-75):
    mp.t_room == proom
    mp.t_room == corp
    inpass and the monster stands on a door and the passage that door connects to is proom
if the list is empty: msg("you have a tingling feeling"); return       # a charge is still used
pstats.s_hpt /= 2                                                      # integer division
cnt = pstats.s_hpt / number of targets
for mp in the list:
    mp.s_hpt -= cnt
    if mp.s_hpt <= 0: killed(mp, see_monst(mp))
    else: runto(mp.t_pos)
```

### 6.4 Polymorph

```
pp = tp.t_pack                              # keep the pack
detach tp from mlist
if visible, draw the map character back on that cell
oldch = tp.t_oldch
new_monster(tp, rnd(26) + 'A', (y, x))      # all 26 kinds equally likely, regardless of level; all attributes and flags reset (it becomes asleep)
if visible, draw the new letter
tp.t_oldch = oldch; tp.t_pack = pp
ws_info[WS_POLYMORPH].oi_know |= see_monst(tp)
```

The new monster rolls hit points and experience afresh; `t_dest` keeps its old value; turning into a xeroc gives it a new disguise (Q-44).

### 6.5 Magic missile

```
bolt (static object): o_type = '*', o_hurldmg = "1x4", o_hplus = 100, o_dplus = 1, o_flags = ISMISL
if cur_weapon != NULL: bolt.o_launch = cur_weapon.o_which       # otherwise keeps the previous value (initially 0)
do_motion(&bolt, delta)                                         # flies like a thrown object, spec 04 §4
tp = moat(bolt.o_pos)
if tp != NULL and not save_throw(VS_MAGIC, tp):
    hit_monster(bolt.o_pos, &bolt)                              # fight(..., thrown=TRUE)
else:
    msg(terse? "missle vanishes" : "the missle vanishes with a puff of smoke")
```

Resolved by the rules of spec 04 §2: when anything is held in hand, `cur_weapon.o_which == bolt.o_launch` holds -> `1x4` is used, to-hit +100, damage +1, **plus the to-hit / damage bonuses of the wielded object**; when bare-handed it falls through to `o_damage` (an empty string) -> no attack is rolled at all -> always `you missed <monster>` (Q-30).

## 7. Weapons

### 7.1 Table (`extern.c weap_info`, `weapons.c init_dam`)

| # | Constant | Name | Probability | Value | Swing damage | Thrown damage | Launcher | Flags | Number generated |
|---|---|---|---|---|---|---|---|---|---|
| 0 | `MACE` | mace | 11 | 8 | 2x4 | 1x3 | - | - | 1 |
| 1 | `SWORD` | long sword | 11 | 15 | 3x4 | 1x2 | - | - | 1 |
| 2 | `BOW` | short bow | 12 | 15 | 1x1 | 1x1 | - | - | 1 |
| 3 | `ARROW` | arrow | 12 | 1 | 1x1 | 2x3 | short bow | ISMANY, ISMISL | rnd(8)+8 (8..15) |
| 4 | `DAGGER` | dagger | 8 | 3 | 1x6 | 1x4 | - | ISMISL | rnd(4)+2 (2..5) |
| 5 | `TWOSWORD` | two handed sword | 10 | 75 | 4x4 | 1x2 | - | - | 1 |
| 6 | `DART` | dart | 12 | 2 | 1x1 | 1x3 | - | ISMANY, ISMISL | 8..15 |
| 7 | `SHIRAKEN` | shuriken | 12 | 5 | 1x2 | 2x4 | - | ISMANY, ISMISL | 8..15 |
| 8 | `SPEAR` | spear | 12 | 5 | 2x3 | 1x6 | - | ISMISL | 1 |
| 9 | `FLAME` | (a dummy entry for bolts; the name is rewritten for each bolt) | 0 | - | - | - | - | - | - |

"Launcher -" means `o_launch = -1` (`NO_WEAPON`). The dagger's flags are written `ISMISL|ISMISL` in the source (Q-52).

### 7.2 `init_weapon(weap, which)`

```
weap.o_type = WEAPON; weap.o_which = which
weap.o_damage / o_hurldmg / o_launch / o_flags = the corresponding table values         # o_flags is assigned as a whole
weap.o_hplus = weap.o_dplus = 0
if which == DAGGER:               weap.o_count = rnd(4) + 2; weap.o_group = group++
elif weap.o_flags & ISMANY:       weap.o_count = rnd(8) + 8; weap.o_group = group++
else:                             weap.o_count = 1;          weap.o_group = 0
```

`group` is a global, increasing group number (initially 2). Missile weapons of the same group (generated together) can merge back into one stack after being split; those of different groups do not merge even if they are the same kind.

### 7.3 Wielding `wield()` (command `w`)

```
if not dropcheck(cur_weapon): return        # the current weapon is cursed: it cannot be put down (takes time). When not cursed, this step has already cleared cur_weapon...
cur_weapon = the previous weapon            # ...so it is restored here
obj = get_item("wield", WEAPON); if cancelled, return without taking time
if obj.o_type == ARMOR: msg("you can't wield armor"); return without taking time
if is_current(obj): return without taking time       # an object in use (including the current weapon and worn rings)
cur_weapon = obj
msg((not terse: "you are now ") + "wielding <object name> (<letter>)")
```

Anything except armor can be held in hand. There is no "bare hands" command; once the object in hand is dropped / thrown / quaffed / read / eaten, `cur_weapon = NULL`.

### 7.4 Damage strings of non-weapon objects

| Object | `o_damage` / `o_hurldmg` | Source |
|---|---|---|
| Potions, scrolls, food, armor, rings generated by `new_thing()` | `0x0` / `0x0` | `new_thing` |
| Wands / staffs | wand `1x1`, staff `2x3` / `1x1` | `fix_stick` |
| The Amulet | `0x0` / `0x0` | `put_things` |
| The starting food ration and ring mail | empty string / empty string | `init_player` (`calloc`) |

Non-weapon objects have `o_launch = 0` and no `ISMISL`, so `o_damage` is used whether they are swung or thrown. On a hit with `0x0` the damage = 0 + the strength modifier (positive when strength >= 16); an empty string never hits (Q-35).

## 8. Armor

### 8.1 Table

| # | Constant | Name | Probability | Value | Base armor class `a_class` | Status line `Arm` (10 - class) |
|---|---|---|---|---|---|---|
| 0 | `LEATHER` | leather armor | 20 | 20 | 8 | 2 |
| 1 | `RING_MAIL` | ring mail | 15 | 25 | 7 | 3 |
| 2 | `STUDDED_LEATHER` | studded leather armor | 15 | 20 | 7 | 3 |
| 3 | `SCALE_MAIL` | scale mail | 13 | 30 | 6 | 4 |
| 4 | `CHAIN_MAIL` | chain mail | 12 | 75 | 5 | 5 |
| 5 | `SPLINT_MAIL` | splint mail | 10 | 80 | 4 | 6 |
| 6 | `BANDED_MAIL` | banded mail | 10 | 90 | 4 | 6 |
| 7 | `PLATE_MAIL` | plate mail | 5 | 150 | 3 | 7 |

Lower armor class (`o_arm`) is better; with no armor it is 10. Enchantment = `a_class[which] - o_arm`.

### 8.2 Wearing `wear()` (`W`) / taking off `take_off()` (`T`)

```
wear():
    obj = get_item("wear", ARMOR); return if cancelled
    if cur_armor != NULL:
        msg("you are already wearing some" + (not terse: ".  You'll have to take it off first")); after = FALSE; return
    if obj.o_type != ARMOR: msg("you can't wear that"); return                # takes time
    waste_time()                                                               # one extra turn (spec 03 §1.1)
    [remake] if obj is no longer in the pack: return                           # stolen by a nymph during that turn: the original uses it after freeing it (UB), quirks Q-78
    obj.o_flags |= ISKNOW                                                      # wearing it reveals the enchantment
    cur_armor = obj
    msg((not terse: "you are now ") + "wearing <object name>")

take_off():
    if cur_armor == NULL: after = FALSE; msg(terse? "not wearing armor" : "you aren't wearing any armor"); return
    if not dropcheck(cur_armor): return                                        # cursed: cannot be taken off (takes time); otherwise waste_time() is called inside
    cur_armor = NULL
    msg((terse? "was" : "you used to be") + " wearing <letter>) <object name>")
```

## 9. Food, the Amulet, gold

- **Food**: `o_which = 0` is a food ration (`Some food` / `N rations of food`), `o_which = 1` is fruit (its name is the `fruit` option, default `slime-mold`). Eating rules: see spec 03 §4.4.
- **The Amulet**: from level 26 on one is generated on every level until it is picked up (`amulet = TRUE`); dropping it sets `amulet = FALSE` (Q-13). While carrying it: `<` can be used to go up; the base hunger cost is 0; the levels on the way back have no objects and no gold.
- **Gold**: amount `GOLDCALC = rnd(50 + 10*level) + 2`. Picked up by walking onto it: `purse += amount`, `you found N gold pieces`, the room's `r_goldval = 0`. Takes no pack space.

## 10. The pack (`pack.c`)

### 10.1 Adding `add_pack(obj, silent)`

`obj == NULL` means picking up from under the player (`from_floor = TRUE`, `obj = find_obj(hero)`: the first object in `lvl_obj` located under the player).

```
if obj is a scare monster scroll and has ISFOUND:        # it has been picked up before
    detach from lvl_obj; the cell under the player reverts to floor/passage; destroy it
    msg("the scroll turns to dust as you pick it up"); return

if the pack is empty:
    pack = obj; obj.o_packch = pack_char(); inpack++     # note: when picking up from the floor, "remove from the floor" is not done (Q-49)
else:
    lp = NULL
    for op in the pack (from the head):
        if op.o_type != obj.o_type: lp = op; continue
        # op is the first object of the same class
        while op is the same class and op.o_which != obj.o_which:
            lp = op
            if op is the last one: break
            op = next
        if op is the same class and op.o_which == obj.o_which:
            if the class is stackable (potion/scroll/food):
                if not pack_room(from_floor, obj): return
                op.o_count++
                destroy obj; obj = op; lp = NULL            # merged into the existing stack
            elif obj.o_group != 0:
                lp = op
                while op is the same class and kind and op.o_group != obj.o_group:
                    lp = op
                    if op is the last one: break
                    op = next
                if op is the same class, kind and group:
                    op.o_count += obj.o_count
                    inpack--
                    if not pack_room(from_floor, obj): return
                    destroy obj; obj = op; lp = NULL        # merged into the same group
            else:
                lp = op
        break                                            # only the first run of same-class objects is processed
    if lp != NULL:
        if not pack_room(from_floor, obj): return
        obj.o_packch = pack_char()
        insert obj after lp

obj.o_flags |= ISFOUND
every monster whose t_dest points to obj.o_pos switches to chasing the player              # when a stack was merged, obj is now the one in the pack, so the original object is never matched (Q-63)
if obj.o_type == AMULET: amulet = TRUE
if not silent: msg((not terse: "you now have ") + "<object name> (<letter>)")

pack_room(from_floor, obj):
    if ++inpack > 23:                                    # MAXPACK
        msg((not terse: "there's ") + "no room" + (not terse: " in your pack"))
        if from_floor: move_msg(obj)                     # "you moved onto <object name>"
        inpack = 23; return FALSE
    if from_floor: detach obj from lvl_obj; chat under the player = '#' (proom is ISGONE) or '.'; update the screen
    return TRUE

pack_char(): returns the first unused letter in 'a'..'z' and marks it as used
```

Pack order: objects of the same class are kept together, a new kind goes to the end of its class, a new class goes to the end of the pack.

**Capacity**: `inpack` is at most 23. Counting rules: **each single** potion / scroll / food counts as 1 (even when stacked); a group of grouped weapons counts as 1; every other object counts as 1 (Q-50).

### 10.2 Removing `leave_pack(obj, newobj, all)`

```
inpack--
if obj.o_count > 1 and not all:             # take 1 from a stack
    last_pick = obj
    obj.o_count--
    if obj.o_group != 0: inpack++           # grouped weapons: the whole group still counts as 1
    if newobj: return a copy of obj (o_count = 1, not in any list)
    return obj                              # newobj false: what is returned is the stack in the pack itself
else:                                       # the whole object is taken
    last_pick = NULL
    free the letter obj.o_packch; detach from the pack
    return obj
```

Callers: quaffing / reading / eating (`newobj=FALSE, all=FALSE`), throwing (`TRUE, FALSE`), dropping (`TRUE, all = not stackable`), nymph theft (`FALSE, FALSE`).

### 10.3 Picking up `pick_up(ch)`

When moving onto a cell with an object, `do_move()` sets `take = that cell's character`, and after the action `pick_up(take)` is called; the `,` command calls `pick_up` for the object under the player (while levitating it says `You can't.  You're floating off the ground!`).

```
if player is levitating: return
obj = find_obj(hero)
if move_on: move_msg(obj)                   # the m prefix was used: only a message, no pickup
elif ch == '*':
    if obj == NULL: return
    money(obj.o_goldval); detach from lvl_obj and destroy; proom.r_goldval = 0
else:
    add_pack(NULL, FALSE)
```

### 10.4 Dropping `drop()` (command `d`)

```
ch = chat(hero)
if ch != '.' and ch != '#': after = FALSE; msg("there is something there already"); return     # cannot drop on a door, stairs, a discovered trap or an existing object (a hidden trap cell is '.', so dropping there is allowed)
obj = get_item("drop", 0); return if cancelled
if not dropcheck(obj): return               # cursed and in use: cannot be dropped (takes time)
obj = leave_pack(obj, TRUE, not stackable)  # potions/scrolls/food are dropped 1 at a time; everything else (including a whole bundle of arrows) is dropped entirely
attach(lvl_obj, obj)
chat(hero) = obj.o_type; flat(hero) |= F_DROPPED; obj.o_pos = hero
if obj.o_type == AMULET: amulet = FALSE
msg("dropped <object name>")
```

## 11. Curses, enchantment and the scare monster scroll

### 11.1 `dropcheck(obj)`: releasing an object in use

```
if obj == NULL: return TRUE
if obj is not the armor worn / wielded weapon / left or right ring: return TRUE
if obj.o_flags & ISCURSED: msg("you can't.  It appears to be cursed"); return FALSE
if obj == cur_weapon: cur_weapon = NULL
elif obj == cur_armor: waste_time(); cur_armor = NULL
else:
    cur_ring[that hand] = NULL
    R_ADDSTR:   chg_str(-obj.o_arm)
    R_SEEINVIS: unsee(); extinguish(unsee)
return TRUE
```

Callers: `w` (on the current weapon before switching), `T`, `R`, `d`, `t` (throwing). The only effect of a curse is that an object in use cannot be released.

### 11.2 Sources and removal of curses

- Source: at generation (section 2).
- Removal: remove curse scroll (only the 4 equipment slots in use); enchant armor scroll (the armor worn); enchant weapon scroll (the wielded weapon).
- A cursed object has **no marking at all** in its name; it can only be inferred from a negative bonus after identification, or found out when trying to release it.

### 11.3 Enchantment

| Object | Field | At generation | Later changes |
|---|---|---|---|
| Weapon | `o_hplus` | 10% -1..-3 (cursed), 5% +1..+3, 85% 0 | enchant weapon scroll 50% +1 |
| Weapon | `o_dplus` | 0 | enchant weapon scroll 50% +1 |
| Armor | `o_arm` | 20% 1..3 worse (cursed), 8% 1..3 better, 72% base value | enchant armor scroll 1 better; rusting 1 worse (at worst 9) |
| Ring | `o_arm` | -1 (cursed) / +1 / +2, 1/3 each (only the 4 rings with a bonus) | unchanged |

There are no upper / lower limit checks (except 9 for rusting).

### 11.4 The real use of the scare monster scroll

- While it lies on the floor: monster step selection (`chase()`, `rndmove()`) never steps onto its cell, and `find_dest()` does not take it as a target. When the player stands on it, the player's cell is excluded in the same way -> the monster cannot reach "distance 0" -> **melee attacks do not happen** (the venus flytrap's attack also goes through `chase()` and is blocked too; dragon fire does not go through this path and is unaffected).
- Any object gets `ISFOUND` when it is picked up. A scare monster scroll that already has `ISFOUND` turns to dust when picked up again (the second pickup). So the way to use it is: pick it up once -> drop it at your feet and stand on it (and do not pick it up again); or walk onto it with the `m` prefix without picking it up.
- The check only looks at the **first** object of that cell in `lvl_obj`, and requires the cell's displayed character to be `?`.

## 12. Names and identification

### 12.1 Three levels of "knowing"

| Level | Stored in | Meaning |
|---|---|---|
| Kind identified | `*_info[which].oi_know` | The name of this **kind** of potion / scroll / ring / wand is known; applies to all objects of the kind |
| Kind named by the player | `*_info[which].oi_guess` | The name the player gave (the `c` command or the prompt after use) |
| Details of a single object known | `obj.o_flags & ISKNOW` | The enchantment / number of charges of this **one** object is known |

Weapons and armor have no "unknown kind" problem (their names are shown directly), only the per-object `ISKNOW`; individual objects of these classes can be labelled with the `c` command (`o_label`).

### 12.2 Appearance names when unidentified

Assigned at random at the start of each game (spec 01 §2.3-2.6): potions -> colours; scrolls -> titles made of syllables; rings -> stones; wands / staffs -> metals / woods (which also decides whether it is called wand or staff). Within one game the same kind always looks the same.

### 12.3 When objects are identified automatically

- Potions, scrolls, wands: see the "identified automatically" column in the tables of sections 3.2, 4.2 and 6.2 (sets `oi_know`).
- Rings: **never** identified automatically.
- `ISKNOW`: built into the starting equipment; set when armor is worn; identify scrolls; it is not set in any other case (the charges of a wand, the bonus of a ring and the bonuses of a weapon can only be learned through identify scrolls).
- When the game is won, all objects are treated as known for the final valuation (spec 07).

`call_it(info)` (called after quaffing / reading):

```
if info.oi_know:
    clear info.oi_guess                       # identified: the player's name is no longer needed
elif info.oi_guess == NULL:
    msg(terse? "call it: " : "what do you want to call it? ")
    get_str(prbuf): read a line of text; if it ends normally (not ESC), store prbuf as oi_guess    # this is an interaction that needs player input
```

**Pressing Enter directly** (Enter without typing anything): `options.c get_str()` only rewrites the target buffer when characters were typed (`if (sp > buf) strucpy(opt, buf, ...)`),
and still returns NORM, so `oi_guess` = **whatever was already in** the global buffer `prbuf` (usually text recently written by `inv_name()` or similar, e.g. the name of the object just used),
not an empty name; only ESC means no name. Once `oi_guess` is not NULL (even an empty string), using the same kind again no longer asks. The remake implements exactly this (`core/misc.py call_it`;
`view()` saves and restores `prbuf` while computing object names, so it does not affect the result here).

### 12.4 Identify scrolls `whatis(insist, type)` (`wizard.c`)

```
if the pack is empty: msg("you don't have anything in your pack to identify"); return
loop:
    obj = get_item("identify", type)
    if insist:
        if n_objs == 0: return                                   # nothing suitable in the list
        elif obj == NULL: msg("you must identify something")     # ESC pressed: not allowed
        elif type != 0 and obj.o_type != type
             and not (type == R_OR_S and obj is a ring or a wand): msg("you must identify a <class name>")
        else: break
    else: break
by class:
    scroll / potion / wand / ring: that kind's oi_know = TRUE; set ISKNOW on obj; clear that kind's oi_guess
    weapon / armor: set ISKNOW on obj
msg(inv_name(obj, FALSE))
```

The five identify scrolls can each identify only: potions, scrolls, weapons, armor, "rings or wands / staffs". Food and the Amulet cannot be identified (choosing one asks for another choice).

### 12.5 Object name format `inv_name(obj, drop)` (`things.c`)

When `drop` is true the first letter is lowercase (for use inside a sentence), otherwise it is capitalised.

| Class | Condition | Format | Example |
|---|---|---|---|
| Potion / ring / wand | kind identified | `A <type> of <real name><details>(<appearance>)` / `<n> <type>s of ...` | `A potion of healing(pink)`; `A ring of protection [+1](jade)`; `A staff of light [12 charges](oaken)` |
| | named | `A <type> called <name><details>(<appearance>)` | `A wand called zap?(iron)` |
| | neither | `A<n> <appearance> <type>` / `<n> <appearance> <type>s` | `An amber potion`; `A jade ring`; `2 pink potions` |
| Scroll | - | `A scroll ` / `<n> scrolls ` + `of <real name>` / `called <name>` / `titled '<title>'` | `A scroll titled 'zok bie'` |
| Food | fruit | `A<n> <fruit>` / `<n> <fruit>s` | `A slime-mold` |
| | ration | `Some food` / `<n> rations of food` | |
| Weapon | - | `A<n> ` or `<n> `, + when known `<±to-hit>,<±damage> `, + the name, + plural `s`, + when labelled ` called <label>` | `A +1,+1 mace`; `32 +0,+0 arrows`; `A long sword` |
| Armor | known | `<±enchantment> <name> [protection <10 - o_arm>]` (terse: `[<10 - o_arm>]`) | `+1 ring mail [protection 4]` |
| | unknown | `<name>` | `Chain mail` |
| Amulet | - | `The Amulet of Yendor` | |
| Gold | - | `<n> Gold pieces` | |

- For wands `<type>` is this game's `wand` or `staff`. `<details>`: for rings ` [+n]` only when `ISKNOW` and it is one of the 4 rings with a bonus; for wands ` [n charges]` only when `ISKNOW` (terse: ` [n]`); always empty for potions.
- The article `A`/`An` is decided by `vowelstr()` from whether the first letter of **the following word** (the appearance name or weapon name) is a vowel. For weapons with known bonuses the article is still decided by the weapon name, so output such as `An +0,+0 arrow` occurs (as in the original).
- Bonus format `num(n1, n2, type)`: a `+` before non-negative numbers; weapons print two values separated by a comma.
- Suffixes (when `inv_describe` is true): armor worn ` (being worn)`; wielded ` (weapon in hand)`; rings ` (on left hand)` / ` (on right hand)`.

### 12.6 The `c` command (`call()`) and the `D` command (`discovered()`)

- `c`: names an object. Potions / scrolls / rings / wands are named by **kind** (if already identified: `that has already been identified`); food cannot be named (`you can't call that anything`); everything else gets a label on the **single object**. Takes no time.
- `D`: lists the identified or named kinds (one of the four classes potion, scroll, ring, wand, or `*` for all). The list order is shuffled with `rnd()` each time (`set_order()`: `for i = n downto 1: r = rnd(i); swap order[i-1] and order[r]`); the original **consumes random numbers**; by design (Q-02), the remake draws this shuffle from the interface generator `ui_rng`. Takes no time.

## 13. Value

The "value" column of each table is used to value the objects in the pack when the game is won; formula in spec 07 §5. There are no shops in the game, so values do not affect play.
