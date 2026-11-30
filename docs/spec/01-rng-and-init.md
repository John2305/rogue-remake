# 01 Random numbers and game initialisation

> Sources: `extern.h` (`RN`), `main.c` (`main()`, `rnd()`, `roll()`), `misc.c` (`spread()`), `init.c`, `weapons.c` (`init_weapon()`), `pack.c` (`add_pack()`).

## 1. Random number generator

### 1.1 Exact definition

```c
/* extern.h */
#define RN (((seed = seed*11109+13849) >> 16) & 0xffff)
/* extern.c */
int seed;                     /* 32-bit signed */
/* main.c */
int rnd(int range)  { return range == 0 ? 0 : abs((int) RN) % range; }
int roll(int number, int sides) {
    int dtotal = 0;
    while (number--) dtotal += rnd(sides)+1;
    return dtotal;
}
```

Required implementation (Python pseudo-code):

```
def _step():                       # advance once, return RN
    seed = (seed * 11109 + 13849) & 0xFFFFFFFF
    if seed & 0x80000000: seed -= 0x100000000     # wrap to 32-bit signed
    return (seed >> 16) & 0xFFFF                  # arithmetic shift then low 16 bits = bits 16..31 of seed

def rnd(range):
    if range == 0: return 0        # * does not advance seed
    r = _step()                    # 0..65535, never negative, abs() has no effect
    return r % abs(range)          # C % with a negative divisor: result takes the sign of the dividend, same as modulo |range|

def roll(number, sides):           # sum of number times rnd(sides)+1; number==0 gives 0 and consumes nothing
    total = 0
    for _ in range(number): total += rnd(sides) + 1
    return total
# The original main.c uses while (number--): with a negative number it would loop about 2^32 times (with signed
# overflow along the way; in effect a hang). In the regular game number is never negative (monster level >= 1, "0x0" is
# zero dice, a player level drained to 0 is reset to 1); the remake treats it as 0.
```

Key points:

1. `seed` is a C `int`; overflow in the multiply-add **wraps around as 32-bit two's complement** (undefined behaviour by the C standard, but every platform wraps in practice, see quirks Q-01).
2. `RN` ranges over 0..65535. Because it does `>>16` first and then `&0xffff`, arithmetic and logical shifts give the same result: the high 16 bits of seed read as unsigned.
3. **`rnd(0)` returns 0 and does not advance the seed**. Several places in the source depend on this (`spread(1)`, `spread(2)`, `rnd(level/4)` on the first 3 levels, `rnd(distance-1)` in `conn()`, etc.), so an implementation must not "draw a random number first and check afterwards".
4. `rnd(1)` returns 0 but **does advance** the seed.
5. `roll(n, 0)`: each `rnd(0)+1 = 1`, so the result is n and the seed does not advance (this actually occurs with the damage string `"0x0"`: `roll(0,0)=0`).
6. A negative argument to `rnd()` never occurs in the regular game (checked at every call site: `distance` in `conn()` is always >= 1). Handling it as in the pseudo-code above is sufficient.

### 1.2 Reference vectors

The following were computed from the definition in 1.1 (they are not output of the original program). Format: initial `seed` -> 6 consecutive `(new seed, RN)` pairs.

| Initial seed | 1st | 2nd | 3rd | 4th | 5th | 6th |
|---|---|---|---|---|---|---|
| 0 | (13849, 0) | (153862390, 2347) | (-139679449, 63404) | (-1215791236, 46984) | (1447319045, 22084) | (-2090271470, 33640) |
| 1 | (24958, 0) | (277272271, 4230) | (726121156, 11079) | (531353965, 8107) | (1526146330, 23287) | (1723676507, 26301) |
| 12345 | (137154454, 2092) | (-1064546745, 49292) | (-2004810468, 34945) | (-2034045403, 34498) | (-387423822, 59624) | (-333994157, 60439) |
| -1 | (2740, 0) | (30452509, 464) | (-1005480054, 50193) | (1332030859, 20325) | (1368491760, 20881) | (-1609252151, 40980) |
| 2147483647 | (-2147480908, 32768) | (-2117031139, 33232) | (1142003594, 17425) | (-815452789, 53093) | (-778991888, 53649) | (538231497, 8212) |

### 1.3 `spread()`

```
spread(nm) = nm - nm/20 + rnd(nm/10)        # integer division; misc.c
```

For `nm < 10`, `rnd(0)` consumes no random number. Common values are in `00-conventions.md` section 8.

### 1.4 Seed source (`main.c main()`)

Original: `dnum = (int)time(NULL) + getpid(); seed = dnum;`. The environment variable `SEED` is read only when compiled with `MASTER` and already in wizard mode. After that `dnum` is used only for display (the wizard welcome message "dungeon #").

