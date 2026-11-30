"""pack.c: add_pack, pack_room, leave_pack, pack_char, inventory, pick_up, move_msg, picky_inven,
get_item, money, reset_last (spec 06 §10; spec 08 §2.5, §5.6)."""

from __future__ import annotations

from .const import (AMULET, ARMOR, CALLABLE, ESCAPE, FLOOR, FOOD, GOLD, ISFOUND, ISGONE,
                    ISLEVIT, MAXPACK, PASSAGE, POTION, RING, R_OR_S, SCROLL, STICK, S_SCARE,
                    WEAPON, ismult)
from . import io
from .msgrec import R, word
from .misc import find_obj, floor_ch


def pack_char(g) -> str:
    for i, used in enumerate(g.pack_used):
        if not used:
            g.pack_used[i] = True
            return chr(ord("a") + i)
    # The original would run past the end of the array; the inpack limit of 23 keeps letters from running out (Q-50)
    raise RuntimeError("pack letters exhausted")


def _remove_from_floor(g, obj) -> None:
    """The from_floor part of pack_room(): take it off lvl_obj and restore floor / passage underfoot."""
    g.lvl_obj.remove(obj)
    hero = g.hero
    g.screen.mvaddch(hero.y, hero.x, floor_ch(g))
    g.set_chat(hero.y, hero.x, PASSAGE if (g.proom.r_flags & ISGONE) else FLOOR)


def pack_room(g, from_floor: bool, obj) -> bool:
    g.inpack += 1
    if g.inpack > MAXPACK:
        if not g.terse:
            io.addmsg(g, "there's ")
        io.addmsg(g, "no room")
        if not g.terse:
            io.addmsg(g, " in your pack")
        io.endmsg(g, R("pack.noroom", terse=g.terse))
        if from_floor:
            move_msg(g, obj)
        g.inpack = MAXPACK
        return False
    if from_floor:
        _remove_from_floor(g, obj)
    return True


def add_pack(g, obj, silent: bool) -> None:
    """Add an object to the pack (spec 06 §10.1). obj None means picking up what is underfoot."""
    from_floor = False
    if obj is None:
        obj = find_obj(g, g.hero.y, g.hero.x)
        if obj is None:
            return
        from_floor = True

    if obj.o_type == SCROLL and obj.o_which == S_SCARE and (obj.o_flags & ISFOUND):
        g.lvl_obj.remove(obj)
        hero = g.hero
        g.screen.mvaddch(hero.y, hero.x, floor_ch(g))
        g.set_chat(hero.y, hero.x, PASSAGE if (g.proom.r_flags & ISGONE) else FLOOR)
        io.msgf(g, "pack.dust")
        return

    pack = g.pack
    merged_from = None                  # the original object that was merged away (for Q-63)
    if not pack:
        # Q-49 (the spec has to decide): "remove from the floor" is done for an empty pack as well
        if from_floor:
            _remove_from_floor(g, obj)
        pack.append(obj)
        obj.o_packch = pack_char(g)
        g.inpack += 1
    else:
        lp = None                       # insert after pack[lp]; None = do not insert
        i = 0
        n = len(pack)
        while i < n:
            op = pack[i]
            if op.o_type != obj.o_type:
                lp = i
                i += 1
                continue
            while op.o_type == obj.o_type and op.o_which != obj.o_which:
                lp = i
                if i + 1 >= n:
                    break
                i += 1
                op = pack[i]
            if op.o_type == obj.o_type and op.o_which == obj.o_which:
                if ismult(op.o_type):
                    if not pack_room(g, from_floor, obj):
                        return
                    op.o_count += 1
                    merged_from = obj
                    obj = op
                    lp = None
                elif obj.o_group:
                    lp = i
                    while (op.o_type == obj.o_type and op.o_which == obj.o_which
                           and op.o_group != obj.o_group):
                        lp = i
                        if i + 1 >= n:
                            break
                        i += 1
                        op = pack[i]
                    if (op.o_type == obj.o_type and op.o_which == obj.o_which
                            and op.o_group == obj.o_group):
                        op.o_count += obj.o_count
                        g.inpack -= 1
                        if not pack_room(g, from_floor, obj):
                            return
                        merged_from = obj
                        obj = op
                        lp = None
                else:
                    lp = i
            break
        if lp is not None:
            if not pack_room(g, from_floor, obj):
                return
            obj.o_packch = pack_char(g)
            pack.insert(lp + 1, obj)

    obj.o_flags |= ISFOUND
    for op in g.mlist:
        if op.t_dest is obj.o_pos:
            op.t_dest = g.hero
        # Q-63 (the spec has to decide): when merged into an existing stack, monsters going for the picked-up
        # object switch to chasing the player as well
        elif merged_from is not None and op.t_dest is merged_from.o_pos:
            op.t_dest = g.hero
    if obj.o_type == AMULET:
        g.amulet = True
    if not silent:
        if not g.terse:
            io.addmsg(g, "you now have ")
        name = inv_name(g, obj, not g.terse)
        io.msg(g, "%s (%s)" % (name, obj.o_packch),
               R("pack.now", item=name.rec, letter=obj.o_packch, terse=g.terse))


