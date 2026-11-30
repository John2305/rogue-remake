"""Codex text (English).

Same layout and placeholders as codex_zh.py (see its header): {k:function}, {m:letter}, {p:…} {s:…} {r:…} {st:…}
{w:…} {a:…} {t:icon}, {fruit}; section markup "## ", "- ", "* ", "+ ", "| a | b |", [[weapons]] etc.
"""

LABELS = {"what": "What it is", "use": "What it does", "ex": "Example", "how": "How to tell"}
LABELS_MON = {"what": "What it is", "use": "What it does", "ex": "Example"}
LABELS_TERRAIN = {"what": "What it is", "use": "Good to know", "ex": "Example"}
TIP = "Tip"
TIP_SEP = ": "
FULL_NAME = {"potion": "potion of {name}", "scroll": "scroll of {name}",
             "ring": "ring of {name}", "stick": "wand of {name}"}
FOOD_NAME = "food ration"
FRUIT_NAME = "fruit"
TERRAIN_NAME = {
    "wall": "wall", "door": "door", "secret_door": "secret door", "floor_lit": "floor (lit room)",
    "floor_dark": "floor (dark room)", "passage": "passage", "hidden_passage": "hidden passage", "maze": "maze",
    "stairs": "staircase", "trap": "trap (kind not known yet)",
}
TABLE_HEAD = {"weapons": "weapon|in hand|thrown", "armors": "armor|armor value", "levels": "level|exp"}
ARROW_THROWN = "2d3 from a bow; 1d1 without"
LEVELS_NOTE = "8000000 experience is level 21, the highest."
LEVELS_RANGE = "usually on levels {a}-{b}"
LEVELS_DEEP = "level {a} and deeper"
MON_LINE = "Lv {lvl}  Arm {arm}  Attack {dmg}  Exp {exp}  {lv}"
KEYS_EDIT = "Listed for your current key set. Change keys in Menu > Settings > Keys. Left: what it does; middle: your key; right: the original Rogue key."

PAGE = {
    "play": "How to play",
    "monster": "Monsters",
    "item": "Items",
    "terrain": "Terrain",
    "rules": "Rules",
}

