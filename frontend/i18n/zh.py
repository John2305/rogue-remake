"""The Simplified Chinese language pack.

- Proper names (monsters, real item names, colours, stones, woods, metals, traps, options, help, ...) all come from the
  tables in docs/i18n-glossary.md (read at start-up; editing that table changes them everywhere). Words missing from
  the table fall back to English.
- MESSAGES: message id -> template (a str.format string, or a function f(a): a is the argument dict, nested records
  already rendered in Chinese, a["_rec"] the raw record). Ids match the English template table core/msgcat.py one to
  one; ids missing here fall back to English.
- Chinese has no English plurals, articles or capitalisation; quantities use measure words ("3 瓶治疗药水").
- Random syllable titles of scrolls, names the player gives, the character name and save file names are shown as is.
"""

from __future__ import annotations

import os
import re
import unicodedata

FONT = "cjk"
SPLIT_WHOLE = True          # a part split by the original's line splitting: the whole Chinese text is shown at the first half

from ..paths import frozen, repo_file

# From source: the repository's docs/i18n-glossary.md (edits take effect at once); packaged: _internal\docs\i18n-glossary.md (copied by the packaging)
GLOSSARY_PATH = repo_file("docs", "i18n-glossary.md")
# The table read must contain at least these categories, otherwise it counts as not read (so a broken table does not
# silently fall back to English)
REQUIRED_CATS = ("monster", "weapon", "armor", "potion", "scroll", "ring", "stick", "color", "stone")


class GlossaryError(RuntimeError):
    """The glossary cannot be read or is incomplete."""


# ------------------------------------------------------------ word lists (docs/i18n-glossary.md)

def load_glossary(path: str = GLOSSARY_PATH) -> dict:
    """Read the glossary: category code in brackets at the end of each heading -> {English: Chinese}. Raises
    GlossaryError when it cannot be read / a category is missing."""
    out: dict = {}
    cat = None
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError as e:
        raise GlossaryError("cannot read the glossary %s: %s" % (path, e)) from e
    head = re.compile(r"^#{2,4}\s.*（([a-z_]+)）\s*$")
    for line in lines:
        m = head.match(line.strip())
        if m:
            cat = m.group(1)
            out.setdefault(cat, {})
            continue
        if cat is None or not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 2:
            continue
        en, zh = cells[0], cells[1]
        if not (en.startswith("`") and en.endswith("`")):
            continue                    # header and separator rows
        en = en[1:-1]
        if zh:
            out[cat][en] = zh
    missing = [c for c in REQUIRED_CATS if not out.get(c)]
    if missing:
        raise GlossaryError("the glossary %s lacks these categories: %s" % (path, ", ".join(missing)))
    return out


def _log_glossary_error(exc: BaseException) -> None:
    """Packaged build: when the table cannot be read, write it into error.log (start as usual with proper names in
    English), no dialog, no crash."""
    try:
        from ..app import write_crash_log
        write_crash_log(exc)
    except Exception:
        pass


def _initial_glossary() -> dict:
    """From source a missing table raises right away (importing the Chinese pack fails); the packaged build writes
    error.log and continues with an empty table."""
    try:
        return load_glossary()
    except GlossaryError as e:
        if not frozen():
            raise
        _log_glossary_error(e)
        return {}


GLOSS = _initial_glossary()


def W(cat: str, en: str) -> str:
    return GLOSS.get(cat, {}).get(en, en)


def width(s: str) -> int:
    """Display width (terminal cells): full width 2, everything else 1."""
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in s)


def pad(s: str, w: int) -> str:
    return s + " " * max(0, w - width(s))


def cut(s: str, w: int) -> str:
    out, n = [], 0
    for c in s:
        k = width(c)
        if n + k > w:
            break
        out.append(c)
        n += k
    return "".join(out)


# ------------------------------------------------------------ names

def _word(a):
    return W(a["c"], a["s"])


def _mon(a):
    if a.get("unseen"):
        return "它" if a.get("terse") else "某个东西"
    return a["name"]


def _num(n: int) -> str:
    return "%+d" % n


def _named(a, noun: str, measure: str, extra: str = "") -> str:
    look = a["look"]
    if "real" in a:
        s = "%s%s%s（%s）" % (a["real"], noun, extra, look)
    elif "guess" in a:
        s = "名为“%s”的%s%s（%s）" % (a["guess"], noun, extra, look)
    else:
        s = "%s%s" % (look, noun)
    if a["n"] > 1:
        s = "%d %s%s" % (a["n"], measure, s)
    return s


