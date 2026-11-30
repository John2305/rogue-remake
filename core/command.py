"""command.c: the command loop and the commands (spec 08 §2; spec 03 §1).

command() is a generator: wherever the original calls readchar() it yields an InputRequest. One call of
command() = one pass of the original main loop playit() (including the BEFORE / AFTER daemons); the remake
counts it as one turn (g.turn).
"""

from __future__ import annotations

from .const import (AFTER, BEFORE, CALLABLE, DOOR, ESCAPE, FLOOR, F_SEEN, F_TMASK, GOLD,
                    ISBLIND, ISHALU, ISHASTE, ISLEVIT, ISRUN, ISTARGET, LEFT, NTRAPS, PASSAGE,
                    PLAYER, POTION, RIGHT, RING, R_SEARCH, R_TELEPORT, SCROLL, SEEMONST, STAIRS,
                    STICK, TRAP, FOOD, WEAPON, ARMOR, AMULET, isupper)
from . import daemon, io, tables
from .io import msg, addmsg, endmsg, readchar, unctrl
from .msgrec import R, word


def ctrl(c: str) -> str:
    return chr(ord(c) & 0o37)


# Commands that keep a count prefix (the switch in command.c)
COUNT_OK = set("\x02\x08\x0a\x0b\x0c\x0e\x15\x19") | set(".abhjklmnqrstuyzBCHIJKLNUY")
CTRL_DIRS = {ctrl(c): c for c in "HJKLYUBN"}
MOVES = {"h": (0, -1), "j": (1, 0), "k": (-1, 0), "l": (0, 1),
         "y": (-1, -1), "u": (-1, 1), "b": (1, -1), "n": (1, 1)}
RELEASE = "5.4.4"


def command(g, resume: bool = False):
    """Generator: one call of command().

    The original's local variable ntimes lives in g.cmd_ntimes, so a game stopped at a command key read is
    fully described by g: resume=True continues directly from that read (used by Game.clone() snapshots,
    see game.py).
    """
    p = g.player
    if not resume:
        g.cmd_ntimes = 1
        if p.t_flags & ISHASTE:
            g.cmd_ntimes += 1
        daemon.do_daemons(g, BEFORE)
        daemon.do_fuses(g, BEFORE)
    while resume or g.cmd_ntimes:
        if resume:
            resume = False
            need_read = True                 # restored snapshot: stopped at the read below
        else:
            g.cmd_ntimes -= 1
            g.again = False
            if g.has_hit:
                endmsg(g)
                g.has_hit = False
            look(g, True)
            if not g.running:
                g.door_stop = False
            io.status(g)
            g.lastscore = g.purse
            g.take = "\0"
            g.after = True
            need_read = False
            if not g.no_command:
                if g.running or g.to_death:
                    ch = g.runch
                elif g.count:
                    ch = g.countch
                else:
                    need_read = True
            else:
                ch = "."
                g.food_unseen = True         # display only: a turn the player could not act (hunger estimate)
        if need_read:
            ch = yield from readchar(g, "command")
            g.cmd_start = g.cur_keypos               # added by the remake: where this command's first key is in the recording (for saving)
            g.move_on = False
            if g.mpos != 0:
                msg(g, "")
        if g.no_command:
            g.no_command -= 1
            if g.no_command == 0:
                p.t_flags |= ISRUN
                io.msgf(g, "move.again")
        else:
            g.newcount = False
            if "0" <= ch <= "9":
                g.count = 0
                g.newcount = True
                while "0" <= ch <= "9":
                    g.count = g.count * 10 + (ord(ch) - ord("0"))
                    if g.count > 255:
                        g.count = 255
                    ch = yield from readchar(g, "count")
                g.countch = ch
                if ch not in COUNT_OK:
                    g.count = 0
            if g.count and not g.running:
                g.count -= 1
            if ch != "a" and ch != ESCAPE and not (g.running or g.count or g.to_death):
                g.l_last_comm = g.last_comm
                g.l_last_dir = g.last_dir
                g.l_last_pick = g.last_pick
                g.last_comm = ch
                g.last_dir = "\0"
                g.last_pick = None
            while ch is not None:                  # label `over`
                ch = yield from execute(g, ch)
            if not g.running:
                g.door_stop = False
        if g.take != "\0":
            pick_up(g, g.take)
        if not g.running:
            g.door_stop = False
        if not g.after:
            g.cmd_ntimes += 1
    daemon.do_daemons(g, AFTER)
    daemon.do_fuses(g, AFTER)
    if g.isring(LEFT, R_SEARCH):
        search(g)
    elif g.isring(LEFT, R_TELEPORT) and g.rng.rnd(50) == 0:
        teleport(g)
    if g.isring(RIGHT, R_SEARCH):
        search(g)
    elif g.isring(RIGHT, R_TELEPORT) and g.rng.rnd(50) == 0:
        teleport(g)
    g.turn += 1