PLAY = {
    "search": ("Lost? Search first", """Walked into a dead end, or explored the whole level without finding the stairs? There is almost certainly a hidden door or passage.

- Stand next to a wall (or at the end of the dead end) and press Search ({k:search}). It checks the 8 squares around you.
- Each search: a secret door has a 1 in 5 chance to show up, a hidden passage 1 in 3, a hidden trap 1 in 2. So search several times.
- It is harder while blind (1 in 7 for doors) or hallucinating (1 in 8).
- Example: 10 searches next to a secret door find it about 9 times in 10 (1 - 0.8 to the 10th power = 89%).
* Searching takes one turn like resting and heals you just the same, and it looks for things too. Whenever you need to wait (to heal, or to let a monster come to you), search.
* Level 1 has no secret doors or hidden passages; deeper levels have more."""),

    "searching": ("Searching repeatedly", """- Hold the search key (or hold the Search button): after about a third of a second you keep searching, many turns per second, until you let go.
- Right-click the Search button: search 10 / 20 / 50 turns, or until something is found, until your HP is full, or until your hunger state changes.
- It stops by itself when: a new message appears, something is found, the goal is reached, a new monster shows up, or you lose HP. After it stops, press again to keep going.
- Marks over your head: a small question mark for each search; a big yellow exclamation mark when a secret door, hidden passage or trap turns up; a red exclamation mark over a monster that walks into view while you stand still.
- Example: HP 5/20 at level 1 heals 1 point every 19 turns, almost 300 turns to full. Right-click Search and pick "until HP is full": done in seconds, and it stops if a monster comes.
- A count works too: press 1, 0, then Search = search 10 times."""),

    "walk": ("Walking and holding a key", """- Arrow keys move one step (8 directions; the modern key set also has letter keys, see "Keys"). Walking into a monster attacks it. Walking onto an item picks it up; use "move without picking up" ({k:move_nopick}) to step on it without taking it.
- You can't cut diagonally past a wall corner, and you can't enter or leave a doorway diagonally; monsters can't either. Doors don't need opening: just walk through.
- Hold a direction key (after about 0.2 seconds) to keep walking step by step, until you let go:
- you follow corridors around corners;
- you stop at a fork the first time you reach it; later you walk straight through it as long as the way ahead is open; you stop at dead ends;
- you won't step into a monster: holding a key never attacks for you, press again to fight;
- you can keep walking while monsters are in view, even when one hits you; a monster you haven't seen during this hold stops you;
- a "More" prompt, stepping on a trap, or being unable to move also stops you.
- Example: hold a direction in a long corridor and you follow it around every bend to the next door or to the first new fork.
- Walking speed: Menu > Settings > General (5 to 20 steps a second)."""),

    "goal": ("Your goal", """You go alone into the Dungeons of Doom. The goal is to get down to level 26, find the Amulet of Yendor, and carry it back up to the surface.

- The dungeon is random every game. Each level is split into 3 x 3 blocks with at most one room each; some blocks are only a junction of passages.
- You can only go down: once you take the stairs, the level above is gone. Only with the Amulet can you go up, and the levels above will be brand new.
- You don't have to explore a whole level: take the stairs whenever you like. Exploring finds more items and experience; rushing down means tougher monsters sooner.
- Death is permanent. Saving only means "leave for now": saving quits, and loading a save uses it up.
- Example: on level 1 you only meet the {m:K}, {m:E}, {m:B}, {m:S} and {m:H}; around level 10 come the {m:N} and the {m:A}, which steal things and spoil armor; past level 20 come the {m:G}, {m:J} and {m:D}."""),

    "tips": ("Five things to remember", """+ Let monsters come to you: walking up to you uses their turn, so you strike first.
+ When your HP is down to about half, search in place until it's full again (and maybe find a secret door).
+ Try unknown scrolls and potions when your HP is full and no monster is near.
+ Unknown weapons and armor may be cursed: once on, they won't come off.
+ When you can't find a way on, search a few rounds at dead ends and along walls.

Example: at level 1 you have 12 HP and a {m:H} hits for up to 8. Wait for it to come to you and you get the first swing."""),

    "turns": ("What a turn is", """Nothing moves until you do. Take your time with every step.

- Moving a step, attacking, quaffing, reading, eating, searching and resting each take one turn. Putting armor on or taking it off takes two turns each.
- Looking at your pack, the codex or the discoveries, identifying a trap, and taking the stairs take no turns.
- After you act, every awake monster acts once. Most are as fast as you; flying monsters take two steps a turn when not next to you; hasted ones act twice.
- Press a number before a command to repeat it: 1, 0, then Search searches 10 times. Being hit, stepping on a trap, getting hungry and so on stop the repeat.
- When the game asks you to pick an item, a list of fitting items pops up; if nothing fits, the game says "you don't have anything appropriate" and skips the question.
- Example: during the two turns you spend putting on armor, a {m:H} next to you can hit you twice. Change armor when no monster is around."""),

    "screen": ("Reading the screen", """## Message area (top)
All messages from your last action, up to 5 lines. Click it (or the "Message log" button at its top left, or {k:msglog}) for the full log. When the game asks a question (pick an item, pick a direction...), the question is on the last line. "More" prompts are passed automatically by default (Settings > General can make them manual).

## Map
- In corridors and dark rooms the view follows you and you stay in the middle; in a lit room the whole room is framed.
- Bright parts are what you can see now; dimmed parts are what you remember, and may have changed.
- Torches on lit-room walls and the lantern glow in dark places are only decoration.
- Items on the floor: things you've never held show only their class (potion, scroll...); pick them up to learn which kind. Things you dropped or threw are drawn as in your pack.
- Traps: kinds you know are drawn by kind; unknown ones use a generic picture.
- Rusted armor shows rust spots on its icon in the equipment bar and pack, up to three levels.
- Animations just help you see what happened: press any key and the current one ends at once; your move still counts. Too slow? Settings > General > Animation speed: Fast or Off.

## Minimap (top right)
- The level is split into nine blocks (3 x 3). The block under the mouse lights up; click it and the view moves to the room you've seen there (you don't walk). Blocks you've seen nothing of do nothing.
- The white cross is you, the cyan boxed dot is the stairs, red dots are monsters in view, yellow dots are items you've seen.
- Press {k:stairs_view} to look at the room with the stairs (nothing happens if you haven't seen them). Click "Back to hero", press Esc or {k:recenter}, or just keep playing to come back.

## Status bar
Level; gold; HP (now / max; the thin bar turns orange below half and red below a quarter); Str; Arm (higher is harder to hit); Lv; Exp (now / needed for the next level); tags for special states (weak, confused, blind, hallucinating, hasted, floating, glowing hands); then the turn count and hunger (fed > Hungry > Weak > Faint, with a rough number of turns left). Hover Str, Arm, Lv or a tag for details.

## Bottom
- Left: equipment (weapon in hand, armor worn, a ring on each hand).
- Middle: your pack in blocks by class; each slot shows its letter (top left) and count (top right).
- Right: Search (the biggest), Up / Down stairs, Rest, Discoveries, Help (opens this codex), Menu.
- Example: the status bar says "HP 6/20" with a red bar - time to stop and search until healed."""),

    "mouse": ("What the mouse does", """- Hover anything (a map square, an item in your pack, a number on the status bar) to see what it is.
- Left-click the map to pin that square's description (it goes away on your next action). Left-click the message area to open the message log.
- Right-click a monster next to you: attack, attack repeatedly, fight to the death. Right-click yourself: rest, search, pick up, stairs. Right-click a trap next to you: identify it. Right-click a distant monster in a straight line: throw, zap.
- Right-click an item in your pack: what you can do with that class (quaff, read, eat, wear, put on, zap, fire...), plus throw, drop, wield and note.
- Hold the left button and drag the map to look elsewhere (you don't move). Click "Back to hero", press Esc, or do anything to come back.
- When the game asks for a direction, left-click a square in that direction.
- Prefer the keyboard only? Turn on "Keyboard only" in Settings > General.
- Example: hover a monster to see its name, level, armor and attack dice, e.g. "hobgoblin: level 1, armor 5, attack 1d8"."""),

    "save": ("Saving, quitting and game logs", """- Save: Menu > "Save and quit" (when the game is waiting for a command). Closing the window saves too. Loading a save uses it up.
- Give up this game: Menu > "Quit this game", any time; it goes on the high scores with your gold.
- Esc: with a window open (menu, codex...) it closes the top one; while the game asks a question (an item, a direction...) it cancels the question; while walking, searching or fighting repeatedly it stops; otherwise it opens the menu.
- Every game keeps a "game log" automatically: the starting seed and every key you pressed, so the game can be replayed exactly. Only the last 30 finished games are kept (saved games are never removed). Use "Open game logs folder" in the menu or on the title screen.
- To keep one forever: press "Keep this game forever" on the end screen; it is copied into the "kept" folder inside the game logs folder and never removed automatically.
- "Watch game logs" on the title screen replays a game: pause, single-step, speed up or down, jump to a level or to just before the end. You can only watch.
- Example: died on level 7 and want to see how? Title screen > Watch game logs > pick the top game > jump to "before the end"."""),

    "keys": ("Keys", """[[keys]]"""),
}

