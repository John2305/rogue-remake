"""The functions of wizard.c that are not part of wizard mode: teleport, whatis, set_know, type_name."""

from __future__ import annotations

from .const import ISHELD, PLAYER
from .msgrec import word
from . import io


def teleport(g) -> None:
    from .rooms import find_floor, enter_room, leave_room
    from .chase import roomin
    from .misc import floor_at, look
    hero = g.hero
    g.screen.mvaddch(hero.y, hero.x, floor_at(g))
    c = g.tele_c
    find_floor(g, None, c, 0, True)
    if roomin(g, c) is not g.proom:
        leave_room(g, hero)
        hero.copy_from(c)
        enter_room(g, hero)
    else:
        hero.copy_from(c)
        look(g, True)
    g.screen.mvaddch(hero.y, hero.x, PLAYER)
    p = g.player
    if p.t_flags & ISHELD:
        p.t_flags &= ~ISHELD
        g.vf_hit = 0
        g.mon_dmg[ord("F") - ord("A")] = "000x0"
    g.no_move = 0
    g.count = 0
    g.running = False
    io.flush_type(g)


TYPE_NAMES = {"!": "potion", "?": "scroll", ":": "food", -2: "ring, wand or staff", "=": "ring",
              "/": "wand or staff", ")": "weapon", "]": "suit of armor"}


def type_name(type_) -> str:
    return TYPE_NAMES.get(type_, "")


def set_know(obj, info) -> None:
    from .const import ISKNOW
    info[obj.o_which].oi_know = True
    obj.o_flags |= ISKNOW
    info[obj.o_which].oi_guess = None


def whatis(g, insist: bool, type_):
    """Generator: the identify scroll lets the player choose an object to identify (spec 06 §12.3)."""
    from .const import ARMOR, ISKNOW, POTION, RING, R_OR_S, SCROLL, STICK, WEAPON
    from .pack import get_item
    from .things import inv_name
    if not g.pack:
        io.msgf(g, "ident.empty")
        return
    while True:
        obj = yield from get_item(g, "identify", type_)
        if insist:
            if g.n_objs == 0:
                return
            elif obj is None:
                io.msgf(g, "ident.must")
            elif (type_ and obj.o_type != type_
                  and not (type_ == R_OR_S and obj.o_type in (RING, STICK))):
                io.msgf(g, "ident.musttype", type=word("type", type_name(type_)))
            else:
                break
        else:
            break
    if obj is None:
        return
    t = obj.o_type
    if t == SCROLL:
        set_know(obj, g.scr_info)
    elif t == POTION:
        set_know(obj, g.pot_info)
    elif t == STICK:
        set_know(obj, g.ws_info)
    elif t in (WEAPON, ARMOR):
        obj.o_flags |= ISKNOW
    elif t == RING:
        set_know(obj, g.ring_info)
    name = inv_name(g, obj, False)
    io.msg(g, name, name)
