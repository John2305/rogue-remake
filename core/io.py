"""Message line, status line and key reading (io.c: msg / addmsg / endmsg / doadd / status / readchar /
wait_for; options.c get_str; main.c quit).

Input model: wherever the original calls readchar(), the remake's generator yields an InputRequest and
Game.send() sends the key back in. Every key-reading function is a generator and callers must `yield from` it
(tests/test_generators.py checks this on the syntax tree).

--More-- (endmsg): the original calls wait_for(' ') here and reads keys until a space. The remake **does not
stop here** (messages are returned all at once); it only looks at the keys of this send() not read yet (g.inbuf):
  - the next key is a space: read it (as if the player pressed space);
  - the next key is Ctrl-C ('\\x03'): read it and run quit() as the original does ("really quit?" reads one
    more key; anything but 'y' sets count = 0 and to_death = FALSE, i.e. stops a repeat count and f/F
    fighting), then keep waiting for a space (same rules). When msg_esc is true (only the slow inventory),
    the original readchar() returns ESC after quit(), so this aborts like ESC as well;
  - msg_esc is true (only the slow inventory) and the next key is ESC: read it and abort (the original's
    return ESCAPE);
  - anything else (no pending key, or some other key next): treated as a space, no key is read.
So without interruptions the messages of a multi-turn command come back at once; to interrupt at the k-th
--More--, follow the command keys with k-1 spaces and '\\x03' 'n' (see core.actions.interrupt_keys).
"""

from __future__ import annotations

from .const import ESCAPE, NUMCOLS, STATLINE
from .views import InputRequest
from .msgrec import MsgRecord, Part, Rec, Txt, rec_of
from . import msgcat

MAXMSG = NUMCOLS - len("--More--") - 1     # sizeof "--More--" including the final NUL = 9 -> 71
CTRL_C = "\x03"


class GameOver(Exception):
    """The game is over (death, quit, win, save). Raised from any depth and caught by Game.send()."""

    def __init__(self, reason: str, monst: str = "\0", detail: dict | None = None) -> None:
        super().__init__(reason)
        self.reason = reason          # 'killed' | 'quit' | 'won' | 'saved' | 'anomaly'
        self.monst = monst
        self.detail = detail or {}


def _islower(c: str) -> bool:
    return "a" <= c <= "z"


def unctrl(ch: str) -> str:
    """curses unctrl(): control characters show as ^X, DEL as ^?."""
    o = ord(ch) if ch else 0
    if o < 32:
        return "^" + chr(o + 64)
    if o == 127:
        return "^?"
    if o >= 128:
        return "M-" + unctrl(chr(o - 128))
    return ch


# ================================================================ messages
#
# Structured records (core/msgrec.py): each doadd appends a part [rec, text, split]. A part whose rec is None is
# "not registered yet"; the next call that brings a record (the rec argument of addmsg / msg / endmsg, or tag())
# merges it with the unregistered parts right before it into one part sharing that record. So a sentence built by
# several addmsg calls only needs the record on the last call (or a later tag).
# The original's line splitting (doadd calls endmsg first when len + newpos >= MAXMSG) can split one part over
# two messages: the last part of the first is marked 'head', the first part of the second 'tail'. The English
# text is produced exactly as in the original; the records only come along with it.

def msg(g, s: str, rec=None) -> int:
    """msg(fmt, ...): the caller formats the string first. Returns ESCAPE or ~ESCAPE (as the original).
    rec: the record of this text (Rec or Txt); without it the text is plain English (no structured record)."""
    if s == "":
        g.screen.clrtoeol(0, 0)
        g.mpos = 0
        g.row0 = None
        return ~27
    doadd(g, s, rec if rec is not None else _RAW)
    return endmsg(g)


def msgf(g, mid: str, **args) -> int:
    """Show a message by its id: the English comes from the templates in core/msgcat.py; Txt arguments are replaced
    by their records in the record."""
    s, rec = fmt(mid, args)
    return msg(g, s, rec)


def addmsgf(g, mid: str, **args) -> None:
    s, rec = fmt(mid, args)
    doadd(g, s, rec)


def fmt(mid: str, args: dict):
    s = msgcat.render_en(mid, args)
    return s, Rec(mid, {k: rec_of(v) for k, v in args.items()})


def addmsg(g, s: str, rec=None) -> None:
    doadd(g, s, rec)


def tag(g, rec) -> None:
    """Register a record for the unregistered parts at the end (see above)."""
    _tag(g, rec)


_RAW = "raw"           # msg() without a record: this part is definitely plain English (no later record expected)


def doadd(g, s: str, rec=None) -> None:
    if len(s) + g.newpos >= MAXMSG:
        endmsg(g)
    g.msgbuf += s
    g.newpos = len(g.msgbuf)
    g.msgparts.append([None, s, ""])
    if rec is not None:
        _tag(g, rec)


