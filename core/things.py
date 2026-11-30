"""things.c: inv_name, drop, dropcheck, new_thing, pick_one, discovered, print_disc, set_order,
add_line, end_line, nothing, nameit (spec 06 §2, §12); plus weapons.c num(), rings.c ring_num(),
sticks.c charge_str()."""

from __future__ import annotations

from .const import (AMULET, ARMOR, ESCAPE, FLOOR, FOOD, F_DROPPED, GOLD, ISCURSED, ISKNOW,
                    LEFT, MAXARMORS, MAXPOTIONS, MAXRINGS, MAXSCROLLS, MAXSTICKS, MAXWEAPONS,
                    NUMLINES, NUMTHINGS, PASSAGE, POTION, RIGHT, RING, R_ADDDAM, R_ADDHIT,
                    R_ADDSTR, R_AGGR, R_PROTECT, R_SEEINVIS, R_TELEPORT, SCROLL, STICK, WEAPON,
                    ismult)
from .state import Item, Coord
from . import io, tables
from .msgrec import R, Rec, Txt, lit, word
from .weapons import init_weapon
from .sticks import fix_stick

INV_OVER, INV_SLOW, INV_CLEAR = 0, 1, 2
LINES = NUMLINES                 # the remake always uses a 24-line terminal
COLS = 80
PRESS_SPACE = "--Press space to continue--"


def new_item(g) -> Item:
    """list.c new_item(): an all-zero object from calloc."""
    return Item(g.new_uid())


def copy_item(g, obj) -> Item:
    """Struct assignment *nobj = *obj (o_pos is a new coordinate object)."""
    n = Item(g.new_uid())
    for f in ("o_type", "o_text", "o_launch", "o_packch", "o_damage", "o_hurldmg", "o_count",
              "o_which", "o_hplus", "o_dplus", "o_arm", "o_flags", "o_group", "o_label"):
        setattr(n, f, getattr(obj, f))
    n.o_pos = obj.o_pos.copy()
    return n


# ================================================================ object names (spec 06 §12.5)

def num(n1: int, n2: int, type_: str) -> str:
    s = ("%d" if n1 < 0 else "+%d") % n1
    if type_ == WEAPON:
        s += (",%d" if n2 < 0 else ",+%d") % n2
    return s


def ring_num(g, obj) -> str:
    if not (obj.o_flags & ISKNOW):
        return ""
    if obj.o_which in (R_PROTECT, R_ADDSTR, R_ADDDAM, R_ADDHIT):
        return " [%s]" % num(obj.o_arm, 0, RING)
    return ""


def charge_str(g, obj) -> str:
    if not (obj.o_flags & ISKNOW):
        return ""
    if g.terse:
        return " [%d]" % obj.o_charges
    return " [%d charges]" % obj.o_charges


def nullstr(g, obj) -> str:
    return ""


def vowelstr(s: str) -> str:
    return "n" if s[:1] in ("a", "A", "e", "E", "i", "I", "o", "O", "u", "U") else ""


def nameit(g, obj, type_: str, which: str, op, prfunc) -> str:
    if op.oi_know or op.oi_guess is not None:   # the original tests the pointer (an empty name "" counts too)
        if obj.o_count == 1:
            s = "A %s " % type_
        else:
            s = "%d %ss " % (obj.o_count, type_)
        if op.oi_know:
            s += "of %s%s(%s)" % (op.oi_name, prfunc(g, obj), which)
        elif op.oi_guess is not None:
            s += "called %s%s(%s)" % (op.oi_guess, prfunc(g, obj), which)
        return s
    if obj.o_count == 1:
        return "A%s %s %s" % (vowelstr(which), which, type_)
    return "%d %s %ss" % (obj.o_count, which, type_)


