"""Animation frame-sequence format and lookup tables. Does not depend on pygame.

An action is a Seq: a list of frames (Frame), each with how many milliseconds it is held, which image is drawn, how
many pixels it lunges toward the target and how many it is lifted; plus the hit frames (where the target flashes
white and shakes), the release frame (where a projectile / bolt / fire starts flying), whether it loops, whether it
is a rare big scene allowed past the 0.6 s limit (long), and whether it is mirrored when the target is to the left
(mirror).

**Pixel units: 32 pixels per cell.** Strips, anchors and Frame.fwd / up all count 32 pixels per cell (with the camera
at 2x the map is drawn at 32 per cell and blitted 1:1).

Lookup: seq(unit, action, variant). Unit = the hero's look ("a1", "c3"; weapons without 32-pixel images use the
placeholder unit "hero") or a monster letter "A".."Z", plus two special units: "missile" (projectiles, variant = the
item kind) and "bolt" (bolts / fire, variant = the bolt name; not drawn yet).
Variant: for the hero the kind of weapon in hand (original English, WEAPON_KINDS), or when throwing the kind of item
thrown; for monster attacks the tier ("miss" / "light" / "heavy", frontend/tiers.py); for a xeroc the character shown
on screen before it gave itself away ("reveal").
When not found it falls back to (unit, action, None) -> ("*", action, variant) -> ("*", action, None); none of
them = the action is not played.

Images in a frame (Frame.img):
- None: the unit's usual image (the standing one: STAND / frame 0 of the walk strip).
- "was": the tile of the character shown in this cell before it changed (the "item" a xeroc was posing as).
- "item": the projectile itself (the small pack image of the thrown item).
- "<strip>:<frame>": frame number <frame> (from 0) of frontend/assets/anim32/<strip>.png, frames side by side; size
  and anchor from SHEETS (it may be larger than a cell: the anchor goes to the middle of the cell's bottom edge;
  anchor y may be smaller than the strip's height, and the rows below the floor are drawn into the cell below).
A missing file, an unregistered strip or an index out of range always falls back to the usual image without an
error.

**Adding a 32-pixel monster**: put the strips into frontend/assets/anim32/ and the registration into a module under
frontend/anim32/ (format in frontend/anim32/__init__.py); no rendering code changes.

Time: milliseconds at "normal" speed; "fast" is half that, divided again by the playback speed when watching
(frontend/anim.py build()). All animation of one action lasts at most CAP_MS and is compressed as a whole beyond
that; with a long action the limit becomes that action's length + LONG_EXTRA_MS.
"""

from __future__ import annotations

from dataclasses import dataclass

# ---------------------------------------------------------------- timing (normal speed, milliseconds)
CAP_MS = 600                # the longest all animation of one action may take (compressed beyond; long actions extra)
LONG_EXTRA_MS = 100         # with a long action: limit = the longest long action + this
MOVE_MS = 80                # moving one cell (hero, monsters)
MOVE2_MS = 110              # moving two cells in one turn (flying / hasted monsters)
PAN_MS = 150                # the hero jumped several cells at once (original running, teleporting): the camera pans over
FLY_CELL_MS = 30            # projectiles, per cell
BOLT_CELL_MS = 20           # bolts / fire, per cell (not drawn yet)
SHAKE_MS = (100, 130, 160)  # screen shake duration when the hero is hit (three tiers by hit points lost)
SHAKE_PX = (1, 2, 3)        # shake amplitude (canvas pixels)
PAN_MAX_CELLS = 20          # beyond this distance (teleporting far away) the camera jumps instead of panning

FLY_LETTERS = frozenset("BKG")   # fliers by the rules (ISFLY in extern.c monsters[]: bat, kestrel, griffin)

# Kinds of weapon the hero can hold (original English names, as in item names; frontend/rules.py WEAPONS)
WEAPON_KINDS = ("mace", "long sword", "dagger", "spear", "two handed sword", "short bow", "dart", "shuriken")
THROW_KINDS = ("dart", "dagger", "shuriken", "spear", "arrow")


@dataclass(frozen=True)
class Frame:
    ms: int                     # how long this frame is held (milliseconds, normal speed)
    img: str | None = None      # which image (see the module notes); None = the usual image
    fwd: int = 0                # pixels lunged toward the target (32 per cell; about 0.7 each way diagonally)
    up: int = 0                 # pixels lifted (32 per cell)


