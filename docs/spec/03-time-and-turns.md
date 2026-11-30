# 03 Turns and time

> Sources: `command.c` (`command()`), `daemon.c` (all), `daemons.c` (all), `main.c` (`main()`), `misc.c` (`eat()`, `add_haste()`), `armor.c` (`waste_time()`), `rings.c` (`ring_eat()`), `wizard.c` (`teleport()`), `potions.c` (`do_pot()`).
> How monsters move within a turn is in `05-monsters.md`; interface details of each command are in `08-interface-and-visibility.md`.

## 1. Main loop: one `command()` = one "game turn"

`playit()` calls `command()` repeatedly until the game ends. Structure of one `command()`:

```
command():
    ntimes = 1
    if player has ISHASTE: ntimes = 2

    do_daemons(BEFORE)                      # section 2
    do_fuses(BEFORE)

    while ntimes-- > 0:
        again = FALSE
        (if a hit message is pending, finish it)
        look(TRUE)                          # refresh the surrounding 3x3 and run the wake check for adjacent monsters (consumes random numbers)
        if not running: door_stop = FALSE
        status()
        take = 0
        after = TRUE

        if no_command == 0:
            if running or to_death: ch = runch
            elif count > 0:         ch = countch
            else:                   ch = read a key; move_on = FALSE
                                    if mpos != 0: msg("")     # clear the message line (command.c:81-82)
        else:
            ch = '.'

        if no_command > 0:                  # asleep / frozen / fainted: this action is lost
            if --no_command == 0:
                player.t_flags |= ISRUN
                msg("you can move again")
        else:
            handle a numeric prefix (spec 08)
            if count > 0 and not running: count--
            execute command ch               # a command can set after to FALSE to mean "takes no time"
            if not running: door_stop = FALSE

        if take != 0: pick_up(take)         # walked onto an object: pick it up automatically
        if not running: door_stop = FALSE
        if not after: ntimes++              # a command that takes no time does not count as an action; read the next command

    do_daemons(AFTER)
    do_fuses(AFTER)

    if left ring is R_SEARCH: search()
    elif left ring is R_TELEPORT and rnd(50) == 0: teleport()
    if right ring is R_SEARCH: search()
    elif right ring is R_TELEPORT and rnd(50) == 0: teleport()
```

Conclusions:

1. **One game turn** = BEFORE phase -> 1 time-consuming player action (2 when hasted) -> AFTER phase (monster moves, healing, digestion, assorted fuses) -> ring effects.
2. Commands that take no time (`after = FALSE`) do not advance time, but **`look(TRUE)` runs before every command read**, so adjacent sleeping monsters get another wake check, which consumes random numbers (Q-61).
3. A hasted player acts twice per turn; while `no_command > 0` each action decrements it by 1 (by 2 per turn when hasted).
4. Haste is checked at the start of the turn: drinking a potion of haste self mid-turn takes effect from the next turn.
5. Ring of teleportation: each ring teleports with chance 1/50 per turn; ring of searching: each ring searches automatically once per turn (the left hand is checked first). A given ring can only be one of the two.

Which commands take time is listed in the command table in spec 08 section 2.

### 1.1 `waste_time()` (`armor.c`)

```
do_daemons(BEFORE); do_fuses(BEFORE); do_daemons(AFTER); do_fuses(AFTER)
```

That is, it inserts one whole extra cycle of timed processing (monsters move once more, digestion happens once more). Called from: `wear()` when armor is successfully put on; `dropcheck()` when the armor being worn is taken off / dropped / thrown. So putting on and taking off armor each amount to 2 turns.

## 2. Daemons and fuses (`daemon.c`)

### 2.1 Data structure

A table of 20 slots `d_list[20]`, each with:

| Field | Meaning |
|---|---|
| `d_type` | `EMPTY`=0 (empty slot), `BEFORE`=1, `AFTER`=2 |
| `d_func` | Function to call |
| `d_arg` | Argument |
| `d_time` | `DAEMON`=-1 means a daemon run every turn; a positive number is the remaining turns of a fuse |

### 2.2 Operations

