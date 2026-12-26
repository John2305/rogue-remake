"""The title menu "Watch the AI": the recorded win, a new game, or the deepest of several new games.

New games are played right here, a slice of WORK_SECONDS per tick, while a line on the title screen says how far the
computer is; Esc stops it. The finished game is written as a game log and played back like any other (watch.py).
The computer player is the `ai` package on top of the extension module `rogue_native`; without the module the
recorded win can still be watched.

This module does not depend on pygame.
"""

from __future__ import annotations

from .i18n import ui

TRIES = 20
WORK_SECONDS = 0.04


class AiMixin:
    ai_job = None                           # the games being played now (ai.run.Job)

    def ai_store(self):
        """The logs of the computer's games: a folder of its own, so they never push out the player's logs."""
        from ai.run import games_dir
        from .gamelog import GameLogStore
        return GameLogStore(games_dir())

    def open_ai_menu(self) -> None:
        from .controls import Menu, MenuItem
        self.menu = self.TITLE_ITEMS.index("ai")
        self.ui.append(Menu("ai", ("ai.menu.title", {}), [
            MenuItem(("ai.menu.win", {}), ("ai", "win")),
            MenuItem(("ai.menu.new", {}), ("ai", "new")),
            MenuItem(("ai.menu.best", {"n": TRIES}), ("ai", "best"))]))

    def menu_action(self, a) -> None:
        if a[0] != "ai":
            super().menu_action(a)
        elif a[1] == "win":
            from ai.run import FIRST_WIN_LOG
            self.watch_open(FIRST_WIN_LOG, origin="ai")
        else:
            self.ai_start(TRIES if a[1] == "best" else 1)

    def ai_start(self, tries: int) -> None:
        from ai.run import Job, NotBuilt
        try:
            self.ai_job = Job(tries=tries)
        except NotBuilt:
            self._ai_notice(ui("ai.missing"), "warn")
        except OSError as e:
            self._ai_notice(ui("ai.failed", err=e), "warn")
        else:
            self._ai_progress()

    def ai_stop(self) -> None:
        self.ai_job = None
        self.notice = None

    def _ai_notice(self, text: str, style: str) -> None:
        self.notice, self.notice_style = text, style

    def _ai_progress(self) -> None:
        j = self.ai_job
        self._ai_notice(ui("ai.playing", i=j.number, n=j.tries, lv=j.game.level, t=j.game.turn), "info")

    # ---------------------------------------------------------------- while it plays
    def busy(self) -> bool:
        return self.ai_job is not None or super().busy()

    def tick(self, now: float) -> None:
        if self.ai_job is not None:
            try:
                done = self.ai_job.work(WORK_SECONDS)
            except OSError as e:                        # the log cannot be written (disk full, no permission, ...)
                self.ai_job = None
                self._ai_notice(ui("ai.failed", err=e), "warn")
                return
            if done:
                path = self.ai_job.path
                self.ai_stop()
                self.watch_open(path, origin="ai")
            else:
                self._ai_progress()
        super().tick(now)

    def trigger(self, t: str) -> None:
        if self.ai_job is None:
            super().trigger(t)
        elif t == "esc":
            self.ai_stop()

    def click(self, x: int, y: int, button: str, mods=()) -> None:
        if self.ai_job is None:
            super().click(x, y, button, mods)
