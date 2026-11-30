"""armor.c: wear, take_off, waste_time (spec 06 §7.5)."""

from __future__ import annotations

from .const import AFTER, ARMOR, BEFORE, ISKNOW
from . import daemon, io
from .msgrec import R


def wear(g):
    """Generator: the 'W' command."""
    from .pack import get_item
    from .things import inv_name
    obj = yield from get_item(g, "wear", ARMOR)
    if obj is None:
        return
    if g.cur_armor is not None:
        io.addmsg(g, "you are already wearing some")
        if not g.terse:
            io.addmsg(g, ".  You'll have to take it off first")
        io.endmsg(g, R("wear.already", terse=g.terse))
        g.after = False
        return
    if obj.o_type != ARMOR:
        io.msgf(g, "wear.cant")
        return
    waste_time(g)
    if not any(o is obj for o in g.pack):
        # Quirk Q-78: the armor was stolen by a nymph during the extra turn of putting it on (fight.c discards
        # it after the theft and the original then keeps using the freed pointer, undefined behaviour). The
        # armor is no longer in the pack: it counts as not worn, no "you are now wearing" and not set as armor
        return
    obj.o_flags |= ISKNOW
    sp = inv_name(g, obj, True)
    g.cur_armor = obj
    if not g.terse:
        io.addmsg(g, "you are now ")
    io.msg(g, "wearing %s" % sp, R("wear.now", item=sp.rec, terse=g.terse))


def take_off(g) -> None:
    """The 'T' command (reads no keys)."""
    from .things import dropcheck, inv_name
    obj = g.cur_armor
    if obj is None:
        g.after = False
        io.msgf(g, "takeoff.none", terse=g.terse)
        return
    if not dropcheck(g, g.cur_armor):
        return
    g.cur_armor = None
    if g.terse:
        io.addmsg(g, "was")
    else:
        io.addmsg(g, "you used to be")
    name = inv_name(g, obj, True)
    io.msg(g, " wearing %s) %s" % (obj.o_packch, name),
           R("takeoff.done", letter=obj.o_packch, item=name.rec, terse=g.terse))


def waste_time(g) -> None:
    daemon.do_daemons(g, BEFORE)
    daemon.do_fuses(g, BEFORE)
    daemon.do_daemons(g, AFTER)
    daemon.do_fuses(g, AFTER)
