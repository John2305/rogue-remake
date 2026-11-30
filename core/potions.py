"""potions.c: quaff, is_magic, invis_on, turn_see, seen_stairs, raise_level, do_pot (spec 06 §3)."""

from __future__ import annotations

from .const import (AFTER, ARMOR, AMULET, BEFORE, CANSEE, HEALTIME, HUHDURATION, ISBLIND,
                    ISHALU, ISHUH, ISINVIS, ISLEVIT, ISPROT, ISRUN, LEFT, MAGIC, POTION, RIGHT,
                    RING, R_ADDSTR, R_SEEINVIS, R_SUSTSTR, SCROLL, SEEDURATION, SEEMONST, STAIRS,
                    STICK, WEAPON, P_BLIND, P_CONFUSE, P_HASTE, P_HEALING, P_LEVIT, P_LSD,
                    P_MFIND, P_POISON, P_RAISE, P_RESTORE, P_SEEINVIS, P_STRENGTH, P_TFIND,
                    P_XHEAL)
from . import daemon, io, tables
from .msgrec import R, word
from .chase import see_monst

# p_actions[]: (flag, end function, duration, message while hallucinating, normal message); None means "use prbuf"
P_ACTIONS = {
    P_CONFUSE: (ISHUH, "unconfuse", HUHDURATION, "what a tripy feeling!",
                "wait, what's going on here. Huh? What? Who?"),
    P_LSD: (ISHALU, "come_down", SEEDURATION, "Oh, wow!  Everything seems so cosmic!",
            "Oh, wow!  Everything seems so cosmic!"),
    P_SEEINVIS: (CANSEE, "unsee", SEEDURATION, None, None),
    P_BLIND: (ISBLIND, "sight", SEEDURATION, "oh, bummer!  Everything is dark!  Help!",
              "a cloak of darkness falls around you"),
    P_LEVIT: (ISLEVIT, "land", HEALTIME, "oh, wow!  You're floating in the air!",
              "you start to float in the air"),
}


P_MSG_IDS = {P_CONFUSE: "pot.confuse", P_LSD: "pot.lsd", P_BLIND: "pot.blind",
             P_LEVIT: "pot.levit"}


