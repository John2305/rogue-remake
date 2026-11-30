"""Message id -> English template.

core produces its English text from these templates (`io.msgf`), and the frontend's English language pack is
built from the same table (frontend/i18n/en.py), so the English pack renders exactly the original text.

There are two kinds of template:
- strings: str.format templates, arguments filled in by name (nested records are rendered to English first);
- functions f(a): a is the argument dict (nested records already rendered to English strings, the rest as is),
  returning English. Used for messages that need decisions: terse variants, optional pieces, plurals, ...

English plurals, articles (a / an) and capitalisation are handled only here and in the English pack; other
language packs build sentences their own way. Capitalising the start of a message (the original endmsg rule)
is not part of any single template; it is applied when a whole message is rendered (MsgRecord.cap).
"""

from __future__ import annotations


def _t(normal: str, terse: str):
    """Pick one of two wordings by terse."""
    return lambda a: (terse if a.get("terse") else normal).format(**a)


def _pre(prefix: str, body: str):
    """A prefix when not terse (the original's `if (!terse) addmsg(prefix); msg(text)`)."""
    return lambda a: ("" if a.get("terse") else prefix) + body.format(**a)


def vowelstr(s: str) -> str:
    return "n" if s[:1] in ("a", "A", "e", "E", "i", "I", "o", "O", "u", "U") else ""


# ------------------------------------------------------------ nested records (names)

def _word(a):
    return a["s"]


def _mon(a):
    if a.get("unseen"):
        return "it" if a.get("terse") else "something"
    return "the " + a["name"]


def _num(n1: int, n2, weapon: bool) -> str:
    s = ("%d" if n1 < 0 else "+%d") % n1
    if weapon:
        s += (",%d" if n2 < 0 else ",+%d") % n2
    return s


def _nameit(a, type_: str, extra: str) -> str:
    n = a["n"]
    look = a["look"]
    if "real" in a or "guess" in a:
        s = ("A %s " % type_) if n == 1 else ("%d %ss " % (n, type_))
        if "real" in a:
            s += "of %s%s(%s)" % (a["real"], extra, look)
        else:
            s += "called %s%s(%s)" % (a["guess"], extra, look)
        return s
    if n == 1:
        return "A%s %s %s" % (vowelstr(look), look, type_)
    return "%d %s %ss" % (n, look, type_)


def _item(a) -> str:
    """English of things.c inv_name()."""
    t = a["t"]
    n = a["n"]
    if t == "!":
        s = _nameit(a, "potion", "")
    elif t == "=":
        extra = (" [%s]" % _num(a["bonus"], 0, False)) if "bonus" in a else ""
        s = _nameit(a, "ring", extra)
    elif t == "/":
        extra = ""
        if "charges" in a:
            extra = (" [%d]" if a.get("terse") else " [%d charges]") % a["charges"]
        s = _nameit(a, a["kind"], extra)
    elif t == "?":
        s = "A scroll " if n == 1 else "%d scrolls " % n
        if "real" in a:
            s += "of %s" % a["real"]
        elif "guess" in a:
            s += "called %s" % a["guess"]
        else:
            s += "titled '%s'" % a["title"]
    elif t == ":":
        if "fruit" in a:
            f = a["fruit"]
            s = ("A%s %s" % (vowelstr(f), f)) if n == 1 else ("%d %ss" % (n, f))
        elif n == 1:
            s = "Some food"
        else:
            s = "%d rations of food" % n
    elif t == ")":
        sp = a["name"]
        s = ("%d " % n) if n > 1 else ("A%s " % vowelstr(sp))
        if "plus" in a:
            s += "%s %s" % (_num(a["plus"][0], a["plus"][1], True), sp)
        else:
            s += sp
        if n > 1:
            s += "s"
        if "label" in a:
            s += " called %s" % a["label"]
    elif t == "]":
        sp = a["name"]
        if "plus" in a:
            s = "%s %s [" % (_num(a["plus"], 0, False), sp)
            if not a.get("terse"):
                s += "protection "
            s += "%d]" % a["ac"]
        else:
            s = sp
        if "label" in a:
            s += " called %s" % a["label"]
    elif t == ",":
        s = "The Amulet of Yendor"
    elif t == "*":
        s = "%d Gold pieces" % a["gold"]
    else:
        s = "Something bizarre %s" % a.get("ch", "")
    for u in a.get("use", ()):
        s += {"worn": " (being worn)", "wield": " (weapon in hand)", "left": " (on left hand)",
              "right": " (on right hand)"}[u]
    if a["drop"] and "A" <= s[:1] <= "Z":
        s = s[0].lower() + s[1:]
    elif not a["drop"] and "a" <= s[:1] <= "z":
        s = s[0].upper() + s[1:]
    return s[:1023]