```
d_slot():            returns the empty slot with the lowest index (with no empty slot the original returns NULL and crashes; a normal game almost never fills the table, but it is not impossible: see quirks Q-77)
find_slot(func):     returns the lowest-index non-empty slot with d_func == func (daemons and fuses are not distinguished)
start_daemon(func, arg, type):  slot = d_slot(); fill in type, func, arg, d_time = -1
kill_daemon(func):   slot = find_slot(func); if found, d_type = EMPTY
fuse(func, arg, time, type):    slot = d_slot(); fill in type, func, arg, d_time = time
lengthen(func, xtime):          slot = find_slot(func); if found, d_time += xtime
extinguish(func):    slot = find_slot(func); if found, d_type = EMPTY

do_daemons(flag):
    for slot in 0..19 (by index):
        if slot.d_type == flag and slot.d_time == -1: call d_func(d_arg)

do_fuses(flag):
    for slot in 0..19 (by index):
        if slot.d_type == flag and slot.d_time > 0 and --slot.d_time == 0:
            slot.d_type = EMPTY            # free first
            call d_func(d_arg)             # then run
```

Key points:

- **Execution order = slot index order**, and a newly registered entry takes the lowest-index empty slot. This decides the order of events within a phase (and hence the order in which random numbers are consumed), and must be implemented this way.
- The table may be modified during iteration (an event registers a new event). If the new entry lands in a slot after the current index it is processed in this pass; if before, only in the next pass. Implementing it as "iterate over the 20 slots in place" reproduces this naturally.
- A fuse with time `t` fires on the `t`-th `do_fuses` of its type after it was registered. An AFTER fuse registered during the player's action is decremented by 1 in the AFTER phase of **the same turn**.
- Registration order at game start (`main()`): slot 0 `runners` (AFTER daemon), slot 1 `doctor` (AFTER daemon), slot 2 `swander` (AFTER fuse), slot 3 `stomach` (AFTER daemon). After `swander` fires, slot 2 becomes free, and the `rollwand` registered next lands in slot 2.

### 2.3 All daemons / fuses

| Function | Kind | Phase | Registered by | Duration | Effect |
|---|---|---|---|---|---|
| `runners` | daemon | AFTER | `main()` | permanent | All awake monsters move (spec 05) |
| `doctor` | daemon | AFTER | `main()` | permanent | Natural healing (section 5) |
| `stomach` | daemon | AFTER | `main()` | permanent | Digestion (section 4) |
| `swander` | fuse | AFTER the first time, BEFORE afterwards | `main()`; `rollwand()` | `WANDERTIME` = 67 + rnd(7) | When it fires, starts the `rollwand` daemon (section 6) |
| `rollwand` | daemon | BEFORE | `swander()` | until a wandering monster is rolled | Rolls for wandering monsters |
| `visuals` | daemon | BEFORE | drinking a potion of hallucination (when not already hallucinating) | until `come_down()` | Hallucination display (spec 08; consumes random numbers) |
| `come_down` | fuse | AFTER | `do_pot(P_LSD)` | `spread(850)` = 808..892 | Ends hallucination |
| `unconfuse` | fuse | AFTER | `do_pot(P_CONFUSE)`; medusa gaze | `spread(20)` = 19..20 | Ends confusion |
| `unsee` | fuse | AFTER | `do_pot(P_SEEINVIS)` | `spread(850)` | Ends "see invisible" |
| `sight` | fuse | AFTER | `do_pot(P_BLIND)` | `spread(850)` | Ends blindness |
| `land` | fuse | AFTER | `do_pot(P_LEVIT)` | `spread(30)` = 29..31 | Ends levitation |
| `nohaste` | fuse | AFTER | `add_haste(TRUE)` | `rnd(4)+4` = 4..7 | Ends haste |
| `turn_see` (argument TRUE) | fuse | AFTER | drinking a potion of monster detection | 20 (`HUHDURATION`, not passed through `spread`) | Ends monster detection |

The ending functions:

```
unconfuse(): player clears ISHUH; msg("you feel less %s now", hallucinating? "trippy" : "confused")
unsee():     for each invisible monster currently visible, draw t_oldch back at its position on the screen; player clears CANSEE
sight():     if player has ISBLIND:
                 extinguish(sight); clear ISBLIND
                 if proom is not ISGONE: enter_room(&hero)
                 msg(hallucinating? "far out!  Everything is all cosmic again" : "the veil of darkness lifts")
nohaste():   player clears ISHASTE; msg("you feel yourself slowing down")
land():      player clears ISLEVIT; msg(hallucinating? "bummer!  You've hit the ground" : "you float gently to the ground")
come_down(): if player lacks ISHALU: return
             kill_daemon(visuals); clear ISHALU
             if blind: return
             redraw objects and monsters in view with their real characters (spec 08)
             msg("Everything looks SO boring now.")
turn_see(TRUE): erase monsters that cannot be seen from the screen (draw t_oldch back); player clears SEEMONST
```

