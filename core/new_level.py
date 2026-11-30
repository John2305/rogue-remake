"""new_level.c: generating a new level (spec 02 §1, §5-§7)."""

from __future__ import annotations

from .const import (AMULET, AMULETLEVEL, FLOOR, F_REAL, ISGONE, ISHELD, ISHALU, ISMAZE,
                    ISMEAN, MAXOBJ, MAXROOMS, MAXTRAPS, NTRAPS, NUMCOLS, NUMLINES, PLAYER,
                    SEEMONST, STAIRS)
from .state import Coord
from .chase import roomin
from .rooms import do_rooms, enter_room, find_floor
from .passages import do_passages

TREAS_ROOM = 20
MAXTREAS = 10
MINTREAS = 2
MAXTRIES = 10


def rnd_room(g) -> int:
    while True:
        rm = g.rng.rnd(MAXROOMS)
        if not (g.rooms[rm].r_flags & ISGONE):
            return rm


def _has_free_floor(g) -> bool:
    """Whether the inside of a normal room (not a maze, not gone) still has a '.' (what rnd_pos can pick)."""
    for rp in g.rooms:
        if rp.r_flags & (ISGONE | ISMAZE):
            continue
        for y in range(rp.r_pos.y + 1, rp.r_pos.y + rp.r_max.y - 1):
            for x in range(rp.r_pos.x + 1, rp.r_pos.x + rp.r_max.x - 1):
                if g.chat(y, x) == FLOOR:
                    return True
    return False


def new_level(g) -> None:
    from .potions import turn_see
    from .daemons import visuals

    g.player.t_flags &= ~ISHELD
    if g.level > g.max_level:
        g.max_level = g.level
    n = NUMLINES * NUMCOLS
    for i in range(n):
        g.p_ch[i] = " "
        g.p_flags[i] = F_REAL
        g.p_monst[i] = None
    g.screen.clear()
    # free the previous level's monsters (with their packs) and the objects on the floor
    g.mlist.clear()
    g.lvl_obj.clear()
    do_rooms(g)
    do_passages(g)
    g.no_food += 1
    put_things(g)

    # traps
    rng = g.rng
    if rng.rnd(10) < g.level:
        # Q-06 (the spec has to decide): no traps when the level has no normal room (not a maze, not gone)
        if any(not (rp.r_flags & (ISGONE | ISMAZE)) for rp in g.rooms):
            g.ntraps = rng.rnd(g.level // 4) + 1
            if g.ntraps > MAXTRAPS:
                g.ntraps = MAXTRAPS
            for _ in range(g.ntraps):
                if not _has_free_floor(g):
                    # Quirk Q-70 (an anti-hang check added by the remake): when no normal room has a '.' left
                    # inside, the original loops forever; the remake gives up the remaining traps. While there is
                    # free floor no random numbers are used for this, as in the original.
                    g.add_log("no_trap_floor", None, "Q-70: no free floor, remaining traps skipped")
                    break
                while True:
                    find_floor(g, None, g.stairs, 0, False)
                    if g.chat(g.stairs.y, g.stairs.x) == FLOOR:
                        break
                i = g._idx(g.stairs.y, g.stairs.x)
                g.p_flags[i] &= ~F_REAL & 0xFF
                g.p_flags[i] |= rng.rnd(NTRAPS)
        else:
            g.add_log("no_trap_room", None, "Q-06: no ordinary room, traps skipped")

    # stairs
    find_floor(g, None, g.stairs, 0, False)
    g.set_chat(g.stairs.y, g.stairs.x, STAIRS)
    g.seenstairs = False

    for tp in g.mlist:
        tp.t_room = roomin(g, tp.t_pos)

    find_floor(g, None, g.hero, 0, True)
    enter_room(g, g.hero)
    g.screen.mvaddch(g.hero.y, g.hero.x, PLAYER)
    if g.player.t_flags & SEEMONST:
        turn_see(g, False)
    if g.player.t_flags & ISHALU:
        visuals(g, 0)


def put_things(g) -> None:
    from .things import new_item, new_thing
    if g.amulet and g.level < g.max_level:
        return
    rng = g.rng
    if rng.rnd(TREAS_ROOM) == 0:
        treas_room(g)
    for _ in range(MAXOBJ):
        if rng.rnd(100) < 36:
            obj = new_thing(g)
            g.lvl_obj.insert(0, obj)
            find_floor(g, None, obj.o_pos, 0, False)
            g.set_chat(obj.o_pos.y, obj.o_pos.x, obj.o_type)
    if g.level >= AMULETLEVEL and not g.amulet:
        obj = new_item(g)
        g.lvl_obj.insert(0, obj)
        obj.o_hplus = 0
        obj.o_dplus = 0
        obj.o_damage = "0x0"
        obj.o_hurldmg = "0x0"
        obj.o_arm = 11
        obj.o_type = AMULET
        find_floor(g, None, obj.o_pos, 0, False)
        g.set_chat(obj.o_pos.y, obj.o_pos.x, AMULET)


def treas_room(g) -> None:
    from .monsters import give_pack, new_monster, new_monster_thing, randmonster
    from .things import new_thing
    rng = g.rng
    rp = g.rooms[rnd_room(g)]
    spots = (rp.r_max.y - 2) * (rp.r_max.x - 2) - MINTREAS
    if spots > (MAXTREAS - MINTREAS):
        spots = MAXTREAS - MINTREAS
    num_monst = nm = rng.rnd(spots) + MINTREAS
    mp = g.treas_mp                       # a static coord mp in the original
    while nm > 0:
        nm -= 1
        ok = find_floor(g, rp, mp, 2 * MAXTRIES, False)    # Q-09: the original ignores the return value
        tp = new_thing(g)
        if not ok and g.options.fix_treasure_overlap:
            g.add_log("treasure_skip", (mp.y, mp.x), "Q-09 fix: no free floor, item dropped")
            continue
        if not ok:
            g.add_log("treasure_overlap", (mp.y, mp.x),
                      f"Q-09: find_floor failed, item placed on {g.chat(mp.y, mp.x)!r}")
        tp.o_pos.copy_from(mp)
        g.lvl_obj.insert(0, tp)
        g.set_chat(mp.y, mp.x, tp.o_type)

    nm = rng.rnd(spots) + MINTREAS
    if nm < num_monst + 2:
        nm = num_monst + 2
    spots = (rp.r_max.y - 2) * (rp.r_max.x - 2)
    if nm > spots:
        nm = spots
    g.level += 1
    while nm > 0:
        nm -= 1
        if find_floor(g, rp, mp, MAXTRIES, True):
            tp = new_monster_thing(g)
            new_monster(g, tp, randmonster(g, False), mp)
            tp.t_flags |= ISMEAN
            give_pack(g, tp)
    g.level -= 1
