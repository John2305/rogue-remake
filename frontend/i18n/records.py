"""Turns the text core gives into the language layer's `Msg` records. The frontend gets game text only through here.

core attaches a structured record to every piece of game text:
- StepResult.message_records / PlayerView.message_records: a MsgRecord per message;
- PlayerView.row0_record: the record of what screen row 0 shows right now (None after --More-- etc. overwrote it);
- InputRequest.line_records: records of the overlay lines;
- InvLine.name_record: the item name;
- screen_records / banner_records / killer_record of Game.result: the end screen.
"""

from __future__ import annotations

from core import Rec

from . import Msg


def _pair(texts, recs) -> tuple[Msg, ...]:
    recs = tuple(recs or ())
    out = []
    for i, t in enumerate(texts):
        r = recs[i] if i < len(recs) else None
        out.append(Msg(t.rstrip() if isinstance(t, str) else t, r))
    return tuple(out)


def step_messages(result) -> tuple[Msg, ...]:
    """The messages of one step (one per result.messages entry)."""
    return _pair(result.messages, getattr(result, "message_records", ()))


def view_messages(view) -> tuple[Msg, ...]:
    return _pair(view.messages, getattr(view, "message_records", ()))


def screen_row(view, row: int) -> Msg:
    """Screen row `row` (row 0 = messages / prompts)."""
    rec = getattr(view, "row0_record", None) if row == 0 else None
    return Msg(view.screen[row].rstrip(), rec)


def status_line(view, strip_hunger: bool = False) -> Msg:
    """The status line (row 23). English uses the original text on screen (including display quirks such as hpwidth,
    Q-69); the structured arguments come from view.status for other languages' templates. strip_hunger: drop the
    hunger word at the end (shown by the separate hunger counter at the end of the status line)."""
    s = view.status
    line = view.screen[23].rstrip()
    hunger = s.hunger
    if strip_hunger and hunger and line.endswith(hunger):
        line = line[:-len(hunger)].rstrip()
    if strip_hunger:
        hunger = ""
    args = {"text": line, "level": s.level, "gold": s.gold, "hp": s.hp,
            "max_hp": s.max_hp, "str": s.str, "max_str": s.max_str, "arm": s.arm,
            "exp_level": s.exp_level, "exp": s.exp, "hunger": hunger}
    return Msg(line, Rec("status.line", args))


def item_name(line) -> Msg:
    """The name of an item in the pack (InvLine.name, the text of the original inv_name)."""
    return Msg(line.name, getattr(line, "name_record", None))


def text_lines(lines, recs=None) -> tuple[Msg, ...]:
    """The lines of an overlay (inventory, help, options, discoveries, tombstone, ...)."""
    return _pair(lines, recs)


def overlay_lines(waiting) -> tuple[Msg, ...]:
    return _pair(waiting.lines, getattr(waiting, "line_records", ()))