**Deviation in the remake (required)**: the core accepts a 32-bit signed integer `seed` passed in from outside; it does not read the time or the process ID. When none is given, the caller (e.g. the frontend) generates a seed and records it; the core itself introduces no nondeterminism.

The `-d` argument branch in `main()` (death screen demo) does `dnum = rnd(100); while (--dnum) rnd(100); purse = rnd(100)+1; level = rnd(100)+1; death(death_monst());`. This is a separate demo feature that a normal game start never goes through; the remake need not implement it.

### 1.5 Interface random number generator `ui_rng` (added in the remake, quirks Q-02)

The original has no such generator. By design, every random call that only affects the display and not the rules (listed in the decision under quirks Q-02) uses it instead, so that the random sequence of the game rules is unaffected by display options such as `terse` and `jump` and by pure query commands (such as `D`).

- The algorithm is identical to the game generator (the same `RN` formula, `rnd`, `roll`); each just holds its own `seed`.
- Seed derivation (32-bit unsigned arithmetic, the result read as 32-bit signed):

```
def derive_ui_seed(seed):
    h = (seed + 0x9E3779B9) & 0xFFFFFFFF
    h ^= h >> 16
    h = (h * 0x85EBCA6B) & 0xFFFFFFFF
    h ^= h >> 13
    h = (h * 0xC2B2AE35) & 0xFFFFFFFF
    h ^= h >> 16
    return h - 2**32 if h & 0x80000000 else h
```

Reference values:

| Game seed | Initial `ui_rng` seed |
|---|---|
| 0 | -1832243442 |
| 1 | -1767835285 |
| 12345 | 1200724404 |
| -1 | 920564995 |
| 2147483647 | 849629901 |

- `ui_rng` is initialised together with the game generator when the game is created, and from then on is advanced only by interface calls. It is part of the game state (it affects the screen buffer and message text); the same seed + the same sequence of actions + the same options always give the same result.

## 2. Initialisation order

The order of the state-related calls in `main()` is as follows (terminal, save and score file calls omitted). **Steps that consume random numbers are marked with \***; they must be implemented in this order, or the same seed will not reproduce the same game.

```
seed = dnum
init_probs()        # consumes no random numbers
init_player()       # * 2 calls
init_names()        # * scroll names
init_colors()       # * potion colours
init_stones()       # * ring stones
init_materials()    # * wand/staff materials
setup()             # terminal setup, consumes no random numbers
new_level()         # * generate level 1, see 02-dungeon-generation.md
start_daemon(runners, 0, AFTER)              # slot 0
start_daemon(doctor,  0, AFTER)              # slot 1
fuse(swander, 0, WANDERTIME, AFTER)          # slot 2; * WANDERTIME = 67 + rnd(7)
start_daemon(stomach, 0, AFTER)              # slot 3
playit()            # set oldpos = hero, oldrp = roomin(hero), then loop on command()
```

(`AFTER`=`spread(2)` and `BEFORE`=`spread(1)` consume no random numbers.)

Initial values of globals (`extern.c`): `level=1`, `purse=0`, `max_level` not explicitly initialised (static storage, so 0; set to 1 at the start of `new_level()`), `no_food=0`, `hungry_state=0`, `inpack=0`, `quiet=0`, `vf_hit=0`, `no_command=0`, `no_move=0`, `count=0`, `amulet=FALSE`, `between=0` (`daemons.c`), `group=2` (`weapons.c`, the next group number for grouped weapons), `player.t_flags=0`.

### 2.1 `init_probs()` (`init.c`)

Converts the 7 probability tables in place into **cumulative values**: `for i in 1..n-1: info[i].oi_prob += info[i-1].oi_prob`. Order: `things` (7 entries), `pot_info` (14), `scr_info` (18), `ring_info` (14), `ws_info` (14), `weap_info` (9, `MAXWEAPONS`, excluding the 10th dummy entry), `arm_info` (8). The raw probabilities of each table are in `06-items.md`; each table sums to 100. Consumes no random numbers.

### 2.2 `init_player()` (`init.c`)

```
pstats = max_stats = { s_str=16, s_exp=0, s_lvl=1, s_arm=10, s_hpt=12, s_dmg="1x4", s_maxhp=12 }
food_left = HUNGERTIME (1300)

Create in order and add_pack(obj, silent=TRUE):
1. Food: o_type=FOOD, o_count=1 (o_which=0, an ordinary food ration)
2. Armor: o_type=ARMOR, o_which=RING_MAIL, o_arm = a_class[RING_MAIL]-1 = 6, o_flags|=ISKNOW, o_count=1; cur_armor = it
3. Mace: init_weapon(obj, MACE); o_hplus=1, o_dplus=1, o_flags|=ISKNOW; cur_weapon = it
4. Short bow: init_weapon(obj, BOW); o_hplus=1, o_flags|=ISKNOW
5. Arrows: init_weapon(obj, ARROW)        # * rnd(8): init_weapon sets o_count = rnd(8)+8 for ISMANY weapons, immediately overwritten by the next line
        o_count = rnd(15) + 25          # * rnd(15): 25..39 arrows
        o_flags |= ISKNOW
```

