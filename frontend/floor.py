"""Items on the floor, "handled before or not": the frontend remembers where things the player dropped or threw
(or shot) landed. Does not depend on pygame.

Why: on the original map every item of a type shares one character (all potions are !, all wands and staffs /), and
you only learn what it is by stepping on it or picking it up. So
- items the player never held (there from the start, dropped by monsters): one generic icon per type, which says
  nothing about the exact kind;
- items the player held and then dropped or threw: drawn as the player knows them (the icon of that pack line:
  weapons / armor by kind, potions by colour, rings by stone, wands by material, scrolls as an open sheet; scrolls
  never held are drawn rolled up). Food, the amulet and gold have one icon each and need no tracking.

Only what the player can see is used: the original keys sent, message ids, which pack line went away, which screen
cell newly shows a character of that type. It never reads the truth, sends no keys and is not recorded; it is kept
in the save's side file ("floor"), rebuilt by replaying the recording for older saves (rebuild), and cleared on a new
level (in the original every trip up or down the stairs makes a new level).

**When unsure, do not record** (better to show less than to show something wrong):
- Drop (d): the message drop.done appears and that line really left the pack -> recorded at the hero's cell.
- Throw / fire (t): the hero did not move, that line really went down, nothing was hit (no thunk), nothing "vanished
  as it landed" (fall.vanish), and within one cell of the line it was thrown along **exactly one cell** newly shows a
  character of that type, and that cell was not a monster before (not uncovered by a monster moving away) -> recorded
  at that cell. The original weapons.c fall() drops it on a random cell of the 3x3 around where it stopped; when it
  lands under a monster or out of sight nothing appears on screen, and then nothing is recorded (once seen later it
  only gets the generic icon).
- When a recorded cell no longer shows a character of that type (nor the hero / a monster standing on it) -> forget it
  (picked up, changed).
- One very rare case cannot be told apart: a monster picks up the item out of sight and another item of the same type
  happens to land on the same cell.
"""

from __future__ import annotations

from .rust import _hero, msg_ids

DROP_MSG = "drop.done"
HIT_MSG = "thunk"
VANISH_MSG = "fall.vanish"
TRACKED = "!?)]=/"                    # types drawn differently for "held" and "never held": potion, scroll, weapon, armor, ring, wand / staff
CHAR_KIND = "char"                    # types with only one pack icon (scrolls): recorded as ("char", type character)
MOVE_KEYS = {"h": (0, -1), "j": (1, 0), "k": (-1, 0), "l": (0, 1), "y": (-1, -1), "u": (-1, 1), "b": (1, -1),
             "n": (1, 1)}


def _at(screen, y: int, x: int) -> str:
    if 1 <= y <= 22 and 0 <= x < 80 and y < len(screen):
        row = screen[y]
        return row[x] if x < len(row) else " "
    return " "


def parse(keys: str):
    """The original keys of this command -> ("drop", letter) / ("throw", direction, letter) / None. A leading count is
    skipped; pressing * in between to see the list is understood (the last lower-case letter is taken)."""
    k = keys or ""
    i = 0
    while i < len(k) and k[i].isdigit():
        i += 1
    body = k[i:]
    if not body:
        return None
    rest = body[1:]
    if body[0] == "d":
        letter = next((c for c in reversed(rest) if c.isalpha() and c.islower()), None)
        return ("drop", letter) if letter else None
    if body[0] == "t":
        d = MOVE_KEYS.get(rest[:1]) if rest else None
        letter = next((c for c in reversed(rest[1:]) if c.isalpha() and c.islower()), None)
        return ("throw", d, letter) if d is not None and letter else None
    return None


def _line_of(view, letter):
    for l in getattr(view, "inventory", ()) or ():
        if l.letter == letter:
            return l
    return None


def _left_pack(line, new_view) -> bool:
    """This line left the pack (the whole line is gone, or the count changed: the name is different)."""
    new = _line_of(new_view, line.letter)
    return new is None or new.name != line.name or new.type_char != line.type_char