def _tag(g, rec) -> None:
    parts = g.msgparts
    if rec is _RAW:
        # Definitely plain English: register only this last part (earlier unregistered parts become plain too)
        for p in parts:
            if p[0] is None:
                p[0] = _RAW
        return
    if isinstance(rec, Txt):
        rec = rec.rec
    i = len(parts)
    while i > 0 and parts[i - 1][0] is None:
        i -= 1
    if i == len(parts):
        return
    text = "".join(p[1] for p in parts[i:])
    split = ""
    if i == 0 and g.msg_carry is not None:
        # This part started in the previous message (the original's line split)
        mi, pi = g.msg_carry
        prev = g.msg_records[mi][0]
        head = "".join(p[1] for p in prev[pi:])
        del prev[pi:]
        prev.append([rec, head, "head"])
        split = "tail"
        g.msg_carry = None
    del parts[i:]
    parts.append([rec, text, split])


def endmsg(g, rec=None) -> int:
    if rec is not None:
        _tag(g, rec)
    if g.save_msg:
        g.huh = g.msgbuf
        g.huh_parts = [p[:] for p in g.msgparts]
    if g.mpos:
        look(g, False)
        g.screen.addstr_wrap(0, g.mpos, "--More--")
        g.more_points.append(len(g.messages))
        g.more_esc.append(bool(g.msg_esc))
        if more_wait(g) == ESCAPE:
            g.msgbuf = ""
            g.msgparts = []
            g.mpos = 0
            g.newpos = 0
            g.row0 = None
            return ESCAPE
    buf = g.msgbuf
    cap = not g.lower_msg
    if buf and _islower(buf[0]) and cap and (len(buf) < 2 or buf[1] != ")"):
        buf = buf[0].upper() + buf[1:]
    # The original's mvaddstr(0, 0, msgbuf); clrtoeol(): a message reaching 80 columns wraps in curses, and
    # clrtoeol clears the line the cursor is on, i.e. the next one (row 1 is map memory). As in the original.
    cy, cx = g.screen.addstr_wrap(0, 0, buf)
    g.screen.clrtoeol(cy, cx)
    g.msg_cursor = (cy, cx)
    parts = g.msgparts
    carry = None
    if buf:
        g.messages.append(buf)
        g.msg_records.append([parts, cap])
        j = len(parts)
        while j > 0 and parts[j - 1][0] is None:
            j -= 1
        if j < len(parts):
            carry = (len(g.msg_records) - 1, j)
        g.row0 = (g.screen.row(0).rstrip(), _freeze(parts, cap))
    else:
        g.row0 = None
    g.msg_carry = carry
    g.msgparts = []
    g.mpos = g.newpos
    g.newpos = 0
    g.msgbuf = ""
    return ~27


def replay_msg(g, s: str, parts) -> int:
    """Ctrl-P: show huh again (together with its record)."""
    if s == "":
        return msg(g, s)
    doadd(g, s, _RAW)
    if parts and "".join(p[1] for p in parts) == s and g.msgparts and g.msgparts[-1][1] == s:
        g.msgparts[-1:] = [[(p[0] if p[0] is not _RAW else _RAW), p[1], ""] for p in parts]
    return endmsg(g)


def _freeze(parts, cap: bool) -> MsgRecord:
    return MsgRecord(tuple(Part(p[0] if isinstance(p[0], Rec) else None, p[1], p[2])
                           for p in parts), cap)


def take_records(g) -> tuple:
    """The message records of this step (one per g.messages entry), frozen as MsgRecord."""
    return tuple(_freeze(p, c) for p, c in g.msg_records)


def row0_record(g):
    """The record of what row 0 shows right now; None when row 0 has been overwritten (--More-- etc.)."""
    r = g.row0
    if r is None:
        return None
    if g.screen.row(0).rstrip() != r[0]:
        return None
    return r[1]


def more_wait(g) -> int:
    """"Wait for space" at a --More-- (see the module notes). Returns ESCAPE when ESC was pressed under msg_esc."""
    buf = g.inbuf
    while buf:
        k = buf[0]
        if k == " ":
            buf.popleft()
            return ~27
        if k == CTRL_C:
            buf.popleft()
            quit_sync(g)
            if g.msg_esc:
                # io.c endmsg: under msg_esc `while ((ch = readchar()) != ' ') if (ch == ESCAPE) ...`; readchar()
                # runs quit(0) on Ctrl-C and, if the game goes on, returns 27, i.e. ESC -> the slow inventory stops
                return ESCAPE
            continue
        if k == ESCAPE and g.msg_esc:
            buf.popleft()
            return ESCAPE
        return ~27
    return ~27


def flush_type(g) -> None:
    """mach_dep.c flush_type(): drop keys already typed but not read yet (in the remake: the rest of this send())."""
    g.inbuf.clear()


