"""Watching a recorded game: the frontend replays a game log (frontend/gamelog.py) exactly as it was played.

- Entry: "Watch a recorded game" on the title screen -> a list (two columns: "Kept forever" = game-logs\\kept, "Recent
  games" = game-logs itself), each showing date, character name, result and level; or the command line
  `python -m frontend --watch log.txt` (with --watch-speed, --watch-clean).
- Playback = a new Game(seed, starting options) fed the key chunks of the log (after the undo lines are applied, that
  is the recording itself) through the normal game's _send() / _apply(): screen, messages, death animations and
  music are exactly as in a normal game. So what you see is what the player saw at the time.
- During playback the player cannot act in the game: keyboard and mouse only control playback (pause / continue,
  speed 0.25x-8x, single step, next level, choose a level, to some steps before the end, start over, back, thoughts
  on / off, hide the control bar). No game log is written, no score recorded, nothing saved, and the game options in
  the settings are not changed; keys the frontend normally sends for the player (* with no suitable item, automatic
  answers) are never sent: the log already contains them.
- Seeking = replaying quickly from the start (or from the current position onwards) to the target (core send()s
  chunk by chunk without drawing), with the last chunk going through _send() as usual so the message area shows the
  target step's messages. The strength breakdown / status tags (tracker) are only settled step by step over the last
  TRACK_WINDOW chunks before the target (earlier ones start from the status line at that point; this only affects the
  strength breakdown on hover, the numbers on the status line are still exact).
- Pacing (1x = "a skilled player who never pauses": about 12 steps a second when walking, pausing just long enough
  to read a line when there is a message, about 1 second per --More--) comes from DEFAULT_PACE, stored in the
  settings file's "watch" section; the speed factor divides them. Older default values are migrated (clean_watch).
- Games played by the computer carry its reason for each step; a small box in a corner of the map shows it.
- At the end: games that ended in death / victory / quitting stop at the end screen (tombstone etc. + a page "How
  this game ended"), and can be watched again or left; saved / unfinished games stop at the last step, saying the
  recording ends there.

This module does not depend on pygame (drawn in render.py).
"""

from __future__ import annotations

import os
import time

from .gamelog import (END_HEAD, FILE_RE, KV_RE, STEP_RE, STEPS_HEAD, STATE_OF_REASON, game_at_start,
                      is_ai, read_log, thought_text)
from .i18n import Msg, current_language, records, text, ui

SPEEDS = (0.25, 0.5, 1.0, 2.0, 4.0, 8.0)
# Visual pacing (milliseconds at 1x; the speed factor divides them). Written to the settings file's "watch" section and
# can be edited there. "A skilled player who never pauses": walking as fast as the default walking speed (12 steps a
# second), pausing just long enough to read a line when there is a message, about 1 second per --More--.
DEFAULT_PACE = {
    "step_ms": 83,          # pause after an ordinary step (one cell, no message) (about 12 steps a second)
    "msg_ms": 700,          # this step has a message (just enough to read a line)
    "more_ms": 1000,        # pause at each --More--
    "overlay_ms": 1800,     # this step opened a block of text such as the inventory or help
    "level_ms": 1200,       # arrived on a new level
    "end_ms": 3000,         # how long the last messages before death stay before the tombstone
    "back_steps": 30,       # "near end" = jump to this many steps before the last
}
# Older default values: when the settings file holds exactly these (never changed by the player), they are migrated
# to the new defaults; changed ones are kept.
OLD_PACE = {"step_ms": 280, "msg_ms": 1000, "more_ms": 1500, "overlay_ms": 1800, "level_ms": 1500,
            "end_ms": 3000, "back_steps": 30}
PACE_REV = 2                # pace_rev of the settings file's "watch" section: 2 = already the current pacing (stored values are used as they are)
TRACK_WINDOW = 2000         # number of chunks over which the strength breakdown / status tags are worked out when seeking


def default_watch() -> dict:
    d = {"speed": 1.0, "bar": True, "thoughts": True, "pace_rev": PACE_REV}
    d.update(DEFAULT_PACE)
    return d