def inv_name(g, obj, drop: bool) -> str:
    which = obj.o_which
    t = obj.o_type
    if t == POTION:
        s = nameit(g, obj, "potion", g.p_colors[which], g.pot_info[which], nullstr)
    elif t == RING:
        s = nameit(g, obj, "ring", g.r_stones[which], g.ring_info[which], ring_num)
    elif t == STICK:
        s = nameit(g, obj, g.ws_type[which], g.ws_made[which], g.ws_info[which], charge_str)
    elif t == SCROLL:
        if obj.o_count == 1:
            s = "A scroll "
        else:
            s = "%d scrolls " % obj.o_count
        op = g.scr_info[which]
        if op.oi_know:
            s += "of %s" % op.oi_name
        elif op.oi_guess is not None:
            s += "called %s" % op.oi_guess
        else:
            s += "titled '%s'" % g.s_names[which]
    elif t == FOOD:
        if which == 1:
            if obj.o_count == 1:
                s = "A%s %s" % (vowelstr(g.fruit), g.fruit)
            else:
                s = "%d %ss" % (obj.o_count, g.fruit)
        elif obj.o_count == 1:
            s = "Some food"
        else:
            s = "%d rations of food" % obj.o_count
    elif t == WEAPON:
        sp = g.weap_info[which].oi_name
        if obj.o_count > 1:
            s = "%d " % obj.o_count
        else:
            s = "A%s " % vowelstr(sp)
        if obj.o_flags & ISKNOW:
            s += "%s %s" % (num(obj.o_hplus, obj.o_dplus, WEAPON), sp)
        else:
            s += sp
        if obj.o_count > 1:
            s += "s"
        if obj.o_label is not None:
            s += " called %s" % obj.o_label
    elif t == ARMOR:
        sp = g.arm_info[which].oi_name
        if obj.o_flags & ISKNOW:
            s = "%s %s [" % (num(tables.A_CLASS[which] - obj.o_arm, 0, ARMOR), sp)
            if not g.terse:
                s += "protection "
            s += "%d]" % (10 - obj.o_arm)
        else:
            s = sp
        if obj.o_label is not None:
            s += " called %s" % obj.o_label
    elif t == AMULET:
        s = "The Amulet of Yendor"
    elif t == GOLD:
        s = "%d Gold pieces" % obj.o_goldval
    else:
        # The original (non-MASTER build) leaves the old prbuf content; the remake gives a definite name and logs it
        g.add_log("bizarre_item", obj.o_pos.tup(), f"inv_name of type {t!r}")
        s = "Something bizarre %s" % io.unctrl(t)
    if g.inv_describe:
        if obj is g.cur_armor:
            s += " (being worn)"
        if obj is g.cur_weapon:
            s += " (weapon in hand)"
        if obj is g.cur_ring[LEFT]:
            s += " (on left hand)"
        elif obj is g.cur_ring[RIGHT]:
            s += " (on right hand)"
    if drop and "A" <= s[:1] <= "Z":
        s = s[0].lower() + s[1:]
    elif not drop and "a" <= s[:1] <= "z":
        s = s[0].upper() + s[1:]
    s = s[:1023]
    g.prbuf = s
    return Txt(s, _item_rec(g, obj, drop))


_LOOK_CAT = {POTION: "color", RING: "stone"}