def execute(g, ch: str):
    """Generator: execute one command (the switch after `over:` in command()).
    Returns None, or a new key meaning `goto over`."""
    p = g.player
    hero = g.hero
    if ch == ",":
        obj = None
        for o in g.lvl_obj:
            if o.o_pos.y == hero.y and o.o_pos.x == hero.x:
                obj = o
                break
        if obj is not None:
            if not levit_check(g):
                pick_up(g, obj.o_type)
        else:
            if not g.terse:
                addmsg(g, "there is ")
            addmsg(g, "nothing here")
            if not g.terse:
                addmsg(g, " to pick up")
            endmsg(g, R("pickup.nothing", terse=g.terse))
    elif ch == "!":
        # shell(): the remake starts no shell, but waits for Enter at the end as the original does (wait_for('\n'))
        g.after = False
        yield from io.wait_for(g, "\n", "more", lines=["[Press return to continue]"],
                               line_records=[R("press_return")])
    elif ch in MOVES:
        dy, dx = MOVES[ch]
        do_move(g, dy, dx)
    elif ch in "HJKLYUBN" and len(ch) == 1:
        do_run(g, ch.lower())
    elif ch in CTRL_DIRS:
        if not (p.t_flags & ISBLIND):
            g.door_stop = True
            g.firstmove = True
        if g.count and not g.newcount:
            ch = g.direction
        else:
            ch = chr(ord(ch) + ord("A") - 1)
            g.direction = ch
        return ch
    elif ch == "F" or ch == "f":
        if ch == "F":
            g.kamikaze = True
        ok = yield from get_dir(g)
        if not ok:
            g.after = False
            if g.options.fix_kamikaze:           # Q-20 fix switch
                g.kamikaze = False
            return None
        g.delta.y += hero.y
        g.delta.x += hero.x
        mp = g.moat_s(g.delta.y, g.delta.x)      # Q-71: out of bounds counts as no monster
        if mp is None or (not see_monst(g, mp) and not (p.t_flags & SEEMONST)):
            if not g.terse:
                addmsg(g, "I see ")
            msg(g, "no monster there", R("fight.nomonster", terse=g.terse))
            g.after = False
            if g.options.fix_kamikaze:
                g.kamikaze = False
        elif diag_ok(g, hero, g.delta):
            g.to_death = True
            g.max_hit = 0
            mp.t_flags |= ISTARGET
            g.runch = g.dir_ch
            return g.dir_ch
        elif g.options.fix_kamikaze:             # Q-21: the original does nothing here (and the turn is used)
            g.kamikaze = False
    elif ch == "t":
        ok = yield from get_dir(g)
        if not ok:
            g.after = False
        else:
            yield from missile(g, g.delta.y, g.delta.x)
    elif ch == "a":
        if g.last_comm == "\0":
            io.msgf(g, "again.none")
            g.after = False
        else:
            g.again = True
            return g.last_comm
    elif ch == "q":
        yield from quaff(g)
    elif ch == "Q":
        g.after = False
        g.q_comm = True
        yield from io.quit_cmd(g)
        g.q_comm = False
    elif ch == "i":
        g.after = False
        yield from inventory(g, g.pack, 0)
    elif ch == "I":
        g.after = False
        yield from picky_inven(g)
    elif ch == "d":
        yield from drop(g)
    elif ch == "r":
        yield from read_scroll(g)
    elif ch == "e":
        yield from eat(g)
    elif ch == "w":
        yield from wield(g)
    elif ch == "W":
        yield from wear(g)
    elif ch == "T":
        take_off(g)
    elif ch == "P":
        yield from ring_on(g)
    elif ch == "R":
        yield from ring_off(g)
    elif ch == "o":
        yield from option(g)
        g.after = False
    elif ch == "c":
        yield from call(g)
        g.after = False
    elif ch == ">":
        g.after = False
        d_level(g)
    elif ch == "<":
        g.after = False
        u_level(g)
    elif ch == "?":
        g.after = False
        yield from help_cmd(g)
    elif ch == "/":
        g.after = False
        yield from identify(g)
    elif ch == "s":
        search(g)
    elif ch == "z":
        ok = yield from get_dir(g)
        if ok:
            yield from do_zap(g)
        else:
            g.after = False
    elif ch == "D":
        g.after = False
        yield from discovered(g)
    elif ch == ctrl("P"):
        g.after = False
        # Q-72: the original's msg(huh) uses the previous message as a printf format (UB with %); shown literally here
        io.replay_msg(g, g.huh, g.huh_parts)
    elif ch == ctrl("R"):
        g.after = False
    elif ch == "v":
        g.after = False
        io.msgf(g, "version", release=RELEASE)
    elif ch == "S":
        g.after = False
        yield from save_game(g)
    elif ch == ".":
        pass
    elif ch == " ":
        g.after = False
    elif ch == "^":
        g.after = False
        ok = yield from get_dir(g)
        if ok:
            g.delta.y += hero.y
            g.delta.x += hero.x
            dy, dx = g.delta.y, g.delta.x
            if not g.terse:
                addmsg(g, "You have found ")
            if g.chat_s(dy, dx) != TRAP:             # Q-71: out of bounds counts as rock
                msg(g, "no trap there", R("trapid.none", terse=g.terse))
            elif p.t_flags & ISHALU:
                tn = word("trap", tables.TR_NAME[g.ui_rng.rnd(NTRAPS)])      # Q-02
                msg(g, tn, R("trapid", trap=tn.rec, terse=g.terse))
            else:
                i = g._idx(dy, dx)
                tn = word("trap", tables.TR_NAME[g.p_flags[i] & F_TMASK])
                msg(g, tn, R("trapid", trap=tn.rec, terse=g.terse))
                g.p_flags[i] |= F_SEEN
    elif ch == ESCAPE:
        g.door_stop = False
        g.count = 0
        g.after = False
        g.again = False
    elif ch == "m":
        g.move_on = True
        ok = yield from get_dir(g)
        if not ok:
            g.after = False
        else:
            g.countch = g.dir_ch
            return g.dir_ch
    elif ch == ")":
        current(g, g.cur_weapon, "wielding", None)
    elif ch == "]":
        current(g, g.cur_armor, "wearing", None)
    elif ch == "=":
        current(g, g.cur_ring[LEFT], "wearing", "(L)" if g.terse else "on left hand")
        current(g, g.cur_ring[RIGHT], "wearing", "(R)" if g.terse else "on right hand")
    elif ch == "@":
        g.stat_msg = True
        io.status(g)
        g.stat_msg = False
        g.after = False
    else:
        g.after = False
        illcom(g, ch)
    return None


