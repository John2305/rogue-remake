"""What happened in this step: works out the animation events to play from what the player can see only. Does not
depend on pygame and can be tested on fake screens.

The only inputs are the view() before and after the step (screen, visible cells, standout cells, status line, pack),
the step's structured message records, and the original keys sent for this command. truth() is never called and
core's internals are never read; nothing is shown for events in cells the player cannot see or that no message
explains.

Events produced (Event, in the order they happen):
- hero_move: the hero moved one cell (the @ moved by exactly one cell between the screens).
- pan: the hero jumped several cells at once (original running, teleporting; same level, not too far): only the
  camera pans over.
- attack: one side attacks the other (messages hit / miss; for the killing blow the original only says "defeated",
  so one hit is added from defeated).
- missile: something thrown / shot flies in a straight line (the t pressed + direction; up to the monster hit in the
  messages, or the last cell before the wall; drawn only in visible cells; not drawn with the original's terse option
  on, matching the original screen).
- bolt: the interface for wand bolts / dragon fire (the path is an approximate straight line; not drawn while
  animdata has no frame sequence for bolts).
- mon_move: a monster moved from one cell to a nearby one (same letter, both cells visible; paired by distance,
  usually within 2 cells, 4 for fliers).
- death: a monster was defeated (death_cells).
- reveal: a xeroc gave itself away (message xeroc: the "item" on screen turned into the monster).
- light: a wand of light lit the hero's room (message zap.light.room): the room is the one visible after the step
  (scene32.lit_room); where the orb stops, how big the ring is and how long each part takes come from
  lights.wand_plan. Zapping it in a corridor (zap.light.corridor) shows nothing.
- hero_act: the hero's body actions (quaff, read, eat, ring on / off ringon / ringoff, armor on / off armoron /
  armoroff). Triggered by the first original key of the command plus a visible result: for quaff / read / eat one
  item of that kind is gone from the pack (or the line disappeared); for rings and armor that message appeared
  (HERO_ACT_MSG). Not shown when the hero changed position this step (a scroll of teleportation).
- hero_fx: effects drawn over the hero (rest: the rest key pressed once; levelup: message level.welcome; dazed: the
  confusion potion messages pot.confuse / pot.confuse.halu).
- gaze: the medusa's gaze (message gaze): the visible M nearest to the hero plays the gaze and the "dazed" effect is
  drawn over the hero; if no M can be found on screen only dazed plays on the hero.
- hero_death: the hero was killed (died: the game ended by "killed" and the player is about to see the tombstone):
  placed after all of this step's animations.
- mark: small marks above heads (not on the timeline; timed separately by Animator.marks): search = this step was a
  search (question mark); found = this search found a secret door / hidden passage / trap next to the hero (yellow
  exclamation mark; the original shows search.door for a found door but nothing for a hidden passage, which is
  recognised by the newly shown cell); alert = a monster walked into view while the hero was searching / resting
  on the spot (a red exclamation mark above that monster). Monsters the hero sees after moving are not marked:
  that would reveal whether the monster walked over awake or was there all along.
Each monster hit on the hero also gets a tier (miss / light / heavy / contact) and the final variant (further split
into contact / touch / special by the messages right after it, frontend/tiers.py: only the hit points lost on the
status line and the messages are used). An ice monster's hit is not reported as a hit by the original, only as "you
are frozen" (fight.frozen), so it counts as one hit. Monsters that vanish after acting (a leprechaun grabbing gold, a
nymph stealing something) are looked up on the screen before the step and marked gone; the item the nymph stole =
the one missing from the pack after this step (carry: its pack line, drawn as the player knows it).
Order: the hero's action -> the monsters' moves (together) -> the monsters' attacks (one after another); a defeated
monster dissolves after the hit that killed it.
When the hero only takes a step (no attack, no throw), the monsters' moves play together with the hero's move
(otherwise every step while walking would wait for two parts).

Multi-turn commands (count prefix, f / F, original running: several turns within one send()): the frontend only gets
the last screen, so the moves in between are not replayed; only the hits from the messages are played (compressed
to under 0.6 s in all).

UnitTracker: for each visible monster, whether it has moved since it was first seen (recorded from screen changes
only; decides whether the dragon is drawn coiled or walking).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import animdata as AD

MOVE_KEYS = {"h": (0, -1), "j": (1, 0), "k": (-1, 0), "l": (0, 1),
             "y": (-1, -1), "u": (-1, 1), "b": (1, -1), "n": (1, 1)}
BLOCK = frozenset(" |-+")           # characters where a projectile stops on screen (the original do_motion: wall, blank, door)

# The first original key of the command -> the hero's action name (classify()["act"])
ACT_KEYS = {"q": "quaff", "r": "read", "e": "eat", "P": "ringon", "R": "ringoff", "W": "armoron",
            "T": "armoroff", ".": "rest", "s": "search"}
# Quaff / read / eat: only counts as used when one item of that kind (type character) is gone from the pack (the visible result)
HERO_ACT_USES = {"quaff": "!", "read": "?", "eat": ":"}
# Rings and armor: only when this message appears
HERO_ACT_MSG = {"ringon": "ring.on", "ringoff": "ring.off", "armoron": "wear.now", "armoroff": "takeoff.done"}
DAZED_MSGS = ("pot.confuse", "pot.confuse.halu")    # a potion of confusion (the medusa's gaze is separate: message gaze)
# What a search finds: (character on screen before the search, character after). A secret door used to show as wall,
# a hidden passage as blank, an undiscovered trap as floor (passage in a maze). Other changes (a monster moving away
# from a door, etc.) do not count
FOUND_PAIRS = frozenset({("|", "+"), ("-", "+"), (" ", "#"), (".", "^"), ("#", "^")})


@dataclass
class Event:
    kind: str
    data: dict = field(default_factory=dict)

    def __getitem__(self, k):
        return self.data[k]

    def get(self, k, d=None):
        return self.data.get(k, d)


def _at(screen, y, x) -> str:
    if 1 <= y <= 22 and 0 <= x < 80 and y < len(screen):
        row = screen[y]
        return row[x] if x < len(row) else " "
    return " "


def hero_of(screen):
    for y in range(1, min(23, len(screen))):
        x = screen[y].find("@")
        if x >= 0:
            return (y, x)
    return None


def monsters_of(view) -> dict:
    """Monsters visible on screen: {(y, x): letter}. Standout cells (shown by detect magic) do not count: the player
    has not really seen them."""
    so = set(view.standout or ())
    vis = view.visible
    out = {}
    scr = view.screen
    for y in range(1, min(23, len(scr))):
        row = scr[y]
        for x, ch in enumerate(row[:80]):
            if "A" <= ch <= "Z" and (y, x) not in so and (vis is None or (y, x) in vis):
                out[(y, x)] = ch
    return out


def cheb(a, b) -> int:
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def match_moves(old: dict, new: dict, skip_old=()) -> list:
    """Monster moves: the same letter disappears from one cell and appears in a nearby one. Returns
    [(old cell, new cell, letter)] (in a fixed order)."""
    gone = {c: l for c, l in old.items() if new.get(c) != l and c not in skip_old}
    came = {c: l for c, l in new.items() if old.get(c) != l}
    pairs = []
    for a, la in gone.items():
        lim = 4 if la in AD.FLY_LETTERS else 2
        for b, lb in came.items():
            if la == lb and 0 < cheb(a, b) <= lim:
                pairs.append((cheb(a, b), a, b, la))
    pairs.sort()
    used_a, used_b, out = set(), set(), []
    for _d, a, b, l in pairs:
        if a in used_a or b in used_b:
            continue
        used_a.add(a)
        used_b.add(b)
        out.append((a, b, l))
    out.sort()
    return out


# ---------------------------------------------------------------- messages
def flat_records(records) -> list:
    """Message records -> Recs in order (a Rec split in two by the line splitting counts once)."""
    out = []
    for mr in records or ():
        for p in getattr(mr, "parts", ()) or ():
            r = getattr(p, "rec", None)
            if r is None or getattr(p, "split", "") == "tail":
                continue
            out.append(r)
    return out


def mon_name(rec):
    """A monster name's record (R('mon', name=R('w', s='emu'))) -> 'emu'; None when not recognised."""
    if rec is None or not hasattr(rec, "args") or not isinstance(rec.args, dict):
        return None
    n = rec.args.get("name")
    if hasattr(n, "args") and isinstance(n.args, dict):
        s = n.args.get("s")
        return s if isinstance(s, str) else None
    s = rec.args.get("s")
    return s if isinstance(s, str) else None


