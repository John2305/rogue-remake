"""move.c: do_run, do_move, turn_ok, turnref, door_open, be_trapped, rndmove, rust_armor
(spec 08 §3; spec 02 §6.3)."""

from __future__ import annotations

from .const import (ARROW, BEARTIME, DOOR, FLOOR, F_PASS, F_REAL, F_SEEN, F_TMASK, ISBLIND,
                    ISGONE, ISHELD, ISHUH, ISLEVIT, ISPROT, ISRUN, LEATHER, ARMOR, NUMCOLS,
                    NUMLINES, PASSAGE, R_SUSTARM, R_SUSTSTR, SCROLL, SLEEPTIME, STAIRS, S_SCARE,
                    TRAP, T_ARROW, T_BEAR, T_DART, T_DOOR, T_MYST, T_RUST, T_SLEEP, T_TELEP,
                    VS_POISON, isupper, step_ok)
from .state import Coord
from . import io, tables
from .msgrec import word


def do_run(g, ch: str) -> None:
    g.running = True
    g.after = False
    g.runch = ch


def do_move(g, dy: int, dx: int) -> None:
    """Spec 08 §3.1."""
    g.firstmove = False
    if g.no_move:
        g.no_move -= 1
        io.msgf(g, "move.stuck")
        return
    p = g.player
    hero = g.hero
    nh = g.nh
    if (p.t_flags & ISHUH) and g.rng.rnd(5) != 0:
        nh.copy_from(rndmove(g, p))
        if nh.same(hero):
            g.after = False
            g.running = False
            g.to_death = False
            return
    else:
        nh.y = hero.y + dy
        nh.x = hero.x + dx
    while True:                                     # label `over`
        oob = nh.x < 0 or nh.x >= NUMCOLS or nh.y <= 0 or nh.y >= NUMLINES - 1
        if not oob:
            if not diag_ok(g, hero, nh):
                g.after = False
                g.running = False
                return
            if g.running and hero.same(nh):
                g.after = g.running = False
            fl = g.flat(nh.y, nh.x)
            ch = g.winat(nh.y, nh.x)
            if not (fl & F_REAL) and ch == FLOOR:
                if not (p.t_flags & ISLEVIT):
                    ch = TRAP
                    g.set_chat(nh.y, nh.x, TRAP)
                    g.set_flat(nh.y, nh.x, fl | F_REAL)
            elif (p.t_flags & ISHELD) and ch != "F":
                io.msgf(g, "move.held")
                return
        if oob or ch in (" ", "|", "-"):
            # hit_bound
            if g.passgo and g.running and (g.proom.r_flags & ISGONE) and not (p.t_flags & ISBLIND):
                turned = False
                if g.runch in ("h", "l"):
                    b1 = hero.y != 1 and turn_ok(g, hero.y - 1, hero.x)
                    b2 = hero.y != NUMLINES - 2 and turn_ok(g, hero.y + 1, hero.x)
                    if b1 != b2:
                        if b1:
                            g.runch = "k"
                            dy = -1
                        else:
                            g.runch = "j"
                            dy = 1
                        dx = 0
                        turned = True
                elif g.runch in ("j", "k"):
                    b1 = hero.x != 0 and turn_ok(g, hero.y, hero.x - 1)
                    b2 = hero.x != NUMCOLS - 1 and turn_ok(g, hero.y, hero.x + 1)
                    if b1 != b2:
                        if b1:
                            g.runch = "h"
                            dx = -1
                        else:
                            g.runch = "l"
                            dx = 1
                        dy = 0
                        turned = True
                if turned:
                    turnref(g)
                    nh.y = hero.y + dy
                    nh.x = hero.x + dx
                    continue
            g.running = False
            g.after = False
            return
        break

    if ch == DOOR:
        g.running = False
        if g.flat(hero.y, hero.x) & F_PASS:
            enter_room(g, nh)
    elif ch == TRAP:
        tr = be_trapped(g, nh)
        if tr == T_DOOR or tr == T_TELEP:
            return
    elif ch == PASSAGE:
        g.proom = roomin(g, hero)                   # the position before moving (Q-67)
    elif ch == FLOOR:
        if not (fl & F_REAL):
            be_trapped(g, hero)
    else:
        if ch == STAIRS:
            g.seenstairs = True
        g.running = False
        if isupper(ch) or g.moat(nh.y, nh.x) is not None:
            fight(g, nh, g.cur_weapon, False)
            return
        if ch != STAIRS:
            g.take = ch
    # move_stuff:
    g.screen.mvaddch(hero.y, hero.x, floor_at(g))
    if (fl & F_PASS) and g.chat(g.oldpos.y, g.oldpos.x) == DOOR:
        leave_room(g, nh)
    hero.copy_from(nh)


def turn_ok(g, y: int, x: int) -> bool:
    i = g._idx(y, x)
    return g.p_ch[i] == DOOR or (g.p_flags[i] & (F_REAL | F_PASS)) == (F_REAL | F_PASS)


def turnref(g) -> None:
    i = g._idx(g.hero.y, g.hero.x)
    if not (g.p_flags[i] & F_SEEN):
        g.p_flags[i] |= F_SEEN


