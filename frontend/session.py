"""The frontend's state machine and game driver (does not depend on pygame; usable directly in headless scripts).

Drives the game only through core's public interface: Game / send / view / clone / load_game /
actions.interrupt_keys. Keys are always the original's key characters (control keys as '\\x1b', '\\x03', '\\x10', ...);
translating pygame events into keys happens in keys.py.

--More--: one send() makes core return all messages at once, plus more_points, the number of messages there were at
each --More--. They are shown one at a time as "the message on row 0 at that point + --More--", and space continues:
- ESC: during a multi-turn command (count prefix, f/F, a) it is the shortcut for "stop": go back to the backup before
  the command and send actions.interrupt_keys(keys, k) instead (= pressing Ctrl-C at the k-th --More-- in the original
  and answering n), exactly matching the original key by key; in the slow inventory list (more_esc true) ESC is sent
  to stop the list as in the original; anywhere else it is the same as space.
- Ctrl-C: asks "really quit?" as the original does (the text taken from core's actual output) and resends with the
  player's answer.
"""

from __future__ import annotations

import random
import re
import time

from core import Game, GameOptions, Rec, actions, load_game

from .paths import frozen
from .aiwatch import AiMixin
from .controls import ControlsMixin
from .i18n import LANGUAGES, Msg, current_language, records, set_language, text, ui
from .lastcmd import CmdMirror
from .notes import Notes
from .tracker import StatTracker, rebuild as rebuild_stats
from .saves import SaveStore
from .watch import WatchMixin

ESC = "\x1b"
CTRL_C = "\x03"
F2 = "<F2>"                     # the frontend's own key (not sent to core): switch the interface language
ENTER = ("\r", "\n")
INV_LINE = re.compile(r"^[a-z]\) ")
PRESS_SPACE = "--Press space to continue--"
# These two lines of save.c are shown by the frontend (core does not touch the file system); their records use the
# frontend's own ids (language pack MESSAGES)
EXISTS = Msg("File exists.  Do you wish to overwrite it?", Rec("fe.save.exists", {}))
ANSWER_YN = Msg("Please answer Y or N", Rec("fe.save.answer_yn", {}))


# Prompts: the message area shows them as questions (on the last line, with an input cursor), and the message log does
# not keep them. Ids are in core/msgcat.py; fe.* are the two save.c lines shown by the frontend. ring.lr /
# disc.typeone are the prompts repeated after a wrong answer.
PROMPT_IDS = frozenset({"getitem.prompt", "help.prompt", "what.prompt", "call.prompt", "call.prompt.t",
                        "disc.prompt", "ring.hand", "ring.lr", "dir.prompt", "save.prompt",
                        "quit.really", "inv.which", "disc.typeone", "fe.save.exists",
                        "fe.save.answer_yn"})
PROMPT_KINDS = ("direction", "item", "hand", "line", "yesno", "char")


def msg_ids(m) -> set:
    """The record ids of the parts of one message (Msg)."""
    r = getattr(m, "rec", None)
    parts = getattr(r, "parts", None)
    if parts is None:
        return {r.id} if getattr(r, "id", None) else set()
    return {p.rec.id for p in parts if p.rec is not None}


def is_prompt(m) -> bool:
    return bool(msg_ids(m) & PROMPT_IDS)


def _step_ids(res) -> list:
    """The ids of all message parts of one step (in order; parts without a record do not count)."""
    out = []
    for mr in getattr(res, "message_records", ()) or ():
        for p in getattr(mr, "parts", ()):
            if getattr(p, "rec", None) is not None:
                out.append(p.rec.id)
    return out


def random_seed() -> int:
    """The frontend creates the seed (core reads no clock)."""
    return random.SystemRandom().randrange(1, 2 ** 31)