def _letter_of(name):
    if name is None:
        return None
    from .rules import MONSTERS
    for ch, m in MONSTERS.items():
        if m[0] == name:
            return ch
    return None


def word_s(v):
    if hasattr(v, "args") and isinstance(v.args, dict):
        s = v.args.get("s")
        return s if isinstance(s, str) else None
    return v if isinstance(v, str) else None


# ---------------------------------------------------------------- commands
def classify(keys: str) -> dict:
    """What this command is (all original keys sent since the command key was read):
    {'kind': 'move'|'throw'|'zap'|'fight'|'other', 'dir': (dy, dx) or None, 'item': letter or None, 'multi': bool,
     'act': the hero's action name (ACT_KEYS: quaff / read / eat / ringon / ringoff / armoron / armoroff / rest /
     search) or None}."""
    k = keys or ""
    i = 0
    while i < len(k) and k[i].isdigit():
        i += 1
    multi = i > 0
    body = k[i:]
    out = {"kind": "other", "dir": None, "item": None, "multi": multi, "act": None}
    if not body:
        return out
    c = body[0]
    if c in MOVE_KEYS:
        out.update(kind="move", dir=MOVE_KEYS[c])
    elif c.lower() in MOVE_KEYS and c.isupper():
        out.update(kind="move", dir=MOVE_KEYS[c.lower()], multi=True)       # original running
    elif len(c) == 1 and 1 <= ord(c) <= 26 and chr(ord(c) + 96) in MOVE_KEYS:
        out.update(kind="move", dir=MOVE_KEYS[chr(ord(c) + 96)], multi=True)  # Ctrl+direction: careful run
    elif c in ("f", "F"):
        d = next((MOVE_KEYS[x] for x in body[1:] if x in MOVE_KEYS), None)
        out.update(kind="fight", dir=d, multi=True)
    elif c == "t":
        # The original command.c: t asks for the direction first (get_dir), then which item (get_item; * may have been
        # pressed in between to see the list)
        rest = body[1:]
        d = MOVE_KEYS.get(rest[:1]) if rest else None
        item = next((x for x in reversed(rest[1:]) if x.isalpha() and x.islower()), None)
        out.update(kind="throw", dir=d, item=item)
    elif c == "z":
        # sticks.c do_zap: asks which stick first (get_item), then the direction (get_dir)
        rest = body[1:]
        d = MOVE_KEYS.get(rest[-1:]) if len(rest) >= 2 else None
        out.update(kind="zap", dir=d)
    else:
        out["act"] = ACT_KEYS.get(c)
    return out