def clean_watch(d) -> dict:
    """The settings file's "watch" section: checked item by item; unknown or out-of-range values use the default.
    Without pace_rev, items holding exactly an older default are replaced by the new default (migration); values the
    player changed are kept."""
    out = default_watch()
    if not isinstance(d, dict):
        return out
    if d.get("speed") in SPEEDS:
        out["speed"] = float(d["speed"])
    for k in ("bar", "thoughts"):
        if isinstance(d.get(k), bool):
            out[k] = d[k]
    old = d.get("pace_rev") != PACE_REV
    for k in DEFAULT_PACE:
        v = d.get(k)
        if isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= (1000 if k == "back_steps" else 20000):
            if old and v == OLD_PACE[k]:
                continue                                # an older default: use the new default
            out[k] = v
    return out


# ---------------------------------------------------------------- the list
RESULT_KEYS = ("died", "won", "quit", "error", "saved", "playing")


def summarize(path: str) -> dict | None:
    """One line of the list: reads only the header and the end of the file (fast even for big files). None when it
    cannot be read / is not a game log.
    Returns {path, file, started, name, result (died/won/quit/error/saved/playing), level, header}."""
    header: dict = {}
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            first = f.readline()
            if not first.startswith("ROGUE"):
                return None
            for _ in range(200):
                line = f.readline()
                if not line or line.rstrip("\r\n") == STEPS_HEAD:
                    break
                m = KV_RE.match(line.rstrip("\r\n"))
                if m:
                    header[m.group(1)] = m.group(2)
            f.seek(0, os.SEEK_END)
            size = f.tell()
        with open(path, "rb") as fb:
            fb.seek(max(0, size - 32768))
            tail = fb.read().decode("utf-8", errors="replace").splitlines()
    except OSError:
        return None
    if "seed" not in header:
        return None
    end: dict = {}
    level = None
    in_end = False
    for line in tail:
        if line == END_HEAD:
            in_end = True
            continue
        if in_end:
            m = KV_RE.match(line)
            if m:
                end[m.group(1)] = m.group(2)
            continue
        m = STEP_RE.match(line)
        if m and m.group(3).isdigit():
            level = int(m.group(3))
    if end.get("result"):
        result = end["result"]
        if str(end.get("level", "")).isdigit():
            level = int(end["level"])
    else:
        fm = FILE_RE.match(os.path.basename(path))
        result = fm.group(1) if fm and fm.group(1) in ("saved", "playing") else "playing"
    return {"path": path, "file": os.path.basename(path), "started": header.get("started", ""),
            "name": header.get("name", ""), "result": result, "level": level,
            "header": header,
            "mtime": _mtime(path)}


def _mtime(path: str) -> float:
    try:
        return os.path.getmtime(path)
    except OSError:
        return 0.0


def list_logs(store, ai_store=None) -> tuple[list, list]:
    """(kept forever, recent games): each sorted by start time, newest first. store is a GameLogStore; the games in
    ai_store (played by the computer) join the recent ones."""
    kept = []
    for n in store.kept_list():
        s = summarize(os.path.join(store.kept_dir, n))
        if s is not None:
            kept.append(s)
    recent = []
    for st in (store, ai_store):
        for n in st.list() if st is not None else ():
            s = summarize(os.path.join(st.dir, n))
            if s is not None:
                recent.append(s)
    key = (lambda s: (s["started"], s["mtime"], s["file"]))
    kept.sort(key=key, reverse=True)
    recent.sort(key=key, reverse=True)
    return kept, recent


def ai_recipe(header: dict) -> str:
    """"AI (first-win)" -> "first-win"."""
    return str(header.get("player", "")).partition("(")[2].rstrip(")")


def row_text(s: dict) -> str:
    """One line of the list: date time  name  result  level N."""
    when = s["started"][:16] if s["started"] else "?"
    res = ui("watch.res." + s["result"]) if s["result"] in RESULT_KEYS else s["result"]
    lvl = ui("watch.row.level", n=s["level"]) if s["level"] else ""
    return "  ".join(x for x in (when, s["name"] or "?", res, lvl) if x)