class Session(AiMixin, WatchMixin, ControlsMixin):
    """Key bindings, mouse, popups and so on live in ControlsMixin (controls.py): trigger() / key_down() / click()
    all end up calling press(original keys). press() itself only takes original keys and can be used directly by tests
    and scripts.
    Watching recorded games lives in WatchMixin (watch.py): while self.watch is not None, keyboard and mouse only
    control playback. Letting the computer play lives in AiMixin (aiwatch.py)."""

    def __init__(self, store: SaveStore | None = None, options: GameOptions | None = None,
                 seed_fn=random_seed, settings=None, scores=None, bindings=None, gamelogs=None) -> None:
        self.store = store or SaveStore()
        # Game logs (frontend/gamelog.py): a GameLogStore or None (no logging; the default for tests)
        self.gamelogs = gamelogs
        self.glog = None                    # the GameLog being written (real games only)
        self._glog_resume = None            # loading: the game log file name recorded in the save's side file ('' = none)
        self._glog_keep = False             # start() installed a replay of the same game (a save that failed, etc.): keep writing the same log
        self._glog_auto = 0                 # >0: the keys being sent are sent automatically by the frontend for the player
        self.folder_opener = None           # function opening a folder (app.py sets os.startfile); None = do not really open it
        self.opened_folder = None           # path of the last "open the game logs folder" (for tests)
        self.main_store = self.store
        import os as _os
        self.scores = scores                  # frontend.scores.ScoreBoard or None (no score list)
        self.settings = settings              # frontend.settings.Settings or None (no settings file read or written)
        if settings is not None:
            set_language(settings.language)
        self._options = options
        self.seed_fn = seed_fn
        self._in_options = False
        self.mode = "title"                 # title / load / play / end
        self.menu = 0
        self.saves: list[str] = []
        self.notice: str | None = None      # a hint line on the title screen (already translated)
        self.notice_style = "warn"          # that line's colour: 'warn' (red, something went wrong) / 'info' (light cyan, ordinary information)
        self.want_exit = False
        self._log_added = 0
        # The frontend's preferences (General settings page): auto-confirm --More--, walking speed, ...
        self.prefs = dict(settings.general) if settings is not None else {
            "auto_more": True, "walk_rate": 12, "keyboard_only": False,
            "anim": "normal", "music": True, "music_volume": 20, "minimap": True,
            "hero_look": "a1"}
        self.watch = None                           # the game log being played (watch.WatchRun)
        self.wl = None                              # state of the watch list (two columns, selection, scrolling)
        self.wl_notice = None                       # a line on the watch list (a log could not be read, etc.)
        # The codex (across games; codex.json lives in the settings file's directory; only in memory without a settings file)
        from .codex import CodexStore
        self.codex = CodexStore(_os.path.join(_os.path.dirname(settings.path), "codex.json")
                                if settings is not None and getattr(settings, "path", None) else None)
        self._init_controls(bindings)
        self._reset_play()
        if settings is not None and not settings.keys_chosen:
            self.mode = "first"             # the first start asks once which key preset to use
            self.menu = 0

    def _reset_play(self) -> None:
        self.game: Game | None = None
        self.view = None
        self.result = None
        self.msgs: tuple[Msg, ...] = ()
        self.batch: tuple[Msg, ...] = ()    # message area: the messages of the latest action that had messages (prompts excluded)
        self.batch_fresh = False            # whether batch comes from the most recent action (otherwise shown dimmed)
        self.end_wait = False               # the character died: the last messages stay until a key / click, then the tombstone
        self.more_idx = 0
        self.backup: Game | None = None
        self.chunks: list[str] = []
        self.cmds = CmdMirror()             # this / the previous command (tells who asked for a name box, lastcmd.py)
        self.prev_row0 = ""
        self.modal = None                   # ('quit', k, Msg) / ('overwrite', file name, recording)
        self.end_pages: list[tuple[Msg, ...]] = []
        self.end_page = 0
        self.end_killed = False
        self.end_hl: tuple[int, int] | None = None     # (page, line): this game's line in the score list
        self.saved_path: str | None = None
        # "Keep this game forever" on the result screen. end_log = the game log just finished (full path; None when there
        # is none), end_kept = its path after copying into kept, end_keep_err = why the copy failed
        self.end_log: str | None = None
        self.end_kept: str | None = None
        self.end_keep_err: str | None = None
        self.notes = Notes()                # item notes (the frontend's own, not recorded; cleared for a new game)
        from .usage import UseTracker
        self.usage = UseTracker()           # kinds confirmed by unique messages in this game, "last used" (in the save's side file)
        self.usage_backup = None
        from .rust import RustTracker
        self.rust = RustTracker()           # how often the armor rusted (only to choose icons; in the save's side file)
        self.rust_backup = None             # the rust counts before the command (for resending after stopping at a --More--)
        self.rust_flash = None              # the armor just rusted: the equipment-bar cell's frame lights up for about 0.4 s
        from .floor import FloorTracker
        self.floor = FloorTracker()         # floor items "held before or not": where dropped / thrown things landed (in the save's side file)
        self.floor_backup = None
        from .traps import TrapTracker
        self.traps = TrapTracker()          # which kind each trap is (only those the player knows; only to choose icons; in the save's side file)
        self.traps_backup = None
        self.inv_scroll = 0                 # first line shown of the pack list / item popup
        self.inv_page = (0, 0)              # filled in by the renderer: (lines per page, total lines)
        self.stats = StatTracker()          # strength breakdown and status tags (worked out from public events)
        self.stats_backup = None            # the worked-out state before the command (for resending after stopping at a --More--)
        self.stat_pin = None                # a strength / status-tag popup pinned by a click: 'str' / tag name
        self.stat_rects = {}                # positions of the strength part / status tags registered by the renderer
        self._reset_controls()

    @property
    def options(self) -> GameOptions:
        """The starting options of a new game: those given to the constructor, else those saved in the settings file,
        else the defaults."""
        if self._options is not None:
            return self._options
        if self.settings is not None:
            return self.settings.game_options()
        return GameOptions()

    # ================================================================ language
    def toggle_language(self) -> None:
        """Switch the interface language (display only; game state and recording untouched) and store it in the
        settings file."""
        codes = list(LANGUAGES)
        new = codes[(codes.index(current_language()) + 1) % len(codes)]
        set_language(new)
        if self.settings is not None:
            self.settings.language = new
            self.settings.save()

    # ================================================================ input
    def press(self, key: str) -> None:
        if not key:
            return
        if key == F2:
            self.toggle_language()
            return
        handler = {"title": self._title_key, "load": self._load_key, "play": self._play_key,
                   "end": self._end_key, "first": self._first_key,
                   "watchlist": self._watchlist_key}[self.mode]
        handler(key)

    def press_all(self, keys) -> None:
        for k in keys:
            self.press(k)

    # ---------------------------------------------------------------- title screen
    # "Language" is on the General settings page; the L key and F2 still switch the language directly
    END_KEEP_KEY = "p"              # shortcut of "Keep this game forever" on the result screen (shown in the on-screen hint)
    TITLE_ITEMS = ("new", "load", "ai", "watch", "codex", "scores", "settings", "logs", "quit")

    def _first_key(self, key: str) -> None:
        if key in ("j", "k", "\t"):
            self.menu = 1 - self.menu
        elif key in ENTER or key == " ":
            self.choose_first(self.FIRST_ITEMS[self.menu])
        elif key == "1":
            self.choose_first("modern")
        elif key == "2":
            self.choose_first("original")

    def _title_key(self, key: str) -> None:
        n = len(self.TITLE_ITEMS)
        if key in ("j", "\t"):
            self.menu = (self.menu + 1) % n
        elif key == "k":
            self.menu = (self.menu - 1) % n
        elif key in ENTER or key == " ":
            self._title_choose(self.TITLE_ITEMS[self.menu])
        elif key in ("o", "O"):
            self._title_choose("settings")
        elif key in ("n", "N"):
            self._title_choose("new")
        elif key in ("c", "C", "m", "M"):
            self._title_choose("codex")
        elif key in ("l", "r", "R"):
            self._title_choose("load")
        elif key == "L":
            self._title_choose("language")
        elif key in ("t", "T"):
            self._title_choose("scores")
        elif key in ("w", "W"):
            self._title_choose("watch")
        elif key in ("q", "Q", ESC):
            self._title_choose("quit")

    def _title_choose(self, item: str) -> None:
        self.notice = None
        self.notice_style = "warn"
        if item == "new":
            self.store = self.main_store
            self.start(Game(self.seed_fn(), self.options))
        elif item == "codex":
            self.open_codex()
        elif item == "language":
            self.toggle_language()
        elif item == "settings":
            self.open_settings()
        elif item == "logs":
            self.open_logs_folder()
        elif item == "ai":
            self.open_ai_menu()
        elif item == "watch":
            self.open_watch_list()
        elif item == "scores":
            top = self.scores.load() if self.scores is not None else []
            self._show_end([self.score_page(top)])
            self.end_killed = False
        elif item == "load":
            self.store = self.main_store
            self.saves = self.store.list()
            if not self.saves:
                self.notice = ui("title.no_saves")
                return
            self.mode = "load"
            self.menu = 0
        else:
            self.want_exit = True

    def _load_key(self, key: str) -> None:
        n = len(self.saves)
        if key == ESC:
            self.mode = "title"
            self.menu = self.TITLE_ITEMS.index("load")
            self.store = self.main_store
        elif key == "j":
            self.menu = (self.menu + 1) % n
        elif key == "k":
            self.menu = (self.menu - 1) % n
        elif key in ENTER or key == " ":
            self.load(self.saves[self.menu])

    def load(self, name: str) -> bool:
        try:
            text = self.store.read(name)
            if frozen():
                # Packaged build: test-only debug starts (core.debug_start, not packaged) are off limits to players,
                # so such recordings are not loaded
                from core import Recording
                rec = Recording.from_json(text)
                if rec.debug_depth or rec.debug_kit:
                    raise ValueError("test-only save")
            game = load_game(text)
        except Exception as e:                       # damaged file or version mismatch
            self.mode = "title"
            self.notice = ui("title.load_failed", name=name, err=type(e).__name__)
            return False
        notes = self.store.read_notes(name)
        stats = StatTracker.from_json(notes)
        self._glog_resume = ""                       # game log: loading continues the original one
        try:
            import json as _json
            d = _json.loads(notes) if notes else None
            if isinstance(d, dict) and isinstance(d.get("gamelog"), str):
                self._glog_resume = d["gamelog"]
        except ValueError:
            pass
        if stats is None:                            # older saves without the worked-out state: replay the recording (same result as during play)
            try:
                stats = rebuild_stats(self.store.read(name))
            except Exception:
                stats = None
        self.store.remove(name)                      # the original deletes the save file after loading
        try:
            self.store.remove_notes(name)            # the notes side file goes with it
        except OSError:
            pass
        self.start(game)
        if notes is not None:
            self.notes = Notes.from_json(notes)
            from .usage import UseTracker
            try:
                self.usage = UseTracker.from_dict(_json.loads(notes))
            except ValueError:
                self.usage = UseTracker()           # older saves without these: start empty (only the "last used" hints are lost)
        if stats is not None:
            self.stats = stats
        self._lights_restore(notes)                  # light orb records (older saves without them: no orbs, loads as usual)
        self._rust_restore(notes, text)          # how often the armor rusted (older saves without it: replay the recording)
        self._floor_restore(notes, text)         # where dropped / thrown things landed (older saves without it: replay the recording)
        self._traps_restore(notes, text)         # which kind each trap is (older saves without it: replay the recording)
        self._cmds_restore(notes, text)          # this / the previous command (older saves without it: replay the recording)
        # A save stopped at "an item question with no suitable item" (a stuck save from an older version): after
        # loading, the original * is sent for the player as usual and the question ends as in the original; a save
        # stopped at an automatic naming prompt gets Esc for the player as usual
        self._auto_answer()
        return True

    def start(self, game: Game) -> None:
        self._reset_play()
        self.game = game
        self.mode = "play"
        self.store = self.main_store
        self.view = game.view()
        self.lights.on_view(self.view)          # this level's light orbs start empty (loading restores them separately)
        self.rust.update(None, self.view, None)
        self.floor.update(None, self.view, None)
        self.traps.update(None, self.view, None)
        self._shown_turn = game.turn            # the turn count on the status line: changing game / loading does not count as "changed"
        self.stats = StatTracker.start(self.view)
        self.msgs = records.view_messages(self.view)
        self.batch = tuple(m for m in self.msgs if not is_prompt(m) and text(m).strip())
        self.batch_fresh = bool(self.batch)
        self.msglog.extend(self.batch)
        if self.watch is not None:
            return                                  # watching: no game log, no codex unlocks
        self._codex_observe(None, None, set(self.stats.tags))     # things carried at the start unlock on the first step
        self._glog_start(game)

    # ---------------------------------------------------------------- game logs (frontend/gamelog.py)
    def _glog_meta(self, game) -> dict:
        name = (getattr(self.view, "settings", None) or {}).get("name") or game.options.name
        return {"name": name, "keys": getattr(self.bindings, "preset", ""), "language": current_language()}

    def _glog_start(self, game) -> None:
        """After start() installed a game: a new game starts a new log; loading continues the original one; a replay of
        the same game (a failed save, going back to before the S before giving up) continues the current log (sync
        writes an undo line). Debug-start games are not logged."""
        keep, self._glog_keep = self._glog_keep, False
        resume, self._glog_resume = self._glog_resume, None
        if self.gamelogs is None:
            return
        rec = game.recording
        if self.glog is not None and (not keep or rec.debug_depth or rec.debug_kit):
            try:
                self.glog.abandon()                 # a different game: the unfinished log is not continued
            except OSError:
                pass
            self.glog = None
        if rec.debug_depth or rec.debug_kit:
            return
        try:
            if self.glog is None:
                if resume is not None:
                    self.glog = self.gamelogs.resume(resume or None, game, self._glog_meta(game))
                elif rec.chunks:
                    return
                else:
                    self.glog = self.gamelogs.new(game, self._glog_meta(game))
            self.glog.sync(game, level=self.view.status.level)
        except OSError:
            self.glog = None                        # cannot be written (disk full, no permission, ...): this game is not logged, the game goes on

    def _glog_step(self, res) -> None:
        if self.glog is None:
            return
        try:
            self.glog.sync(self.game, res, auto=self._glog_auto > 0, level=self.view.status.level,
                           status=self.view.status)
        except OSError:
            self.glog = None

    def press_auto(self, key: str) -> None:
        """Keys sent automatically by the frontend for the player (* with no suitable item, arrows chosen automatically
        when firing, ...): press as usual, marked "automatic" in the game log."""
        self._glog_auto += 1
        try:
            self.press(key)
        finally:
            self._glog_auto -= 1

    def _glog_suspend(self, kind: str, rec_json: str):
        """Save and quit / autosave on window close: align the log with the saved recording and rename the file to
        saved. Returns (GameLog or None, file name or None); the file name is stored in the save's side file."""
        log, self.glog = self.glog, None
        if log is None:
            return None, None
        try:
            from core import Recording
            return log, log.suspend(self.game, kind, Recording.from_json(rec_json).chunks)
        except (OSError, ValueError):
            return None, None

    def _glog_finish(self, r: dict) -> str | None:
        """Write the result. Returns the full path of the finished log (for "Keep this game forever" on the result
        screen); None when there is no log / it cannot be written."""
        log, self.glog = self.glog, None
        if log is None:
            return None
        try:
            log.finish(self.game, r, level=self.view.status.level if self.view is not None else None)
        except OSError:
            return None
        return log.path

    def keep_log(self) -> bool:
        """"Keep this game forever" on the result screen: copy this game's log into game-logs\\kept (a suffix is added
        to an existing name, nothing is overwritten). Copied only once; afterwards the button reads "Kept"."""
        if not self.end_log or self.end_kept or self.gamelogs is None:
            return False
        try:
            self.end_kept = self.gamelogs.keep_copy(self.end_log)
            self.end_keep_err = None
            return True
        except OSError as e:
            self.end_keep_err = e.strerror or type(e).__name__
            return False

    def open_logs_folder(self) -> None:
        """"Open the game logs folder": open game-logs in Explorer (creating it first if needed)."""
        import os as _os
        from .paths import gamelogs_dir
        d = self.gamelogs.dir if self.gamelogs is not None else gamelogs_dir()
        ok = True
        try:
            _os.makedirs(d, exist_ok=True)
            if self.folder_opener is not None:
                self.folder_opener(d)
        except OSError:
            ok = False
        self.opened_folder = d
        key = "logs.opened" if ok else "logs.failed"
        if self.mode == "play":
            self.note_flash = (key, {"path": d})
        else:
            self.notice = ui(key, path=d)
            self.notice_style = "info" if ok else "warn"    # the path shown after opening it successfully is light cyan, not like an error

    def music_state(self) -> tuple:
        """Background music (frontend/music.py): (should it play, volume %, level). It plays only during a game with the
        switch on; while the settings screen is open the values being edited are used (preview)."""
        prefs = self.prefs
        top = self.ui[-1] if self.ui else None
        if getattr(top, "kind", "") == "settings":
            prefs = top.gen
        playing = self.mode == "play" and self.game is not None
        # Opening the settings from the title screen also previews the values being edited
        want = bool(prefs.get("music", True)) and (playing or getattr(top, "kind", "") == "settings")
        level = self.view.status.level if (want and playing and self.view is not None) else None
        return want, int(prefs.get("music_volume", 20)), level

    @property
    def auto_more(self) -> bool:
        if self.watch is not None:
            return False                            # watching: every --More-- is shown screen by screen as in the original, turned at the playback pace
        return bool(self.prefs.get("auto_more", True))

    # ---------------------------------------------------------------- in the game
    @property
    def more_active(self) -> bool:
        return (self.result is not None and self.modal is None
                and self.more_idx < len(self.result.more_points))

    def key_allowed(self, key: str) -> bool:
        """Only original keys may reach core and the recording. The original runs on a single-byte terminal, so non-ASCII
        characters on the keyboard (é, ß, AltGr characters, ...) are never sent; the only exception is text for core's
        naming input (get_str, waiting.kind == 'line') when GameOptions.unicode_input is true (quirk Q-76)."""
        if len(key) != 1 or ord(key) < 128:
            return True
        g = self.game
        return (g is not None and not g.over and self.modal is None and not self.more_active
                and g.waiting.kind == "line" and bool(getattr(g.options, "unicode_input", False)))

    def _play_key(self, key: str) -> None:
        if not self.key_allowed(key):
            return
        if self.modal is not None:
            self._modal_key(key)
            return
        if self.more_active:
            self._more_key(key)
            return
        g = self.game
        if self.end_wait:
            self.end_wait = False
            self._finish()
            return
        if g.over:
            self._finish()
            return
        if g.waiting.kind == "command":
            self.backup = g.clone()          # stopped at a command key read: deep copy, about 2 ms
            self.stats_backup = self.stats.copy()
            self.rust_backup = self.rust.copy()
            self.floor_backup = self.floor.copy()
            self.traps_backup = self.traps.copy()
            self.usage_backup = self.usage.copy()
            self.chunks = []
        self._usage_begin(self.game, self.view, self.chunks, key)   # "last used", confirming kinds by unique messages
        self._send(key)

    def _send(self, keys: str) -> None:
        self.prev_row0 = self.view.screen[0].rstrip() if self.view else ""
        # All original keys sent for this command since the command key was read (the animation uses them to tell
        # walking, attacking, throwing and zapping apart)
        if self.game.waiting.kind == "command":
            self._cmd_keys = keys
        else:
            self._cmd_keys = getattr(self, "_cmd_keys", "") + keys
        self.cmds.sent(self.game.waiting.kind, keys)
        res = self.game.send(keys)
        self.chunks.append(keys)
        self._apply(res, 0)

    def _apply(self, res, start: int) -> None:
        self.result = res
        self.msgs = records.step_messages(res)
        events = tuple(m for m in self.msgs if not is_prompt(m) and text(m).strip())
        self.msglog.extend(events)              # message log (F3): only what really happened, no prompts
        self._log_added = len(events)
        if events:
            self.batch, self.batch_fresh = events, True
        else:
            self.batch_fresh = False
        old_view = self.view
        self.view = self.game.view()
        self._light_step(old_view, res)         # a new level clears light orbs; a wand of light lighting the room records its orb
        if self.rust.update(old_view, self.view, res):
            self.rust_flash = {"until": None}   # the armor rusted once more: the equipment-bar cell lights up
        self.floor.update(old_view, self.view, res, getattr(self, "_cmd_keys", ""))
        self.inv_scroll = 0
        turn = self.game.turn
        if turn != getattr(self, "_shown_turn", turn):
            self.turn_flash = {"until": None}   # the turn count on the status line lights up softly (time passing shows even when a search finds nothing)
        self._shown_turn = turn
        if self.watch is None:
            self.recenter()                     # any action of the hero brings the camera back to the hero (not automatically while watching)
        self._glog_step(res)                    # game log: this step's keys and messages
        tags0 = set(self.stats.tags)
        self.stats.update(old_view, self.view, self.msgs)   # strength breakdown and status tags
        # Which kind each trap is: needs the status tags before and after this step (names searched / identified while
        # hallucinating are random and not recorded)
        self.traps.update(old_view, self.view, res, getattr(self, "_cmd_keys", ""), tags0 | set(self.stats.tags))
        self._track_foot(old_view, res)
        self.more_idx = start
        self._animate(old_view, res)            # this step's animation (including dissolving defeated monsters)
        if self.auto_more:
            # Confirm every --More-- automatically. core does not stop at a --More-- anyway (the spaces can be left
            # out), so no keys are sent and the recording is exactly the same as pressing space each time
            self.more_idx = len(res.more_points)
        self._pickup_note(res)
        self._track_options()
        if self.watch is None:
            # This game's use records and codex unlocks (only what the player can see; nothing recorded or unlocked while watching)
            self.usage.after_step(self.game, self.view, self.msgs, _step_ids(res))
            self._codex_observe(old_view, res, tags0 | set(self.stats.tags))
        if not self.more_active and self.game.over:
            self._game_over()
        else:
            self._after_step()

    def _usage_begin(self, game, view, chunks, key: str) -> None:
        """The player chose something at an item question: hand it to usage (recorded only for unidentified things at
        "quaff / read / zap / put on")."""
        if self.watch is not None or game is None or view is None or game.waiting.kind != "item" or not key:
            return
        line = next((l for l in view.inventory if l.letter == key[:1]), None)
        self.usage.begin(game, view, chunks, line, game.turn)

    def _codex_observe(self, old_view, res, tags=()) -> None:
        from .codex import observe
        g = self.game
        try:
            observe(self.codex, old_view, self.view, res, halu="halu" in tags,
                    traps=getattr(self.traps, "cells", None), dark=bool(getattr(self.lights, "dark", None)),
                    lit=self.lit_rect() is not None,
                    result=g.result if g is not None and g.over and isinstance(g.result, dict) else None)
        except Exception:                       # the codex is only a frontend record: a problem there never affects the game
            pass

    def _light_step(self, old_view, res) -> None:
        """Light records of the frontend only (frontend/lights.py). On a new level: clear the orbs and put the camera
        straight in place; when this step's messages say a wand of light lit the room (zap.light.room): record which
        room the orb stays in and where (kept in the save's side file)."""
        from .lights import light_room_zapped
        from .scene32 import lit_room
        old_level = self.lights.level
        self.lights.on_view(self.view)
        if old_view is None or old_level != self.lights.level:
            self.cam.snap()
        self.lights.note_room(self.view, self.hero_pos(), self.lit_rect())
        if light_room_zapped(res):
            rect = lit_room(self.view, self.hero_pos())
            if rect is not None:
                self.lights.add_orb(rect, was_lit=old_view is not None and lit_room(old_view) == rect)

    def anim_mode(self) -> str:
        """The "Animation speed" setting: 'normal' / 'fast' / 'off' (older settings True / False are understood too)."""
        from .anim import anim_mode
        return anim_mode(self.prefs.get("anim", "normal"))

    def anim_scale(self) -> float:
        """Animation duration factor: normal 1, fast 0.5; divided again by the playback speed when watching."""
        from .anim import SCALES
        s = SCALES.get(self.anim_mode(), 1.0)
        w = getattr(self, "watch", None)
        if w is not None:
            try:
                s /= max(0.01, float(w.speed))
            except (TypeError, ValueError, AttributeError):
                pass
        return s

    def _animate(self, old_view, res) -> None:
        """Schedule this step's animation from visible changes only (the views before and after, this step's messages,
        the keys sent) (frontend/animevents.py works out the events -> anim.build() lays out the timeline ->
        Animator.play()). Frontend only: sends no keys, does not change the recording. With animations off nothing is
        scheduled.
        - Manually confirmed --More-- still showing: only defeated monster tiles stay in place (hold) and dissolve once
          everything is confirmed; nothing else plays (the map already shows the state after the step).
        - During "search until ...": nothing plays (many turns pass at once; only the dissolving of defeated monsters
          stays).
        - While holding to walk: the whole timeline is squeezed into one step's interval (input never slows down)."""
        from .animevents import derive
        # The hero was killed (the game ended by "killed": the player is about to see the tombstone): the hero's fall comes last
        died = bool(self.game is not None and self.game.over
                    and (self.game.result or {}).get("reason") == "killed")
        events = derive(old_view, self.view, getattr(res, "message_records", ()), getattr(self, "_cmd_keys", ""),
                        getattr(res, "turns", 1), self.hero_face, died=died) \
            if (old_view is not None and self.view is not None) else []
        marks = [e for e in events if e.kind == "mark"]
        events = [e for e in events if e.kind != "mark"]
        self.units.update(old_view, self.view, events)
        for e in events:                        # which way the hero faces (only from the directions walked / attacked / thrown this step)
            d = 0
            if e.kind in ("hero_move", "pan"):
                d = e["dst"][1] - e["src"][1]
            elif e.kind == "attack" and e["by"] == "hero" and e["target"] is not None and e["at"] is not None:
                d = e["target"][1] - e["at"][1]
            elif e.kind == "missile" and e["path"]:
                d = e["path"][-1][1] - e["src"][1]
            if d:
                self.hero_face = 1 if d > 0 else -1
        self._marks(marks)
        if old_view is None or self.view is None or self.anim_mode() == "off":
            return
        from .anim import build
        scale = self.anim_scale()
        rate = 1.0 / scale if scale > 0 else 1.0
        hold = (not self.auto_more) and bool(res.more_points)
        if hold or self.resting is not None:
            deaths = [(e["cell"], e["letter"], 0.0) for e in events if e.kind == "death"]
            self.anim.play([], deaths, hold=hold, rate=rate)
            return
        cap = fit = t0 = None
        hp = getattr(self.hold, "pending", None)
        walking = self.hold.active() and hp is not None and bool(hp.get("walking"))
        in_view = False
        if walking:
            # Holding to walk: this step's slide fills exactly one step's interval, timed from when this step "should"
            # happen by the schedule (the due of HoldRunner.poll), and the next step continues it: independent of which
            # frame happens to wake up, no pauses between steps
            fit = self.hold.period()
            t0 = hp.get("due")
            # A monster in view: as if the player kept pressing the same key, this step's animation is not compressed
            # and plays at normal speed before the next step (ControlsMixin._tick checks wait_anim); without monsters it
            # is squeezed into one step's interval as before
            from .animevents import monsters_of
            in_view = bool(monsters_of(old_view) or monsters_of(self.view))
            if not in_view:
                cap = 0.95 * fit
        from . import animdata as AD
        from . import lights as LT
        weapon = self.hero_weapon_kind()
        clips, deaths = build(events, scale=scale, cap_s=cap, hero_steps=getattr(self, "_hero_steps", 0),
                              fit_s=fit, hero_unit=AD.hero_unit(self.hero_look(), weapon), hero_weapon=weapon)
        sp = next((c for c in clips if c.kind == "spread"), None)
        if sp is not None and not sp.data["was_lit"]:
            # A wand of light lit the dark room the hero is in: the camera follows the light as it spreads, moving slowly
            # from the hero centred to the whole room centred (starting and arriving a little after the ring; timing in
            # frontend/lights.py). f = how fast this timeline actually runs (fast / watching speed / compressed)
            f = sp.dur / max(1e-6, sp.data["plan"]["spread_ms"] / 1000.0)
            self.cam.plan = {"delay": sp.start + LT.LIGHT_CAM_DELAY_MS / 1000.0 * f,
                             "dur": sp.dur + LT.LIGHT_CAM_EXTRA_MS / 1000.0 * f, "ease": LT.LIGHT_CAM_EASE}
        else:
            self.cam.plan = {"dur": LT.CAM_ROOM_MS / 1000.0 * scale, "ease": LT.CAM_ROOM_EASE}
        if any(e.kind == "hero_move" for e in events):
            self._hero_steps = getattr(self, "_hero_steps", 0) + 1
        if walking and in_view:
            end = max([c.end for c in clips] + [d[2] for d in deaths] + [0.0])
            hp["wait_anim"] = end > fit * 1.001      # plain walking (exactly one step's interval) need not wait: step after step as before
        self.anim.play(clips, deaths, rate=rate, t0=t0)
        self.camera()                           # the target changed (entering / leaving a lit room, a room lit up): transition from now

    def _marks(self, marks) -> None:
        """Small marks popping up above heads (frontend/anim.py Animator.marks; only from visible changes, worked out by
        animevents.derive): the small question mark of searching (not with animations off); the yellow exclamation mark
        for finding a secret door / hidden passage / trap, and the red exclamation mark above a monster walking into view
        while the hero stands still (these two are warnings and show even with animations off)."""
        if not marks:
            return
        scale = self.anim_scale()
        rate = 1.0 / scale if scale > 0 else 1.0
        off = self.anim_mode() == "off"
        found = any(e["what"] == "found" for e in marks)
        for e in marks:
            what = e["what"]
            if what == "search":
                if not off and not found:       # this search found something: only the exclamation mark, no extra question mark
                    self.anim.add_mark("q", e["cell"], True, rate)
            elif what == "found":
                self.anim.add_mark("found", e["cell"], True, rate)
            elif what == "alert":
                self.anim.add_mark("alert", e["cell"], False, rate)

    def _game_over(self) -> None:
        """The game just ended: when the character died, the last messages stay until any key / click, then the
        tombstone; otherwise it ends right away."""
        if self.watch is not None:
            self._watch_over()                      # watching: hold end_ms, then the end screen (no score recorded)
            return
        r = self.game.result or {}
        if r.get("reason") == "killed":
            self.end_wait = True
            self.hold.cancel()
            self.resting = None
            return
        self._finish()

    def _more_key(self, key: str) -> None:
        k = self.more_idx + 1                # the k-th --More-- (counting from 1)
        if key == " ":
            self.more_idx += 1
        elif key == ESC:
            esc_ok = self.result.more_esc[self.more_idx] if self.result.more_esc else False
            if esc_ok and self.backup is not None:
                self._resend(self.chunks[-1] + " " * (k - 1) + ESC, k)
            elif self._multi_turn() and self.backup is not None:
                self._resend(actions.interrupt_keys(self.chunks[-1], k), k)
            else:
                self.more_idx += 1
        elif key == CTRL_C and self.backup is not None:
            g2, res = self._replay(actions.interrupt_keys(self.chunks[-1], k))
            p = res.more_points[k - 1] if len(res.more_points) >= k else 0
            prompt = None
            for m, r in zip(res.messages[p:], res.message_records[p:]):
                if "really quit?" in m:
                    prompt = Msg(m, r)
                    break
            self.modal = ("quit", k, prompt or Msg("really quit?", Rec("quit.really", {})))
            return
        else:
            return
        if not self.more_active and self.game.over:
            self._game_over()
        elif not self.more_active:
            self._after_step()

    def _multi_turn(self) -> bool:
        first = "".join(self.chunks)[:1]
        return first.isdigit() or first in ("f", "F", "a")

    def _replay(self, last_keys: str):
        g2 = self.backup.clone()
        for c in self.chunks[:-1]:
            g2.send(c)
        res = g2.send(last_keys)
        return g2, res

    def _resend(self, last_keys: str, k: int) -> None:
        self.anim.clear()                       # resent: the animation of the earlier attempt is void (rescheduled from the new result)
        self._cmd_keys = "".join(self.chunks[:-1]) + last_keys
        for _ in range(min(self._log_added, len(self.msglog))):
            self.msglog.pop()                   # this chunk was resent: the messages recorded last time are void
        # The worked-out state also goes back to before the command and is settled again step by step from the resent
        # result (the same as during play)
        g2 = self.backup.clone()
        st = self.stats_backup.copy() if self.stats_backup is not None else self.stats
        rt = self.rust_backup.copy() if self.rust_backup is not None else self.rust
        ft = self.floor_backup.copy() if self.floor_backup is not None else self.floor
        tt = self.traps_backup.copy() if self.traps_backup is not None else self.traps
        sent = ""
        if self.usage_backup is not None:
            self.usage = self.usage_backup.copy()
        for i, c in enumerate(self.chunks[:-1]):
            v0 = g2.view()
            self._usage_begin(g2, v0, self.chunks[:i], c)
            r = g2.send(c)
            sent += c
            tags0 = set(st.tags)
            st.update(v0, g2.view(), records.step_messages(r))
            if self.watch is None:
                self.usage.after_step(g2, g2.view(), records.step_messages(r), _step_ids(r))
            tt.update(v0, g2.view(), r, sent, tags0 | set(st.tags))
            rt.update(v0, g2.view(), r)
            ft.update(v0, g2.view(), r, sent)
        self.rust = rt
        self.floor = ft
        self.traps = tt
        self.view = g2.view()
        self._usage_begin(g2, self.view, self.chunks[:-1], last_keys)
        res = g2.send(last_keys)
        self.game = g2
        self.stats = st
        self.chunks[-1] = last_keys
        self._apply(res, k)                  # the k-th --More-- was already handled by this key

    def _modal_key(self, key: str) -> None:
        kind = self.modal[0]
        if kind == "quit":
            _, k, _m = self.modal
            self.modal = None
            self._resend(self.chunks[-1] + " " * (k - 1) + CTRL_C + key, k)
        elif kind == "overwrite":
            _, name, rec, _m = self.modal
            if key in ("y", "Y"):
                self.modal = None
                self._write_save(name, rec)
            elif key in ("n", "N", ESC):
                # The original: n -> back to "save file (...)?" asking again; ESC -> drop the save, keep playing
                self.modal = None
                self._back_from_save(rec, ask_again=(key != ESC))
            else:
                self.modal = ("overwrite", name, rec, ANSWER_YN)

    def _finish(self) -> None:
        r = self.game.result
        reason = r["reason"]
        if reason != "saved":
            end_log = self._glog_finish(r)          # game log: write the result
        if reason == "saved":
            name = r["file"]
            rec = r["recording"]
            if self.store.exists(name):
                self.modal = ("overwrite", name, rec, EXISTS)
                return
            try:
                self._write_save(name, rec)
            except OSError as e:
                # The file name has characters the system does not allow (Windows < > : " | ? * etc.), a path that does
                # not exist, ...: the original save.c does msg(strerror(errno)) when fopen fails and asks "file name:"
                # again. So: go back to before the S, say it could not be written, and send S again
                self._back_from_save(rec, ask_again=True)
                self.note_flash = ("save.failed", {"name": name, "err": e.strerror or type(e).__name__})
            return
        pages: list[tuple[Msg, ...]] = []
        self.end_killed = reason == "killed"
        if reason == "won":
            pages.append(records.text_lines(r.get("banner", ()), r.get("banner_records")))
        screen = list(r.get("screen", ()))
        if screen:
            pages.append(records.text_lines(screen, r.get("screen_records")))
        if reason == "anomaly":
            pages.append((Msg(ui("end.anomaly")),))
        hl = None
        if reason in ("killed", "quit", "won") and self.scores is not None:
            # The original's death() / quit() / total_winner() all end with score(): record it in the score list and show it
            from .scores import entry_from_result
            try:
                top, pos = self.scores.insert(entry_from_result(r))
            except OSError:
                top, pos = self.scores.load(), None
            pages.append(self.score_page(top))
            if pos is not None:
                hl = (len(pages) - 1, 2 + pos)
        self._show_end(pages)
        self.end_hl = hl
        self.end_log = end_log                      # "Keep this game forever" on the result screen
        self.end_kept = self.end_keep_err = None

    def on_close(self) -> str | None:
        """Closing the window (app.py got QUIT): as the original save.c auto_save(), a game in progress is saved under
        the current save file name without asking anything (a file of the same name is overwritten), then the game
        exits. Returns the path written; None when there is no game to save.
        While "File exists. overwrite?" is asked (core already ended the game at 'S'), that save is written to the name."""
        if self.mode != "play" or self.game is None or self.watch is not None:
            return None                             # watching is not a game being played: nothing to save
        if self.modal is not None and self.modal[0] == "overwrite":
            _, name, rec, _m = self.modal
            return self._store_write(name, rec, self._glog_suspend("closed", rec)[1])
        data = self.game.auto_save()
        if data is None:
            return None
        name, rec = data
        return self._store_write(name, rec, self._glog_suspend("closed", rec)[1])

    def _store_write(self, name: str, rec: str, gamelog: str | None = None) -> str:
        """Write the save, and the notes, display names and the worked-out strength breakdown / status tags into the side
        file next to it (when there is none of these, an old side file of the same name is deleted)."""
        path = self.store.write(name, rec)
        keep = bool(self.notes) or not self.stats.trivial() or bool(gamelog) \
            or not self.lights.trivial() or not self.rust.trivial() or not self.floor.trivial() \
            or not self.traps.trivial() or bool(self.cmds.last) or not self.usage.trivial()
        extra = {"stats": self.stats.to_dict()}
        extra.update(self.usage.to_extra())                 # kinds confirmed in this game, "last used"
        if not self.lights.trivial():
            extra["lights"] = self.lights.to_dict()         # light orbs left by wands of light (display data only)
        extra["rust"] = self.rust.to_dict()                 # how often the armor rusted (only to choose icons)
        extra["floor"] = self.floor.to_dict()               # where dropped / thrown things landed (only to choose icons)
        extra["traps"] = self.traps.to_dict()               # which kind each trap is (only to choose icons)
        extra["cmd"] = self.cmds.to_dict()                  # this / the previous command (who asked for a name box)
        if gamelog:
            extra["gamelog"] = gamelog                      # file name of the game log: continued after loading
        self.store.write_notes(name, self.notes.to_json(extra) if keep else None)
        return path

    def _cmds_restore(self, notes, rec_json) -> None:
        """Loading: read "this / the previous command" back from the side file; without it (older saves) replay the same
        recording; if that fails start empty (a name box then always counts as automatic)."""
        from .lastcmd import CmdMirror, rebuild
        import json as _json
        try:
            d = _json.loads(notes) if notes else None
        except ValueError:
            d = None
        if isinstance(d, dict) and isinstance(d.get("cmd"), dict):
            self.cmds = CmdMirror.from_dict(d["cmd"])
            return
        try:
            self.cmds = rebuild(rec_json)
        except Exception:
            self.cmds = CmdMirror()

    def _traps_restore(self, notes, rec_json) -> None:
        """Loading: read "which kind each trap is" back from the side file; without it (older saves, side file lost)
        replay the same recording; if that fails start empty (all traps use the generic image)."""
        from .traps import TrapTracker, rebuild
        import json as _json
        try:
            d = _json.loads(notes) if notes else None
        except ValueError:
            d = None
        if isinstance(d, dict) and isinstance(d.get("traps"), dict):
            self.traps = TrapTracker.from_dict(d["traps"])
        else:
            try:
                self.traps = rebuild(rec_json)
            except Exception:
                self.traps = TrapTracker()
        level = getattr(getattr(self.view, "status", None), "level", None)
        if self.traps.level != level:
            self.traps = TrapTracker()
            self.traps.update(None, self.view, None)

    def _floor_restore(self, notes, rec_json) -> None:
        """Loading: read "where dropped / thrown things landed" back from the side file; without it (older saves, side
        file lost) replay the same recording; if that fails start empty (floor items use generic icons)."""
        from .floor import FloorTracker, rebuild
        import json as _json
        try:
            d = _json.loads(notes) if notes else None
        except ValueError:
            d = None
        if isinstance(d, dict) and isinstance(d.get("floor"), dict):
            self.floor = FloorTracker.from_dict(d["floor"])
        else:
            try:
                self.floor = rebuild(rec_json)
            except Exception:
                self.floor = FloorTracker()
        level = getattr(getattr(self.view, "status", None), "level", None)
        if self.floor.level != level:
            self.floor = FloorTracker()
            self.floor.update(None, self.view, None)

    def _rust_restore(self, notes, rec_json) -> None:
        """Loading: read how often the armor rusted back from the side file; without it (older saves, side file lost)
        replay the same recording."""
        from .rust import RustTracker, rebuild
        import json as _json
        try:
            d = _json.loads(notes) if notes else None
        except ValueError:
            d = None
        if isinstance(d, dict) and isinstance(d.get("rust"), dict):
            self.rust = RustTracker.from_dict(d["rust"])
        elif rec_json:
            try:
                self.rust = rebuild(rec_json)
            except Exception:
                self.rust = RustTracker()
        self.rust.update(None, self.view, None)

    def _lights_restore(self, notes) -> None:
        """Loading: read this level's light orbs back from the side file (no orbs when the level does not match, the
        entry is missing or malformed)."""
        from .lights import LightState
        import json as _json
        try:
            d = _json.loads(notes) if notes else None
        except ValueError:
            d = None
        ls = LightState.from_dict(d.get("lights") if isinstance(d, dict) else None)
        level = getattr(getattr(self.view, "status", None), "level", None)
        if ls.level == level:
            ls.walls = self.lights.walls
            self.lights = ls
        self.lights.on_view(self.view)

    def _back_from_save(self, rec: str, ask_again: bool) -> None:
        """core already ended the game at S and the save has not been written: go back to before the S (replaying the
        save's recording), keeping notes and worked-out state; with ask_again send the original S once more (asking for
        the file name again)."""
        notes, stats, lights, rust = self.notes, self.stats, self.lights, self.rust
        floor, traps, usage = self.floor, self.traps, self.usage
        self._glog_keep = True                      # the same game: the game log continues (an undo line removes the S steps)
        self.start(load_game(rec))
        self.notes, self.stats, self.lights, self.rust = notes, stats, lights, rust
        self.floor, self.traps, self.usage = floor, traps, usage
        self.backup = self.game.clone()
        self.chunks = []
        if ask_again:
            self._send("S")

    def _write_save(self, name: str, rec: str) -> None:
        log, gl = self._glog_suspend("saved", rec)
        try:
            self.saved_path = self._store_write(name, rec, gl)
        except OSError:
            if log is not None:                     # the save failed (_finish goes back to before the S): the log continues
                try:
                    log.reopen()
                    self.glog = log
                except OSError:
                    pass
            raise
        self._show_end([(Msg(ui("end.saved", path=self.saved_path)),)])

    def _show_end(self, pages) -> None:
        self.end_pages = pages or [(Msg(""),)]
        self.end_page = 0
        self.end_hl = None
        self.end_log = self.end_kept = self.end_keep_err = None
        self.mode = "end"

    @staticmethod
    def score_page(top) -> tuple[Msg, ...]:
        """One page of the score list (the display of rip.c score()): title, header, one line per non-zero entry."""
        from frontend.i18n import render
        out = [Msg("Top Ten Scores:", Rec("score.title", {})),
               Msg("   Score Name", Rec("score.header", {}))]
        for i, e in enumerate(top):
            killer = ""
            if e.get("flags") in (0, 3) and e.get("killer_name"):
                art = e.get("killer", "").startswith(("a ", "an "))
                killer = Rec("killer", {"monst": e.get("monst", ""), "art": art,
                                        "name": Rec("w", {"c": e.get("killer_cat") or "killer",
                                                          "s": e["killer_name"]})})
            rec = Rec("score.line", {"rank": i + 1, "score": e["score"], "name": e.get("name", ""),
                                     "flags": e.get("flags", 0), "level": e.get("level", 0),
                                     "reason": Rec("score.reason", {"flags": e.get("flags", 0)}),
                                     "killer": killer or e.get("killer", "")})
            out.append(Msg(render(rec, "en"), rec))
        if not top:
            out.append(Msg("(no scores yet)", Rec("score.empty", {})))
        return tuple(out)

    def _end_key(self, key: str) -> None:
        if self.watch is not None:
            # The watch end screen: space / Enter turn pages (stopping at the last), R watches again, Esc goes back
            if key in ("r", "R"):
                self.watch_restart()
            elif key in (ESC, "q", "Q"):
                self.watch_back()
            elif (key in ENTER or key == " ") and self.end_page < len(self.end_pages) - 1:
                self.end_page += 1
            return
        if key.lower() == self.END_KEEP_KEY and self.end_log:
            self.keep_log()                         # shortcut for "Keep this game forever"
            return
        if key in ENTER or key in (" ", ESC):
            self.end_page += 1
            if self.end_page >= len(self.end_pages):
                self._reset_play()
                self.store = self.main_store
                self.mode = "title"
                self.menu = 0

    def end_text(self, m: Msg) -> str:
        """The display text of a line of the end screen. The year on the tombstone is the current year, as in the
        original (core keeps the 1980 from the picture)."""
        t = text(m)
        if self.end_killed:
            year = "%4d" % time.localtime().tm_year
            t = t.replace("|       1980       |", "|       %s       |" % year)
        return t

    # ================================================================ content for the renderer
    def title_labels(self) -> list[str]:
        return [ui("title." + k) for k in self.TITLE_ITEMS]

    def _options_screen(self) -> bool:
        """Whether the 'o' command's options screen is showing (setting options one by one, or the final "press space
        to continue")."""
        if self.view is None:
            return False
        w = self.view.waiting
        lr = getattr(w, "line_records", ())
        return bool(lr) and getattr(lr[0], "id", None) == "opt"

    def _track_options(self) -> None:
        """When the options screen closes, write the game's current options into the settings file (used for the next
        new game). Not while watching."""
        if self.watch is not None:
            return
        if self._options_screen():
            self._in_options = True
        elif self._in_options:
            self._in_options = False
            st = getattr(self.view, "settings", None)
            if self.settings is not None and st:
                self.settings.update_options(st)

    def panel_footer(self) -> str | None:
        """An extra line at the bottom of a text overlay (a frontend hint, not part of the original): on the options
        screen, the key that switches the language (in the current key preset)."""
        if self.mode == "play" and self._options_screen():
            k = self.key_hint("language")
            if not k:
                return ui("settings.language.nokey", lang=LANGUAGES[current_language()])
            return ui("settings.language", key=k, lang=LANGUAGES[current_language()])
        return None

    def end_highlight(self) -> int | None:
        """The line to highlight on the current end-screen page (this game's line in the score list, standout in the
        original)."""
        if self.end_hl is not None and self.end_hl[0] == self.end_page:
            return self.end_hl[1]
        return None

    def top_line(self) -> tuple[str, int | None]:
        """The text the message bar shows (already through the language layer), and the column of the input cursor
        (None = no cursor)."""
        if self.modal is not None:
            return text(self.modal[-1]), None
        if self.more_active:
            p = self.result.more_points[self.more_idx]
            base = text(self.msgs[p - 1]) if 0 < p <= len(self.msgs) else self.prev_row0
            return base + ui("more"), None
        v = self.view
        row = text(records.screen_row(v, 0))
        w = v.waiting
        if w.kind == "line":
            # Row 0 already holds the prompt and the echoed text (core writes them into the screen buffer as the original
            # get_str does); the cursor is at the end of the line
            if row and row[-1] in ":?" and not w.text:
                row += " "
            return row, len(row)
        return row, None

    def message_rows(self) -> list:
        """The content of the message area (5 lines): [(text, style, cursor column or None)], style cur (messages of this
        action) / old (earlier ones, dimmed) / prompt (questions, input lines) / more (the line with --More-- when
        confirming manually) / summary ("... N in all"). With more than 5 lines the newest 4 are shown, with a line
        "... N in all, click to see" on top."""
        from .layout import MSG_ROWS
        rows = []
        last = None
        if self.modal is not None:
            body, style = self.batch, "cur" if self.batch_fresh else "old"
            last = (text(self.modal[-1]), "prompt", None)
        elif self.more_active:
            p = self.result.more_points[self.more_idx]
            body = tuple(m for m in self.msgs[:p] if not is_prompt(m) and text(m).strip())
            style = "cur"
            if body:
                rows_more = body[-1]
                body = body[:-1]
                last = (text(rows_more) + ui("more"), "more", None)
            else:
                last = (self.prev_row0 + ui("more"), "more", None)
        else:
            body, style = self.batch, "cur" if self.batch_fresh else "old"
            w = self.view.waiting if self.view is not None else None
            if w is not None and w.kind in PROMPT_KINDS and not self.game.over:
                line, cur = self.top_line()
                pr = self.prompt_text()
                if pr is not None:
                    line, cur = pr, None
                if line.strip():
                    last = (line, "prompt", cur)
        rows = [(text(m), style, None) for m in body]
        n = len(rows)
        cap = MSG_ROWS - (1 if last is not None else 0)
        if n > cap:
            rows = [(ui("msg.more_lines", n=n), "summary", None)] + rows[-(cap - 1):]
        if last is not None:
            rows.append(last)
        return rows

    def prompt_text(self):
        """The display text of item questions (those that open the item popup automatically: get_item with item_type not
        empty): the frontend's explanation ("Choose something to zap (click or press its letter, Esc cancels)") replaces
        the original's "...? (* for list)". core's message itself is not changed, only replaced when shown. Other
        questions return None (shown as they are)."""
        v = self.view
        if v is None or v.waiting.kind != "item" or v.waiting.item_type is None:
            return None
        purpose = None
        r0 = v.row0_record
        for part in getattr(r0, "parts", ()) or ():
            r = part.rec
            if r is not None and r.id == "getitem.prompt":
                p = r.args.get("purpose")
                purpose = p.args.get("s") if hasattr(p, "args") else p
        if not purpose:
            return None
        if purpose == "throw" and self.wielding_bow():
            purpose = "fire"
        return ui("pick.prompt", what=ui("purpose." + str(purpose)))

    def overlay(self):
        """The current overlay: None or (kind, content, cursor line). Kinds: 'map' (the marks of detect magic / food: the
        content is the 24 raw lines, the text of row 0 comes from map_title()), 'inventory' (with an icon per line),
        'text' (help, options, discoveries, ...). The content of the last two is a Msg per line."""
        if self.mode != "play" or self.more_active or self.modal is not None:
            return None
        w = self.view.waiting
        if w.kind not in ("more", "option") or not w.lines:
            return None
        lines = list(w.lines)
        if len(lines) == 24 and not lines[23].strip() and w.kind == "more":
            return ("map", tuple(lines), -1)
        msgs = list(records.overlay_lines(w))
        body = [l for l in lines if l.strip() and l != PRESS_SPACE]
        if body and all(INV_LINE.match(l) for l in body):
            return ("inventory", tuple(msgs), -1)
        if w.kind == "option" and w.text and 0 <= w.cursor < len(lines):
            head = lines[w.cursor].rsplit(": ", 1)[0]
            rec = msgs[w.cursor].rec
            if rec is not None and rec.id == "opt":
                rec = Rec("opt", dict(rec.args, kind="str", v=w.text))
            msgs[w.cursor] = Msg(head + ": " + w.text, rec)
        return ("text", tuple(msgs), w.cursor)

    def map_title(self) -> Msg:
        """The text of row 0 of the detection overlay ("You sense the presence of magic ...--More--" etc.)."""
        w = self.view.waiting
        return records.overlay_lines(w)[0]

    def inventory_types(self) -> dict:
        """Pack letter -> type character (for inventory icons)."""
        if self.view is None:
            return {}
        return {l.letter: l.type_char for l in self.view.inventory}

    def inventory_lines(self) -> dict:
        """Pack letter -> InvLine (for inventory icons: tiles by exact kind / look)."""
        if self.view is None:
            return {}
        return {l.letter: l for l in self.view.inventory}
