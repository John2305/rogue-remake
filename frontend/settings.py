"""The settings file: interface language, the original's options (the ten in the 'o' command), key bindings; kept for
the next start.

Location: userdata/settings.json in the repository root (ignored by git, created at run time). Read and written only
by the frontend, unrelated to core: a new game passes the options here to core as GameOptions; when the player changes
options in the game with 'o', they are written back here when the options screen closes. The language is not part of
the game state, so switching it does not affect the current game or the recording.

Key bindings (in the same file as language and options):
  "keys": {"preset": "modern" | "original", "overrides": {"modern": {function: [trigger...]}, "original": {...}},
           "modifiers": {"modern": {"run": "none", "careful": "none"},
                         "original": {"run": "shift", "careful": "ctrl"}},
           "chord_diagonals": false, "chord_window_ms": 60}
(Run / careful-run modifiers are stored per preset; an older run_modifier / careful_run_modifier applies to Original
keys only.)
Only functions that differ from the preset are stored, so keys the player never changed follow later changes to the
preset. When the file has no keys section yet (first start, or an older settings file) keys_chosen is false: the
frontend first asks once which preset to use.

The frontend's own preferences (General settings page) are in the "general" section:
  "general": {"auto_more": true, "walk_rate": 12}
auto_more: confirm --More-- automatically (on by default); walk_rate: walking speed when holding a key, 5-20 steps per
second (default 12); keyboard_only: keyboard-only mode without the button area (off by default).
(Older settings files may contain hints and a top-level "hints_seen"; they are ignored when read and not written on the
next save. The codex progress is not in this file but in codex.json in the same directory.)

Watching recorded games (frontend/watch.py) has its settings in the "watch" section: speed, whether the control bar is
shown, and the various pauses in milliseconds (defaults in watch.DEFAULT_PACE; the file can be edited directly).

A damaged file or an unknown field is ignored for that item and the default is used (no error, and the file is not
overwritten until the next save).
"""

from __future__ import annotations

import json
import os

from core import GameOptions

from .paths import user_dir

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DIR = user_dir()         # from source: the repository's userdata/; packaged: %APPDATA%\ROGUE (frontend/paths.py)

# option names of the 'o' command -> GameOptions fields (view().settings uses the former)
OPTION_FIELDS = {"terse": "terse", "flush": "flush", "jump": "jump", "seefloor": "see_floor",
                 "passgo": "passgo", "tombstone": "tombstone", "inven": "inven", "name": "name",
                 "fruit": "fruit", "file": "file"}
_BOOL = {"terse", "flush", "jump", "seefloor", "passgo", "tombstone"}
_STR = {"name", "fruit", "file"}
INVEN = ("overwrite", "slow", "clear")
WALK_RATES = tuple(range(5, 21))          # walking speed choices: 5-20 steps per second
ANIM_MODES = ("normal", "fast", "off")    # animation speed (cycled in this order on the settings screen)


def default_general() -> dict:
    # anim = animation speed "normal" (default) / "fast" / "off" (older files: true -> normal, false -> off);
    # music / music_volume = background music on / off and volume (%, low by default); minimap = the minimap at the
    # top right
    return {"auto_more": True, "walk_rate": 12, "keyboard_only": False, "anim": "normal",
            "music": True, "music_volume": 20, "minimap": True, "hero_look": "a1"}


def default_options() -> dict:
    d = GameOptions()
    return {k: getattr(d, f) for k, f in OPTION_FIELDS.items()}


class Settings:
    def __init__(self, directory: str = DEFAULT_DIR) -> None:
        self.dir = directory
        self.path = os.path.join(directory, "settings.json")
        # The interface language on the first start; title screen L / F2 switch it at any time
        self.language = "en"
        self.options = default_options()
        from .bindings import default_settings
        self.keys = default_settings()
        self.keys_chosen = False
        self.general = default_general()
        from .watch import default_watch
        self.watch = default_watch()              # watching: playback speed, switches and pacing
        self.load()

    def load(self) -> None:
        try:
            with open(self.path, encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            return
        if not isinstance(d, dict):
            return
        from .i18n import LANGUAGES
        if d.get("language") in LANGUAGES:
            self.language = d["language"]
        opts = d.get("options")
        if isinstance(opts, dict):
            for k, v in opts.items():
                if k in _BOOL and isinstance(v, bool):
                    self.options[k] = v
                elif k in _STR and isinstance(v, str) and len(v) <= 80:
                    self.options[k] = v
                elif k == "inven" and v in INVEN:
                    self.options[k] = v
        gen = d.get("general")
        if isinstance(gen, dict):
            for k in ("auto_more", "keyboard_only", "music", "minimap"):
                if isinstance(gen.get(k), bool):
                    self.general[k] = gen[k]
            if isinstance(gen.get("anim"), bool) or gen.get("anim") in ANIM_MODES:
                from .anim import anim_mode
                self.general["anim"] = anim_mode(gen["anim"])
            # (An older "map_view" in the settings file is ignored when read and not written on the next save.)
            if gen.get("hero_look") in ("a1", "c3"):
                self.general["hero_look"] = gen["hero_look"]
            # (An older "overview" in the settings file is ignored when read.)
            mv = gen.get("music_volume")
            if isinstance(mv, int) and not isinstance(mv, bool) and 0 <= mv <= 100:
                self.general["music_volume"] = mv
            w = gen.get("walk_rate")
            if isinstance(w, int) and not isinstance(w, bool) and 5 <= w <= 20:
                self.general["walk_rate"] = w
        if "watch" in d:
            from .watch import clean_watch
            self.watch = clean_watch(d.get("watch"))
        keys = d.get("keys")
        if isinstance(keys, dict):
            from .bindings import Bindings
            self.keys = Bindings(keys).to_dict()        # checked item by item, unknown ones are dropped
            self.keys_chosen = True

    def save(self) -> None:
        os.makedirs(self.dir, exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            d = {"version": 1, "language": self.language, "options": self.options,
                 "general": self.general, "watch": self.watch}
            if self.keys_chosen:
                d["keys"] = self.keys
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(tmp, self.path)

    def game_options(self) -> GameOptions:
        """The starting options of a new game (the fix switches and other fields use their defaults)."""
        return GameOptions(**{f: self.options[k] for k, f in OPTION_FIELDS.items()})

    def update_options(self, current: dict) -> bool:
        """Update from the option values in the game right now (view().settings); saves and returns True when anything changed."""
        new = dict(self.options)
        for k in OPTION_FIELDS:
            if k in current:
                new[k] = current[k]
        if new == self.options:
            return False
        self.options = new
        self.save()
        return True