USE_ZH = {"worn": "being worn", "wield": "weapon in hand", "left": "on left hand",
          "right": "on right hand"}


def _item(a) -> str:
    """Item names (the Chinese wording of things.c inv_name)."""
    t = a["t"]
    n = a["n"]
    if t == "!":
        s = _named(a, "药水", "瓶")
    elif t == "=":
        extra = (" [%s]" % _num(a["bonus"])) if "bonus" in a else ""
        s = _named(a, "戒指", "枚", extra)
    elif t == "/":
        extra = (" [%d 次]" % a["charges"]) if "charges" in a else ""
        s = _named(a, W("kind", a["kind"]), "根", extra)
    elif t == "?":
        if "real" in a:
            s = "%s卷轴" % a["real"]
        elif "guess" in a:
            s = "名为“%s”的卷轴" % a["guess"]
        else:
            s = "卷轴“%s”" % a["title"]
        if n > 1:
            s = "%d 张%s" % (n, s)
    elif t == ":":
        if "fruit" in a:
            s = a["fruit"] if n == 1 else "%d 个%s" % (n, a["fruit"])
        else:
            s = "一份口粮" if n == 1 else "%d 份口粮" % n
    elif t == ")":
        raw = a["_rec"].args["name"].args["s"]
        name = a["name"]
        if "plus" in a:
            name = "%s,%s %s" % (_num(a["plus"][0]), _num(a["plus"][1]), name)
        s = name if n == 1 else "%d %s %s" % (n, W("measure", raw), name)
        if "label" in a:
            s += "（名为“%s”）" % a["label"]
    elif t == "]":
        s = a["name"]
        if "plus" in a:
            s = "%s %s [%s%d]" % (_num(a["plus"]), s, "" if a.get("terse") else "防护 ", a["ac"])
        if "label" in a:
            s += "（名为“%s”）" % a["label"]
    elif t == ",":
        s = W("ident", "the Amulet of Yendor")
    elif t == "*":
        s = "%d 枚金币" % a["gold"]
    else:
        s = "怪东西 %s" % a.get("ch", "")
    for u in a.get("use", ()):
        s += "（%s）" % W("use", USE_ZH[u])
    return s


def _killer(a) -> str:
    return a["name"]


# ------------------------------------------------------------ fighting

def _who(m) -> str:
    return "你" if m is None else m


HIT_ME = ("你重重地击中了{ee}", "你击中了{ee}", "你打伤了{ee}", "你挥击命中{ee}")
HIT_YOU = ("{er}重重地击中了你", "{er}击中了你", "{er}打伤了你", "{er}挥击命中了你")
MISS_ME = ("你没打中{ee}", "你挥空了，没打中{ee}", "你差一点打中{ee}", "你没能击中{ee}")
MISS_YOU = ("{er}没打中你", "{er}挥空了", "{er}差一点打中你", "{er}没能击中你")


def _hit(a) -> str:
    er, ee = _who(a["er"]), _who(a["ee"])
    if a["terse"]:
        return "%s命中" % er
    i = a["i"]
    tpl = HIT_YOU[i - 4] if i >= 4 else HIT_ME[i]
    return tpl.format(er=er, ee=ee)


def _miss(a) -> str:
    er, ee = _who(a["er"]), _who(a["ee"])
    i = a["i"]
    if a["terse"]:
        return "%s没打中" % er
    tpl = MISS_YOU[i - 4] if i >= 4 else MISS_ME[i]
    return tpl.format(er=er, ee=ee)


def _thunk(a) -> str:
    w = a.get("weapon")
    return ("%s击中了%s" % (w, a["mon"])) if w is not None else "你击中了%s" % a["mon"]


def _bounce(a) -> str:
    w = a.get("weapon")
    return ("%s没有击中%s" % (w, a["mon"])) if w is not None else "你没打中%s" % a["mon"]


def _defeated(a) -> str:
    if a["cont"]:
        return "。你打败了%s" % a["mon"]
    return "你打败了%s" % a["mon"]


# ------------------------------------------------------------ other messages that need decisions

WHERE = {"on left hand": "左手", "(L)": "左手", "on right hand": "右手", "(R)": "右手"}


