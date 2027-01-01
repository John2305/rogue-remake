"""One game played by the computer, or the deepest of several, a slice at a time.

The caller decides how long a slice is: the command line plays on without a break, the pixel version plays a little
between two frames. Logs use the format of ordinary game logs (frontend/gamelog.py) with the player's thoughts added.
"""

from __future__ import annotations

import os
import random
import sys
import time

from core import CORE_VERSION, GameOptions, Recording
from frontend.gamelog import GameLogStore
from frontend.paths import repo_file, user_dir

RECIPES = ("final", "second-win", "first-win")
FIRST_WIN_LOG = repo_file("ai", "games", "first-win.txt")
HOW_TO_BUILD = ("The computer player is not built yet. Install Rust, open a new terminal, then run:\n"
                "  %s -m pip install ./native" % sys.executable)


class NotBuilt(RuntimeError):
    """The extension module `rogue_native` is missing."""


def native():
    try:
        import rogue_native
    except ImportError as e:
        raise NotBuilt(HOW_TO_BUILD) from e
    return rogue_native


def games_dir() -> str:
    """Where the logs of the computer's games go, next to the player's own game logs."""
    return os.path.join(user_dir(), "ai-games")


def new_seed() -> int:
    return random.SystemRandom().randrange(1, 2 ** 31)


class AiGame:
    """One game. With `log_dir` every step is written down as it is played."""

    def __init__(self, recipe: str = "final", seed: int | None = None, log_dir: str | None = None) -> None:
        rust = native()
        self.recipe = recipe
        self.seed = new_seed() if seed is None else seed
        self.options = GameOptions(name="AI")
        self.game = rust.Game(self.seed, self.options)
        self.player = rust.Player(recipe)
        self.level = self.deepest = 1
        self.path: str | None = None
        self.log = None
        if log_dir is not None:
            self.log = GameLogStore(log_dir).new(self, {"name": "AI", "keys": "-", "language": "-",
                                                        "player": "AI (%s)" % recipe})

    # what the log writer asks of a game
    @property
    def turn(self) -> int:
        return self.game.turn

    @property
    def recording(self) -> Recording:
        return Recording(self.seed, self.options, tuple(self.game.chunks()), CORE_VERSION)

    @property
    def done(self) -> bool:
        return self.game.over or self.player.outcome is not None

    @property
    def result(self) -> dict:
        """How it ended: reason, level, score, killer. {} while it goes on."""
        return self.game.result or {}

    def rank(self) -> tuple:
        """For choosing the best of several games: a win first, then the level reached, then the score."""
        r = self.result
        return r.get("reason") == "won", r.get("level", self.level), r.get("score", 0)

    def advance(self, count: int = 200) -> bool:
        """Play on for at most `count` inputs. True when the game is over."""
        if self.log is None:
            self.level, deepest = self.player.play(self.game, count)
            self.deepest = max(self.deepest, deepest)
            return self.done
        steps = self.player.advance(self.game, count)
        if steps:
            self.level = steps[-1][3]
            self.deepest = max(self.deepest, max(step[3] for step in steps))
        self.log.add_steps(steps)
        if self.done and self.path is None:
            if self.game.over:
                self.log.finish(self, self.result)
            self.path = self.log.path
        return self.done

    def play(self) -> "AiGame":
        while not self.advance():
            pass
        return self


class Job:
    """Play `tries` new games and write down the one that got deepest. Call `work` until it returns True."""

    def __init__(self, recipe: str = "final", seed: int | None = None, tries: int = 1,
                 log_dir: str | None = None) -> None:
        self.recipe = recipe
        self.log_dir = log_dir or games_dir()
        self.tries = max(1, tries)
        self.number = 1                     # which game is being played
        self.best: AiGame | None = None
        self.game = self._start(seed)

    def _start(self, seed: int | None = None) -> AiGame:
        # A single game is written down at once; of several, only the best is played again for its log.
        return AiGame(self.recipe, seed, self.log_dir if self.tries == 1 else None)

    @property
    def path(self) -> str | None:
        return self.game.path

    def work(self, seconds: float) -> bool:
        """Play for about this long. True when the log is complete (`path`)."""
        until = time.perf_counter() + seconds
        while not self._step():
            if time.perf_counter() >= until:
                return False
        return True

    def _step(self) -> bool:
        if not self.game.advance():
            return False
        if self.game.log is not None:
            return True
        if self.best is None or self.game.rank() > self.best.rank():
            self.best = self.game
        if self.number < self.tries:
            self.number += 1
            self.game = self._start()
        else:
            self.game = AiGame(self.recipe, self.best.seed, self.log_dir)
        return False
