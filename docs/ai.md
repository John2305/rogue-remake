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
8. [The first win](#the-first-win)
9. [After the first win](#after-the-first-win)
10. [The second win](#the-second-win)
11. [After the second win](#after-the-second-win)
12. [The third win](#the-third-win)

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
| `turn` | the order of the rules (`decide.rs`), fights, ways out, walking on to heal, shooting, quiet moments |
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
  switches; 138 are on in the player that won first.
- **New dungeons for the verdict.** A rule was tuned on one set of dungeons and judged on another that had
  not been used for anything.
- **"No effect" is a result.** Most ideas made no measurable difference and stayed off.

The first change after the first win shows the kind of answer this gives. That player had searched for hidden doors
inside mazes it had already walked completely. The fix was tried from 866 unused positions, 6,928 pairs: 4,088
of the old and 4,098 of the new version left the level alive, a difference of +0.14 percentage points (95%
interval −0.16 to +0.46). So it does not play measurably better. It stops wasting time: in the two mazes of
that game the searches went from 99 and 59 on average down to 30 and 5. This is one of the two differences
between `first-win` and `second-win`. The other is described in [After the first win](#after-the-first-win).

**Would a trained model decide better?** That was measured too. In 2,400 critical moments every option was tried a
hundred times with new dice, and the best one was chosen with that hindsight. The chance of leaving the level alive
rose by 4.7 percentage points, the most that better choices at these moments could bring. A model trained to make
the same choice from what the player can see gained 0.1 to 0.2 points on games it had not seen. The rest of the
advantage was knowledge the screen does not give: which potion heals, what waits behind the door. So the rules
stayed.

In this repository the switches are gone. What was on is simply the code, what was off has been removed. That
this changed nothing was tested against the finished players: 2,326 games of each version, and the 2,475 games of
27 December in which `second-win` had got to level 20 or deeper. Of 44.4 million inputs not one was different.
`python -m ai check` repeats the test with one long game each (19,783, 12,996 and 12,535 inputs, compared by
SHA-256).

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

What `second-win` did from the next day on is in [The second win](#the-second-win).

**How often does it win?** One win in a day cannot tell. The rate had been estimated the day before by
multilevel splitting, a method for rare events: 44,939 dungeons set aside for this were played as far as level
17, each of the 2,068 heroes who got there went on 128 times with new dice, and from each of the 152 times one
of them took the Amulet the way home was tried 256 times. Another 749 dungeons of the same collection had been
used in earlier experiments and were left out. In every one of them a hero had once reached level 17, so the rest
is a little too hard, and the estimate is weighted for that. It then expects 5.5% of all games to reach level 17,
as they did on that day, and **one win in 8.5 million games** (95% interval 5.2 to 18.4 million). For
618,901 games that is a chance of about 7%. The first win came early.

## The first win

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

## After the first win

That game was looked at step by step. 52 of its decisions were repeated a few hundred times each with new dice,
as they were played and the other way: 9 were right, 40 made no difference, 3 were mistakes. The mistakes had one thing
in common. The player had asked whether it could win a fight, not what the fight would cost.

One new rule came out of this (`strategy/turn/heal.rs`). A monster that has to take a step to get next to the hero
cannot strike in that turn. From experience level 8 on the hero heals every third quiet turn, and monsters never heal.
So a hero with less than 70% of his hit points, and pursuers he does not beat with 95% certainty, walks on over known
ground instead of trading blows, and turns round to fight at 95%. For every step he looks up to 24 steps ahead for
squares where nobody can strike him. A dragon breathes fire from afar, so the rule leaves dragons to the others. Two
blows on the way end the walk for a while.

Part of the rule is a better idea of who is awake: two griffins that struck from both sides used to pass for sleepers,
because nobody could tell which of them had struck.

The test: 1,571 heroes from games not used before were played on from their arrival on level 17, with and without the
rule, with the same dice. Each was given plate mail of protection 17, so that enough of them got far.

| | without | with | difference (95% interval) |
|---|---:|---:|---:|
| reached level 26 | 22.3% | 26.1% | +3.8 (±2.2) |
| took the Amulet | 16.2% | 19.7% | +3.5 (±2.1) |
| came home | 6.9% | 10.9% | +4.0 (±1.7) |

Two small habits went as well: turning back to the stairs for a rest when the walk there would heal the hero anyway, and
striking at empty squares after killing something unseen. That made no measurable difference.

On the levels above, the new rules did harm: of 767 heroes who started on level 8, 45.5% instead of 48.8% reached level
17. So they begin with the first arrival on level 17 and stay for the way home. Up to there `second-win` plays as it
did without them.

The estimate for `second-win` was made before it played. It starts from the 618,901 games of 26 December. The 288 heroes with
good armour on level 17 and the 25 others who had taken the Amulet were played on from there, some 70,000 times in all.
With the new rules that day would have brought 0.28 wins on average: **one win in 2.2 million games** (95% interval 1.3
to 5.2 million). The same calculation gives 3.0 million without them (1.5 to 12.4 million), where the method above gave
8.5 million for `first-win`. All of these numbers hang on a few lucky heroes.

## The second win

From 27 December 2026 on `second-win` played new games on three machines. This is the count of 28 December, 00:13 Japan time:

| | Games | Level 17 | Level 26 | Amulet | Came home |
|---|---:|---:|---:|---:|---:|
| the PC, about six hours | 261,014 | 14,860 | 23 | 9 | 0 |
| a cloud machine, until it won | 344,288 | 19,642 | 32 | 12 | **1** |
| another cloud machine, up to then | 531,900 | 30,440 | 41 | 17 | 0 |
| together | 1,137,202 | 64,942 | 96 | 38 | **1** |

One win in 1.14 million games fits the estimate of one in 2.2 million, but one win says little. Nor do these games show
which version is better: 33 heroes in a million took the Amulet, against 42 in a million on 26 December, a difference
well within chance.

The win is seed 2100344265: 17,061 inputs, 16,799 turns, 8,041 points, out of the dungeon with 87 of 87 hit points.
There was plate mail again, on level 1 this time. It was +3 to begin with, protection 10, two scrolls on the way brought
it to 12, and another one on level 5 made it rustproof.

The closest moment came on the way down. On level 25 a jabberwock hit five times in a row and left 3 of 94 hit points.
The hero walked on, 61 steps with the jabberwock behind him and without a blow, until he was back at 69. Then he turned
round and killed it. This is the rule from the last section. The game has twelve such walks, 398 steps in all, and nobody
struck him on any of them. On the way home a griffin left him 19 of 94 on the same level. He dropped a scroll of scare
monster, fought standing on it, and rested there until he was well.

There was luck in it as well. On level 20 the hero had picked up a potion he did not know, and he never tried it. Only
the final tally gave its name: extra healing. It was in the pack when he had 3 hit points left.

`first-win` wins this dungeon too. It plays the same 6,156 keys, goes its own way from there on level 17, is down to 5 of
75 hit points on level 22 and comes home after 13,815 inputs. So this win does not show that the new rule helps. For that
there is the test in the last section.

This time the keys were saved at once. On the PC the game was played again from the seed alone, and all 17,061 keys were
the same. `python -m ai play --recipe second-win --seed 2100344265` does this again and shows it, every step with its
reason. `--no-watch` only writes the text file.

The nine who took the Amulet on the PC, and where their way home ended:

| Seed | Level | |
|---|---:|---|
| 2011402029 | 25 | dragon |
| 2011406780 | 26 | dragon |
| 2011956581 | 25 | medusa |
| 2012754758 | 26 | griffin |
| 2013112618 | 26 | griffin |
| 2013532487 | 25 | dragon |
| 2013932568 | 27 | medusa |
| 2013935046 | 26 | griffin |
| 2014916197 | 26 | griffin |

## After the second win

Next came a look at things. What had the two winners, and 34 heroes who came close, worn, carried, used and left lying?
Four habits turned out to cost something, and `final` does without them.

**A wand of slow monster.** A slowed monster still answers the zap. From then on it acts only every other turn. In the
turn it sits out the hero strikes. In the other he steps to a square it cannot reach, and it spends the turn on coming
after him. The older players made little use of this. The new rule (`strategy/kit/dance.rs`) has to see from the screen
which turn is which: the monster struck, or it moved, or neither. Of the squares out of reach it takes the one with the
most room behind it. From level 17 on it does this with a dragon, griffin, jabberwock, medusa, black unicorn or troll
next to the hero. If the wand has no name yet, that rhythm gives it away.

When to use it matters. Of 556 heroes in heavy armour 14.4% came home without the rule. When they slowed every one of
these monsters it was 12.6%: the wand was empty before the worst part. When they kept it for fights they did not win with
95% certainty it was 18.3%.

**Things close by.** From level 13 on the player looks for the stairs before anything else. It used to walk past things a
step or two away, to come back for them later, and often never did. Now it first picks up scrolls, potions and wands
within two steps, and food within three while it has fewer than two meals. If the pack is full, something useless is
dropped for the food.

**Better equipment.** On the upper levels a mace wins as surely as a two-handed sword, so the sword stayed in the pack.
Now equipment is also judged by what it will be worth on level 17.

**Unknown potions.** With the Amulet in the pack the hero used to try them in quiet moments. That did slightly more harm
than good, so he leaves them alone.

The test used three groups of games that had not been used for anything. What would count as a success was written down
beforehand. Both versions played with the same dice:

| | `second-win` | `final` | difference (95% interval) |
|---|---:|---:|---:|
| 10,000 games from the start: reached level 13 | 19.9% | 21.2% | +1.3 (±0.6) |
| reached level 17 | 5.4% | 6.5% | +1.1 (±0.6) |
| reached level 20 | 0.71% | 1.25% | +0.54 (±0.26) |
| 1,533 heroes from level 17, in plate mail of protection 17: reached level 26 | 25.6% | 32.0% | +6.4 (±2.8) |
| took the Amulet | 19.6% | 25.5% | +5.9 (±2.6) |
| came home | 11.4% | 15.4% | +4.0 (±2.2) |
| 2,302 heroes from level 17, in their own armour: reached level 19 | 33.0% | 37.0% | +4.0 (±1.9) |
| reached level 20 | 18.3% | 20.3% | +2.0 (±1.7) |

Most of this comes from picking things up. Without that part 12.2% of the second group came home, without the wand rule
15.3%, because few heroes own such a wand. Of the 154 who did, 23.4% came home instead of 11.7%.

Estimated in the same way and from the same heroes as in [After the first win](#after-the-first-win), and with 1.2 times
as many of them getting to level 17, `final` should win **one game in 1.1 million** (95% interval 0.7 to 2.0 million),
against 2.2 million for `second-win`.

## The third win

On 1 January 2027 at 19:32 Japan time `final` began to play new games on the PC. It stopped by itself when it had won, at
03:03 in the night:

| | Games | Level 17 | Level 26 | Amulet | Came home |
|---|---:|---:|---:|---:|---:|
| `final` | 384,749 | 26,241 | 88 | 36 | **1** |
| `second-win`, its own numbers scaled to as many games | 384,749 | 21,972 | 32 | 13 | 0.3 |

These games do show which version is better. Level 26 was reached 2.7 times as often and the Amulet taken 2.8 times as
often, far beyond chance. About the wins one win says little, as before.

The win is seed 2027284696: 16,642 inputs, 16,383 turns, 6,770 points, out of the dungeon with 88 of 88 hit points. The
first two winners wore plate mail. This one never found anything better than the ring mail everybody starts with. Four
scrolls brought it from protection 4 to 8, and from level 17 on the monsters hit him with 157 of 188 blows.

On level 18 he picked up a wand he did not know. At the foot of the next stairs stood a black unicorn that he could
neither beat nor escape. He tried the wand on it, and it slowed down. The wand held seven charges, and seven monsters
died of it: the unicorn, two jabberwocks, a griffin, and three dragons on level 22, the first of them right beside the
spot where a trap door had dropped him. With the unicorn he had no room to step back. None of the other six touched him
again once it was slow. On level 17 he had been of experience level 8, on level 23 he was of level 13.

How much the rule matters can be measured. From the step on which he picked up the wand he was played on with new dice,
1,500 times each: he came home 16 times, without the rule 5 times, and as `second-win` 4 times.

Twice it was close. On level 25, with the wand empty, another dragon took him from 84 to 16 hit points in four blows. He
zapped a second unknown wand at it. It was polymorph, and the dragon became a Venus flytrap. On the way home two trap
doors dropped him from level 21 back to level 23, and there a black unicorn left him 4 of 88. He struck once more, and it
fell.

And there was luck. Nothing about him stood out when he came to level 17. Played on from there with new dice 4,200 times,
he came home 8 times.

### The hero who stood still

Another hero of the same run should have won before him. Seed 2023539302 came back to level 3 with the Amulet and all of
his 85 hit points. A nymph had stolen his bow on level 18, so he took up another one, which he did not know, to shoot a
hobgoblin. It was cursed. From then on he tried to change back to his mace in every single turn, was told "You can't. It
appears to be cursed", and stood there for 42,000 turns, until the limit of 60,000 turns ended the game. With the Amulet
one never gets hungry, and nothing on level 3 could hurt him.

The rule that chooses between two blades had always looked at the curse. The rules for the bow had not. On the upper
levels the same thing happened the other way round, to heroes with a cursed sword who wanted to shoot an ice monster in
its sleep. It happened in about one game in 860 and mostly cost a hundred turns or so. `final` now leaves a weapon that is
known to be cursed in the hand and fights with it.

Played again from the seed, the hero does the same for 17,785 inputs. Then he walks on, shoots a hobgoblin and a bat with
the cursed bow, and comes home after 17,972 inputs, with 85 of 85 hit points and 9,002 points. With sixty new dice from
his arrival on level 3 he comes home sixty times, and once without the change. It does not count as a fourth win, because
his dungeon had been played before. The game of the third win is still the same, key for key.

`python -m ai play --seed 2027284696` and `python -m ai play --seed 2023539302` play the two games again and show them.
