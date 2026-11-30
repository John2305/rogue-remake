"""Constants, flag bits and screen characters (docs/spec/00-conventions.md; source rogue.h).

Octal constants are written in 0o form exactly as in rogue.h. Player and monster flags share the same values as
in the original (including the reused values ISCANC/ISLEVIT, ISMEAN/ISHALU, SEEMONST/ISFLY), so the source can be
translated line by line.
"""

# ---- screen and map ----
NUMLINES = 24
NUMCOLS = 80
STATLINE = NUMLINES - 1
MAXLINES = 32          # places[] is allocated as 32 rows x 80 columns; the remake uses rows 0..23 only
MAXCOLS = 80

# ---- limits ----
MAXROOMS = 9
MAXTHINGS = 9
MAXOBJ = 9
MAXPACK = 23
MAXTRAPS = 10
AMULETLEVEL = 26
NUMTHINGS = 7
MAXPASS = 13
BORE_LEVEL = 50
MAXDAEMONS = 20
MAXSTR = 1024
MAXEXITS = 12          # r_exit[12] of struct room

# ---- time constants (the spread ones are computed with rng.spread() where they are used) ----
HEALTIME = 30
HUHDURATION = 20
SEEDURATION = 850
HUNGERTIME = 1300
MORETIME = 150
STOMACHSIZE = 2000
STARVETIME = 850
BOLT_LENGTH = 6
LAMPDIST = 3
# BEFORE = spread(1) = 1, AFTER = spread(2) = 2 (rnd(0) uses no random number); both a time and a daemon type code
BEFORE = 1
AFTER = 2
BEARTIME = 3           # spread(3)
SLEEPTIME = 5          # spread(5)
HOLDTIME = 2           # spread(2), unused
WANDERTIME_BASE = 70   # WANDERTIME = spread(70)

ESCAPE = "\x1b"
LEFT = 0
RIGHT = 1

# ---- saving throws ----
VS_POISON = 0
VS_PARALYZATION = 0
VS_DEATH = 0
VS_BREATH = 2
VS_MAGIC = 3

# ---- screen characters ----
PASSAGE = "#"
DOOR = "+"
FLOOR = "."
PLAYER = "@"
TRAP = "^"
STAIRS = "%"
GOLD = "*"
POTION = "!"
SCROLL = "?"
MAGIC = "$"
FOOD = ":"
WEAPON = ")"
ARMOR = "]"
AMULET = ","
RING = "="
STICK = "/"
CALLABLE = -1
R_OR_S = -2

# ---- room flags ----
ISDARK = 0o000001
ISGONE = 0o000002
ISMAZE = 0o000004

# ---- object flags ----
ISCURSED = 0o000001
ISKNOW = 0o000002
ISMISL = 0o000004
ISMANY = 0o000010
# ISFOUND has the same value as a creature flag
ISPROT = 0o000040

# ---- creature flags ----
CANHUH = 0o000001
CANSEE = 0o000002
ISBLIND = 0o000004
ISCANC = 0o000010
ISLEVIT = 0o000010
ISFOUND = 0o000020
ISGREED = 0o000040
ISHASTE = 0o000100
ISTARGET = 0o000200
ISHELD = 0o000400
ISHUH = 0o001000
ISINVIS = 0o002000
ISMEAN = 0o004000
ISHALU = 0o004000
ISREGEN = 0o010000
ISRUN = 0o020000
SEEMONST = 0o040000
ISFLY = 0o040000
ISSLOW = 0o100000

# ---- map cell flags ----
F_PASS = 0x80
F_SEEN = 0x40
F_DROPPED = 0x20
F_LOCKED = 0x20
F_REAL = 0x10
F_PNUM = 0x0F
F_TMASK = 0x07

# ---- traps ----
T_DOOR = 0
T_ARROW = 1
T_SLEEP = 2
T_BEAR = 3
T_TELEP = 4
T_DART = 5
T_RUST = 6
T_MYST = 7
NTRAPS = 8

# ---- potions ----
P_CONFUSE, P_LSD, P_POISON, P_STRENGTH, P_SEEINVIS, P_HEALING, P_MFIND, P_TFIND, \
    P_RAISE, P_XHEAL, P_HASTE, P_RESTORE, P_BLIND, P_LEVIT = range(14)
MAXPOTIONS = 14

# ---- scrolls ----
S_CONFUSE, S_MAP, S_HOLD, S_SLEEP, S_ARMOR, S_ID_POTION, S_ID_SCROLL, S_ID_WEAPON, \
    S_ID_ARMOR, S_ID_R_OR_S, S_SCARE, S_FDET, S_TELEP, S_ENCH, S_CREATE, S_REMOVE, \
    S_AGGR, S_PROTECT = range(18)
MAXSCROLLS = 18

# ---- weapons ----
MACE, SWORD, BOW, ARROW, DAGGER, TWOSWORD, DART, SHIRAKEN, SPEAR = range(9)
FLAME = 9              # dummy entry for dragon fire / bolts
MAXWEAPONS = 9
NO_WEAPON = -1

# ---- armor ----
LEATHER, RING_MAIL, STUDDED_LEATHER, SCALE_MAIL, CHAIN_MAIL, SPLINT_MAIL, \
    BANDED_MAIL, PLATE_MAIL = range(8)
MAXARMORS = 8

# ---- rings ----
R_PROTECT, R_ADDSTR, R_SUSTSTR, R_SEARCH, R_SEEINVIS, R_NOP, R_AGGR, R_ADDHIT, \
    R_ADDDAM, R_REGEN, R_DIGEST, R_TELEPORT, R_STEALTH, R_SUSTARM = range(14)
MAXRINGS = 14

# ---- wands / staffs ----
WS_LIGHT, WS_INVIS, WS_ELECT, WS_FIRE, WS_COLD, WS_POLYMORPH, WS_MISSILE, WS_HASTE_M, \
    WS_SLOW_M, WS_DRAIN, WS_NOP, WS_TELAWAY, WS_TELTO, WS_CANCEL = range(14)
MAXSTICKS = 14

# object type character -> index into things[] (the switch in new_thing)
THING_TYPES = (POTION, SCROLL, FOOD, WEAPON, ARMOR, RING, STICK)


def ismult(o_type: str) -> bool:
    """ISMULT(type): potions, scrolls and food stack."""
    return o_type in (POTION, SCROLL, FOOD)


def step_ok(ch: str) -> bool:
    """io.c step_ok(): false for ' ', '|', '-'; otherwise !isalpha(ch)."""
    if ch in (" ", "|", "-"):
        return False
    return not ("a" <= ch <= "z" or "A" <= ch <= "Z")


def isupper(ch: str) -> bool:
    """C's isupper() (ASCII capital letters only)."""
    return "A" <= ch <= "Z"