def used_up(old_view, new_view, type_char: str) -> bool:
    """One item of this kind (type character) is gone from the pack this step: a line disappeared or its count went
    down. Only the visible pack letters, kinds and counts are compared."""
    def count(l):
        a = getattr(getattr(l, "name_record", None), "args", None)
        n = a.get("n") if isinstance(a, dict) else None
        return n if isinstance(n, int) else 1
    new = {l.letter: l for l in getattr(new_view, "inventory", ()) or ()}
    for l in getattr(old_view, "inventory", ()) or ():
        if l.type_char != type_char:
            continue
        n = new.get(l.letter)
        if n is None or n.type_char != type_char or count(n) < count(l):
            return True
    return False


def appeared(old_m: dict, new_m: dict) -> list:
    """Cells of monsters that came into view this step (sorted by row, column). Letters are ignored (while
    hallucinating they change every step): of the newly shown cells, those that pair with a nearby cell that just
    emptied as "moved one step" (usually within 2 cells, 4 for fliers) are removed; the rest are newcomers."""
    came = sorted(c for c in new_m if c not in old_m)
    gone = sorted(c for c in old_m if c not in new_m)
    pairs = []
    for a in gone:
        for b in came:
            lim = 4 if (old_m[a] in AD.FLY_LETTERS or new_m[b] in AD.FLY_LETTERS) else 2
            if cheb(a, b) <= lim:
                pairs.append((cheb(a, b), a, b))
    pairs.sort()
    used_a, used_b = set(), set()
    for _d, a, b in pairs:
        if a in used_a or b in used_b:
            continue
        used_a.add(a)
        used_b.add(b)
    return [c for c in came if c not in used_b]