def quaff(g):
    """Generator: the 'q' command (spec 06 §3.2)."""
    from .pack import get_item, leave_pack
    from .misc import add_haste, add_str, call_it, chg_str, choose_str
    from .daemons import come_down, sight
    obj = yield from get_item(g, "quaff", POTION)
    if obj is None:
        return
    if obj.o_type != POTION:
        io.msgf(g, "quaff.bad", terse=g.terse)
        return
    if obj is g.cur_weapon:
        g.cur_weapon = None
    p = g.player
    ps = g.pstats
    trip = bool(p.t_flags & ISHALU)
    leave_pack(g, obj, False, False)
    w = obj.o_which
    if w == P_CONFUSE:
        do_pot(g, P_CONFUSE, not trip)
    elif w == P_POISON:
        g.pot_info[P_POISON].oi_know = True
        if g.iswearing(R_SUSTSTR):
            io.msgf(g, "pot.poison.sust")
        else:
            chg_str(g, -(g.rng.rnd(3) + 1))
            io.msgf(g, "pot.poison")
            come_down(g)
    elif w == P_HEALING:
        g.pot_info[P_HEALING].oi_know = True
        ps.s_hpt += g.rng.roll(ps.s_lvl, 4)
        if ps.s_hpt > ps.s_maxhp:
            ps.s_maxhp += 1
            ps.s_hpt = ps.s_maxhp
        sight(g)
        io.msgf(g, "pot.heal")
    elif w == P_STRENGTH:
        g.pot_info[P_STRENGTH].oi_know = True
        chg_str(g, 1)
        io.msgf(g, "pot.strength")
    elif w == P_MFIND:
        p.t_flags |= SEEMONST
        if g.options.fix_mfind and daemon.find_slot(g, "turn_see") is not None:
            daemon.lengthen(g, "turn_see", HUHDURATION)          # Q-23 fix switch: extend
        else:
            daemon.fuse(g, "turn_see", 1, HUHDURATION, AFTER)
        if not turn_see(g, False):
            io.msgf(g, choose_str(g, "pot.nothing.halu", "pot.nothing"))
        elif g.options.fix_mfind:
            g.pot_info[P_MFIND].oi_know = True                  # Q-23 fix switch: identified once it showed monsters
    elif w == P_TFIND:
        show = False
        marks = []
        if g.lvl_obj:
            for tp in g.lvl_obj:
                if is_magic(tp):
                    show = True
                    marks.append((tp.o_pos.y, tp.o_pos.x))
                    g.pot_info[P_TFIND].oi_know = True
            for mp in g.mlist:
                for tp in mp.t_pack:
                    if is_magic(tp):
                        show = True
                        marks.append((mp.t_pos.y, mp.t_pos.x))
        if show:
            g.pot_info[P_TFIND].oi_know = True
            yield from show_win(g, "You sense the presence of magic on this level.--More--",
                                marks, MAGIC, R("pot.magic"))
        else:
            io.msgf(g, choose_str(g, "pot.nothing.halu", "pot.nothing"))
    elif w == P_LSD:
        if not trip:
            if p.t_flags & SEEMONST:
                turn_see(g, False)
            daemon.start_daemon(g, "visuals", 0, BEFORE)
            g.seenstairs = seen_stairs(g)
        do_pot(g, P_LSD, True)
    elif w == P_SEEINVIS:
        g.prbuf = "this potion tastes like %s juice" % g.fruit
        show = bool(p.t_flags & CANSEE)
        if g.options.fix_seeinvis and show and daemon.find_slot(g, "unsee") is None:
            # Q-24 fix switch: quaffing while wearing the ring still registers the potion's own duration
            show = False
            p.t_flags &= ~CANSEE
        do_pot(g, P_SEEINVIS, False)
        if not show:
            invis_on(g)
        sight(g)
    elif w == P_RAISE:
        g.pot_info[P_RAISE].oi_know = True
        io.msgf(g, "pot.raise")
        raise_level(g)
    elif w == P_XHEAL:
        g.pot_info[P_XHEAL].oi_know = True
        ps.s_hpt += g.rng.roll(ps.s_lvl, 8)
        if ps.s_hpt > ps.s_maxhp:
            if ps.s_hpt > ps.s_maxhp + ps.s_lvl + 1:
                ps.s_maxhp += 1
            ps.s_maxhp += 1
            ps.s_hpt = ps.s_maxhp
        sight(g)
        come_down(g)
        io.msgf(g, "pot.xheal")
    elif w == P_HASTE:
        g.pot_info[P_HASTE].oi_know = True
        g.after = False
        if add_haste(g, True):
            io.msgf(g, "pot.haste")
    elif w == P_RESTORE:
        if g.isring(LEFT, R_ADDSTR):
            ps.s_str = add_str(ps.s_str, -g.cur_ring[LEFT].o_arm)
        if g.isring(RIGHT, R_ADDSTR):
            ps.s_str = add_str(ps.s_str, -g.cur_ring[RIGHT].o_arm)
        if ps.s_str < g.max_stats.s_str:
            ps.s_str = g.max_stats.s_str
        if g.isring(LEFT, R_ADDSTR):
            ps.s_str = add_str(ps.s_str, g.cur_ring[LEFT].o_arm)
        if g.isring(RIGHT, R_ADDSTR):
            ps.s_str = add_str(ps.s_str, g.cur_ring[RIGHT].o_arm)
        io.msgf(g, "pot.restore")
    elif w == P_BLIND:
        do_pot(g, P_BLIND, True)
    elif w == P_LEVIT:
        do_pot(g, P_LEVIT, True)
    io.status(g)
    yield from call_it(g, g.pot_info[obj.o_which])