# ---------------------------------------------------------------- the state of one playback
class WatchRun:
    def __init__(self, path: str, info: dict, prefs: dict, origin: str = "list") -> None:
        self.path = path
        self.info = info
        self.header = info["header"]
        self.chunks: list[str] = list(info["chunks"])
        self.marks = list(info.get("marks") or [None] * len(self.chunks))
        self.thoughts: list[str] = list(info.get("thoughts") or [""] * len(self.chunks))
        self.prefs = prefs                  # the settings file's "watch" section (speed, control bar, thoughts, pacing)
        self.origin = origin                # 'list' (from the list) / 'ai' (the menu "Watch the AI") / 'cli' (--watch)
        self.idx = 0                        # how many chunks have been played
        self.paused = False
        self.next_at: float | None = None
        self.phase = "play"                 # play / dying (the last messages held) / done (the recording ended, stopped at the last step)
        self.notice = None                  # a line on the control bar: (UI text key, arguments)
        self.error = None                   # why the replay failed (a damaged log, etc.)
        self._levels = None

    # settings
    @property
    def speed(self) -> float:
        return float(self.prefs.get("speed", 1.0))

    def pace(self, key: str) -> float:
        """The seconds of a kind of pause (already scaled by the speed)."""
        return max(0, int(self.prefs.get(key, DEFAULT_PACE[key]))) / 1000.0 / max(0.01, self.speed)

    @property
    def total(self) -> int:
        return len(self.chunks)

    def thought(self) -> str:
        """The computer's reason for the step just played, in the interface language ('' when there is none)."""
        return thought_text(self.thoughts[self.idx - 1], current_language()) if self.idx else ""

    def has_thoughts(self) -> bool:
        return any(self.thoughts)

    # The level after each step (the level written in the log; steps without one keep the previous step's)
    def levels(self) -> list:
        if self._levels is None:
            out, cur = [], None
            for mk in self.marks:
                if mk is not None:
                    cur = mk[1]
                out.append(cur)
            first = next((x for x in out if x is not None), 1)
            self._levels = [x if x is not None else first for x in out]
        return self._levels

    def segments(self) -> list:
        """[(level, the first step on that level (counting from 1))] in the order reached (going up and down again
        gives two entries)."""
        segs = []
        prev = None
        for i, lv in enumerate(self.levels()):
            if lv != prev:
                segs.append((lv, i + 1))
                prev = lv
        return segs