def search_found(old_screen, new_screen, hero) -> list:
    """Cells within the hero's 8 neighbours where this search found something (FOUND_PAIRS: wall -> door, blank ->
    passage, floor -> trap)."""
    if hero is None:
        return []
    out = []
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            c = (hero[0] + dy, hero[1] + dx)
            if (dy or dx) and (_at(old_screen, *c), _at(new_screen, *c)) in FOUND_PAIRS:
                out.append(c)
    return out


def _line(screen, start, d, stop_letters=True, limit=40) -> list:
    """Walk the screen from start (exclusive) in direction d until a wall / blank / door (exclusive) or a monster
    letter (inclusive)."""
    out = []
    y, x = start
    for _ in range(limit):
        y, x = y + d[0], x + d[1]
        ch = _at(screen, y, x)
        if ch in BLOCK:
            break
        out.append((y, x))
        if stop_letters and "A" <= ch <= "Z":
            break
    return out


# ---------------------------------------------------------------- main function
def derive(old_view, new_view, records, keys: str, turns: int = 1, facing: int = 1, died: bool = False) -> list:
    """The views before and after a step + the step's message records + the keys sent -> the Events in order (see the
    module notes).
    facing: which way the hero faces now (1 right / -1 left; the wand of light's orb flies from the wand's tip).
    died: the game has just ended by "killed" (the player is about to see the tombstone): the hero's fall comes last."""
    if old_view is None or new_view is None:
        return []
    if old_view.status.level != new_view.status.level:
        return []                                       # a new level: the whole picture changes, nothing is played
    from .anim import death_cells, defeated_letters
    cmd = classify(keys)
    oscr, nscr = old_view.screen, new_view.screen
    h0, h1 = hero_of(oscr), hero_of(nscr)
    multi = cmd["multi"] or turns > 2
    hero_phase: list = []
    mon_phase: list = []
    # ---- the hero's position
    if h0 is not None and h1 is not None and h0 != h1:
        d = cheb(h0, h1)
        if d == 1 and not multi:
            hero_phase.append(Event("hero_move", {"src": h0, "dst": h1}))
        elif d <= AD.PAN_MAX_CELLS:
            hero_phase.append(Event("pan", {"src": h0, "dst": h1}))
    hero = h1 or h0
    old_m = monsters_of(old_view)
    new_m = monsters_of(new_view)
    deaths = death_cells(oscr, nscr, defeated_letters(records), h1)
    dead_cells = {(y, x) for y, x, _l in deaths}
    death_iter = iter(deaths)
    weapon = hero_weapon(old_view)
    thrown = _thrown(old_view, cmd)
    terse = bool((getattr(old_view, "settings", None) or {}).get("terse", False))
    vis = set(old_view.visible or ()) | set(new_view.visible or ())
    missile_done = False
    last_target = None
    used_attackers: list = []
    in_mon_phase = False

    def target_cell(name):
        """Which cell the hero attacked: the monster in the direction pressed if there is one; otherwise a neighbour
        whose name matches; otherwise any neighbour."""
        letter = _letter_of(name)
        if hero is None:
            return None, letter
        if cmd["dir"] is not None:
            c = (h0[0] + cmd["dir"][0], h0[1] + cmd["dir"][1]) if h0 else None
            if c is not None and "A" <= _at(oscr, *c) <= "Z":
                return c, _at(oscr, *c)
        near = sorted(c for c in old_m if cheb(c, hero) == 1)
        same = [c for c in near if old_m[c] == letter]
        pick = (same or near or [None])[0]
        return pick, (old_m.get(pick) if pick else letter)

    def missile_event(end_name=None, hit=False, kill=None):
        if thrown is None or cmd["dir"] is None or h0 is None:
            return None
        path = _line(oscr, h0, cmd["dir"])
        if kill is not None:
            path = _line_to(h0, kill)
        elif end_name is not None:
            letter = _letter_of(end_name)
            for i, c in enumerate(path):
                if "A" <= _at(oscr, *c) <= "Z" and (letter is None or _at(oscr, *c) == letter):
                    path = path[:i + 1]
                    break
        else:
            # Hit no monster: fly to where it landed (the newly shown item), or to the last cell before the wall
            tc = thrown[0]
            for i, c in enumerate(path):
                if _at(nscr, *c) == tc and _at(oscr, *c) != tc:
                    path = path[:i + 1]
                    break
            path = [c for c in path if not ("A" <= _at(oscr, *c) <= "Z")] or path
        if not path:
            return None
        end_ch = _at(oscr, *path[-1])
        return Event("missile", {"src": h0, "path": path, "item": thrown[1], "type": thrown[0],
                                 "victim": end_ch if "A" <= end_ch <= "Z" else None,
                                 "kind": thrown[2], "hit": hit, "target": path[-1] if (hit or kill) else None,
                                 "shown": [c for c in path if c in vis] if not terse else [],
                                 "action": "shoot" if thrown[2] == "arrow" and weapon == "short bow" else "throw",
                                 "weapon": thrown[2]})

    ids0 = [r.id for r in flat_records(records)]
    if "zap.light.room" in ids0 or "zap.light.corridor" in ids0:
        # Wand of light: not a bolt. The orb is shown only when it lit the room (the whole room visible after the
        # step); in a corridor the original lights nothing
        from . import lights, scene32
        rect = scene32.lit_room(new_view, h1) if "zap.light.room" in ids0 else None
        if rect is not None and h1 is not None:
            hero_phase.append(Event("light", {"src": h1, "rect": rect, "facing": facing, "pre": old_view,
                                              "was_lit": scene32.lit_room(old_view, h0) == rect,
                                              "plan": lights.wand_plan(h1, facing, rect)}))
    elif cmd["kind"] == "zap" and cmd["dir"] is not None and h0 is not None:
        hero_phase.append(Event("bolt", {"src": h0, "path": _line(oscr, h0, cmd["dir"], limit=6),
                                         "name": None, "by": "hero", "hit": None}))
    flat = flat_records(records)
    rec_ids = [r.id for r in flat]

    def attacker_cell(letter):
        """Which cell's monster made this hit: a neighbour whose name matches and that has not acted yet this step;
        monsters that vanished after acting are looked up on the screen before the step."""
        near = sorted(c for c in new_m if hero is not None and cheb(c, hero) == 1)
        same = [c for c in near if new_m[c] == letter]
        fresh = [c for c in same if c not in used_attackers] or same
        if not fresh and letter is not None:
            was = sorted(c for c in old_m if old_m[c] == letter and new_m.get(c) != letter and c not in used_attackers
                         and any(h is not None and cheb(c, h) == 1 for h in (h1, h0)))
            if was:
                return was[0], True
        fresh = fresh or [c for c in near if c not in used_attackers] or near
        return (fresh[0] if fresh else None), False

    for ri, r in enumerate(flat):
        rid = r.id
        a = r.args if isinstance(r.args, dict) else {}
        if rid in ("hit", "miss") and a.get("er") is None and a.get("ee") is not None:
            c, letter = target_cell(mon_name(a.get("ee")))
            if c is not None:
                hero_phase.append(Event("attack", {"by": "hero", "at": hero, "target": c, "victim": letter,
                                                   "hit": rid == "hit", "weapon": weapon}))
                last_target = c
        elif rid in ("thunk", "bounce"):
            ev = missile_event(end_name=mon_name(a.get("mon")) or word_s(a.get("mon")), hit=rid == "thunk")
            if ev is not None and not missile_done:
                hero_phase.append(ev)
                missile_done = True
                last_target = ev["target"]
        elif rid == "defeated":
            d = next(death_iter, None)
            if d is None:
                continue
            cell = (d[0], d[1])
            if cmd["kind"] == "throw" and not missile_done:
                ev = missile_event(hit=True, kill=cell)
                if ev is not None:
                    hero_phase.append(ev)
                    missile_done = True
            elif cmd["kind"] in ("move", "fight") and last_target != cell and hero is not None \
                    and cheb(cell, h0 or hero) == 1:
                hero_phase.append(Event("attack", {"by": "hero", "at": hero, "target": cell, "victim": d[2],
                                                   "hit": True, "weapon": weapon}))
            last_target = cell
            (mon_phase if in_mon_phase else hero_phase).append(Event("death", {"cell": cell, "letter": d[2]}))
        elif (rid in ("hit", "miss") and a.get("er") is not None and a.get("ee") is None) or rid == "fight.frozen":
            in_mon_phase = True
            letter = "I" if rid == "fight.frozen" else _letter_of(mon_name(a.get("er")))
            c, gone = attacker_cell(letter)
            if c is not None:
                used_attackers.append(c)
            by = (old_m.get(c) if gone else new_m.get(c)) if c else None
            mon_phase.append(Event("attack", {"by": by, "at": c, "target": hero, "victim": "@",
                                              "hit": rid != "miss", "weapon": None, "gone": gone, "_ri": ri}))
        elif rid in ("xeroc", "xeroc.halu"):
            for c in sorted(new_m):
                if hero is not None and cheb(c, hero) == 1 and not ("A" <= _at(oscr, *c) <= "Z"):
                    hero_phase.append(Event("reveal", {"cell": c, "letter": new_m[c], "was": _at(oscr, *c)}))
                    break
        elif rid.startswith("bolt.") and cmd["kind"] != "zap":
            name = word_s(a.get("name"))
            if name == "flame" and hero is not None:
                dragon = _dragon_in_line(new_m, hero)
                if dragon is not None and not any(e.kind == "bolt" for e in mon_phase):
                    in_mon_phase = True
                    mon_phase.append(Event("bolt", {"src": dragon, "path": _line_to(dragon, hero), "name": "flame",
                                                    "by": "D", "hit": rid == "bolt.hit"}))
    if cmd["kind"] == "throw" and not missile_done:
        ev = missile_event()
        if ev is not None:
            hero_phase.append(ev)
    # ---- the hero's body actions, effects over the hero, the medusa's gaze, marks above heads (all from command keys,
    #      messages, the pack and the screen only)
    act = cmd.get("act")
    idset = set(rec_ids)
    still = hero is not None and h0 is not None and h0 == h1
    marks: list = []
    if still:
        body = None
        if act in HERO_ACT_USES and used_up(old_view, new_view, HERO_ACT_USES[act]):
            body = act
        elif act in HERO_ACT_MSG and HERO_ACT_MSG[act] in idset:
            body = act
        if body is not None:
            hero_phase.insert(0, Event("hero_act", {"cell": hero, "action": body}))
        if act == "rest" and not multi:
            hero_phase.append(Event("hero_fx", {"cell": hero, "name": "rest"}))
        if act == "search":
            marks.append(Event("mark", {"what": "search", "cell": hero}))
            if search_found(oscr, nscr, hero):
                marks.append(Event("mark", {"what": "found", "cell": hero}))
        if act in ("search", "rest"):
            for c in appeared(old_m, new_m):
                marks.append(Event("mark", {"what": "alert", "cell": c, "letter": new_m[c]}))
    if hero is not None and any(m in idset for m in DAZED_MSGS):
        hero_phase.append(Event("hero_fx", {"cell": hero, "name": "dazed"}))
    if hero is not None and "level.welcome" in idset:
        hero_phase.append(Event("hero_fx", {"cell": hero, "name": "levelup"}))
    if hero is not None and "gaze" in idset:
        # The gaze happens at the end of the turn (the original's look(TRUE) -> wake_monster at the start of
        # command()): placed after the monsters' actions
        ms_ = sorted((cheb(c, hero), c) for c, l in new_m.items() if l == "M")
        mon_phase.append(Event("gaze", {"at": ms_[0][1] if ms_ else None, "by": "M", "target": hero}))
    # ---- monster moves (not replayed for multi-turn commands)
    moves = []
    if not multi:
        for a, b, l in match_moves(old_m, new_m, skip_old=dead_cells):
            moves.append(Event("mon_move", {"src": a, "dst": b, "letter": l, "fly": l in AD.FLY_LETTERS}))
    # ---- the hero being hit: the hit points lost (visible on the status line) choose the screen-shake tier
    loss = old_view.status.hp - new_view.status.hp
    hits_on_hero = [e for e in mon_phase if e.kind in ("attack", "bolt") and e.get("victim", "@") == "@"
                    and e.get("hit")]
    if loss > 0 and hits_on_hero:
        frac = loss / max(1, old_view.status.max_hp)
        tier = 0 if frac < 0.1 else (1 if frac < 0.25 else 2)
        hits_on_hero[-1].data["shake"] = tier
    # ---- which animation tier each monster hit on the hero uses (miss / light / heavy)
    mon_hits = [e for e in mon_phase if e.kind == "attack" and e.get("by")]
    if mon_hits:
        from .tiers import tiers
        other = any(e.kind == "bolt" and e.get("hit") for e in mon_phase)
        from .tiers import variant
        got = tiers(max(0, loss), [(e["by"], bool(e["hit"])) for e in mon_hits],
                    died=new_view.status.hp <= 0, other_damage=other)
        order = sorted(e["_ri"] for e in mon_hits)
        for e, tier in zip(mon_hits, got):
            e.data["tier"] = tier
            nxt = next((i for i in order if i > e["_ri"]), len(rec_ids))
            e.data["variant"] = variant(e["by"], tier, rec_ids[e["_ri"] + 1:nxt])
            if e["by"] == "N" and e.data["variant"] == "contact":
                e.data["carry"] = stolen_line(old_view, new_view)
    only_walk = all(e.kind in ("hero_move", "pan") for e in hero_phase)
    for e in moves:
        e.data["with_hero"] = only_walk
    tail = [Event("hero_death", {"cell": hero})] if (died and hero is not None) else []
    return hero_phase + moves + mon_phase + tail + marks