RULES = {
    "tohit": ("Hitting and missing", """Each attack has two steps: first whether it hits, then (if it hits) the damage. You and the monsters use the same rule.

## The roll
1. Roll a 20-sided die for a number from 0 to 19.
2. Add the attacker's to-hit bonus.
3. It hits if the result reaches "10 + defender's armor - attacker's level".
So the chance to hit = (attacker's level + 10 - defender's armor + to-hit bonus) / 20, from 0% to 100%.
Armor works the same way for you and for monsters: the higher the number, the harder to hit.

## You hitting monsters
- Your to-hit bonus = the first number in your weapon's name + the strength bonus (see "Strength") + a ring of dexterity (only for the weapon in your hand).
- Thrown or fired things: their own first number + the strength bonus; arrows fired from a bow also add the bow's first number.
- Each level you gain adds 5%.
- Example: level 1, strength 16, the starting +1,+1 {w:mace}, against an {m:O} (armor 4): (1 + 10 - 4 + 1) / 20 = 40%; a {m:H} (armor 5) 35%; an {m:E} (armor 3) 45%.

## Monsters hitting you
- Monsters have no to-hit bonus, but an old quirk of the game treats you as "not moving" almost all the time, so monsters nearly always get +4 against you.
- Example: a level 1 {m:H} against your armor 4: (1 + 10 - 4 + 4) / 20 = 55%; with armor 5, 50%.
- Monsters with several attacks a turn (written like 1d2/1d5/1d5) roll each one separately.
* Let monsters come to you: walking up uses their turn, so the next swing is yours."""),

    "damage": ("Damage", """After a hit, damage is rolled.

- Your damage = weapon dice + the second number in the weapon's name + the strength damage bonus + a ring of increase damage (only for the weapon in your hand).
- "2d4" = roll two 4-sided dice and add them: 2 to 8. "1d2/1d5/1d5" = three attacks a turn, each rolled on its own.
- Thrown things use the "thrown" dice below, plus their own second number and the strength bonus. Arrows from a bow use 2d3; an arrow thrown without a bow does 1. Bare hands do 1d4.
- Armor only decides whether you are hit; it does not reduce damage.
- When a monster hits you it rolls its attack dice (hover a monster to see them; all are on the Monsters page), nothing added.
- Example: the starting +1,+1 {w:mace} at strength 16: 2d4 + 1 + 1 (strength 16 gives +1 damage) = 4 to 10. Arrows from the {w:short bow}: 2d3 + 1 = 3 to 7.
- Thrown things that miss land near the target and can be picked up again.

[[weapons]]"""),

    "strength": ("Strength", """You start with strength 16; it ranges from 3 to 31. It changes your to-hit and damage in melee and when throwing:

| Str | 3 | 4 | 5 | 6 | 7-15 | 16 | 17 | 18 | 19-20 | 21 | 22-30 | 31 |
| To-hit | -4 | -3 | -2 | -1 | 0 | 0 | +1 | +1 | +1 | +2 | +2 | +3 |
| Damage | -4 | -3 | -2 | -1 | 0 | +1 | +1 | +2 | +3 | +4 | +5 | +6 |

- Raised by: {p:gain strength} (+1), {r:add strength} (its number, while worn).
- Lowered by: {p:poison} (-1 to -3), a {m:R} bite, a {t:trap_dart} (1 each, with a chance to resist). A {r:sustain strength} prevents all of these.
- A {p:restore strength} brings strength back to the highest you've had.
- The status bar shows one number; hover it to see what it is made of.
- Example: drinking from 16 to 17 gives +1 to-hit (5% more chance); a {m:R} bite down to 15 costs 1 damage."""),

    "armor": ("Armor", """The higher the armor number on the status bar, the harder you are to hit: 5% per point.

[[armors]]

- No armor is 0. Armor can also have a bonus or penalty, shown in its name as soon as you wear it (weapons need identifying).
- You wear one suit; changing takes off then puts on, two turns each.
- An {m:A} and a {t:trap_rust} make the worn armor 1 worse each time ({a:leather armor} doesn't rust; a {s:protect armor} or a {r:maintain armor} prevents it).
- A {r:protection} adds its number too, but the status bar doesn't show that part.
- Example: you start in +1 {a:ring mail} (3 + 1 = armor 4 on the status bar). {a:plate mail} (7) is 3 better: 15% less chance to be hit."""),

    "hp": ("HP and healing", """- You start with 12 HP. Each level adds 1 to 10 to the maximum.
- Wounds heal by themselves: at levels 1-7, 1 HP every (21 - 2 x level) turns; from level 8, 1 or more HP every 3 turns, more at higher levels.
- {p:healing} and {p:extra healing} heal at once; if you overflow your maximum, it goes up by 1 (2 when extra healing overflows a lot).
- Resting and searching both take a turn and heal the same; searching also looks for things, so search while healing.
- A {r:regeneration} heals 1 more each turn, but eats a lot of food.
- Example: level 1 heals 1 every 19 turns; level 5 every 11; level 7 every 7."""),

    "exp": ("Experience and levels", """Defeating monsters gives experience; stronger monsters give more (each monster's base experience is on the Monsters page; one with more HP gives a little extra). You go up a level when you reach these numbers:

[[levels]]

- A new level gives +1 to 10 max HP, 5% more to-hit, better resistance to poison and magic, faster healing from level 8, and stronger healing potions.
- A {m:W} that hits you may drain a level, and some max HP with it.
- Example: a {m:H} gives about 3 experience; 4 of them (12) take you from level 1 to 2 (needs 10)."""),

    "hunger": ("Hunger", """- You use 1 food point each turn. You start with enough for about 1000 turns before getting hungry.
- At the right of the status bar: fed > Hungry (under 300 left) > Weak (under 150) > Faint (none left; each turn a 1 in 5 chance to faint for 4 to 11 turns). About 850 turns after running out you starve to death.
- Eating one ration adds 1100 to 1499; you can store up to 2000 and the rest is wasted.
- Rings make you hungrier: the {r:protection}, {r:add strength}, {r:sustain strength}, {r:stealth} and {r:maintain armor} add 1 per turn; {r:searching}, {r:dexterity} and {r:increase damage} add a third on average; {r:see invisible} a fifth; {r:regeneration} adds 2; {r:adornment}, {r:aggravate monster} and {r:teleportation} add nothing; a {r:slow digestion} saves about half.
- Food is scarce, but never missing for long: if three levels in a row produced no food, the next level's first item is food.
- Example: "Hungry 280" on the status bar is still in time: almost 300 turns until Faint. Eat too early and anything over 2000 is wasted."""),

    "identify": ("Identifying things", """Potions show only a color, scrolls a string of odd words, rings a gem, wands a material. Which color is which potion is shuffled every game, but within one game the same color is always the same potion.

Three ways to learn what something is:
1. Use it. When the effect is obvious, the game shows its name, and every one of that kind shows the real name from then on.
2. Identify scrolls. There are five, one per class: potions, scrolls, weapons, armor, and "rings and wands". Read one and pick an item; its name, bonus and charges are all shown.
3. Watch the messages. Some things never get named by the game, but only they produce a certain message. Once that entry is unlocked in the codex, your pack marks what it is for you.

- Armor shows its bonus when worn; a weapon's bonus, a wand's charges and a ring's bonus need an identify scroll.
- After using something unknown, hover it to see what happened "last time you used it"; right-click > Note in your pack to write down your guess.
- A "display name" you give a potion, scroll, ring or wand in the codex is used in every later game once you know that kind.
* An identify scroll is used up when read: with nothing of its class in your pack it's wasted. Collect a few things first.
* Read unknown scrolls with full HP and no monsters around: some call monsters, one puts you to sleep.
- Example: this game "red potion" = potion of healing; next game red might be poison."""),

    "curse": ("Curses and enchanting", """- About 1 in 10 weapons found is cursed (to-hit -1 to -3), 1 in 5 armors (1 to 3 worse); a third of rings with a bonus are -1 and cursed; the {r:aggravate monster} and the {r:teleportation} are always cursed.
- You can't see a curse in the name. Its only effect: once equipped it can't be removed (the weapon can't be put down, the armor taken off, the ring removed).
- To lift it: a {s:remove curse} (for things you have equipped); a {s:enchant armor} also uncurses the worn armor; a {s:enchant weapon} the wielded weapon.
- Enchanting: a {s:enchant weapon} gives the weapon in hand +1 to-hit or +1 damage; a {s:enchant armor} gives the worn armor +1. You must be holding / wearing it.
- There are good ones too: about 5% of weapons and 8% of armor have a bonus.
* Think before swapping a good weapon or armor for an unknown one.
- Example: putting on -2 {a:chain mail} (5 - 2 = 3) is worse than your starting 4, and it won't come off until you read a {s:remove curse}."""),

    "status": ("States you can be in", """Each of these has a message when it starts and when it ends. The status bar shows tags for some of them, but not how long is left.

| State | Lasts | Effect |
| Confused | about 20 turns | you often walk the wrong way; aim may be off |
| Blind | about 850 turns | you can't see monsters or surroundings; searching is harder. Healing cures it |
| Hallucinating | about 850 turns | monsters and floor items look random; searching is harder. Extra healing cures it |
| Floating | about 30 turns | traps can't catch you; you can't pick things up or use stairs |
| Hasted | 4-7 turns | two actions per turn. Another haste potion while hasted makes you faint |
| See invisible | about 850 turns, or while wearing the ring | you can see the {m:P} |
| Sensing monsters | about 20 turns | every monster on the level is shown |
| Asleep / frozen / fainted | a few turns | you can't act; monsters hit freely |
| Caught in a trap | 3 moves | you can't walk; anything else is fine |
| Held | until the {m:F} dies | you can't walk |
| Weak | until strength comes back | your strength is below normal (the tag says how much) |

- When the same state comes again, its time is added on.
- Example: a {m:M} looked at you and you're confused - don't wander; search in place for about 20 turns until "you feel less confused now"."""),

    "monsters": ("How monsters behave", """- Most monsters start asleep. A mean monster that comes into your view has a 2 in 3 chance to wake and come at you (not while you wear a {r:stealth}); others stay asleep unless you bother them.
- Once awake they chase you (heading for the door first if you're in another room). They don't heal by themselves.
- Wandering monsters show up from elsewhere now and then, so waiting around isn't safe.
- Monsters get stronger deeper down; after level 26 each level adds +1 level and +1 armor to new monsters; from level 30 they are all hasted.
- When you can't win: take the stairs (monsters don't follow), throw or fire from a distance, use a wand, or run.
- Example: an {m:O} loves gold and goes to guard the gold in its room; leave the gold alone and it may just stay there."""),

    "ending": ("Death, score and winning", """- At 0 HP, starving or freezing to death, the game ends at once.
- Your score is your gold. Being killed costs a tenth of it; quitting costs nothing.
- Bringing the Amulet of Yendor back to the surface wins: everything in your pack is sold and added to your score (unidentified things at half price).
- The Amulet is on level 26; only with it can you go up. Monsters are still there on the way back.
- High scores are on the title screen; only the top ten are kept.
- Example: killed on level 9 with 800 gold scores 720; quitting with the same gold scores 800."""),
}