def _current(a) -> str:
    where = WHERE.get(a.get("where") or "")
    if a["terse"]:
        s = "%s) %s" % (a["letter"], a["item"])
        return s + ("（%s）" % where if where else "")
    if where:
        return "你%s戴着 %s) %s" % (where, a["letter"], a["item"])
    verb = "手持" if a["how"] == "wielding" else "穿着"
    return "你正%s %s) %s" % (verb, a["letter"], a["item"])


def _current_none(a) -> str:
    where = WHERE.get(a.get("where") or "")
    if where:
        return "你%s什么也没戴" % where
    return "你手里什么也没拿" if a["how"] == "wielding" else "你什么也没穿"


def _getitem_prompt(a) -> str:
    return "你要%s哪一样？（按 * 列出）" % a["purpose"]


def _disc_nothing(a) -> str:
    kind = {"!": "药水", "?": "卷轴", "=": "戒指", "/": "魔杖"}.get(a["type"])
    if kind is None:
        return "还没有发现任何东西"
    return "还没有发现任何%s" % kind


def _hold(a) -> str:
    return "你周围的怪物都定住了" if a["n"] > 1 else "那只怪物定住了"


def _zap_light(a) -> str:
    if a["terse"] or a.get("color") is None:
        return "房间亮了起来"
    return "房间被一道闪烁的%s光芒照亮了" % a["color"]


HUNGER = ("", "Hungry", "Weak", "Faint")


def _status_vals(a, hunger: str, one_str: bool = False) -> str:
    h = W("status", hunger) if hunger else ""
    if one_str:          # the status line shows a single strength number (the strength in effect now)
        return ("第 %d 层  金币 %d  生命 %d(%d)  力量 %d  护甲 %d  经验 %d/%d  %s"
                % (a["level"], a["gold"], a["hp"], a["max_hp"], a["str"], a["arm"],
                   a["exp_level"], a["exp"], h)).rstrip()
    return ("第 %d 层  金币 %d  生命 %d(%d)  力量 %d(%d)  护甲 %d  经验 %d/%d  %s"
            % (a["level"], a["gold"], a["hp"], a["max_hp"], a["str"], a["max_str"], a["arm"],
               a["exp_level"], a["exp"], h)).rstrip()


def _status_msg(a) -> str:
    return _status_vals(a, HUNGER[a["hunger"]])


def _status_line(a) -> str:
    if not a["text"].strip():
        return ""
    return _status_vals(a, a["hunger"], one_str=True)


OPT_PROMPTS = {
    "terse": "Terse output", "flush": "Flush typeahead during battle",
    "jump": "Show position only at end of run", "seefloor": "Show the lamp-illuminated floor",
    "passgo": "Follow turnings in passageways", "tombstone": "Print out tombstone when killed",
    "inven": "Inventory style", "name": "Name", "fruit": "Fruit", "file": "Save file",
}


def _opt(a) -> str:
    v = a["v"]
    if a["kind"] in ("bool", "sf"):
        v = W("option", "True" if v else "False")
    elif a["kind"] == "inv":
        v = W("option", ("Overwrite", "Slow", "Clear")[v])
    elif a["name"] == "fruit":
        v = W("fruit", v)
    return "%s（%s）：%s" % (W("option", OPT_PROMPTS[a["name"]]), a["name"], v)


def _help_desc(key: str, d: str) -> str:
    """One help line: key + description. d is the original description (with a tab; <dir> before the tab)."""
    before, _, after = d.partition("\t")
    zh = W("help", after)
    zh = zh.replace("<dir>", "<方向>")
    pre = "<方向>" if before == "<dir>" else before
    return key + pre, zh


def _expand(left: str, zh: str, col: int) -> str:
    """Lay out "key\\tdescription" with 8-cell tabs (widths counted in display cells)."""
    w = col + width(left)
    n = 8 - (w % 8)
    return left + " " * n + zh


def _help(a) -> str:
    left, zh = _help_desc(a["key"], a["_rec"].args["d"])
    return _expand(left, zh, 0)


def _help_row(a) -> str:
    cols = a["_rec"].args["cols"]
    out = ""
    if cols[0] is not None:
        left, zh = _help_desc(cols[0].args["key"], cols[0].args["d"])
        out = cut(_expand(left, zh, 0), 39)
    if cols[1] is not None:
        left, zh = _help_desc(cols[1].args["key"], cols[1].args["d"])
        out = pad(out, 40) + _expand(left, zh, 40)
    return out