Result: pack letters a=food, b=ring mail (worn, shown as `+1 ring mail [protection 4]`), c=+1,+1 mace (wielded), d=+1,+0 short bow, e=25..39 +0,+0 arrows. The arrows get `o_group=2`, and the global `group` becomes 3. `inpack=5`.

Note: `init_weapon()` assigns `o_flags` wholesale from the weapon table, and only then is `|= ISKNOW` applied; details of `init_weapon` are in `06-items.md` section 7. The initial food did not go through `new_thing()`, so its `o_damage`/`o_hurldmg` are empty strings (this matters when it is thrown, see quirks Q-35).

### 2.3 `init_names()` (`init.c`) - scroll names

Syllable table `sylls` (147 entries, in source order, indices 0..146):

```
a ab ag aks ala an app arg arze ash
bek bie bit bjor blu bot bu byt comp
con cos cre dalf dan den do e eep el
eng er ere erk esh evs fa fid fri fu
gan gar glen gop gre ha hyd i ing ip
ish it ite iv jo kho kli klis la lech
mar me mi mic mik mon mung mur nej
nelg nep ner nes nes nih nin o od ood
org orn ox oxy pay ple plu po pot
prok re rea rhov ri ro rog rok rol sa
san sat sef seh shu ski sna sne snik
sno so sol sri sta sun ta tab tem
ther ti tox trol tue turs u ulk um un
uni ur val viv vly vom wah wed werg
wex whon wun xo y yot yu zant zeb zim
zok zon zum
```

(Note that `nes` appears twice in a row; this is as in the source.)

```
MAXNAME = 40
for i in 0..17:                          # 18 kinds of scroll, in o_which order
    buf = ""
    nwords = rnd(3) + 2                  # * 2..4 words
    repeat nwords times:
        nsyl = rnd(3) + 1                # * 1..3 syllables
        repeat nsyl times:
            sp = sylls[rnd(147)]         # *
            if len(buf) + len(sp) > MAXNAME:
                break                    # leaves only the syllable loop; the word's remaining syllables are not drawn
            buf += sp
        buf += ' '                       # a space is appended whether or not we broke out
    buf = buf[:-1]                       # remove the last space
    s_names[i] = buf
```

Once the name exceeds 40 characters, each further word still consumes `rnd(3)` (syllable count) and 1 `rnd(147)` (the first syllable, followed immediately by break), and appends a space, so a name may have trailing spaces (Q-04).

### 2.4 `init_colors()` (`init.c`) - potion colours

`rainbow` (27 entries, indices 0..26):

```
amber aquamarine black blue brown clear crimson cyan ecru gold green grey
magenta orange pink plaid purple red silver tan tangerine topaz turquoise
vermilion violet white yellow
```

```
used[0..26] = FALSE
for i in 0..13:                          # 14 kinds of potion
    do: j = rnd(27)  until not used[j]   # * one call per attempt
    used[j] = TRUE
    p_colors[i] = rainbow[j]
```

### 2.5 `init_stones()` (`init.c`) - ring stones

`stones` (26 entries, name / value):

| # | Name | Value | # | Name | Value | # | Name | Value |
|---|---|---|---|---|---|---|---|---|
| 0 | agate | 25 | 9 | jade | 150 | 18 | ruby | 350 |
| 1 | alexandrite | 40 | 10 | kryptonite | 300 | 19 | sapphire | 285 |
| 2 | amethyst | 50 | 11 | lapis lazuli | 50 | 20 | stibotantalite | 200 |
| 3 | carnelian | 40 | 12 | moonstone | 50 | 21 | tiger eye | 50 |
| 4 | diamond | 300 | 13 | obsidian | 15 | 22 | topaz | 60 |
| 5 | emerald | 300 | 14 | onyx | 60 | 23 | turquoise | 70 |
| 6 | germanium | 225 | 15 | opal | 200 | 24 | taaffeite | 300 |
| 7 | granite | 5 | 16 | pearl | 220 | 25 | zircon | 80 |
| 8 | garnet | 50 | 17 | peridot | 63 | | | |

```
used[0..25] = FALSE
for i in 0..13:                          # 14 kinds of ring
    do: j = rnd(26)  until not used[j]   # *
    used[j] = TRUE
    r_stones[i] = stones[j].name
    ring_info[i].oi_worth += stones[j].value      # ring value = base value + stone value
```

