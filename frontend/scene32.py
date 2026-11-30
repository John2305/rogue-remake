"""32-pixel drawing: screen cells -> what to draw. Does not depend on pygame and can be tested on fake screens.

Only the player's screen (PlayerView.screen) and the cells visible right now (PlayerView.visible) are used, so
hallucination, detect magic and a xeroc's disguise always match the original screen, and nothing beyond the screen is
revealed:

- Each cell's lighting state: visible and inside the lit room the hero is in = lit (a room lit by a wand of light =
  orb, cold light); visible elsewhere (the ring around the hero in dark rooms and corridors) = dim (with the
  lantern's warm light on top); on screen but not visible right now = mem (remembered).
- Wall direction (four facades): inferred from the floor, corridors and corners next to it on screen (wall_kind);
  walls that cannot be told are drawn flat-topped, and once known they are remembered in memo (frontend memory only:
  when floor is erased from the screen after walking away in a dark room, the remembered wall does not go flat again).
- Torches: on the upper wall of lit rooms, spread evenly over the room's width. A "lit room" = the lit room the hero
  is in right now; or a room whose upper wall has been seen in full (both corners seen), whose first row under the
  wall is entirely on screen and contains "floor not visible right now but still on screen" (a lit room is fully
  visible on entering; in a dark room floor is erased after walking away). Floor left on screen around the hero while
  blind does not count (the original does not erase floor while blind); rooms the hero was in while not blind that
  really are dark (lights.LightState.dark) never get torches. All of this is visible on screen.
- SceneCache: caches how each cell of the level is drawn, row by row, and only reports changed cells to the renderer.
"""

from __future__ import annotations

import re

from . import mapview

ROWS, COLS = 22, 80
TERRAIN = frozenset(" .#-|+%^")
_THING = re.compile(r"[^ .#\-|+%]")        # things on screen drawn one by one: items, monsters, the hero, and traps ^ (drawn by kind)
_WALLCH = re.compile(r"[-|+]")
NSWE = ("N", "S", "W", "E")
CORNERS = ("NW", "NE", "SW", "SE")


def at(screen, y: int, x: int) -> str:
    if 1 <= y <= ROWS and 0 <= x < COLS and y < len(screen):
        row = screen[y]
        return row[x] if x < len(row) else " "
    return " "


def wall_char(screen, y: int, x: int):
    """What this cell is on a wall line: '-' / '|' / '+' (a door, including a monster / the hero / an item standing in
    it); None when not on a wall line."""
    ch = at(screen, y, x)
    if ch in "-|+":
        return ch
    if ch in TERRAIN:
        return None
    return "+" if mapview.entity_bg(screen, y, x) in ("door_v", "door_h") else None


def floorish(screen, y: int, x: int) -> bool:
    """This screen cell is ground inside a room (floor, stairs, a trap, or something standing on the floor)."""
    ch = at(screen, y, x)
    if ch in ".%^":
        return True
    if ch in TERRAIN:
        return False
    return mapview.entity_bg(screen, y, x) == "floor"


def passish(screen, y: int, x: int) -> bool:
    ch = at(screen, y, x)
    if ch == "#":
        return True
    if ch in TERRAIN:
        return False
    return mapview.entity_bg(screen, y, x) == "passage"


def _hline(screen, y, x) -> bool:
    return wall_char(screen, y, x) in ("-", "+") and at(screen, y, x) != "|"