# ---- the end screen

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


def _stone(row: int, s: str) -> str:
    """Write s in the middle of the tombstone face on row `row` (index into RIP_ART) (the face is columns 19..36, 18
    cells wide)."""
    s = cut(s, 18)
    w = width(s)
    left = (18 - w) // 2
    line = RIP_ART[row]
    return line[:19] + " " * left + s + " " * (18 - w - left) + line[37:]


def _rip_art(a) -> str:
    i = a["i"]
    if i == 2:
        return "                     /            \\"
    if i == 3:
        return "                    /     安  息     \\"
    if i == 4:
        return "                   /                  \\"
    if i == 8:
        return _stone(8, "死于")
    return RIP_ART[i]


WIN_TEXT = {
    9: "            恭喜你！你终于重见天日了！",
    11: "你跻身于活着逃出末日地牢的精英之列。",
    12: "你回到家乡，把一路的战利品卖了个好价钱，",
    13: "并获准加入了战士公会。",
}


def _win_banner(a) -> str:
    from core import MESSAGE_CATALOG          # the big dot-matrix letters of the victory screen (a picture) stay as they are
    return WIN_TEXT.get(a["i"], MESSAGE_CATALOG["win.banner"](a))


def _score_line(a) -> str:
    s = "%2d %5d %s：%s，第 %d 层" % (a["rank"], a["score"], a["name"], a["reason"], a["level"])
    if a["flags"] in (0, 3):
        s += "，死于%s" % a["killer"]
    return s + "。"


# ------------------------------------------------------------ messages

