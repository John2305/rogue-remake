# 07 Player progression, death, scoring and winning

> Sources: `extern.c` (`max_stats`, `e_levels`), `init.c` (`init_player`), `misc.c` (`check_level`, `chg_str`, `add_str`), `potions.c` (`raise_level`), `rip.c` (`death`, `total_winner`, `score`, `killname`), `main.c` (`quit`), `command.c` (`u_level`, `d_level`), `mach_dep.c` (`allscore`, `numscores`).

## 1. Starting attributes

`INIT_STATS = { 16, 0, 1, 10, 12, "1x4", 12 }` (`extern.c`):

| Attribute | Initial value | Notes |
|---|---|---|
| Strength `s_str` | 16 | range 3..31 |
| Experience `s_exp` | 0 | |
| Level `s_lvl` | 1 | |
| Own armor class `s_arm` | 10 | never changes; only used when no armor is worn |
| Hit points `s_hpt` / maximum `max_hp` | 12 / 12 | |
| Bare-handed damage `s_dmg` | `1x4` | |
| Highest strength reached `max_stats.s_str` | 16 | the number in brackets on the status line |
| Food `food_left` | 1300 | |
| Gold `purse` | 0 | |

Starting equipment: see spec 01 §2.2. The actual armor class at the start = ring mail `o_arm = 6` (status line `Arm: 4`).

## 2. Strength

```
add_str(sp, amt):                           # strength is an unsigned integer
    *sp += amt
    if *sp < 3: *sp = 3
    elif *sp > 31: *sp = 31

chg_str(amt):
    if amt == 0: return
    add_str(&pstats.s_str, amt)
    comp = pstats.s_str
    for each hand: if wearing R_ADDSTR: add_str(&comp, -ring.o_arm)     # the "own strength" with the ring bonus removed
    if comp > max_stats.s_str: max_stats.s_str = comp
```

`s_str` has type `unsigned int`: if it went negative it would wrap to a very large number and then be clamped to 31 by the `> 31` branch. Strength never goes below 3, and at most 3 is subtracted at once (poison potion), so `3 - 3 = 0` is not negative; even an operation such as "putting on a -1 ring of add strength at strength 3" only gives `3 - 1 = 2 -> 3`. Conclusion: normal play never triggers the wrap, and implementing it as a signed number clamped to [3, 31] is enough.

| Source | Change |
|---|---|
| Potion of gain strength | +1 |
| Potion of poison (no ring of sustain strength) | -(rnd(3)+1) |
| Rattlesnake bite with a failed save against poison (no sustain ring) | -1 |
| Poison dart trap hit with a failed save against poison (no sustain ring) | -1 |
| Putting on / removing a ring of add strength | ± bonus |
| Potion of restore strength | restored to `max_stats.s_str` (plus the ring) |

What strength does: to-hit and damage modifiers (spec 04 §2.1).

## 3. Experience and levels

### 3.1 Experience table `e_levels` (`extern.c`, verbatim)

```
e_levels = [10, 20, 40, 80, 160, 320, 640, 1300, 2600, 5200, 13000, 26000, 50000,
            100000, 200000, 400000, 800000, 2000000, 4000000, 8000000, 0]
```

| Level | Experience needed | Level | Experience needed | Level | Experience needed |
|---|---|---|---|---|---|
| 1 | 0 | 8 | 640 | 15 | 100000 |
| 2 | 10 | 9 | 1300 | 16 | 200000 |
| 3 | 20 | 10 | 2600 | 17 | 400000 |
| 4 | 40 | 11 | 5200 | 18 | 800000 |
| 5 | 80 | 12 | 13000 | 19 | 2000000 |
| 6 | 160 | 13 | 26000 | 20 | 4000000 |
| 7 | 320 | 14 | 50000 | 21 | 8000000 |

Level n (n >= 2) requires `s_exp >= e_levels[n-2]`; the highest level is 21.

### 3.2 `check_level()`

```
i = the first index with e_levels[i] > pstats.s_exp (stops at the 0 at the end of the table, i = 20)
i++
olevel = pstats.s_lvl
pstats.s_lvl = i                            # unconditional assignment: the level is fully determined by experience
if i > olevel:
    add = roll(i - olevel, 10)              # 1d10 per level gained
    max_hp += add
    pstats.s_hpt += add
    msg("welcome to level %d", i)
```

Callers: killing a monster (`killed()`), eating food that tastes awful (experience +1), `raise_level()`.

### 3.3 `raise_level()` (potion of raise level)

```
pstats.s_exp = e_levels[pstats.s_lvl - 1] + 1       # threshold of the next level + 1
check_level()
```

At level 21 `e_levels[20] = 0`, so experience becomes 1 and `check_level` then sets the level back to 1 (Q-64; practically impossible to reach).

### 3.4 Sources of experience

