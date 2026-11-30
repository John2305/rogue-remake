"""Inferring how to draw from the characters on the player's screen (used by scene32 / world32). Only PlayerView.screen
is read, so hallucination, detect magic, a disguised xeroc and so on always match the original screen. Door direction
and what lies under items / monsters are inferred from neighbouring characters (it only affects the drawing).
"""

from __future__ import annotations

ITEM_LIKE = set("!?:)]=/*,$")


def _at(screen, y: int, x: int) -> str:
    if 1 <= y <= 22 and 0 <= x < 80:
        row = screen[y]
        return row[x] if x < len(row) else " "
    return " "


def door_tile(screen, y: int, x: int) -> str:
    if _at(screen, y - 1, x) == "|" or _at(screen, y + 1, x) == "|":
        return "door_v"
    if _at(screen, y, x - 1) == "-" or _at(screen, y, x + 1) == "-":
        return "door_h"
    if _at(screen, y, x - 1) == "#" or _at(screen, y, x + 1) == "#":
        return "door_v"
    return "door_h"


def entity_bg(screen, y: int, x: int) -> str | None:
    """What base tile to draw under an item / monster / the player (the screen only shows their own character; what lies
    underneath cannot be seen, so it is inferred from the neighbours)."""
    u, d = _at(screen, y - 1, x), _at(screen, y + 1, x)
    l, r = _at(screen, y, x - 1), _at(screen, y, x + 1)
    if u == "|" and d == "|":
        return "door_v"
    if l == "-" and r == "-":
        return "door_h"
    n = (u, d, l, r)
    if any(c == "." for c in n):
        return "floor"
    if any(c == "#" for c in n):
        return "passage"
    # A neighbour is another item / monster (e.g. a pile of things): look at the diagonals
    diag = (_at(screen, y - 1, x - 1), _at(screen, y - 1, x + 1), _at(screen, y + 1, x - 1),
            _at(screen, y + 1, x + 1))
    if any(c == "." for c in diag):
        return "floor"
    return None