def show_win(g, message: str, marks, ch: str, rec=None):
    """Generator: io.c show_win(), showing message (row 0) and some marks on an overlay and waiting for space."""
    rows = [list(" " * 80) for _ in range(24)]
    for y, x in marks:
        if 0 <= y < 24 and 0 <= x < 80:
            rows[y][x] = ch
    line0 = message[:80]
    rows[0][:len(line0)] = list(line0)
    lines = ["".join(r) for r in rows]
    yield from io.wait_for(g, " ", "more", lines=lines, line_records=[rec] + [None] * 23)


def is_magic(obj) -> bool:
    t = obj.o_type
    if t == ARMOR:
        return bool((obj.o_flags & ISPROT) or obj.o_arm != tables.A_CLASS[obj.o_which])
    if t == WEAPON:
        return obj.o_hplus != 0 or obj.o_dplus != 0
    return t in (POTION, SCROLL, STICK, RING, AMULET)


def invis_on(g) -> None:
    p = g.player
    p.t_flags |= CANSEE
    for mp in g.mlist:
        if (mp.t_flags & ISINVIS) and see_monst(g, mp) and not (p.t_flags & ISHALU):
            g.screen.mvaddch(mp.t_pos.y, mp.t_pos.x, mp.t_disguise)


def turn_see(g, turn_off: bool) -> bool:
    """Turn the monster-detection display on / off. The rnd(26) while hallucinating uses ui_rng (Q-02)."""
    add_new = False
    scr = g.screen
    for mp in g.mlist:
        y, x = mp.t_pos.y, mp.t_pos.x
        can_see = see_monst(g, mp)
        if turn_off:
            if not can_see:
                scr.mvaddch(y, x, mp.t_oldch)
        else:
            if not (g.player.t_flags & ISHALU):
                c = mp.t_type
            else:
                c = chr(g.ui_rng.rnd(26) + ord("A"))
            scr.mvaddch(y, x, c, standout=not can_see)
            if not can_see:
                add_new = True
    if turn_off:
        g.player.t_flags &= ~SEEMONST
    else:
        g.player.t_flags |= SEEMONST
    return add_new


def seen_stairs(g) -> bool:
    if g.screen.mvinch(g.stairs.y, g.stairs.x) == STAIRS:
        return True
    if g.hero.same(g.stairs):
        return True
    tp = g.moat(g.stairs.y, g.stairs.x)
    if tp is not None:
        if see_monst(g, tp) and (tp.t_flags & ISRUN):
            return True
        if (g.player.t_flags & SEEMONST) and tp.t_oldch == STAIRS:
            return True
    return False


def raise_level(g) -> None:
    from .misc import check_level
    # Q-64: at level 21 e_levels[20] == 0, experience becomes 1 and the level drops back to 1 (as in the original)
    g.pstats.s_exp = tables.E_LEVELS[g.pstats.s_lvl - 1] + 1
    check_level(g)


def do_pot(g, type_: int, knowit: bool) -> None:
    from .misc import choose_str, look
    flag, func, ptime, high, straight = P_ACTIONS[type_]
    if not g.pot_info[type_].oi_know:
        g.pot_info[type_].oi_know = knowit
    t = g.rng.spread(ptime)
    p = g.player
    if not (p.t_flags & flag):
        p.t_flags |= flag
        daemon.fuse(g, func, 0, t, AFTER)
        look(g, False)
    else:
        daemon.lengthen(g, func, t)
    if high is None:                     # P_SEEINVIS: the message is prbuf (like Q-72: shown literally)
        io.msg(g, g.prbuf, R("pot.seeinvis", fruit=word("fruit", g.fruit).rec))
    else:
        io.msg(g, choose_str(g, high, straight),
               R(choose_str(g, P_MSG_IDS[type_] + ".halu", P_MSG_IDS[type_])))
