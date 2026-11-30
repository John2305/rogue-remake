"""Self-test of the packaged build.

Active only when the environment variable ROGUE_SELFTEST (the path of a JSON step file) is set; players starting the
game normally never meet it. It only "presses keys" for the player as the step file says (the same path as real key
presses: Session.press / trigger) and calls the autosave done on closing the window; it enables no debug features
and changes no game rules. When done it writes the result into the JSON file ROGUE_SELFTEST_OUT points to (mode
changes, contents of the save directory, file paths used), then exits.

Steps (a JSON list, each step a list):
  ["press", "char"]          Session.press
  ["trigger", "name"]        Session.trigger (the same as recognised keyboard keys, e.g. "d", "enter", "esc")
  ["call", "method"]         a method of Session without arguments (e.g. quit_now)
  ["until_title"]            press space until back at the title screen (at most 50 times)
  ["note", "name"]           record the current state in the result (mode, files in the save directory, ...)
  ["close"]                  handle like closing the window (autosave), record the save path, then exit
  ["lang", "zh" / "en"]      switch the interface language (the same as the title screen's "language", F2)
  ["names", "name"]          record the item names in the pack / equipment bar and the latest messages (as rendered
                             in the current language)
  ["hover_check", "name"]    hover the mouse over each pack cell and equipment slot in turn, draw a frame, record
                             whether the hover popup's rectangle stays on screen
  ["hover", "inv"/"equip", index]  hover the mouse over the n-th pack cell / equipment slot (for screenshots)
  ["unhover"]                move the mouse away
  ["click", "action", arg]   run the action of a clickable area registered on screen (e.g. ["click", "recenter"])
  ["call_arg", "method", arg]   a method of Session with one argument
  ["shot", "prefix"]         draw a frame and save it as <prefix>_4k.png (3x) and <prefix>_1080p.png (1x) in the
                             ROGUE_SELFTEST_SHOTS directory
  ["wait_mode", "mode", seconds]  wait until the screen enters this mode (e.g. "end" when a watched game reaches its
                             end), at most this many seconds (running the main loop as usual)
  ["art_check"]              asset self-check (frontend/artcheck.py): the 32-pixel strips, icons, environment tiles,
                             monster and hero images can all be read; the result goes into result.json as
                             "art_check" ("ok": true when there is no problem)
  ["hold", "name", seconds]  hold a key this many seconds, then release it (walking / continuous search; the main
                             loop runs as usual meanwhile)
  ["codex_open", "page"]     open the codex at this page (only switch pages when it is already open)
  ["codex_unlock_all", true/false]  the codex's "unlock all" switch
  ["codex", "name"]          record the codex state: whether codex.json exists, how many entries of each kind are
                             unlocked, whether "unlock all" is on
  ["codex_names", "name"]    record the names visible in the list of the codex's "Items" page (in the current language)
  note also records waiting (what core is waiting for) and call_box (whether the small name box is open)
"""

from __future__ import annotations

import json
import os
import sys


def load():
    path = os.environ.get("ROGUE_SELFTEST")
    if not path:
        return None
    with open(path, encoding="utf-8") as f:
        return SelfTest(json.load(f), os.environ.get("ROGUE_SELFTEST_OUT", ""))


