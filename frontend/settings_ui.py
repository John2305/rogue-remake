"""The settings screen. Does not depend on pygame; render.py draws it and Session passes keys / clicks to it.

Three pages:
- General: interface language (the same as F2: takes effect at once and is written to the settings file), animation,
  music, minimap, hero look and other frontend preferences.
- Keys: preset (Modern / Original), the run and careful-run modifiers, two direction keys together making a diagonal
  (off by default), rebinding each function (up to 3 triggers per function, keyboard keys or mouse buttons), conflict
  handling (move to the new function / swap the two / cancel), restoring this preset's defaults.
- Game options: the ten options of the original 'o' command. During a game they are changed through core's 'o'
  command as in the original (this page shows the current values and a way into the original options screen); on
  the title screen there is no game, and the starting values for new games in the settings file are changed.
Changes are saved only when confirmed ([Save and back]); Esc / [Cancel] drops them (asking first when something
changed). Everything is stored in userdata/settings.json.
"""

from __future__ import annotations

from .bindings import BY_ID, FUNCTIONS, MAX_TRIGGERS, MODIFIERS, Bindings
from .settings import INVEN, OPTION_FIELDS, WALK_RATES, default_options

TABS = ("general", "keys", "game")
OPT_BOOL = ("terse", "flush", "jump", "seefloor", "passgo", "tombstone")
OPT_STR = ("name", "fruit", "file")
OPT_ORDER = ("terse", "flush", "jump", "seefloor", "passgo", "tombstone", "inven", "name", "fruit",
             "file")
CHORD_STEPS = (30, 40, 50, 60, 70, 80, 90, 100, 110, 120, 130)


