"""Save files: a save = core's recording JSON.

The save directory defaults to saves/ in the repository root (ignored by git); a file name typed in the game that is
not an absolute path goes into this directory. As in the original (save.c restore()), the save file is deleted after
it was loaded successfully.

The frontend's item notes (notes.py) are kept in a side file next to the save, `<save name>.notes.json`; it is not a
save, does not appear in the load list, and is read back and deleted together with the save.
"""

from __future__ import annotations

import os

from .notes import SUFFIX as NOTES_SUFFIX
from .paths import saves_dir

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DIR = saves_dir()        # from source: the repository's saves/; packaged: %APPDATA%\ROGUE\saves (frontend/paths.py)


class SaveStore:
    def __init__(self, directory: str = DEFAULT_DIR) -> None:
        self.dir = directory

    def path(self, name: str) -> str:
        return name if os.path.isabs(name) else os.path.join(self.dir, name)

    def exists(self, name: str) -> bool:
        return os.path.exists(self.path(name))

    def write(self, name: str, text: str) -> str:
        p = self.path(name)
        os.makedirs(os.path.dirname(p) or ".", exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)
        return p

    def list(self) -> list[str]:
        if not os.path.isdir(self.dir):
            return []
        out = []
        for n in sorted(os.listdir(self.dir)):
            p = os.path.join(self.dir, n)
            if os.path.isfile(p) and not n.endswith(NOTES_SUFFIX):
                out.append(n)
        return out

    def read(self, name: str) -> str:
        with open(self.path(name), encoding="utf-8") as f:
            return f.read()

    def remove(self, name: str) -> None:
        os.remove(self.path(name))

    # ---------------------------------------------------------------- note side files
    def write_notes(self, name: str, text: str | None) -> None:
        """Write the side file; when text is None (no notes) delete any stale side file."""
        p = self.path(name) + NOTES_SUFFIX
        if text is None:
            if os.path.exists(p):
                os.remove(p)
            return
        os.makedirs(os.path.dirname(p) or ".", exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)

    def read_notes(self, name: str) -> str | None:
        p = self.path(name) + NOTES_SUFFIX
        if not os.path.exists(p):
            return None
        try:
            with open(p, encoding="utf-8") as f:
                return f.read()
        except (OSError, UnicodeDecodeError):
            return None

    def remove_notes(self, name: str) -> None:
        p = self.path(name) + NOTES_SUFFIX
        if os.path.exists(p):
            os.remove(p)
