"""chase.c: monster movement (runners, move_monst, relocate, do_chase, set_oldch, chase) and
"which room / can it be seen / what does it chase" (see_monst, runto, roomin, diag_ok, cansee, find_dest)
(spec 05 §2-§6)."""

from __future__ import annotations

from .const import (BOLT_LENGTH, DOOR, F_PASS, F_PNUM, FLOOR, ISBLIND, ISCANC, ISDARK, ISFLY,
                    ISGONE, ISGREED, ISHASTE, ISHELD, ISHUH, ISINVIS, ISRUN, ISSLOW, ISTARGET,
                    CANSEE, LAMPDIST, NUMCOLS, NUMLINES, PASSAGE, SCROLL, SEEMONST, S_SCARE,
                    step_ok)
from . import io, tables
from .daemon import register

DRAGONSHOT = 5


@register("runners")
def runners(g, arg: int = 0) -> None:
    """Let every awake monster act once (spec 05 §5).

    The original saves the next pointer while walking mlist. Monsters removed during their turn (burnt by
    dragon fire, etc.) are skipped as in the original; if the removed one is exactly the saved next (the
    original reads freed memory, UB), the remake continues with the next monster in the snapshot order that
    is still present (quirk Q-74).
    """
    order = list(g.mlist)
    for tp in order:
        if tp not in g.mlist:
            continue
        if not (tp.t_flags & ISHELD) and (tp.t_flags & ISRUN):
            orig_y, orig_x = tp.t_pos.y, tp.t_pos.x
            wastarget = bool(tp.t_flags & ISTARGET)
            if move_monst(g, tp) == -1:
                continue
            if (tp.t_flags & ISFLY) and dist_cp(g.hero, tp.t_pos) >= 3:
                move_monst(g, tp)
            if wastarget and not (orig_y == tp.t_pos.y and orig_x == tp.t_pos.x):
                tp.t_flags &= ~ISTARGET
                g.to_death = False
    if g.has_hit:
        io.endmsg(g)
        g.has_hit = False


def move_monst(g, tp) -> int:
    if not (tp.t_flags & ISSLOW) or tp.t_turn:
        if do_chase(g, tp) == -1:
            return -1
    if tp.t_flags & ISHASTE:
        if do_chase(g, tp) == -1:
            return -1
    tp.t_turn = not tp.t_turn
    return 0


def relocate(g, th, new_loc) -> None:
    """Move a monster to new_loc (spec 05 §5.4; Q-38)."""
    if not (new_loc.y == th.t_pos.y and new_loc.x == th.t_pos.x):
        g.screen.mvaddch(th.t_pos.y, th.t_pos.x, th.t_oldch)
        oroom_before = th.t_room
        th.t_room = roomin(g, new_loc)
        set_oldch(g, th, new_loc)
        oroom = oroom_before if g.options.fix_relocate_dest else th.t_room   # Q-38
        if g.moat(th.t_pos.y, th.t_pos.x) is th:
            g.set_moat(th.t_pos.y, th.t_pos.x, None)
        else:
            g.add_log("overlap", th.t_pos.tup(), "relocate: old square held another creature")
            g.set_moat(th.t_pos.y, th.t_pos.x, None)
        if oroom is not th.t_room:
            th.t_dest = find_dest(g, th)
        other = g.moat(new_loc.y, new_loc.x)
        if other is not None and other is not th:
            g.add_log("overlap", (new_loc.y, new_loc.x),
                      f"Q-37: {th.t_type} moved onto {other.t_type}")
        if new_loc.y == g.hero.y and new_loc.x == g.hero.x:
            g.add_log("overlap", (new_loc.y, new_loc.x), f"Q-37: {th.t_type} moved onto the hero")
        th.t_pos.y = new_loc.y
        th.t_pos.x = new_loc.x
        g.set_moat(new_loc.y, new_loc.x, th)
    if see_monst(g, th):
        g.screen.mvaddch(new_loc.y, new_loc.x, th.t_disguise)
    elif g.player.t_flags & SEEMONST:
        g.screen.mvaddch(new_loc.y, new_loc.x, th.t_type, standout=True)