# ---------------------------------------------------------------- the watching part of Session (a mixin, placed before ControlsMixin)
class WatchMixin:
    watch: WatchRun | None = None

    # ================================================================ settings
    def watch_prefs(self) -> dict:
        st = getattr(self, "settings", None)
        if st is not None:
            return st.watch
        if not hasattr(self, "_watch_prefs"):
            self._watch_prefs = default_watch()
        return self._watch_prefs

    def _watch_save_prefs(self) -> None:
        st = getattr(self, "settings", None)
        if st is not None:
            try:
                st.save()
            except OSError:
                pass

    def watching(self) -> bool:
        return self.watch is not None and self.mode in ("play", "end")

    # ================================================================ the list
    def watch_store(self):
        from .gamelog import GameLogStore
        return self.gamelogs if self.gamelogs is not None else GameLogStore()

    def open_watch_list(self) -> bool:
        """"Watch a recorded game" on the title screen: the two-column list. When both are empty, a line is shown on the
        title screen."""
        kept, recent = list_logs(self.watch_store(), self.ai_store() if self.gamelogs is not None else None)
        if not kept and not recent:
            self.mode = "title"
            self.notice = ui("watch.none")
            self.notice_style = "info"
            return False
        col = 1 if recent else 0
        old = getattr(self, "wl", None)
        if old is not None and old["cols"][old["col"]]:
            col = old["col"]
        self.wl = {"cols": [kept, recent], "col": col, "sel": [0, 0], "scroll": [0, 0]}
        self.mode = "watchlist"
        return True

    WL_ROWS = 16                            # lines per column on one screen

    def _watchlist_key(self, key: str) -> None:
        wl = self.wl
        col = wl["col"]
        rows = wl["cols"][col]
        if key == "\x1b":
            self.mode = "title"
            self.menu = self.TITLE_ITEMS.index("watch")
            return
        if key in ("<left>", "<right>", "\t", "h", "l"):
            other = 1 - col
            if wl["cols"][other]:
                wl["col"] = other
            return
        if not rows:
            return
        if key in ("j", "k"):
            d = 1 if key == "j" else -1
            wl["sel"][col] = (wl["sel"][col] + d) % len(rows)
            self._wl_scroll(col)
        elif key in ("\r", "\n", " "):
            self.watch_open(rows[wl["sel"][col]]["path"], origin="list")

    def _wl_scroll(self, col: int) -> None:
        wl = self.wl
        sel, top = wl["sel"][col], wl["scroll"][col]
        if sel < top:
            top = sel
        elif sel >= top + self.WL_ROWS:
            top = sel - self.WL_ROWS + 1
        wl["scroll"][col] = top

    def watch_list_click(self, col: int, i: int) -> None:
        wl = self.wl
        rows = wl["cols"][col]
        if 0 <= i < len(rows):
            wl["col"] = col
            wl["sel"][col] = i
            self.watch_open(rows[i]["path"], origin="list")

    def watch_list_wheel(self, dy: int) -> None:
        wl = self.wl
        col = wl["col"]
        n = len(wl["cols"][col])
        if n:
            wl["scroll"][col] = max(0, min(max(0, n - self.WL_ROWS), wl["scroll"][col] - dy))

    # ================================================================ open / watch again / back
    def watch_open(self, path: str, origin: str = "list") -> bool:
        """Start playing a game log. When it cannot be read, go back to the list (or the title screen) with a line."""
        from core import CORE_VERSION
        try:
            info = read_log(path)
            h = info["header"]
            game = game_at_start(info)
        except Exception as e:                          # a damaged file, not a game log, ...
            self._watch_fail(ui("watch.bad", name=os.path.basename(path), err=type(e).__name__), origin)
            return False
        run = WatchRun(path, info, self.watch_prefs(), origin)
        if h.get("rules", "") != CORE_VERSION:
            run.notice = ("watch.version", {"rules": h.get("rules") or "?", "now": CORE_VERSION})
        if not run.chunks:
            run.notice = ("watch.empty", {})
        self.watch = run
        self.start(game)                                # start() sees watch: nothing recorded, no hints
        self.watch = run
        return True

    def _watch_fail(self, msg: str, origin: str) -> None:
        self.watch = None
        self._reset_play()
        if origin == "list" and self.open_watch_list():
            self.wl_notice = msg
        else:
            self.mode = "title"
            self.notice = msg
            self.notice_style = "warn"

    def watch_restart(self) -> None:
        w = self.watch
        if w is not None:
            self.watch_open(w.path, w.origin)

    def watch_back(self) -> None:
        """Back: return to the list (to the title screen when the list is empty, or to the menu "Watch the AI")."""
        origin = self.watch.origin if self.watch is not None else "list"
        self.watch = None
        self._reset_play()
        self.store = self.main_store
        self.wl_notice = None
        if origin == "ai":
            self.mode = "title"
            self.open_ai_menu()
        elif not self.open_watch_list():
            self.mode = "title"
            self.menu = self.TITLE_ITEMS.index("watch")

    # ================================================================ playback
    def _watch_running(self) -> bool:
        w = self.watch
        return (w is not None and self.mode == "play" and not w.paused
                and (w.phase == "dying" or w.phase == "play"))

    def busy(self) -> bool:
        return self._watch_running() or super().busy()

    def tick(self, now: float) -> None:
        self._watch_clock = now
        if self.watch is not None and self.mode == "play":
            self.watch_tick(now)
        super().tick(now)

    def _wnow(self) -> float:
        """The current time: the same clock as tick(now) (app.py uses time.monotonic(); tests can pass a fake clock)."""
        t = getattr(self, "_watch_clock", None)
        return t if t is not None else time.monotonic()

    def watch_tick(self, now: float) -> None:
        w = self.watch
        if not self._watch_running():
            return
        if w.next_at is None:
            w.next_at = now + 0.4                       # a short pause at the start to take in the first screen
            return
        if now < w.next_at:
            return
        self.watch_advance(now)

    def watch_advance(self, now: float | None = None) -> None:
        """Advance once: first the --More-- of this step, then the next chunk; after the messages held at death, the
        end screen."""
        w = self.watch
        if now is None:
            now = self._wnow()
        if w is None or self.mode != "play" or w.error:
            return
        if self.more_active:
            self.more_idx += 1
            if self.more_active:
                w.next_at = now + w.pace("more_ms")
            elif self.game.over:
                self._watch_over()
                w.next_at = now + w.pace("end_ms")
            else:
                w.next_at = now + w.pace("msg_ms")
            return
        if w.phase == "dying" or self.game.over:
            self._watch_finish()
            return
        if w.idx >= w.total:
            w.phase = "done"
            w.paused = True
            w.notice = ("watch.ended", {})
            return
        old_level = self.view.status.level if self.view is not None else None
        try:
            self._send(w.chunks[w.idx])
        except Exception as e:                          # the log does not match the rules (another rules version, etc.): stop and say so
            w.error = type(e).__name__
            w.paused = True
            w.notice = ("watch.broken", {"err": w.error})
            return
        w.idx += 1
        w.next_at = now + self._watch_delay(old_level)

    def _watch_delay(self, old_level) -> float:
        w = self.watch
        if self.more_active:
            return w.pace("more_ms")
        if self.game.over:
            return w.pace("end_ms")
        if self.view is not None and old_level is not None and self.view.status.level != old_level:
            return w.pace("level_ms")
        if self.overlay() is not None:
            return w.pace("overlay_ms")
        if self.batch_fresh:
            return w.pace("msg_ms")
        return w.pace("step_ms")

    def _watch_over(self) -> None:
        """The game is over (death etc.): the last messages stay for end_ms first, then the end screen."""
        w = self.watch
        w.phase = "dying"
        self.hold.cancel()

    def _watch_finish(self) -> None:
        """The end screen: the victory banner, the tombstone / the screen at the end (as in a normal game), and a last
        page with this game's result; no score recorded, no game log written."""
        w = self.watch
        r = self.game.result or {}
        reason = r.get("reason", "")
        pages = []
        if reason == "won":
            pages.append(records.text_lines(r.get("banner", ()), r.get("banner_records")))
        screen = list(r.get("screen", ()))
        if screen:
            pages.append(records.text_lines(screen, r.get("screen_records")))
        pages.append(self.watch_result_page())
        killed = reason == "killed"
        self._show_end(pages)
        self.end_killed = killed
        w.phase = "end"

    def watch_result_page(self) -> tuple:
        """The last page of the end screen: this game's result (outcome, level, cause of death, score, turns,
        character name)."""
        w = self.watch
        g = self.game
        r = g.result or {}
        state = STATE_OF_REASON.get(r.get("reason", ""), "error")
        cause = ""
        if r.get("reason") == "killed":
            kr = r.get("killer_record")
            cause = text(Msg(str(r.get("killer") or ""), kr)) if kr is not None else str(r.get("killer") or "")
        lines = [ui("watch.result.title"), "",
                 (ui("watch.result.ai", recipe=ai_recipe(w.header)) if is_ai(w.header)
                  else ui("watch.result.who", name=w.header.get("name", "") or "?")),
                 ui("watch.result.how", res=ui("watch.res." + state)),
                 ui("watch.result.level", n=r.get("level", g.view().status.level))]
        if cause:
            lines.append(ui("watch.result.cause", cause=cause))
        lines += [ui("watch.result.score", n=r.get("score", 0)), ui("watch.result.turns", n=g.turn)]
        return tuple(Msg(t) for t in lines)

    # ================================================================ controls
    def watch_toggle_pause(self) -> None:
        w = self.watch
        if w is None or self.mode != "play":
            return
        if w.phase == "done" or w.error:
            return
        w.paused = not w.paused
        if not w.paused:
            w.next_at = self._wnow() + 0.15
        w.notice = None

    def watch_step(self) -> None:
        """Single step: pause, then advance once (one --More-- or one chunk)."""
        w = self.watch
        if w is None or self.mode != "play" or w.error:
            return
        w.paused = True
        if w.phase == "dying" and not self.more_active:
            self._watch_finish()
            return
        self.watch_advance()

    def watch_speed(self, d: int) -> None:
        w = self.watch
        p = self.watch_prefs()
        cur = float(p.get("speed", 1.0))
        i = min(range(len(SPEEDS)), key=lambda k: abs(SPEEDS[k] - cur))
        i = max(0, min(len(SPEEDS) - 1, i + d))
        p["speed"] = SPEEDS[i]
        self._watch_save_prefs()
        if w is not None and w.next_at is not None and not w.paused:
            w.next_at = min(w.next_at, self._wnow() + w.pace("step_ms"))

    def watch_toggle(self, key: str) -> None:
        """Switch 'bar' (the control bar) or 'thoughts' (the box with the computer's reasons) on / off, stored in the
        settings."""
        p = self.watch_prefs()
        p[key] = not bool(p.get(key, True))
        self._watch_save_prefs()

    @property
    def watch_bar(self) -> bool:
        return bool(self.watch_prefs().get("bar", True))

    @property
    def watch_thoughts(self) -> bool:
        return bool(self.watch_prefs().get("thoughts", True))

    def watch_seek(self, target: int) -> None:
        """Jump to "target chunks played": replay quickly from the start (target before the current position) or from
        the current position to target-1, with the last chunk going through _send() as usual (the message area shows
        that step's messages). Paused / playing stays as it was after the jump."""
        from .tracker import StatTracker
        w = self.watch
        if w is None or not w.chunks:
            return
        target = max(1, min(w.total, int(target)))
        if self.mode == "end":
            self.mode = "play"
        g, base, st = self.game, w.idx, self.stats
        if target <= w.idx or g is None or g.over or w.error:
            g = game_at_start(w.info)
            base, st = 0, None
        last = target - 1
        try:
            if last - base > TRACK_WINDOW:
                for c in w.chunks[base:last - TRACK_WINDOW]:
                    g.send(c)
                base, st = last - TRACK_WINDOW, None
            v = g.view()
            # Light orb records are worked out along with the fast replay (continuing from the current position keeps the
            # current ones; from the start / after skipping a lot they start empty, and rooms lit earlier by a wand of
            # light are drawn as ordinary lit rooms)
            from .lights import LightState, light_room_zapped
            from .scene32 import lit_room
            ls = LightState()
            from .rust import RustTracker
            rt = self.rust.copy() if st is not None else RustTracker()
            from .floor import FloorTracker
            ft = self.floor.copy() if st is not None else FloorTracker()
            from .traps import TrapTracker
            tt = self.traps.copy() if st is not None else TrapTracker()
            if st is None:
                tt.update(None, v, None)
            if st is None:
                ft.update(None, v, None)
            kind, sent = g.waiting.kind, ""
            if st is None:
                st = StatTracker.start(v)
            else:
                st = st.copy()
                ls.level, ls.orbs = self.lights.level, [dict(o) for o in self.lights.orbs]
            ls.on_view(v)
            for c in w.chunks[base:last]:
                r = g.send(c)
                v2 = g.view()
                tags0 = set(st.tags)
                st.update(v, v2, records.step_messages(r))
                tt.update(v, v2, r, (c if kind == "command" else sent + c), tags0 | set(st.tags))
                ls.on_view(v2)
                rt.update(v, v2, r)
                sent = c if kind == "command" else sent + c
                ft.update(v, v2, r, sent)
                kind = g.waiting.kind
                if light_room_zapped(r):
                    rect = lit_room(v2)
                    if rect is not None:
                        ls.add_orb(rect, was_lit=lit_room(v) == rect)
                v = v2
        except Exception as e:
            w.error = type(e).__name__
            w.paused = True
            w.notice = ("watch.broken", {"err": w.error})
            return
        # Switch to the fast-forwarded game (the same screen-state reset as start(), without starting a game log or hints)
        self.anim.clear()
        self.units.reset()
        self.lights = ls
        self.rust = rt
        self.rust.update(None, v, None)
        self.floor = ft
        self.traps = tt
        self.cam.snap()
        self.game = g
        self.view = v
        self.stats = st
        self.result = None
        self.more_idx = 0
        self.end_wait = False
        self.msglog.clear()
        self.batch, self.batch_fresh = (), False
        self.chunks = []
        w.idx = last
        w.phase = "play"
        w.notice = None
        old_level = v.status.level
        try:
            self._send(w.chunks[last])
        except Exception as e:
            w.error = type(e).__name__
            w.paused = True
            w.notice = ("watch.broken", {"err": w.error})
            return
        w.idx = target
        w.next_at = self._wnow() + self._watch_delay(old_level)

    def watch_next_level(self) -> None:
        w = self.watch
        if w is None:
            return
        levels = w.levels()
        cur = self.view.status.level if self.view is not None else None
        for i in range(w.idx, w.total):
            if levels[i] != cur:
                self.watch_seek(i + 1)
                return
        w.notice = ("watch.no_next_level", {})

    def watch_near_end(self) -> None:
        w = self.watch
        if w is None:
            return
        n = int(self.watch_prefs().get("back_steps", DEFAULT_PACE["back_steps"]))
        self.watch_seek(max(1, w.total - n))

    def open_watch_levels(self) -> None:
        """"Choose a level": lists each level in the order reached (with the step it starts at); choosing one jumps there.
        The level on screen is selected at first."""
        from .controls import Menu, MenuItem
        w = self.watch
        if w is None:
            return
        segs = w.segments()
        if not segs:
            return
        from . import layout as L
        menu = Menu("watchlevels", ui("watch.levels.title"),
                    [MenuItem(ui("watch.levels.item", n=lv, step=first), ("watch", "seek", first)) for lv, first in segs],
                    anchor=(L.side_x(False)[2], L.BOT_Y))
        menu.sel = max(0, sum(first <= w.idx for _lv, first in segs) - 1)
        self.ui.append(menu)

    # ================================================================ input
    WATCH_KEYS = {
        "space": "pause", "kp5": "pause",
        "right": "step", ".": "step", "kp6": "step",
        "+": "faster", "=": "faster", "kp+": "faster", "]": "faster",
        "-": "slower", "kp-": "slower", "[": "slower",
        "n": "next", "N": "next", "pagedown": "next",
        "l": "levels", "L": "levels",
        "e": "near_end", "E": "near_end", "end": "near_end",
        "h": "bar", "H": "bar", "tab": "bar",
        "t": "thoughts", "T": "thoughts",
        "r": "restart", "R": "restart", "home": "restart",
        "esc": "back", "q": "back", "Q": "back",
    }

    def watch_action(self, name: str) -> None:
        if name == "pause":
            self.watch_toggle_pause()
        elif name == "step":
            self.watch_step()
        elif name == "faster":
            self.watch_speed(1)
        elif name == "slower":
            self.watch_speed(-1)
        elif name == "next":
            self.watch_next_level()
        elif name == "levels":
            self.open_watch_levels()
        elif name == "near_end":
            self.watch_near_end()
        elif name in ("bar", "thoughts"):
            self.watch_toggle(name)
        elif name == "restart":
            self.watch_restart()
        elif name == "back":
            if self.mode == "play" and not self.watch_bar:
                self.watch_toggle("bar")                # with the control bar hidden, Esc first brings it back
            else:
                self.watch_back()

    def key_down(self, trig: str, now: float = 0.0) -> None:
        if self.watching():
            self.anim.skip()                            # a key fast-forwards the animation playing
            self.trigger(trig)                          # watching: no holding to walk
            return
        super().key_down(trig, now)

    def key_up(self, trig: str, now: float = 0.0) -> None:
        if self.watching():
            return
        super().key_up(trig, now)

    def trigger(self, t: str) -> None:
        if not self.watching() or not t:
            super().trigger(t)
            return
        g = self.bindings.global_func(t)
        if g == "language":
            self.toggle_language()
            return
        if self.ui:
            super().trigger(t)                          # the "choose a level" menu
            return
        if self.mode == "play" and g in ("stairs_view", "recenter"):
            self._global(g)                             # F5 look at the stairs, F6 back to the hero (rebindable)
            return
        if self.mode == "play" and t == "esc" and self.cam_free():
            self.recenter()                             # after dragging the view elsewhere, Esc first goes back to the hero
            return
        if self.mode == "end":
            name = self.WATCH_KEYS.get(t)
            if name in ("restart", "back"):
                self.watch_action(name)
            elif t in ("space", "enter", "right", "pagedown"):
                if self.end_page < len(self.end_pages) - 1:
                    self.end_page += 1
            elif t in ("left", "pageup"):
                self.end_page = max(0, self.end_page - 1)
            return
        name = self.WATCH_KEYS.get(t)
        if name is None and t == "enter":
            name = "step"
        if name is not None:
            self.watch_action(name)

    def click(self, x: int, y: int, button: str, mods=()) -> None:
        if not self.watching():
            super().click(x, y, button, mods)
            return
        from . import layout as L
        hits = self.hits if getattr(self, "hits_state", None) == self.hit_state() else []
        for rect, action in reversed(hits):
            if L.inside(rect, x, y):
                self._hit(action, button)
                return
        if self.ui:
            self.ui.pop()                               # a click outside the "choose a level" menu: close it
            return
        if self.mode == "play" and self._view_click(x, y, button):
            return                                      # the minimap (the main view can be dragged with the left button)
        if self.mode == "end":
            if button == "left" and self.end_page < len(self.end_pages) - 1:
                self.end_page += 1                      # end screen: a click goes to the next page (stops at the last)
            return
        if self.mode == "play" and not self.watch_bar and button == "left":
            bx = L.side_x(False)[2]
            if x >= bx and y >= L.BOT_Y:
                self.watch_toggle("bar")                # control bar hidden: clicking the bottom right brings it back

    def _hit(self, action, button: str) -> None:
        if action[0] == "watch":
            if button == "left":
                self.watch_action(action[1])
            return
        if action[0] == "wlrow":
            if button == "left":
                self.watch_list_click(action[1], action[2])
            return
        if action[0] == "wlcol":
            if button == "left" and self.wl["cols"][action[1]]:
                self.wl["col"] = action[1]
            return
        if self.watching():
            # During playback the item popups, yes / no buttons etc. of that moment are still drawn (registering
            # clickable areas such as pick / raw), but clicking them must not send keys to the game: only the "choose a
            # level" menu and closing count
            top = self.ui[-1] if self.ui else None
            if action[0] == "menu" and getattr(top, "kind", "") == "watchlevels" or action[0] in (
                    "close", "recenter"):
                super()._hit(action, button)
            return
        super()._hit(action, button)

    def menu_action(self, a) -> None:
        if a[0] == "watch":
            if a[1] == "seek":
                self.watch_seek(a[2])
            return
        super().menu_action(a)

    def wheel(self, dy: int) -> None:
        if self.mode == "watchlist":
            self.watch_list_wheel(dy)
            return
        super().wheel(dy)

    # ================================================================ what is not shown / done while watching
    def _after_step(self) -> None:
        if self.watch is not None:
            return                                      # the log already has the keys the frontend sent automatically at the time
        super()._after_step()

    @property
    def kb_only(self) -> bool:
        if self.watch is not None:
            return not self.watch_bar                   # control bar hidden: equipment bar + pack centred, a clean picture
        return bool(getattr(self, "prefs", {}).get("keyboard_only", False))

    def tooltips(self) -> list:
        if self.watch is not None and not self.watch_bar:
            return []
        return super().tooltips()

    def toast(self):
        if self.watch is not None:
            return None
        return super().toast()

    def watch_status(self) -> dict:
        """What the control bar shows."""
        w = self.watch
        v = self.view
        return {"paused": w.paused, "speed": w.speed, "idx": w.idx, "total": w.total,
                "level": v.status.level if v is not None else 0, "turn": self.game.turn if self.game else 0,
                "phase": w.phase, "notice": w.notice, "thoughts": self.watch_thoughts,
                "has_thoughts": w.has_thoughts()}