def _item_rec(g, obj, drop: bool) -> Rec:
    """The structured record of inv_name (display only; the English is rendered by msgcat's 'item' and must match
    inv_name above exactly)."""
    which = obj.o_which
    t = obj.o_type
    a = {"t": t, "n": obj.o_count, "drop": drop}
    if t in (POTION, RING, STICK):
        if t == POTION:
            op, look, cat = g.pot_info[which], g.p_colors[which], "potion"
            a["look"] = word("color", look).rec
            a["kind"] = "potion"
        elif t == RING:
            op, look, cat = g.ring_info[which], g.r_stones[which], "ring"
            a["look"] = word("stone", look).rec
            a["kind"] = "ring"
            if (obj.o_flags & ISKNOW) and which in (R_PROTECT, R_ADDSTR, R_ADDDAM, R_ADDHIT):
                a["bonus"] = obj.o_arm
        else:
            op, look, cat = g.ws_info[which], g.ws_made[which], "stick"
            kind = g.ws_type[which]
            a["look"] = word("wood" if kind == "staff" else "metal", look).rec
            a["kind"] = kind
            if obj.o_flags & ISKNOW:
                a["charges"] = obj.o_charges
                a["terse"] = g.terse
        if op.oi_know:
            a["real"] = word(cat, op.oi_name).rec
        elif op.oi_guess is not None:
            a["guess"] = op.oi_guess
    elif t == SCROLL:
        op = g.scr_info[which]
        if op.oi_know:
            a["real"] = word("scroll", op.oi_name).rec
        elif op.oi_guess is not None:
            a["guess"] = op.oi_guess
        else:
            a["title"] = g.s_names[which]
    elif t == FOOD:
        if which == 1:
            a["fruit"] = word("fruit", g.fruit).rec
    elif t == WEAPON:
        a["name"] = word("weapon", g.weap_info[which].oi_name).rec
        if obj.o_flags & ISKNOW:
            a["plus"] = (obj.o_hplus, obj.o_dplus)
        if obj.o_label is not None:
            a["label"] = obj.o_label
    elif t == ARMOR:
        a["name"] = word("armor", g.arm_info[which].oi_name).rec
        if obj.o_flags & ISKNOW:
            a["plus"] = tables.A_CLASS[which] - obj.o_arm
            a["ac"] = 10 - obj.o_arm
            a["terse"] = g.terse
        if obj.o_label is not None:
            a["label"] = obj.o_label
    elif t == GOLD:
        a["gold"] = obj.o_goldval
    elif t != AMULET:
        a["t"] = "bizarre"
        a["ch"] = io.unctrl(t)
    use = []
    if g.inv_describe:
        if obj is g.cur_armor:
            use.append("worn")
        if obj is g.cur_weapon:
            use.append("wield")
        if obj is g.cur_ring[LEFT]:
            use.append("left")
        elif obj is g.cur_ring[RIGHT]:
            use.append("right")
    if use:
        a["use"] = tuple(use)
    return Rec("item", a)


# ================================================================ dropping (spec 06 §10.3)

def drop(g):
    """Generator: the 'd' command."""
    from .pack import get_item, leave_pack
    ch = g.chat(g.hero.y, g.hero.x)
    if ch != FLOOR and ch != PASSAGE:
        g.after = False
        io.msgf(g, "drop.occupied")
        return
    obj = yield from get_item(g, "drop", 0)
    if obj is None:
        return
    if not dropcheck(g, obj):
        return
    obj = leave_pack(g, obj, True, not ismult(obj.o_type))
    g.lvl_obj.insert(0, obj)
    g.set_chat(g.hero.y, g.hero.x, obj.o_type)
    g.set_flat(g.hero.y, g.hero.x, g.flat(g.hero.y, g.hero.x) | F_DROPPED)
    obj.o_pos.copy_from(g.hero)
    if obj.o_type == AMULET:
        g.amulet = False
    io.msgf(g, "drop.done", item=inv_name(g, obj, True))


def dropcheck(g, obj) -> bool:
    from .misc import chg_str
    from .armor import waste_time
    from . import daemon
    if obj is None:
        return True
    if (obj is not g.cur_armor and obj is not g.cur_weapon
            and obj is not g.cur_ring[LEFT] and obj is not g.cur_ring[RIGHT]):
        return True
    if obj.o_flags & ISCURSED:
        io.msgf(g, "cursed")
        return False
    if obj is g.cur_weapon:
        g.cur_weapon = None
    elif obj is g.cur_armor:
        waste_time(g)
        g.cur_armor = None
    else:
        g.cur_ring[LEFT if obj is g.cur_ring[LEFT] else RIGHT] = None
        if obj.o_which == R_ADDSTR:
            chg_str(g, -obj.o_arm)
        elif obj.o_which == R_SEEINVIS:
            from .daemons import unsee
            if g.options.fix_seeinvis and daemon.find_slot(g, "unsee") is not None:
                pass               # Q-24 fix switch: the potion's effect stays, taking off the ring does not affect it
            else:
                unsee(g)
                daemon.extinguish(g, "unsee")
    return True