MESSAGES: dict = {
    # ---- names ----
    "w": _word,
    "lit": lambda a: a["s"],
    "mon": _mon,
    "item": _item,
    "killer": _killer,
    "sep": "。",
    "blank": "",
    "press_space": "——按空格键继续——",
    "press_return": "【按回车键继续】",
    # ---- commands ----
    "pickup.nothing": "这里没有可以拾取的东西",
    "fight.nomonster": "那里没有怪物",
    "again.none": "你还没有输入过命令",
    "version": "版本 {release}（mctesq 到此一游）",
    "trapid": "你发现了{trap}",
    "trapid.none": "那里没有陷阱",
    "illegal": "非法命令「{ch}」",
    "search.door": "一扇暗门",
    "search.trap": "你发现了{trap}",
    "help.prompt": "你想查看哪个按键的说明？（* 显示全部）",
    "help": _help,
    "help.row": _help_row,
    "help.unknown": "未知字符「{ch}」",
    "what.prompt": "你想辨认哪个字符？",
    "what": "「{ch}」：{desc}",
    "stairs.nodown": "这里没有往下的路",
    "stairs.up": "你感到胃里一阵翻搅",
    "stairs.blocked": "一股魔力挡住了你的去路",
    "stairs.noup": "这里没有往上的路",
    "levit": "不行，你正飘在半空中！",
    "call.food": "这东西不能起名",
    "call.known": "这个已经鉴定过了",
    "call.was": "原来的名字是“{name}”",
    "call.prompt": "给它起个名字：",
    "current": _current,
    "current.none": _current_none,
    "move.again": "你又能动了",
    "quit.really": "真的要退出吗？",
    "status": _status_msg,
    "status.line": _status_line,
    # ---- moving, traps ----
    "move.stuck": "你仍被捕兽夹夹着",
    "move.held": "你被缠住了",
    "trap.door": "你掉进了活板门！",
    "trap.bear": "你被捕兽夹夹住了",
    "trap.sleep": "一团奇怪的白雾笼罩了你，你睡着了",
    "trap.arrow.kill": "一支箭射死了你",
    "trap.arrow.hit": "糟了！你被一支箭射中了",
    "trap.arrow.miss": "一支箭从你身边飞过",
    "trap.dart.miss": "一支小飞镖擦着你的耳朵飞过，消失了",
    "trap.dart.kill": "一支毒镖要了你的命",
    "trap.dart.hit": "一支小飞镖扎中了你的肩膀",
    "trap.rust": "一股水流浇在你头上",
    "rust.vanish": "锈迹瞬间消失了",
    "rust.weaker": "你的护甲好像变弱了。天哪！",
    "bizarre": "身处一个怪异的地方（{y}, {x}）",
    "connectivity": "警告：这一层的连通性有问题",
    "gaze": "{mon}的凝视让你陷入了混乱",
    "trap.myst.0": "你突然进入了一个平行世界",
    "trap.myst.1": "这里的光线突然变得{color}",
    "trap.myst.2": "你感到脖子一侧被叮了一下",
    "trap.myst.3": "五颜六色的线条在你周围盘旋，随后渐渐消失",
    "trap.myst.4": "一道{color}的光在你眼前一闪",
    "trap.myst.5": "一根尖刺从你耳边飞过！",
    "trap.myst.6": "{color}的火花在你的护甲上跳动",
    "trap.myst.7": "你突然觉得非常口渴",
    "trap.myst.8": "你觉得时间突然变快了",
    "trap.myst.9": "时间好像变慢了",
    "trap.myst.10": "你的背包变成了{color}！",
    # ---- pack ----
    "pack.noroom": "背包里没地方了",
    "pack.dust": "你一拿起卷轴，它就化成了灰",
    "pack.now": lambda a: "你得到了 %s（%s）" % (a["item"], a["letter"]),
    "pack.movedonto": "你走到了 {item} 上",
    "pack.empty": "你什么也没带",
    "pack.ranout": "你已经用完了",
    "inv.line": "{letter}) {item}",
    "inv.empty": "你两手空空",
    "inv.noappropriate": "你没有合适的东西",
    "inv.which": "你要查看哪一件物品：",
    "inv.notinpack": "背包里没有「{ch}」",
    "getitem.prompt": _getitem_prompt,
    "getitem.invalid": "「{ch}」不是有效的物品",
    "gold.found": "你找到了 {n} 枚金币",
    "drop.occupied": "那里已经有东西了",
    "drop.done": "丢下了 {item}",
    "cursed": "不行，它好像被诅咒了",
    "disc.prompt": "你想查看哪一类物品的清单？（* 显示全部）",
    "disc.notype": "不是物品类别",
    "disc.typeone": "请输入 {types} 之一（ESC 退出）",
    "disc.nothing": _disc_nothing,
    "opt": _opt,
    # ---- equipment ----
    "wear.already": "你已经穿着一件了，得先脱下来",
    "wear.cant": "你穿不了那个",
    "wear.now": "你穿上了 {item}",
    "takeoff.none": "你没穿护甲",
    "takeoff.done": "你脱下了 {letter}) {item}",
    "wield.armor": "护甲不能拿来当武器",
    "wield.now": "你现在手持 {item}（{letter}）",
    "inuse": "那件已经在用了",
    "ring.notring": "那东西可没法套在手指上",
    "ring.two": "你两只手上都已经戴着戒指了",
    "ring.on": "你戴上了 {item}（{letter}）",
    "ring.none": "你没戴戒指",
    "ring.nosuch": "没有戴那样的戒指",
    "ring.off": "你摘下了 {item}（{letter}）",
    "ring.hand": "戴在左手还是右手？（L / R）",
    "ring.lr": "请输入 L 或 R",
    "dir.prompt": "朝哪个方向？",
    # ---- eating, growing, daemons ----
    "eat.inedible": "呃，吃了那个你会生病的",
    "eat.fruit": "嗯，这个{fruit}真好吃",
    "eat.awful": "呸，这东西难吃死了",
    "eat.awful.halu": "真扫兴，这东西难吃死了",
    "eat.good": "嗯，味道不错",
    "eat.good.halu": "哇哦，味道不错",
    "level.welcome": "欢迎升到 {n} 级",
    "haste.faint": "你累得昏了过去",
    "unconfuse": "你的头脑清醒了一些",
    "unconfuse.halu": "你不再那么飘飘欲仙了",
    "sight": "黑暗的帷幕揭开了",
    "sight.halu": "太棒了！一切又变得那么宇宙了",
    "nohaste": "你感觉自己慢了下来",
    "hunger.faint": "你饿得没有力气，晕了过去",
    "hunger.faint.halu": "饿劲儿压垮了你的运动神经，你崩溃了",
    "hunger.weak": "你饿得开始发慌了",
    "hunger.weak.halu": "饿劲儿开始干扰你的运动神经",
    "hunger.hungry": "你开始觉得饿了",
    "hunger.hungry.halu": "你开始嘴馋了",
    "comedown": "一切看起来都好无聊。",
    "land": "你轻轻地落回了地面",
    "land.halu": "真扫兴！你摔在了地上",
    # ---- fighting ----
    "xeroc": "等等！那是一只拟态怪！",
    "xeroc.halu": "哇！好一只凶恶的家伙！",
    "fight.hands": "你的双手不再发出{color}的光",
    "fight.confused": "{mon}看起来陷入了混乱",
    "fight.frozen": "你被{mon}冻住了",
    "bite.weaker": "你的腿被咬了一口，感觉虚弱了",
    "bite.sust": "被咬了一口，你一时感到虚弱",
    "fight.drain": "你突然感到虚弱",
    "fight.purse": "你的钱袋变轻了",
    "fight.stole": "她偷走了 {item}！",
    "hit": _hit,
    "miss": _miss,
    "thunk": _thunk,
    "bounce": _bounce,
    "defeated": _defeated,
    "fall.vanish": "{name}一落地就消失了",
    # ---- potions ----
    "quaff.bad": "呸！你为什么要喝那个？",
    "pot.poison.sust": "你一时感到恶心",
    "pot.poison": "你感到非常难受",
    "pot.heal": "你开始觉得好些了",
    "pot.strength": "你觉得更强壮了。好结实的肌肉！",
    "pot.nothing": "你有一阵奇怪的感觉，随后就过去了",
    "pot.nothing.halu": "你有一阵正常的感觉，随后就过去了",
    "pot.magic": "你感觉到这一层有魔法存在。——更多——",
    "pot.seeinvis": "这瓶药水尝起来像{fruit}汁",
    "pot.raise": "你突然觉得自己的本领大有长进",
    "pot.xheal": "你开始觉得好多了",
    "pot.haste": "你觉得自己的动作快多了",
    "pot.restore": "嘿，味道好极了，让你浑身暖洋洋的",
    "pot.confuse": "等等，这是怎么回事？啊？什么？谁？",
    "pot.confuse.halu": "好一阵飘飘欲仙！",
    "pot.lsd": "哇哦！一切都显得那么宇宙！",
    "pot.lsd.halu": "哇哦！一切都显得那么宇宙！",
    "pot.blind": "一团黑暗笼罩了你",
    "pot.blind.halu": "真扫兴！一切都黑了！救命！",
    "pot.levit": "你开始在空中飘浮",
    "pot.levit.halu": "哇哦！你飘到空中了！",
    # ---- scrolls ----
    "read.bad": "上面没有可读的东西",
    "scr.confuse": "你的双手开始发出{color}的光",
    "scr.enchant_armor": "你的护甲泛起了一阵{color}的光",
    "scr.hold": _hold,
    "scr.loss": "你感到一种莫名的失落",
    "scr.sleep": "你睡着了",
    "scr.create.none": "你听见远处传来一声微弱的哀号",
    "scr.identify": "这是一张{name}卷轴",
    "scr.map": "哦，这张卷轴上有一幅地图",
    "scr.food": "你的鼻子一阵发痒，闻到了食物的味道。——更多——",
    "scr.food.none": "你的鼻子一阵发痒",
    "scr.enchant_weapon": "你的{name}泛起了一阵{color}的光",
    "scr.scare": "你听见远处传来疯狂的笑声",
    "scr.remove": "你觉得好像有人在守护着你",
    "scr.remove.halu": "你感到与宇宙合而为一",
    "scr.aggr": "你听见一阵尖锐的蜂鸣声",
    "scr.protect": "你的护甲被一层闪烁的{color}护罩笼罩了",
    "ident.empty": "你的背包里没有可以鉴定的东西",
    "ident.must": "你必须鉴定一件物品",
    "ident.musttype": "你必须鉴定一件{type}",
    # ---- wands ----
    "zap.bad": "那东西没法挥动！",
    "zap.nothing": "什么也没有发生",
    "zap.light.corridor": "通道亮了一下，又暗了下去",
    "zap.light.room": _zap_light,
    "zap.drain.weak": "你太虚弱了，用不了它",
    "zap.drain.none": "你有一种刺痛的感觉",
    "zap.missile.vanish": "飞弹化作一缕青烟消失了",
    "bolt.bounce": "{name}反弹了回来",
    "bolt.dragon": "火焰被龙反弹了回来",
    "bolt.miss.t": "{name}没打中",
    "bolt.miss": "{name}从{mon}身边呼啸而过",
    "bolt.hit": "你被{name}击中了",
    "bolt.byyou": "{name}从你身边呼啸而过",
    # ---- saving ----
    "save.prompt": "存到文件 {file} 吗？（y / n）",
    "save.yn": "请回答 Y 或 N",
    "save.filename": "文件名：",
    "save.nofile": "没有这个文件或目录",
    "fe.save.exists": "文件已存在。要覆盖吗？（y / n）",
    "fe.save.answer_yn": "请回答 Y 或 N",
    # ---- the end ----
    "rip.art": _rip_art,
    "rip.tomb.name": lambda a: _stone(6, a["name"]),
    "rip.tomb.gold": lambda a: _stone(7, "%d 金币" % a["gold"]),
    "rip.tomb.by": lambda a: _stone(8, "死于"),
    "rip.tomb.killer": lambda a: _stone(9, a["killer"]),
    "rip.killedby": "死于{killer}，身上有 {gold} 枚金币",
    "rip.quit": "你带着 {gold} 枚金币退出了游戏",
    "win.banner": _win_banner,
    "win.header": "   价值  物品",
    "win.item": "{letter}) {worth:5d}  {item}",
    "win.gold": "   {gold:5d}  金币",
    # ---- score list (frontend) ----
    "score.line": _score_line,
    "score.title": "得分前十名：",
    "score.header": "   得分 名字",
    "score.empty": "（还没有记录）",
    "score.reason": lambda a: W("status", ("killed", "quit", "A total winner",
                                           "killed with Amulet")[a["flags"]]),
}