def illcom(g, ch: str) -> None:
    g.save_msg = False
    g.count = 0
    io.msgf(g, "illegal", ch=unctrl(ch))
    g.save_msg = True


def search(g) -> None:
    """Spec 08 §4.8."""
    from .misc import look
    hero = g.hero
    p = g.player
    ey = hero.y + 1
    ex = hero.x + 1
    probinc = 3 if (p.t_flags & ISHALU) else 0
    probinc += 2 if (p.t_flags & ISBLIND) else 0
    found = False
    rng = g.rng
    for y in range(hero.y - 1, ey + 1):
        for x in range(hero.x - 1, ex + 1):
            if y == hero.y and x == hero.x:
                continue
            if not g.inmap(y, x):                # Q-71: out of bounds is treated as F_REAL rock
                continue
            i = g._idx(y, x)
            fp = g.p_flags[i]
            if fp & 0x10:                        # F_REAL
                continue
            c = g.p_ch[i]
            if c in ("|", "-"):
                if rng.rnd(5 + probinc) != 0:
                    continue
                g.p_ch[i] = DOOR
                io.msgf(g, "search.door")
            elif c == FLOOR:
                if rng.rnd(2 + probinc) != 0:
                    continue
                g.p_ch[i] = TRAP
                if not g.terse:
                    addmsg(g, "you found ")
                if p.t_flags & ISHALU:
                    tn = word("trap", tables.TR_NAME[g.ui_rng.rnd(NTRAPS)])       # Q-02
                    msg(g, tn, R("search.trap", trap=tn.rec, terse=g.terse))
                else:
                    tn = word("trap", tables.TR_NAME[fp & F_TMASK])
                    msg(g, tn, R("search.trap", trap=tn.rec, terse=g.terse))
                    g.p_flags[i] |= F_SEEN
            elif c == " ":
                if rng.rnd(3 + probinc) != 0:
                    continue
                g.p_ch[i] = PASSAGE
            else:
                continue
            # foundone:
            found = True
            g.p_flags[i] |= 0x10
            g.count = 0
            g.running = False
    if found:
        look(g, False)