def _killer(a) -> str:
    sp = a["name"]
    return (("a%s " % vowelstr(sp)) if a["art"] else "") + sp


# ------------------------------------------------------------ fighting

H_NAMES = (" scored an excellent hit on ", " hit ", " have injured ", " swing and hit ",
           " scored an excellent hit on ", " hit ", " has injured ", " swings and hits ")
M_NAMES = (" miss", " swing and miss", " barely miss", " don't hit",
           " misses", " swings and misses", " barely misses", " doesn't hit")


def _prname(m, upper: bool) -> str:
    s = "you" if m is None else m
    if upper and s:
        s = s[0].upper() + s[1:]
    return s


def _hit(a) -> str:
    s = _prname(a["er"], True)
    if a["terse"]:
        return s + " hit"
    return s + H_NAMES[a["i"]] + _prname(a["ee"], False)


def _miss(a) -> str:
    s = _prname(a["er"], True) + M_NAMES[a["i"]]
    if not a["terse"]:
        s += " %s" % _prname(a["ee"], False)
    return s


def _thunk(a) -> str:
    w = a.get("weapon")
    return ("the %s hits " % w if w is not None else "you hit ") + a["mon"]


def _bounce(a) -> str:
    w = a.get("weapon")
    return ("the %s misses " % w if w is not None else "you missed ") + a["mon"]


def _defeated(a) -> str:
    if a["cont"]:
        return ".  Defeated " + a["mon"]
    return ("" if a["terse"] else "you have ") + "defeated " + a["mon"]


def _gaze(a) -> str:
    m = a["mon"]
    return m + ("'" if m != "it" else "") + "s gaze has confused you"


# ------------------------------------------------------------ other messages that need decisions

def _current(a) -> str:
    s = "" if a["terse"] else "you are %s (" % a["how"]
    s += "%s) %s" % (a["letter"], a["item"])
    if a.get("where"):
        s += " %s" % a["where"]
    return s


def _current_none(a) -> str:
    s = ("" if a["terse"] else "you are ") + "%s nothing" % a["how"]
    if a.get("where"):
        s += " %s" % a["where"]
    return s


def _getitem_prompt(a) -> str:
    s = "" if a["terse"] else "which object do you want to "
    s += a["purpose"]
    if a["terse"]:
        s += " what"
    return s + "? (* for list): "


def _disc_prompt(a) -> str:
    if a["terse"]:
        return "what type? (* for all)"
    return "for what type of object do you want a list? (* for all)"


def _disc_nothing(a) -> str:
    s = "Nothing" if a["terse"] else "Haven't discovered anything"
    if a["type"] != "*":
        s += " about any %ss" % {"!": "potion", "?": "scroll", "=": "ring", "/": "stick"}[a["type"]]
    return s


def _hold(a) -> str:
    n = a["n"]
    return "the monster" + ("s around you" if n > 1 else "") + " freeze" + ("s" if n == 1 else "")


def _zap_light(a) -> str:
    s = "the room is lit"
    if not a["terse"]:
        s += " by a shimmering %s light" % a["color"]
    return s


def _status(a) -> str:
    w = a["hpwidth"]
    return ("Level: %d  Gold: %-5d  Hp: %*d(%*d)  Str: %2d(%d)  Arm: %-2d  Exp: %d/%d  %s"
            % (a["level"], a["gold"], w, a["hp"], w, a["max_hp"], a["str"], a["max_str"],
               a["arm"], a["exp_level"], a["exp"], ("", "Hungry", "Weak", "Faint")[a["hunger"]]))