MON = {
    "K": ("A bird of prey, one of the commonest early foes.",
          "Mean and flying: when not next to you it moves two squares a turn, so you can't outrun it. Hits for 1-4.",
          "At level 1 with the starting mace: (1 + 10 - 3 + 1) / 20 = 45%. It hits your armor 4 55% of the time."),
    "E": ("A big bird, the weakest kind.",
          "Mean: chases you once awake. Hits for only 1-2.",
          "Worth 2 experience; five of them take you to level 2. You hit it 45% of the time."),
    "B": ("A bat flitting around.",
          "Flies, and half the time it flutters about at random. Armor 7, hard to hit, but it bites for only 1-2.",
          "At level 1 with the mace you hit it only (1 + 10 - 7 + 1) / 20 = 25%. When it flies off, don't chase it; let it come back."),
    "S": ("A snake.",
          "Mean: chases you once awake. Hits for 1-3.",
          "You hit it 35% of the time; it hits your armor 4 55% of the time for 2 on average."),
    "H": ("One of the commonest early foes.",
          "Mean: it usually wakes as you come near and chases you. Hits for 1-8, the hardest hitter of the first levels.",
          "You start with 12 HP; two good hits can kill you. With the starting mace you hit it (1 + 10 - 5 + 1) / 20 = 35%, for 4-10. Let it come to you."),
    "I": ("A moving lump of ice.",
          "Does no damage: a hit freezes you for 2-3 turns, and you can't act while frozen; frozen too long in a row (over 50 turns) and you freeze to death. Leave it alone and it stays asleep.",
          "Armor only 1, easy to hit: (1 + 10 - 1 + 1) / 20 = 55% at level 1. Walk around it if you can; if you must fight, shoot it from a distance."),
    "R": ("A poisonous snake.",
          "Mean. Hits for 1-6; a bite may cost you 1 strength (with a chance to resist; not while wearing a ring of sustain strength).",
          "Armor 7, only 25% at level 1. Dropping from 16 to 15 strength costs 1 damage, so shoot it first if you can."),
    "O": ("An orc.",
          "Greedy: it goes to guard the gold in its room and attacks when you go for the gold. Hits for 1-8.",
          "You hit it 40%; it hits your armor 4 55%. Worth 5 experience."),
    "Z": ("A walking corpse.",
          "Mean: chases you once awake. Hits for 1-8. Armor only 2, easy to hit.",
          "At level 1 with the mace: (1 + 10 - 2 + 1) / 20 = 50%. Being level 2, it hits your armor 4 60% of the time."),
    "L": ("A little gold thief.",
          "A hit steals some of your gold, then it vanishes. Leave it alone and it stays asleep. Killing it drops a pile of gold.",
          "It hits for just 1, but one hit can cost dozens of gold. If it's asleep, walk around it or strike first."),
    "C": ("A centaur.",
          "Three attacks a turn: 1-2, 1-5, 1-5, each rolled separately. Leave it alone and it stays asleep.",
          "Up to 12 if all three hit. At level 4 it hits your armor 4 70% of the time with each."),
    "Q": ("A zebra-like beast.",
          "Mean. Two attacks a turn, 1-5 each. Armor 7, hard to hit.",
          "Up to 10 if both hit. At level 3 you hit it (3 + 10 - 7 + 1) / 20 = 35%."),
    "A": ("A creature that makes metal rust.",
          "Mean. Does no damage: a hit makes your worn armor 1 worse (leather doesn't rust; nor does armor protected by a scroll of protect armor or a ring of maintain armor).",
          "Three hits take your starting armor 4 down to 1. You can take your armor off before fighting it (two turns) and put it back on after."),
    "N": ("A thieving nymph.",
          "A hit steals one magic item (a potion, scroll, ring, wand...; never one you have equipped), then she vanishes. Leave her alone and she stays asleep.",
          "Armor only 1, easy to hit, and not much HP: kill her quickly if you can, otherwise keep away. Worth 37 experience."),
    "Y": ("A yeti.",
          "Two attacks a turn, 1-6 each. Leave it alone and it stays asleep.",
          "Up to 12 if both hit. Worth 50 experience, a good source mid-dungeon."),
    "F": ("A man-eating plant.",
          "Mean, but it never moves. A hit grabs you so you can't walk away; only killing it frees you. While held, each of its misses hurts you even more (an old quirk of the original game).",
          "Level 8, about 36 HP. If you're not sure you can win, don't walk next to it; use arrows or wands from a distance."),
    "T": ("A troll, a strong deep foe.",
          "Mean. Three attacks a turn: 1-8, 1-8, 2-12.",
          "Up to 28 if all three hit. If you can't win, go around it or take the stairs."),
    "W": ("A wraith.",
          "Hits for 1-6; each hit has a 15% chance to drain one of your levels, and 1-10 max HP with it. Leave it alone and it stays asleep.",
          "After losing a level, if your experience is already enough to regain it, the level on the status bar turns yellow with an up arrow; one more kill brings it back."),
    "P": ("An invisible phantom.",
          "Invisible: you normally can't see it, you just get hit by \"something\". Hits for 4-16.",
          "A potion of see invisible or a ring of see invisible lets you see it. Otherwise, hit back towards where the blows come from."),
    "X": ("A mimic posing as an item.",
          "It looks like an item (a potion, a scroll, gold...) and keeps still until you come close or try to pick it up, then attacks. Hits for 4-16.",
          "Deep down, a lone item lying around can be tested with a thrown arrow. Once revealed, it's an ordinary monster."),
    "U": ("A black unicorn, a strong deep foe.",
          "Mean. Three attacks a turn: 1-9, 1-9, 2-18. Armor 12, very hard to hit.",
          "Even at level 10 with +2 to-hit you only hit it (10 + 10 - 12 + 2) / 20 = 50%."),
    "M": ("A medusa.",
          "Mean. Three attacks a turn: 3-12, 3-12, 2-10. The first time she sees you after waking (you're in a lit room or close by) her gaze may confuse you; not while you're blind or hallucinating.",
          "Up to 34 if all hit. Wandering while confused is dangerous: fight or wait where you stand."),
    "V": ("A vampire.",
          "Mean. Hits for 1-10; each hit has a 30% chance to drain 1-3 max HP.",
          "The longer the fight, the more max HP you lose. Finish it from a distance if you can."),
    "G": ("A griffin, one of the strongest deep foes.",
          "Mean and flying. Two attacks a turn: 4-12, 3-15.",
          "Up to 27 if both hit; it flies, so you can't outrun it. Worth 2000 experience."),
    "J": ("A jabberwock.",
          "Two attacks a turn: 2-24, 2-8. Leave it alone and it stays asleep.",
          "The first attack alone can do 24. Don't wake it."),
    "D": ("A dragon, the strongest monster.",
          "Mean. Three attacks a turn: 1-8, 1-8, 3-30. When in a straight line with you (row, column or diagonal) and fairly close (6 squares straight, 4 diagonally), each turn it has a 1 in 5 chance to breathe fire (6d6, 6-36), even when next to you.",
          "Don't stand in line with it. A wand of fire can't hurt it. Worth 5000 experience."),
}
MON_NOTE = """True for all monsters: most start asleep; mean ones wake as you come near and chase you; they don't heal by themselves; wandering monsters come looking for you; after level 26 each level adds +1 level and +1 armor; from level 30 they are all hasted.
"Arm" is in the same direction as your own armor on the status bar: higher is harder to hit. "Usually on levels" is where it can be generated."""