def _line_to(a, b) -> list:
    """Cells on the line from a (exclusive) to b (inclusive) (straight, diagonal, or an approximate straight line)."""
    out = []
    y, x = a
    while (y, x) != tuple(b):
        y += (b[0] > y) - (b[0] < y)
        x += (b[1] > x) - (b[1] < x)
        out.append((y, x))
        if len(out) > 80:
            break
    return out


def _dragon_in_line(mons: dict, hero):
    """Dragons on screen in the same row / column / diagonal as the hero (the original only breathes fire in a straight
    line); the nearest one."""
    best = None
    for c, l in mons.items():
        if l != "D":
            continue
        dy, dx = c[0] - hero[0], c[1] - hero[1]
        if dy == 0 or dx == 0 or abs(dy) == abs(dx):
            if best is None or cheb(c, hero) < cheb(best, hero):
                best = c
    return best


def stolen_line(old_view, new_view):
    """The item missing from the pack this step (stolen by a nymph): its pack line before the step; None when it cannot
    be told. Only pack letters and counts are compared."""
    def count(l):
        a = getattr(getattr(l, "name_record", None), "args", None)
        n = a.get("n") if isinstance(a, dict) else None
        return n if isinstance(n, int) else 1
    new = {l.letter: l for l in getattr(new_view, "inventory", ()) or ()}
    for l in getattr(old_view, "inventory", ()) or ():
        n = new.get(l.letter)
        if n is None or n.type_char != l.type_char or count(n) < count(l):
            return l
    return None


