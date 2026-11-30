"""Structured actions: each action only produces keys.

An action is a list of steps (expected input kind, keys). Game.act() sends them one by one: a step whose
expected kind is None is always sent; otherwise it is sent only when the current waiting.kind matches (for
example, putting on a ring only asks which hand when both hands are free). Each step is a separate send() and
is therefore recorded separately.
"""

from __future__ import annotations

from dataclasses import dataclass, field

DIRS = "hjklyubn"


def ctrl(c: str) -> str:
    return chr(ord(c.upper()) & 0o37)


class Action:
    def steps(self) -> list[tuple[str | None, str]]:
        raise NotImplementedError

    def keys(self) -> str:
        """All keys joined into one string (ignores conditional steps; only for actions without them)."""
        return "".join(k for _, k in self.steps())


def _check_dir(d: str) -> str:
    if d not in DIRS:
        raise ValueError(f"bad direction {d!r}")
    return d


@dataclass
class Key(Action):
    """Any key (sent as is)."""
    k: str

    def steps(self):
        return [(None, self.k)]


@dataclass
class Move(Action):
    dir: str

    def steps(self):
        return [(None, _check_dir(self.dir))]


@dataclass
class Run(Action):
    dir: str

    def steps(self):
        return [(None, _check_dir(self.dir).upper())]


@dataclass
class RunUntil(Action):
    """Ctrl+direction: run until something interesting is next to you."""
    dir: str

    def steps(self):
        return [(None, ctrl(_check_dir(self.dir)))]


@dataclass
class MoveOnto(Action):
    """m+direction: move without picking up."""
    dir: str

    def steps(self):
        return [(None, "m"), ("direction", _check_dir(self.dir))]


@dataclass
class Fight(Action):
    dir: str
    to_death: bool = False

    def steps(self):
        return [(None, "F" if self.to_death else "f"), ("direction", _check_dir(self.dir))]


@dataclass
class Throw(Action):
    dir: str
    item: str

    def steps(self):
        return [(None, "t"), ("direction", _check_dir(self.dir)), ("item", self.item)]


@dataclass
class Zap(Action):
    dir: str
    item: str

    def steps(self):
        return [(None, "z"), ("direction", _check_dir(self.dir)), ("item", self.item)]


@dataclass
class IdentifyTrap(Action):
    dir: str

    def steps(self):
        return [(None, "^"), ("direction", _check_dir(self.dir))]


class _Simple(Action):
    KEY = ""

    def steps(self):
        return [(None, self.KEY)]


class Search(_Simple):
    KEY = "s"


class Rest(_Simple):
    KEY = "."


class Descend(_Simple):
    KEY = ">"


class Ascend(_Simple):
    KEY = "<"


class PickUp(_Simple):
    KEY = ","


class TakeOff(_Simple):
    KEY = "T"


class Repeat(_Simple):
    KEY = "a"


@dataclass
class _ItemCmd(Action):
    item: str
    KEY = ""

    def steps(self):
        return [(None, self.KEY), ("item", self.item)]


class Quaff(_ItemCmd):
    KEY = "q"


class Read(_ItemCmd):
    KEY = "r"


class Eat(_ItemCmd):
    KEY = "e"


class Wield(_ItemCmd):
    KEY = "w"


class Wear(_ItemCmd):
    KEY = "W"


class Drop(_ItemCmd):
    KEY = "d"


@dataclass
class PutOn(Action):
    item: str
    hand: str = "l"            # 'l' / 'r': only asked when both hands are free

    def steps(self):
        return [(None, "P"), ("item", self.item), ("hand", self.hand)]


@dataclass
class Remove(Action):
    hand: str = "l"            # only asked when rings are on both hands

    def steps(self):
        return [(None, "R"), ("hand", self.hand)]


@dataclass
class Call(Action):
    item: str
    name: str

    def steps(self):
        return [(None, "c"), ("item", self.item), ("line", self.name + "\n")]


@dataclass
class Count(Action):
    n: int
    action: Action

    def steps(self):
        st = self.action.steps()
        first = (st[0][0], str(int(self.n)) + st[0][1])
        return [first] + st[1:]


class Quit(Action):
    def steps(self):
        return [(None, "Q"), ("yesno", "y")]


def interrupt_keys(chunk: str, k: int) -> str:
    """Abort a multi-turn command at the k-th --More-- (k counts from 1).

    Returns the new key string: the original command keys + (k-1) spaces + Ctrl-C + 'n'.
    Usage: g2 = game.clone() (or keep the recording) -> send chunk to get the messages and more_points ->
    the player asks to abort at the k-th --More-- -> send interrupt_keys(chunk, k) to the state before it.
    """
    if k < 1:
        raise ValueError("k starts at 1")
    return chunk + " " * (k - 1) + "\x03" + "n"