GROUP = {
    "potion": ("Potions", "Right-click > Quaff ({k:quaff}). 14 kinds, good and bad; which color is which is shuffled every game."),
    "scroll": ("Scrolls", "Right-click > Read ({k:read}). 18 kinds; which title is which is shuffled every game. You can read while confused."),
    "ring": ("Rings", "Right-click > Put on / Remove; one on each hand. 14 kinds. Rings don't show their name when worn: only a scroll of identify ring, wand or staff names them. Most rings make you hungrier; a third of rings with a bonus are -1 and cursed."),
    "stick": ("Wands and staffs", "Right-click > Zap ({k:zap}); most ask for a direction. 14 kinds, each with a number of charges; when empty, zapping only says \"nothing happens\" (for every kind)."),
    "weapon": ("Weapons", "Right-click > Wield. Numbers are the damage dice in hand / thrown."),
    "armor": ("Armor", "Right-click > Wear / Take off, two turns each. The number is the armor value on the status bar (without bonus)."),
    "food": ("Food", "Right-click > Eat ({k:eat})."),
    "misc": ("Other", ""),
}
ITEM_NOTE = """Your pack holds 23 things: a stack of potions, scrolls or food counts as one, a bundle of arrows or darts as one, anything else one each; gold takes no room. Anything can be wielded, thrown or dropped (not on stairs, doors or traps)."""

HOW_DRINK = "Named as soon as you drink it (the game shows its name)."
HOW_READ = "Named as soon as you read it (the game shows its name)."
HOW_ZAP = "Named as soon as you zap it (the game shows its name)."
HOW_RING = "Not named when worn; only a {s:identify ring, wand or staff} names it."
HOW_ID_ONLY = "No message and the game doesn't name it; only a {s:identify ring, wand or staff} does."

