"""sticks.c: fix_stick, do_zap, drain, fire_bolt (spec 06 §6; spec 04 §7). charge_str is in things.py."""

from __future__ import annotations

from .const import STICK, WS_LIGHT
from .msgrec import R, word
from . import io


def fix_stick(g, cur) -> None:
    """Set the damage string and charges of a new wand / staff (spec 06 §6.1)."""
    if g.ws_type[cur.o_which] == "staff":
        cur.o_damage = "2x3"
    else:
        cur.o_damage = "1x1"
    cur.o_hurldmg = "1x1"
    if cur.o_which == WS_LIGHT:
        cur.o_charges = g.rng.rnd(10) + 10
    else:
        cur.o_charges = g.rng.rnd(5) + 3


def do_zap(g):
    """Generator: the 'z' command (the direction is already in g.delta from get_dir())."""
    from .pack import get_item
    from .const import (CANHUH, ISGONE, ISDARK, ISHASTE, ISHELD, ISINVIS, ISMISL, ISRUN, ISSLOW,
                        ISCANC, VS_MAGIC, WS_CANCEL, WS_COLD, WS_DRAIN, WS_ELECT, WS_FIRE,
                        WS_HASTE_M, WS_INVIS, WS_MISSILE, WS_NOP, WS_POLYMORPH, WS_SLOW_M,
                        WS_TELAWAY, WS_TELTO, step_ok)
    from .chase import cansee, see_monst, relocate, runto
    from .rooms import enter_room, find_floor
    from .monsters import new_monster, save_throw
    from .weapons import do_motion, hit_monster
    from .gameinit import pick_color
    from .state import Coord
    obj = yield from get_item(g, "zap with", STICK)
    if obj is None:
        return
    if obj.o_type != STICK:
        g.after = False
        io.msgf(g, "zap.bad")
        return
    if obj.o_charges == 0:
        io.msgf(g, "zap.nothing")
        return
    p = g.player
    hero = g.hero
    delta = g.delta
    w = obj.o_which
    if w == WS_LIGHT:
        g.ws_info[WS_LIGHT].oi_know = True
        if g.proom.r_flags & ISGONE:
            io.msgf(g, "zap.light.corridor")
        else:
            g.proom.r_flags &= ~ISDARK
            enter_room(g, hero)
            io.addmsg(g, "the room is lit")
            color = None
            if not g.terse:
                color = pick_color(g, "blue")
                io.addmsg(g, " by a shimmering %s light" % color)
            io.endmsg(g, R("zap.light.room", color=color.rec if color is not None else None,
                           terse=g.terse))
    elif w == WS_DRAIN:
        if g.pstats.s_hpt < 2:
            io.msgf(g, "zap.drain.weak")
            return                                   # Q-36: no charge used
        drain(g)
    elif w in (WS_INVIS, WS_POLYMORPH, WS_TELAWAY, WS_TELTO, WS_CANCEL):
        y, x = hero.y, hero.x
        while step_ok(g.winat_s(y, x)):              # Q-71: out of bounds counts as rock
            y += delta.y
            x += delta.x
        tp = g.moat_s(y, x)
        if tp is not None:
            monster = tp.t_type
            if monster == "F":
                p.t_flags &= ~ISHELD
            if w == WS_INVIS:
                tp.t_flags |= ISINVIS
                if cansee(g, y, x):
                    g.screen.mvaddch(y, x, tp.t_oldch)
            elif w == WS_POLYMORPH:
                pp = tp.t_pack
                if tp in g.mlist:
                    g.mlist.remove(tp)
                if see_monst(g, tp):
                    g.screen.mvaddch(y, x, g.chat(y, x))
                oldch = tp.t_oldch
                delta.y = y
                delta.x = x
                monster = chr(g.rng.rnd(26) + ord("A"))
                new_monster(g, tp, monster, delta)
                if see_monst(g, tp):
                    g.screen.mvaddch(y, x, monster)
                tp.t_oldch = oldch
                tp.t_pack = pp
                if see_monst(g, tp):
                    g.ws_info[WS_POLYMORPH].oi_know = True
            elif w == WS_CANCEL:
                tp.t_flags |= ISCANC
                tp.t_flags &= ~(ISINVIS | CANHUH)
                tp.t_disguise = tp.t_type
                if see_monst(g, tp):
                    g.screen.mvaddch(y, x, tp.t_disguise)
            else:
                new_pos = Coord()
                if w == WS_TELAWAY:
                    while True:
                        find_floor(g, None, new_pos, 0, True)
                        if not new_pos.same(hero):
                            break
                else:
                    new_pos.y = hero.y + delta.y
                    new_pos.x = hero.x + delta.x
                tp.t_dest = hero
                tp.t_flags |= ISRUN
                relocate(g, tp, new_pos)
    elif w == WS_MISSILE:
        g.ws_info[WS_MISSILE].oi_know = True
        bolt = g.zap_bolt                            # do_zap's static THING bolt (o_launch carries over)
        bolt.o_type = "*"
        bolt.o_hurldmg = "1x4"
        bolt.o_hplus = 100
        bolt.o_dplus = 1
        bolt.o_flags = ISMISL
        if g.options.fix_magic_missile:
            bolt.o_launch = -1                       # Q-30 fix switch: always 1x4+1, without the wielded weapon
        elif g.cur_weapon is not None:
            bolt.o_launch = g.cur_weapon.o_which
        do_motion(g, bolt, delta.y, delta.x)
        tp = g.moat_s(bolt.o_pos.y, bolt.o_pos.x)
        if tp is not None and not save_throw(g, VS_MAGIC, tp):
            hit_monster(g, bolt.o_pos.y, bolt.o_pos.x, bolt)
        else:
            io.msgf(g, "zap.missile.vanish", terse=g.terse)
    elif w in (WS_HASTE_M, WS_SLOW_M):
        y, x = hero.y, hero.x
        while step_ok(g.winat_s(y, x)):
            y += delta.y
            x += delta.x
        tp = g.moat_s(y, x)
        if tp is not None:
            if w == WS_HASTE_M:
                if tp.t_flags & ISSLOW:
                    tp.t_flags &= ~ISSLOW
                else:
                    tp.t_flags |= ISHASTE
            else:
                if tp.t_flags & ISHASTE:
                    tp.t_flags &= ~ISHASTE
                else:
                    tp.t_flags |= ISSLOW
                tp.t_turn = True
            delta.y = y
            delta.x = x
            runto(g, delta)
    elif w in (WS_ELECT, WS_FIRE, WS_COLD):
        name = "bolt" if w == WS_ELECT else ("flame" if w == WS_FIRE else "ice")
        fire_bolt(g, hero, delta, name)
        g.ws_info[w].oi_know = True
    elif w == WS_NOP:
        pass
    obj.o_charges -= 1


