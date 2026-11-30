"""Where files go.

- Running straight from the repository (`python -m frontend`, from source): saves go to `saves/` in the repository
  root; settings, scores and the error log go to `userdata/` (both ignored by git).
- The packaged build (PyInstaller, `sys.frozen` true): everything goes to the player's own user directory
  `%APPDATA%\\ROGUE\\` (`saves\\`, `settings.json`, `scores.json`, `error.log`) and nothing is written into the game
  folder, so a game placed somewhere read-only (e.g. Program Files) still works. Without APPDATA it falls back to
  `.rogue-remake` in the user's home directory.
Game assets (tiles, fonts, music) are found relative to the modules as before; in the packaged build they are in
`_internal\\frontend\\assets\\` of the game folder.
Other repository files read at run time (currently only the glossary `docs/i18n-glossary.md`) are found with
`repo_file()`: the original file in the repository when running from source (edits take effect at once), and the
same relative path under `_internal\\` in the packaged build (the packaging copies it there with `--add-data`).
"""

from __future__ import annotations

import os
import sys

APP_NAME = "ROGUE"          # name of the user data folder
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def frozen() -> bool:
    """Whether this is a packaged program (PyInstaller sets sys.frozen)."""
    return bool(getattr(sys, "frozen", False))


def repo_file(*parts: str) -> str:
    """Where a repository file (relative to the repository root) is at run time: in the repository when running from
    source, under the same relative path in sys._MEIPASS (the game folder's `_internal`) in the packaged build."""
    if frozen():
        base = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.abspath(sys.executable))
        return os.path.join(base, *parts)
    return os.path.join(ROOT, *parts)


def user_dir() -> str:
    """The directory of settings, scores and the error log."""
    if frozen():
        base = os.environ.get("APPDATA")
        if base:
            return os.path.join(base, APP_NAME)
        return os.path.join(os.path.expanduser("~"), ".rogue-remake")
    return os.path.join(ROOT, "userdata")


def saves_dir() -> str:
    """The save directory."""
    if frozen():
        return os.path.join(user_dir(), "saves")
    return os.path.join(ROOT, "saves")


def gamelogs_dir() -> str:
    """The directory of game logs (frontend/gamelog.py): game-logs\\ in the same data directory as settings and scores
    (userdata\\game-logs\\ when running from source, %APPDATA%\\ROGUE\\game-logs\\ in the packaged build)."""
    return os.path.join(user_dir(), "game-logs")


def error_log() -> str:
    """Uncaught errors are written here (app.py)."""
    return os.path.join(user_dir(), "error.log")