# ================================================================ help / identify

def _expand_tabs(s: str, col: int = 0) -> str:
    out = []
    c = col
    for ch in s:
        if ch == "\t":
            n = 8 - (c % 8)
            out.append(" " * n)
            c += n
        else:
            out.append(ch)
            c += 1
    return "".join(out)


HELPSTR = tables.HELPSTR


def help_cmd(g):
    """Generator: the '?' command."""
    io.msgf(g, "help.prompt")
    helpch = yield from readchar(g, "char")
    g.mpos = 0
    if helpch != "*":
        for hch, desc, _pr in HELPSTR:
            if hch == helpch:
                g.lower_msg = True
                msg(g, "%s%s" % (unctrl(hch), desc), R("help", key=unctrl(hch), d=desc))
                g.lower_msg = False
                return
        io.msgf(g, "help.unknown", ch=unctrl(helpch))
        return
    numprint = sum(1 for e in HELPSTR if e[2])
    if numprint & 1:
        numprint += 1
    numprint //= 2
    if numprint > 23:
        numprint = 23
    rows = [""] * 24
    recs = [[None, None] for _ in range(24)]
    cnt = 0
    for hch, desc, pr in HELPSTR:
        if not pr:
            continue
        r = cnt % numprint
        col = 40 if cnt >= numprint else 0
        text = (unctrl(hch) if hch != "\0" else "") + desc
        line = rows[r].ljust(col)[:col] if col else ""
        rows[r] = (line + _expand_tabs(text, col))[:80]
        recs[r][1 if col else 0] = R("help", key=unctrl(hch) if hch != "\0" else "", d=desc)
        cnt += 1
        if cnt >= numprint * 2:
            break
    rows[23] = "--Press space to continue--"
    lrec = [R("help.row", cols=tuple(c)) if (c[0] or c[1]) else R("blank") for c in recs]
    lrec[23] = R("press_space")
    yield from io.wait_for(g, " ", "more", lines=rows, line_records=lrec)
    msg(g, "")


IDENT_LIST = (
    ("|", "wall of a room"), ("-", "wall of a room"), (GOLD, "gold"), (STAIRS, "a staircase"),
    (DOOR, "door"), (FLOOR, "room floor"), (PLAYER, "you"), (PASSAGE, "passage"),
    (TRAP, "trap"), (POTION, "potion"), (SCROLL, "scroll"), (FOOD, "food"),
    (WEAPON, "weapon"), (" ", "solid rock"), (ARMOR, "armor"), (AMULET, "the Amulet of Yendor"),
    (RING, "ring"), (STICK, "wand or staff"),
)


def identify(g):
    """Generator: the '/' command."""
    io.msgf(g, "what.prompt")
    ch = yield from readchar(g, "char")
    g.mpos = 0
    if ch == ESCAPE:
        msg(g, "")
        return
    if isupper(ch):
        s = word("monster", tables.MONSTERS[ord(ch) - ord("A")].name)
    else:
        s = word("ident", "unknown character")
        for hc, desc in IDENT_LIST:
            if hc == ch:
                s = word("ident", desc)
                break
    io.msgf(g, "what", ch=unctrl(ch), desc=s)


# ================================================================ stairs