def drain(g) -> None:
    """Wand of drain life: the player's hit points are halved and shared among the monsters in the same room (or
    next to the door, in a passage)."""
    from .const import DOOR, F_PNUM, ISGONE
    from .chase import runto, see_monst
    from .fight import killed
    hero = g.hero
    if g.chat(hero.y, hero.x) == DOOR:
        corp = g.passages[g.flat(hero.y, hero.x) & F_PNUM]
    else:
        corp = None
    inpass = bool(g.proom.r_flags & ISGONE)
    drainee = []
    for mp in g.mlist:
        if (mp.t_room is g.proom or mp.t_room is corp
                or (inpass and g.chat(mp.t_pos.y, mp.t_pos.x) == DOOR
                    and g.passages[g.flat(mp.t_pos.y, mp.t_pos.x) & F_PNUM] is g.proom)):
            drainee.append(mp)                       # Q-75: the original's drainee[40] is unchecked; the remake has no limit
    cnt = len(drainee)
    if cnt == 0:
        io.msgf(g, "zap.drain.none")
        return
    ps = g.pstats
    ps.s_hpt = int(ps.s_hpt / 2)
    cnt = int(ps.s_hpt / cnt)
    for mp in drainee:
        mp.t_stats.s_hpt -= cnt
        if mp.t_stats.s_hpt <= 0:
            killed(g, mp, see_monst(g, mp))
        else:
            runto(g, mp.t_pos)