def _opt(a) -> str:
    v = a["v"]
    if a["kind"] in ("bool", "sf"):
        v = "True" if v else "False"
    elif a["kind"] == "inv":
        v = ("Overwrite", "Slow", "Clear")[v]
    return '%s ("%s"): %s' % (OPT_PROMPTS[a["name"]], a["name"], v)


OPT_PROMPTS = {
    "terse": "Terse output", "flush": "Flush typeahead during battle",
    "jump": "Show position only at end of run", "seefloor": "Show the lamp-illuminated floor",
    "passgo": "Follow turnings in passageways", "tombstone": "Print out tombstone when killed",
    "inven": "Inventory style", "name": "Name", "fruit": "Fruit", "file": "Save file",
}


def _expand_tabs(s: str, col: int = 0) -> str:
    out = []
    c = col
    for ch in s:
        if ch == "\t":
            n = 8 - (c % 8)
            out.append(" " * n)
            c += n
        else:
            out.append(ch)
            c += 1
    return "".join(out)


def _help_row(a) -> str:
    left, right = a["cols"]
    line = ""
    if left is not None:
        line = _expand_tabs(left, 0)[:80]
    if right is not None:
        line = (line.ljust(40)[:40] + _expand_tabs(right, 40))[:80]
    return line


RIP_ART = (
    "                       __________",
    "                      /          \\",
    "                     /    REST    \\",
    "                    /      IN      \\",
    "                   /     PEACE      \\",
    "                  /                  \\",
    "                  |                  |",
    "                  |                  |",
    "                  |   killed by a    |",
    "                  |                  |",
    "                  |       1980       |",
    "                 *|     *  *  *      | *",
    "         ________)/\\\\_//(\\/(/\\)/\\//\\/|_)_______",
)


def _center(s: str) -> int:
    return 28 - (len(s) + 1) // 2


def _put(line: str, x: int, s: str) -> str:
    line = line.ljust(80)
    return (line[:x] + s + line[x + len(s):])[:80]


def _rip_line(row: int, x, s):
    """A tombstone line with writing on it (row `row` of RIP_ART, s written at x; x None means centred)."""
    if x is None:
        x = _center(s)
    return _put(RIP_ART[row], x, s).rstrip()


def _rip_by(a) -> str:
    if a["art"]:
        return _put(RIP_ART[8], 33, a["n"]).rstrip()
    return _put(RIP_ART[8], 32, " ").rstrip()


def _killedby(a) -> str:
    k = a["killer"]
    s = "Killed by "
    if a["art"]:
        s += "a%s " % vowelstr(k)
    return s + "%s with %d gold" % (k, a["gold"])


WIN_BANNER = (
    "                                                               ",
    "  @   @               @   @           @          @@@  @     @  ",
    "  @   @               @@ @@           @           @   @     @  ",
    "  @   @  @@@  @   @   @ @ @  @@@   @@@@  @@@      @  @@@    @  ",
    "   @@@@ @   @ @   @   @   @     @ @   @ @   @     @   @     @  ",
    "      @ @   @ @   @   @   @  @@@@ @   @ @@@@@     @   @     @  ",
    "  @   @ @   @ @  @@   @   @ @   @ @   @ @         @   @  @     ",
    "   @@@   @@@   @@ @   @   @  @@@@  @@@@  @@@     @@@   @@   @  ",
    "                                                               ",
    "     Congratulations, you have made it to the light of day!    ",
    "",
    "You have joined the elite ranks of those who have escaped the",
    "Dungeons of Doom alive.  You journey home and sell all your loot at",
    "a great profit and are admitted to the Fighters' Guild.",
)

MYST = (
    "you are suddenly in a parallel dimension",
    "the light in here suddenly seems {color}",
    "you feel a sting in the side of your neck",
    "multi-colored lines swirl around you, then fade",
    "a {color} light flashes in your eyes",
    "a spike shoots past your ear!",
    "{color} sparks dance across your armor",
    "you suddenly feel very thirsty",
    "you feel time speed up suddenly",
    "time now seems to be going slower",
    "you pack turns {color}!",
)


