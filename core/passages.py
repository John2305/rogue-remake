"""passages.c: passages, doors, passage numbering (spec 02 §4)."""

from __future__ import annotations

from .const import (DOOR, F_PASS, F_PNUM, F_REAL, ISGONE, ISMAZE, MAXEXITS, MAXPASS,
                    MAXROOMS, NUMCOLS, NUMLINES, PASSAGE)
from .state import Coord

# neighbours in the 3x3 grid, rdes[i].conn[]
_CONN = (
    (0, 1, 0, 1, 0, 0, 0, 0, 0),
    (1, 0, 1, 0, 1, 0, 0, 0, 0),
    (0, 1, 0, 0, 0, 1, 0, 0, 0),
    (1, 0, 0, 0, 1, 0, 1, 0, 0),
    (0, 1, 0, 1, 0, 1, 0, 1, 0),
    (0, 0, 1, 0, 1, 0, 0, 0, 1),
    (0, 0, 0, 1, 0, 0, 0, 1, 0),
    (0, 0, 0, 0, 1, 0, 1, 0, 1),
    (0, 0, 0, 0, 0, 1, 0, 1, 0),
)


def do_passages(g) -> None:
    rng = g.rng
    isconn = [[False] * MAXROOMS for _ in range(MAXROOMS)]
    ingraph = [False] * MAXROOMS
    r2 = None

    roomcount = 1
    r1 = rng.rnd(MAXROOMS)
    ingraph[r1] = True
    while True:
        j = 0
        for i in range(MAXROOMS):
            if _CONN[r1][i] and not ingraph[i]:
                j += 1
                if rng.rnd(j) == 0:
                    r2 = i
        if j == 0:
            while True:
                r1 = rng.rnd(MAXROOMS)
                if ingraph[r1]:
                    break
        else:
            ingraph[r2] = True
            conn(g, r1, r2)
            isconn[r1][r2] = True
            isconn[r2][r1] = True
            roomcount += 1
        if not roomcount < MAXROOMS:
            break

    roomcount = rng.rnd(5)
    while roomcount > 0:
        r1 = rng.rnd(MAXROOMS)
        j = 0
        for i in range(MAXROOMS):
            if _CONN[r1][i] and not isconn[r1][i]:
                j += 1
                if rng.rnd(j) == 0:
                    r2 = i
        if j != 0:
            conn(g, r1, r2)
            isconn[r1][r2] = True
            isconn[r2][r1] = True
        roomcount -= 1
    passnum(g)


def _pick_maze_x(g, rp, row: int) -> int | None:
    """Helper for Q-10(3) (the spec has to decide): whether the maze start's row has a passage cell within the usual range."""
    for x in range(rp.r_pos.x + 1, rp.r_pos.x + rp.r_max.x - 2 + 1):
        if g.flat(row, x) & F_PASS:
            return x
    return None