`sight()` and `come_down()` are also called directly by potions (a potion of healing cures blindness, etc., spec 06).

### 2.4 `do_pot(type, knowit)`: common flow of potions that give a state (`potions.c`)

```
if not pot_info[type].oi_know: pot_info[type].oi_know = knowit
t = spread(base duration of the potion)   # this random number is consumed in every case
if player lacks the corresponding flag:
    set the flag; fuse(corresponding ending function, 0, t, AFTER); look(FALSE)
else:
    lengthen(corresponding ending function, t)    # already in that state: extend
msg(hallucinating? hallucination message : normal message)
```

| Potion | Flag | Ending function | Base duration |
|---|---|---|---|
| `P_CONFUSE` | `ISHUH` | `unconfuse` | 20 |
| `P_LSD` | `ISHALU` | `come_down` | 850 |
| `P_SEEINVIS` | `CANSEE` | `unsee` | 850 |
| `P_BLIND` | `ISBLIND` | `sight` | 850 |
| `P_LEVIT` | `ISLEVIT` | `land` | 30 |

## 3. Speed

### 3.1 Player haste `add_haste(potion)` (`misc.c`)

```
if player has ISHASTE:                      # hasted again while hasted
    no_command += rnd(8)                    # 0..7
    player.t_flags &= ~(ISRUN | ISHASTE)
    extinguish(nohaste)
    msg("you faint from exhaustion")
    return FALSE
else:
    player.t_flags |= ISHASTE
    if potion: fuse(nohaste, 0, rnd(4)+4, AFTER)
    return TRUE
```

The only caller is the potion of haste self (`potion=TRUE`). While hasted the player acts twice per turn. The player has no "slowed" state.

### 3.2 Monster speed

In every AFTER phase `runners()` has each awake, non-held monster run `move_monst()`: 1 action normally; 2 with `ISHASTE`; 1 every two turns with `ISSLOW`; an `ISFLY` monster that is still far from the player after acting gets one extra move. The full rules are in spec 05 section 4. Monsters created when `level > 29` start with `ISHASTE`.

## 4. Hunger

### 4.1 Variables

| Variable | Initial value | Meaning |
|---|---|---|
| `food_left` | 1300 (`HUNGERTIME`) | Food remaining in the stomach |
| `hungry_state` | 0 | 0 normal, 1 `Hungry`, 2 `Weak`, 3 `Faint` (shown on the status line) |

### 4.2 `stomach()` (AFTER daemon, every turn)

```
orig = hungry_state
if food_left <= 0:
    if food_left-- < -850: death('s')                       # STARVETIME; starved to death
    if no_command > 0 or rnd(5) != 0: return                # * returns immediately, skipping the state change handling at the end
    no_command += rnd(8) + 4                                # faint for 4..11 turns
    hungry_state = 3
    msg( [not terse: hallucinating? "the munchies overpower your motor capabilities.  " : "you feel too weak from lack of food.  "]
         + hallucinating? "You freak out" : "You faint" )
else:
    oldfood = food_left
    food_left -= ring_eat(LEFT) + ring_eat(RIGHT) + 1 - amulet     # 4.3; amulet is 0/1
    if food_left < 150 and oldfood >= 150:                  # MORETIME
        hungry_state = 2
        msg(hallucinating? "the munchies are interfering with your motor capabilites" : "you are starting to feel weak")
    elif food_left < 300 and oldfood >= 300:                # 2*MORETIME
        hungry_state = 1
        msg(terse:      hallucinating? "getting the munchies" : "getting hungry"
            otherwise:  hallucinating? "you are getting the munchies" : "you are starting to get hungry")
if hungry_state != orig:
    player.t_flags &= ~ISRUN; running = FALSE; to_death = FALSE; count = 0
```

Timeline (no rings, no Amulet, -1 per turn): 1300 -> after turn 1001 it drops below 300 and becomes Hungry -> below 150 Weak -> once <= 0, a 1/5 chance of fainting each turn -> the player starves the turn after `food_left` drops below -850 (about 852 turns after `food_left` reaches 0).

- While carrying the Amulet the base consumption is `1 - 1 = 0` (Q-54).
- A change of hunger state clears the player's `ISRUN` (which affects the monsters' +4 to hit, Q-26).
- The order of the two calls `ring_eat(LEFT) + ring_eat(RIGHT)` is unspecified in C (Q-03); this spec specifies left first, then right.