# ================================================================ creation (spec 06 §2)

def pick_one(g, info, nitems: int) -> int:
    """Pick an entry from a (cumulative) probability table; returns 0 when nothing is found."""
    i = g.rng.rnd(100)
    for k in range(nitems):
        if i < info[k].oi_prob:
            return k
    return 0


def new_thing(g) -> Item:
    """Create a random object (spec 06 §2)."""
    rng = g.rng
    cur = new_item(g)
    cur.o_hplus = 0
    cur.o_dplus = 0
    cur.o_damage = "0x0"
    cur.o_hurldmg = "0x0"
    cur.o_arm = 11
    cur.o_count = 1
    cur.o_group = 0
    cur.o_flags = 0
    kind = 2 if g.no_food > 3 else pick_one(g, g.things, NUMTHINGS)
    if kind == 0:
        cur.o_type = POTION
        cur.o_which = pick_one(g, g.pot_info, MAXPOTIONS)
    elif kind == 1:
        cur.o_type = SCROLL
        cur.o_which = pick_one(g, g.scr_info, MAXSCROLLS)
    elif kind == 2:
        cur.o_type = FOOD
        g.no_food = 0
        if rng.rnd(10) != 0:
            cur.o_which = 0
        else:
            cur.o_which = 1
    elif kind == 3:
        init_weapon(g, cur, pick_one(g, g.weap_info, MAXWEAPONS))
        r = rng.rnd(100)
        if r < 10:
            cur.o_flags |= ISCURSED
            cur.o_hplus -= rng.rnd(3) + 1
        elif r < 15:
            cur.o_hplus += rng.rnd(3) + 1
    elif kind == 4:
        cur.o_type = ARMOR
        cur.o_which = pick_one(g, g.arm_info, MAXARMORS)
        cur.o_arm = tables.A_CLASS[cur.o_which]
        r = rng.rnd(100)
        if r < 20:
            cur.o_flags |= ISCURSED
            cur.o_arm += rng.rnd(3) + 1
        elif r < 28:
            cur.o_arm -= rng.rnd(3) + 1
    elif kind == 5:
        cur.o_type = RING
        cur.o_which = pick_one(g, g.ring_info, MAXRINGS)
        if cur.o_which in (R_ADDSTR, R_PROTECT, R_ADDHIT, R_ADDDAM):
            cur.o_arm = rng.rnd(3)
            if cur.o_arm == 0:
                cur.o_arm = -1
                cur.o_flags |= ISCURSED
        elif cur.o_which in (R_AGGR, R_TELEPORT):
            cur.o_flags |= ISCURSED
    elif kind == 6:
        cur.o_type = STICK
        cur.o_which = pick_one(g, g.ws_info, MAXSTICKS)
        fix_stick(g, cur)
    return cur


# ================================================================ discoveries D (spec 08 §2.1)

def discovered(g):
    """Generator: the 'D' command. The shuffle uses ui_rng (Q-02)."""
    while True:
        disc_list = False
        if not g.terse:
            io.addmsg(g, "for ")
        io.addmsg(g, "what type")
        if not g.terse:
            io.addmsg(g, " of object do you want a list")
        io.msg(g, "? (* for all)", R("disc.prompt", terse=g.terse))
        ch = yield from io.readchar(g, "char")
        if ch == ESCAPE:
            io.msg(g, "")
            return
        if ch in (POTION, SCROLL, RING, STICK, "*"):
            disc_list = True
        elif g.terse:
            io.msgf(g, "disc.notype")
        else:
            io.msgf(g, "disc.typeone", types="%s%s%s%s" % (POTION, SCROLL, RING, STICK))
        if disc_list:
            break
    if ch == "*":
        yield from print_disc(g, POTION)
        yield from add_line(g, "", None, R("blank"))
        yield from print_disc(g, SCROLL)
        yield from add_line(g, "", None, R("blank"))
        yield from print_disc(g, RING)
        yield from add_line(g, "", None, R("blank"))
        yield from print_disc(g, STICK)
        yield from end_line(g)
    else:
        yield from print_disc(g, ch)
        yield from end_line(g)