def do_chase(g, th) -> int:
    """One chase step of a monster (spec 05 §5.1). Returns -1 when the monster has left."""
    hero = g.hero
    mindist = 32767
    stoprun = False
    rer = th.t_room
    if rer is None:                      # roomin() failed earlier (the original dereferences a null pointer)
        g.add_log("chase_no_room", th.t_pos.tup(), "do_chase: monster has no room")
        rer = roomin(g, th.t_pos)
        if rer is None:
            return 0
        th.t_room = rer
    if (th.t_flags & ISGREED) and rer.r_goldval == 0:
        th.t_dest = hero
    if th.t_dest is hero:
        ree = g.proom
    else:
        ree = roomin(g, th.t_dest)
    door = g.chat(th.t_pos.y, th.t_pos.x) == DOOR
    this = g.chase_this                  # static coord this (Q-40)
    while True:                          # label `over`
        if rer is not ree:
            for cp in rer.r_exit:
                curdist = dist_cp(th.t_dest, cp)
                if curdist < mindist:
                    this.copy_from(cp)
                    mindist = curdist
            if door:
                rer = g.passages[g.flat(th.t_pos.y, th.t_pos.x) & F_PNUM]
                door = False
                continue
        else:
            this.copy_from(th.t_dest)
            if (th.t_type == "D" and (th.t_pos.y == hero.y or th.t_pos.x == hero.x
                                      or abs(th.t_pos.y - hero.y) == abs(th.t_pos.x - hero.x))
                    and dist_cp(th.t_pos, hero) <= BOLT_LENGTH * BOLT_LENGTH
                    and not (th.t_flags & ISCANC) and g.rng.rnd(DRAGONSHOT) == 0):
                g.delta.y = sign(hero.y - th.t_pos.y)
                g.delta.x = sign(hero.x - th.t_pos.x)
                if g.has_hit:
                    io.endmsg(g)
                fire_bolt(g, th.t_pos, g.delta, "flame")
                g.running = False
                g.count = 0
                g.quiet = 0
                if g.to_death and not (th.t_flags & ISTARGET):
                    g.to_death = False
                    g.kamikaze = False
                return 0
        break
    if not chase(g, th, this):
        if this.y == hero.y and this.x == hero.x:
            return attack(g, th)
        elif this.y == th.t_dest.y and this.x == th.t_dest.x:
            for obj in g.lvl_obj:
                if th.t_dest is obj.o_pos:
                    g.lvl_obj.remove(obj)
                    th.t_pack.insert(0, obj)
                    g.set_chat(obj.o_pos.y, obj.o_pos.x,
                               PASSAGE if (th.t_room.r_flags & ISGONE) else FLOOR)
                    th.t_dest = find_dest(g, th)
                    break
            if th.t_type != "F":
                stoprun = True
    else:
        if th.t_type == "F":
            return 0
    relocate(g, th, g.ch_ret)
    if stoprun and th.t_pos.y == th.t_dest.y and th.t_pos.x == th.t_dest.x:
        th.t_flags &= ~ISRUN
    return 0


def set_oldch(g, tp, cp) -> None:
    if tp.t_pos.y == cp.y and tp.t_pos.x == cp.x:
        return
    sch = tp.t_oldch
    tp.t_oldch = g.screen.mvinch(cp.y, cp.x)
    if not (g.player.t_flags & ISBLIND):
        if (sch == FLOOR or tp.t_oldch == FLOOR) and tp.t_room is not None \
                and (tp.t_room.r_flags & ISDARK):
            tp.t_oldch = " "
        elif dist_cp(cp, g.hero) <= LAMPDIST and g.see_floor:
            tp.t_oldch = g.chat(cp.y, cp.x)


def chase(g, tp, ee) -> bool:
    """Pick the free neighbouring square closest to the target (spec 05 §5.2). The result is in g.ch_ret.
    Returns TRUE when the chase goes on (target not reached and the next step is not the player)."""
    rng = g.rng
    er = tp.t_pos
    ch_ret = g.ch_ret
    if (((tp.t_flags & ISHUH) and rng.rnd(5) != 0) or (tp.t_type == "P" and rng.rnd(5) == 0)
            or (tp.t_type == "B" and rng.rnd(2) == 0)):
        ch_ret.copy_from(rndmove(g, tp))
        curdist = dist_cp(ch_ret, ee)
        if rng.rnd(20) == 0:
            tp.t_flags &= ~ISHUH
    else:
        curdist = dist_cp(er, ee)
        ch_ret.copy_from(er)
        plcnt = 1
        ey = er.y + 1
        if ey >= NUMLINES - 1:
            ey = NUMLINES - 2
        ex = er.x + 1
        if ex >= NUMCOLS:
            ex = NUMCOLS - 1
        tryp = Coord()
        for x in range(er.x - 1, ex + 1):
            if x < 0:
                continue
            tryp.x = x
            for y in range(er.y - 1, ey + 1):
                tryp.y = y
                if not diag_ok(g, er, tryp):
                    continue
                ch = g.winat(y, x)
                if step_ok(ch):
                    if ch == SCROLL:
                        found = None
                        for obj in g.lvl_obj:
                            if y == obj.o_pos.y and x == obj.o_pos.x:
                                found = obj
                                break
                        if found is not None and found.o_which == S_SCARE:
                            continue
                    m = g.moat(y, x)
                    if m is not None and m.t_type == "X":
                        continue
                    thisdist = dist(y, x, ee.y, ee.x)
                    if thisdist < curdist:
                        plcnt = 1
                        ch_ret.copy_from(tryp)
                        curdist = thisdist
                    elif thisdist == curdist:
                        plcnt += 1
                        if rng.rnd(plcnt) == 0:
                            ch_ret.copy_from(tryp)
                            curdist = thisdist
    return curdist != 0 and not (ch_ret.y == g.hero.y and ch_ret.x == g.hero.x)