### 2.6 `init_materials()` (`init.c`) - wand / staff materials

`wood` (33 entries, -> "staff"):

```
avocado wood, balsa, bamboo, banyan, birch, cedar, cherry, cinnibar, cypress,
dogwood, driftwood, ebony, elm, eucalyptus, fall, hemlock, holly, ironwood,
kukui wood, mahogany, manzanita, maple, oaken, persimmon wood, pecan, pine,
poplar, redwood, rosewood, spruce, teak, walnut, zebrawood
```

`metal` (22 entries, -> "wand"):

```
aluminum, beryllium, bone, brass, bronze, copper, electrum, gold, iron, lead,
magnesium, mercury, nickel, pewter, platinum, steel, silver, silicon, tin,
titanium, tungsten, zinc
```

```
used[0..32] = FALSE; metused[0..21] = FALSE
for i in 0..13:                          # 14 kinds of stick
    loop:
        if rnd(2) == 0:                  # *
            j = rnd(22)                  # *
            if not metused[j]: ws_type[i]="wand";  ws_made[i]=metal[j]; metused[j]=TRUE; break
        else:
            j = rnd(33)                  # *
            if not used[j]:    ws_type[i]="staff"; ws_made[i]=wood[j];  used[j]=TRUE;    break
        # hit an already used material: restart the whole loop (draw rnd(2) again)
```

Whether each kind of stick is a wand or a staff is random per game; it affects the displayed name and the melee damage when wielded (staff `2x3` / wand `1x1`, `sticks.c fix_stick()`).

### 2.7 The first level

The full process of `new_level()` is in `02-dungeon-generation.md`. After that the daemons are registered (see above) and the main loop `command()` begins (`03-time-and-turns.md`).

## 3. Overview of random calls (not an exhaustive ordering; for cross-checking the implementation)

| Location | Calls | Purpose |
|---|---|---|
| `rooms.c do_rooms` | `rnd(4)`, `rnd(9)`..., `rnd(10)`, `rnd(15)`, `rnd(22)`/`rnd(4)`, etc. | Room layout, see 02 |
| `passages.c` | `rnd(9)`, `rnd(++j)`, `rnd(5)`, `rnd(10)`, `rnd(40)`, `rnd(5)` | Connections and secret doors / hidden passages |
| `new_level.c` | `rnd(10)`, `rnd(level/4)`, `rnd(8)`, `rnd(20)`, `rnd(100)` | Traps, treasure rooms, objects |
| `things.c new_thing/pick_one` | `rnd(100)`, `rnd(10)`, `rnd(3)` | Object kind and enchantment |
| `monsters.c` | `rnd(10)`, `rnd(5)`, `roll(lvl,8)`, `rnd(100)`, `rnd(3)` | Monster choice, hit points, carried objects, waking |
| `chase.c` | `rnd(5)`, `rnd(2)`, `rnd(20)`, `rnd(++plcnt)`, `rnd(100)` | Random wandering, choosing between equidistant cells, breathing fire, finding a target |
| `fight.c` | `rnd(20)`, `roll(n,s)`, `rnd(4)` (message wording), `rnd(2)`, `rnd(100)` | To-hit, damage, special attacks |
| `daemons.c` | `rnd(lv-7)`, `roll(1,6)`, `rnd(5)`, `rnd(8)` | Healing, wandering monsters, fainting |
| `move.c` | `rnd(5)`, `rnd(3)`, `rnd(11)`, `rnd(27)`, `roll(1,6)`, `roll(1,4)` | Confused movement, traps |
| `command.c` | `rnd(50)`, `rnd(5+p)`/`rnd(2+p)`/`rnd(3+p)`, `rnd(8)` | Ring of teleportation, searching |
| `misc.c` | `rnd(400)`, `rnd(100)`, `roll(n,10)`, `rnd(26)`, `rnd(9)`/`rnd(10)` | Eating, levelling up, hallucination display |
| `potions.c` / `scrolls.c` / `sticks.c` / `rings.c` | see 06 | Effects of each item |
| `things.c set_order` | `rnd(i)` | Order of the `D` command list (in the original, interface commands also consume random numbers; the remake uses `ui_rng`, Q-02) |

**Interface code consumes random numbers**: the original also calls `rnd()` for display, message wording, list ordering and similar (every `look()` while hallucinating, the `visuals()` daemon, the wording of `hit()`/`miss()` depending on the `terse` option, shuffling for the `D` command, etc.). **By design (quirks Q-02), the remake moves all of these display-only calls to the interface generator `ui_rng` (§1.5)**: the conditions for the calls (`terse`, `jump`, hallucination, etc.) are as in the original, but only `ui_rng` advances, so the random sequence of the game rules is unaffected. The full list is in the decision under quirks Q-02.