def hero_weapon(view):
    """The kind of weapon visible in the equipment bar (original English name); None when empty-handed or unknown."""
    from .itemicons import kind_key
    for l in getattr(view, "inventory", ()) or ():
        if l.in_use == "weapon":
            k = kind_key(l)
            if k is not None and k[0] == "weapon":
                return k[1]
    return None


def _thrown(view, cmd):
    """What was thrown: (type character, pack line, weapon kind or None); None when nothing was thrown."""
    if cmd["kind"] != "throw" or cmd["item"] is None:
        return None
    from .itemicons import kind_key
    for l in getattr(view, "inventory", ()) or ():
        if l.letter == cmd["item"]:
            k = kind_key(l)
            return (l.type_char, l, k[1] if k is not None and k[0] == "weapon" else None)
    return None


# ---------------------------------------------------------------- "has it moved since it was seen"
class UnitTracker:
    """For each visible monster (letter on screen, standout cells excluded): whether it has moved since it was first
    seen. Recorded from screen changes only (match_moves); leaving the view / a new level / loading a save start "just
    seen" again. Decides whether the dragon is drawn coiled or walking; a xeroc giving itself away has its own reveal
    event.

    When the same "before" picture is settled again (the frontend resent this step), the state first goes back to
    before the previous settlement, so the result is the same as settling once."""

    def __init__(self) -> None:
        self.cells: dict = {}           # (y, x) -> {"letter": letter, "moved": bool}
        self._from = None               # the "before" picture of the last settlement (by identity)
        self._before = None             # the state before that settlement

    def reset(self) -> None:
        self.cells = {}
        self._from = self._before = None

    def moved(self, cell):
        """Whether the monster in this cell has moved since it was seen; None when the cell has no record."""
        r = self.cells.get(tuple(cell))
        return None if r is None else r["moved"]

    def update(self, old_view, new_view, events=()) -> None:
        if old_view is not None and old_view is self._from and self._before is not None:
            self.cells = {k: dict(v) for k, v in self._before.items()}
        self._before = {k: dict(v) for k, v in self.cells.items()}
        self._from = old_view
        if new_view is None:
            return
        if old_view is not None and old_view.status.level != new_view.status.level:
            self.cells = {}
        moved_to = {}
        old_m = monsters_of(old_view) if old_view is not None else {}
        new_m = monsters_of(new_view)
        for a, b, _l in match_moves(old_m, new_m):
            moved_to[b] = a
        out = {}
        for c, l in new_m.items():
            if c in moved_to:
                prev = self.cells.get(moved_to[c])
                out[c] = {"letter": l, "moved": True, "since": prev.get("since") if prev else None}
            elif c in self.cells and self.cells[c]["letter"] == l:
                out[c] = self.cells[c]
            else:
                out[c] = {"letter": l, "moved": False}
        self.cells = out
