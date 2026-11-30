"""Structured message records.

Besides its plain English, every piece of game text from core carries a "record": a message id plus
arguments. Monster names, item names, colours, numbers and so on are arguments rather than part of the
template; the frontend's language packs look up the template by id and build the translation from the arguments.

Display only: records are not part of state_digest and affect neither the rules, the random numbers nor the
recording.

- `Rec(id, args)`: the record of one piece of text. The values in `args` are int / bool / str (verbatim text
  such as names the player typed or scroll titles) or nested Recs (item names, monster names, colours, ...).
- `Txt`: an English string carrying a record (a subclass of str). Functions for item names, monster names etc.
  return it and callers use it as a normal string (concatenating or formatting gives a plain str and the record
  is dropped); passed as an argument to `io.msgf` and the like, the English is the string itself and the record
  is `.rec`.
- The English templates are in `core/msgcat.py` (id -> template).
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Rec:
    id: str
    args: dict = field(default_factory=dict)

    def __repr__(self) -> str:
        if not self.args:
            return "R(%r)" % self.id
        return "R(%r, %s)" % (self.id, ", ".join("%s=%r" % kv for kv in self.args.items()))


def R(id: str, **args) -> Rec:
    return Rec(id, args)


SEP = Rec("sep", {})          # the ".  " between fight messages


class Txt(str):
    """An English string with a record."""

    def __new__(cls, s: str, rec: Rec):
        o = str.__new__(cls, s)
        o.rec = rec
        return o

    def __reduce__(self):
        return (Txt, (str(self), self.rec))

    def __deepcopy__(self, memo):
        return self

    def __copy__(self):
        return self


def T(s: str, rec: Rec) -> Txt:
    return Txt(s, rec)


def word(cat: str, s: str) -> Txt:
    """A word from a word list (monster name, colour, stone, material, trap name, ...): English as is, recorded as
    R('w', c=category, s=English). Language packs look up the translation by (category, English)
    (docs/i18n-glossary.md)."""
    return Txt(s, Rec("w", {"c": cat, "s": s}))


def weapon_word(g, which: int) -> Txt:
    """A weapon name (weap_info[which].oi_name; the FLAME entry borrowed by bolts is renamed flame / bolt / ice etc.)."""
    return word("weapon", g.weap_info[which].oi_name)


def lit(s: str) -> Txt:
    """Verbatim text (names the player typed, file names, the random syllable titles of scrolls, ...): shown as
    is in every language."""
    return Txt(s, Rec("lit", {"s": s}))


def rec_of(v):
    """Argument value -> value in the record."""
    if isinstance(v, Txt):
        return v.rec
    return v


# ------------------------------------------------------------ the record of one message

@dataclass(frozen=True)
class Part:
    """One part of a message: rec None means no structured record (plain English).
    split: '' normally; 'head' / 'tail' mean the part was split over two messages by the original's line
    splitting (the MAXMSG check in doadd), head in the first and tail in the second, both sharing the same rec
    (languages such as Chinese show the whole part at head and nothing at tail)."""
    rec: Rec | None
    text: str
    split: str = ""


@dataclass(frozen=True)
class MsgRecord:
    """The record of one message (one line shown by the original endmsg). cap: whether the original capitalises
    the first letter (lower_msg false)."""
    parts: tuple
    cap: bool = True

    @property
    def text(self) -> str:
        return "".join(p.text for p in self.parts)

    @property
    def structured(self) -> bool:
        return all(p.rec is not None for p in self.parts)


def raw_record(s: str) -> MsgRecord:
    return MsgRecord((Part(None, s),), True)
