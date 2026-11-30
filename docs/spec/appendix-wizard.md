# Appendix: wizard mode (`MASTER`)

> Sources: the `#ifdef MASTER` parts of the source files (`main.c`, `command.c`, `wizard.c`, `passages.c`, `things.c`, `init.c`, `list.c`, etc.).
> The regular game (the configure default, `MASTER` undefined) contains **none** of the features below; the body of the spec describes the behaviour without `MASTER`. This appendix is only a brief list, and the remake does not implement it. If any of it is ever implemented for debugging, it belongs in a debugging interface outside the core, not in the game commands.

## Entering wizard mode

- Start the game with an empty string as the first argument and enter the correct password (`PASSWD`, compared with `crypt`); or press `+` during the game and enter the password. Press `+` again to leave wizard mode.
- In wizard mode the environment variable `SEED` selects the seed (`dnum = atoi(getenv("SEED"))`), and the welcome message shows the dungeon number.
- Once wizard mode has been entered, `noscore = TRUE` and the game does not go on the score file.
- On entering, the player gains monster detection (`SEEMONST`).

## Wizard commands (`command.c`)

| Key | Function |
|---|---|
| `\|` | Show the player's coordinates |
| `C` | Create any object (`create_obj()`: choose class and kind; weapons / armor / rings with a bonus can be blessed or cursed) |
| `$` | Show `inpack` |
| `Ctrl-G` | List the objects on the floor of the level |
| `Ctrl-W` | Identify any one object (`whatis(FALSE, 0)`) |
| `Ctrl-D` | Go down a level |
| `Ctrl-A` | Go up a level |
| `Ctrl-F` | Show the whole level map (hidden things in reverse video) |
| `Ctrl-T` | Teleport |
| `Ctrl-E` | Show `food_left` |
| `Ctrl-C` | Draw all passages and doors (including hidden ones) on the screen (`add_pass()`) |
| `Ctrl-X` | Toggle monster detection |
| `Ctrl-~` | Charge a wand to 10000 |
| `Ctrl-I` | Gain 9 levels, plus a +1,+1 two-handed sword (wielded) and plate mail with armor class -5 (worn) |
| `*` | List the kinds of a class of objects with their probabilities (`pr_list()`) |

## Other behaviour that exists only with `MASTER`

- Debugging messages in various places (`debug(...)`): wandering monster creation notices, errors when a monster / object cannot be found, details of `pick_one` failures, etc.
- `init_probs()` checks that every probability table sums to 100 (`badcheck()`).
- `roomin()` calls `abort()` when no room is found; `wake_monster()` only reports an error, without exiting, when the monster is not found.
- The score file shows real user names, and the list can be edited (by entering `names` / `edit` at the end).
- `new_item()` counts the allocated objects.

## Other related compile-time switches (all outside the remake's scope)

`ALLSCORES` (whether the list is "top scores" or "one entry per player", on by default), `SCOREFILE`, `LOCKFILE`, `NUMSCORES`, `CHECKTIME` / `MAXLOAD` / `MAXUSERS` (system load limits), `DUMP`, `DEBUG`.