- Killing a monster: `pstats.s_exp += monster.s_exp` (monster experience is computed as in spec 05 §1.3). This includes melee, throwing, bolts, the wand of drain life, and monsters burned to death by dragon fire after it has passed the player.
- Eating a food ration that is "awful" (29% chance): +1.
- A leprechaun / nymph that vanishes after stealing gives no experience.

### 3.5 What level does

| Use | Formula | Where |
|---|---|---|
| To-hit | `swing(level, ...)`: +5% per level | 04 §1 |
| Saves | `need = 14 + which - level/2` | 04 §6.1 |
| Natural healing | levels 1..7: 1 point every `21 - 2*level` turns; from level 8: `1..(level-7)` points every 3 turns | 03 §5 |
| Healing potions | `roll(level, 4)` / `roll(level, 8)` | 06 §3.2 |
| Arrow / dart traps | roll to hit the player with `level-1` / `level+1` as the "attacker level" (the higher the level, the easier to hit) | 02 §6.3 |

### 3.6 Loss of level / maximum hit points

- Wraith (15%): level -1, experience set to `e_levels[new level - 1] + 1`, `hp` and `max_hp` each reduced by `roll(1,10)`, `hp` at least 1; drained with experience 0 means death; `max_hp <= 0` means death. Because experience is set to the threshold of the **original level** + 1, the next `check_level()` raises the level back again and adds another 1d10 hit points (Q-27).
- Vampire (30%): `hp` and `max_hp` each reduced by `roll(1,3)`, `hp` at least 1; `max_hp <= 0` means death.

### 3.7 Growth of maximum hit points

| Source | Increase |
|---|---|
| Gaining a level | +1d10 per level (current hit points increase by the same amount) |
| Overflow from a potion of healing | +1 |
| Overflow from a potion of extra healing | +1; +2 if the overflow exceeds `level + 1` |

## 4. Death

### 4.1 Causes of death (the argument of `death(monst)`)

| Code | Shown as (`killname`) | Source |
|---|---|---|
| `'A'`..`'Z'` | `a` / `an` + monster name | killed by that monster; burned by dragon fire; the venus flytrap; drained by a vampire / wraith |
| `'a'` | `an arrow` | arrow trap |
| `'b'` | `a bolt` | killed by your own bolt bouncing back |
| `'d'` | `a dart` | poison dart trap |
| `'h'` | `hypothermia` (no article) | frozen by ice monsters for more than 50 turns in total |
| `'s'` | `starvation` (no article) | starved to death |
| other | `Wally the Wonder Badger` (no article) | only appears in the `-d` demo mode |

Death happens when hit points are **<= 0** (for the checks in each place see specs 04, 02, 03).

### 4.2 `death(monst)`

```
purse -= purse / 10                         # 10% is deducted (integer division)
clear the screen
if the tombstone option is set:
    draw the tombstone (see below) and fill in: player name, "<purse> Au", "killed by a"/"an", cause of death, year
else:
    the second-to-last line shows "Killed by a<n> <cause> with <purse> gold" (no article for starvation / hypothermia)
score(purse, amulet ? 3 : 0, monst)
wait for Enter, then exit
```

The tombstone (`rip.c`, drawn starting at line 8):

```
                       __________
                      /          \
                     /    REST    \
                    /      IN      \
                   /     PEACE      \
                  /                  \
                  |                  |
                  |                  |
                  |   killed by a    |
                  |                  |
                  |       1980       |
                 *|     *  *  *      | *
         ________)/\\_//(\/(/\)/\//\/|_)_______
```

Where the text goes: the player name centred on line 14 (column `center(s) = 28 - (len(s)+1)/2`); `<purse> Au` centred on line 15; line 16 is the template's `killed by a`; when the cause of death starts with a vowel an `n` is added at column 33, and for starvation / hypothermia the `a` at column 32 is erased; the cause of death is centred on line 17; on line 18 the 4-digit year is written starting at column 26 (the original uses the current system year; in the remake the frontend decides, and it is not part of the core state).

## 5. Winning

### 5.1 Condition

Pressing `<` on the stairs while carrying the Amulet (`amulet == TRUE`): `level--`; if `level == 0`, `total_winner()`, otherwise a new level is generated with the message `you feel a wrenching sensation in your gut`. Without the Amulet `<` says `your way is magically blocked`.

The Amulet appears from level 26 on (spec 02 §5). So the shortest route is: go down to level 26 and find the Amulet -> climb the stairs 26 times.

### 5.2 `total_winner()`

Shows the congratulations screen, then values each object in the pack and adds it to `purse`:

