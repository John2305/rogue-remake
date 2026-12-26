**English** | [简体中文](ai.zh.md) | [日本語](ai.ja.md)

# The computer player

This page is for readers who want to know how the player works and how far its results can be trusted.
How to run it is in the [README](../README.md#the-computer-player); `python` below means the one in `.venv`.

1. [What it can see](#what-it-can-see)
2. [From the screen to a key](#from-the-screen-to-a-key)
3. [How a decision is made](#how-a-decision-is-made)
4. [Working with odds](#working-with-odds)
5. [Making sure it does not peek](#making-sure-it-does-not-peek)
6. [How versions were compared](#how-versions-were-compared)
7. [Results](#results)
8. [The winning game](#the-winning-game)

## What it can see

| The player gets | The player does not get |
|---|---|
| the 80×24 character screen, and which squares are in view right now | the parts of the map that have not been seen |
| the status line | the hit points of monsters, or whether they are asleep |
| the pack and the discoveries list, with the names the game shows | what an unknown potion, scroll, ring or wand really is |
| the messages | the seed, the random numbers, anything about the future |
| the turn counter and the hunger estimate, which the pixel version also shows | internal events of the game |

It answers with keys, the same ones a person would press, including the answers to `--More--` and to
questions such as "which direction?".

Two files in `native/src/ai/senses` copy something out of the game for the player: `project.rs` (what the
interface shows) and `step.rs` (messages and turns after an input). Both are short on purpose.

## From the screen to a key

```
game ─▶ senses ─▶ cognition ─▶ strategy ─▶ guard ─▶ act ─▶ game
        what the  an estimate  a decision  going    keys
        screen    of the       and its     round in
        shows     whole game   reason      circles?
```

| Folder in `native/src/ai` | Job |
|---|---|
| `senses` | What the player may know. The boundary to the game |
| `cognition` | Four memories, joined into one picture (`World`): the map (`screenmap`, `map`), the monsters (`montrack`), the hero's own condition (`selfstate`) and the items (`belief`) |
| `knowledge` | What an experienced player knows by heart: monster tables, item frequencies, the odds of a fight |
| `strategy` | The rules that pick the next action |
| `guard` | Notices when the player goes round in circles and pushes it to try something else |
| `act`, `player` | Turn an action into keys and answer the prompts in between |
| `thoughts` | Words the reason for every step, in English and Chinese |
| `runner` | Lets the player play a game; the only place where game and player meet |

Every decision comes from a rule that can be read, and the game log says which one it was. There is no neural
network in it. One small table was fitted to data: eight weights in `unseen/phantom.rs` that say where an
attacker that cannot be seen probably stands. They come from a separate set of games on level 17.

The rules themselves are in `strategy`:

| Folder or file | Rules for |
|---|---|
| `turn` | the order of the rules (`decide.rs`), fights, ways out, shooting, quiet moments |
| `stair` | fighting, resting and waiting on the stairs, where one key ends a fight |
| `items`, `kit`, `outs.rs` | what to wear and carry, testing unknown items, the tool that turns a losing fight |
| `explore`, `deadend.rs`, `restspot.rs` | where to go next, where to search for a hidden door |
| `deep`, `tether` | levels 17 and deeper: how far to go from the stairs, how to get to the Amulet |
| `unseen`, `still.rs` | monsters that cannot be seen, pursuers that have stopped moving |
| `commitment.rs`, `press_on.rs`, `ice.rs`, `pack_room.rs` | sticking to a decision, when not to rest, ice monsters, room for the Amulet |

## How a decision is made

`strategy/turn/decide.rs` asks the rules in a fixed order. The first one with an answer wins. A few last
checks can still replace that answer: a potion before a risky blow, the right weapon in hand, room in the pack
for the Amulet.

1. **Can the next blow kill me?** Then the strongest way out first: stairs under the feet, a scroll, a
   wand, a potion (`items/lastditch`).
2. **Held by a venus flytrap, starving, hit by something invisible**: each has its own rule.
3. **A monster is next to me** (`turn/encounter.rs`). Work out the chance of winning. Good enough: fight.
   Not good enough: back to the stairs, use an item, run away; if nothing works, fight on with the best
   blow available.
4. **A monster is on its way.** Shoot, wait for it at a good spot, or move so that only one can reach the
   hero at a time.
5. **Nobody around** (`turn/peacetime.rs`). Recover from blindness or confusion, wear better armour, read
   and test unknown items where a surprise is affordable, rest, explore, pick things up, look for hidden
   doors, take the stairs.

The same rules get stricter with depth. From level 17 on the player also weighs what passing a sleeping
monster could cost (`deep`), and which tools it must still own for the way home.

## Working with odds

**Fights** (`knowledge/odds`). Rogue's dice are simple enough to be calculated instead of simulated. For a
hero and a group of monsters the program works out the exact distribution of hit points after every round
and from that the chance of winning. The player compares "fight now", "drink first", "shoot first" and
"leave by the stairs" with the same calculation.

**Unknown items** (`cognition/belief`). What is an unlabelled red potion? The game's item table gives the
starting odds. Every potion already identified removes one possibility, and so does everything that did
*not* happen after a use. Because each kind has exactly one colour, the table of colours and kinds is
balanced until rows and columns both add up, and impossible pairs are struck out.

**Hidden doors** (`cognition/map/search.rs`). When no stairs are in sight the player has to search walls.
It uses how Rogue builds a level: nine slots in a 3×3 grid, one room or maze in each, at most one passage
between two neighbours. A dead end that a passage cannot have is almost certainly the edge of something
hidden; a wall that faces the edge of the map never is.

**Monsters out of sight** (`cognition/montrack`). Letters on the screen have no names. The tracker decides
which letter is the monster seen a moment ago, keeps a range for its hit points, and says "I don't know"
when it does not: whether something is asleep has three answers, not two.

## Making sure it does not peek

A program that runs inside the game could read everything. Three things rule that out here:

- **The player is compiled a second time on its own.** `native/policy_boundary.rs` runs during every build
  and compiles the player's modules together with the few types they may use: what `senses` hands over, the
  input request and the message records. The game itself is not there. A rule that asks for the real map, for
  a monster's true position or for the identity of an unknown item does not compile, and the build stops.
  The check checks itself too: a line that touches the game is added on purpose and must fail. What the
  compiler cannot judge is whether `senses` hands over too much. That is why it is two short files to read.
- **It never learns the seed.** `rogue_native.Player("final")` takes the name of a version and nothing else.
  Its few own random choices (the steps of a hero who is stuck) come from a generator with a fixed start,
  the same in every game.
- **Every step has a reason in the log.** `python -m ai play` writes keys, messages and thoughts to a text
  file that can be checked against the screen at that moment.

The rules of the game exist twice, in Python (`core/`) and in Rust (`native/src`). `tests/test_ai.py` plays
games in both and compares the complete state, the view and the messages after every single input. An error
in only one of them, for the player or against it, would show up there.

## How versions were compared

The player was developed from November to December 2026 in small steps: watch where it dies, change one
rule, measure.

- **The same start, the same dice.** One game says nothing: luck decides far more than a changed rule.
  Therefore the old and the new version start from the same position with the same random numbers, thousands
  of times, and are compared pair by pair.
- **Every rule came with a switch, off by default.** With all switches off the program had to play 2,000
  old games exactly as before, key for key, before anything was measured. In the end there were 428
  switches; 138 are on in the player that won.
- **New dungeons for the verdict.** A rule was tuned on one set of dungeons and judged on another that had
  not been used for anything.
- **"No effect" is a result.** Most ideas made no measurable difference and stayed off.

The last change shows the kind of answer this gives. The first winner searched for hidden doors inside mazes
it had already walked completely. The fix was tried from 866 unused positions, 6,928 pairs: 4,088 of the old
and 4,098 of the new version left the level alive, a difference of +0.14 percentage points (95% interval
−0.16 to +0.46). So it does not play measurably better. It stops wasting time: in the two mazes of the
winning game the searches went from 99 and 59 on average down to 30 and 5. That is the whole difference
between the two versions, `first-win` and `final`.

**Would a trained model decide better?** That was measured too. In 2,400 critical moments every option was tried a
hundred times with new dice, and the best one was chosen with that hindsight. The chance of leaving the level alive
rose by 4.7 percentage points, the most that better choices at these moments could bring. A model trained to make
the same choice from what the player can see gained 0.1 to 0.2 points on games it had not seen. The rest of the
advantage was knowledge the screen does not give: which potion heals, what waits behind the door. So the rules
stayed.

In this repository the switches are gone. What was on is simply the code, what was off has been removed. That
this changed nothing was tested against the finished players: 2,326 games of each version, 16.3 million inputs,
not one different. `python -m ai check` repeats the test with one long game each (19,783 and 12,424 inputs,
compared by SHA-256).

## Results

On 26 December 2026 the `first-win` player played new games on one desktop PC, about 120,000 an hour on
eight threads, until one was won.

![How many of 618,901 games reached each level](images/ai-depth.svg)

| | Games |
|---|---:|
| played | 618,901 |
| reached level 17 | 33,786 |
| reached level 26 | 61 |
| took the Amulet | 26 |
| came home | 1 |

The way down is hard from the start: a quarter of the games end on level 1, where the hero has twelve hit
points, and half of them do not get past level 5.

**How often does it win?** One win in a day cannot tell. The rate had been estimated the day before by
multilevel splitting, a method for rare events: 44,939 dungeons set aside for this were played as far as level
17, each of the 2,068 heroes who got there went on 128 times with new dice, and from each of the 152 times one
of them took the Amulet the way home was tried 256 times. Another 749 dungeons of the same collection had been
used in earlier experiments and were left out. In every one of them a hero had once reached level 17, so the rest
is a little too hard, and the estimate is weighted for that. It then expects 5.5% of all games to reach level 17,
as they did on the winning day, and **one win in 8.5 million games** (95% interval 5.2 to 18.4 million). For
618,901 games that is a chance of about 7%. The first win came early.

## The winning game

Seed 2010328847, 19,783 inputs, 19,586 turns, 10,715 points. It is in
[`ai/games/first-win.txt`](../ai/games/first-win.txt) with every key and every thought.

What carried the hero was armour. There was plate mail on level 2, and nine enchant-armour scrolls on the
way down all went onto it: protection 16 in the end, where the usual visitor of the deep levels has 4. Of
222 blows from level 17 down only 32 hit. That much is luck. What the rules did with it is not: read unknown
scrolls early so that the later ones are known, put the plate on at once, take it off to fight a rust
monster, leave a level only in good health.

| Input | What happens |
|---:|---|
| 76 | A snake on level 1 leaves 3 of 12 hit points; the hero escapes down the stairs |
| 179 | Puts on the plate mail |
| 6,668 | Level 17, 57 of 57 hit points, protection 15 |
| 10,921 | Level 23: a dragon next to the stairs. One blow too many, 24 points of fire |
| 11,078 | Level 25: a griffin and a medusa, 26 of 65 left. A healing potion, then both are beaten |
| 11,134 | Level 26: picks up the Amulet |
| 11,570 | On the way up, level 23: a griffin behind a secret door, down to 20 hit points |
| 13,075 | Level 16: 2,526 inputs until the hidden door to the stairs is found |
| 19,783 | Level 1, 75 of 75 hit points: up the stairs and out |

In the viewer, press `L` to pick a level.

The keys of the first run were lost while the result was being saved. The game in this repository was played
again by the same program with the same seed. 65 other games of that day whose keys had been saved, among
them all 25 others that took the Amulet, were repeated in the same way: 545,847 inputs, not one different.