@dataclass(frozen=True)
class Seq:
    frames: tuple               # Frame……
    hits: tuple = ()            # indices of hit frames (from 0): the target flashes and shakes as each starts; there may be several (the dragon hits three times a turn)
    launch: int | None = None   # release frame: projectiles / bolts / fire fly off as this frame starts
    loop: bool = False          # loops (breathing while standing, steps while walking)
    long: bool = False          # rare big scenes (breathing fire, a xeroc transforming): may exceed CAP_MS
    mirror: bool = False        # flipped when the target is to the left (the images face right only)

    @property
    def total_ms(self) -> int:
        return sum(f.ms for f in self.frames)

    def start_ms(self, i: int) -> int:
        """When frame i starts (milliseconds from the start of the action)."""
        return sum(f.ms for f in self.frames[:max(0, i)])

    def hit_ms(self) -> tuple:
        """When each hit frame starts; without marked hit frames, the middle frame."""
        if self.hits:
            return tuple(self.start_ms(i) for i in self.hits)
        return (self.start_ms(len(self.frames) // 2),)

    def launch_ms(self) -> int:
        if self.launch is not None:
            return self.start_ms(self.launch)
        return self.hit_ms()[0]

    def frame_at(self, ms: float) -> Frame | None:
        """The frame ms milliseconds after the action starts (looping ones wrap around; None past the end)."""
        tot = self.total_ms
        if tot <= 0 or ms < 0:
            return self.frames[0] if self.frames and ms < 0 else None
        if self.loop:
            ms = ms % tot
        elif ms >= tot:
            return None
        acc = 0
        for f in self.frames:
            acc += f.ms
            if ms < acc:
                return f
        return self.frames[-1]


def frames(*spec) -> tuple:
    """Shorthand: frames((ms, fwd), (ms, fwd, img), ...) -> (Frame, ...)."""
    out = []
    for s in spec:
        ms = s[0]
        fwd = s[1] if len(s) > 1 else 0
        img = s[2] if len(s) > 2 else None
        up = s[3] if len(s) > 3 else 0
        out.append(Frame(ms, img, fwd, up))
    return tuple(out)


# ---------------------------------------------------------------- placeholder actions (units without 32-pixel images: usual image + movement)
# Pixels are 32 per cell
# Attack: lunge toward the target and back (60 ms out + 80 ms back, a quarter cell)
LUNGE = Seq(frames((30, 4), (30, 8), (40, 6), (40, 2)), hits=(1,))
# Throwing / shooting: a push forward, the projectile leaves at frame 1; the hit is decided when the projectile arrives
TOSS = Seq(frames((40, 2), (40, 6), (40, 2)), launch=1)
# Hit: a white flash (70 ms), knocked back 4 pixels, a slight shake (drawn in render.py / world32.py)
HURT = Seq(frames((70, -4)))
# A xeroc giving itself away: first the "item" it was posing as lifts a little, then it becomes the monster
REVEAL = Seq(frames((120, 0, "was"), (120, 0, "was", 4), (160, 0, None, 2)), hits=(2,))
# Projectile: one image flying in a straight line (FLY_CELL_MS per cell)
MISSILE = Seq(frames((FLY_CELL_MS, 0, "item")), loop=True)
# Placeholder walk: only sliding, no step frames (units with 32-pixel images register a 4-frame loop)
WALK = Seq(frames((MOVE_MS, 0)), loop=True)
# Defeated: the fade-out + particles (frontend/anim.py DeathFx, about 0.5 s); only the duration is given here
DEATH_MS = 500

SEQS: dict = {
    ("*", "attack", None): LUNGE,
    ("*", "hurt", None): HURT,
    ("*", "walk", None): WALK,
    ("*", "throw", None): TOSS,
    ("*", "shoot", None): TOSS,
    ("*", "zap", None): TOSS,
    ("hero", "attack", None): LUNGE,
    ("hero", "throw", None): TOSS,
    ("hero", "shoot", None): TOSS,          # shooting an arrow with a bow (the original's t throws the arrow, the bow is the launcher)
    ("hero", "zap", None): TOSS,            # wand (the bolt itself is not drawn)
    ("X", "reveal", None): REVEAL,
    ("D", "fire", None): Seq(LUNGE.frames, hits=(1,), launch=1),   # placeholder for the dragon's fire (replaced once the 32-pixel strips are registered)
}
for _w in WEAPON_KINDS:                     # placeholder unit "hero": registered per weapon
    SEQS[("hero", "attack", _w)] = LUNGE
for _w in THROW_KINDS:
    SEQS[("hero", "throw", _w)] = TOSS
    SEQS[("missile", _w)] = MISSILE
SEQS[("hero", "shoot", "short bow")] = TOSS
SEQS[("missile", None)] = MISSILE
for _c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
    SEQS[(_c, "attack", None)] = LUNGE

# Standing images: (unit, pose or weapon) -> Seq (may be a looping idle). Monster poses: the dragon "has not moved since
# it was seen" = "coiled", after moving = "walk"; other monsters register (letter, None). Heroes = (look, weapon kind).
# Without a registration, frame 0 of the walk strip is used
STAND: dict = {}
# Strips: name -> (frame width, height, anchor x, anchor y) (pixels, 32 per cell; the anchor goes to the middle of the cell's bottom edge)
SHEETS: dict = {}
# What goes under units with 32-pixel images: unit -> {"shadow": shadow size s/m/l/xl/fly/flyl, "big": big creature
# (four yellow corners on its cell), "team": "hero" / "mon" (colour of the ring at its feet)}. Units not registered are
# estimated from the image width (frontend/world32.py)
UNITS: dict = {}
# Strips where the target's reaction is not a white flash: strip -> the target's state per frame ("" nothing, "touch"
# touched, "ice" / "ice2" icy blue / half blue, "rust" / "rust2" / "rust3" the armor-rust effect). Only contact attacks
# have them; others use Seq.hits
STATES: dict = {}
# Strip -> where the centre of "the item being taken" is drawn in each frame (relative to the attacker's anchor; None =
# not drawn in that frame). Used by the nymph
CARRY: dict = {}
# State in STATES -> effect drawn over the hero being attacked (action name, frame): that frame of the strip of
# seq(the hero's look, action name)
TARGET_FX: dict = {}
PLACEHOLDER_HERO = "hero"                   # placeholder unit when the hero has no 32-pixel image (it has no usual image;
                                            # whether both looks are complete is checked by frontend/artcheck.py)
HERO_LOOKS = ("a1", "c3")                   # the hero's looks (General settings page, "Hero look"): only those with images
# Looks without images yet, shown greyed out as "not available" in the settings: d1 red-scarf swordsman, d2 traveller
# in a bamboo hat
HERO_LOOKS_LOCKED = ("d1", "d2")
TIERS = ("miss", "light", "heavy")          # monster attack tiers (frontend/tiers.py)
_DERIVED: dict = {}


def seq(unit: str, action: str, variant=None) -> Seq | None:
    """Look up an action's frame sequence (fallbacks in the module notes); none = not played. missile / bolt use
    two-part keys (unit, variant)."""
    if unit in ("missile", "bolt"):
        return SEQS.get((unit, action)) or SEQS.get((unit, None))
    for k in ((unit, action, variant), (unit, action, None), ("*", action, variant), ("*", action, None)):
        s = SEQS.get(k)
        if s is not None:
            return s
    return None


def has_art(unit: str, variant=None) -> bool:
    """Whether this unit (for the hero: this look holding this weapon) has 32-pixel images (a standing image or a walk strip)."""
    return (unit, variant) in STAND or (unit, "walk", variant) in SEQS


def hero_unit(look, weapon) -> str:
    """Which unit the hero is looked up under: the look's name if the look has 32-pixel images, otherwise the
    placeholder unit "hero".
    When what is in hand has no image of its own (not a weapon, or a kind added later), the look's empty-handed
    image is used: a weapon other than the one in hand is never shown (stand() / seq() both fall back to the set
    without a variant = empty-handed)."""
    if look in HERO_LOOKS and (has_art(look, weapon) or has_art(look, None)):
        return look
    return PLACEHOLDER_HERO


def _walk0(unit: str, variant):
    w = SEQS.get((unit, "walk", variant))
    if w is None or not w.frames or sheet_ref(w.frames[0].img) is None:
        return None
    key = (unit, variant)
    s = _DERIVED.get(key)
    if s is None or s.frames[0].img != w.frames[0].img:
        s = _DERIVED[key] = Seq((Frame(1000, w.frames[0].img),), loop=True, mirror=w.mirror)
    return s


def stand(unit: str, pose=None) -> Seq | None:
    """The standing image. Hero (pose = weapon kind): STAND[(look, weapon)] -> frame 0 of this weapon's walk strip ->
    empty-handed. Monster (pose = "coiled" not moved yet / "walk" has moved): STAND[(letter, pose)] -> frame 0 of
    the walk strip if it has moved -> STAND[(letter, None)] (a drawn idle) -> frame 0 of the walk strip. None of
    them = None (a placeholder tile is drawn)."""
    if unit in HERO_LOOKS:
        return STAND.get((unit, pose)) or _walk0(unit, pose) or _walk0(unit, None)
    s = STAND.get((unit, pose)) if pose is not None else None
    if s is None and pose == "walk" and (unit, "coiled") in STAND:
        s = _walk0(unit, None)              # a monster with a "coiled" pose after it has moved: standing = frame 0 of walking
    return s or STAND.get((unit, None)) or _walk0(unit, None)


def sheet_ref(img):
    """'<strip>:<index>' -> (strip, index); other forms (None, was, item) -> None."""
    if not isinstance(img, str) or img in ("was", "item") or ":" not in img:
        return None
    name, _, idx = img.rpartition(":")
    if not idx.isdigit():
        return None
    return name, int(idx)


# ---------------------------------------------------------------- registration of 32-pixel strips (frontend/anim32/)
UNIT_ALIAS = {"hero": "a1"}                 # hero in strip names / registrations = the hero look a1
VARIANT_ALIAS = {"sword2h": "two handed sword", "sword": "long sword", "bow": "short bow", "mace": "mace",
                 "dagger": "dagger", "spear": "spear", "dart": "dart", "shuriken": "shuriken"}
ACTION_ALIAS = {"melee": "attack"}
STAND_ACTIONS = ("idle", "stand", "coiled")


def key_of(name: str):
    """Strip name -> (unit, action, variant): <unit>_<action>[_<variant>], e.g. hero_walk_mace, T_attack_heavy,
    D_coiled. None when not recognised (that strip must be given in KEYS32)."""
    parts = name.split("_")
    if len(parts) < 2:
        return None
    unit, action = parts[0], parts[1]
    if not (unit in UNIT_ALIAS or unit in HERO_LOOKS or (len(unit) == 1 and "A" <= unit <= "Z")):
        return None
    return unit, action, ("_".join(parts[2:]) or None)


def register(sheets32: dict, seqs32: dict, keys32: dict | None = None, units: dict | None = None,
             states: dict | None = None, carry: dict | None = None, target_fx: dict | None = None) -> list:
    """Merge one registration (SHEETS32 / SEQS32 / optional KEYS32, UNITS32 of a module under frontend/anim32/) into
    the tables and return the registered keys. Rules:
    - strip -> (unit, action, variant): as given in KEYS32 (one strip may be registered under several keys), otherwise
      by name (key_of). Unit hero = the hero look a1.
    - actions idle / stand / coiled -> the standing image STAND[(unit, variant)]; coiled's pose name is "coiled".
    - the hero's attack with a bow (nock, draw, release) -> action shoot (hitting in melee with a bow = the standing
      image lunging, bow still in hand).
    - states / carry / target_fx: the module's STATES32 / CARRY32 / TARGET_FX32 (the target's reaction to contact
      attacks, where the item a nymph takes is drawn, which strip the rust effect uses), merged into STATES / CARRY /
      TARGET_FX by strip name.
    - the hero's variants are written as the weapon's original kind name (sword2h -> two handed sword, ...)."""
    done = []
    SHEETS.update({k: tuple(v) for k, v in sheets32.items()})
    named: dict = {}
    for k, nm in (keys32 or {}).items():
        named.setdefault(nm, []).append(tuple(k))
    for nm, sq in seqs32.items():
        for k in (named.get(nm) or [key_of(nm)]):
            if k is None:
                continue
            unit, action, variant = k
            unit = UNIT_ALIAS.get(unit, unit)
            action = ACTION_ALIAS.get(action, action)
            variant = VARIANT_ALIAS.get(variant, variant)
            if action in STAND_ACTIONS:
                pose = "coiled" if action == "coiled" else variant
                STAND[(unit, pose)] = sq
                done.append(("stand", unit, pose))
                continue
            if unit in HERO_LOOKS and action == "attack" and variant == "short bow":
                SEQS[(unit, "attack", "short bow")] = LUNGE      # hitting in melee with a bow: no image change, a lunge
                action, variant = "shoot", None
            SEQS[(unit, action, variant)] = sq
            done.append((unit, action, variant))
    for u, meta in (units or {}).items():
        UNITS[UNIT_ALIAS.get(u, u)] = dict(meta)
    STATES.update({k: tuple(v) for k, v in (states or {}).items()})
    CARRY.update({k: tuple(v) for k, v in (carry or {}).items()})
    TARGET_FX.update({k: tuple(v) for k, v in (target_fx or {}).items()})
    _DERIVED.clear()
    return done
