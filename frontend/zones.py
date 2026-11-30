"""The nine click zones of the minimap. Does not depend on pygame.

The original always divides a level into 3x3 blocks: each NUMCOLS / 3 = 26 wide and NUMLINES / 3 = 8 high, block i
with its top-left corner at (column (i % 3) x 26 + 1, row (i / 3) x 8), and every room lies inside its own block
(rooms.c do_rooms). This is a fixed rule, the same in every game.
The minimap's click zones follow these nine blocks: clicking a block = the main view moves to the room the player has
seen in that block; the click zone is the whole block, however big the drawn room is.

Only the characters on the player's screen (view().screen) are used:
- part of a room seen in this block (walls, doors, floor, including things standing on it) -> the target is the
  bounding box of what was seen, and the camera centres on it.
- no room seen, only corridors (a removed room leaves only a corridor junction; a maze fills its whole block with
  corridors) -> the target is one cell of the corridors seen: the junction (connected to corridors on three or more
  sides) nearest to the corridors' centre of mass if there is one, otherwise the cell nearest to it. Which cell is
  "a removed room" cannot be seen on screen, and the frontend does not read the truth; a junction that has been seen
  usually is one.
- nothing seen in this block -> None: no highlight, a click does nothing, nothing is revealed.
"""

from __future__ import annotations

from . import scene32 as S

ZONE_W, ZONE_H = 80 // 3, 24 // 3           # 26, 8 (bsze in rooms.c)
ROWS, COLS = 22, 80


def zone_of(y: int, x: int) -> tuple:
    """Screen (row 1..22, column 0..79) -> block (row 0..2, column 0..2). Column 0 joins the left block, column 79 the
    right one."""
    return (max(0, min(2, y // ZONE_H)), max(0, min(2, (x - 1) // ZONE_W)))


def zone_cells(zone) -> tuple:
    """The cells a block covers (from row, from column, to row, to column), all inclusive. The nine blocks exactly fill
    22x80."""
    zr, zc = zone
    y0 = max(1, zr * ZONE_H)
    y1 = min(ROWS, zr * ZONE_H + ZONE_H - 1)
    x0 = 0 if zc == 0 else zc * ZONE_W + 1
    x1 = COLS - 1 if zc == 2 else zc * ZONE_W + ZONE_W
    return (y0, x0, y1, x1)


def zone_info(screen, zone):
    """What the player has seen in this block. None = nothing. Otherwise:
    {"kind": "room", "rect": (from row, from column, to row, to column), "center": (row, column)}  -- bounding box and
    centre of the room part seen (may end in .5)
    {"kind": "path", "rect": bounding box of the corridors seen, "cell": (row, column), "center": (row, column)}  --
    only corridors seen: the cell to go to"""
    y0, x0, y1, x1 = zone_cells(zone)
    room, path = [], []
    for y in range(y0, y1 + 1):
        row = screen[y] if y < len(screen) else ""
        for x in range(x0, min(x1 + 1, len(row))):
            if row[x] == " ":
                continue
            if S.wall_char(screen, y, x) is not None or S.floorish(screen, y, x):
                room.append((y, x))
            elif S.passish(screen, y, x):
                path.append((y, x))
    if room:
        rect = (min(c[0] for c in room), min(c[1] for c in room), max(c[0] for c in room), max(c[1] for c in room))
        return {"kind": "room", "rect": rect, "center": ((rect[0] + rect[2]) / 2.0, (rect[1] + rect[3]) / 2.0)}
    if not path:
        return None
    known = set(path)
    my = sum(c[0] for c in path) / float(len(path))
    mx = sum(c[1] for c in path) / float(len(path))

    def branches(c):
        return sum(1 for d in ((0, 1), (1, 0), (0, -1), (-1, 0)) if S.passish(screen, c[0] + d[0], c[1] + d[1]))

    forks = [c for c in path if branches(c) >= 3]
    cell = min(forks or path, key=lambda c: ((c[0] - my) ** 2 + (c[1] - mx) ** 2, c))
    rect = (min(c[0] for c in known), min(c[1] for c in known), max(c[0] for c in known), max(c[1] for c in known))
    return {"kind": "path", "rect": rect, "cell": cell, "center": (float(cell[0]), float(cell[1]))}
