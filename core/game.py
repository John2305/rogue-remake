"""The public interface of core: Game.

The frontend calls core only through this class (and the names exported by core/__init__.py).
Methods with `truth` in their name expose the full hidden state; they are for tests and debugging tools only and
never feed what the player is shown.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field

from .const import (AFTER, ARMOR, F_PASS, F_REAL, F_TMASK, ISBLIND, ISDARK, NUMCOLS, NUMLINES, POTION, RING,
                    SCROLL, STICK, WANDERTIME_BASE)
from .options import GameOptions
from .state import GameState
from . import daemon, io
from . import daemons as _daemons          # noqa: F401  (registers the daemon functions)
from . import chase as _chase              # noqa: F401
from .chase import roomin
from .const import step_ok
from .command import command
from .gameinit import (init_colors, init_materials, init_names, init_player, init_probs,
                       init_stones)
from .io import GameOver
from .new_level import new_level
from .render import is_trap_cell, render_truth_map, screen_rows
from .views import (DaemonInfo, Event, InputRequest, InvLine, ItemInfo, MonsterInfo,
                    NameTables, PlaceInfo, PlayerInfo, PlayerView, RoomInfo, Status,
                    StepResult, TrapInfo, TruthView)

CORE_VERSION = "fidelity1118"   # rules version, written into saves and game logs
RUNAWAY_TURNS = 200000      # safety limit on turns within one send() (guards against endless loops; never reached in play)


@dataclass(frozen=True)
class Recording:
    seed: int
    options: GameOptions
    chunks: tuple[str, ...]           # the keys of each send() (chunks are kept: a --More-- only reads keys of its own chunk)
    core_version: str
    debug_depth: int = 0              # test-only debug start (core.debug_start); 0 in normal games
    debug_kit: bool = False           # test-only: start with the pack full of items (core.debug_start)

    @property
    def keys(self) -> str:
        return "".join(self.chunks)

    def to_json(self) -> str:
        d = {"seed": self.seed, "options": self.options.to_dict(),
             "chunks": list(self.chunks), "core_version": self.core_version,
             "debug_depth": self.debug_depth, "debug_kit": self.debug_kit}
        return json.dumps(d, ensure_ascii=False)

    @staticmethod
    def from_json(s: str) -> "Recording":
        d = json.loads(s)
        opts = dict(d["options"])
        opts.setdefault("unicode_input", False)    # Q-76: older recordings keep accepting ASCII only
        return Recording(d["seed"], GameOptions.from_dict(opts), tuple(d["chunks"]),
                         d.get("core_version", ""), d.get("debug_depth", 0),
                         d.get("debug_kit", False))


class Game:
    """One game of Rogue 5.4.4."""

    def __init__(self, seed: int, options: GameOptions | None = None, *,
                 _debug_depth: int = 0, _debug_kit: bool = False) -> None:
        self.options = options if options is not None else GameOptions()
        self._seed = seed
        self._g = g = GameState(seed, self.options)
        self._chunks: list[str] = []
        self._debug_depth = _debug_depth
        self._debug_kit = _debug_kit
        self._over: GameOver | None = None
        self._last_messages: tuple[str, ...] = ()
        self._last_records: tuple = ()
        # ---- main(): start-up order (spec 01 §2) ----
        init_probs(g)
        init_player(g)
        init_names(g)
        init_colors(g)
        init_stones(g)
        init_materials(g)
        new_level(g)
        daemon.start_daemon(g, "runners", 0, AFTER)
        daemon.start_daemon(g, "doctor", 0, AFTER)
        daemon.fuse(g, "swander", 0, g.rng.spread(WANDERTIME_BASE), AFTER)
        daemon.start_daemon(g, "stomach", 0, AFTER)
        if _debug_depth:
            from .debug_start import apply_debug_depth
            apply_debug_depth(g, _debug_depth)
        if _debug_kit:
            from .debug_start import apply_debug_kit
            apply_debug_kit(g)
        # ---- playit() ----
        g.oldpos.copy_from(g.hero)
        g.oldrp = roomin(g, g.hero)
        self._gen = self._main_loop()
        g.messages = []
        g.msg_records = []
        g.msg_carry = None
        try:
            self._req = next(self._gen)
        except GameOver as e:                          # pragma: no cover
            self._finish(e)
        self._last_messages = tuple(g.messages)
        self._last_records = io.take_records(g)

    def _main_loop(self, resume: bool = False):
        g = self._g
        while g.playing:
            yield from command(g, resume)
            resume = False
            if g.turn - self._send_turn0 > RUNAWAY_TURNS:
                g.add_log("runaway", g.hero.tup(), "too many turns in one send()")
                raise GameOver("anomaly", "\0", {"why": "runaway"})

    _send_turn0 = 0

    def _finish(self, e: GameOver) -> None:
        g = self._g
        self._over = e
        if e.reason == "saved":
            # Save = the recording up to just before the 'S' command (core/save.py)
            ci, pos = g.cmd_start
            chunks = list(self._chunks[:ci])
            if pos > 0:
                chunks.append(self._chunks[ci][:pos])
            self.save_recording = Recording(self._seed, self.options, tuple(chunks),
                                            CORE_VERSION, self._debug_depth, self._debug_kit)
            e.detail["recording"] = self.save_recording.to_json()
        g.playing = False
        self._req = InputRequest("game_over", e.reason)
        data = {"reason": e.reason, "monst": e.monst}
        data.update(e.detail)
        g.events.append(({"killed": "player_died", "quit": "quit", "won": "game_won",
                          "saved": "saved", "anomaly": "anomaly"}.get(e.reason, e.reason), data))

    # ================================================================ advancing
    def send(self, keys: str) -> StepResult:
        """Feed keys one by one. Returns all messages and events these keys produced."""
        g = self._g
        g.messages = []
        g.msg_records = []
        g.msg_carry = None
        g.events = []
        g.more_points = []
        g.more_esc = []
        turn0 = g.turn
        self._send_turn0 = turn0
        if self._over is None:
            self._chunks.append(keys)
            ci = len(self._chunks) - 1
            g.inbuf.extend(keys)
            while g.inbuf and self._over is None:
                g.cur_keypos = (ci, len(keys) - len(g.inbuf))
                k = g.inbuf.popleft()
                try:
                    self._req = self._gen.send(k)
                except GameOver as e:
                    self._finish(e)
                except StopIteration:              # pragma: no cover
                    self._finish(GameOver("anomaly", "\0", {"why": "generator ended"}))
            g.inbuf.clear()
        self._last_messages = tuple(g.messages)
        self._last_records = io.take_records(g)
        return StepResult(tuple(g.messages), tuple(Event(k, d) for k, d in g.events),
                          self._req, g.turn - turn0, tuple(g.more_points), tuple(g.more_esc),
                          self._last_records)

    def act(self, action) -> StepResult:
        """Submit a structured action (core.actions). Its steps are sent one after another; conditional steps
        only when the waiting input kind matches. Returns the combined result."""
        if isinstance(action, str):
            return self.send(action)
        msgs, events, mores, turns = [], [], [], 0
        mesc = []
        recs = []
        res = None
        for kind, keys in action.steps():
            if self._over is not None:
                break
            if kind is not None and self._req.kind != kind:
                continue
            res = self.send(keys)
            mores.extend(len(msgs) + m for m in res.more_points)
            mesc.extend(res.more_esc)
            msgs.extend(res.messages)
            recs.extend(res.message_records)
            events.extend(res.events)
            turns += res.turns
        if res is None:
            res = StepResult((), (), self._req, 0, ())
        self._last_messages = tuple(msgs)
        self._last_records = tuple(recs)
        return StepResult(tuple(msgs), tuple(events), self._req, turns, tuple(mores), tuple(mesc),
                          tuple(recs))

    @property
    def waiting(self) -> InputRequest:
        return self._req

    @property
    def over(self) -> bool:
        return self._over is not None

    @property
    def result(self) -> dict | None:
        """The outcome when the game is over (what the player sees: cause of death, gold, level, score, ...);
        None while the game is running."""
        if self._over is None:
            return None
        d = {"reason": self._over.reason, "monst": self._over.monst}
        d.update(self._over.detail)
        return d

    # ================================================================ recording and replay
    @property
    def recording(self) -> Recording:
        return Recording(self._seed, self.options, tuple(self._chunks), CORE_VERSION,
                         self._debug_depth, self._debug_kit)

    def clone(self) -> "Game":
        """Copy a game. When stopped at a command key read (waiting.kind == 'command') the state is deep-copied
        directly (fast); otherwise all keys are replayed with the same seed and options. Both give the same result."""
        if self._over is None and self._req.kind == "command":
            import copy
            new = Game.__new__(Game)
            new.options = self.options
            new._seed = self._seed
            new._chunks = list(self._chunks)
            new._debug_depth = self._debug_depth
            new._debug_kit = self._debug_kit
            new._over = None
            new._last_messages = self._last_messages
            new._last_records = self._last_records
            new._g = copy.deepcopy(self._g)
            new._gen = new._main_loop(resume=True)
            new._req = next(new._gen)             # stops right at the command key read without changing any state
            return new
        return replay(self.recording)

    save_recording = None    # after saving with 'S': the recording up to just before the 'S'

    def save_string(self) -> str:
        """Save without ending the game: the current recording as JSON. Load it with core.load_game()."""
        return self.recording.to_json()

    def auto_save(self):
        """save.c auto_save() (called by the original on a hangup signal, SIGHUP): asks nothing and saves this game
        under the current save file name ('o' command's file option / the name last used with 'S'). Returns
        (file name, recording JSON); None when the file name is empty (the original saves nothing when
        file_name[0] == '\\0') or the game is over.
        The recording holds every key so far (even in the middle of a prompt), so loading it gives exactly the same
        state. core writes no files: the caller writes it to disk, overwriting a file of the same name (the
        original's fopen(file_name, "w")), and then exits."""
        if self._over is not None or not self._g.file_name:
            return None
        return self._g.file_name, self.save_string()

    # ================================================================ what the player can see
    def view(self) -> PlayerView:
        g = self._g
        rows = tuple(screen_rows(g))
        so = tuple((i // NUMCOLS, i % NUMCOLS) for i, s in enumerate(g.screen.so) if s)
        sh = g.status_cache.shown
        if sh is None:
            status = Status(0, 0, 0, 0, 0, 0, 0, 0, 0, "")
        else:
            status = Status(*sh)
        inv = []
        saved = g.prbuf
        from .things import inv_name
        for obj in g.pack:
            if obj is g.cur_weapon:
                use = "weapon"
            elif obj is g.cur_armor:
                use = "armor"
            elif obj is g.cur_ring[0]:
                use = "left"
            elif obj is g.cur_ring[1]:
                use = "right"
            else:
                use = ""
            name = inv_name(g, obj, False)
            inv.append(InvLine(obj.o_packch, str(name), obj.o_type, use, name.rec,
                               self._appearance(obj)))
        g.prbuf = saved
        from .daemons import food_estimate
        left, unsure = food_estimate(g)
        return PlayerView(rows, so, status, self._last_messages, g.huh, tuple(inv),
                          self._discoveries(), self._req, self.options, self._visible(),
                          self._last_records, io.row0_record(g), self._settings(), left, unsure)

    def _settings(self) -> dict:
        g = self._g
        return {"terse": bool(g.terse), "flush": bool(g.fight_flush), "jump": bool(g.jump),
                "seefloor": bool(g.see_floor), "passgo": bool(g.passgo),
                "tombstone": bool(g.tombstone),
                "inven": ("overwrite", "slow", "clear")[g.inv_type], "name": g.whoami,
                "fruit": g.fruit, "file": g.file_name}

    def _visible(self) -> frozenset:
        """The current field of view (PlayerView.visible): cell by cell as chase.c cansee(), but without calling
        roomin() (roomin logs and shows a message when it finds no room, and view() must not change any state).

        The two "is this cell a passage" (F_PASS) checks in cansee() use what the player knows: only true passage
        cells already drawn on the screen count as passage; passage cells not drawn yet (including hidden
        passages and the cell outside a hidden door) are treated as rock, and their map characters count as blank
        when deciding whether a diagonal is blocked. That way the result does not depend on whether undiscovered
        hidden doors / passages exist. Cells that are drawn give exactly the result of cansee() (the frontend
        only uses it to dim drawn cells and to mark hover info as "remembered")."""
        g = self._g
        hero = g.hero
        out = {(hero.y, hero.x)}
        if g.player.t_flags & ISBLIND:
            return frozenset(out)
        scr = g.screen.ch
        pf = g.p_flags
        pch = g.p_ch

        def known_pass(y: int, x: int) -> bool:
            i = y * NUMCOLS + x
            return bool(pf[i] & F_PASS) and bool(pf[i] & F_REAL) and scr[i] != " "

        def known_ch(y: int, x: int) -> str:
            if not (0 <= x < NUMCOLS):
                return " "                                   # Q-71: outside the map counts as rock
            i = y * NUMCOLS + x
            if (pf[i] & F_PASS) and scr[i] == " ":
                return " "
            return pch[i]

        for y in range(max(1, hero.y - 1), min(NUMLINES - 2, hero.y + 1) + 1):
            for x in range(max(0, hero.x - 1), min(NUMCOLS - 1, hero.x + 1) + 1):
                if (known_pass(y, x) and y != hero.y and x != hero.x
                        and not step_ok(known_ch(y, hero.x)) and not step_ok(known_ch(hero.y, x))):
                    continue
                out.add((y, x))
        rp = g.proom
        if rp is not None and any(rp is r for r in g.rooms) and not (rp.r_flags & ISDARK):
            # The far part of cansee: roomin((y, x)) is proom. roomin checks F_PASS first (passage cells belong to
            # the passage), then takes the first room in rooms[] order containing the cell (upper bound <=, Q-16).
            for y in range(max(1, rp.r_pos.y), min(NUMLINES - 2, rp.r_pos.y + rp.r_max.y) + 1):
                for x in range(max(0, rp.r_pos.x), min(NUMCOLS - 1, rp.r_pos.x + rp.r_max.x) + 1):
                    if known_pass(y, x):
                        continue
                    first = None
                    for r in g.rooms:
                        if (x <= r.r_pos.x + r.r_max.x and r.r_pos.x <= x
                                and y <= r.r_pos.y + r.r_max.y and r.r_pos.y <= y):
                            first = r
                            break
                    if first is rp:
                        out.add((y, x))
        return frozenset(out)

    def _appearance(self, obj) -> str:
        g = self._g
        w = obj.o_which
        t = obj.o_type
        if t == POTION:
            return g.p_colors[w]
        if t == SCROLL:
            return g.s_names[w]
        if t == RING:
            return g.r_stones[w]
        if t == STICK:
            return g.ws_made[w]
        return ""

    def _discoveries(self) -> dict:
        """PlayerView.discoveries: for each kind only the types that are known or have been called something
        (the ones the original's D command, print_disc(), lists).

        Order: the original's print_disc() reshuffles with set_order() each time (rnd(); ui_rng in the remake,
        Q-02) before listing, so positions carry no information. view() must not use random numbers, so they are
        sorted by appearance (colour / title / stone / material, which the player can see), then by name and the
        name given. Sorting by core's internal type number would reveal that number once something is named."""
        g = self._g
        out = {}
        for ch, info, look in ((POTION, g.pot_info, g.p_colors), (SCROLL, g.scr_info, g.s_names),
                               (RING, g.ring_info, g.r_stones), (STICK, g.ws_info, g.ws_made)):
            lst = []
            for i, e in enumerate(info):
                if e.oi_know or e.oi_guess is not None:
                    d = {"appearance": look[i],
                         "name": e.oi_name if e.oi_know else None,
                         "guess": e.oi_guess}
                    if ch == STICK:
                        d["stick_kind"] = g.ws_type[i]     # 'wand' / 'staff' (visible in the name)
                    lst.append(d)
            lst.sort(key=lambda d: (d["appearance"], d["name"] or "", d["guess"] or ""))
            out[ch] = tuple(lst)
        return out

    # ================================================================ truth
    def truth(self) -> TruthView:
        """TRUTH: the full hidden state, for tests and debugging only."""
        g = self._g
        mon_index = {id(m): k for k, m in enumerate(g.mlist)}
        places = tuple(
            tuple(PlaceInfo(g.p_ch[y * NUMCOLS + x], g.p_flags[y * NUMCOLS + x],
                            mon_index.get(id(g.p_monst[y * NUMCOLS + x]))
                            if g.p_monst[y * NUMCOLS + x] is not None else None)
                  for x in range(NUMCOLS))
            for y in range(NUMLINES))
        traps = []
        for y in range(1, NUMLINES - 1):
            for x in range(NUMCOLS):
                i = y * NUMCOLS + x
                if is_trap_cell(g.p_ch[i], g.p_flags[i]):
                    traps.append(TrapInfo((y, x), g.p_flags[i] & F_TMASK, g.p_ch[i] == "^"))
        p = g.player
        ps = p.t_stats
        pinfo = PlayerInfo(
            pos=g.hero.tup(), room=repr(g.proom), flags=p.t_flags, str=ps.s_str, exp=ps.s_exp,
            lvl=ps.s_lvl, arm=ps.s_arm, hpt=ps.s_hpt, maxhp=ps.s_maxhp, dmg=ps.s_dmg,
            max_str=g.max_stats.s_str, food_left=g.food_left, hungry_state=g.hungry_state,
            no_command=g.no_command, no_move=g.no_move, purse=g.purse, amulet=g.amulet,
            pack=tuple(_item_info(o) for o in g.pack),
            cur_armor=g.cur_armor.uid if g.cur_armor else None,
            cur_weapon=g.cur_weapon.uid if g.cur_weapon else None,
            cur_ring=tuple(r.uid if r else None for r in g.cur_ring))
        return TruthView(
            level=g.level, max_level=g.max_level, places=places,
            rooms=tuple(_room_info(r) for r in g.rooms),
            passages=tuple(_room_info(r) for r in g.passages),
            monsters=tuple(_monster_info(g, m) for m in g.mlist),
            objects=tuple(_item_info(o) for o in g.lvl_obj),
            player=pinfo, stairs=g.stairs.tup(), traps=tuple(traps),
            names=NameTables(tuple(g.p_colors), tuple(g.s_names), tuple(g.r_stones),
                             tuple(g.ws_made), tuple(g.ws_type)),
            daemons=tuple(DaemonInfo(k, d.d_type, d.d_func, d.d_arg, d.d_time)
                          for k, d in enumerate(g.d_list)),
            no_food=g.no_food, group=g.group, ntraps=g.ntraps)

    def render_truth(self, secrets: bool = False) -> str:
        """TRUTH: the whole level as 24x80 text."""
        return render_truth_map(self, secrets)

    # ================================================================ log / determinism
    @property
    def log(self):
        return tuple(self._g.log)

    @property
    def turn(self) -> int:
        """Number of completed turns (calls of command(); added by the remake, the original does not show it)."""
        return self._g.turn

    def state_digest(self) -> str:
        """SHA-256 of the whole state (including both generators), for determinism tests."""
        return hashlib.sha256(_canonical(self._g).encode("utf-8")).hexdigest()

    # ================================================================ for debugging (not part of the public interface)
    def _debug_descend(self) -> None:
        """Go down one level without a turn passing: level++; seenstairs = FALSE; new_level() as in command.c
        d_level(), but without checking for stairs and without the command() loop. For tools and tests only.
        Note: look() and the like, already run in the command loop, are not redone."""
        g = self._g
        g.messages.clear()
        g.level += 1
        g.seenstairs = False
        new_level(g)
        io.status(g)

    def _debug_rng_state(self) -> tuple[int, int]:
        return (self._g.rng.seed, self._g.ui_rng.seed)


def replay(rec: Recording) -> Game:
    """Create a game with the same seed, options (and debug start) and replay the keys chunk by chunk."""
    game = Game(rec.seed, rec.options, _debug_depth=rec.debug_depth, _debug_kit=rec.debug_kit)
    for chunk in rec.chunks:
        game.send(chunk)
    return game


def replay_steps(rec: Recording):
    """Replay chunk by chunk (used by the frontend to rebuild the strength breakdown etc. when loading): first
    yields (game, None) right after the start, then (game, StepResult) after each send(). Starts exactly like
    replay() and gives the same result; callers need not touch the test-only arguments."""
    game = Game(rec.seed, rec.options, _debug_depth=rec.debug_depth, _debug_kit=rec.debug_kit)
    yield game, None
    for chunk in rec.chunks:
        res = game.send(chunk)
        yield game, res


# ---------------------------------------------------------------- snapshot helpers

def _item_info(o) -> ItemInfo:
    return ItemInfo(o.uid, o.o_type, o.o_which, o.o_pos.tup(), o.o_count, o.o_hplus,
                    o.o_dplus, o.o_arm, o.o_flags, o.o_group, o.o_damage, o.o_hurldmg,
                    o.o_launch, o.o_packch)


def _room_info(r) -> RoomInfo:
    from .const import ISDARK, ISGONE, ISMAZE
    return RoomInfo(r.index, r.r_pos.tup(), (r.r_max.y, r.r_max.x), r.r_flags,
                    bool(r.r_flags & ISDARK), bool(r.r_flags & ISGONE),
                    bool(r.r_flags & ISMAZE), r.r_gold.tup(), r.r_goldval,
                    tuple(e.tup() for e in r.r_exit))


def dest_desc(g, d) -> str:
    if d is None:
        return "none"
    if d is g.hero:
        return "hero"
    for o in g.lvl_obj:
        if d is o.o_pos:
            return f"item:{o.uid}"
    for r in g.rooms + g.passages:
        if d is r.r_gold:
            return f"gold:{r!r}"
    for o in g.pack:
        if d is o.o_pos:
            return f"pack:{o.uid}"
    for m in g.mlist:
        for o in m.t_pack:
            if d is o.o_pos:
                return f"mpack:{o.uid}"
    return f"other:{d!r}"


def _monster_info(g, m) -> MonsterInfo:
    st = m.t_stats
    return MonsterInfo(m.uid, m.t_type, m.t_disguise, m.t_pos.tup(), m.t_oldch, st.s_hpt,
                       st.s_maxhp, st.s_lvl, st.s_arm, st.s_exp, st.s_dmg, m.t_flags,
                       dest_desc(g, m.t_dest), repr(m.t_room),
                       tuple(_item_info(o) for o in m.t_pack))


def _canonical(g) -> str:
    """Write the whole state as text in a fixed order (depending on nothing but dict/set iteration order).
    Transient data (pending keys of this send, the message list, events) is left out."""
    out = []
    a = out.append
    a(f"rng {g.rng.seed} {g.ui_rng.seed} uid {g._uid}")
    a("ch " + "".join(g.p_ch))
    a("fl " + ",".join(map(str, g.p_flags)))
    a("mo " + ",".join(str(m.uid) if m else "-" for m in g.p_monst))
    a("sc " + "".join(g.screen.ch))
    a("so " + "".join("1" if s else "0" for s in g.screen.so))
    for r in g.rooms + g.passages:
        a(f"room {r!r} {r.r_pos} {r.r_max} {r.r_gold} {r.r_goldval} {r.r_flags} {r.r_nexits} "
          + " ".join(map(repr, r.r_exit)))
    for m in [g.player] + g.mlist:
        st = m.t_stats
        a(f"mon {m.uid} {m.t_pos} {m.t_turn} {m.t_type!r} {m.t_disguise!r} {m.t_oldch!r} "
          f"{dest_desc(g, m.t_dest)} {m.t_flags} {st} {m.t_room!r} "
          + " ".join(str(o.uid) for o in m.t_pack))
    allitems = list(g.lvl_obj) + list(g.pack)
    for m in g.mlist:
        allitems += m.t_pack
    for o in allitems:
        a(f"obj {o.uid} {o.o_type!r} {o.o_pos} {o.o_launch} {o.o_packch!r} {o.o_damage} "
          f"{o.o_hurldmg} {o.o_count} {o.o_which} {o.o_hplus} {o.o_dplus} {o.o_arm} "
          f"{o.o_flags} {o.o_group} {o.o_label!r}")
    a("lvl_obj " + " ".join(str(o.uid) for o in g.lvl_obj))
    a(f"cur {g.cur_armor.uid if g.cur_armor else None} {g.cur_weapon.uid if g.cur_weapon else None} "
      f"{[r.uid if r else None for r in g.cur_ring]} {g.pack_used} {g.max_stats}")
    a(f"picks {g.last_pick.uid if g.last_pick else None} "
      f"{g.l_last_pick.uid if g.l_last_pick else None}")
    for k in ("level", "max_level", "purse", "no_food", "hungry_state", "inpack", "quiet",
              "vf_hit", "no_command", "no_move", "count", "amulet", "between", "group",
              "food_left", "ntraps", "seenstairs", "after", "running", "to_death", "kamikaze",
              "door_stop", "firstmove", "max_hit", "mpos", "newpos", "huh", "msgbuf", "turn",
              "_pnum", "_newpnum", "again", "has_hit", "move_on", "q_comm", "stat_msg",
              "inv_describe", "playing", "take", "runch", "dir_ch", "last_comm", "last_dir",
              "l_last_comm", "l_last_dir", "n_objs", "lastscore", "terse", "fight_flush",
              "jump", "see_floor", "passgo", "tombstone", "inv_type", "whoami", "fruit",
              "file_name", "countch", "direction", "newcount", "line_cnt", "newpage",
              "lastfmt", "lastarg", "addline_maxlen", "prbuf", "lower_msg", "save_msg",
              "msg_esc", "mon_dmg"):
        a(f"{k} {getattr(g, k)!r}")
    a(f"pos {g.stairs} {g.oldpos} {g.oldrp!r} {g.delta} {g.treas_mp} {g.nh} {g.last_delt} "
      f"{g.chase_this} {g.ch_ret} {g.wander_cp} {g.tele_c} {g.fall_fpos} {g.create_mp} "
      f"{g.zap_bolt.o_launch} {g.weap_info[9].oi_name!r} {g.fix_target_running} {g.cmd_ntimes}")
    for info in (g.things, g.pot_info, g.scr_info, g.ring_info, g.ws_info, g.weap_info,
                 g.arm_info):
        a("info " + " ".join(f"{e.oi_prob}/{e.oi_worth}/{e.oi_know}/{e.oi_guess!r}" for e in info))
    a(f"names {g.s_names} {g.p_colors} {g.r_stones} {g.ws_made} {g.ws_type}")
    a("daemons " + " ".join(f"{d.d_type}/{d.d_func}/{d.d_arg}/{d.d_time}" for d in g.d_list))
    sc = g.status_cache
    a(f"status {sc.hpwidth} {sc.s_hungry} {sc.s_lvl} {sc.s_pur} {sc.s_hp} {sc.s_arm} "
      f"{sc.s_str} {sc.s_exp} {sc.shown}")
    a("log " + repr([(r.kind, r.level, r.pos, r.detail) for r in g.log]))
    return "\n".join(out)
