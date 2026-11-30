"""Options given when a game is created."""

from __future__ import annotations

from dataclasses import dataclass, fields


@dataclass(frozen=True)
class GameOptions:
    # The original's display options (spec 08 §2.6). Following Q-02 they only affect the display and ui_rng.
    terse: bool = False
    jump: bool = False
    see_floor: bool = True
    passgo: bool = False
    fruit: str = "slime-mold"
    name: str = "Rodney"
    inv_describe: bool = True
    inven: str = "overwrite"            # inventory style overwrite / slow / clear (the original's inven option)
    # Three more original options ('o' already has them; here their starting values can be set too; defaults as
    # in the original)
    flush: bool = False                 # flush typeahead after fighting (the original's flush / fight_flush)
    tombstone: bool = True              # draw a tombstone on death
    file: str = "rogue.save"            # save file name (the original's file / file_name)
    # Quirk Q-76, a small departure from the original: get_str also accepts printable non-ASCII characters (names
    # in Chinese, etc.; names only affect the display). The original accepts only ' '..'~'. Older recordings
    # without this field load with False (ASCII only), so their replays do not change (Recording.from_json).
    unicode_input: bool = True
    # Fix switches (choices listed in quirks.md). All False by default = as in the original.
    fix_player_isrun: bool = False      # Q-26 / Q-62
    fix_wraith_drain: bool = False      # Q-27
    fix_passage12: bool = False         # Q-07
    fix_treasure_overlap: bool = False  # Q-09
    fix_kamikaze: bool = False          # Q-20
    fix_mfind: bool = False             # Q-23
    fix_seeinvis: bool = False          # Q-24
    fix_regen: bool = False             # Q-25
    fix_flytrap: bool = False           # Q-28
    fix_magic_missile: bool = False     # Q-30
    fix_relocate_dest: bool = False     # Q-38

    def to_dict(self) -> dict:
        return {f.name: getattr(self, f.name) for f in fields(self)}

    @staticmethod
    def from_dict(d: dict) -> "GameOptions":
        names = {f.name for f in fields(GameOptions)}
        return GameOptions(**{k: v for k, v in d.items() if k in names})