def d_level(g) -> None:
    from .new_level import new_level
    if levit_check(g):
        return
    if g.chat(g.hero.y, g.hero.x) != STAIRS:
        io.msgf(g, "stairs.nodown")
    else:
        g.level += 1
        g.seenstairs = False
        new_level(g)
        g.events.append(("new_level", {"level": g.level}))


def u_level(g) -> None:
    from .new_level import new_level
    from .rip import total_winner
    if levit_check(g):
        return
    if g.chat(g.hero.y, g.hero.x) == STAIRS:
        if g.amulet:
            g.level -= 1
            if g.level == 0:
                total_winner(g)
            new_level(g)
            io.msgf(g, "stairs.up")
            g.events.append(("new_level", {"level": g.level}))
        else:
            io.msgf(g, "stairs.blocked")
    else:
        io.msgf(g, "stairs.noup")


def levit_check(g) -> bool:
    if not (g.player.t_flags & ISLEVIT):
        return False
    io.msgf(g, "levit")
    return True


# ================================================================ naming / current equipment

def call(g):
    """Generator: the 'c' command."""
    from .pack import get_item
    obj = yield from get_item(g, "call", CALLABLE)
    if obj is None:
        return
    t = obj.o_type
    op = None
    if t in (RING, POTION, SCROLL, STICK):
        if t == RING:
            op, elsewise = g.ring_info[obj.o_which], g.r_stones[obj.o_which]
        elif t == POTION:
            op, elsewise = g.pot_info[obj.o_which], g.p_colors[obj.o_which]
        elif t == SCROLL:
            op, elsewise = g.scr_info[obj.o_which], g.s_names[obj.o_which]
        else:
            op, elsewise = g.ws_info[obj.o_which], g.ws_made[obj.o_which]
        know = op.oi_know
        guess = op.oi_guess
        if guess is not None:
            elsewise = guess
        from_guess = guess is not None
    elif t == FOOD:
        io.msgf(g, "call.food")
        return
    else:
        know = None
        guess = obj.o_label
        elsewise = obj.o_label
        from_guess = elsewise is not None
    if know is not None and know:
        io.msgf(g, "call.known")
        return
    if elsewise is not None and from_guess:          # original: elsewise == *guess (pointer equality)
        if not g.terse:
            addmsg(g, "Was ")
        msg(g, 'called "%s"' % elsewise, R("call.was", name=elsewise, terse=g.terse))
    io.msgf(g, "call.prompt", terse=g.terse)
    g.prbuf = elsewise if elsewise is not None else ""
    st, s = yield from io.get_str(g, g.prbuf)
    g.prbuf = s
    if st == 0:
        if op is not None:
            op.oi_guess = s
        else:
            obj.o_label = s


def current(g, cur, how: str, where) -> None:
    from .things import inv_name
    g.after = False
    if cur is not None:
        if not g.terse:
            addmsg(g, "you are %s (" % how)
        g.inv_describe = False
        name = inv_name(g, cur, True)
        addmsg(g, "%s) %s" % (cur.o_packch, name))
        g.inv_describe = True
        if where:
            addmsg(g, " %s" % where)
        endmsg(g, R("current", how=how, letter=cur.o_packch, item=name.rec, where=where,
                    terse=g.terse))
    else:
        if not g.terse:
            addmsg(g, "you are ")
        addmsg(g, "%s nothing" % how)
        if where:
            addmsg(g, " %s" % where)
        endmsg(g, R("current.none", how=how, where=where, terse=g.terse))


# Module-level imports at the end (none of these modules imports command; this only avoids an import per command)
from .move import do_move, do_run  # noqa: E402
from .chase import see_monst, diag_ok  # noqa: E402
from .misc import get_dir, eat, look  # noqa: E402
from .pack import pick_up, inventory, picky_inven  # noqa: E402
from .things import drop, discovered  # noqa: E402
from .weapons import wield, missile  # noqa: E402
from .armor import wear, take_off  # noqa: E402
from .rings import ring_on, ring_off  # noqa: E402
from .potions import quaff  # noqa: E402
from .scrolls import read_scroll  # noqa: E402
from .sticks import do_zap  # noqa: E402
from .optcmd import option  # noqa: E402
from .save import save_game  # noqa: E402
from .wizard import teleport  # noqa: E402