_CJK = "\u4e00-\u9fff"
_CJKP = "\u3000-\u303f\uff00-\uffef\u2014\u2018\u2019\u201c\u201d"
_SP_IN = re.compile(r"(?<=[%s%s]) (?=[%s%s])" % (_CJK, _CJKP, _CJK, _CJKP))
_SP_L = re.compile(r"([%s])([A-Za-z0-9+\-\[])" % _CJK)
_SP_R = re.compile(r"([A-Za-z0-9\]\)])([%s])" % _CJK)


def spacing(s: str) -> str:
    """Chinese typesetting: no (single) spaces between CJK characters; one space between CJK and Latin letters or
    digits. Two or more spaces in a row are an intended separator (e.g. between the parts of the status line) and are
    kept."""
    s = _SP_IN.sub("", s)
    s = _SP_L.sub(r"\1 \2", s)
    return _SP_R.sub(r"\1 \2", s)


def capitalize(s: str, cap: bool) -> str:
    """Chinese has no capitalisation; here the spaces between CJK and Latin letters are handled for a whole message."""
    return spacing(s)


def join(parts) -> str:
    return "".join(parts)


# ------------------------------------------------------------ the frontend's interface text

UI = {
    "title.name": "ROGUE",
    "title.subtitle": "探索末日地牢",
    "title.new": "新游戏",
    "title.load": "读取存档",
    "title.scores": "排行榜",
    "title.language": "语言：{lang}",
    "title.quit": "退出",
    "title.version": "Rogue 5.4.4（rogueforge 09/05/07）像素复刻版",
    "title.no_saves": "没有存档。",
    "title.load_failed": "无法读取 {name}（{err}）。",
    "load.title": "读取存档",
    "load.keys": "j / k 或方向键：选择    回车：读取    Esc：返回",
    "more": "——更多——",
    "equip.weapon": "武器：",
    "equip.armor": "护甲：",
    "equip.left": "左手：",
    "equip.right": "右手：",
    "equip.none": "（无）",
    "settings.language": "语言（{key} 切换）：{lang}",
    "settings.language.nokey": "语言：{lang}",
    "end.continue": "【按空格键继续】",
    "end.saved": "已存档到 {path}",
    "end.autosaved": "游戏关闭，已自动存档到 {path}",
    "end.anomaly": "游戏因内部错误而中止（见日志）。",
    "score.title": "{what}前{num}名：",
    "score.header": "   得分 名字",
    "score.empty": "（还没有记录）",
}


def _heading(a):
    from frontend.i18n import ui
    return ui(a["key"])


# Interface text for keys, buttons, mouse, menus and settings (ui_zh.py)
from .ui_zh import MESSAGES3 as _M3, UI3 as _UI3  # noqa: E402

UI.update(_UI3)
MESSAGES.update(_M3)
MESSAGES["fe.heading"] = _heading