```
oldpurse = purse
for obj in the pack (in order):
    switch obj.o_type:
      FOOD:   worth = 2 * obj.o_count
      WEAPON: worth = weap_info[which].oi_worth * (3 * (o_hplus + o_dplus) + o_count)
              set ISKNOW on obj
      ARMOR:  worth = arm_info[which].oi_worth
              worth += (9 - o_arm) * 100
              worth += 10 * (a_class[which] - o_arm)
              set ISKNOW on obj
      SCROLL: worth = scr_info[which].oi_worth * o_count
              if the kind is unidentified: worth /= 2
              mark the kind as identified
      POTION: same as SCROLL (using pot_info)
      RING:   worth = ring_info[which].oi_worth           # already includes the stone's value
              if which in (R_ADDSTR, R_ADDDAM, R_PROTECT, R_ADDHIT):
                  if o_arm > 0: worth += o_arm * 100
                  else: worth = 10
              if obj lacks ISKNOW: worth /= 2
              set ISKNOW on obj; mark the kind as identified
      STICK:  worth = ws_info[which].oi_worth + 20 * o_charges
              if obj lacks ISKNOW: worth /= 2
              set ISKNOW on obj; mark the kind as identified
      AMULET: worth = 1000
    if worth < 0: worth = 0
    print "<letter>) <worth right-aligned in 5>  <object name>"
    purse += worth
print "   <oldpurse right-aligned in 5>  Gold Pieces"
score(purse, 2, ' ')
exit
```

(Divisions are integer divisions. The value tables are in the sections of spec 06.)

The text of the congratulations screen (`rip.c`): a large `You Made It!` banner in reverse video, followed by

```
     Congratulations, you have made it to the light of day!

You have joined the elite ranks of those who have escaped the
Dungeons of Doom alive.  You journey home and sell all your loot at
a great profit and are admitted to the Fighters' Guild.
```

## 6. Quitting

The `Q` command (or an interrupt signal): prompts `really quit?`; answering `y` shows `You quit with <purse> gold pieces` and calls `score(purse, 1, 0)`; **the 10% is not deducted**. Any other answer cancels, and clears `count` and `to_death`.

## 7. Score and the score list `score(amount, flags, monst)`

- **The score is the amount of gold**: death = `purse` after the 10% deduction; quitting = `purse`; winning = `purse` + the valuation of the pack.
- `flags`: 0 = `killed`, 1 = `quit`, 2 = `A total winner`, 3 = `killed with Amulet`, -1 = only print the list (`rogue -s`).

The score list keeps the top `numscores` entries (default 10, can be changed at compile time); each entry holds: user id, score, `flags`, cause of death character, name, level (`max_level` for a win, otherwise the current `level`), time.

Insertion rules (when `noscore` is false; if wizard mode was ever enabled, `noscore` is true and the game does not enter the list):

```
uid = the current user
for scp in the list (highest to lowest):
    if amount > scp.score: break                        # insertion position found (strictly greater: equal scores go after)
    elif not allscore and flags != 2 and scp.uid == uid and scp.flags != 2:
        not entered; done                               # in "one entry per player" mode there is already a higher non-winning entry
if a position was found:
    if flags != 2 and not allscore:
        sc2 = the first entry after that position that is "the same user and not a win"; if none, the last entry
    else:
        sc2 = the last entry
    move each entry in [position .. sc2-1] down by one (the entry at sc2 is overwritten)
    write the new entry at the position
```

`allscore`: a compile-time switch (`ALLSCORES`, on by default in configure); when on, the list is "the N highest scores", when off it is "the N highest players" (each user has at most one non-winning entry; winning entries are unlimited).

Print format:

```
Top Ten Scores:            (when allscore is off: "Top Ten Rogueists:")
   Score Name
 1  1234 name: killed on level 5 by a hobgoblin.
 2   800 name: quit on level 3.
 3 20000 name: A total winner on level 26.
```

That is `"%2d %5d %s: %s on level %d"`, with `" by <cause of death with article>"` added when `flags` is 0 or 3, and a final `.`; the line newly entered in this game is shown in reverse video.

**Notes for the remake**: the file format of the score list, locking and user ids belong to the platform layer and are not copied. The core only needs to report at the end of the game: the outcome type (`flags`), the score, the level (`level` or `max_level` by the rule above) and the cause of death code. Storage of the score list is designed by the outer layer; using `allscore` semantics throughout is recommended. The original fills blank entries here with `rnd()`/`RN`; this happens after the game is over, does not affect play, and need not be reproduced.

## 8. Saving

The original can save games (the `S` command saves and exits; at start-up a save file name given as an argument restores it, and the save is deleted after restoring, to prevent reloading and retrying); its implementation (`save.c`, `state.c`) is outside the scope of this specification, and the remake designs its own.

The remake's design: a save = a recording (seed + options + keystrokes in segments), loading = replay. The prompts of the `S` command follow `save.c save_game()` (`save file (<file name>)? `, `please answer Y or N`, `file name: `); after confirmation the game ends, and the save contains the recording up to, but not including, this `S` command.
