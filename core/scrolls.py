"""scrolls.c: read_scroll, uncurse (spec 06 §4)."""

from __future__ import annotations

from .const import (ARMOR, CANHUH, DOOR, FLOOR, FOOD, F_PASS, F_REAL, F_SEEN, ISCURSED, ISPROT,
                    ISRUN, ISHELD, LEFT, NUMCOLS, NUMLINES, PASSAGE, POTION, RIGHT, R_OR_S, SCROLL,
                    SEEMONST, SLEEPTIME, STAIRS, S_AGGR, S_ARMOR, S_CONFUSE, S_CREATE, S_ENCH,
                    S_FDET, S_HOLD, S_ID_ARMOR, S_ID_POTION, S_ID_R_OR_S, S_ID_SCROLL,
                    S_ID_WEAPON, S_MAP, S_PROTECT, S_REMOVE, S_SCARE, S_SLEEP, S_TELEP, TRAP,
                    WEAPON, step_ok)
from .msgrec import R, word, weapon_word
from . import io

ID_TYPE = {S_ID_POTION: POTION, S_ID_SCROLL: SCROLL, S_ID_WEAPON: WEAPON, S_ID_ARMOR: ARMOR,
           S_ID_R_OR_S: R_OR_S}


def read_scroll(g):
    """Generator: the 'r' command."""
    from .pack import get_item, leave_pack
    from .misc import aggravate, call_it, choose_str, find_obj, look
    from .gameinit import pick_color
    from .monsters import new_monster, new_monster_thing, randmonster
    from .wizard import teleport, whatis
    from .potions import show_win
    from .state import Coord
    obj = yield from get_item(g, "read", SCROLL)
    if obj is None:
        return
    if obj.o_type != SCROLL:
        if not g.terse:
            io.msgf(g, "read.bad", terse=False)
        else:
            io.msgf(g, "read.bad", terse=True)
        return
    if obj is g.cur_weapon:
        g.cur_weapon = None
    leave_pack(g, obj, False, False)
    p = g.player
    hero = g.hero
    w = obj.o_which
    if w == S_CONFUSE:
        p.t_flags |= CANHUH
        io.msgf(g, "scr.confuse", color=pick_color(g, "red"))
    elif w == S_ARMOR:
        if g.cur_armor is not None:
            g.cur_armor.o_arm -= 1
            g.cur_armor.o_flags &= ~ISCURSED
            io.msgf(g, "scr.enchant_armor", color=pick_color(g, "silver"))
    elif w == S_HOLD:
        ch = 0
        for x in range(hero.x - 2, hero.x + 3):
            if 0 <= x < NUMCOLS:
                for y in range(hero.y - 2, hero.y + 3):
                    if 0 <= y <= NUMLINES - 1:
                        m = g.moat(y, x)
                        if m is not None and (m.t_flags & ISRUN):
                            m.t_flags &= ~ISRUN
                            m.t_flags |= ISHELD
                            ch += 1
        if ch:
            io.addmsg(g, "the monster")
            if ch > 1:
                io.addmsg(g, "s around you")
            io.addmsg(g, " freeze")
            if ch == 1:
                io.addmsg(g, "s")
            io.endmsg(g, R("scr.hold", n=ch))
            g.scr_info[S_HOLD].oi_know = True
        else:
            io.msgf(g, "scr.loss")
    elif w == S_SLEEP:
        g.scr_info[S_SLEEP].oi_know = True
        g.no_command += g.rng.rnd(SLEEPTIME) + 4
        p.t_flags &= ~ISRUN
        io.msgf(g, "scr.sleep")
    elif w == S_CREATE:
        i = 0
        mp = g.create_mp                     # read_scroll's static coord mp
        for y in range(hero.y - 1, hero.y + 2):
            for x in range(hero.x - 1, hero.x + 2):
                if y == hero.y and x == hero.x:
                    continue
                ch = g.winat_s(y, x)
                if step_ok(ch):
                    if ch == SCROLL:
                        o = find_obj(g, y, x)
                        # Q-46(2) (the spec has to decide): an empty find_obj (a xeroc disguised as a scroll)
                        # counts as "not a scare monster scroll", so the cell is a candidate
                        if o is not None and o.o_which == S_SCARE:
                            continue
                    i += 1
                    if g.rng.rnd(i) == 0:
                        mp.y = y
                        mp.x = x
        if i == 0:
            io.msgf(g, "scr.create.none")      # create monster: none of the 8 cells around has room
        else:
            tp = new_monster_thing(g)
            new_monster(g, tp, randmonster(g, False), mp)
    elif w in ID_TYPE:
        g.scr_info[w].oi_know = True
        io.msgf(g, "scr.identify", name=word("scroll", g.scr_info[w].oi_name))
        yield from whatis(g, True, ID_TYPE[w])
    elif w == S_MAP:
        g.scr_info[S_MAP].oi_know = True
        io.msgf(g, "scr.map")
        seemonst = bool(p.t_flags & SEEMONST)
        for y in range(1, NUMLINES - 1):
            for x in range(NUMCOLS):
                i = y * NUMCOLS + x
                ch = g.p_ch[i]
                fl = g.p_flags[i]
                mode = None
                if ch in (DOOR, STAIRS):
                    pass
                elif ch in ("-", "|"):
                    if not (fl & F_REAL):
                        ch = DOOR
                        g.p_ch[i] = DOOR
                        g.p_flags[i] = fl | F_REAL
                elif ch == " ":
                    if fl & F_REAL:
                        mode = "def"
                    else:
                        g.p_flags[i] = fl | F_REAL
                        g.p_ch[i] = PASSAGE
                        mode = "pass"
                elif ch == PASSAGE:
                    mode = "pass"
                elif ch == FLOOR:
                    if fl & F_REAL:
                        ch = " "
                    else:
                        ch = TRAP
                        g.p_ch[i] = TRAP
                        g.p_flags[i] = fl | F_SEEN | F_REAL
                else:
                    mode = "def"
                if mode == "def":
                    if g.p_flags[i] & F_PASS:
                        mode = "pass"
                    else:
                        ch = " "
                if mode == "pass":
                    if not (g.p_flags[i] & F_REAL):
                        g.p_ch[i] = PASSAGE
                    g.p_flags[i] |= F_SEEN | F_REAL
                    ch = PASSAGE
                if ch != " ":
                    m = g.p_monst[i]
                    if m is not None:
                        m.t_oldch = ch
                    if m is None or not seemonst:
                        g.screen.mvaddch(y, x, ch)
    elif w == S_FDET:
        found = False
        marks = []
        for o in g.lvl_obj:
            if o.o_type == FOOD:
                found = True
                marks.append((o.o_pos.y, o.o_pos.x))
        if found:
            g.scr_info[S_FDET].oi_know = True
            yield from show_win(g, "Your nose tingles and you smell food.--More--", marks, FOOD,
                                R("scr.food"))
        else:
            io.msgf(g, "scr.food.none")
    elif w == S_TELEP:
        cur_room = g.proom
        teleport(g)
        if cur_room is not g.proom:
            g.scr_info[S_TELEP].oi_know = True
    elif w == S_ENCH:
        cw = g.cur_weapon
        if cw is None or cw.o_type != WEAPON:
            io.msgf(g, "scr.loss")
        else:
            cw.o_flags &= ~ISCURSED
            if g.rng.rnd(2) == 0:
                cw.o_hplus += 1
            else:
                cw.o_dplus += 1
            io.msgf(g, "scr.enchant_weapon", name=weapon_word(g, cw.o_which),
                    color=pick_color(g, "blue"))
    elif w == S_SCARE:
        io.msgf(g, "scr.scare")            # reading a scare monster scroll
    elif w == S_REMOVE:
        uncurse(g.cur_armor)
        uncurse(g.cur_weapon)
        uncurse(g.cur_ring[LEFT])
        uncurse(g.cur_ring[RIGHT])
        io.msgf(g, choose_str(g, "scr.remove.halu", "scr.remove"))
    elif w == S_AGGR:
        aggravate(g)
        io.msgf(g, "scr.aggr")
    elif w == S_PROTECT:
        if g.cur_armor is not None:
            g.cur_armor.o_flags |= ISPROT
            io.msgf(g, "scr.protect", color=pick_color(g, "gold"))
        else:
            io.msgf(g, "scr.loss")
    look(g, True)
    io.status(g)
    yield from call_it(g, g.scr_info[obj.o_which])


def uncurse(obj) -> None:
    if obj is not None:
        obj.o_flags &= ~ISCURSED