ITEM = {
    "potion": {
        "healing": ("A potion that heals at once.",
                    "Heals \"your level times a 4-sided die\"; if that overflows your maximum, the maximum goes up by 1. Cures blindness.",
                    "At level 3 one heals 3-12.", HOW_DRINK),
        "extra healing": ("A stronger healing potion.",
                          "Heals \"your level times an 8-sided die\"; overflowing raises the maximum by 1 (2 if by a lot). Cures blindness and hallucination.",
                          "At level 3 one heals 3-24.", HOW_DRINK),
        "gain strength": ("A potion that makes you stronger.",
                          "Strength +1.",
                          "Strength 16 to 17: +1 to-hit (5% more chance).", HOW_DRINK),
        "restore strength": ("A potion that brings strength back.",
                             "Restores strength lost to poison back to the highest you've had; does nothing if you never lost any.",
                             "Bitten down to 14 by a {m:R}, it brings you back to 16.",
                             "The game never names it by itself. The message \"hey, this tastes great.  It make you feel warm all over\" means it's this one."),
        "haste self": ("A potion that makes you fast.",
                       "For 4-7 turns you act twice each turn. Drinking another while hasted makes you faint.",
                       "Drink it when running from something: it takes one step, you take two.", HOW_DRINK),
        "see invisible": ("A potion that lets you see invisible things.",
                          "For about 850 turns you can see invisible monsters (the {m:P}).",
                          "Useful deep down when \"something\" keeps hitting you.",
                          "The game never names it by itself. \"this potion tastes like ... juice\" (the name of your fruit, {fruit} by default) means it's this one."),
        "monster detection": ("A potion that lets you sense monsters.",
                              "For about 20 turns every monster on the level is shown on the map (boxed).",
                              "After drinking you see a few boxed monsters and know where not to go.",
                              "The game never names it. If you drink it and get no potion message at all while boxed monsters appear, it's this one (once unlocked, the codex marks it for you). If there are no monsters you can't see, you only get \"you have a strange feeling for a moment\", shared with the {p:magic detection}, so you can't tell."),
        "magic detection": ("A potion that lets you sense magic.",
                            "Shows where every magic item on the level is (on the floor and carried by monsters).",
                            "Afterwards you know which rooms are worth a visit.",
                            "Named when it finds something. If it finds nothing you only get \"you have a strange feeling for a moment\", shared with the {p:monster detection}, so you can't tell."),
        "raise level": ("A potion that raises your level.",
                        "Level +1, and max HP +1 to 10 with it.",
                        "Level 1 to 2: 5% more to-hit.", HOW_DRINK),
        "levitation": ("A potion that makes you float.",
                       "For about 30 turns you float: traps can't catch you, but you can't pick things up or use stairs.",
                       "Drink it when you must cross a trap you know about.", HOW_DRINK),
        "confusion": ("A potion that makes you dizzy (bad).",
                      "For about 20 turns you often walk the wrong way.",
                      "One reason not to try unknown potions next to a monster.",
                      "Named when drunk while sober. While hallucinating the game doesn't name it, but \"what a tripy feeling!\" only comes from this one."),
        "blindness": ("A potion that blinds you (bad).",
                      "For about 850 turns you can't see monsters or your surroundings, and searching is harder.",
                      "A {p:healing} cures it.", HOW_DRINK),
        "hallucination": ("A potion that makes you see things (bad).",
                          "For about 850 turns monsters and floor items look random; searching is harder.",
                          "An {p:extra healing} cures it.", HOW_DRINK),
        "poison": ("A poisonous potion (bad).",
                   "Strength -1 to -3. Not while wearing a {r:sustain strength}.",
                   "Strength 16 drops to 13-15.", HOW_DRINK),
    },
    "scroll": {
        "identify potion": ("A scroll that identifies a potion.",
                            "Read it and pick a potion: its kind is shown.",
                            "Wasted if you have no potions, so collect a few first.", HOW_READ),
        "identify scroll": ("A scroll that identifies a scroll.",
                            "Read it and pick a scroll: its kind is shown.",
                            "Use it on the scroll you have the most of.", HOW_READ),
        "identify weapon": ("A scroll that identifies a weapon.",
                            "Read it and pick a weapon: both its bonuses are shown (so you see a cursed penalty too).",
                            "A {w:long sword} that turns out to be +1,+2 is safe to wield.", HOW_READ),
        "identify armor": ("A scroll that identifies armor.",
                           "Read it and pick armor: its bonus is shown.",
                           "Armor shows its bonus when worn anyway, so use it on a suit you haven't tried on.", HOW_READ),
        "identify ring, wand or staff": ("A scroll that identifies a ring or a wand.",
                                         "Read it and pick a ring, wand or staff: name, bonus and charges are all shown.",
                                         "The only way to name rings: the most valuable identify scroll.", HOW_READ),
        "enchant weapon": ("A scroll that improves your weapon.",
                           "The weapon in your hand gets +1 to-hit or +1 damage (even chance), and its curse is lifted.",
                           "+1,+1 {w:mace} becomes +2,+1 or +1,+2.",
                           "The game never names it by itself. A message like \"your mace glows blue for a moment\" (with your weapon's name) means it's this one; with no weapon in hand you only get \"you feel a strange sense of loss\", which is shared, so you can't tell."),
        "enchant armor": ("A scroll that improves your armor.",
                          "The armor you wear gets +1 and its curse is lifted; one level of rust comes off.",
                          "Armor 4 becomes 5: 5% less chance to be hit.",
                          "The game never names it by itself. \"your armor glows silver for a moment\" means it's this one; without armor there is no message at all."),
        "protect armor": ("A scroll that protects your armor.",
                          "The armor you wear can never rust again.",
                          "No more fear of the {m:A} or a {t:trap_rust}.",
                          "The game never names it by itself. \"your armor is covered by a shimmering gold shield\" means it's this one; without armor you only get \"you feel a strange sense of loss\", so you can't tell."),
        "remove curse": ("A scroll that lifts curses.",
                         "Uncurses the things you have equipped.",
                         "Stuck with a cursed ring? Read this and you can take it off.",
                         "The game never names it by itself. \"you feel as if somebody is watching over you\" means it's this one."),
        "magic mapping": ("A scroll with a map on it.",
                          "Draws the level's walls, doors, passages and stairs, including hidden ones.",
                          "The easiest fix when you can't find the stairs.", HOW_READ),
        "teleportation": ("A scroll that sends you away.",
                          "Teleports you to a random place on this level.",
                          "Use it to escape when surrounded.",
                          "Named when you land in another room. No message and you're suddenly somewhere else: it's this one (once unlocked, the codex marks it for you)."),
        "hold monster": ("A scroll that freezes monsters.",
                         "Holds the awake monsters within two squares of you.",
                         "Hold a strong monster next to you and walk away.",
                         "Named when it holds something. With no awake monster near you only get \"you feel a strange sense of loss\", so you can't tell."),
        "monster confusion": ("A scroll that confuses monsters.",
                              "Your hands glow red: the next monster you hit becomes confused and wanders about.",
                              "The status bar shows \"glowing hands\" until your next hit.",
                              "The game never names it by itself. \"your hands begin to glow red\" means it's this one."),
        "scare monster": ("A scroll that scares monsters.",
                          "Don't read it: drop it and stand on it, and monsters can't attack you in melee.",
                          "Reading it just brings distant laughter: wasted. Picking it up again after dropping it turns it to dust.",
                          "The game never names it by itself. \"you hear maniacal laughter in the distance\" means it's this one."),
        "food detection": ("A scroll that finds food.",
                           "Shows where the food on this level is.",
                           "Read it when you're about to faint from hunger.",
                           "Named when it finds food. With no food you get \"your nose tingles\", which also only comes from this one."),
        "sleep": ("A scroll that puts you to sleep (bad).",
                  "You sleep for 4-8 turns and can't do anything.",
                  "That's why unknown scrolls are best read with no monster around.", HOW_READ),
        "create monster": ("A scroll that makes a monster (bad).",
                           "A monster appears next to you.",
                           "Again, read unknown scrolls with full HP.",
                           "The game never names it by itself. When it works there is no message, just a new monster beside you; with no room around you, \"you hear a faint cry of anguish in the distance\", which only comes from this one."),
        "aggravate monsters": ("A scroll that angers monsters (bad).",
                               "Every monster on the level wakes and comes for you.",
                               "Best read unknown scrolls next to the stairs, so you can leave if it goes wrong.",
                               "The game never names it by itself. \"you hear a high pitched humming noise\" means it's this one."),
    },
    "ring": {
        "protection": ("A ring of protection.", "Its number adds to your armor (the status bar doesn't show this part) and helps against magic.",
                       "A +1 ring = 5% less chance to be hit.", HOW_RING),
        "add strength": ("A ring of strength.", "While worn, its number adds to your strength.",
                         "Put on a +2 one and your strength on the status bar goes from 16 to 18 at once.",
                         "If your strength changes the moment you put it on (and nothing else changed it), it can only be this one: once unlocked, the codex marks it for you; the game itself doesn't name it."),
        "sustain strength": ("A ring of sustain strength.", "Your strength can't be lowered by poison (the {m:R}, a {t:trap_dart}, {p:poison}).",
                             "Wearing it, a {p:poison} only makes you \"momentarily sick\", no strength lost.", HOW_RING),
        "searching": ("A ring of searching.", "Searches automatically once a turn, for free.",
                      "You find secret doors and traps just by walking.", HOW_RING),
        "see invisible": ("A ring of see invisible.", "You can see invisible monsters.",
                          "Wearing it, the {m:P} is as visible as any monster.", HOW_RING),
        "dexterity": ("A ring of dexterity.", "Its number adds to your weapon's to-hit.",
                      "+1 = 5% more chance to hit.", HOW_RING),
        "increase damage": ("A ring of increase damage.", "Its number adds to your weapon's damage.",
                            "A +2 one: the starting mace does 6-12.", HOW_RING),
        "regeneration": ("A ring of regeneration.", "Heals 1 more HP every turn.",
                         "Uses 2 more food a turn: the hungriest ring.", HOW_RING),
        "slow digestion": ("A ring of slow digestion.", "You get hungry slower: half a food point less per turn on average.",
                           "With one on, hunger comes about half as fast.", HOW_RING),
        "stealth": ("A ring of stealth.", "Mean monsters don't wake as you come near.",
                    "Lets you sneak past a sleeping {m:T}.", HOW_RING),
        "maintain armor": ("A ring of maintain armor.", "Your armor can't rust.",
                           "When an {m:A} hits you, you only see \"the rust vanishes instantly\".", HOW_RING),
        "adornment": ("A ring of adornment.", "Does nothing; it's just pretty.",
                      "Sells well if you win.", HOW_RING),
        "aggravate monster": ("A ring of aggravate monster (bad).", "Monsters wake and chase you; always cursed, so it won't come off.",
                              "You need a {s:remove curse} to take it off.", HOW_RING),
        "teleportation": ("A ring of teleportation (bad).", "Each turn a 1 in 50 chance to teleport you at random; always cursed.",
                          "About once every 50 turns: occasionally handy for escaping, usually a nuisance.", HOW_RING),
    },
    "stick": {
        "light": ("A wand of light.", "Lights up the room you're in (in a passage it only glows for a moment). 10-19 charges (other wands have 3-7).",
                  "One zap in a dark room and you can see all of it.", HOW_ZAP),
        "lightning": ("A wand of lightning.", "Fires a bolt (6d6, 6-36) that bounces off walls and can hit you on the way back.",
                      "Best against monsters lined up in a corridor.", HOW_ZAP),
        "fire": ("A wand of fire.", "Fires a bolt of flame (6d6) that bounces off walls. It can't hurt the {m:D}.",
                 "6-36, 21 on average: one zap kills most early monsters.", HOW_ZAP),
        "cold": ("A wand of cold.", "Fires a bolt of ice (6d6) that bounces off walls.",
                 "Like lightning: don't zap it at close range with a wall right behind the target.", HOW_ZAP),
        "magic missile": ("A wand of magic missile.", "Fires a small missile, about 2-5, which the monster may dodge.",
                          "For finishing off a weak monster or hitting something far away.", HOW_ZAP),
        "polymorph": ("A wand of polymorph.", "Turns a monster into a random other kind.",
                      "It may get weaker, or become a {m:D}: a gamble for when you can't win anyway.",
                      "Named when you can see what it turned into; no message."),
        "slow monster": ("A wand of slow monster.", "The monster moves only every other turn.",
                         "Against a slowed monster you get two attacks to its one.", HOW_ID_ONLY),
        "haste monster": ("A wand of haste monster (bad).", "The monster acts twice a turn.",
                          "Don't test unknown wands on dangerous monsters.", HOW_ID_ONLY),
        "teleport away": ("A wand of teleport away.", "Sends the monster somewhere else on the level.",
                          "When something you can't beat is next to you, zap and it's gone.", HOW_ID_ONLY),
        "teleport to": ("A wand of teleport to.", "Pulls a distant monster right next to you.",
                        "For getting the first swing at a weak monster far away.", HOW_ID_ONLY),
        "invisibility": ("A wand of invisibility (bad).", "Makes the monster invisible.",
                         "The monster vanished? It's still there, you just can't see it.", HOW_ID_ONLY),
        "cancellation": ("A wand of cancellation.", "Removes a monster's special power (stealing, rusting, draining, freezing...); a mimic shows itself.",
                         "Use it on the {m:N}, the {m:A}, the {m:W}.", HOW_ID_ONLY),
        "drain life": ("A wand of drain life.", "Halves your HP and splits what you lost among the monsters in the same room.",
                       "At 40 HP: you drop to 20 and two monsters in the room lose 10 each.",
                       "The game never names it. \"you are too weak to use it\" (under 2 HP) and \"you have a tingling feeling\" (no monster around) only come from this one."),
        "nothing": ("A wand of nothing.", "Does nothing at all.", "You zap, nothing happens, and a charge is gone.", HOW_ID_ONLY),
    },
    "weapon": {
        "mace": ("A mace, your starting weapon.", "For melee.", "Yours starts at +1,+1: 4-10 per hit at strength 16."),
        "long sword": ("A long sword.", "For melee; better than a mace.", "3-12 per hit (before bonuses)."),
        "two handed sword": ("A two-handed sword, the best melee weapon.", "For melee.", "4-16 per hit (before bonuses)."),
        "dagger": ("A dagger.", "Good in hand or thrown; usually found 2-5 at a time.", "1-4 each when thrown."),
        "spear": ("A spear.", "Can be used in hand or thrown.", "In hand 2-6 (4 on average), thrown 1-6 (3.5 on average)."),
        "short bow": ("A short bow; you start with one.", "Wield it to fire arrows (\"fire\" = throw an arrow). In melee it does only 1.",
                      "Yours is +1,+0: +1 to-hit with arrows."),
        "arrow": ("Arrows.", "Fired from a bow: 2d3; thrown by hand: 1. A bundle is 8-15; you start with 25-39.",
                  "Arrows that miss land near the target; pick them up again. 3-7 each at strength 16."),
        "dart": ("Darts.", "Thrown by hand, 8-15 to a bundle.", "1-3 each."),
        "shuriken": ("Shuriken.", "Thrown by hand, 8-15 to a bundle.", "2-8 each: the best thrown weapon."),
    },
    "armor": {
        "leather armor": ("Leather armor.", "Armor 2; never rusts.", "The safest suit against an {m:A}."),
        "ring mail": ("Ring mail; you start in it.", "Armor 3.", "Yours is +1: armor 4 on the status bar."),
        "studded leather armor": ("Studded leather armor.", "Armor 3.", "As good as ring mail."),
        "scale mail": ("Scale mail.", "Armor 4.", "Same 4 as your +1 ring mail; not worth a swap without a bonus."),
        "chain mail": ("Chain mail.", "Armor 5.", "5% less chance to be hit than armor 4."),
        "splint mail": ("Splint mail.", "Armor 6.", "10% less chance to be hit than your starting 4."),
        "banded mail": ("Banded mail.", "Armor 6.", "As good as splint mail."),
        "plate mail": ("Plate mail, the best armor.", "Armor 7.", "3 better than your starting 4 = 15% less chance to be hit."),
    },
    "food": {
        "food": ("A ration of food.", "One ration lasts 1100-1499 turns.", "You start with one. Eat it when \"Hungry\" shows."),
        "fruit": ("A piece of fruit (its name is an option, {fruit} by default).", "Same as a ration: 1100-1499 turns.", "It says whether it tasted good; the effect is the same."),
    },
    "misc": {
        "gold": ("Gold.", "Your score; picked up when you step on it and takes no room. Being killed costs a tenth of it.", "A pile on level 10 holds about 2-151 pieces; more deeper down."),
        "amulet": ("The Amulet of Yendor.", "On level 26; only with it can you go up, and bringing it to the surface wins.", "Once you have it, every level above is brand new on the way back."),
    },
}

