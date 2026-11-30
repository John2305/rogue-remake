"""The English language pack.

UI: the frontend's own interface text (key -> template, str.format with named arguments).
MESSAGES: templates of game text, taken directly from core's English template table (core.MESSAGE_CATALOG, i.e.
          core/msgcat.py), plus a few the frontend builds itself (status line, score list, ...). Renders exactly the
          original text.
The English capitalisation rule (the original io.c endmsg) is in capitalize().
"""

from core import MESSAGE_CATALOG

FONT = "ascii"

UI = {
    # title screen
    "title.name": "ROGUE",
    "title.subtitle": "Exploring the Dungeons of Doom",
    "title.new": "New game",
    "title.load": "Load saved game",
    "title.scores": "Top Ten scores",
    "title.language": "Language: {lang}",
    "title.quit": "Quit",
    "title.version": "Rogue 5.4.4 (rogueforge 09/05/07) - pixel remake",
    "title.no_saves": "No saved games.",
    "title.load_failed": "Cannot load {name} ({err}).",
    # load screen
    "load.title": "Load saved game",
    "load.keys": "j/k or arrows: choose    Enter: load    Esc: back",
    # in the game
    "more": "--More--",
    "equip.weapon": "Weapon: ",
    "equip.armor": "Armor:  ",
    "equip.left": "Left:   ",
    "equip.right": "Right:  ",
    "equip.none": "(none)",
    # bottom of the options overlay (a frontend setting, not one of the original options)
    "settings.language": "Language ({key} to switch): {lang}",
    "settings.language.nokey": "Language: {lang}",
    # the end
    "end.continue": "[Press space to continue]",
    "end.saved": "Game saved to {path}",
    "end.autosaved": "Game saved to {path} (window closed)",
    "end.anomaly": "The game stopped because of a program error (see the log file).",
    # score list (the original rip.c score())
    "score.title": "Top {num} {what}:",
    "score.header": "   Score Name",
    "score.empty": "(no scores yet)",
}

MESSAGES = dict(MESSAGE_CATALOG)


def _status_line(a):
    """The status line (screen row 23). English uses the original text on screen (including display quirks such as
    hpwidth, Q-69); strength shows only the strength in effect now (the original's Str number outside the brackets),
    without the maximum in brackets (the breakdown is in the hover popup)."""
    import re
    return re.sub(r"Str: *(\d+)\(\s*\d+\)", lambda m: "Str: " + m.group(1), a["text"])


def _score_line(a):
    """One line of rip.c score(): '%2d %5d %s: %s on level %d' + ' by %s' + '.'"""
    s = "%2d %5d %s: %s on level %d" % (a["rank"], a["score"], a["name"], a["reason"], a["level"])
    if a["flags"] in (0, 3):
        s += " by %s" % a["killer"]
    return s + "."


MESSAGES["status.line"] = _status_line
MESSAGES["fe.save.exists"] = "File exists.  Do you wish to overwrite it?"
MESSAGES["fe.save.answer_yn"] = "Please answer Y or N"
MESSAGES["score.line"] = _score_line
MESSAGES["score.title"] = "Top Ten Scores:"
MESSAGES["score.header"] = "   Score Name"
MESSAGES["score.empty"] = "(no scores yet)"
MESSAGES["score.reason"] = lambda a: ("killed", "quit", "A total winner",
                                      "killed with Amulet")[a["flags"]]


def _heading(a):
    from frontend.i18n import ui
    return ui(a["key"])


# Interface text for keys, buttons, mouse, menus and settings (ui_en.py)
from .ui_en import MESSAGES3 as _M3, UI3 as _UI3  # noqa: E402

UI.update(_UI3)
MESSAGES.update(_M3)
MESSAGES["fe.heading"] = _heading


def capitalize(s: str, cap: bool) -> str:
    """io.c endmsg(): capitalise a lower-case first letter (except messages starting with "pack letter + )"; not with
    lower_msg)."""
    if s and cap and "a" <= s[0] <= "z" and (len(s) < 2 or s[1] != ")"):
        return s[0].upper() + s[1:]
    return s


def join(parts) -> str:
    return "".join(parts)