### 4.3 Ring food cost `ring_eat(hand)` (`rings.c`)

```
uses = [ R_PROTECT:1, R_ADDSTR:1, R_SUSTSTR:1, R_SEARCH:-3, R_SEEINVIS:-5, R_NOP:0, R_AGGR:0,
         R_ADDHIT:-3, R_ADDDAM:-3, R_REGEN:2, R_DIGEST:-2, R_TELEPORT:0, R_STEALTH:1, R_SUSTARM:1 ]
if no ring on that hand: return 0
eat = uses[ring kind]
if eat < 0: eat = 1 if rnd(-eat) == 0 else 0        # negative -n: costs 1 with chance 1/n per turn
if ring is R_DIGEST: eat = -eat                     # slow digestion: "gives back" 1 with chance 1/2 per turn
return eat
```

| Ring | Extra food cost per turn |
|---|---|
| protection / add strength / sustain strength / stealth / maintain armor | +1 |
| regeneration | +2 |
| searching / dexterity / increase damage | +1 with chance 1/3 |
| see invisible | +1 with chance 1/5 |
| slow digestion | -1 with chance 1/2 |
| adornment / aggravate monster / teleportation | 0 |

### 4.4 Eating `eat()` (`misc.c`, command `e`)

```
obj = get_item("eat", FOOD); return if cancelled
if obj.o_type != FOOD:
    msg(terse? "that's Inedible!" : "ugh, you would get ill if you ate that"); return     # still takes time
if food_left < 0: food_left = 0
food_left += 1300 - 200 + rnd(400)                  # +1100..1499
if food_left > 2000: food_left = 2000               # STOMACHSIZE
hungry_state = 0
if obj == cur_weapon: cur_weapon = NULL
if obj.o_which == 1:                                # fruit
    msg("my, that was a yummy %s", fruit)
elif rnd(100) > 70:                                 # 29%
    pstats.s_exp++
    msg("%s, this food tastes awful", hallucinating? "bummer" : "yuk")
    check_level()
else:
    msg("%s, that tasted good", hallucinating? "oh, wow" : "yum")
leave_pack(obj, FALSE, FALSE)                       # eats 1 from the stack
```

Fruit (`o_which==1`) does not roll for "tastes awful".

## 5. Natural healing `doctor()` (AFTER daemon, every turn)

```
lv = pstats.s_lvl;  ohp = pstats.s_hpt
quiet++
if lv < 8:
    if quiet + 2*lv > 20: pstats.s_hpt++
else:
    if quiet >= 3: pstats.s_hpt += rnd(lv - 7) + 1          # +1..(lv-7)
if left hand is R_REGEN: pstats.s_hpt++
if right hand is R_REGEN: pstats.s_hpt++
if ohp != pstats.s_hpt:
    if pstats.s_hpt > max_hp: pstats.s_hpt = max_hp
    quiet = 0
```

- `quiet` is the number of "quiet turns": it is reset to zero when the player attacks (`fight()`), is attacked (`attack()`) or is breathed on by a dragon, and after every actual heal.
- Levels 1..7: 1 point every `21 - 2*lv` turns (19 turns at level 1, 7 turns at level 7).
- From level 8: `1..(lv-7)` points every 3 turns.
- The calculation runs as usual at full hit points: add first, then clamp, and `quiet` is reset (and from level 8 `rnd` is still consumed).
- When wearing a ring of regeneration the hit points change every turn -> `quiet` is reset every turn -> the condition for natural healing is never reached (Q-25). Net effect: +1 per turn for each ring of regeneration and no other healing.

## 6. Wandering monsters

```
swander():                                  # when the fuse fires
    start_daemon(rollwand, 0, BEFORE)

rollwand():                                 # BEFORE daemon, every turn
    if ++between >= 4:
        if roll(1, 6) == 4:
            wanderer()                      # spec 05 section 3
            kill_daemon(rollwand)
            fuse(swander, 0, WANDERTIME, BEFORE)        # start rolling again after 67..73 turns
        between = 0
```

Starting 67..73 turns into the game, there is a 1/6 chance every 4 turns of creating a wandering monster; after one is created, rolling restarts after another 67..73 turns. `between` is a global counter that is not reset when `rollwand` stops or starts. The first `swander` fuse is an AFTER fuse, later ones are BEFORE fuses (Q-58, no practical effect).