def wall_kind(screen, y: int, x: int) -> str | None:
    """Which way a wall-line cell faces: N upper wall (floor below) / S lower wall / W left wall (floor to the right)
    / E right wall / NW NE SW SE the four corners; None when it cannot be told. Screen characters only."""
    wc = wall_char(screen, y, x)
    if wc is None:
        return None
    # 1. floor right next to it
    if wc != "|":
        if floorish(screen, y + 1, x):
            return "N"
        if floorish(screen, y - 1, x):
            return "S"
    if wc != "-":
        if floorish(screen, y, x + 1):
            return "W"
        if floorish(screen, y, x - 1):
            return "E"
    # 2. a door: corridor outside means room inside
    if wc == "+":
        if passish(screen, y, x - 1):
            return "W"
        if passish(screen, y, x + 1):
            return "E"
        if passish(screen, y - 1, x):
            return "N"
        if passish(screen, y + 1, x):
            return "S"
    up, down = wall_char(screen, y - 1, x), wall_char(screen, y + 1, x)
    left, right = wall_char(screen, y, x - 1), wall_char(screen, y, x + 1)
    # 3. a corner: '-' with a vertical wall right above or below it
    if wc == "-" and (down in ("|", "+") and at(screen, y + 1, x) != "-" or up in ("|", "+") and at(screen, y - 1, x) != "-"):
        top = down in ("|", "+") and at(screen, y + 1, x) != "-"
        if right in ("-", "+") and left not in ("-", "+"):
            side = "W"
        elif left in ("-", "+") and right not in ("-", "+"):
            side = "E"
        else:
            dy = 1 if top else -1
            side = "E" if (at(screen, y + dy, x - 1) != " " and at(screen, y + dy, x + 1) == " ") else "W"
        return ("N" if top else "S") + side
    # 4. follow the wall to a corner
    horiz = wc == "-" or (wc == "+" and (left == "-" or right == "-"))
    if horiz:
        for step in (-1, 1):
            xx = x
            while 0 <= xx + step < COLS and wall_char(screen, y, xx + step) in ("-", "+") \
                    and at(screen, y, xx + step) != "|":
                xx += step
            if xx != x or wc == "-":
                if wall_char(screen, y + 1, xx) in ("|", "+") and at(screen, y + 1, xx) != "-":
                    return "N"
                if wall_char(screen, y - 1, xx) in ("|", "+") and at(screen, y - 1, xx) != "-":
                    return "S"
        return None
    for step in (-1, 1):
        yy = y
        while 1 <= yy + step <= ROWS and wall_char(screen, yy + step, x) in ("|", "+") \
                and at(screen, yy + step, x) != "-":
            yy += step
        if at(screen, yy + step, x) == "-":                # reached a corner: the room lies on the side the horizontal wall extends to
            r = wall_char(screen, yy + step, x + 1) in ("-", "+")
            l = wall_char(screen, yy + step, x - 1) in ("-", "+")
            if r and not l:
                return "W"
            if l and not r:
                return "E"
    return None


def lit_room(view, hero=None):
    """The rectangle (walls included) (top, left, bottom, right) of the lit room the hero is in right now; None when
    not in a lit room (corridor, dark room, blind). A lit room is entirely in visible: take the bounding box of the
    cells in visible more than one cell from the hero that are not blank on screen (the original's smallest room is
    4x4, so this gives the whole room; when the hero stands in a doorway the corridor cell outside is one cell away
    and does not count)."""
    vis = getattr(view, "visible", None)
    if not vis:
        return None
    scr = view.screen
    if hero is None:
        for y in range(1, min(ROWS + 1, len(scr))):
            x = scr[y].find("@")
            if x >= 0:
                hero = (y, x)
                break
    if hero is None:
        return None
    hy, hx = hero
    top = left = 999
    bottom = right = -1
    for (y, x) in vis:
        if (abs(y - hy) > 1 or abs(x - hx) > 1) and at(scr, y, x) != " ":
            if y < top:
                top = y
            if y > bottom:
                bottom = y
            if x < left:
                left = x
            if x > right:
                right = x
    if bottom < 0:
        return None
    return (top, left, bottom, right)


def room_above(screen, y: int, x: int):
    """The upper wall of the room containing cell (y, x) (ground inside a room): (wall row, left corner column, right
    corner column); None when the upper wall has not been seen in full."""
    wy = y
    while wy >= 1 and wall_char(screen, wy, x) is None:
        if at(screen, wy, x) == " ":
            return None
        wy -= 1
    if wy < 1 or at(screen, wy, x) == "|":
        return None
    x0 = x1 = x
    while x0 - 1 >= 0 and wall_char(screen, wy, x0 - 1) in ("-", "+") and at(screen, wy, x0 - 1) != "|":
        x0 -= 1
    while x1 + 1 < COLS and wall_char(screen, wy, x1 + 1) in ("-", "+") and at(screen, wy, x1 + 1) != "|":
        x1 += 1
    if at(screen, wy, x0) != "-" or at(screen, wy, x1) != "-" or not SceneCache._top_wall(screen, wy, x0, x1):
        return None
    return (wy, x0, x1)


