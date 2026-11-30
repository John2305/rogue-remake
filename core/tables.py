"""Static data tables (copied from extern.c, init.c, weapons.c, fight.c, monsters.c, misc.c).

This module holds only **immutable original data**. The original rewrites a few of these tables during play
(init_probs makes the probabilities cumulative, init_stones adds the stone values to the ring values,
oi_know/oi_guess, the flytrap's damage string); core.state.GameState copies those into mutable tables of its own
at the start of a game.
"""

from __future__ import annotations

from typing import NamedTuple

from .const import (ARMOR, BOW, FOOD, ISFLY, ISGREED, ISINVIS, ISMANY, ISMEAN, ISMISL,
                    ISREGEN, NO_WEAPON, POTION, RING, SCROLL, STICK, WEAPON, AMULET,
                    STAIRS, GOLD)


# ---------------------------------------------------------------- monsters (extern.c monsters[])

class MonsterInfo(NamedTuple):
    name: str
    carry: int          # m_carry
    flags: int          # m_flags
    str: int            # s_str (XX = 10)
    exp: int
    lvl: int
    arm: int
    dmg: str


_XX = 10
MONSTERS: tuple[MonsterInfo, ...] = (
    MonsterInfo("aquator", 0, ISMEAN, _XX, 20, 5, 2, "0x0/0x0"),
    MonsterInfo("bat", 0, ISFLY, _XX, 1, 1, 3, "1x2"),
    MonsterInfo("centaur", 15, 0, _XX, 17, 4, 4, "1x2/1x5/1x5"),
    MonsterInfo("dragon", 100, ISMEAN, _XX, 5000, 10, -1, "1x8/1x8/3x10"),
    MonsterInfo("emu", 0, ISMEAN, _XX, 2, 1, 7, "1x2"),
    MonsterInfo("venus flytrap", 0, ISMEAN, _XX, 80, 8, 3, "%%%x0"),
    MonsterInfo("griffin", 20, ISMEAN | ISFLY | ISREGEN, _XX, 2000, 13, 2, "4x3/3x5"),
    MonsterInfo("hobgoblin", 0, ISMEAN, _XX, 3, 1, 5, "1x8"),
    MonsterInfo("ice monster", 0, 0, _XX, 5, 1, 9, "0x0"),
    MonsterInfo("jabberwock", 70, 0, _XX, 3000, 15, 6, "2x12/2x4"),
    MonsterInfo("kestrel", 0, ISMEAN | ISFLY, _XX, 1, 1, 7, "1x4"),
    MonsterInfo("leprechaun", 0, 0, _XX, 10, 3, 8, "1x1"),
    MonsterInfo("medusa", 40, ISMEAN, _XX, 200, 8, 2, "3x4/3x4/2x5"),
    MonsterInfo("nymph", 100, 0, _XX, 37, 3, 9, "0x0"),
    MonsterInfo("orc", 15, ISGREED, _XX, 5, 1, 6, "1x8"),
    MonsterInfo("phantom", 0, ISINVIS, _XX, 120, 8, 3, "4x4"),
    MonsterInfo("quagga", 0, ISMEAN, _XX, 15, 3, 3, "1x5/1x5"),
    MonsterInfo("rattlesnake", 0, ISMEAN, _XX, 9, 2, 3, "1x6"),
    MonsterInfo("snake", 0, ISMEAN, _XX, 2, 1, 5, "1x3"),
    MonsterInfo("troll", 50, ISREGEN | ISMEAN, _XX, 120, 6, 4, "1x8/1x8/2x6"),
    MonsterInfo("black unicorn", 0, ISMEAN, _XX, 190, 7, -2, "1x9/1x9/2x9"),
    MonsterInfo("vampire", 20, ISREGEN | ISMEAN, _XX, 350, 8, 1, "1x10"),
    MonsterInfo("wraith", 0, 0, _XX, 55, 5, 4, "1x6"),
    MonsterInfo("xeroc", 30, 0, _XX, 100, 7, 7, "4x4"),
    MonsterInfo("yeti", 30, 0, _XX, 50, 4, 6, "1x6/1x6"),
    MonsterInfo("zombie", 0, ISMEAN, _XX, 6, 2, 8, "1x8"),
)

# monsters.c
LVL_MONS = "KEBSHIROZLCQANYFTWPXUMVGJD"
WAND_MONS = ("K", "E", "B", "S", "H", "", "R", "O", "Z", "", "C", "Q", "A",
             "", "Y", "", "T", "W", "P", "", "U", "M", "V", "G", "J", "")   # "" = 0


# ---------------------------------------------------------------- object probabilities (extern.c)

class ObjInfo(NamedTuple):
    name: str | None
    prob: int
    worth: int


