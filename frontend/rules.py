"""Fixed rule information: rule values that are the same in every game and may therefore be shown.

Principle: fixed rules that are the same in every game may be shown; what is random per game (the bonuses of
unidentified items, a monster's remaining hit points, random durations, ...) is still not shown, and after
identification things are shown as the original shows them.

This is the frontend's own static table (the frontend does not call core's internal modules), with values copied
straight from the original source:
- weapon damage: `weapons.c init_dam[]` (wielded iw_dam, thrown iw_hrl, launcher iw_launch);
- monsters: `extern.c monsters[]` (level lvl, armor amr, attack dmg, flags); below level 26 `monsters.c new_monster()`
  uses `lev_add = level - AMULETLEVEL`: level + lev_add, armor - lev_add, and from level 30 (level > 29) hasted;
  the levels where they appear follow `monsters.c randmonster()` (d = level + rnd(10) - 6, out of range rnd(5) /
  rnd(5) + 21).
`tests/test_controls_rules_music.py` compares both tables entry by entry with core's tables (core/tables.py, also
copied from the source).

Dice are written "2d4" (the original source writes "2x4": two 4-sided dice).

Armor direction: monster armor shown to the player is always "10 - the source value" (`monster_stats()["arm"]`), the
same as the player's own armor on the status line (Arm = 10 - the player's `s_arm`): the bigger, the harder to hit.
The source value used for the rules is given as `arm_src`. To hit: rnd(20) + bonus >= 20 - attacker level -
defender's arm_src, so the chance = (attacker level + 10 - defender's shown armor + bonus) / 20.
"""

from __future__ import annotations

AMULETLEVEL = 26

# Weapon kind names (original English, as in item names) -> (wielded, thrown, launcher kind or None)
WEAPONS = {
    "mace": ("2x4", "1x3", None),
    "long sword": ("3x4", "1x2", None),
    "short bow": ("1x1", "1x1", None),
    "arrow": ("1x1", "2x3", "short bow"),
    "dagger": ("1x6", "1x4", None),
    "two handed sword": ("4x4", "1x2", None),
    "dart": ("1x1", "1x3", None),
    "shuriken": ("1x2", "2x4", None),
    "spear": ("2x3", "1x6", None),
}
WEAPON_ORDER = ("mace", "long sword", "two handed sword", "dagger", "spear", "short bow", "arrow",
                "dart", "shuriken")

# Monsters: letter -> (name, level, armor, attack, flags). Flags: mean, fly, greed (guards gold), invis (invisible)
# (ISREGEN has no effect in 5.4.4 and is not listed)
MONSTERS = {
    "A": ("aquator", 5, 2, "0x0/0x0", ("mean",)),
    "B": ("bat", 1, 3, "1x2", ("fly",)),
    "C": ("centaur", 4, 4, "1x2/1x5/1x5", ()),
    "D": ("dragon", 10, -1, "1x8/1x8/3x10", ("mean",)),
    "E": ("emu", 1, 7, "1x2", ("mean",)),
    "F": ("venus flytrap", 8, 3, "%%%x0", ("mean",)),
    "G": ("griffin", 13, 2, "4x3/3x5", ("mean", "fly")),
    "H": ("hobgoblin", 1, 5, "1x8", ("mean",)),
    "I": ("ice monster", 1, 9, "0x0", ()),
    "J": ("jabberwock", 15, 6, "2x12/2x4", ()),
    "K": ("kestrel", 1, 7, "1x4", ("mean", "fly")),
    "L": ("leprechaun", 3, 8, "1x1", ()),
    "M": ("medusa", 8, 2, "3x4/3x4/2x5", ("mean",)),
    "N": ("nymph", 3, 9, "0x0", ()),
    "O": ("orc", 1, 6, "1x8", ("greed",)),
    "P": ("phantom", 8, 3, "4x4", ("invis",)),
    "Q": ("quagga", 3, 3, "1x5/1x5", ("mean",)),
    "R": ("rattlesnake", 2, 3, "1x6", ("mean",)),
    "S": ("snake", 1, 5, "1x3", ("mean",)),
    "T": ("troll", 6, 4, "1x8/1x8/2x6", ("mean",)),
    "U": ("black unicorn", 7, -2, "1x9/1x9/2x9", ("mean",)),
    "V": ("vampire", 8, 1, "1x10", ("mean",)),
    "W": ("wraith", 5, 4, "1x6", ()),
    "X": ("xeroc", 7, 7, "4x4", ()),
    "Y": ("yeti", 4, 6, "1x6/1x6", ()),
    "Z": ("zombie", 2, 8, "1x8", ("mean",)),
}
# Base experience for defeating a monster (s_exp of extern.c monsters[]; a little more is added from its hit points,
# monsters.c exp_add(), and +10 per level below level 26). Used by the codex's monster page
MONSTER_EXP = {"A": 20, "B": 1, "C": 17, "D": 5000, "E": 2, "F": 80, "G": 2000, "H": 3, "I": 5, "J": 3000,
               "K": 1, "L": 10, "M": 200, "N": 37, "O": 5, "P": 120, "Q": 15, "R": 9, "S": 2, "T": 120,
               "U": 190, "V": 350, "W": 55, "X": 100, "Y": 50, "Z": 6}