TERRAIN = {
    "wall": ("A room wall.", "You can't walk through it; secret doors hide in walls.", "Walked all around and found no exit? Search along the walls."),
    "door": ("A room door.", "No need to open it, just walk through; you can't enter or leave it diagonally.", "To go from a doorway into a passage diagonally, step onto the door first, then turn."),
    "secret_door": ("A door hidden in a wall.", "Looks like plain wall; search next to it, 1 in 5 each time. None on level 1, more deeper down.",
                    "10 searches find it about 89% of the time."),
    "floor_lit": ("Floor of a lit room.", "You see the whole room as soon as you enter, monsters and items included.", "The torches on the walls are just decoration."),
    "floor_dark": ("Floor of a dark room.", "You see only the squares next to you; afterwards you remember only walls, doors and items. More dark rooms deeper down.",
                   "One zap of a wand of light lights it all up."),
    "passage": ("A passage between rooms.", "You see only the squares next to you; holding a direction follows the bends.", "There are no traps in passages."),
    "hidden_passage": ("A hidden square in a passage.", "Looks like rock; search next to it, 1 in 3 each time.",
                       "A passage that just stops halfway? Search at the end."),
    "maze": ("A maze.", "Deep levels sometimes have a whole block as a maze, with items lying in the passages.", "Mazes are full of forks; holding a direction stops at each fork the first time."),
    "stairs": ("The stairs down.", "Stand on them and go down; {k:stairs_view} shows the room with the stairs. With the Amulet you go up from here too.",
               "Once down, the level above is gone: think about what's left to take first."),
    "trap": ("A trap (kind not known yet).",
             "Only on room floors, invisible at first; once stepped on or found it stays marked and goes off again if stepped on. Standing next to it you can identify its kind (no turn used).",
             "Right-click a trap next to you and pick \"identify trap\" to learn its kind."),
    "trap_door": ("A trapdoor.", "You fall straight to the next level.", "If you want to get down fast, stepping on it is another way down."),
    "trap_bear": ("A bear trap.", "Holds you for the next 3 moves (anything else is fine).", "Caught with a monster coming? Stand and fight."),
    "trap_sleep": ("A sleeping gas trap.", "You sleep for 5 turns and can't do anything.", "Worst when a monster is nearby."),
    "trap_arrow": ("An arrow trap.", "May shoot you for 1-6; your armor doesn't matter, and the higher your level the likelier it hits. A missed arrow lands on the floor.",
                   "At level 1 it hits 55% of the time."),
    "trap_dart": ("A poison dart trap.", "May hit you for 1-4 and may cost 1 strength (not with a ring of sustain strength).", "At level 1 it hits 65% of the time."),
    "trap_telep": ("A teleport trap.", "Sends you to a random place on this level.", "After stepping on one, look where you are."),
    "trap_rust": ("A rust trap.", "Your armor gets 1 worse (leather doesn't rust).", "One step and your starting armor 4 becomes 3."),
    "trap_myst": ("A mysterious trap.", "Just a strange message, no real effect.", "Safe to walk over."),
}