def conn(g, r1: int, r2: int) -> None:
    rng = g.rng
    if r1 < r2:
        rm = r1
        direc = "r" if r1 + 1 == r2 else "d"
    else:
        rm = r2
        direc = "r" if r2 + 1 == r1 else "d"
    rpf = g.rooms[rm]
    spos = Coord()
    epos = Coord()
    if direc == "d":
        rpt = g.rooms[rm + 3]
        del_y, del_x = 1, 0
        spos.copy_from(rpf.r_pos)
        epos.copy_from(rpt.r_pos)
        if not (rpf.r_flags & ISGONE):
            row = rpf.r_pos.y + rpf.r_max.y - 1
            # Q-10(3): if the maze start's row has no passage cell within offsets 1..r_max.x-2, pick from the whole row (offsets 0..r_max.x-1)
            wide = (rpf.r_flags & ISMAZE) and _pick_maze_x(g, rpf, row) is None
            while True:
                if wide:
                    spos.x = rpf.r_pos.x + rng.rnd(rpf.r_max.x)
                else:
                    spos.x = rpf.r_pos.x + rng.rnd(rpf.r_max.x - 2) + 1
                spos.y = row
                if not ((rpf.r_flags & ISMAZE) and not (g.flat(spos.y, spos.x) & F_PASS)):
                    break
        if not (rpt.r_flags & ISGONE):
            while True:
                epos.x = rpt.r_pos.x + rng.rnd(rpt.r_max.x - 2) + 1
                if not ((rpt.r_flags & ISMAZE) and not (g.flat(epos.y, epos.x) & F_PASS)):
                    break
        distance = abs(spos.y - epos.y) - 1
        turn_dy, turn_dx = 0, (1 if spos.x < epos.x else -1)
        turn_distance = abs(spos.x - epos.x)
    else:
        rpt = g.rooms[rm + 1]
        del_y, del_x = 0, 1
        spos.copy_from(rpf.r_pos)
        epos.copy_from(rpt.r_pos)
        if not (rpf.r_flags & ISGONE):
            while True:
                spos.x = rpf.r_pos.x + rpf.r_max.x - 1
                spos.y = rpf.r_pos.y + rng.rnd(rpf.r_max.y - 2) + 1
                if not ((rpf.r_flags & ISMAZE) and not (g.flat(spos.y, spos.x) & F_PASS)):
                    break
        if not (rpt.r_flags & ISGONE):
            while True:
                epos.y = rpt.r_pos.y + rng.rnd(rpt.r_max.y - 2) + 1
                if not ((rpt.r_flags & ISMAZE) and not (g.flat(epos.y, epos.x) & F_PASS)):
                    break
        distance = abs(spos.x - epos.x) - 1
        turn_dy, turn_dx = (1 if spos.y < epos.y else -1), 0
        turn_distance = abs(spos.y - epos.y)

    turn_spot = rng.rnd(distance - 1) + 1

    if not (rpf.r_flags & ISGONE):
        door(g, rpf, spos)
    else:
        putpass(g, spos)
    if not (rpt.r_flags & ISGONE):
        door(g, rpt, epos)
    else:
        putpass(g, epos)

    curr = spos.copy()
    while distance > 0:
        curr.x += del_x
        curr.y += del_y
        if distance == turn_spot:
            while turn_distance > 0:
                turn_distance -= 1
                putpass(g, curr)
                curr.x += turn_dx
                curr.y += turn_dy
        putpass(g, curr)
        distance -= 1
    curr.x += del_x
    curr.y += del_y
    if not curr.same(epos):
        from . import io
        io.msgf(g, "connectivity")
        g.add_log("connectivity", (curr.y, curr.x), "conn() did not reach epos")


def putpass(g, cp: Coord) -> None:
    i = g._idx(cp.y, cp.x)
    g.p_flags[i] |= F_PASS
    if g.rng.rnd(10) + 1 < g.level and g.rng.rnd(40) == 0:
        g.p_flags[i] &= ~F_REAL & 0xFF
    else:
        g.p_ch[i] = PASSAGE


def _add_exit(g, rm, y: int, x: int) -> None:
    if rm.r_nexits >= MAXEXITS:
        # Writing past r_exit[12] (UB in the original). The remake appends as usual and logs it (quirk Q-68).
        g.add_log("exit_overflow", (y, x), f"{rm!r} r_nexits would exceed {MAXEXITS}")
    rm.r_exit.append(Coord(y, x))
    rm.r_nexits += 1


def door(g, rm, cp: Coord) -> None:
    _add_exit(g, rm, cp.y, cp.x)
    if rm.r_flags & ISMAZE:
        return
    i = g._idx(cp.y, cp.x)
    if g.rng.rnd(10) + 1 < g.level and g.rng.rnd(5) == 0:
        if cp.y == rm.r_pos.y or cp.y == rm.r_pos.y + rm.r_max.y - 1:
            g.p_ch[i] = "-"
        else:
            g.p_ch[i] = "|"
        g.p_flags[i] &= ~F_REAL & 0xFF
    else:
        g.p_ch[i] = DOOR


def passnum(g) -> None:
    g._pnum = 0
    g._newpnum = False
    for rp in g.passages:
        rp.r_nexits = 0
        rp.r_exit.clear()
    for rp in g.rooms:
        for i in range(rp.r_nexits):
            g._newpnum = True
            ex = rp.r_exit[i]
            numpass(g, ex.y, ex.x)


def numpass(g, y: int, x: int) -> None:
    """Number cells by 4-connected flood fill. Recursion is simulated with an explicit stack: the checks happen
    when a cell is popped, matching when the recursive call would run, and neighbours are handled in the order
    down, up, right, left (pushed in reverse)."""
    stack = [(y, x)]
    while stack:
        y, x = stack.pop()
        if x >= NUMCOLS or x < 0 or y >= NUMLINES or y <= 0:
            continue
        i = y * NUMCOLS + x
        fp = g.p_flags[i]
        if fp & F_PNUM:
            continue
        if g._newpnum:
            g._pnum += 1
            g._newpnum = False
        ch = g.p_ch[i]
        if ch == DOOR or (not (fp & F_REAL) and ch in ("|", "-")):
            _add_exit(g, g.passages[g._pnum], y, x)
        elif not (fp & F_PASS):
            continue
        g.p_flags[i] = fp | g._pnum
        stack.append((y, x - 1))
        stack.append((y, x + 1))
        stack.append((y - 1, x))
        stack.append((y + 1, x))
