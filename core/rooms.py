"""rooms.c: rooms and mazes, finding a spot, entering and leaving rooms (spec 02 §2-§3; spec 08 §4.4)."""

from __future__ import annotations

from .const import (F_PASS, FLOOR, GOLD, ISBLIND, ISDARK, ISGONE, ISMANY, ISMAZE,
                    MAXROOMS, NUMCOLS, NUMLINES, PASSAGE, SEEMONST, isupper, step_ok)
from .state import Coord
from .chase import see_monst


GOLDGRP = 1


def do_rooms(g) -> None:
    from .new_level import rnd_room
    from .monsters import give_pack, new_monster, new_monster_thing, randmonster
    from .things import new_item

    rng = g.rng
    bsze_x = NUMCOLS // 3          # 26
    bsze_y = NUMLINES // 3         # 8
    for rp in g.rooms:
        rp.r_goldval = 0
        rp.r_nexits = 0
        rp.r_exit.clear()
        rp.r_flags = 0

    left_out = rng.rnd(4)
    for _ in range(left_out):
        g.rooms[rnd_room(g)].r_flags |= ISGONE

    for i in range(MAXROOMS):
        rp = g.rooms[i]
        top_x = (i % 3) * bsze_x + 1
        top_y = (i // 3) * bsze_y
        if rp.r_flags & ISGONE:
            while True:
                rp.r_pos.x = top_x + rng.rnd(bsze_x - 2) + 1
                rp.r_pos.y = top_y + rng.rnd(bsze_y - 2) + 1
                rp.r_max.x = -NUMCOLS
                rp.r_max.y = -NUMLINES
                if 0 < rp.r_pos.y < NUMLINES - 1:
                    break
            continue

        if rng.rnd(10) < g.level - 1:
            rp.r_flags |= ISDARK
            if rng.rnd(15) == 0:
                rp.r_flags = ISMAZE

        if rp.r_flags & ISMAZE:
            rp.r_max.x = bsze_x - 1
            rp.r_max.y = bsze_y - 1
            rp.r_pos.x = top_x
            if rp.r_pos.x == 1:
                rp.r_pos.x = 0
            rp.r_pos.y = top_y
            if rp.r_pos.y == 0:
                rp.r_pos.y += 1
                rp.r_max.y -= 1
        else:
            while True:
                rp.r_max.x = rng.rnd(bsze_x - 4) + 4
                rp.r_max.y = rng.rnd(bsze_y - 4) + 4
                rp.r_pos.x = top_x + rng.rnd(bsze_x - rp.r_max.x)
                rp.r_pos.y = top_y + rng.rnd(bsze_y - rp.r_max.y)
                if rp.r_pos.y != 0:
                    break
        draw_room(g, rp)

        # gold
        if rng.rnd(2) == 0 and (not g.amulet or g.level >= g.max_level):
            gold = new_item(g)
            gold.o_goldval = rp.r_goldval = rng.rnd(50 + 10 * g.level) + 2   # GOLDCALC
            find_floor(g, rp, rp.r_gold, 0, False)
            gold.o_pos.copy_from(rp.r_gold)
            g.set_chat(rp.r_gold.y, rp.r_gold.x, GOLD)
            gold.o_flags = ISMANY
            gold.o_group = GOLDGRP
            gold.o_type = GOLD
            g.lvl_obj.insert(0, gold)

        # monster in the room
        if rng.rnd(100) < (80 if rp.r_goldval > 0 else 25):
            tp = new_monster_thing(g)
            mp = Coord()
            find_floor(g, rp, mp, 0, True)
            new_monster(g, tp, randmonster(g, False), mp)
            give_pack(g, tp)


def draw_room(g, rp) -> None:
    if rp.r_flags & ISMAZE:
        do_maze(g, rp)
    else:
        vert(g, rp, rp.r_pos.x)
        vert(g, rp, rp.r_pos.x + rp.r_max.x - 1)
        horiz(g, rp, rp.r_pos.y)
        horiz(g, rp, rp.r_pos.y + rp.r_max.y - 1)
        for y in range(rp.r_pos.y + 1, rp.r_pos.y + rp.r_max.y - 1):
            for x in range(rp.r_pos.x + 1, rp.r_pos.x + rp.r_max.x - 1):
                g.set_chat(y, x, FLOOR)


def vert(g, rp, startx: int) -> None:
    for y in range(rp.r_pos.y + 1, rp.r_max.y + rp.r_pos.y - 1 + 1):
        g.set_chat(y, startx, "|")


def horiz(g, rp, starty: int) -> None:
    for x in range(rp.r_pos.x, rp.r_pos.x + rp.r_max.x - 1 + 1):
        g.set_chat(starty, x, "-")


class _Maze:
    __slots__ = ("Maxy", "Maxx", "Starty", "Startx")


def do_maze(g, rp) -> None:
    """Mazes (spec 02 §2.4). accnt_maze() is dead code and not implemented (Q-10, point 1)."""
    from .passages import putpass
    m = _Maze()
    m.Maxy = rp.r_max.y
    m.Maxx = rp.r_max.x
    m.Starty = rp.r_pos.y
    m.Startx = rp.r_pos.x
    starty = (g.rng.rnd(rp.r_max.y) // 2) * 2
    startx = (g.rng.rnd(rp.r_max.x) // 2) * 2
    putpass(g, Coord(starty + m.Starty, startx + m.Startx))
    _dig(g, m, starty, startx)


# del[4] = {{2,0},{-2,0},{0,2},{0,-2}} of dig(); coord is {x, y}: right, left, down, up
_DIG_DEL = ((0, 2), (0, -2), (2, 0), (-2, 0))     # (dy, dx)


def _dig(g, m: _Maze, y: int, x: int) -> None:
    """The recursion of dig(). Its depth never exceeds the number of maze cells (13x4=52), so plain Python
    recursion is used."""
    from .passages import putpass
    rng = g.rng
    nexty = nextx = 0
    while True:
        cnt = 0
        for dy, dx in _DIG_DEL:
            newy = y + dy
            newx = x + dx
            if newy < 0 or newy > m.Maxy or newx < 0 or newx > m.Maxx:
                continue
            if g.flat(newy + m.Starty, newx + m.Startx) & F_PASS:
                continue
            cnt += 1
            if rng.rnd(cnt) == 0:
                nexty = newy
                nextx = newx
        if cnt == 0:
            return
        pos = Coord()
        if nexty == y:
            pos.y = y + m.Starty
            if nextx - x < 0:
                pos.x = nextx + m.Startx + 1
            else:
                pos.x = nextx + m.Startx - 1
        else:
            pos.x = x + m.Startx
            if nexty - y < 0:
                pos.y = nexty + m.Starty + 1
            else:
                pos.y = nexty + m.Starty - 1
        putpass(g, pos)
        putpass(g, Coord(nexty + m.Starty, nextx + m.Startx))
        _dig(g, m, nexty, nextx)


def rnd_pos(g, rp, cp: Coord) -> None:
    cp.x = rp.r_pos.x + g.rng.rnd(rp.r_max.x - 2) + 1
    cp.y = rp.r_pos.y + g.rng.rnd(rp.r_max.y - 2) + 1


def find_floor(g, rp, cp: Coord, limit: int, monst: bool) -> bool:
    """Spec 02 §3.2. With rp None a room is drawn again on every attempt. On failure cp keeps the last coordinates."""
    from .new_level import rnd_room
    pickroom = rp is None
    compchar = "\0"
    if not pickroom:
        compchar = PASSAGE if (rp.r_flags & ISMAZE) else FLOOR
    cnt = limit
    while True:
        if limit:
            if cnt == 0:
                return False
            cnt -= 1
        if pickroom:
            rp = g.rooms[rnd_room(g)]
            compchar = PASSAGE if (rp.r_flags & ISMAZE) else FLOOR
        rnd_pos(g, rp, cp)
        i = g._idx(cp.y, cp.x)
        if monst:
            if g.p_monst[i] is None and step_ok(g.p_ch[i]):
                return True
        elif g.p_ch[i] == compchar:
            return True


def enter_room(g, cp: Coord) -> None:
    """Entering a room: set proom, wake-up checks, draw a lit room in full (spec 08 §4.4)."""
    rp = roomin(g, cp)
    g.proom = rp
    door_open(g, rp)
    p = g.player
    if not (rp.r_flags & ISDARK) and not (p.t_flags & ISBLIND):
        scr = g.screen
        for y in range(rp.r_pos.y, rp.r_max.y + rp.r_pos.y):
            for x in range(rp.r_pos.x, rp.r_max.x + rp.r_pos.x):
                tp = g.moat(y, x)
                ch = g.chat(y, x)
                if tp is None:
                    if scr.mvinch(y, x) != ch:
                        scr.mvaddch(y, x, ch)
                else:
                    tp.t_oldch = ch
                    if not see_monst(g, tp):
                        if p.t_flags & SEEMONST:
                            scr.mvaddch(y, x, tp.t_disguise, standout=True)
                        else:
                            scr.mvaddch(y, x, ch)
                    else:
                        scr.mvaddch(y, x, tp.t_disguise)


def leave_room(g, cp: Coord) -> None:
    """Leaving a room (spec 08 §4.4)."""
    from .const import DOOR, F_PNUM
    rp = g.proom
    if rp.r_flags & ISMAZE:
        return
    p = g.player
    if rp.r_flags & ISGONE:
        floor = PASSAGE
    elif not (rp.r_flags & ISDARK) or (p.t_flags & ISBLIND):
        floor = FLOOR
    else:
        floor = " "
    g.proom = g.passages[g.flat(cp.y, cp.x) & F_PNUM]
    scr = g.screen
    for y in range(rp.r_pos.y, rp.r_max.y + rp.r_pos.y):
        for x in range(rp.r_pos.x, rp.r_max.x + rp.r_pos.x):
            ch = scr.mvinch(y, x)
            if ch == FLOOR:
                if floor == " " and ch != " ":
                    scr.mvaddch(y, x, " ")
            elif isupper(ch):
                if p.t_flags & SEEMONST:
                    scr.mvaddch(y, x, ch, standout=True)
                    continue
                scr.mvaddch(y, x, DOOR if g.chat(y, x) == DOOR else floor)
    door_open(g, rp)


# Imported at the end of the module (keeps hot functions from running an import on every call; safe for cycles)
from .chase import roomin  # noqa: E402
from .move import door_open  # noqa: E402