def leave_pack(g, obj, newobj: bool, all_: bool):
    """Take one object out of the pack (one of a stack, or the whole thing)."""
    g.inpack -= 1
    nobj = obj
    if obj.o_count > 1 and not all_:
        g.last_pick = obj
        obj.o_count -= 1
        if obj.o_group:
            g.inpack += 1
        if newobj:
            nobj = copy_item(g, obj)
            nobj.o_count = 1
    else:
        g.last_pick = None
        g.pack_used[ord(obj.o_packch) - ord("a")] = False
        g.pack.remove(obj)
    return nobj


def _type_ok(type_, o) -> bool:
    if not type_:
        return True
    if type_ == o.o_type:
        return True
    if type_ == CALLABLE and o.o_type != FOOD and o.o_type != AMULET:
        return True
    if type_ == R_OR_S and o.o_type in (RING, STICK):
        return True
    return False


def inventory(g, lst, type_):
    """Generator: list objects. Returns True when there are objects of that kind."""
    g.n_objs = 0
    for o in list(lst):
        if not _type_ok(type_, o):
            continue
        g.n_objs += 1
        fmt = "%s) %%s" % o.o_packch
        g.msg_esc = True
        name = inv_name(g, o, False)
        r = yield from add_line(g, fmt, name, R("inv.line", letter=o.o_packch, item=name.rec))
        if r == ESCAPE:
            g.msg_esc = False
            io.msg(g, "")
            return True
        g.msg_esc = False
    if g.n_objs == 0:
        io.msgf(g, "inv.empty" if not type_ else "inv.noappropriate", terse=g.terse)
        return False
    yield from end_line(g)
    return True


def pick_up(g, ch: str) -> None:
    if g.player.t_flags & ISLEVIT:
        return
    obj = find_obj(g, g.hero.y, g.hero.x)
    if g.move_on:
        if obj is None:
            g.add_log("pickup_nothing", g.hero.tup(), "move_on with no object under hero")
            return
        move_msg(g, obj)
    elif ch == GOLD:
        if obj is None:
            return
        money(g, obj.o_goldval)
        g.lvl_obj.remove(obj)
        g.proom.r_goldval = 0
    else:
        add_pack(g, None, False)


def move_msg(g, obj) -> None:
    if not g.terse:
        io.addmsg(g, "you ")
    name = inv_name(g, obj, True)
    io.msg(g, "moved onto %s" % name, R("pack.movedonto", item=name.rec, terse=g.terse))


def picky_inven(g):
    """Generator: the 'I' command."""
    pack = g.pack
    if not pack:
        io.msgf(g, "pack.empty")
    elif len(pack) == 1:
        io.msgf(g, "inv.line", letter="a", item=inv_name(g, pack[0], False))
    else:
        io.msgf(g, "inv.which", terse=g.terse)
        g.mpos = 0
        mch = yield from io.readchar(g, "item")
        if mch == ESCAPE:
            io.msg(g, "")
            return
        for obj in pack:
            if mch == obj.o_packch:
                io.msgf(g, "inv.line", letter=mch, item=inv_name(g, obj, False))
                return
        io.msgf(g, "inv.notinpack", ch=io.unctrl(mch))


def get_item(g, purpose: str, type_):
    """Generator: choose an object (spec 08 §2.5). Returns the object or None."""
    if not g.pack:
        io.msgf(g, "pack.empty")
    elif g.again:
        if g.last_pick is not None:
            return g.last_pick
        io.msgf(g, "pack.ranout")
    else:
        while True:
            if not g.terse:
                io.addmsg(g, "which object do you want to ")
            io.addmsg(g, purpose)
            if g.terse:
                io.addmsg(g, " what")
            io.msg(g, "? (* for list): ",
                   R("getitem.prompt", purpose=word("purpose", purpose).rec, terse=g.terse))
            ch = yield from io.readchar(g, "item", item_type=type_)
            g.mpos = 0
            if ch == ESCAPE:
                reset_last(g)
                g.after = False
                io.msg(g, "")
                return None
            g.n_objs = 1
            if ch == "*":
                g.mpos = 0
                r = yield from inventory(g, g.pack, type_)
                if not r:
                    g.after = False
                    return None
                continue
            for obj in g.pack:
                if obj.o_packch == ch:
                    return obj
            io.msgf(g, "getitem.invalid", ch=io.unctrl(ch))
    return None


def money(g, value: int) -> None:
    g.purse += value
    hero = g.hero
    g.screen.mvaddch(hero.y, hero.x, floor_ch(g))
    g.set_chat(hero.y, hero.x, PASSAGE if (g.proom.r_flags & ISGONE) else FLOOR)
    if value > 0:
        if not g.terse:
            io.addmsg(g, "you found ")
        io.msg(g, "%d gold pieces" % value, R("gold.found", n=value, terse=g.terse))


def reset_last(g) -> None:
    g.last_comm = g.l_last_comm
    g.last_dir = g.l_last_dir
    g.last_pick = g.l_last_pick


# Imported at the end of the module (keeps hot functions from running an import on every call; safe for cycles)
from .things import inv_name  # noqa: E402
from .things import new_item, copy_item  # noqa: E402
from .things import add_line, end_line, inv_name  # noqa: E402