def diag_ok(g, sp, ep) -> bool:
    """Whether a diagonal step is allowed (false when out of bounds)."""
    if ep.x < 0 or ep.x >= 80 or ep.y <= 0 or ep.y >= 23:
        return False
    if ep.x == sp.x or ep.y == sp.y:
        return True
    return step_ok(g.chat(ep.y, sp.x)) and step_ok(g.chat(sp.y, ep.x))


def dist(y1: int, x1: int, y2: int, x2: int) -> int:
    """Squared distance."""
    return (x2 - x1) * (x2 - x1) + (y2 - y1) * (y2 - y1)


def dist_cp(c1, c2) -> int:
    return dist(c1.y, c1.x, c2.y, c2.x)


def roomin(g, cp):
    """Return the room or passage containing cp; if there is none, show 'in some bizarre place' and return None.

    Note the upper bounds use <= (quirk Q-16, as in the original).
    """
    fp = g.flat(cp.y, cp.x)
    if fp & F_PASS:
        return g.passages[fp & F_PNUM]
    for rp in g.rooms:
        if (cp.x <= rp.r_pos.x + rp.r_max.x and rp.r_pos.x <= cp.x
                and cp.y <= rp.r_pos.y + rp.r_max.y and rp.r_pos.y <= cp.y):
            return rp
    io.msgf(g, "bizarre", y=cp.y, x=cp.x)
    g.add_log("bizarre_place", (cp.y, cp.x), "roomin() found no room")
    return None


def see_monst(g, mp) -> bool:
    p = g.player
    if p.t_flags & ISBLIND:
        return False
    if (mp.t_flags & ISINVIS) and not (p.t_flags & CANSEE):
        return False
    y, x = mp.t_pos.y, mp.t_pos.x
    hero = g.hero
    if dist(y, x, hero.y, hero.x) < LAMPDIST:
        if (y != hero.y and x != hero.x
                and not step_ok(g.chat(y, hero.x)) and not step_ok(g.chat(hero.y, x))):
            return False
        return True
    if mp.t_room is not g.proom:
        return False
    # Original: return !(mp->t_room->r_flags & ISDARK); the original crashes on an empty t_room, here: not seen
    if mp.t_room is None:
        return False
    return not (mp.t_room.r_flags & ISDARK)


def cansee(g, y: int, x: int) -> bool:
    if g.player.t_flags & ISBLIND:
        return False
    hero = g.hero
    if dist(y, x, hero.y, hero.x) < LAMPDIST:
        if g.flat(y, x) & F_PASS:
            if (y != hero.y and x != hero.x
                    and not step_ok(g.chat(y, hero.x)) and not step_ok(g.chat(hero.y, x))):
                return False
        return True
    rer = roomin(g, Coord(y, x))
    return rer is g.proom and rer is not None and not (rer.r_flags & ISDARK)


def runto(g, runner) -> None:
    """Wake the monster at runner and make it chase (its target is chosen by find_dest)."""
    tp = g.moat(runner.y, runner.x)
    if tp is None:                       # the original (non-MASTER build) dereferences a null pointer
        g.add_log("runto_no_monster", (runner.y, runner.x), "runto() found no monster")
        return
    tp.t_flags |= ISRUN
    tp.t_flags &= ~ISHELD
    tp.t_dest = find_dest(g, tp)


def find_dest(g, tp):
    """Return the coordinate object the monster chases (the player's position or some item's o_pos).

    Note the inner loop overwrites tp (quirk Q-39, implemented literally as in the original).
    """
    prob = tables.MONSTERS[ord(tp.t_type) - ord("A")].carry
    if prob <= 0 or tp.t_room is g.proom or see_monst(g, tp):
        return g.hero
    for obj in g.lvl_obj:
        if obj.o_type == SCROLL and obj.o_which == S_SCARE:
            continue
        if roomin(g, obj.o_pos) is tp.t_room and g.rng.rnd(100) < prob:
            found = None
            for m in g.mlist:
                if m.t_dest is obj.o_pos:
                    found = m
                    break
            if found is None:
                return obj.o_pos
            tp = found                   # Q-39: variable reuse; later comparisons use this monster's room
    return g.hero


# Imported at the end of the module (keeps hot functions from running an import on every call; safe for cycles)
from .fight import attack  # noqa: E402
from .misc import sign  # noqa: E402
from .sticks import fire_bolt  # noqa: E402
from .move import rndmove  # noqa: E402
from .state import Coord  # noqa: E402