class SelfTest:
    def __init__(self, steps, out: str) -> None:
        self.steps = list(steps)
        self.i = 0
        self.out = out
        self.result = {"notes": [], "modes": [], "errors": [], "names": {}, "hover": {}, "shots": []}
        self.renderer = None
        self.canvas = None
        self.shots_dir = os.environ.get("ROGUE_SELFTEST_SHOTS", "")
        self._wait_until = None
        self._hold_until = None

    def attach(self, renderer, canvas) -> None:
        """app.py hands over the frontend's renderer and canvas (for the hover check and screenshots)."""
        self.renderer = renderer
        self.canvas = canvas

    def _draw(self, session):
        if self.renderer is None:
            raise RuntimeError("no renderer")
        self.renderer.draw(self.canvas, session)
        return self.canvas

    def _names(self, session, name: str) -> None:
        from .i18n import current_language, records, text
        v = session.view
        inv = []
        for l in (v.inventory if v is not None else ()):
            inv.append({"letter": l.letter, "type": l.type_char, "in_use": l.in_use,
                        "name": text(records.item_name(l))})
        msgs = [text(m) for m in list(session.msglog)[-12:]]
        self.result["names"][name] = {"lang": current_language(), "inventory": inv, "messages": msgs}

    def _bottom_targets(self, session):
        from .layout import EQUIP_SLOTS
        b = session.bottom()
        v = session.view
        out = []
        for letter, rect in sorted(b.cells.items()):
            out.append(("inv", letter, rect))
        for slot, rect in zip(EQUIP_SLOTS, b.equip):
            if v is not None and any(x.in_use == slot for x in v.inventory):
                out.append(("equip", slot, rect))
        return out

    def _hover_at(self, session, rect) -> None:
        x, y = rect[0] + rect[2] // 2, rect[1] + rect[3] // 2
        session.motion(x, y)

    def _hover_check(self, session, name: str) -> None:
        from .render import H, W
        rows = []
        for kind, key, rect in self._bottom_targets(session):
            self._hover_at(session, rect)
            self._draw(session)
            tips = [tuple(r) for r in (getattr(self.renderer, "last_tip_rects", None) or [])]
            inside = all(r[0] >= 0 and r[1] >= 0 and r[0] + r[2] <= W and r[1] + r[3] <= H for r in tips)
            rows.append({"kind": kind, "key": key, "tips": tips, "inside": inside})
        session.motion(-100, -100)
        self.result["hover"][name] = rows

    def _shot(self, session, prefix: str) -> None:
        import pygame
        from .render import H, W
        c = self._draw(session)
        if not self.shots_dir:
            return
        os.makedirs(self.shots_dir, exist_ok=True)
        for scale, tag in ((3, "4k"), (1, "1080p")):
            img = c if scale == 1 else pygame.transform.scale(c, (W * scale, H * scale))
            fn = "%s_%s.png" % (prefix, tag)
            pygame.image.save(img, os.path.join(self.shots_dir, fn))
            self.result["shots"].append(fn)

    def _note(self, session, name: str) -> None:
        from .paths import saves_dir, user_dir
        files = []
        for base, _dirs, fs in os.walk(user_dir()):
            for f in fs:
                files.append(os.path.relpath(os.path.join(base, f), user_dir()))
        g = session.game
        self.result["notes"].append({
            "name": name, "mode": session.mode, "user_files": sorted(files),
            "waiting": g.waiting.kind if g is not None else None,
            "over": g.over if g is not None else None,
            "level": session.view.status.level if session.view is not None else None,
            "saves_dir": saves_dir(), "call_box": session.call_box() if session.mode == "play" else None,
            "ui_top": getattr(session.ui[-1], "kind", type(session.ui[-1]).__name__) if session.ui else None})

    def _codex(self, session, name: str) -> None:
        cx = session.codex
        self.result.setdefault("codex", {})[name] = {
            "path": cx.path, "exists": bool(cx.path) and os.path.exists(cx.path),
            "unlock_all": cx.unlock_all, "counts": {k: len(v) for k, v in cx.unlocked.items()},
            "unlocked": {k: sorted(v) for k, v in cx.unlocked.items()}, "new": len(cx.new)}

    def step(self, session) -> bool:
        """Do one step; returns True when all steps are done (the caller then exits)."""
        if self.i >= len(self.steps):
            self.finish(session)
            return True
        st = self.steps[self.i]
        self.i += 1
        kind = st[0]
        try:
            if kind == "press":
                session.press(st[1])
            elif kind == "trigger":
                session.trigger(st[1])
            elif kind == "call":
                getattr(session, st[1])()
            elif kind == "until_title":
                n = 0
                while session.mode != "title" and n < 50:
                    session.press(" ")
                    n += 1
            elif kind == "note":
                self._note(session, st[1])
            elif kind == "lang":
                from .i18n import current_language
                if current_language() != st[1]:
                    session.toggle_language()
            elif kind == "names":
                self._names(session, st[1])
            elif kind == "hover_check":
                self._hover_check(session, st[1])
            elif kind == "hover":
                targets = [t for t in self._bottom_targets(session) if t[0] == st[1]]
                if 0 <= st[2] < len(targets):
                    self._hover_at(session, targets[st[2]][2])
            elif kind == "unhover":
                session.motion(-100, -100)
            elif kind == "click":
                session._hit(tuple(st[1:]), "left")
            elif kind == "call_arg":
                getattr(session, st[1])(st[2])
            elif kind == "shot":
                self._shot(session, st[1])
            elif kind == "art_check":
                from . import artcheck
                self.result["art_check"] = artcheck.run(self.renderer)
            elif kind == "wait_mode":
                # Wait until the screen enters a mode (e.g. "end" when a watched game reaches its end), at most st[2]
                # seconds; the main loop runs as usual meanwhile
                import time
                if self._wait_until is None:
                    self._wait_until = time.monotonic() + float(st[2])
                if session.mode != st[1] and time.monotonic() < self._wait_until:
                    self.i -= 1                      # look again on the next pass
                    return False
                if session.mode != st[1]:
                    self.result["errors"].append("%s: timed out in mode %s" % (st, session.mode))
                self._wait_until = None
            elif kind == "hold":
                import time
                now = time.monotonic()
                if self._hold_until is None:
                    session.key_down(st[1], now)
                    self._hold_until = now + float(st[2])
                if now < self._hold_until:
                    session.tick(now)
                    self.i -= 1                      # still held: look again on the next pass
                    return False
                session.key_up(st[1], now)
                self._hold_until = None
            elif kind == "codex_open":
                top = session.ui[-1] if session.ui else None
                if getattr(top, "kind", "") != "codex":
                    session.open_codex(st[1])
                else:
                    top.set_page(st[1])
            elif kind == "codex_unlock_all":
                session.codex.set_unlock_all(bool(st[1]))
            elif kind == "codex":
                self._codex(session, st[1])
            elif kind == "codex_names":
                from . import codex_text
                from .codex_ui import rows
                from .i18n import current_language
                names = [codex_text.full_name(r[1], r[2]) for r in rows(session.codex, "item") if r[0] == "entry"]
                self.result.setdefault("codex_names", {})[st[1]] = {"lang": current_language(), "names": names}
            elif kind == "close":
                self.result["autosave"] = session.on_close()
                self.finish(session)
                return True
        except Exception as e:                       # record it and go on (everything is reported at the end)
            import traceback
            self.result["errors"].append("%s: %s" % (st, "".join(traceback.format_exception(e))[-1500:]))
        if not self.result["modes"] or self.result["modes"][-1] != session.mode:
            self.result["modes"].append(session.mode)
        return False

    def finish(self, session) -> None:
        from . import paths
        from .assets import ASSET_DIR
        repo_like = []
        for name, mod in list(sys.modules.items()):
            f = getattr(mod, "__file__", None)
            if f and (name.startswith("frontend") or name.startswith("core")):
                repo_like.append(f)
        self.result.update({
            "frozen": paths.frozen(), "root": paths.ROOT, "user_dir": paths.user_dir(),
            "saves_dir": paths.saves_dir(), "asset_dir": ASSET_DIR, "executable": sys.executable,
            "module_files_sample": sorted(repo_like)[:5],
            "module_dirs": sorted({os.path.dirname(f) for f in repo_like}),
            "debug_start_loaded": "core.debug_start" in sys.modules})
        try:
            import core.debug_start  # noqa: F401
            self.result["debug_start_importable"] = True
        except ImportError:
            self.result["debug_start_importable"] = False
        if self.out:
            with open(self.out, "w", encoding="utf-8") as f:
                json.dump(self.result, f, ensure_ascii=False, indent=1)
        session.want_exit = True
