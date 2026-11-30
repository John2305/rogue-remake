"""weapons.c: missile, do_motion, fall, init_weapon, hit_monster, wield, fallpos (spec 04 §4;
spec 06 §7). num() is in things.py."""

from __future__ import annotations

from .const import (ARMOR, DAGGER, DOOR, FLOOR, ISMANY, PASSAGE, WEAPON, step_ok)
from . import io, tables
from .msgrec import R, word, weapon_word


def init_weapon(g, weap, which: int) -> None:
    """Set the attributes of a new weapon (spec 06 §7.2). o_flags is assigned as a whole."""
    weap.o_type = WEAPON
    weap.o_which = which
    iwp = tables.INIT_DAM[which]
    weap.o_damage = iwp.dam
    weap.o_hurldmg = iwp.hrl
    weap.o_launch = iwp.launch
    weap.o_flags = iwp.flags
    weap.o_hplus = 0
    weap.o_dplus = 0
    if which == DAGGER:
        weap.o_count = g.rng.rnd(4) + 2
        weap.o_group = g.group
        g.group += 1
    elif weap.o_flags & ISMANY:
        weap.o_count = g.rng.rnd(8) + 8
        weap.o_group = g.group
        g.group += 1
    else:
        weap.o_count = 1
        weap.o_group = 0


def missile(g, ydelta: int, xdelta: int):
    """Generator: the 't' (throw) command."""
    from .pack import get_item, leave_pack
    from .things import dropcheck
    from .misc import is_current
    obj = yield from get_item(g, "throw", WEAPON)
    if obj is None:
        return
    if not dropcheck(g, obj) or is_current(g, obj):
        return
    obj = leave_pack(g, obj, True, False)
    do_motion(g, obj, ydelta, xdelta)
    if (g.moat_s(obj.o_pos.y, obj.o_pos.x) is None
            or not hit_monster(g, obj.o_pos.y, obj.o_pos.x, obj)):
        fall(g, obj, True)


def do_motion(g, obj, ydelta: int, xdelta: int) -> None:
    from .chase import cansee
    from .misc import show_floor
    hero = g.hero
    obj.o_pos.copy_from(hero)
    while True:
        if not obj.o_pos.same(hero) and cansee(g, obj.o_pos.y, obj.o_pos.x) and not g.terse:
            ch = g.chat(obj.o_pos.y, obj.o_pos.x)
            if ch == FLOOR and not show_floor(g):
                ch = " "
            g.screen.mvaddch(obj.o_pos.y, obj.o_pos.x, ch)
        obj.o_pos.y += ydelta
        obj.o_pos.x += xdelta
        # Q-71: beyond the left and right map edges counts as rock (the original reads out of bounds)
        ch = g.winat_s(obj.o_pos.y, obj.o_pos.x)
        if step_ok(ch) and ch != DOOR:
            if cansee(g, obj.o_pos.y, obj.o_pos.x) and not g.terse:
                g.screen.mvaddch(obj.o_pos.y, obj.o_pos.x, obj.o_type)
            continue
        break


def fall(g, obj, pr: bool) -> None:
    from .chase import cansee
    fpos = g.fall_fpos
    if fallpos(g, obj.o_pos, fpos):
        g.set_chat(fpos.y, fpos.x, obj.o_type)
        obj.o_pos.copy_from(fpos)
        if cansee(g, fpos.y, fpos.x):
            m = g.moat(fpos.y, fpos.x)
            if m is not None:
                m.t_oldch = obj.o_type
            else:
                g.screen.mvaddch(fpos.y, fpos.x, obj.o_type)
        g.lvl_obj.insert(0, obj)
        return
    if pr:
        if g.has_hit:
            io.endmsg(g)
            g.has_hit = False
        # Q-34 (the spec has to decide): weapons use the weapon name; other objects their kind name
        if obj.o_type == WEAPON:
            name = weapon_word(g, obj.o_which)
        else:
            name = word("type", _TYPE_NAMES.get(obj.o_type, "object"))
        io.msgf(g, "fall.vanish", name=name)


_TYPE_NAMES = {"!": "potion", "?": "scroll", ":": "food", "]": "armor", "=": "ring",
               "/": "stick", ",": "amulet", "*": "gold"}


def hit_monster(g, y: int, x: int, obj) -> bool:
    from .state import Coord
    from .fight import fight
    return fight(g, Coord(y, x), obj, True)


def wield(g):
    """Generator: the 'w' command."""
    from .pack import get_item
    from .things import dropcheck, inv_name
    from .misc import is_current
    oweapon = g.cur_weapon
    if not dropcheck(g, g.cur_weapon):
        g.cur_weapon = oweapon
        return
    g.cur_weapon = oweapon
    obj = yield from get_item(g, "wield", WEAPON)
    if obj is None:
        g.after = False
        return
    if obj.o_type == ARMOR:
        io.msgf(g, "wield.armor")
        g.after = False
        return
    if is_current(g, obj):
        g.after = False
        return
    sp = inv_name(g, obj, True)
    g.cur_weapon = obj
    if not g.terse:
        io.addmsg(g, "you are now ")
    io.msg(g, "wielding %s (%s)" % (sp, obj.o_packch),
           R("wield.now", item=sp.rec, letter=obj.o_packch, terse=g.terse))


def fallpos(g, pos, newpos) -> bool:
    cnt = 0
    hero = g.hero
    for y in range(pos.y - 1, pos.y + 2):
        for x in range(pos.x - 1, pos.x + 2):
            if y == hero.y and x == hero.x:
                continue
            ch = g.chat_s(y, x)                 # Q-71: out of bounds counts as rock
            if ch == FLOOR or ch == PASSAGE:
                cnt += 1
                if g.rng.rnd(cnt) == 0:
                    newpos.y = y
                    newpos.x = x
    return cnt != 0
