# The first game the computer player won

`first-win.txt` is the first game the computer player won, on 26 December 2026: seed 2010328847, 19,783 inputs,
out of the dungeon with the Amulet of Yendor after 19,586 turns.

It is an ordinary game log of the pixel version. After the header (seed, starting options) there is one entry
per input: the keys, the turn, the level and the hit points, below it the reason why the player chose this step
and what the game said, in Chinese and English. Seed and keys alone are enough to play the game again.

- Watch it: `python -m ai replay`, or **Watch the AI** on the title screen.
- Play it again with the computer player itself: `python -m ai play --recipe first-win --seed 2010328847`.

The other two wins have no file here. The seed is enough: `python -m ai play --recipe second-win --seed 2100344265` and
`python -m ai play --seed 2027284696` play them again and write the same kind of log.

The keys of the first run were lost while the result was being saved, so this log comes from playing the game
again: the same program, the same seed. That this gives the same game was tested on 65 other games of that day
whose keys had been saved. All 545,847 inputs came out the same.