# ================================================================ reading keys

def readchar(g, kind: str = "command", item_type=None, lines=None, text: str = "",
             cursor: int = -1, line_records=None):
    """Generator: wait for a key. On Ctrl-C, as the original readchar(), run quit(0) first, then return ESC.
    text, cursor and line_records are for display only (the InputRequest fields of the same name) and change no state."""
    prompt = "" if kind == "command" else g.screen.row(0).rstrip()
    lr = tuple(line_records) if line_records else ()
    key = yield InputRequest(kind, prompt, item_type, tuple(lines) if lines else (), text, cursor,
                             lr)
    if key == CTRL_C:
        yield from quit_cmd(g)
        return ESCAPE
    return key


def wait_for(g, ch: str, kind: str = "more", lines=None, line_records=None):
    """Generator: read keys until ch is read (Enter also counts for '\\n')."""
    while True:
        c = yield from readchar(g, kind, lines=lines, line_records=line_records)
        if ch == "\n":
            if c in ("\n", "\r"):
                return
        elif c == ch:
            return


MAXINP = 50
ERASE_CHARS = ("\b", "\x7f")
KILL_CHAR = "\x15"


def disp_width(s: str) -> int:
    """Display width: full-width characters such as CJK (East Asian Width W / F) count 2, others 1 (for ASCII
    this equals the number of characters). Q-76: get_str's length limit uses it (the original counts bytes and
    accepts ASCII only, which equals the number of characters)."""
    import unicodedata
    return sum(2 if unicodedata.east_asian_width(c) in ("W", "F") else 1 for c in s)


def get_str(g, opt: str, on_stdscr: bool = True, kind: str = "line", lines=None,
            cursor: int = -1, line_records=None):
    """Generator: options.c get_str(). Returns (status, new string); status 0=NORM 1=QUIT 2=MINUS.

    erasechar() gives backspace / DEL and killchar() Ctrl-U (terminal-dependent; fixed in the remake). The '~'
    home-directory expansion expands to an empty string in the remake.

    Echo: on stdscr the typed text is written character by character on screen row 0 after the prompt, as the
    original does (starting at the cursor position when called = the end of the prompt), with clrtoeol after
    every key; at the end the final value is written with mvwprintw(oy, ox, "%s\\n", opt) and the rest of the
    line is cleared, as in the original. Only the screen buffer changes; random numbers and rules are unaffected.
    The echo in the hw window (options) is given by InputRequest.text.
    """
    buf = ""
    c = ""
    oy, ox = g.msg_cursor if on_stdscr else (0, 0)
    prompt_rec = row0_record(g) if on_stdscr else None
    if prompt_rec is not None:
        prompt_rec = (g.screen.row(0)[:ox], prompt_rec)
    while True:
        if on_stdscr:
            _echo(g, oy, ox, buf, prompt_rec)
            cur = ox + len(buf)
        else:
            cur = cursor
        c = yield from readchar(g, kind, lines=lines, text=buf, cursor=cur,
                                line_records=line_records)
        if c in ("\n", "\r", ESCAPE):
            break
        if c in ERASE_CHARS:
            if buf:
                buf = buf[:-1]
            continue
        if c == KILL_CHAR:
            buf = ""
            continue
        if buf == "":
            if c == "-" and not on_stdscr:
                break
            if c == "~":
                continue
        if disp_width(buf + c) > MAXINP or not (" " <= c <= "~" or (
                g.options.unicode_input and ord(c) > 0x7f and c.isprintable())):
            continue                      # putchar(CTRL('G')); Q-76: optionally accepts printable non-ASCII
            #                                   characters, with the length limit in display width (full width = 2)
        buf += c
    if buf:
        opt = buf
    if on_stdscr:
        _echo(g, oy, ox, opt, prompt_rec)
        g.mpos += len(buf)
    if c == "-" and not on_stdscr:
        return 2, opt
    if c == ESCAPE:
        return 1, opt
    return 0, opt


def _echo(g, oy: int, ox: int, s: str, prompt_rec) -> None:
    """get_str's echo on stdscr: write s from (oy, ox) (curses wraps), then clear to the end of the line."""
    cy, cx = g.screen.addstr_wrap(oy, ox, s)
    g.screen.clrtoeol(cy, cx)
    if oy == 0:
        row = g.screen.row(0)
        if prompt_rec is not None and row[:ox] == prompt_rec[0]:
            pr = prompt_rec[1]
            parts = pr.parts + ((Part(Rec("lit", {"s": s}), s),) if s else ())
            g.row0 = (row.rstrip(), MsgRecord(parts, pr.cap))
        else:
            # The prompt was overwritten by something else (e.g. Ctrl-C asked "really quit?" while typing):
            # record the whole line as plain text
            t = row.rstrip()
            g.row0 = (t, MsgRecord((Part(Rec("lit", {"s": t}), t),), False)) if t else None