def torch_slots(left: int, right: int) -> list:
    """The columns of the upper wall between left and right (the corner columns) where torches hang: spread evenly over
    the room's inner width, about one every 6 cells."""
    w = right - left - 1
    if w < 1:
        return []
    n = max(1, (w + 3) // 6)
    return [left + 1 + int((i + 0.5) * w / n) for i in range(n)]


class Thing:
    """One thing on screen (item, monster, the hero): y, x screen cell; ch screen character; dim = only remembered (not
    visible right now); so = standout (detected by detect magic)."""

    __slots__ = ("y", "x", "ch", "dim", "so")

    def __init__(self, y, x, ch, dim, so) -> None:
        self.y, self.x, self.ch, self.dim, self.so = y, x, ch, dim, so


class SceneCache:
    """How each cell of the level is drawn (cached row by row). After update():
    - desc[(y, x)] = (base tile, state, overlays: edges / stairs / torch holder ...); dirty = cells changed this time
      (including ones that became blank);
    - things = items, monsters and the hero on screen; torches = [(y, x, remembered?)]; dims = cells visible but not in
      a lit room (the lantern's warm light goes on them); lit_rect = the lit room the hero is in."""

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.desc: dict = {}
        self.rowkey: dict = {}
        self.kinds: dict = {}
        self.things: list = []
        self.torches: list = []
        self.dims: list = []
        self.dirty: list = []
        self.lit_rect = None
        self.key = None
        self.full = True                # redraw the whole level after the next update

    # ------------------------------------------------------------ entry point
    def update(self, screen, visible, standout, lit_rect, cold_rects=(), memo=None, chars=None, dark=()) -> bool:
        """Recompute from the new screen; returns whether anything changed. cold_rects: rooms lit by a wand of light
        (cold light, no torches). memo: memory of wall directions (a dict, updated in place). chars: screen character ->
        name (itemicons.CHAR_ICONS). dark: rooms already known to be dark ((row, left corner column, right corner
        column) of the upper wall), which get no torches."""
        key = (tuple(screen[1:ROWS + 1]), visible, tuple(standout), lit_rect, tuple(cold_rects), dark)
        if key == self.key:
            self.dirty = []
            return False
        self.key = key
        memo = memo if memo is not None else {}
        chars = chars or {}
        vis = visible if visible is not None else None
        so = set(standout)
        cold = [tuple(r) for r in cold_rects]
        # ---- each cell's lighting state
        states = {}
        dims = []
        if vis is None:
            for y in range(1, ROWS + 1):
                row = screen[y] if y < len(screen) else ""
                for x, ch in enumerate(row[:COLS]):
                    if ch != " ":
                        states[(y, x)] = "lit"
        else:
            lr = lit_rect
            lit_state = "orb" if (lr is not None and tuple(lr) in cold) else "lit"
            for c in vis:
                y, x = c
                if at(screen, y, x) == " ":
                    continue
                if lr is not None and lr[0] <= y <= lr[2] and lr[1] <= x <= lr[3]:
                    states[c] = lit_state
                else:
                    states[c] = "dim"
                    dims.append(c)
        self.dims = sorted(dims)
        self.lit_rect = lit_rect
        st_rows = {}
        for (y, x), s in states.items():
            st_rows.setdefault(y, []).append((x, s))
        nwall = sum(len(_WALLCH.findall(screen[y])) for y in range(1, min(ROWS + 1, len(screen))))
        # ---- wall directions (recomputed only when the wall lines on screen changed; remembered in memo)
        if nwall != getattr(self, "_nwall", None) or self.full:
            self._nwall = nwall
            self._wallver = getattr(self, "_wallver", 0) + 1
        # ---- torches
        torches = self._torches(screen, vis, lit_rect, cold, memo, dark)
        trow = {}
        for (y, x, mem) in torches:
            trow.setdefault(y, []).append((x, mem))
        self.torches = torches
        # ---- row by row
        dirty = []
        new_desc = self.desc
        for y in range(1, ROWS + 1):
            rk = (at_row(screen, y - 1), at_row(screen, y), at_row(screen, y + 1), tuple(sorted(st_rows.get(y, ()))),
                  self._wallver, tuple(trow.get(y, ())))
            if self.rowkey.get(y) == rk and not self.full:
                continue
            self.rowkey[y] = rk
            row = at_row(screen, y)
            tr = dict(trow.get(y, ()))
            for x in range(COLS):
                ch = row[x] if x < len(row) else " "
                c = (y, x)
                if ch == " ":
                    d = None
                else:
                    d = self._cell(screen, y, x, ch, states.get(c, "mem"), memo, chars, tr.get(x))
                if new_desc.get(c) != d:
                    if d is None:
                        new_desc.pop(c, None)
                    else:
                        new_desc[c] = d
                    dirty.append(c)
        self.dirty = dirty
        self.full = False
        # ---- things on screen
        things = []
        for y in range(1, min(ROWS + 1, len(screen))):
            row = screen[y]
            for m in _THING.finditer(row[:COLS]):
                x = m.start()
                c = (y, x)
                things.append(Thing(y, x, m.group(), vis is not None and c not in vis, c in so))
        self.things = things
        return True

    # ------------------------------------------------------------ one cell
    def _kind(self, screen, y, x, memo):
        k = wall_kind(screen, y, x)
        if k is not None:
            memo[(y, x)] = k
            return k
        return memo.get((y, x))

    def _cell(self, screen, y, x, ch, state, memo, chars, torch):
        v = "%d_%d" % (y % 4, x % 4)
        wc = wall_char(screen, y, x)
        if wc is not None:
            k = self._kind(screen, y, x, memo)
            self.kinds[(y, x)] = k
            if wc == "+":
                if k in NSWE:
                    return (k + "d_" + v, state, ())
                # A door whose direction cannot be told (the walls beside it not seen yet): the door lying flat in the
                # wall-top band (one image each for horizontal / vertical)
                return ("door_vflat" if mapview.door_tile(screen, y, x) == "door_v" else "door_flat", state, ())
            if k is None or (wc == "|" and k not in ("W", "E")) or (wc == "-" and k in ("W", "E")):
                k = "vflat" if wc == "|" else "flat"
            over = ()
            if torch is not None:
                over = (("torch", "mem" if torch else state),)
            return (k + "_" + v, state, over)
        self.kinds.pop((y, x), None)
        if ch == "#" or passish(screen, y, x):
            e = []
            if at(screen, y - 1, x) == " ":
                e.append("corr_top")
            if at(screen, y, x - 1) == " ":
                e.append("corr_left")
            if at(screen, y, x + 1) == " ":
                e.append("corr_right")
            if at(screen, y + 1, x) == " ":
                e.append("corr_bottom")
            return ("corr_" + v, state, tuple(e))
        name = chars.get(ch)
        if ch in ".%^" or floorish(screen, y, x):
            e = []
            if wall_char(screen, y - 1, x) in ("-", "+"):
                e.append("floor_top")
            if wall_char(screen, y, x - 1) is not None:
                e.append("floor_left")
            if wall_char(screen, y, x + 1) is not None:
                e.append("floor_right")
            if wall_char(screen, y + 1, x) in ("-", "+"):
                e.append("floor_bottom")
            if ch == "%":
                e.append("stairs")
            return ("floor_" + v, state, tuple(e))
        if name is None:
            return (None, state, (("glyph", ch),))          # a character without a tile: drawn with the font
        return (None, state, ())                            # what lies underneath cannot be told (detected far-away things): no base tile

    # ------------------------------------------------------------ torches
    def _torches(self, screen, vis, lit_rect, cold, memo, dark=()) -> list:
        out = []
        hero = None
        blind = vis is not None and len(vis) <= 1          # blind: only the hero's own cell is visible
        if blind:
            for yy in range(1, min(ROWS + 1, len(screen))):
                xx = screen[yy].find("@")
                if xx >= 0:
                    hero = (yy, xx)
                    break
        for y in range(1, min(ROWS, len(screen))):
            row = screen[y]
            x = row.find("-")
            while 0 <= x < COLS:
                x1 = x
                while x1 + 1 < COLS and wall_char(screen, y, x1 + 1) in ("-", "+") and at(screen, y, x1 + 1) != "|":
                    x1 += 1
                if x1 - x >= 3 and at(screen, y, x1) == "-" and self._top_wall(screen, y, x, x1):
                    rect_lit = lit_rect is not None and lit_rect[0] == y and lit_rect[1] == x and lit_rect[3] == x1
                    is_cold = any(r[0] == y and r[1] == x and r[3] == x1 for r in cold)
                    if not is_cold and (rect_lit or ((y, x, x1) not in dark and self._remembered_floor(
                            screen, vis, y + 1, x, x1, hero if blind else None))):
                        for tx in torch_slots(x, x1):
                            if at(screen, y, tx) == "-":
                                out.append((y, tx, vis is not None and (y, tx) not in vis))
                x = row.find("-", x1 + 1)
        return out

    @staticmethod
    def _top_wall(screen, y, x0, x1) -> bool:
        """Whether this stretch of horizontal wall is a fully seen upper wall of a room: both ends have a vertical wall /
        door below them."""
        def side(x):
            return wall_char(screen, y + 1, x) in ("|", "+") and at(screen, y + 1, x) != "-"
        return side(x0) and side(x1)

    @staticmethod
    def _remembered_floor(screen, vis, y, x0, x1, blind_at=None) -> bool:
        """The whole row under the wall is on screen and has floor not visible right now but still on screen (a lit room
        is fully visible on entering; in a dark room floor is erased after walking away). blind_at: the hero is blind
        and standing here, so floor left on screen around the hero does not count."""
        if vis is None:
            return False
        row = at_row(screen, y)
        if len(row) < x1 or " " in row[x0 + 1:x1]:
            return False
        for x in range(x0 + 1, x1):
            if row[x] == "." and (y, x) not in vis:
                if blind_at is not None and abs(y - blind_at[0]) <= 1 and abs(x - blind_at[1]) <= 1:
                    continue
                return True
        return False


def at_row(screen, y: int) -> str:
    return screen[y] if 1 <= y <= ROWS and y < len(screen) else ""