THINGS_PROB = (26, 36, 16, 7, 7, 4, 4)       # potion scroll food weapon armor ring stick

ARM_INFO = (
    ObjInfo("leather armor", 20, 20),
    ObjInfo("ring mail", 15, 25),
    ObjInfo("studded leather armor", 15, 20),
    ObjInfo("scale mail", 13, 30),
    ObjInfo("chain mail", 12, 75),
    ObjInfo("splint mail", 10, 80),
    ObjInfo("banded mail", 10, 90),
    ObjInfo("plate mail", 5, 150),
)

POT_INFO = (
    ObjInfo("confusion", 7, 5),
    ObjInfo("hallucination", 8, 5),
    ObjInfo("poison", 8, 5),
    ObjInfo("gain strength", 13, 150),
    ObjInfo("see invisible", 3, 100),
    ObjInfo("healing", 13, 130),
    ObjInfo("monster detection", 6, 130),
    ObjInfo("magic detection", 6, 105),
    ObjInfo("raise level", 2, 250),
    ObjInfo("extra healing", 5, 200),
    ObjInfo("haste self", 5, 190),
    ObjInfo("restore strength", 13, 130),
    ObjInfo("blindness", 5, 5),
    ObjInfo("levitation", 6, 75),
)

RING_INFO = (
    ObjInfo("protection", 9, 400),
    ObjInfo("add strength", 9, 400),
    ObjInfo("sustain strength", 5, 280),
    ObjInfo("searching", 10, 420),
    ObjInfo("see invisible", 10, 310),
    ObjInfo("adornment", 1, 10),
    ObjInfo("aggravate monster", 10, 10),
    ObjInfo("dexterity", 8, 440),
    ObjInfo("increase damage", 8, 400),
    ObjInfo("regeneration", 4, 460),
    ObjInfo("slow digestion", 9, 240),
    ObjInfo("teleportation", 5, 30),
    ObjInfo("stealth", 7, 470),
    ObjInfo("maintain armor", 5, 380),
)

SCR_INFO = (
    ObjInfo("monster confusion", 7, 140),
    ObjInfo("magic mapping", 4, 150),
    ObjInfo("hold monster", 2, 180),
    ObjInfo("sleep", 3, 5),
    ObjInfo("enchant armor", 7, 160),
    ObjInfo("identify potion", 10, 80),
    ObjInfo("identify scroll", 10, 80),
    ObjInfo("identify weapon", 6, 80),
    ObjInfo("identify armor", 7, 100),
    ObjInfo("identify ring, wand or staff", 10, 115),
    ObjInfo("scare monster", 3, 200),
    ObjInfo("food detection", 2, 60),
    ObjInfo("teleportation", 5, 165),
    ObjInfo("enchant weapon", 8, 150),
    ObjInfo("create monster", 4, 75),
    ObjInfo("remove curse", 7, 105),
    ObjInfo("aggravate monsters", 3, 20),
    ObjInfo("protect armor", 2, 250),
)

WEAP_INFO = (                     # MAXWEAPONS + 1 entries; the last is the dummy dragon-fire entry
    ObjInfo("mace", 11, 8),
    ObjInfo("long sword", 11, 15),
    ObjInfo("short bow", 12, 15),
    ObjInfo("arrow", 12, 1),
    ObjInfo("dagger", 8, 3),
    ObjInfo("two handed sword", 10, 75),
    ObjInfo("dart", 12, 2),
    ObjInfo("shuriken", 12, 5),
    ObjInfo("spear", 12, 5),
    ObjInfo(None, 0, 0),
)

WS_INFO = (
    ObjInfo("light", 12, 250),
    ObjInfo("invisibility", 6, 5),
    ObjInfo("lightning", 3, 330),
    ObjInfo("fire", 3, 330),
    ObjInfo("cold", 3, 330),
    ObjInfo("polymorph", 15, 310),
    ObjInfo("magic missile", 10, 170),
    ObjInfo("haste monster", 10, 5),
    ObjInfo("slow monster", 11, 350),
    ObjInfo("drain life", 9, 300),
    ObjInfo("nothing", 1, 5),
    ObjInfo("teleport away", 6, 340),
    ObjInfo("teleport to", 6, 50),
    ObjInfo("cancellation", 5, 280),
)


# ---------------------------------------------------------------- initial weapon data (weapons.c init_dam[])

class InitWeap(NamedTuple):
    dam: str
    hrl: str
    launch: int
    flags: int