def print_disc(g, type_: str):
    """Generator."""
    if type_ == SCROLL:
        maxnum, info = MAXSCROLLS, g.scr_info
    elif type_ == POTION:
        maxnum, info = MAXPOTIONS, g.pot_info
    elif type_ == RING:
        maxnum, info = MAXRINGS, g.ring_info
    else:
        maxnum, info = MAXSTICKS, g.ws_info
    order = set_order(g, maxnum)
    obj = Item(0)                      # print_disc's static THING obj (takes no uid)
    obj.o_count = 1
    obj.o_flags = 0
    num_found = 0
    for i in range(maxnum):
        if info[order[i]].oi_know or info[order[i]].oi_guess is not None:
            obj.o_type = type_
            obj.o_which = order[i]
            name = inv_name(g, obj, False)
            yield from add_line(g, "%s", name, name.rec)
            num_found += 1
    if num_found == 0:
        yield from add_line(g, nothing(g, type_), None,
                            R("disc.nothing", terse=g.terse, type=type_))


def set_order(g, numthings: int) -> list[int]:
    order = list(range(numthings))
    for i in range(numthings, 0, -1):
        r = g.ui_rng.rnd(i)
        order[i - 1], order[r] = order[r], order[i - 1]
    return order


def nothing(g, type_: str) -> str:
    s = "Nothing" if g.terse else "Haven't discovered anything"
    if type_ != "*":
        tystr = {POTION: "potion", SCROLL: "scroll", RING: "ring", STICK: "stick"}.get(type_)
        s += " about any %ss" % tystr
    g.prbuf = s
    return s


# ================================================================ overlay lists (things.c add_line / end_line)

def _fmt(fmt, arg) -> str:
    if fmt is None:
        return ""
    return fmt % arg if arg is not None else fmt


def add_line(g, fmt, arg, rec=None):
    """Generator. fmt None means "end this page". Returns ESCAPE or ~ESCAPE.
    rec: the structured record of this line (display only)."""
    if g.line_cnt == 0:
        g.overlay = []
        g.overlay_recs = []
        if g.inv_type == INV_SLOW:
            g.mpos = 0
    if g.inv_type == INV_SLOW:
        if fmt is not None and fmt != "":
            if io.msg(g, _fmt(fmt, arg), rec) == ESCAPE:
                return ESCAPE
        g.line_cnt += 1
    else:
        if g.addline_maxlen < 0:
            g.addline_maxlen = len(PRESS_SPACE)
        if g.line_cnt >= LINES - 1 or fmt is None:
            lrec = list(g.overlay_recs) + [R("press_space")]
            if g.inv_type == INV_OVER and fmt is None and not g.newpage:
                io.msg(g, "")
                lines = list(g.overlay) + [PRESS_SPACE]
                yield from io.wait_for(g, " ", "more", lines=lines, line_records=lrec)
            else:
                lines = list(g.overlay) + [PRESS_SPACE]
                yield from io.wait_for(g, " ", "more", lines=lines, line_records=lrec)
            g.overlay = []
            g.overlay_recs = []
            g.newpage = True
            g.line_cnt = 0
            g.addline_maxlen = len(PRESS_SPACE)
        if fmt is not None and not (g.line_cnt == 0 and fmt == ""):
            text = _fmt(fmt, arg)
            g.overlay.append(text)
            g.overlay_recs.append(rec)
            g.line_cnt += 1
            if g.addline_maxlen < len(text):
                g.addline_maxlen = len(text)
            g.lastfmt = fmt
            g.lastarg = arg
            g.lastrec = rec
    return ~27


def end_line(g):
    """Generator."""
    if g.inv_type != INV_SLOW:
        if g.line_cnt == 1 and not g.newpage:
            g.mpos = 0
            io.msg(g, _fmt(g.lastfmt, g.lastarg), g.lastrec)
            g.overlay = []
            g.overlay_recs = []
        else:
            yield from add_line(g, None, None)
    g.line_cnt = 0
    g.newpage = False
