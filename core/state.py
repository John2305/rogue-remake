"""Game state structures (docs/spec/00-conventions.md §2, §4-§6).

C's THING is a union shared by monsters and objects; here it is split into two classes, Monster and Item.
The linked lists mlist / lvl_obj / the pack are Python lists with index 0 = head (attach inserts at the head).

**Pointer semantics**: the original compares pointers a lot (`t_dest == &obj->o_pos`, `proom == rp`, ...).
In the remake Coord and Room are mutable objects compared by **identity** (`is`); wherever C assigns a struct
(`hero = ...`, `obj->o_pos = mp`) Coord.copy_from() modifies in place and the object is never replaced.
The room arrays rooms[9] and passages[13] are created once per game and reset in place for every level, like the
original's global arrays.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .const import (F_REAL, ISDARK, ISGONE, MAXDAEMONS, MAXPASS, MAXROOMS, NUMCOLS,
                    NUMLINES)
from .rng import RNG, make_rngs, to_int32
from . import tables


class Coord:
    """coord {x, y}. Mutable; compared by identity. Compare values with same() / ce()."""

    __slots__ = ("y", "x")

    def __init__(self, y: int = 0, x: int = 0) -> None:
        self.y = y
        self.x = x

    def set(self, y: int, x: int) -> None:
        self.y = y
        self.x = x

    def copy_from(self, other: "Coord") -> None:
        self.y = other.y
        self.x = other.x

    def copy(self) -> "Coord":
        return Coord(self.y, self.x)

    def same(self, other: "Coord") -> bool:
        return self.y == other.y and self.x == other.x

    def tup(self) -> tuple[int, int]:
        return (self.y, self.x)

    def __repr__(self) -> str:
        return f"({self.y},{self.x})"


def ce(a: Coord, b: Coord) -> bool:
    return a.x == b.x and a.y == b.y


@dataclass
class Stats:
    s_str: int = 0
    s_exp: int = 0
    s_lvl: int = 0
    s_arm: int = 0
    s_hpt: int = 0
    s_dmg: str = ""
    s_maxhp: int = 0

    def copy(self) -> "Stats":
        return Stats(self.s_str, self.s_exp, self.s_lvl, self.s_arm, self.s_hpt,
                     self.s_dmg, self.s_maxhp)


class Room:
    """struct room."""

    __slots__ = ("index", "is_passage", "r_pos", "r_max", "r_gold", "r_goldval",
                 "r_flags", "r_nexits", "r_exit")

    def __init__(self, index: int, is_passage: bool, flags: int = 0) -> None:
        self.index = index              # index in rooms[] or passages[] (only for debug output)
        self.is_passage = is_passage
        self.r_pos = Coord()
        self.r_max = Coord()
        self.r_gold = Coord()
        self.r_goldval = 0
        self.r_flags = flags
        self.r_nexits = 0
        self.r_exit: list[Coord] = []   # always as long as r_nexits

    def __repr__(self) -> str:
        kind = "passages" if self.is_passage else "rooms"
        return f"{kind}[{self.index}]"


class Item:
    """An object (the _o view of THING). new_item() uses calloc: every field is 0."""

    __slots__ = ("o_type", "o_pos", "o_text", "o_launch", "o_packch", "o_damage",
                 "o_hurldmg", "o_count", "o_which", "o_hplus", "o_dplus", "o_arm",
                 "o_flags", "o_group", "o_label", "uid")

    def __init__(self, uid: int) -> None:
        self.o_type = "\0"
        self.o_pos = Coord()
        self.o_text = None
        self.o_launch = 0
        self.o_packch = "\0"
        self.o_damage = ""
        self.o_hurldmg = ""
        self.o_count = 0
        self.o_which = 0
        self.o_hplus = 0
        self.o_dplus = 0
        self.o_arm = 0          # also o_charges and o_goldval
        self.o_flags = 0
        self.o_group = 0
        self.o_label = None
        self.uid = uid          # added by the remake: creation number, only for debug output and hashing, never used by the rules

    @property
    def o_charges(self) -> int:
        return self.o_arm

    @o_charges.setter
    def o_charges(self, v: int) -> None:
        self.o_arm = v

    @property
    def o_goldval(self) -> int:
        return self.o_arm

    @o_goldval.setter
    def o_goldval(self, v: int) -> None:
        self.o_arm = v


class Monster:
    """A creature (the _t view of THING); also used for the player."""

    __slots__ = ("t_pos", "t_turn", "t_type", "t_disguise", "t_oldch", "t_dest",
                 "t_flags", "t_stats", "t_room", "t_pack", "uid")

    def __init__(self, uid: int) -> None:
        self.t_pos = Coord()
        self.t_turn = False
        self.t_type = "\0"
        self.t_disguise = "\0"
        self.t_oldch = "\0"
        self.t_dest: Coord | None = None
        self.t_flags = 0
        self.t_stats = Stats()
        self.t_room: Room | None = None
        self.t_pack: list[Item] = []
        self.uid = uid


class InfoEntry:
    """Mutable copy of struct obj_info: name, (cumulative) probability, worth, the name the player gave, known or not."""

    __slots__ = ("oi_name", "oi_prob", "oi_worth", "oi_guess", "oi_know")

    def __init__(self, name, prob, worth) -> None:
        self.oi_name = name
        self.oi_prob = prob
        self.oi_worth = worth
        self.oi_guess: str | None = None
        self.oi_know = False


def _info_copy(tbl) -> list[InfoEntry]:
    return [InfoEntry(i.name, i.prob, i.worth) for i in tbl]


class Daemon:
    """struct delayed_action. d_type: 0=EMPTY, 1=BEFORE, 2=AFTER; d_time: -1=DAEMON."""

    __slots__ = ("d_type", "d_func", "d_arg", "d_time")

    def __init__(self) -> None:
        self.d_type = 0
        self.d_func: str | None = None     # function name (a string), dispatched by core.daemon
        self.d_arg = 0
        self.d_time = 0


class Screen:
    """The 24x80 screen buffer (the player's map memory, spec 08 §1) plus a standout attribute per cell."""

    __slots__ = ("ch", "so")

    def __init__(self) -> None:
        self.ch = [" "] * (NUMLINES * NUMCOLS)
        self.so = [False] * (NUMLINES * NUMCOLS)

    def clear(self) -> None:
        for i in range(NUMLINES * NUMCOLS):
            self.ch[i] = " "
            self.so[i] = False

    def mvaddch(self, y: int, x: int, c: str, standout: bool = False) -> None:
        if 0 <= y < NUMLINES and 0 <= x < NUMCOLS:
            i = y * NUMCOLS + x
            self.ch[i] = c
            self.so[i] = standout

    def mvinch(self, y: int, x: int) -> str:
        """The character inch() gives after CCHAR strips the attributes."""
        if 0 <= y < NUMLINES and 0 <= x < NUMCOLS:
            return self.ch[y * NUMCOLS + x]
        return " "

    def mvaddstr(self, y: int, x: int, s: str) -> None:
        if not (0 <= y < NUMLINES) or x >= NUMCOLS or x < 0:
            return
        n = min(len(s), NUMCOLS - x)
        if n <= 0:
            return
        i = y * NUMCOLS + x
        self.ch[i:i + n] = s[:n]
        self.so[i:i + n] = [False] * n

    def addstr_wrap(self, y: int, x: int, s: str) -> tuple[int, int]:
        """curses mvaddstr(): wraps to the start of the next line after filling a line; returns the cursor position
        after writing. Stops advancing at the bottom-right corner of the screen (the remake does not scroll).
        Writes nothing when the start is out of bounds."""
        if not (0 <= y < NUMLINES and 0 <= x < NUMCOLS):
            return (y, x)
        for c in s:
            if c == "\t":
                # Tabs as curses waddch() handles them (ncurses _nc_waddch_nosync, TABSIZE 8): spaces up to the next
                # multiple of 8; if that column is past the end of the line, clear to the end and wrap to the start
                # of the next line. The original's single-key help texts start with \t (command.c help ->
                # msg("%s%s", unctrl(h_ch), h_desc)) and are shown this way; msgbuf / mpos still count the length
                # including the \t, as in the original.
                nx = x + (8 - x % 8)
                if nx <= NUMCOLS - 1:
                    while x < nx:
                        i = y * NUMCOLS + x
                        self.ch[i] = " "
                        self.so[i] = False
                        x += 1
                    continue
                self.clrtoeol(y, x)
                if y + 1 >= NUMLINES:
                    break
                y += 1
                x = 0
                continue
            i = y * NUMCOLS + x
            self.ch[i] = c
            self.so[i] = False
            if x + 1 >= NUMCOLS:
                if y + 1 >= NUMLINES:
                    break
                y += 1
                x = 0
            else:
                x += 1
        return (y, x)

    def clrtoeol(self, y: int, x: int) -> None:
        if not (0 <= y < NUMLINES) or x >= NUMCOLS:
            return
        x = max(x, 0)
        i = y * NUMCOLS + x
        n = NUMCOLS - x
        self.ch[i:i + n] = [" "] * n
        self.so[i:i + n] = [False] * n

    def row(self, y: int) -> str:
        return "".join(self.ch[y * NUMCOLS:(y + 1) * NUMCOLS])


@dataclass
class LogRecord:
    seed: int
    turn: int
    level: int
    kind: str
    pos: tuple[int, int] | None
    detail: str


class GameState:
    """The whole state of one game (the original's global variables)."""

    def __init__(self, seed: int, options) -> None:
        self.seed = to_int32(seed)
        self.options = options
        self.rng, self.ui_rng = make_rngs(self.seed)
        self._uid = 0

        # ---- map places[]: flattened by (y, x), index y*80+x ----
        n = NUMLINES * NUMCOLS
        self.p_ch = [" "] * n
        self.p_flags = [F_REAL] * n
        self.p_monst: list[Monster | None] = [None] * n
        self.screen = Screen()

        # ---- rooms and passages (created once per game) ----
        self.rooms = [Room(i, False) for i in range(MAXROOMS)]
        self.passages = [Room(i, True, ISGONE | ISDARK) for i in range(MAXPASS)]
        # Q-07: extern.c initialises only 12 entries, so passages[12].r_flags == 0
        if not options.fix_passage12:
            self.passages[MAXPASS - 1].r_flags = 0

        self.mlist: list[Monster] = []
        self.lvl_obj: list[Item] = []

        # ---- player ----
        self.player = Monster(self.new_uid())
        self.max_stats = Stats(*tables.INIT_STATS)
        self.cur_armor: Item | None = None
        self.cur_weapon: Item | None = None
        self.cur_ring: list[Item | None] = [None, None]
        self.pack_used = [False] * 26

        # ---- global variables (initial values from extern.c) ----
        self.level = 1
        self.max_level = 0
        self.purse = 0
        self.no_food = 0
        self.hungry_state = 0
        self.inpack = 0
        self.quiet = 0
        self.vf_hit = 0
        self.no_command = 0
        self.no_move = 0
        self.count = 0
        self.amulet = False
        self.between = 0           # daemons.c
        self.group = 2             # weapons.c
        self.food_left = 0
        # Display only, not part of state_digest: the range [food_lo, food_hi] of food_left the player can work
        # out from public information (see daemons.food_est_*); food_unseen: the player could not act this turn
        # (asleep, frozen, fainted) and cannot know how many turns passed
        self.food_lo = 0
        self.food_hi = 0
        self.food_unseen = False
        # Residue constraint on the positive part of the range: every possible value above 0 in [food_lo, food_hi]
        # is = food_res (mod food_mod); food_mod == 1 means no constraint (see "hunger estimate" in daemons)
        self.food_mod = 1
        self.food_res = 0
        self.ntraps = 0
        self.seenstairs = False
        self.stairs = Coord()
        self.oldpos = Coord()
        self.oldrp: Room | None = None
        self.delta = Coord()
        self.after = False         # extern.c: bool after; (uninitialised = FALSE)
        self.running = False
        self.to_death = False
        self.kamikaze = False
        self.door_stop = False
        self.firstmove = False
        self.lower_msg = False
        self.save_msg = True
        self.msg_esc = False
        self.max_hit = 0
        self.again = False
        self.has_hit = False
        self.move_on = False
        self.q_comm = False
        self.stat_msg = False
        self.inv_describe = options.inv_describe
        self.playing = True
        self.take = "\0"
        self.runch = "\0"
        self.dir_ch = "\0"
        self.last_comm = "\0"
        self.last_dir = "\0"
        self.l_last_comm = "\0"
        self.l_last_dir = "\0"
        self.last_pick: Item | None = None
        self.l_last_pick: Item | None = None
        self.n_objs = 0
        self.lastscore = -1
        self.nh = Coord()          # move.c's global coord nh
        self.fix_target_running = False   # for the Q-26/Q-62 fix switches: fight() records whether the target was awake before runto()

        # ---- the original's option variables (options.c; 'o' can change them in play, initial values from GameOptions) ----
        self.terse = options.terse
        self.fight_flush = options.flush
        self.jump = options.jump
        self.see_floor = options.see_floor
        self.passgo = options.passgo
        self.tombstone = options.tombstone
        self.inv_type = {"overwrite": 0, "slow": 1, "clear": 2}[options.inven]
        self.whoami = options.name
        self.fruit = options.fruit
        self.file_name = options.file

        # ---- mutable information tables ----
        self.things = [InfoEntry(None, p, 0) for p in tables.THINGS_PROB]
        self.pot_info = _info_copy(tables.POT_INFO)
        self.scr_info = _info_copy(tables.SCR_INFO)
        self.ring_info = _info_copy(tables.RING_INFO)
        self.ws_info = _info_copy(tables.WS_INFO)
        self.weap_info = _info_copy(tables.WEAP_INFO)
        self.arm_info = _info_copy(tables.ARM_INFO)
        # The damage strings of the monster table are rewritten in play (flytrap, Q-28); the other fields are read-only
        self.mon_dmg = [m.dmg for m in tables.MONSTERS]

        # ---- appearance names (filled in by init_names etc.) ----
        self.s_names: list[str] = [""] * 18
        self.p_colors: list[str] = [""] * 14
        self.r_stones: list[str] = [""] * 14
        self.ws_made: list[str] = [""] * 14
        self.ws_type: list[str] = [""] * 14

        # ---- daemon table ----
        self.d_list = [Daemon() for _ in range(MAXDAEMONS)]

        # ---- messages (io.c) ----
        self.msgbuf = ""
        self.mpos = 0
        self.newpos = 0
        self.huh = ""                    # the last message (Ctrl-P)
        self.prbuf = ""                  # extern.c prbuf: shared buffer of inv_name() etc.; used when Enter is pressed at a naming prompt
        self.messages: list[str] = []    # messages produced by this step (added by the remake, returned by the interface)
        # ---- structured message records (display only, not hashed; core/msgrec.py) ----
        self.msgparts: list = []         # the parts of msgbuf [rec, text, split] (rec None = not registered yet)
        self.msg_records: list = []      # one per message: [parts, cap]
        self.msg_carry = None            # unregistered parts at the end of the previous message (when the original's line split cut a part)
        self.huh_parts: list = []        # the parts of huh (Ctrl-P)
        self.row0 = None                 # (text on row 0 right now, MsgRecord): the record of the message / prompt on row 0
        self.msg_cursor = (0, 0)         # cursor position after endmsg wrote the message (where get_str's echo starts)
        self.overlay_recs: list = []     # one record per overlay line

        # ---- static variables of various functions ----
        self.treas_mp = Coord()          # static coord mp of new_level.c treas_room()
        self.cmd_ntimes = 0              # command()'s local variable ntimes (kept in the state for snapshots)
        self.countch = "\0"              # static countch / direction / newcount of command.c command()
        self.direction = "\0"
        self.newcount = False
        self.last_delt = Coord()         # static last_delt of misc.c get_dir()
        self.chase_this = Coord()        # static coord this of chase.c do_chase() (Q-40)
        self.ch_ret = Coord()            # static coord ch_ret of chase.c
        self.wander_cp = Coord()         # static cp of monsters.c wanderer()
        self.tele_c = Coord()            # static c of wizard.c teleport()
        self.fall_fpos = Coord()         # static fpos of weapons.c fall()
        self.create_mp = Coord()         # static coord mp of scrolls.c read_scroll()
        self.zap_bolt = Item(0)          # static THING bolt of sticks.c do_zap() (magic missile, Q-30)
        self.line_cnt = 0                # static variables of things.c add_line() etc.
        self.newpage = False
        self.lastfmt = None
        self.lastarg = None
        self.lastrec = None              # the record of the lastfmt / lastarg line (display only)
        self.addline_maxlen = -1
        self.overlay: list[str] = []     # the original's hw window (temporary overlay for inventory, help, ...), not part of the screen memory
        from .io import StatusCache
        self.status_cache = StatusCache()  # static variables of io.c status()
        self._pnum = 0                   # static pnum / newpnum of passages.c
        self._newpnum = False

        # ---- bookkeeping added by the remake ----
        self.turn = 0                    # number of completed command() calls (the original does not count them)
        self.log: list[LogRecord] = []
        from collections import deque
        self.inbuf = deque()             # keys sent by this send() and not read yet (transient, not hashed)
        self.more_points: list[int] = [] # number of messages so far at each --More-- of this step (transient)
        self.more_esc: list[bool] = []   # matching more_points: msg_esc at that moment (transient, display only)
        self.events: list = []           # events produced by this step (transient)
        self.cur_keypos = (0, 0)         # position of the key being handled in the recording (chunk, index in chunk) (transient)
        self.cmd_start = (0, 0)          # position of the current command's first key (used to cut the recording when saving)

    # ------------------------------------------------------------ convenience accessors
    def new_uid(self) -> int:
        self._uid += 1
        return self._uid

    @property
    def hero(self) -> Coord:
        return self.player.t_pos

    @property
    def pstats(self) -> Stats:
        return self.player.t_stats

    @property
    def pack(self) -> list[Item]:
        return self.player.t_pack

    @property
    def proom(self) -> Room | None:
        return self.player.t_room

    @proom.setter
    def proom(self, rp: Room | None) -> None:
        self.player.t_room = rp

    # chat / flat / moat (out-of-bounds access is UB in the original; in the remake it is a bug and raises)
    @staticmethod
    def _idx(y: int, x: int) -> int:
        if not (0 <= y < NUMLINES and 0 <= x < NUMCOLS):
            raise IndexError(f"map index out of range: ({y},{x})")
        return y * NUMCOLS + x

    def chat(self, y: int, x: int) -> str:
        return self.p_ch[self._idx(y, x)]

    def set_chat(self, y: int, x: int, c: str) -> None:
        self.p_ch[self._idx(y, x)] = c

    def flat(self, y: int, x: int) -> int:
        return self.p_flags[self._idx(y, x)]

    def set_flat(self, y: int, x: int, f: int) -> None:
        self.p_flags[self._idx(y, x)] = f & 0xFF

    def moat(self, y: int, x: int) -> Monster | None:
        return self.p_monst[self._idx(y, x)]

    def set_moat(self, y: int, x: int, m: Monster | None) -> None:
        self.p_monst[self._idx(y, x)] = m

    # Bounds-safe versions (quirk Q-71: the original reads places[] out of bounds beyond the left and right map
    # edges, UB; the remake treats those cells as rock, F_REAL, no monster)
    @staticmethod
    def inmap(y: int, x: int) -> bool:
        return 0 <= y < NUMLINES and 0 <= x < NUMCOLS

    def chat_s(self, y: int, x: int) -> str:
        return self.p_ch[y * NUMCOLS + x] if (0 <= y < NUMLINES and 0 <= x < NUMCOLS) else " "

    def flat_s(self, y: int, x: int) -> int:
        return self.p_flags[y * NUMCOLS + x] if (0 <= y < NUMLINES and 0 <= x < NUMCOLS) else F_REAL

    def moat_s(self, y: int, x: int):
        return self.p_monst[y * NUMCOLS + x] if (0 <= y < NUMLINES and 0 <= x < NUMCOLS) else None

    def winat_s(self, y: int, x: int) -> str:
        m = self.moat_s(y, x)
        return m.t_disguise if m is not None else self.chat_s(y, x)

    def winat(self, y: int, x: int) -> str:
        m = self.moat(y, x)
        return m.t_disguise if m is not None else self.chat(y, x)

    def on(self, thing: Monster, flag: int) -> bool:
        return (thing.t_flags & flag) != 0

    def isring(self, hand: int, which: int) -> bool:
        r = self.cur_ring[hand]
        return r is not None and r.o_which == which

    def iswearing(self, which: int) -> bool:
        return self.isring(0, which) or self.isring(1, which)

    def add_log(self, kind: str, pos: tuple[int, int] | None, detail: str) -> None:
        self.log.append(LogRecord(self.seed, self.turn, self.level, kind, pos, detail))