INIT_DAM = (
    InitWeap("2x4", "1x3", NO_WEAPON, 0),                  # Mace
    InitWeap("3x4", "1x2", NO_WEAPON, 0),                  # Long sword
    InitWeap("1x1", "1x1", NO_WEAPON, 0),                  # Bow
    InitWeap("1x1", "2x3", BOW, ISMANY | ISMISL),          # Arrow
    InitWeap("1x6", "1x4", NO_WEAPON, ISMISL | ISMISL),    # Dagger (Q-52: as in the original)
    InitWeap("4x4", "1x2", NO_WEAPON, 0),                  # 2h sword
    InitWeap("1x1", "1x3", NO_WEAPON, ISMANY | ISMISL),    # Dart
    InitWeap("1x2", "2x4", NO_WEAPON, ISMANY | ISMISL),    # Shuriken
    InitWeap("2x3", "1x6", NO_WEAPON, ISMISL),             # Spear
)

# ---------------------------------------------------------------- armor classes (extern.c a_class[])
A_CLASS = (8, 7, 7, 6, 5, 4, 4, 3)

# ---------------------------------------------------------------- experience levels (extern.c e_levels[])
E_LEVELS = (10, 20, 40, 80, 160, 320, 640, 1300, 2600, 5200, 13000, 26000, 50000,
            100000, 200000, 400000, 800000, 2000000, 4000000, 8000000, 0)

# ---------------------------------------------------------------- strength modifiers (fight.c)
STR_PLUS = (-7, -6, -5, -4, -3, -2, -1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1,
            1, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 3)
ADD_DAM = (-7, -6, -5, -4, -3, -2, -1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 2, 3,
           3, 4, 5, 5, 5, 5, 5, 5, 5, 5, 5, 6)

# ---------------------------------------------------------------- initial stats (extern.c INIT_STATS)
# { s_str, s_exp, s_lvl, s_arm, s_hpt, s_dmg, s_maxhp }
INIT_STATS = (16, 0, 1, 10, 12, "1x4", 12)

# ---------------------------------------------------------------- trap names (extern.c tr_name[])
TR_NAME = ("a trapdoor", "an arrow trap", "a sleeping gas trap", "a beartrap",
           "a teleport trap", "a poison dart trap", "a rust trap", "a mysterious trap")

# ---------------------------------------------------------------- the list for rnd_thing() (misc.c)
THING_LIST = (POTION, SCROLL, RING, STICK, FOOD, WEAPON, ARMOR, STAIRS, GOLD, AMULET)

# ---------------------------------------------------------------- help (extern.c helpstr[]): (key, text, listed in the full table)
def _c(ch: str) -> str:
    return chr(ord(ch) & 0o37)


HELPSTR = (
    ("?", "\tprints help", True), ("/", "\tidentify object", True),
    ("h", "\tleft", True), ("j", "\tdown", True), ("k", "\tup", True), ("l", "\tright", True),
    ("y", "\tup & left", True), ("u", "\tup & right", True), ("b", "\tdown & left", True),
    ("n", "\tdown & right", True),
    ("H", "\trun left", False), ("J", "\trun down", False), ("K", "\trun up", False),
    ("L", "\trun right", False), ("Y", "\trun up & left", False),
    ("U", "\trun up & right", False), ("B", "\trun down & left", False),
    ("N", "\trun down & right", False),
    (_c("H"), "\trun left until adjacent", False), (_c("J"), "\trun down until adjacent", False),
    (_c("K"), "\trun up until adjacent", False), (_c("L"), "\trun right until adjacent", False),
    (_c("Y"), "\trun up & left until adjacent", False),
    (_c("U"), "\trun up & right until adjacent", False),
    (_c("B"), "\trun down & left until adjacent", False),
    (_c("N"), "\trun down & right until adjacent", False),
    ("\0", "\t<SHIFT><dir>: run that way", True), ("\0", "\t<CTRL><dir>: run till adjacent", True),
    ("f", "<dir>\tfight till death or near death", True), ("t", "<dir>\tthrow something", True),
    ("m", "<dir>\tmove onto without picking up", True), ("z", "<dir>\tzap a wand in a direction", True),
    ("^", "<dir>\tidentify trap type", True), ("s", "\tsearch for trap/secret door", True),
    (">", "\tgo down a staircase", True), ("<", "\tgo up a staircase", True),
    (".", "\trest for a turn", True), (",", "\tpick something up", True),
    ("i", "\tinventory", True), ("I", "\tinventory single item", True),
    ("q", "\tquaff potion", True), ("r", "\tread scroll", True), ("e", "\teat food", True),
    ("w", "\twield a weapon", True), ("W", "\twear armor", True), ("T", "\ttake armor off", True),
    ("P", "\tput on ring", True), ("R", "\tremove ring", True), ("d", "\tdrop object", True),
    ("c", "\tcall object", True), ("a", "\trepeat last command", True),
    (")", "\tprint current weapon", True), ("]", "\tprint current armor", True),
    ("=", "\tprint current rings", True), ("@", "\tprint current stats", True),
    ("D", "\trecall what's been discovered", True), ("o", "\texamine/set options", True),
    (_c("R"), "\tredraw screen", True), (_c("P"), "\trepeat last message", True),
    ("\x1b", "\tcancel command", True), ("S", "\tsave game", True), ("Q", "\tquit", True),
    ("!", "\tshell escape", True), ("F", "<dir>\tfight till either of you dies", True),
    ("v", "\tprint version number", True),
)