def door_open(g, rp) -> None:
    """Wake-up check for every cell inside the room (walls included) that shows a capital letter (spec 05 §2.2)."""
    from .const import ISGONE as _G
    if not (rp.r_flags & _G):
        for y in range(rp.r_pos.y, rp.r_pos.y + rp.r_max.y):
            for x in range(rp.r_pos.x, rp.r_pos.x + rp.r_max.x):
                if isupper(g.winat(y, x)):
                    wake_monster(g, y, x)


_MYST = (
    "you are suddenly in a parallel dimension",
    "the light in here suddenly seems %s",
    "you feel a sting in the side of your neck",
    "multi-colored lines swirl around you, then fade",
    "a %s light flashes in your eyes",
    "a spike shoots past your ear!",
    "%s sparks dance across your armor",
    "you suddenly feel very thirsty",
    "you feel time speed up suddenly",
    "time now seems to be going slower",
    "you pack turns %s!",
)


def be_trapped(g, tc) -> int:
    """Stepping on a trap (spec 02 §6.3)."""
    p = g.player
    if p.t_flags & ISLEVIT:
        return T_RUST
    g.running = False
    g.count = 0
    i = g._idx(tc.y, tc.x)
    g.p_ch[i] = TRAP
    tr = g.p_flags[i] & F_TMASK
    g.p_flags[i] |= F_SEEN
    ps = g.pstats
    if tr == T_DOOR:
        g.level += 1
        new_level(g)
        io.msgf(g, "trap.door")
    elif tr == T_BEAR:
        g.no_move += BEARTIME
        io.msgf(g, "trap.bear")
    elif tr == T_MYST:
        k = g.ui_rng.rnd(11)                         # Q-02: interface generator
        s = _MYST[k]
        if "%s" in s:
            color = word("color", tables.RAINBOW[g.ui_rng.rnd(len(tables.RAINBOW))])
            io.msgf(g, "trap.myst.%d" % k, color=color)
        else:
            io.msgf(g, "trap.myst.%d" % k)
    elif tr == T_SLEEP:
        g.no_command += SLEEPTIME
        p.t_flags &= ~ISRUN
        io.msgf(g, "trap.sleep")
    elif tr == T_ARROW:
        if swing(g, ps.s_lvl - 1, ps.s_arm, 1):
            ps.s_hpt -= g.rng.roll(1, 6)
            if ps.s_hpt <= 0:
                io.msgf(g, "trap.arrow.kill")
                death(g, "a")
            else:
                io.msgf(g, "trap.arrow.hit")
        else:
            arrow = new_item(g)
            init_weapon(g, arrow, ARROW)
            arrow.o_count = 1
            arrow.o_pos.copy_from(g.hero)
            fall(g, arrow, False)
            io.msgf(g, "trap.arrow.miss")
    elif tr == T_TELEP:
        teleport(g)
        g.screen.mvaddch(tc.y, tc.x, TRAP)
    elif tr == T_DART:
        if not swing(g, ps.s_lvl + 1, ps.s_arm, 1):
            io.msgf(g, "trap.dart.miss")
        else:
            ps.s_hpt -= g.rng.roll(1, 4)
            if ps.s_hpt <= 0:
                io.msgf(g, "trap.dart.kill")
                death(g, "d")
            if not g.iswearing(R_SUSTSTR) and not save(g, VS_POISON):
                chg_str(g, -1)
            io.msgf(g, "trap.dart.hit")
    elif tr == T_RUST:
        io.msgf(g, "trap.rust")
        rust_armor(g, g.cur_armor)
    io.flush_type(g)
    return tr


def rndmove(g, who) -> Coord:
    """A random step while confused. Returns a new Coord (the original returns the address of a static coord,
    which callers copy immediately)."""
    pos = who.t_pos
    y = pos.y + g.rng.rnd(3) - 1
    x = pos.x + g.rng.rnd(3) - 1
    ret = Coord(y, x)
    if y == pos.y and x == pos.x:
        return ret
    if not diag_ok(g, pos, ret):
        return pos.copy()
    ch = g.winat(y, x)
    if not step_ok(ch):
        return pos.copy()
    if ch == SCROLL:
        for obj in g.lvl_obj:
            if y == obj.o_pos.y and x == obj.o_pos.x:
                if obj.o_which == S_SCARE:
                    return pos.copy()
                break
    return ret


def rust_armor(g, arm) -> None:
    if arm is None or arm.o_type != ARMOR or arm.o_which == LEATHER or arm.o_arm >= 9:
        return
    if (arm.o_flags & ISPROT) or g.iswearing(R_SUSTARM):
        if not g.to_death:
            io.msgf(g, "rust.vanish")
    else:
        arm.o_arm += 1
        io.msgf(g, "rust.weaker", terse=g.terse)


# Imported at the end of the module (keeps hot functions from running an import on every call; safe for cycles)
from .chase import diag_ok, roomin  # noqa: E402
from .rooms import enter_room, leave_room  # noqa: E402
from .misc import floor_at  # noqa: E402
from .fight import fight  # noqa: E402
from .monsters import wake_monster  # noqa: E402
from .new_level import new_level  # noqa: E402
from .fight import swing  # noqa: E402
from .things import new_item  # noqa: E402
from .weapons import init_weapon, fall  # noqa: E402
from .wizard import teleport  # noqa: E402
from .misc import chg_str  # noqa: E402
from .monsters import save  # noqa: E402
from .rip import death  # noqa: E402
from .chase import diag_ok  # noqa: E402
