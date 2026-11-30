"""The local score list (the original rip.c score()).

Location: userdata/scores.json (ignored by git, created at run time).

Rules follow the default build of the original 5.4.4 (configure defaults to --enable-allscores, i.e. ALLSCORES: the
list ranks "the top ten scores", not "one entry per player"):
- numscores = 10 entries in all (NUMSCORES / NUMNAME "Ten"); empty slots score 0;
- a new game: find the first position from the top where "this game's score > that entry's score", insert there,
  shift the rest down and drop the last one; if there is none (the score is not higher than any entry, including 0)
  it does not get in;
- an entry: score, name (whoami), outcome flags (0 killed / 1 quit / 2 A total winner / 3 killed with Amulet), level
  (max_level when winning), cause-of-death code; the original also stores uid and time (not shown), here the date.
- Display: "Top Ten Scores:", "   Score Name", then one line per non-zero entry:
  `%2d %5d %s: %s on level %d`, plus ` by <cause with article>` for killed / killed with Amulet, then `.`; the line of
  the game that just got in is in standout (highlighted by the frontend).

Death, quitting and winning all call score() (save and quit does not). Score, flags, level and cause come from core's
Game.result.
"""

from __future__ import annotations

import json
import os
import time

from .paths import user_dir

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DIR = user_dir()         # from source: the repository's userdata/; packaged: %APPDATA%\ROGUE (frontend/paths.py)
NUMSCORES = 10


def entry_from_result(r: dict) -> dict:
    """Game.result -> one score list entry."""
    kr = r.get("killer_record")
    killer_name, killer_cat = "", ""
    if kr is not None and r.get("flags") in (0, 3):
        w = kr.args["name"]
        killer_name, killer_cat = w.args["s"], w.args["c"]
    return {"score": int(r.get("score", 0)), "name": str(r.get("name", "")),
            "flags": int(r.get("flags", 0)), "level": int(r.get("level", 0)),
            "monst": str(r.get("monst", "")), "killer": str(r.get("killer", "")),
            "killer_name": killer_name, "killer_cat": killer_cat,
            "date": time.strftime("%Y-%m-%d")}


class ScoreBoard:
    def __init__(self, directory: str = DEFAULT_DIR) -> None:
        self.dir = directory
        self.path = os.path.join(directory, "scores.json")

    def load(self) -> list[dict]:
        try:
            with open(self.path, encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            return []
        out = []
        for e in d if isinstance(d, list) else []:
            if isinstance(e, dict) and isinstance(e.get("score"), int) and e["score"] > 0:
                out.append(e)
        return out[:NUMSCORES]

    def save(self, top: list[dict]) -> None:
        os.makedirs(self.dir, exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(top[:NUMSCORES], f, ensure_ascii=False, indent=1)
        os.replace(tmp, self.path)

    def insert(self, entry: dict) -> tuple[list[dict], int | None]:
        """Insert as rip.c score() does; returns (the new list, this game's line number or None). The file is written
        back when the list changed."""
        top = self.load()
        amount = entry["score"]
        pos = None
        for i in range(NUMSCORES):
            sc = top[i]["score"] if i < len(top) else 0
            if amount > sc:
                pos = i
                break
        if pos is None:
            return top, None
        top.insert(pos, entry)
        top = top[:NUMSCORES]
        self.save(top)
        return top, pos