# ---------------------------------------------------------------- material for appearance names (init.c)
RAINBOW = (
    "amber", "aquamarine", "black", "blue", "brown", "clear", "crimson", "cyan",
    "ecru", "gold", "green", "grey", "magenta", "orange", "pink", "plaid",
    "purple", "red", "silver", "tan", "tangerine", "topaz", "turquoise",
    "vermilion", "violet", "white", "yellow",
)

SYLLS = (
    "a", "ab", "ag", "aks", "ala", "an", "app", "arg", "arze", "ash",
    "bek", "bie", "bit", "bjor", "blu", "bot", "bu", "byt", "comp",
    "con", "cos", "cre", "dalf", "dan", "den", "do", "e", "eep", "el",
    "eng", "er", "ere", "erk", "esh", "evs", "fa", "fid", "fri", "fu",
    "gan", "gar", "glen", "gop", "gre", "ha", "hyd", "i", "ing", "ip",
    "ish", "it", "ite", "iv", "jo", "kho", "kli", "klis", "la", "lech",
    "mar", "me", "mi", "mic", "mik", "mon", "mung", "mur", "nej",
    "nelg", "nep", "ner", "nes", "nes", "nih", "nin", "o", "od", "ood",
    "org", "orn", "ox", "oxy", "pay", "ple", "plu", "po", "pot",
    "prok", "re", "rea", "rhov", "ri", "ro", "rog", "rok", "rol", "sa",
    "san", "sat", "sef", "seh", "shu", "ski", "sna", "sne", "snik",
    "sno", "so", "sol", "sri", "sta", "sun", "ta", "tab", "tem",
    "ther", "ti", "tox", "trol", "tue", "turs", "u", "ulk", "um", "un",
    "uni", "ur", "val", "viv", "vly", "vom", "wah", "wed", "werg",
    "wex", "whon", "wun", "xo", "y", "yot", "yu", "zant", "zeb", "zim",
    "zok", "zon", "zum",
)

STONES = (
    ("agate", 25), ("alexandrite", 40), ("amethyst", 50), ("carnelian", 40),
    ("diamond", 300), ("emerald", 300), ("germanium", 225), ("granite", 5),
    ("garnet", 50), ("jade", 150), ("kryptonite", 300), ("lapis lazuli", 50),
    ("moonstone", 50), ("obsidian", 15), ("onyx", 60), ("opal", 200),
    ("pearl", 220), ("peridot", 63), ("ruby", 350), ("sapphire", 285),
    ("stibotantalite", 200), ("tiger eye", 50), ("topaz", 60), ("turquoise", 70),
    ("taaffeite", 300), ("zircon", 80),
)

WOOD = (
    "avocado wood", "balsa", "bamboo", "banyan", "birch", "cedar", "cherry",
    "cinnibar", "cypress", "dogwood", "driftwood", "ebony", "elm", "eucalyptus",
    "fall", "hemlock", "holly", "ironwood", "kukui wood", "mahogany", "manzanita",
    "maple", "oaken", "persimmon wood", "pecan", "pine", "poplar", "redwood",
    "rosewood", "spruce", "teak", "walnut", "zebrawood",
)

METAL = (
    "aluminum", "beryllium", "bone", "brass", "bronze", "copper", "electrum",
    "gold", "iron", "lead", "magnesium", "mercury", "nickel", "pewter",
    "platinum", "steel", "silver", "silicon", "tin", "titanium", "tungsten", "zinc",
)


def _selfcheck() -> None:
    assert len(MONSTERS) == 26 and len(LVL_MONS) == 26 and len(WAND_MONS) == 26
    for tbl, n in ((POT_INFO, 14), (SCR_INFO, 18), (RING_INFO, 14), (WS_INFO, 14),
                   (ARM_INFO, 8)):
        assert len(tbl) == n and sum(i.prob for i in tbl) == 100
    assert len(WEAP_INFO) == 10 and sum(i.prob for i in WEAP_INFO[:9]) == 100
    assert sum(THINGS_PROB) == 100
    assert len(SYLLS) == 147 and len(RAINBOW) == 27 and len(STONES) == 26
    assert len(WOOD) == 33 and len(METAL) == 22
    assert len(STR_PLUS) == 32 and len(ADD_DAM) == 32 and len(E_LEVELS) == 21


_selfcheck()
