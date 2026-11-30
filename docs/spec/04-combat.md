# 04 Combat

> Sources: `fight.c` (all), `weapons.c` (`missile`, `do_motion`, `fall`, `fallpos`, `hit_monster`), `sticks.c` (`fire_bolt`), `monsters.c` (`save_throw`, `save`), `move.c` (`rust_armor`), `command.c` (the `f`/`F` branch), `chase.c` (`runners`).
> The weapon data table is in `06-items.md` section 7; monster data in `05-monsters.md`; levelling up in `07-player-progression.md`.

## 1. To-hit check `swing(at_lvl, op_arm, wplus)`

```
res  = rnd(20)                      # 0..19
need = (20 - at_lvl) - op_arm
hit <=> res + wplus >= need
```

- `at_lvl`: attacker level; `op_arm`: defender armor class (lower is better, can be negative); `wplus`: total to-hit bonus.
- Chance to hit = `(at_lvl + op_arm + wplus) / 20`, clamped to [0, 1]. There is no "natural 20 always hits / natural 1 always misses".

## 2. One attack `roll_em(thatt, thdef, weap, hurl)`

```
att = attacker stats; def = defender stats

if weap == NULL:                              # monster attack, or the player bare-handed
    cp = att.s_dmg                            # monster damage string; for the player "1x4"
    hplus = dplus = 0
else:
    hplus = weap.o_hplus; dplus = weap.o_dplus
    if weap == cur_weapon:                    # only the "wielded weapon" gets ring bonuses
        left hand: if R_ADDDAM: dplus += ring.o_arm   elif R_ADDHIT: hplus += ring.o_arm
        right hand: likewise
    cp = weap.o_damage
    if hurl:
        if (weap.o_flags & ISMISL) and cur_weapon != NULL and cur_weapon.o_which == weap.o_launch:
            cp = weap.o_hurldmg               # fired from the matching launcher
            hplus += cur_weapon.o_hplus
            dplus += cur_weapon.o_dplus
        elif weap.o_launch < 0:
            cp = weap.o_hurldmg               # a missile that needs no launcher
        # otherwise (needs a launcher but none is wielded): o_damage is still used

if defender lacks ISRUN: hplus += 4           # a target that "is not moving" is easier to hit (see note below)

def_arm = def.s_arm
if defender is the player:
    if cur_armor != NULL: def_arm = cur_armor.o_arm
    for each hand: if R_PROTECT: def_arm -= ring.o_arm

did_hit = FALSE
for each '/'-separated part "NxS" of cp (in order):
    ndice = atoi(N); nsides = atoi(S)
    if swing(att.s_lvl, def_arm, hplus + str_plus[att.s_str]):
        damage = dplus + roll(ndice, nsides) + add_dam[att.s_str]
        def.s_hpt -= max(0, damage)
        did_hit = TRUE
return did_hit
```

Key points:

- Each part of the damage string rolls to hit and deals damage independently (e.g. the dragon's `"1x8/1x8/3x10"` is three attacks).
- `atoi` semantics: reads leading decimal digits and stops at the first non-digit; no digits gives 0. The flytrap's initial string `"%%%x0"` -> 0 dice with 0 sides; `"000x0"` likewise. An empty string has no parts at all (no to-hit roll, always a "miss").
- The actual effect of the `+4` rule: every player attack goes through `fight()`, and `fight()` calls `runto()` before rolling, which sets `ISRUN` on the target, so **the player never gets this +4** (Q-62); when a monster attacks the player it checks the player's `ISRUN`, which is not set at game start (Q-26), so monsters usually get +4.
- Monster strength is always 10 -> strength modifier 0.
- The player's `pstats.s_arm` (always 10) is used only when no armor is worn. The status line's `Arm` = `10 - (cur_armor.o_arm or 10)`, which does not include rings of protection (Q-56).

### 2.1 Strength modifier tables (`fight.c`, index = strength 0..31)

| Strength | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7..15 | 16 | 17 | 18 | 19 | 20 | 21 | 22..30 | 31 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `str_plus` (to-hit) | -7 | -6 | -5 | -4 | -3 | -2 | -1 | 0 | 0 | 1 | 1 | 1 | 1 | 2 | 2 | 3 |
| `add_dam` (damage) | -7 | -6 | -5 | -4 | -3 | -2 | -1 | 0 | 1 | 1 | 2 | 3 | 3 | 4 | 5 | 6 |

Full arrays (verbatim):

```
str_plus = [-7,-6,-5,-4,-3,-2,-1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 3]
add_dam  = [-7,-6,-5,-4,-3,-2,-1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 2, 3, 3, 4, 5, 5, 5, 5, 5, 5, 5, 5, 5, 6]
```

Player strength ranges over 3..31 (clamped by `add_str()`), starting at 16.

## 3. Player attack `fight(mp, weap, thrown)`

Entry points: moving onto a cell with a monster (`do_move()`, `weap = cur_weapon`, `thrown = FALSE`); a hit by a thrown object / magic missile / bolt (`hit_monster()`, `thrown = TRUE`).

```
tp = moat(mp)
count = 0; quiet = 0
runto(mp)                                   # the target wakes up and starts chasing; it is released if held (spec 05)

if tp.t_type == 'X' and tp.t_disguise != 'X' and player not blind:        # disguised xeroc
    tp.t_disguise = 'X'
    if hallucinating: draw rnd(26)+'A' on that screen cell
    msg(hallucinating? "heavy!  That's a nasty critter!" : "wait!  That's a xeroc!")
    if not thrown: return FALSE             # melee: this blow is wasted (time already spent)

mname = set_mname(tp)                       # spec 08 §5.3
did_hit = FALSE
has_hit = (terse and not to_death)
if roll_em(&player, tp, weap, thrown):
    did_hit = FALSE
    if thrown: thunk(weap, mname, terse)    # "the <weapon name> hits <monster>" or "you hit <monster>"
    else:      hit(NULL, mname, terse)      # section 9
    if player has CANHUH:
        did_hit = TRUE
        tp.t_flags |= ISHUH                 # monster confused
        player.t_flags &= ~CANHUH
        endmsg(); has_hit = FALSE           # (fight.c:117-118)
        msg("your hands stop glowing %s", pick_color("red"))
    if tp.t_stats.s_hpt <= 0: killed(tp, TRUE)              # section 7
    elif did_hit and player not blind: msg("%s appears confused", mname)
    did_hit = TRUE
else:
    if thrown: bounce(weap, mname, terse)   # "the <weapon name> misses <monster>" or "you missed <monster>"
    else:      miss(NULL, mname, terse)
return did_hit
```

- Bare-handed (`cur_weapon == NULL`): `weap = NULL`, using the player's own `"1x4"`, with no ring bonuses at all.
- Wielding something that is not a weapon (a wand, a potion, etc.; the `w` command only forbids armor): that object's `o_damage` is used (see spec 06 §7.4, Q-35).
- A monster dies only when its hit points are <= 0; after `killed()` the target object no longer exists.

## 4. Throwing `t` (`missile()`)

```
missile(dy, dx):
    obj = get_item("throw", WEAPON); return if cancelled
    if not dropcheck(obj) or is_current(obj): return        # a cursed object in use cannot be thrown (Q-33)
    obj = leave_pack(obj, TRUE, FALSE)      # take 1 from the stack (creates a copy with o_count=1)
    do_motion(obj, dy, dx)
    if no monster at the landing cell or not hit_monster(landing cell, obj):
        fall(obj, TRUE)                     # missed: drops nearby
    # hit: the missile disappears

do_motion(obj, dy, dx):
    obj.o_pos = hero
    loop:
        (if not terse and visible, draw the flight path on the screen)
        obj.o_pos += (dy, dx)
        ch = winat(obj.o_pos)
        if step_ok(ch) and ch != '+': continue
        break                               # stops at the first cell that "cannot be stepped on", or at a door
```

- **There is no range limit**: it flies until it reaches a wall, rock, a door, or a monster shown as a letter. A xeroc disguised as an object does not stop missiles (Q-46).
- Any object can be thrown (`get_item` does not filter by class). When equipment in use is thrown, `dropcheck()` first takes it off (taking off armor also costs an extra turn).
- The to-hit check goes through `fight(landing cell, obj, TRUE)` -> `roll_em(..., hurl=TRUE)`.
- Choice of damage string, see section 2: arrows use `2x3` plus the bow's bonuses only when a short bow is wielded, otherwise `1x1`; daggers, darts, shuriken, spears and all melee weapons (`o_launch = -1`) use their own `o_hurldmg` when thrown.

### 4.1 Landing `fall(obj, pr)` / `fallpos(pos, newpos)`

```
fallpos(pos, newpos):
    cnt = 0
    for y in pos.y-1 .. pos.y+1:
        for x in pos.x-1 .. pos.x+1:
            if (y, x) == hero: continue
            ch = chat(y, x)
            if (ch == '.' or ch == '#') and rnd(++cnt) == 0: newpos = (y, x)     # pick one uniformly
    return cnt != 0

fall(obj, pr):
    if fallpos(obj.o_pos, &fpos):
        chat(fpos) = obj.o_type; obj.o_pos = fpos
        if cansee(fpos): if a monster stands there, change its t_oldch, otherwise draw the object on the screen
        attach(lvl_obj, obj)
        return
    if pr: msg("the %s vanishes as it hits the ground", weap_info[obj.o_which].oi_name)   # Q-34
    destroy obj
```

Candidate cells: the cells in the 3x3 centred on "the cell where it stopped" whose map character is floor or passage (a monster may stand there; not the player's cell; not a cell with an object / door / **discovered** trap `^` / stairs). The check uses the map character `chat()` (`weapons.c fallpos`), and a hidden trap cell's character is still `'.'`, so **an object can land on a hidden trap**; while an object lies on it the trap does not trigger (`winat` returns the object character), cannot be found by searching (`search` only looks at `'.'`) and is not shown by magic mapping; it comes back once the object is picked up (see quirks Q-08). Objects dropped by a dying monster also use `fall(obj, FALSE)`, centred on the monster's position.

## 5. Monster attack `attack(mp)`

Entry point: `do_chase()` decides that the monster has reached the player (spec 05). A return value of -1 means the monster has been removed (vanished after stealing).

```
running = FALSE; count = 0; quiet = 0
if to_death and mp lacks ISTARGET:          # another monster joins in: cancel "fight to the death"
    to_death = FALSE; kamikaze = FALSE
if mp.t_type == 'X' and mp.t_disguise != 'X' and player not blind:
    mp.t_disguise = 'X'                     # xeroc revealed
    if hallucinating: draw rnd(26)+'A' on that screen cell
mname = set_mname(mp)
oldhp = pstats.s_hpt

if roll_em(mp, &player, NULL, FALSE):       # -- at least one part hit --
    if mp.t_type != 'I':
        if has_hit: addmsg(".  ")           # appended to the terse message of the player's own blow (fight.c:169-170)
        hit(mname, NULL, FALSE)
    elif has_hit: endmsg()                  # an ice monster hit shows no message, it only ends the previous one (fight.c:173-175)
    has_hit = FALSE
    if pstats.s_hpt <= 0: death(mp.t_type)
    elif not kamikaze:
        dmg = oldhp - pstats.s_hpt
        if dmg > max_hit: max_hit = dmg
        if pstats.s_hpt <= max_hit: to_death = FALSE        # one more blow might kill: stop fighting automatically
    if mp lacks ISCANC:
        special attack (section 5.1)
elif mp.t_type != 'I':                      # -- every part missed --
    if has_hit: addmsg(".  "); has_hit = FALSE              # fight.c:321-325
    if mp.t_type == 'F':
        pstats.s_hpt -= vf_hit              # the flytrap does damage even when it "misses"
        if pstats.s_hpt <= 0: death('F')
    miss(mname, NULL, FALSE)

if fight_flush and not to_death: flush_type()
count = 0
status()
return -1 if the monster has been removed else 0
```

### 5.1 Special attacks (only on a hit, and only if the monster is not cancelled)

| Monster | Condition | Effect |
|---|---|---|
| `A` aquator | none | `rust_armor(cur_armor)` (section 8). Damage string `"0x0/0x0"`, so it does no damage itself |
| `I` ice monster | none | `player.t_flags &= ~ISRUN`; if `no_command == 0` shows `you are frozen` (plus ` by the <monster name>` when not terse); `no_command += rnd(2) + 2`; if `no_command > 50` -> `death('h')` |
| `R` rattlesnake | `not save(VS_POISON)` | Without `R_SUSTSTR`: `chg_str(-1)`, message `you feel a bite in your leg and now feel weaker` (terse: `a bite has weakened you`); with it, and not in `to_death`: message `a bite momentarily weakens you` (terse: `bite has no effect`) |
| `W` wraith | `rnd(100) < 15` | Drains a level, see below |
| `V` vampire | `rnd(100) < 30` | Drains maximum hit points, see below |
| `F` venus flytrap | none | `player.t_flags |= ISHELD`; `vf_hit++`; rewrites the damage string of `F` in the **global monster table** to `"<vf_hit>x1"`; `pstats.s_hpt--`, `death('F')` if <= 0 |
| `L` leprechaun | none | Steals gold, see below |
| `N` nymph | the pack has something that can be stolen | Steals an object, see below |

**Wraith / vampire** (`W` / `V`):

```
if mp.t_type == 'W':
    if pstats.s_exp == 0: death('W')                        # experience already 0: immediate death
    if --pstats.s_lvl == 0:
        pstats.s_exp = 0; pstats.s_lvl = 1
    else:
        pstats.s_exp = e_levels[pstats.s_lvl - 1] + 1       # * the index is "the level after draining - 1" (Q-27)
    fewer = roll(1, 10)
else:
    fewer = roll(1, 3)
pstats.s_hpt -= fewer
max_hp -= fewer
if pstats.s_hpt <= 0: pstats.s_hpt = 1
if max_hp <= 0: death(mp.t_type)
msg("you suddenly feel weaker")
```

**Venus flytrap** (`F`), additional notes: every monster **copies** the damage string from the table into itself when it is created (`new_monster()`), so the damage string of the flytrap currently holding the player does not change (initially `"%%%x0"` = 0 damage); the rewrite only affects flytraps created later. Actual damage: 1 point on a hit; `vf_hit` points on a miss (the number of hits so far). Killing any flytrap clears `ISHELD`, sets `vf_hit = 0` and resets the table string to `"000x0"`. See Q-28.

**Leprechaun** (`L`):

```
lastpurse = purse
purse -= GOLDCALC                           # rnd(50 + 10*level) + 2
if not save(VS_MAGIC):
    purse -= GOLDCALC + GOLDCALC + GOLDCALC + GOLDCALC      # loses 4 more portions (4 independent random draws)
if purse < 0: purse = 0
remove_mon(mp.t_pos, mp, FALSE)             # the leprechaun vanishes (no experience; whatever it carried vanishes too)
if purse != lastpurse: msg("your purse feels lighter")
```

**Nymph** (`N`):

```
steal = NULL; nobj = 0
for obj in pack (in pack order):
    if obj is not the armor/weapon/left or right ring in use and is_magic(obj) and rnd(++nobj) == 0:
        steal = obj                          # picks one of the eligible objects uniformly
if steal != NULL:
    remove_mon(nymph position, nymph, FALSE) # the nymph vanishes
    leave_pack(steal, FALSE, FALSE)          # takes only 1 from a stack
    msg("she stole %s!", inv_name(steal, TRUE))
    destroy steal                            # * when the stolen item is a stack (count > 1), the object destroyed here is the one still in the pack (Q-42)
```

`is_magic(obj)` (`potions.c`): always true for potions, scrolls, wands, rings and the Amulet; for armor when `ISPROT` or `o_arm != a_class[which]`; for weapons when `o_hplus != 0 || o_dplus != 0`; false for food and gold.

The dragon's fire breath and the medusa's gaze are not part of `attack()`; see section 6 and spec 05.

## 6. Bolts `fire_bolt(start, dir, name)` (`sticks.c`)

Callers: the player zapping a wand of lightning / fire / cold (`start = &hero`, `name` = `"bolt"` / `"flame"` / `"ice"`); a dragon breathing fire (`start` = the dragon's position, `name = "flame"`).

```
bolt = temporary weapon: o_type=WEAPON, o_which=FLAME, o_hurldmg="6x6", o_hplus=100, o_dplus=0
       # the other fields (o_flags, o_launch, o_damage) are uninitialised in the original (Q-31).
       # The remake's choice: resolve with hurldmg "6x6" and no launcher bonus.
weap_info[FLAME].oi_name = name
dirch = '/' if dir.y+dir.x == 0;  ('-' if dir.y == 0 else '|') if dir.y+dir.x == +-1;  '\' if +-2
pos = start
hit_hero = (start != &hero)                 # TRUE: the bolt currently "hits the player, not monsters"; FALSE: the reverse
used = FALSE; changed = FALSE
n = 0                                       # number of cells travelled
while n < 6 and not used:                   # BOLT_LENGTH
    pos += dir
    record spot[n] = pos
    ch = winat(pos)
    if ch in ('|', '-', ' ') or (ch == '+' and pos != hero):        # hits a wall / rock / door: bounces
        if not changed: hit_hero = not hit_hero
        changed = FALSE
        dir = -dir                          # goes back the way it came (diagonally both components are negated)
        msg("the %s bounces", name)
        continue                            # this cell does not count towards the range
    if not hit_hero and moat(pos) != NULL:
        tp = moat(pos)
        hit_hero = TRUE; changed = not changed
        tp.t_oldch = chat(pos)
        if not save_throw(VS_MAGIC, tp):
            used = TRUE
            if tp.t_type == 'D' and name == "flame":
                msg("the flame bounces" + (not terse: " off the dragon"))      # dragons are immune to fire; the bolt ends here
            else:
                hit_monster(pos, &bolt)     # -> fight(..., thrown=TRUE): +100 to hit is almost a sure hit, damage 6x6 + the player's strength modifier
        elif ch != 'M' or tp.t_disguise == 'M':                               # always true (Q-32)
            if start == &hero: runto(pos)   # a monster grazed by the bolt wakes up
            msg(terse? "%s misses" : "the %s whizzes past %s", name, set_mname(tp))
    elif hit_hero and pos == hero:
        hit_hero = FALSE; changed = not changed
        if not save(VS_MAGIC):
            pstats.s_hpt -= roll(6, 6)
            if pstats.s_hpt <= 0:
                death('b') if start == &hero else death(kind of the monster at start)
            used = TRUE
            msg(terse? "the %s hits" : "you are hit by the %s", name)
        else:
            msg("the %s whizzes by you", name)
    draw dirch at pos on the screen
    n++
draw chat() back on the screen at each cell of spot[0..n-1]   # note it draws the map character, regardless of whether the player could see it before (Q-60)
```

Summary of behaviour:

- Range 6 cells; bouncing does not use up range; it ends after affecting at most one target (if the target fails its save).
- A bolt fired by the player first hits only monsters; after the first monster (whether or not it saved) or after a bounce, it switches to "hits only the player", and can bounce back and hit the player.
- Dragon fire first hits only the player; after passing the player (who saved) it can hit other monsters, and that hit is resolved as **the player's attack** (the player gains the experience).
- Monster save: `save_throw(VS_MAGIC, tp)`; player save: `save(VS_MAGIC)` (section 6.1).
- Damage to the player is `roll(6,6)` = 6..36, unaffected by armor.

### 6.1 Saving throws (`monsters.c`)

```
save_throw(which, tp):
    need = 14 + which - tp.t_stats.s_lvl / 2        # integer division
    return roll(1, 20) >= need

save(which):                                        # the player
    if which == VS_MAGIC:
        for each hand: if R_PROTECT: which -= ring.o_arm
    return save_throw(which, &player)
```

Chance of success = `(21 - need) / 20`, clamped to [0,1]. For a player of level L: against poison (`which=0`) `(7 + L/2)/20`; against magic (`which=3`, no rings) `(4 + L/2)/20`.

## 7. Monster death `killed(tp, pr)` and removal `remove_mon(mp, tp, waskill)`

```
killed(tp, pr):
    pstats.s_exp += tp.t_stats.s_exp
    if tp.t_type == 'F':
        player.t_flags &= ~ISHELD; vf_hit = 0; F damage string in the table = "000x0"
    elif tp.t_type == 'L':
        if fallpos(tp.t_pos, &tp.t_room.r_gold) and level >= max_level:       # fallpos is always executed (Q-43)
            gold = new object: o_type=GOLD, o_goldval = GOLDCALC
            if save(VS_MAGIC): gold.o_goldval += GOLDCALC + GOLDCALC + GOLDCALC + GOLDCALC
            attach(tp.t_pack, gold)                 # put into its pack; it then drops together with the other objects
    mname = set_mname(tp)
    remove_mon(tp.t_pos, tp, TRUE)
    if pr:
        msg( has_hit? ".  Defeated <mname>" : (not terse: "you have ") + "defeated <mname>" )
    check_level()                                   # spec 07
    if fight_flush: flush_type()

remove_mon(mp, tp, waskill):
    for obj in tp.t_pack (in list order):
        obj.o_pos = tp.t_pos
        detach from the pack
        if waskill: fall(obj, FALSE)                # dropped (vanishes if no place is found)
        else:       destroy obj
    moat(mp) = NULL
    draw tp.t_oldch back on that screen cell
    detach from mlist
    if tp has ISTARGET:
        kamikaze = FALSE; to_death = FALSE
        if fight_flush: flush_type()
    destroy tp
```

A monster's experience value is computed when it is created and stored in `t_stats.s_exp` (spec 05 §1.3).

## 8. Rusting armor `rust_armor(arm)` (`move.c`)

```
if arm == NULL or arm.o_type != ARMOR or arm.o_which == LEATHER or arm.o_arm >= 9: return
if (arm.o_flags & ISPROT) or wearing R_SUSTARM:
    if not to_death: msg("the rust vanishes instantly")
else:
    arm.o_arm++                                     # armor class gets 1 worse
    msg(terse? "your armor weakens" : "your armor appears to be weaker now. Oh my!")
```

Sources: an aquator hit, a rust trap. Leather armor is immune; armor rusts at worst to armor class 9.

## 9. Combat messages (`hit()`, `miss()`, `thunk()`, `bounce()`)

While `to_death` is true these four functions **return immediately, with no output and no random numbers consumed**.

```
hit(er, ee, noend):                 # er=NULL means the player is the attacker; ee=NULL means the player is the defender
    output the attacker's name (capitalised; "You" for the player)
    if terse: s = " hit"
    else:
        i = rnd(4)                  # * consumes a random number
        if er != NULL: i += 4
        s = h_names[i]
    output s; when not terse, also output the defender's name ("you" for the player)

miss(er, ee, noend):
    i = 0 if terse else rnd(4)      # * consumes a random number when not terse
    if er != NULL: i += 4
    output the attacker's name + m_names[i]; when not terse, also output " " + the defender's name
```

```
h_names = [" scored an excellent hit on ", " hit ", " have injured ", " swing and hit ",
           " scored an excellent hit on ", " hit ", " has injured ", " swings and hits "]
m_names = [" miss", " swing and miss", " barely miss", " don't hit",
           " misses", " swings and misses", " barely misses", " doesn't hit"]
```

`thunk`: if the missile is a weapon, `"the <weap_info name> hits <monster name>"`, otherwise `"you hit <monster name>"`; `bounce` correspondingly gives `"the <name> misses <monster name>"` / `"you missed <monster name>"`. Monster names come from `set_mname()` (`"the <name>"`, `"something"` when it cannot be seen, `"it"` when terse).

The wording depends on the `terse` option and the `to_death` state. In the original this affects random number consumption; by design (Q-02), the remake draws the wording's `rnd(4)` from the interface generator `ui_rng`, so it does not affect the random sequence of the game rules.

## 10. "Fight to the death": the `f` / `F` commands

```
'F': kamikaze = TRUE, then as 'f'
'f':
    if not get_dir(): after = FALSE; done
    target = hero + delta
    mp = moat(target)
    if mp == NULL or (not see_monst(mp) and player lacks SEEMONST):
        msg((not terse: "I see ") + "no monster there"); after = FALSE
    elif diag_ok(hero, target):
        to_death = TRUE; max_hit = 0
        mp.t_flags |= ISTARGET
        runch = direction key; immediately perform one move in that direction (= an attack)
    # illegal diagonal: does nothing, but takes time (Q-21)
```

While `to_death` is true, `command()` reads no keys and every action automatically repeats the move in the `runch` direction (i.e. attacks the target). It ends when any of the following happens:

| Condition | Where |
|---|---|
| The target is removed (killed, vanished after stealing, etc.; it carries `ISTARGET`) | `remove_mon()` |
| The target changed position during its move -> its `ISTARGET` is cleared, `to_death = FALSE` | `runners()` |
| Attacked by a monster **other than the target**, or breathed on by a dragon that is not the target (also clears `kamikaze`) | `attack()`, `do_chase()` |
| Not `kamikaze`: after taking a blow, `pstats.s_hpt <= max_hit` (`max_hit` = the largest hit point loss from a single `attack()` in this fight) | `attack()` |
| The hunger state changes | `stomach()` |
| A random move while confused results in not moving | `do_move()` |
| Answering "no" to the quit confirmation | `quit()` |

The only difference between `f` and `F` is `kamikaze`: `F` does not stop because of low hit points. Resetting `kamikaze` has a loophole, see Q-20. While `to_death` is active no hit / miss messages are shown, and notices such as rust "vanishing instantly" or the rattlesnake bite "having no effect" are suppressed too.