class SettingsScreen:
    kind = "settings"

    def __init__(self, session, in_game: bool) -> None:
        self.s = session
        self.in_game = in_game
        self.tab = 0
        self.work = Bindings(session.bindings.to_dict())
        st = session.settings
        self.opts = dict(st.options) if st is not None else default_options()
        self.gen = dict(session.prefs)          # General page: auto-confirm messages, walking speed, ...
        self.row = 0
        self.col = 0
        self.scroll = 0
        self.view_rows = 18                 # updated by the renderer to the real line height
        self.capture_at = None              # (function, slot): waiting for a new key
        self.conflict = None                # dict: fid, slot, trig, other, auto, sel
        self.edit = None                    # [option name, text]: typing a string option
        self.leaving = False                # confirming before leaving with unsaved changes
        self.dirty = False
        self.notice = None                  # a one-line hint: (UI text key, arguments)

    # ------------------------------------------------------------ lines
    def rows(self) -> list:
        t = TABS[self.tab]
        if t == "general":
            return [("lang",), ("auto_more",), ("walk_rate",), ("keyboard_only",), ("codex_open",),
                    ("codex_all",), ("anim",), ("hero_look",), ("minimap",),
                    ("music",), ("music_volume",)]
        if t == "keys":
            out = [("preset",), ("run_mod",), ("careful_mod",), ("chord",), ("chord_ms",),
                   ("reset",)]
            unbound = set(self.work.unbound())
            fs = [f for f in FUNCTIONS if f.id in unbound] + [f for f in FUNCTIONS
                                                               if f.id not in unbound]
            fs = [f for f in fs if self.work.available(f.id)]   # Modern keys lack the original "call"
            return out + [("fn", f.id) for f in fs]
        rows = []
        if self.in_game:
            rows.append(("opt_open",))
        return rows + [("opt", k) for k in OPT_ORDER]

    def capturing(self) -> bool:
        return self.capture_at is not None

    def current(self):
        r = self.rows()
        self.row = max(0, min(self.row, len(r) - 1))
        return r[self.row]

    def _keep_visible(self) -> None:
        if self.row < self.scroll:
            self.scroll = self.row
        elif self.row >= self.scroll + self.view_rows:
            self.scroll = self.row - self.view_rows + 1

    def scroll_by(self, d: int) -> None:
        n = len(self.rows())
        self.scroll = max(0, min(max(0, n - self.view_rows), self.scroll + d))

    # ------------------------------------------------------------ keyboard
    def trigger(self, t: str) -> None:
        self.notice = None
        if self.conflict is not None:
            self._conflict_key(t)
            return
        if self.capture_at is not None:
            self.capture_trigger(t)
            return
        if self.edit is not None:
            self._edit_key(t)
            return
        if self.leaving:
            if t in ("enter", "y", "Y"):
                self.save()
            elif t in ("n", "N"):
                self.close()
            elif t == "esc":
                self.leaving = False
            return
        nav = self.s._nav(t)
        if t == "tab":
            self.set_tab((self.tab + 1) % len(TABS))
        elif t == "shift+tab":
            self.set_tab((self.tab - 1) % len(TABS))
        elif t == "esc":
            if self.dirty:
                self.leaving = True
            else:
                self.close()
        elif nav == "up":
            self.row = max(0, self.row - 1)
            self._keep_visible()
        elif nav == "down":
            self.row = min(len(self.rows()) - 1, self.row + 1)
            self._keep_visible()
        elif nav in ("pgup", "pgdn"):
            d = -self.view_rows if nav == "pgup" else self.view_rows
            self.row = max(0, min(len(self.rows()) - 1, self.row + d))
            self._keep_visible()
        elif nav in ("left", "right"):
            d = -1 if nav == "left" else 1
            r = self.current()
            if r[0] == "fn":
                self.col = max(0, min(MAX_TRIGGERS - 1, self.col + d))
            else:
                self.activate(r, d)
        elif t in ("enter", "space"):
            self.activate(self.current(), 1)
        elif t in ("delete", "backspace"):
            r = self.current()
            if r[0] == "fn":
                self.work.clear(r[1], self.col)
                self.dirty = True
        elif t in ("f2",):
            self.s.toggle_language()

    def set_tab(self, i: int) -> None:
        self.tab = i
        self.row = 0
        self.col = 0
        self.scroll = 0

    def activate(self, r, d: int = 1) -> None:
        k = r[0]
        if k == "lang":
            self.s.toggle_language()
        elif k == "auto_more":
            self.gen["auto_more"] = not self.gen.get("auto_more", True)
            self.dirty = True
        elif k == "keyboard_only":
            self.gen["keyboard_only"] = not self.gen.get("keyboard_only", False)
            self.dirty = True
        elif k == "walk_rate":
            cur = self.gen.get("walk_rate", 12)
            i = WALK_RATES.index(cur) if cur in WALK_RATES else WALK_RATES.index(12)
            self.gen["walk_rate"] = WALK_RATES[max(0, min(len(WALK_RATES) - 1, i + d))]
            self.dirty = True
        elif k == "codex_open":
            if hasattr(self.s, "open_codex"):
                self.s.open_codex()                                  # the codex opens over the settings
        elif k == "codex_all":
            cx = getattr(self.s, "codex", None)                      # "unlock all": takes effect and is saved at once (like switching language)
            if cx is not None:
                cx.set_unlock_all(not cx.unlock_all)
        elif k == "anim":
            # Animation speed normal -> fast -> off (left / right cycle in opposite directions)
            from .anim import anim_mode
            from .settings import ANIM_MODES
            i = ANIM_MODES.index(anim_mode(self.gen.get("anim", "normal")))
            self.gen["anim"] = ANIM_MODES[(i + (1 if d >= 0 else -1)) % len(ANIM_MODES)]
            self.dirty = True
        elif k == "hero_look":
            # The hero's look (only between a1 / c3, which have images; d1, d2 are shown as "not available")
            from .animdata import HERO_LOOKS
            cur = self.gen.get("hero_look", "a1")
            i = HERO_LOOKS.index(cur) if cur in HERO_LOOKS else 0
            self.gen["hero_look"] = HERO_LOOKS[(i + (1 if d >= 0 else -1)) % len(HERO_LOOKS)]
            self.dirty = True
        elif k == "minimap":
            self.gen["minimap"] = not self.gen.get("minimap", True)  # the minimap at the top right
            self.dirty = True
        elif k == "music":
            self.gen["music"] = not self.gen.get("music", True)      # background music on / off
            self.dirty = True
        elif k == "music_volume":
            # Volume 0-100%, left / right in steps of 5; Enter adds 5 and wraps from 100 to 0 (the value being edited
            # is previewed while the settings screen is open)
            cur = self.gen.get("music_volume", 20)
            nv = cur + 5 * d
            if d > 0 and cur >= 100:
                nv = 0
            self.gen["music_volume"] = max(0, min(100, nv))
            self.dirty = True
        elif k == "preset":
            self.work.set_preset("original" if self.work.preset == "modern" else "modern")
            self.dirty = True
        elif k in ("run_mod", "careful_mod"):
            which = "run" if k == "run_mod" else "careful"
            cur = self.work.modifier(which)
            self.work.set_modifier(which, MODIFIERS[(MODIFIERS.index(cur) + d) % len(MODIFIERS)])
            self.dirty = True
        elif k == "chord":
            self.work.data["chord_diagonals"] = not self.work.data["chord_diagonals"]
            self.dirty = True
        elif k == "chord_ms":
            cur = self.work.data["chord_window_ms"]
            i = CHORD_STEPS.index(cur) if cur in CHORD_STEPS else 3
            self.work.data["chord_window_ms"] = CHORD_STEPS[(i + d) % len(CHORD_STEPS)]
            self.dirty = True
        elif k == "reset":
            self.work.reset_preset()
            self.dirty = True
        elif k == "fn":
            self.capture_at = (r[1], self.col)
        elif k == "opt_open":
            self.save(close=True)
            self.s.run_steps(((None, "o"),))
        elif k == "opt":
            if self.in_game:
                self.notice = ("set.opt_in_game", {})
                return
            name = r[1]
            if name in OPT_BOOL:
                self.opts[name] = not self.opts[name]
                self.dirty = True
            elif name == "inven":
                i = INVEN.index(self.opts[name])
                self.opts[name] = INVEN[(i + d) % len(INVEN)]
                self.dirty = True
            else:
                self.edit = [name, self.opts[name]]

    def _edit_key(self, t: str) -> None:
        name, txt = self.edit
        if t == "esc":
            self.edit = None
        elif t == "enter":
            if txt or name != "file":
                self.opts[name] = txt
                self.dirty = True
            self.edit = None
        elif t == "backspace":
            self.edit[1] = txt[:-1]
        elif t == "space":
            self.edit[1] = (txt + " ")[:50]
        elif len(t) == 1 and t.isprintable():
            self.edit[1] = (txt + t)[:50]

    # ------------------------------------------------------------ rebinding
    def capture_trigger(self, t: str) -> None:
        fid, slot = self.capture_at
        if t == "esc":
            self.capture_at = None
            return
        if t in ("delete", "backspace"):
            self.work.clear(fid, slot)
            self.capture_at = None
            self.dirty = True
            return
        if t in self.work.fixed():
            self.notice = ("set.fixed", {"key": self.s.key_name(t)})
            self.capture_at = None
            return
        self.capture_at = None
        hit = self.work.conflict(fid, t)
        if hit is not None and hit[0] != fid:
            other, how = hit
            self.conflict = {"fid": fid, "slot": slot, "trig": t, "other": other,
                             "auto": (how or "").startswith("auto:") or how in ("run", "careful"),
                             "sel": 0}
            return
        self.work.assign(fid, slot, t, mode="keep")
        self.dirty = True

    def conflict_choices(self) -> list:
        c = self.conflict
        if c is None:
            return []
        return ["move", "cancel"] if c["auto"] else ["move", "swap", "cancel"]

    def _conflict_key(self, t: str) -> None:
        ch = self.conflict_choices()
        nav = self.s._nav(t)
        if nav == "left":
            self.conflict["sel"] = (self.conflict["sel"] - 1) % len(ch)
        elif nav == "right":
            self.conflict["sel"] = (self.conflict["sel"] + 1) % len(ch)
        elif t in ("enter", "space"):
            self.resolve(ch[self.conflict["sel"]])
        elif t == "esc":
            self.resolve("cancel")
        elif len(t) == 1 and t.isdigit() and 1 <= int(t) <= len(ch):
            self.resolve(ch[int(t) - 1])

    def resolve(self, choice: str) -> None:
        c = self.conflict
        self.conflict = None
        if c is None or choice == "cancel":
            return
        self.work.assign(c["fid"], c["slot"], c["trig"], mode=("swap" if choice == "swap" else "move"))
        self.dirty = True

    # ------------------------------------------------------------ mouse (areas registered by the renderer)
    def click(self, what, button: str) -> None:
        self.notice = None
        if self.conflict is not None:
            if what[0] == "choice":
                self.resolve(what[1])
            return
        if self.leaving:
            if what[0] == "leave":
                {"save": self.save, "discard": self.close}.get(what[1], self._stay)()
            return
        k = what[0]
        if k == "tab":
            self.set_tab(what[1])
        elif k == "look":
            # The "hero look" line: click a name to choose it (only a1 / c3, which have images, register clickable areas)
            from .animdata import HERO_LOOKS
            self.row = what[1]
            if what[2] in HERO_LOOKS and self.gen.get("hero_look", "a1") != what[2]:
                self.gen["hero_look"] = what[2]
                self.dirty = True
        elif k == "row":
            self.row = what[1]
            r = self.current()
            if r[0] != "fn":
                self.activate(r, -1 if button == "right" else 1)
        elif k == "cell":
            self.row, self.col = what[1], what[2]
            r = self.current()
            if r[0] == "fn":
                if button == "right":
                    self.work.clear(r[1], self.col)
                    self.dirty = True
                else:
                    self.capture_at = (r[1], self.col)
        elif k == "save":
            self.save()
        elif k == "cancel":
            if self.dirty:
                self.leaving = True
            else:
                self.close()
        elif k == "scroll":
            self.scroll_by(what[1])

    def _stay(self) -> None:
        self.leaving = False

    # ------------------------------------------------------------ saving / closing
    def save(self, close: bool = True) -> None:
        s = self.s
        s.apply_bindings(Bindings(self.work.to_dict()))
        s.prefs = dict(self.gen)
        st = s.settings
        if st is not None:
            st.general = dict(self.gen)
            st.keys = self.work.to_dict()
            st.keys_chosen = True
            if not self.in_game:
                st.options = {k: self.opts[k] for k in OPTION_FIELDS}
            try:
                st.save()
            except OSError:
                pass
        self.dirty = False
        self.leaving = False
        if close:
            self.close()

    def close(self) -> None:
        if self.s.ui and self.s.ui[-1] is self:
            self.s.ui.pop()

    # ------------------------------------------------------------ for display
    def fn_label(self, fid: str) -> str:
        from .i18n import ui
        return ui("fn." + fid)

    def unbound(self) -> set:
        return set(self.work.unbound())


_unused = (BY_ID,)