# Armor values of armor (the direction shown to the player = 10 - extern.c a_class[]; without bonuses). Used by the codex
ARMOR_VALUE = {"leather armor": 2, "ring mail": 3, "studded leather armor": 3, "scale mail": 4,
               "chain mail": 5, "splint mail": 6, "banded mail": 6, "plate mail": 7}
LVL_MONS = "KEBSHIROZLCQANYFTWPXUMVGJD"          # monsters.c lvl_mons[]
WAND_MONS = "KEBSH0ROZ0CQA0Y0TWP0UMVGJ0"         # wand_mons[] (0 = never wanders in)

# Strength bonuses to hit / damage (fight.c str_plus[], add_dam[], indices 0..31)
STR_PLUS = (-7, -6, -5, -4, -3, -2, -1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 2, 2,
            2, 2, 2, 2, 3)
ADD_DAM = (-7, -6, -5, -4, -3, -2, -1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 2, 3, 3, 4, 5, 5, 5, 5, 5,
           5, 5, 5, 5, 6)

# Level thresholds (extern.c e_levels[], the final 0 ends the table): level L (1-20) goes up to L+1 at the L-th number;
# 8000000 experience is level 21, with no next level (misc.c check_level()). Used by the status line
E_LEVELS = (10, 20, 40, 80, 160, 320, 640, 1300, 2600, 5200, 13000, 26000, 50000, 100000, 200000,
            400000, 800000, 2000000, 4000000, 8000000)
MAX_LEVEL = len(E_LEVELS) + 1


def dice(s: str) -> str:
    """The original's "2x4/1x5" written as "2d4/1d5"."""
    return "/".join(part.replace("x", "d", 1) for part in s.split("/"))


def dice_max(s: str) -> int:
    n, _, m = s.partition("x")
    return int(n) * int(m)


def weapon_dice(kind: str):
    """A weapon kind's damage: (wielded, thrown, launcher) or None (unknown kind). Thrown: arrows use 2d3 only when a
    bow is wielded; thrown without a bow they use the wielded 1d1 as roll_em does (fight.c: o_hurldmg is used only
    for ISMISL with a matching launcher; weapons whose o_launch is NO_WEAPON also use o_hurldmg when thrown)."""
    return WEAPONS.get(kind)


def monster_stats(letter: str, depth: int) -> dict | None:
    """The fixed values of the monster kind shown by this letter on screen (by the current level: below level 26 they
    change by new_monster()'s formula). Hit points are random (level d8) and not given."""
    m = MONSTERS.get(letter)
    if m is None:
        return None
    name, lvl, arm, dmg, flags = m
    add = max(0, depth - AMULETLEVEL)
    return {"name": name, "lvl": lvl + add, "arm": 10 - (arm - add), "arm_src": arm - add, "dmg": dmg,
            "flags": flags, "haste": depth > 29, "add": add}


def shown_armor(src_arm: int) -> int:
    """Source armor value -> armor shown to the player (the same direction as the status line: bigger is harder to hit)."""
    return 10 - src_arm


def appear_levels(letter: str) -> tuple[int, int | None]:
    """The range of levels where randmonster() can create it (shallowest, deepest or None = all the way down)."""
    i = LVL_MONS.index(letter)
    lo = 1 if i <= 4 else i - 3
    hi = None if i >= 21 else i + 6
    return lo, hi
