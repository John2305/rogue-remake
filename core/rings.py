"""rings.c: ring_on, ring_off, gethand, ring_eat (spec 06 §5). ring_num is in things.py."""

from __future__ import annotations

from .const import ESCAPE, LEFT, RIGHT, RING, R_ADDSTR, R_AGGR, R_DIGEST, R_SEEINVIS
from . import io
from .msgrec import R

# uses[] of rings.c ring_eat()
RING_USES = (1, 1, 1, -3, -5, 0, 0, -3, -3, 2, -2, 0, 1, 1)


def ring_on(g):
    """Generator: the 'P' command."""
    from .pack import get_item
    from .things import inv_name
    from .misc import is_current, chg_str, aggravate
    from .potions import invis_on
    obj = yield from get_item(g, "put on", RING)
    if obj is None:
        return
    if obj.o_type != RING:
        io.msgf(g, "ring.notring", terse=g.terse)
        return
    if is_current(g, obj):
        return
    if g.cur_ring[LEFT] is None and g.cur_ring[RIGHT] is None:
        ring = yield from gethand(g)
        if ring < 0:
            return
    elif g.cur_ring[LEFT] is None:
        ring = LEFT
    elif g.cur_ring[RIGHT] is None:
        ring = RIGHT
    else:
        io.msgf(g, "ring.two", terse=g.terse)
        return
    g.cur_ring[ring] = obj
    if obj.o_which == R_ADDSTR:
        chg_str(g, obj.o_arm)
    elif obj.o_which == R_SEEINVIS:
        invis_on(g)
    elif obj.o_which == R_AGGR:
        aggravate(g)
    if not g.terse:
        io.addmsg(g, "you are now wearing ")
    name = inv_name(g, obj, True)
    io.msg(g, "%s (%s)" % (name, obj.o_packch),
           R("ring.on", item=name.rec, letter=obj.o_packch, terse=g.terse))


def ring_off(g):
    """Generator: the 'R' command."""
    from .things import dropcheck, inv_name
    if g.cur_ring[LEFT] is None and g.cur_ring[RIGHT] is None:
        io.msgf(g, "ring.none", terse=g.terse)
        return
    elif g.cur_ring[LEFT] is None:
        ring = RIGHT
    elif g.cur_ring[RIGHT] is None:
        ring = LEFT
    else:
        ring = yield from gethand(g)
        if ring < 0:
            return
    g.mpos = 0
    obj = g.cur_ring[ring]
    if obj is None:
        io.msgf(g, "ring.nosuch")
        return
    if dropcheck(g, obj):
        io.msgf(g, "ring.off", item=inv_name(g, obj, True), letter=obj.o_packch)


def gethand(g):
    """Generator: returns LEFT / RIGHT / -1."""
    while True:
        io.msgf(g, "ring.hand", terse=g.terse)
        c = yield from io.readchar(g, "hand")
        if c == ESCAPE:
            return -1
        g.mpos = 0
        if c in ("l", "L"):
            return LEFT
        if c in ("r", "R"):
            return RIGHT
        io.msgf(g, "ring.lr", terse=g.terse)


def ring_eat(g, hand: int) -> int:
    ring = g.cur_ring[hand]
    if ring is None:
        return 0
    eat = RING_USES[ring.o_which]
    if eat < 0:
        eat = 1 if g.rng.rnd(-eat) == 0 else 0
    if ring.o_which == R_DIGEST:
        eat = -eat
    return eat