## 7. Unable to act / unable to move

| Counter | Source | Increment | Effect |
|---|---|---|---|
| `no_command` | sleeping gas trap | +5 | Each action opportunity is lost and the counter decreases by 1; on reaching 0 `ISRUN` is set and `you can move again` is shown |
| | scroll of sleep | + rnd(5) + 4 (4..8) | |
| | hit by an ice monster | + rnd(2) + 2 (2..3), cumulative; a total > 50 freezes the player to death `death('h')` | |
| | fainting from hunger | + rnd(8) + 4 (4..11) | |
| | haste overdose | + rnd(8) (0..7) | |
| `no_move` | bear trap | +3 | Each attempt to move decreases it by 1 and shows `you are still stuck in the bear trap` (takes time); other commands work as usual |
| `ISHELD` | hit by a venus flytrap | - | Cannot move; can only attack the cell shown as `F` (movement rules in spec 08) |

The sleeping gas trap, the scroll of sleep, the ice monster and haste overdose all clear the player's `ISRUN`; it is only set again when `no_command` goes from positive to 0 (Q-26).

`no_move` and `ISHELD` are cleared by `teleport()`; `ISHELD` is also cleared on a level change and when that flytrap is killed / polymorphed / teleported away / made invisible / cancelled (specs 05 and 06).

## 8. Teleportation `teleport()` (`wizard.c`)

Callers: teleport trap, scroll of teleportation, ring of teleportation (1/50 per turn).

```
draw floor_at() back at the player's old position on the screen
find_floor(NULL, &c, 0, TRUE)                # any cell in any room with no monster that can be stepped on (possibly the same spot)
if roomin(c) != proom:
    leave_room(&hero); hero = c; enter_room(&hero)
else:
    hero = c; look(TRUE)
draw '@'
if player has ISHELD:
    clear ISHELD; vf_hit = 0; reset the damage string of monsters['F'] to "000x0"
no_move = 0; count = 0; running = FALSE
flush_type()
```

The landing cell does not trigger traps and nothing is picked up automatically.

## 9. Summary of state durations

| State | Flag / counter | Source | Duration (turns) | When gained again |
|---|---|---|---|---|
| Confusion | `ISHUH` | potion of confusion; medusa gaze | 19..20 | extended by 19..20 |
| Hallucination | `ISHALU` | potion of hallucination | 808..892 | extended |
| Blindness | `ISBLIND` | potion of blindness | 808..892 | extended |
| See invisible | `CANSEE` | potion 808..892; ring (while worn) | - | extended (potion); interaction with the ring see Q-24 |
| Levitation | `ISLEVIT` | potion of levitation | 29..31 | extended |
| Haste | `ISHASTE` | potion of haste self | 4..7 | faint for 0..7 turns and lose haste |
| Monster detection | `SEEMONST` | potion of monster detection | 20 | a separate new 20-turn fuse is added (Q-23) |
| Confuse monster | `CANHUH` | scroll of monster confusion | until the next hit | no change |
| Asleep / frozen / fainted | `no_command` | see section 7 | see section 7 | cumulative |
| Bear trap | `no_move` | bear trap | 3 attempts to move | cumulative |
| Held | `ISHELD` | venus flytrap | until released | - |

These durations count "AFTER phases": the AFTER phase of the turn in which the player acted already counts as 1. Player haste does not change how fast these durations run out (they count turns, not actions); `no_command` and `no_move` decrease per action.

States on monsters (confusion, held, haste, slow, invisibility, cancellation) have no timers, see spec 05.

## 10. Effects of each state on the rules (index)

| State | Effect | See |
|---|---|---|
| Confusion | Movement: with `rnd(5) != 0` (80%) a random direction is used instead; commands that need a direction: with `rnd(5) == 0` (20%) the direction is replaced by a random non-zero direction | 08 §3, §2.3 |
| Blindness | Cannot see any monsters or the surroundings; searching is harder (divisor +2); entering through a door does not show the room | 08 §4 |
| Hallucination | Objects / monsters shown as random characters; monster names, colours and trap names random; searching is harder (divisor +3); several messages use alternative wording | 08 §4.6 |
| Levitation | Does not trigger traps, cannot pick things up, cannot use stairs; mean monsters do not wake because the player comes near | 02 §6.3, 05 §2 |
| See invisible | Can see `ISINVIS` monsters | 08 §4.3 |
| Monster detection | All monsters shown in reverse video on the screen | 08 §4.5 |