# ================================================================ quit (main.c)

def _quit_yes(g) -> None:
    from .rip import quit_game
    quit_game(g)


def quit_cmd(g):
    """Generator: main.c quit(0). The 'Q' command and Ctrl-C while reading a key both come here."""
    if not g.q_comm:
        g.mpos = 0
    msgf(g, "quit.really")
    c = yield from readchar(g, "yesno")
    if c == "y":
        _quit_yes(g)
    else:
        _quit_no(g)


def quit_sync(g) -> None:
    """Ctrl-C at a --More--: like quit_cmd, but the answer is taken only from g.inbuf (none means 'n')."""
    if not g.q_comm:
        g.mpos = 0
    msgf(g, "quit.really")
    c = g.inbuf.popleft() if g.inbuf else "n"
    if c == CTRL_C:
        quit_sync(g)
        c = ESCAPE
    if c == "y":
        _quit_yes(g)
    else:
        _quit_no(g)


def _quit_no(g) -> None:
    g.screen.clrtoeol(0, 0)
    status(g)
    g.mpos = 0
    g.count = 0
    g.to_death = False


# ================================================================ status line

STATE_NAME = ("", "Hungry", "Weak", "Faint")


class StatusCache:
    """The static variables of status() (they only affect the display, see quirk Q-69)."""

    __slots__ = ("hpwidth", "s_hungry", "s_lvl", "s_pur", "s_hp", "s_arm", "s_str", "s_exp",
                 "shown")

    def __init__(self) -> None:
        self.hpwidth = 0
        self.s_hungry = 0
        self.s_lvl = 0
        self.s_pur = -1
        self.s_hp = 0
        self.s_arm = 0
        self.s_str = 0
        self.s_exp = 0
        self.shown = None     # added by the remake: the values last drawn on screen (for PlayerView.status)


def status_text(g, sc: StatusCache, s_arm: int) -> str:
    ps = g.pstats
    w = sc.hpwidth
    return ("Level: %d  Gold: %-5d  Hp: %*d(%*d)  Str: %2d(%d)  Arm: %-2d  Exp: %d/%d  %s"
            % (g.level, g.purse, w, ps.s_hpt, w, ps.s_maxhp, ps.s_str, g.max_stats.s_str,
               10 - s_arm, ps.s_lvl, ps.s_exp, STATE_NAME[g.hungry_state]))


def status(g) -> None:
    """io.c status(): line by line as the original, including "no redraw when nothing changed" and the way hpwidth
    is cached. stat_msg reads the global variable."""
    sc: StatusCache = g.status_cache
    ps = g.pstats
    temp = g.cur_armor.o_arm if g.cur_armor is not None else ps.s_arm
    if (sc.s_hp == ps.s_hpt and sc.s_exp == ps.s_exp and sc.s_pur == g.purse
            and sc.s_arm == temp and sc.s_str == ps.s_str and sc.s_lvl == g.level
            and sc.s_hungry == g.hungry_state and not g.stat_msg):
        return
    sc.s_arm = temp
    if sc.s_hp != ps.s_maxhp:
        temp2 = ps.s_maxhp
        sc.s_hp = ps.s_maxhp
        sc.hpwidth = 0
        while temp2:
            sc.hpwidth += 1
            temp2 = int(temp2 / 10)       # C integer division (truncates toward zero)
    sc.s_lvl = g.level
    sc.s_pur = g.purse
    sc.s_hp = ps.s_hpt
    sc.s_str = ps.s_str
    sc.s_exp = ps.s_exp
    sc.s_hungry = g.hungry_state
    text = status_text(g, sc, sc.s_arm)
    if g.stat_msg:
        msg(g, text, Rec("status", {"level": g.level, "gold": g.purse, "hp": ps.s_hpt,
                                    "max_hp": ps.s_maxhp, "str": ps.s_str,
                                    "max_str": g.max_stats.s_str, "arm": 10 - sc.s_arm,
                                    "exp_level": ps.s_lvl, "exp": ps.s_exp,
                                    "hunger": g.hungry_state, "hpwidth": sc.hpwidth}))                      # the original does not redraw row 23 here (though the cache is updated)
    else:
        sc.shown = (g.level, g.purse, ps.s_hpt, ps.s_maxhp, ps.s_str, g.max_stats.s_str,
                    10 - sc.s_arm, ps.s_lvl, ps.s_exp, STATE_NAME[g.hungry_state])
        g.screen.mvaddstr(STATLINE, 0, text)
        g.screen.clrtoeol(STATLINE, min(len(text), NUMCOLS))


# Imported at the end of the module (keeps hot functions from running an import on every call; safe for cycles)
from .misc import look  # noqa: E402
