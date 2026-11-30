"""Saving (spec 07 §8: the original's implementation is outside the spec, so the remake has its own design).

Design: a save is a recording (seed + options + key chunks). Loading replays those keys with the same seed,
giving exactly the state at the time of saving.

- Pressing 'S' in the game asks "save file (<name>)? " as the original does (n lets you type a name, ESC
  cancels). Once confirmed the game ends (the original exits after saving); Game.result has reason == 'saved'
  and the file name, and Game.save_recording is the recording **up to just before this 'S' command**. core
  writes no files: the caller writes save_recording.to_json() to disk.
- Loading: core.load_game(json text) -> a replayed Game, ready to play on.
- Game.save_string() (which does not end the game) gives the current recording as JSON at any time.
"""

from __future__ import annotations

from .const import ESCAPE
from . import io
from .msgrec import lit
from .io import GameOver


def save_game(g):
    """Generator: the 'S' command."""
    g.mpos = 0
    while True:                                  # label `over`
        if g.file_name:
            while True:
                io.msgf(g, "save.prompt", file=lit(g.file_name))
                c = yield from io.readchar(g, "yesno")
                g.mpos = 0
                if c == ESCAPE:
                    io.msg(g, "")
                    return
                if c in ("n", "N", "y", "Y"):
                    break
                io.msgf(g, "save.yn")
            if c in ("y", "Y"):
                buf = g.file_name
                break
        while True:                              # the original's do ... while (savef == NULL)
            g.mpos = 0
            io.msgf(g, "save.filename")
            st, buf = yield from io.get_str(g, "")
            if st == 1:
                io.msg(g, "")
                return
            g.mpos = 0
            # The original checks here whether the file exists and asks to overwrite; core does not touch the file
            # system, so the caller does that
            g.file_name = buf                    # the original does strcpy(file_name, buf) before fopen
            if buf:
                break
            io.msgf(g, "save.nofile")   # fopen("") fails: msg(strerror(errno)), ask again
        break
    g.playing = False
    raise GameOver("saved", "\0", {"file": buf, "level": g.level, "gold": g.purse})


def load_game(text: str):
    """Load: replay a game from a recording's JSON."""
    from .game import Recording, replay
    return replay(Recording.from_json(text))
