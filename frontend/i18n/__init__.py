"""The language layer: every piece of text on screen goes through here.

Two kinds of text:
1. The frontend's own interface text (title menu, equipment-bar labels, hints, ...): looked up by key with
   `ui(key, **args)`.
2. Game text (messages, prompts, status line, item names, overlays, tombstone, ...): first wrapped as a `Msg`, then
   `text(msg)` gives the text to show. A `Msg` always carries core's verbatim English `text` plus core's structured
   record `rec` (message id + arguments, see core/msgrec.py; core gives a record for every piece of game text). It is
   shown by rendering the record with the current language pack's template; a part without a template falls back to
   the English pack, and text without a record falls back to the verbatim English.

A language pack (`en.py`, `zh.py`) provides:
- `UI`: interface text key -> template;
- `MESSAGES`: message id -> template (a str.format string, or a function f(a) where a is the argument dict: nested
  records already rendered in the same language, plus a["_rec"], the raw record);
- `capitalize(s, cap)`: the capitalisation rule for a whole message (English follows the original endmsg; Chinese
  does nothing);
- `join(parts)`: joins the parts of one message (English simply concatenates);
- optional `FONT`: 'ascii' (the ASCII pixel font) or 'cjk' (Fusion Pixel Font).

The English pack's MESSAGES is core's English template table (core.MESSAGE_CATALOG), so it renders exactly the
original text.
"""

from __future__ import annotations

from dataclasses import dataclass
from importlib import import_module

DEFAULT_LANGUAGE = "en"
from .ui_zh import LANGUAGE_NAME as _ZH_NAME  # noqa: E402

LANGUAGES = {"en": "English", "zh": _ZH_NAME}       # language code -> language name


@dataclass(frozen=True)
class Msg:
    """One piece of game text. text is core's verbatim English (the fallback without a record or when rendering
    fails); rec is the structured record (core.msgrec's Rec or MsgRecord; may be None)."""
    text: str
    rec: object = None

    @staticmethod
    def raw(s: str) -> "Msg":
        return Msg(s)


class _Pack:
    def __init__(self, code: str) -> None:
        mod = import_module("frontend.i18n." + code)
        self.code = code
        self.mod = mod
        self.ui: dict = getattr(mod, "UI", {})
        self.messages: dict = getattr(mod, "MESSAGES", {})
        self.font: str = getattr(mod, "FONT", "ascii")
        self._cap = getattr(mod, "capitalize", None)
        self._join = getattr(mod, "join", None)
        self.split_whole = getattr(mod, "SPLIT_WHOLE", True)

    def capitalize(self, s: str, cap: bool) -> str:
        return self._cap(s, cap) if self._cap else s

    def join(self, parts) -> str:
        return self._join(parts) if self._join else "".join(parts)


_packs: dict[str, _Pack] = {}
_current = DEFAULT_LANGUAGE


def _pack(code: str) -> _Pack:
    p = _packs.get(code)
    if p is None:
        p = _packs[code] = _Pack(code)
    return p


def set_language(code: str) -> None:
    global _current
    if code not in LANGUAGES:
        raise ValueError("unknown language: %r" % code)
    _pack(code)
    _current = code


def current_language() -> str:
    return _current


def font_kind() -> str:
    return _pack(_current).font


def ui(key: str, /, **kw) -> str:
    """The frontend's interface text. Falls back to English when the current language lacks the key, and to the key
    itself when English lacks it too (so missing entries are easy to spot).
    key is positional-only, so templates may also use a {key} argument."""
    for code in (_current, DEFAULT_LANGUAGE):
        tpl = _pack(code).ui.get(key)
        if tpl is not None:
            return tpl.format(**kw) if kw else tpl
    return key


# ------------------------------------------------------------ rendering records

def _is_rec(v) -> bool:
    return hasattr(v, "id") and hasattr(v, "args")


def _is_msgrec(v) -> bool:
    return hasattr(v, "parts") and hasattr(v, "cap")


def render(rec, code: str | None = None) -> str:
    """Render a Rec in language code (default: the current language). Uses the English pack when the language lacks
    this id."""
    code = code or _current
    pack = _pack(code)
    tpl = pack.messages.get(rec.id)
    if tpl is None and code != DEFAULT_LANGUAGE:
        return render(rec, DEFAULT_LANGUAGE)
    if tpl is None:
        raise KeyError(rec.id)
    a = {k: _val(v, code) for k, v in rec.args.items()}
    if callable(tpl):
        a["_rec"] = rec
        return tpl(a)
    return tpl.format(**a)


def _val(v, code: str):
    if _is_rec(v):
        return render(v, code)
    if isinstance(v, tuple):
        return tuple(_val(x, code) for x in v)
    return v


def render_message(mr, code: str | None = None) -> str:
    """Render the record of one message (MsgRecord): each part separately, joined, then the language's capitalisation
    rule applied."""
    code = code or _current
    pack = _pack(code)
    out = []
    for p in mr.parts:
        if p.rec is None:
            out.append(p.text)
        elif p.split and (code == DEFAULT_LANGUAGE or not pack.split_whole):
            out.append(p.text)              # English: a part split by the original's line splitting, each half as is
        elif p.split == "tail":
            continue                         # other languages: the whole part is shown at head
        else:
            out.append(render(p.rec, code))
    return pack.capitalize(pack.join(out), mr.cap)


def text(m: "Msg | str") -> str:
    """The display text of game text."""
    if isinstance(m, str):
        return m
    r = m.rec
    if r is None:
        return m.text
    try:
        if _is_msgrec(r):
            out = render_message(r)
        else:
            out = render(r)
    except Exception:                       # record and template do not match: fall back to the verbatim English
        out = m.text
    # The original's single-key help texts start with a tab (English as in the original): expand it to spaces like the
    # original screen (up to the next multiple of 8), otherwise the pixel font would draw "?"
    return out.expandtabs(8) if "\t" in out else out
