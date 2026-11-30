"""Data structures returned to callers. All of them are immutable snapshots."""

from __future__ import annotations

from dataclasses import dataclass, field

from .options import GameOptions


@dataclass(frozen=True)
class InputRequest:
    # 'command'   reading a command key (screen row 0 holds the last message, prompt is empty)
    # 'count'     the key after a count prefix
    # 'direction' 'item' 'hand' 'line' (typing a line of text) 'yesno' 'char' (choosing a character for help / identify / D)
    # 'option'    setting the options one by one in the 'o' command
    # 'more'      waiting for space: an overlay such as inventory / help / discoveries (lines is its content)
    # 'game_over' the game has ended
    kind: str
    prompt: str = ""
    item_type: object = None
    lines: tuple = ()
    # The next two are for display only: input echo the original shows on screen but which is not in the screen buffer
    text: str = ""            # 'line' / 'option': the text typed so far (the original get_str echoes it character by character)
    cursor: int = -1          # 'option': the overlay line of the cursor (the option being set); 'line': the column of the
                              # input cursor on row 0; -1 otherwise
    # Structured records matching lines one to one (Rec from core/msgrec.py; None = no record)
    line_records: tuple = ()


@dataclass(frozen=True)
class Event:
    kind: str
    data: dict = field(default_factory=dict)


@dataclass(frozen=True)
class StepResult:
    messages: tuple[str, ...]
    events: tuple[Event, ...]
    waiting: InputRequest
    turns: int
    more_points: tuple[int, ...] = ()   # number of messages produced so far at each --More--
    more_esc: tuple[bool, ...] = ()     # matching more_points: whether ESC can abort at that --More-- (the original's
                                        # msg_esc, true only for the slow inventory). Only used by the frontend to decide what ESC sends
    # Structured records matching messages one to one (MsgRecord from core/msgrec.py), display only
    message_records: tuple = ()


# ------------------------------------------------------------ what the player can see

@dataclass(frozen=True)
class Status:
    level: int
    gold: int
    hp: int
    max_hp: int
    str: int
    max_str: int
    arm: int
    exp_level: int
    exp: int
    hunger: str


@dataclass(frozen=True)
class InvLine:
    letter: str
    name: str
    type_char: str
    in_use: str
    name_record: object = None      # the structured record of the item name (Rec('item', ...))
    # Display only: potion colour / scroll title / ring stone / wand material (the look of this kind of item, the
    # same as appearance in discoveries; "" for other kinds). The frontend uses it to attach notes to item kinds
    appearance: str = ""


@dataclass(frozen=True)
class PlayerView:
    screen: tuple[str, ...]
    standout: tuple[tuple[int, int], ...]
    status: Status
    messages: tuple[str, ...]
    last_message: str
    inventory: tuple[InvLine, ...]
    discoveries: dict
    waiting: InputRequest
    options: GameOptions
    # The current field of view (spec 08 §6.1, "current field of view"): the map cells (y, x) the player can see
    # right now. The same as chase.c cansee() (a lit room in full, adjacent cells; empty while blind), plus the
    # player's own cell. Only used to tell "seen" from "remembered"; a seen cell that is blank on screen still
    # shows as blank.
    visible: frozenset = frozenset()
    # Display only: the structured records of messages; the record of what row 0 shows right now (None when row 0
    # was overwritten by --More-- and the like, or has no record)
    message_records: tuple = ()
    row0_record: object = None
    # The current values of the 'o' options (the player can see them on the options screen): terse, flush, jump,
    # seefloor, passgo, tombstone, inven ('overwrite' / 'slow' / 'clear'), name, fruit, file
    settings: dict = None
    # Display only: the hunger counter. hunger_left = the remaining food the player can work out exactly from public
    # information (food_left; 299... after crossing the hungry line), None when it cannot be worked out;
    # hunger_unsure = why: 'ring' (wearing an unknown ring or a known ring with random use; always None then),
    # 'time' (unknown number of turns passed while unable to act, etc.; recovers at the next line crossing), ''.
    # It never reads food_left directly; see "hunger estimate" in core/daemons.py
    hunger_left: int | None = None
    hunger_unsure: str = ""

    def screen_text(self) -> str:
        return "\n".join(self.screen)


# ------------------------------------------------------------ truth (TRUTH: tests and debugging only)

@dataclass(frozen=True)
class PlaceInfo:
    ch: str
    flags: int
    monster: int | None           # index of the monster in the monsters tuple


@dataclass(frozen=True)
class RoomInfo:
    index: int
    pos: tuple[int, int]
    size: tuple[int, int]         # (r_max.y, r_max.x)
    flags: int
    dark: bool
    gone: bool
    maze: bool
    gold: tuple[int, int]
    goldval: int
    exits: tuple[tuple[int, int], ...]


@dataclass(frozen=True)
class ItemInfo:
    uid: int
    type: str
    which: int
    pos: tuple[int, int]
    count: int
    hplus: int
    dplus: int
    arm: int                      # armor class / ring bonus / wand charges / amount of gold
    flags: int
    group: int
    damage: str
    hurldmg: str
    launch: int
    packch: str


@dataclass(frozen=True)
class MonsterInfo:
    uid: int
    type: str
    disguise: str
    pos: tuple[int, int]
    oldch: str
    hp: int
    max_hp: int
    lvl: int
    arm: int
    exp: int
    dmg: str
    flags: int
    dest: str                     # 'hero' / 'item:<uid>' / 'gold:<room>' / 'none' / 'other'
    room: str
    pack: tuple[ItemInfo, ...]


@dataclass(frozen=True)
class TrapInfo:
    pos: tuple[int, int]
    kind: int
    found: bool                   # the map character is already '^'


@dataclass(frozen=True)
class NameTables:
    potion_colors: tuple[str, ...]
    scroll_names: tuple[str, ...]
    ring_stones: tuple[str, ...]
    stick_materials: tuple[str, ...]
    stick_types: tuple[str, ...]


@dataclass(frozen=True)
class DaemonInfo:
    slot: int
    type: int
    func: str | None
    arg: int
    time: int


@dataclass(frozen=True)
class PlayerInfo:
    pos: tuple[int, int]
    room: str
    flags: int
    str: int
    exp: int
    lvl: int
    arm: int
    hpt: int
    maxhp: int
    dmg: str
    max_str: int
    food_left: int
    hungry_state: int
    no_command: int
    no_move: int
    purse: int
    amulet: bool
    pack: tuple[ItemInfo, ...]
    cur_armor: int | None         # object uid
    cur_weapon: int | None
    cur_ring: tuple[int | None, int | None]


@dataclass(frozen=True)
class TruthView:
    level: int
    max_level: int
    places: tuple[tuple[PlaceInfo, ...], ...]
    rooms: tuple[RoomInfo, ...]
    passages: tuple[RoomInfo, ...]
    monsters: tuple[MonsterInfo, ...]
    objects: tuple[ItemInfo, ...]
    player: PlayerInfo
    stairs: tuple[int, int]
    traps: tuple[TrapInfo, ...]
    names: NameTables
    daemons: tuple[DaemonInfo, ...]
    no_food: int
    group: int
    ntraps: int