def fire_bolt(g, start, dir_, name: str) -> None:
    """Bolts (lightning / fire / ice / dragon fire; spec 04 §7). dir_ is the caller's coordinate object (negated
    in place on a bounce).

    Q-31 (the spec has to decide): the temporary weapon object is resolved with o_hurldmg = "6x6", +100 to hit,
    o_launch = -1, o_flags = 0. Bolts bounce off the left and right map edges as off rock (Q-71).
    """
    from .state import Item, Coord
    from .const import BOLT_LENGTH, DOOR, FLAME, VS_MAGIC, WEAPON
    from .chase import runto
    from .fight import set_mname
    from .monsters import save, save_throw
    from .weapons import hit_monster
    from .rip import death
    bolt = Item(0)
    bolt.o_type = WEAPON
    bolt.o_which = FLAME
    bolt.o_hurldmg = "6x6"
    bolt.o_hplus = 100
    bolt.o_dplus = 0
    bolt.o_launch = -1
    bolt.o_flags = 0
    bolt.o_damage = ""
    g.weap_info[FLAME].oi_name = name
    s = dir_.y + dir_.x
    if s == 0:
        dirch = "/"
    elif s in (1, -1):
        dirch = "-" if dir_.y == 0 else "|"
    else:
        dirch = "\\"
    hero = g.hero
    pos = Coord(start.y, start.x)
    hit_hero = start is not hero
    used = False
    changed = False
    spots = []
    c1 = 0
    while c1 <= BOLT_LENGTH - 1 and not used:
        pos.y += dir_.y
        pos.x += dir_.x
        if c1 < len(spots):
            spots[c1] = (pos.y, pos.x)
        else:
            spots.append((pos.y, pos.x))
        ch = g.winat_s(pos.y, pos.x)
        bounce = False
        if ch == DOOR and not (hero.y == pos.y and hero.x == pos.x):
            bounce = True
        elif ch in ("|", "-", " "):
            bounce = True
        if bounce:
            if not changed:
                hit_hero = not hit_hero
            changed = False
            dir_.y = -dir_.y
            dir_.x = -dir_.x
            io.msgf(g, "bolt.bounce", name=word("weapon", name))
            # c1-- followed by the loop's c1++: the same slot is used again
            continue
        tp = g.moat_s(pos.y, pos.x)
        if not hit_hero and tp is not None:
            hit_hero = True
            changed = not changed
            tp.t_oldch = g.chat(pos.y, pos.x)
            if not save_throw(g, VS_MAGIC, tp):
                bolt.o_pos.set(pos.y, pos.x)
                used = True
                if tp.t_type == "D" and name == "flame":
                    io.addmsg(g, "the flame bounces")
                    if not g.terse:
                        io.addmsg(g, " off the dragon")
                    io.endmsg(g, R("bolt.dragon", terse=g.terse))
                else:
                    hit_monster(g, pos.y, pos.x, bolt)
            elif ch != "M" or tp.t_disguise == "M":          # Q-32: always true
                if start is hero:
                    runto(g, pos)
                if g.terse:
                    io.msgf(g, "bolt.miss.t", name=word("weapon", name))
                else:
                    io.msgf(g, "bolt.miss", name=word("weapon", name), mon=set_mname(g, tp))
        elif hit_hero and pos.y == hero.y and pos.x == hero.x:
            hit_hero = False
            changed = not changed
            if not save(g, VS_MAGIC):
                g.pstats.s_hpt -= g.rng.roll(6, 6)
                if g.pstats.s_hpt <= 0:
                    if start is hero:
                        death(g, "b")
                    else:
                        m = g.moat(start.y, start.x)
                        death(g, m.t_type if m is not None else "D")
                used = True
                io.msgf(g, "bolt.hit", name=word("weapon", name), terse=g.terse)
            else:
                io.msgf(g, "bolt.byyou", name=word("weapon", name))
        if g.inmap(pos.y, pos.x):
            g.screen.mvaddch(pos.y, pos.x, dirch)
        c1 += 1
    for (y, x) in spots[:c1]:
        if g.inmap(y, x):
            g.screen.mvaddch(y, x, g.chat(y, x))