CATALOG: dict = {
    # ---- names (nested in other messages) ----
    "w": _word,
    "lit": _word,
    "mon": _mon,
    "item": _item,
    "killer": _killer,
    "sep": ".  ",
    "blank": "",
    "press_space": "--Press space to continue--",
    "press_return": "[Press return to continue]",
    # ---- commands ----
    "pickup.nothing": _t("there is nothing here to pick up", "nothing here"),
    "fight.nomonster": _pre("I see ", "no monster there"),
    "again.none": "you haven't typed a command yet",
    "version": "version {release}. (mctesq was here)",
    "trapid": _pre("You have found ", "{trap}"),
    "trapid.none": _pre("You have found ", "no trap there"),
    "illegal": "illegal command '{ch}'",
    "search.door": "a secret door",
    "search.trap": _pre("you found ", "{trap}"),
    "help.prompt": "character you want help for (* for all): ",
    "help": "{key}{d}",
    "help.row": _help_row,
    "help.unknown": "unknown character '{ch}'",
    "what.prompt": "what do you want identified? ",
    "what": "'{ch}': {desc}",
    "stairs.nodown": "I see no way down",
    "stairs.up": "you feel a wrenching sensation in your gut",
    "stairs.blocked": "your way is magically blocked",
    "stairs.noup": "I see no way up",
    "levit": "You can't.  You're floating off the ground!",
    "call.food": "you can't call that anything",
    "call.known": "that has already been identified",
    "call.was": _pre("Was ", 'called "{name}"'),
    "call.prompt": _t("what do you want to call it? ", "call it: "),
    "current": _current,
    "current.none": _current_none,
    "move.again": "you can move again",
    "quit.really": "really quit?",
    "status": _status,
    # ---- moving, traps ----
    "move.stuck": "you are still stuck in the bear trap",
    "move.held": "you are being held",
    "trap.door": "you fell into a trap!",
    "trap.bear": "you are caught in a bear trap",
    "trap.sleep": "a strange white mist envelops you and you fall asleep",
    "trap.arrow.kill": "an arrow killed you",
    "trap.arrow.hit": "oh no! An arrow shot you",
    "trap.arrow.miss": "an arrow shoots past you",
    "trap.dart.miss": "a small dart whizzes by your ear and vanishes",
    "trap.dart.kill": "a poisoned dart killed you",
    "trap.dart.hit": "a small dart just hit you in the shoulder",
    "trap.rust": "a gush of water hits you on the head",
    "rust.vanish": "the rust vanishes instantly",
    "rust.weaker": _t("your armor appears to be weaker now. Oh my!", "your armor weakens"),
    "bizarre": "in some bizarre place ({y}, {x})",
    "connectivity": "warning, connectivity problem on this level",
    "gaze": _gaze,
    # ---- pack ----
    "pack.noroom": _t("there's no room in your pack", "no room"),
    "pack.dust": "the scroll turns to dust as you pick it up",
    "pack.now": lambda a: ("" if a["terse"] else "you now have ") + "%s (%s)" % (a["item"], a["letter"]),
    "pack.movedonto": _pre("you ", "moved onto {item}"),
    "pack.empty": "you aren't carrying anything",
    "pack.ranout": "you ran out",
    "inv.line": "{letter}) {item}",
    "inv.empty": _t("you are empty handed", "empty handed"),
    "inv.noappropriate": _t("you don't have anything appropriate", "nothing appropriate"),
    "inv.which": _t("which item do you wish to inventory: ", "item: "),
    "inv.notinpack": "'{ch}' not in pack",
    "getitem.prompt": _getitem_prompt,
    "getitem.invalid": "'{ch}' is not a valid item",
    "gold.found": _pre("you found ", "{n} gold pieces"),
    "drop.occupied": "there is something there already",
    "drop.done": "dropped {item}",
    "cursed": "you can't.  It appears to be cursed",
    "disc.prompt": _disc_prompt,
    "disc.notype": "Not a type",
    "disc.typeone": "Please type one of {types} (ESCAPE to quit)",
    "disc.nothing": _disc_nothing,
    "opt": _opt,
    # ---- equipment ----
    "wear.already": _t("you are already wearing some.  You'll have to take it off first",
                       "you are already wearing some"),
    "wear.cant": "you can't wear that",
    "wear.now": _pre("you are now ", "wearing {item}"),
    "takeoff.none": _t("you aren't wearing any armor", "not wearing armor"),
    "takeoff.done": lambda a: ("was" if a["terse"] else "you used to be")
    + " wearing %s) %s" % (a["letter"], a["item"]),
    "wield.armor": "you can't wield armor",
    "wield.now": _pre("you are now ", "wielding {item} ({letter})"),
    "inuse": _pre("That's already ", "in use"),
    "ring.notring": _t("it would be difficult to wrap that around a finger", "not a ring"),
    "ring.two": _t("you already have a ring on each hand", "wearing two"),
    "ring.on": _pre("you are now wearing ", "{item} ({letter})"),
    "ring.none": _t("you aren't wearing any rings", "no rings"),
    "ring.nosuch": "not wearing such a ring",
    "ring.off": "was wearing {item}({letter})",
    "ring.hand": _t("left hand or right hand? ", "left or right ring? "),
    "ring.lr": _t("please type L or R", "L or R"),
    "dir.prompt": _t("which direction? ", "direction: "),
    # ---- eating, growing, daemons ----
    "eat.inedible": _t("ugh, you would get ill if you ate that", "that's Inedible!"),
    "eat.fruit": "my, that was a yummy {fruit}",
    "eat.awful": "yuk, this food tastes awful",
    "eat.awful.halu": "bummer, this food tastes awful",
    "eat.good": "yum, that tasted good",
    "eat.good.halu": "oh, wow, that tasted good",
    "level.welcome": "welcome to level {n}",
    "haste.faint": "you faint from exhaustion",
    "call.prompt.t": "call it: ",
    "unconfuse": "you feel less confused now",
    "unconfuse.halu": "you feel less trippy now",
    "sight": "the veil of darkness lifts",
    "sight.halu": "far out!  Everything is all cosmic again",
    "nohaste": "you feel yourself slowing down",
    "hunger.faint": _pre("you feel too weak from lack of food.  ", "You faint"),
    "hunger.faint.halu": _pre("the munchies overpower your motor capabilities.  ", "You freak out"),
    "hunger.weak": "you are starting to feel weak",
    "hunger.weak.halu": "the munchies are interfering with your motor capabilites",
    "hunger.hungry": _t("you are starting to get hungry", "getting hungry"),
    "hunger.hungry.halu": _t("you are getting the munchies", "getting the munchies"),
    "comedown": "Everything looks SO boring now.",
    "land": "you float gently to the ground",
    "land.halu": "bummer!  You've hit the ground",
    # ---- fighting ----
    "xeroc": "wait!  That's a xeroc!",
    "xeroc.halu": "heavy!  That's a nasty critter!",
    "fight.hands": "your hands stop glowing {color}",
    "fight.confused": "{mon} appears confused",
    "fight.frozen": lambda a: "you are frozen" + ("" if a["terse"] else " by the %s" % a["mon"]),
    "bite.weaker": _t("you feel a bite in your leg and now feel weaker", "a bite has weakened you"),
    "bite.sust": _t("a bite momentarily weakens you", "bite has no effect"),
    "fight.drain": "you suddenly feel weaker",
    "fight.purse": "your purse feels lighter",
    "fight.stole": "she stole {item}!",
    "hit": _hit,
    "miss": _miss,
    "thunk": _thunk,
    "bounce": _bounce,
    "defeated": _defeated,
    "fall.vanish": "the {name} vanishes as it hits the ground",
    # ---- potions ----
    "quaff.bad": _t("yuk! Why would you want to drink that?", "that's undrinkable"),
    "pot.poison.sust": "you feel momentarily sick",
    "pot.poison": "you feel very sick now",
    "pot.heal": "you begin to feel better",
    "pot.strength": "you feel stronger, now.  What bulging muscles!",
    "pot.nothing": "you have a strange feeling for a moment, then it passes",
    "pot.nothing.halu": "you have a normal feeling for a moment, then it passes",
    "pot.magic": "You sense the presence of magic on this level.--More--",
    "pot.seeinvis": "this potion tastes like {fruit} juice",
    "pot.raise": "you suddenly feel much more skillful",
    "pot.xheal": "you begin to feel much better",
    "pot.haste": "you feel yourself moving much faster",
    "pot.restore": "hey, this tastes great.  It make you feel warm all over",
    "pot.confuse": "wait, what's going on here. Huh? What? Who?",
    "pot.confuse.halu": "what a tripy feeling!",
    "pot.lsd": "Oh, wow!  Everything seems so cosmic!",
    "pot.lsd.halu": "Oh, wow!  Everything seems so cosmic!",
    "pot.blind": "a cloak of darkness falls around you",
    "pot.blind.halu": "oh, bummer!  Everything is dark!  Help!",
    "pot.levit": "you start to float in the air",
    "pot.levit.halu": "oh, wow!  You're floating in the air!",
    # ---- scrolls ----
    "read.bad": _t("there is nothing on it to read", "nothing to read"),
    "scr.confuse": "your hands begin to glow {color}",
    "scr.enchant_armor": "your armor glows {color} for a moment",
    "scr.hold": _hold,
    "scr.loss": "you feel a strange sense of loss",
    "scr.sleep": "you fall asleep",
    "scr.create.none": "you hear a faint cry of anguish in the distance",
    "scr.identify": "this scroll is an {name} scroll",
    "scr.map": "oh, now this scroll has a map on it",
    "scr.food": "Your nose tingles and you smell food.--More--",
    "scr.food.none": "your nose tingles",
    "scr.enchant_weapon": "your {name} glows {color} for a moment",
    "scr.scare": "you hear maniacal laughter in the distance",
    "scr.remove": "you feel as if somebody is watching over you",
    "scr.remove.halu": "you feel in touch with the Universal Onenes",
    "scr.aggr": "you hear a high pitched humming noise",
    "scr.protect": "your armor is covered by a shimmering {color} shield",
    "ident.empty": "you don't have anything in your pack to identify",
    "ident.must": "you must identify something",
    "ident.musttype": "you must identify a {type}",
    # ---- wands ----
    "zap.bad": "you can't zap with that!",
    "zap.nothing": "nothing happens",
    "zap.light.corridor": "the corridor glows and then fades",
    "zap.light.room": _zap_light,
    "zap.drain.weak": "you are too weak to use it",
    "zap.drain.none": "you have a tingling feeling",
    "zap.missile.vanish": _t("the missle vanishes with a puff of smoke", "missle vanishes"),
    "bolt.bounce": "the {name} bounces",
    "bolt.dragon": _t("the flame bounces off the dragon", "the flame bounces"),
    "bolt.miss.t": "{name} misses",
    "bolt.miss": "the {name} whizzes past {mon}",
    "bolt.hit": _t("you are hit by the {name}", "the {name} hits"),
    "bolt.byyou": "the {name} whizzes by you",
    # ---- saving ----
    "save.prompt": "save file ({file})? ",
    "save.yn": "please answer Y or N",
    "save.filename": "file name: ",
    "save.nofile": "No such file or directory",
    # ---- the end ----
    "rip.art": lambda a: RIP_ART[a["i"]],
    "rip.tomb.name": lambda a: _rip_line(6, None, a["name"]),
    "rip.tomb.gold": lambda a: _rip_line(7, None, "%d Au" % a["gold"]),
    "rip.tomb.by": _rip_by,
    "rip.tomb.killer": lambda a: _rip_line(9, None, a["killer"]),
    "rip.killedby": _killedby,
    "rip.quit": "You quit with {gold} gold pieces",
    "win.banner": lambda a: WIN_BANNER[a["i"]],
    "win.header": "   Worth  Item",
    "win.item": "{letter}) {worth:5d}  {item}",
    "win.gold": "   {gold:5d}  Gold Pieces          ",
}

for _k, _s in enumerate(MYST):
    CATALOG["trap.myst.%d" % _k] = _s


def render_en(mid: str, args: dict) -> str:
    """Render the English for an id (arguments can be Txt, str, int, ...; used inside core)."""
    tpl = CATALOG[mid]
    if callable(tpl):
        return tpl(args)
    return tpl.format(**args)