class FloorTracker:
    def __init__(self) -> None:
        self.level = None
        self.items: dict = {}           # (row, column) -> {"ch": type character, "kind": (kinds category, name)}

    def copy(self) -> "FloorTracker":
        t = FloorTracker()
        t.level = self.level
        t.items = {k: dict(v) for k, v in self.items.items()}
        return t

    def kind_at(self, y: int, x: int, ch: str):
        """The kind the player knows the item on this cell to be -> (kinds category, name); None when not recorded /
        the type does not match."""
        e = self.items.get((y, x))
        if e is None or e["ch"] != ch:
            return None
        return tuple(e["kind"])

    def _put(self, cell, line) -> None:
        from .itemicons import kind_key
        k = kind_key(line)
        if k is None and line.type_char == "?":
            k = (CHAR_KIND, "?")
        if k is None or line.type_char not in TRACKED:
            self.items.pop(cell, None)
            return
        self.items[cell] = {"ch": line.type_char, "kind": (k[0], k[1])}

    def update(self, old_view, new_view, res, keys: str = "") -> None:
        """Settle after a step. keys = all original keys sent for this command since the command key was read."""
        if new_view is None:
            return
        level = getattr(getattr(new_view, "status", None), "level", None)
        if level != self.level:
            self.level = level
            self.items = {}
            return
        nscr = new_view.screen
        for cell, e in list(self.items.items()):
            c = _at(nscr, *cell)
            if not (c == e["ch"] or c == "@" or "A" <= c <= "Z"):
                del self.items[cell]                # this cell no longer shows it
        if old_view is None:
            return
        cmd = parse(keys)
        if cmd is None:
            return
        line = _line_of(old_view, cmd[-1])
        if line is None or not _left_pack(line, new_view):
            return
        h0, h1 = _hero(old_view), _hero(new_view)
        if h0 is None or h1 != h0:
            return
        ids = msg_ids(res)
        if cmd[0] == "drop":
            if DROP_MSG in ids:
                self._put(h1, line)
            return
        if HIT_MSG in ids or VANISH_MSG in ids:
            return
        oscr = old_view.screen
        d = cmd[1]
        tc = line.type_char
        ray = [(h0[0] + d[0] * k, h0[1] + d[1] * k) for k in range(1, 80)]
        ray = [c for c in ray if 1 <= c[0] <= 22 and 0 <= c[1] < 80]
        near = {(y + dy, x + dx) for (y, x) in ray for dy in (-1, 0, 1) for dx in (-1, 0, 1)}
        new = [(y, x) for y in range(1, 23) for x in range(80)
               if _at(nscr, y, x) == tc and _at(oscr, y, x) != tc and (y, x) != h0]
        if len(new) != 1 or new[0] not in near:
            return                                  # more than one new cell / not near this line: cannot tell, do not record
        o = _at(oscr, *new[0])
        if "A" <= o <= "Z":
            return                                  # a monster stood there: maybe it only moved away and uncovered something already there
        self._put(new[0], line)

    # ------------------------------------------------------------ kept in the save's side file
    def trivial(self) -> bool:
        return not self.items

    def to_dict(self) -> dict:
        return {"level": self.level,
                "items": [[y, x, e["ch"], e["kind"][0], e["kind"][1]] for (y, x), e in sorted(self.items.items())]}

    @staticmethod
    def from_dict(d) -> "FloorTracker":
        t = FloorTracker()
        if not isinstance(d, dict):
            return t
        t.level = d.get("level") if isinstance(d.get("level"), int) else None
        for it in d.get("items") or ():
            try:
                y, x, ch, cat, name = int(it[0]), int(it[1]), it[2], it[3], it[4]
                if 1 <= y <= 22 and 0 <= x < 80 and isinstance(ch, str) and ch in TRACKED \
                        and isinstance(cat, str) and isinstance(name, str):
                    t.items[(y, x)] = {"ch": ch, "kind": (cat, name)}
            except (TypeError, ValueError, IndexError):
                continue
        return t


def rebuild(recording_json: str) -> FloorTracker:
    """Older saves (no "floor" in the side file): rebuilt by replaying the same recording, giving the same result as
    tracking during play (core's public replay_steps)."""
    from core import Recording, replay_steps
    rec = Recording.from_json(recording_json)
    steps = replay_steps(rec)
    g, _ = next(steps)
    v = g.view()
    t = FloorTracker()
    t.update(None, v, None)
    kind = g.waiting.kind
    keys = ""
    for (g, res), chunk in zip(steps, rec.chunks):
        keys = chunk if kind == "command" else keys + chunk
        nv = g.view()
        t.update(v, nv, res, keys)
        v = nv
        kind = g.waiting.kind
    return t
