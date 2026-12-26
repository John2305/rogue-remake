"""Chinese interface text for keys, buttons, mouse, menus and settings. zh.py merges it into UI."""

LANGUAGE_NAME = "简体中文"           # the language's own name (language lists, settings)
KIND_NOUNS = ("药水", "卷轴", "戒指", "魔杖", "法杖")     # nouns following a kind name in Chinese item names
NOTE_JOIN = "："                     # joins an older save's display name and its note

FN = {
    "up": "向上", "down": "向下", "left": "向左", "right": "向右", "upleft": "向左上",
    "upright": "向右上", "downleft": "向左下", "downright": "向右下", "rest": "休息一回合",
    "rest20": "休息 20 回合", "rest_until": "搜索直到……", "search": "搜索", "search10": "搜索 10 次", "pickup": "捡起",
    "down_stairs": "下楼", "up_stairs": "上楼", "move_nopick": "移动但不捡", "fight": "连续攻击",
    "fight_death": "死战到底", "throw": "投掷", "zap": "挥动魔杖", "again": "重复上一条命令",
    "inventory": "物品栏", "inv_one": "查看单件物品", "quaff": "喝药水", "read": "读卷轴",
    "eat": "吃东西", "wield": "手持武器", "wear": "穿护甲", "takeoff": "脱护甲", "puton": "戴戒指",
    "remove": "摘戒指", "drop": "丢下", "call": "起名", "use": "使用（按物品自动选喝、读、吃……）",
    "whatis": "这是什么（认地图上的符号）", "trap_id": "辨认陷阱", "help_orig": "按键简表（游戏自带）",
    "discoveries": "已发现的物品", "cur_weapon": "显示当前武器", "cur_armor": "显示当前护甲",
    "cur_rings": "显示当前戒指", "stats": "显示状态", "last_msg": "重看上一条消息",
    "redraw": "重画屏幕", "options": "游戏选项", "save": "存档并退出", "quit": "放弃本局",
    "version": "版本", "keyref": "手册（帮助）", "msglog": "消息记录", "menu": "菜单",
    "language": "切换语言", "map_primary": "地图：选方向（游戏问方向时）", "map_secondary": "地图：操作菜单",
    "stairs_view": "看楼梯在哪间房（见过楼梯以后）", "recenter": "画面回到主角（看过别处之后）",
}

BTN = {
    "rest": ("休息", "原地等一回合（和搜索一样花一回合、回血相同，只是不检查身边）", "休息"),
    "search": ("搜索", "搜索身边 8 格一次（花一回合，和休息一样回血）", None),
    "down": ("下楼", "走下楼梯", None),
    "up": ("上楼", "走上楼梯", None),
    "discoveries": ("已发现", "回顾已发现的物品", None),
    "help": ("帮助", "手册：游戏规则和按键说明", "全部按键的简表（游戏自带）"),
    "menu": ("菜单", "菜单：设置、存档、退出……", None),
}

UI3 = {
    "title.settings": "设置",
    "title.keys": "方向键 / WASD：选择    回车：确定    {lang}：切换语言",
    "title.keys.lang": "L 或 {key}",
    "title.keys.lang.nokey": "L",
    "first.question": "你想用哪套键位？（以后可以在「设置」里改）",
    "first.desc.modern": "WASD + QEZC 移动，命令用字母键，可以用鼠标和屏幕按钮。",
    "first.desc.original": "和 1980 年代的原版 Rogue 按键完全一样（h j k l y u b n 移动），适合老玩家。",
    "first.keys": "上 / 下：选择    回车：确定    1 / 2",
    "preset.modern": "现代键位",
    "preset.original": "原版键位",
    "menu.title": "菜单",
    "menu.continue": "继续",
    "menu.settings": "设置",
    "menu.msglog": "消息记录",
    "menu.about": "关于（版本）",
    "menu.save": "存档并退出",
    "menu.quit": "放弃本局",
    "quit.confirm": "放弃这一局？（会记入排行榜，金币照算，不扣）",
    "quit.confirm.yes": "是，放弃本局",
    "quit.confirm.no": "不，继续玩",
    "keyref.orig": "原版键位：{k}",
    "keyref.run": "跑步（按住修饰键再按方向）",
    "keyref.careful": "谨慎跑（按住修饰键再按方向）",
    "keyref.count": "先按数字再按命令 = 重复几次（例：按 1、0 再按搜索 = 搜索 10 次）",
    "keyref.esc": "Esc：开着窗口时关掉最上面的一个；游戏在问你问题时取消；正在连走、连续搜索、连续攻击时停下；都没有时打开菜单",
    "keyref.more": "空格 / 回车 / 点击：翻过「更多」",
    "keyref.fullscreen": "Alt+回车：全屏",
    "keyref.mouse1": "鼠标：停在东西上看说明；游戏问方向时，左键点地图选方向",
    "keyref.mouse2": "鼠标：右键点地图或物品，弹出能做的事",
    "keyref.hold": "按住方向键约 0.2 秒 = 连走（一步一步走：第一次走到的岔路口停下，走过的岔路口只要前面还通就不停；视野里有怪物也能接着走，挨打不停；快撞上怪物、看见这次没见过的怪物、掉进陷阱、出现「更多」提示或走不动时停下）",
    "msglog.title": "消息记录",
    "panel.footer": "第 {a}–{b} 行，共 {n} 行    上 / 下 / 滚轮：滚动    Esc：关闭",
    "inv.footer": "第 {a}–{b} 件，共 {n} 件    上 / 下 / 滚轮：翻看",
    "grp.move": "移动", "grp.action": "行动", "grp.item": "物品", "grp.info": "查看",
    "grp.system": "系统",
    "mod.shift": "Shift", "mod.ctrl": "Ctrl", "mod.alt": "Alt",
    "mod.none": "不绑",
    "key.up": "↑", "key.down": "↓", "key.left": "←", "key.right": "→",
    "key.space": "空格", "key.kp": "小键盘 {n}", "key.mouse.left": "鼠标左键",
    "key.mouse.right": "鼠标右键", "key.mouse.middle": "鼠标中键",
    "key.mouse.x1": "鼠标侧键 1", "key.mouse.x2": "鼠标侧键 2",
    "hint.unbound": "{key} 键还没有设定用途（可以在「设置 → 键位」里设定）。",
    "hint.busy": "先回答游戏现在的问题（按 Esc 取消）。",
    "hint.save_busy": "现在不能存档：先回答游戏的问题（按 Esc 取消），再存档。",
    "hint.empty_pack": "你什么也没带。",
    "hint.cant_use": "这件东西没有「使用」命令；右键点它可以看别的命令。",
    "hint.eight_dirs": "只能选八个方向：点身边的格子，或同一直线上的格子。",
    "hint.more": "空格 / 回车 / 点击：继续    Esc：停下连续的动作",
    "hint.direction": "选方向：按方向键，或点身边 / 同一直线上的格子。Esc：取消",
    "hint.line": "输入后按回车。Esc：取消",
    "hint.keys": "    键：{keys}",
    "hint.orig": "（原版键位：{orig}）",
    "hint.right": "    右键：{what}",
    "hint.nokey": "无",
    "use.title": "使用哪一件？",
    "act.quaff": "喝", "act.read": "读", "act.eat": "吃", "act.wield": "拿在手里",
    "act.wear": "穿上", "act.takeoff": "脱下", "act.puton": "戴上", "act.remove": "摘下",
    "act.zap": "挥动（再选方向）", "act.throw": "投掷（再选方向）",
    "act.fire": "射击（再选方向）", "act.drop": "丢下",
    "act.call": "起名", "act.inv_one": "查看详情", "act.more": "更多：",
    "act.note": "备注（给这一类物品写备注）",
    "rest.hp": "直到生命回满",
    "rest.hunger": "直到饱腹状态变化",
    "rest.once": "休息一回合",
    "rest.menu.title": "休息",
    "rest.already": "生命已经是满的。",
    "note.title": "备注：{name}",
    "note.hint": "回车：保存    空着回车：删除这条备注    Esc：取消",
    "note.ok": "保存",
    "note.flash": "有备注：{note}",
    "tip.weapon": "命中 {h}，伤害 {d}",
    "tip.armor": "强化 {p}，已算进防护 {ac}",
    "tip.note": "备注：{note}",
    "disc.title": "已发现的物品",
    "disc.tab.all": "全部", "disc.tab.!": "药水", "disc.tab.?": "卷轴",
    "disc.tab.=": "戒指", "disc.tab./": "魔杖",
    "disc.empty": "还没有发现任何东西。",
    "disc.nonote": "（点一下写备注）",
    "disc.help": "Tab／左右／数字 1–6：切换标签   上下：选择   回车或点击：写备注   Esc：关闭",
    "ctx.trap_id": "辨认陷阱", "ctx.step_on": "走上去",
    "ctx.attack": "攻击", "ctx.fight": "连续攻击", "ctx.fight_death": "战斗到底",
    "ctx.walk_pick": "走上去并捡起", "ctx.walk_nopick": "走上去但不捡",
    "ctx.walk": "走过去", "ctx.throw_at": "朝它投掷",
    "ctx.fire_at": "朝它射箭", "ctx.zap_at": "朝它挥魔杖",
    "ans.yes": "是（{key}）", "ans.no": "否（{key}）", "ans.left": "左手（{key}）", "ans.right": "右手（{key}）",
    "pick.none": "（没有合适的物品）",
    "call.hint.cmd": "回车：确定    Esc：取消",
    "set.title": "设置",
    "set.tab.general": "通用", "set.tab.keys": "键位", "set.tab.game": "游戏选项",
    "set.col.func": "功能", "set.col.orig": "原版键位", "set.col.trig": "按键 {n}",
    "set.press": "请按新的键……",
    "set.capture": "请按下「{fn}」的新键或鼠标键。Del：清空  Esc：取消",
    "set.unbound": "有 {n} 个功能没有键（红色显示）。",
    "set.help.general": "上 / 下：选择    回车 / 左 / 右：更改    Tab：下一页    Esc：返回",
    "set.help.keys": "回车或点一个格子，再按新的键；Del / 右键：清空该格；Tab：下一页",
    "set.help.game": "游戏本身的选项，新开一局时生效。游戏进行中请用第一行打开游戏的选项画面修改。",
    "set.cancel": "取消", "set.save": "保存并返回", "set.dirty": "（有改动，尚未保存）",
    "set.conflict": "{key} 已经用于「{other}」。",
    "set.conflict.auto": "{key} 是「{other}」的跑步键。",
    "set.choice.move": "改给「{fn}」", "set.choice.swap": "两者互换", "set.choice.cancel": "取消",
    "set.leave": "保存这些改动吗？",
    "set.discard": "不保存", "set.stay": "继续编辑",
    "set.on": "开", "set.off": "关",
    "set.lang": "界面语言", "set.anim": "动画速度",
    "set.preset": "键位预设", "set.run_mod": "跑步修饰键", "set.careful_mod": "谨慎跑修饰键",
    "set.chord": "两个方向键同按合成斜向", "set.chord_ms": "  同按的判定窗口",
    "set.ms": "{n} 毫秒", "set.reset": "恢复「{preset}」的默认",
    "set.opt_open": "打开游戏的选项画面",
    "set.opt.terse": "简短消息", "set.opt.flush": "战斗时清空预先按下的键",
    "set.opt.jump": "跑步时只显示终点", "set.opt.seefloor": "显示灯光照亮的地板",
    "set.opt.passgo": "在通道拐角自动转弯", "set.opt.tombstone": "死亡时显示墓碑",
    "set.opt.inven": "物品栏样式", "set.opt.name": "名字", "set.opt.fruit": "水果",
    "set.opt.file": "存档文件",
    "set.inven.overwrite": "覆盖", "set.inven.slow": "逐条", "set.inven.clear": "清屏",
    "set.opt_in_game": "游戏进行中，请用第一行打开选项画面修改。",
    "set.fixed": "{key} 不能改。",
}
for _k, _v in FN.items():
    UI3["fn." + _k] = _v
for _k, (_n, _d, _r) in BTN.items():
    UI3["btn." + _k] = _n
    UI3["btn." + _k + ".desc"] = _d
    if _r:
        UI3["btn." + _k + ".right"] = _r

MESSAGES3 = {
    "fe.remembered": "{what}（记忆）",
    "fe.empty": "（还没有）",
}

# ---- message area, hunger counter, walking, settings
UI3.update({
    "msg.more_lines": "……共 {n} 条，点击查看",
    "hint.dead": "你死了。按任意键或点击继续。",
    "set.auto_more": "自动翻过「更多」提示",
    "set.walk_rate": "长按连走的速度",
    "set.steps": "每秒 {n} 步",
})
UI3.update({
    "pick.prompt": "选一样要{what}的东西（点击或按字母，Esc 取消）",
    "purpose.quaff": "喝", "purpose.read": "读", "purpose.eat": "吃",
    "purpose.wield": "拿在手里", "purpose.wear": "穿上", "purpose.put on": "戴上",
    "purpose.throw": "投掷", "purpose.fire": "射出", "purpose.zap with": "挥动",
    "purpose.drop": "丢下", "purpose.call": "起名", "purpose.identify": "鉴定",
})
UI3.update({
    "hunger.fed": "饱腹", "hunger.hungry": "饥饿", "hunger.weak": "很饿", "hunger.faint": "饿昏",
    "hunger.tip.fed": "饱腹：饿了会提示",
    "hunger.tip.count": "大约还能撑的回合数（不戴戒指时每回合减 1；低于 150 变「很饿」，用完会饿昏）",
    "hunger.tip.ring": "戴着还没认出的戒指（或会不定时多耗粮的戒指），算不出准确的数字",
    "hunger.tip.time": "刚才睡着、被冻住或晕倒，不知道过了多少回合，暂时算不出；到下一次饥饿状态变化时多半又能算出来",
    "hunger.tip.faint": "饿得发昏：随时可能再晕倒，快吃东西",
})
UI3.update({
    "search.title": "搜索直到……（每回合搜索一次，找到东西就停下）",
    "search.n": "{n} 回合",
    "search.found": "直到找到东西",
    "search.running": "搜索中……已 {n} 回合。按任意键或点鼠标停止。",
    "search.end.done": "搜索结束（{n} 回合）。",
    "search.end.stopped": "搜索已停止（{n} 回合）。",
    "search.end.found": "找到了东西，搜索停下（{n} 回合）。",
    "search.end.notfound": "搜索结束：{n} 回合，什么也没找到。",
    "save.failed": "存不进「{name}」（{err}）。文件名里可能有系统不允许的字符，请换一个名字。",
    "btn.search.right": "搜索直到……：10 / 20 / 50 回合、直到找到东西、直到生命回满、直到饱腹状态变化",
    "btn.search.desc": "搜索身边 8 格一次（花一回合，和休息一样回血）。按住不放 = 一直搜，松手就停",
})
UI3.update({
    "note.auto.prefix": "用后：", "note.auto.sep": "；",
    "note.auto.moved": "位置突然变了",
    "note.auto.monster": "身边出现了一只怪物",
    "note.auto.vanished": "目标怪物消失了",
    "note.auto.changed": "目标怪物变成了{name}",
    "note.auto.stat": "{what} {a}→{b}",
    "note.auto.none": "没有任何提示",
    "note.stat.str": "力量", "note.stat.arm": "护甲", "note.stat.hp": "生命", "note.stat.max_hp": "生命上限",
})
# ---- discoveries, notes, item menus
UI3.update({
    "note.auto.monster": "似乎出现了一只怪物",
    "note.auto.none": "看似什么都没发生",
    "invgrp.food": "食物", "invgrp.weapon": "武器", "invgrp.armor": "护甲",
    "invgrp.potion": "药水", "invgrp.scroll": "卷轴", "invgrp.ring": "戒指",
    "invgrp.stick": "魔杖法杖", "invgrp.other": "其他",
    "inv.empty": "（背包是空的）",
    "hint.logbtn": "消息记录（与 {key}、点消息区相同）",
    "set.keyboard_only": "纯键盘模式（隐藏按钮区）",
    "act.wield": "拿在手里",
    "act.more": "其他操作：",
    "act.fire": "射击（再选方向）",
    "act.throw_bow": "扔出这把弓（再选方向）",
    "ctx.attack": "攻击一次",
    "ctx.attack.desc": "朝它走一步 = 攻击一次（方向键）。",
    "ctx.fight": "连续攻击（危险时自动停下）",
    "ctx.fight.desc": "每回合攻击它，直到它死或离开原位、别的怪物来打你、饥饿状态变化，或你的生命降到不高于这次战斗中受过的最重一击。",
    "ctx.fight_death": "战斗到底",
    "ctx.fight_death.desc": "和「连续攻击」一样，但不会因为生命低而停下。",
    "disc.tab.other": "其他",
    "disc.nonote": "（点一下改名字 / 写备注）",
    "disc.help": "Tab／左右／数字 1–6：切换标签   上下：选择   回车或点击：写备注   Esc：关闭",
    "btn.up.desc": "走上楼梯（只有带着护身符才能上楼）",
    "btn.down.desc": "走下楼梯",
})

# ---- status tags and strength breakdown
UI3.update({
})

UI3.update({
    "stat.tag.weak": "虚弱 {n}", "stat.tag.confused": "混乱", "stat.tag.blind": "失明",
    "stat.tag.halu": "幻觉", "stat.tag.haste": "加速", "stat.tag.levit": "漂浮",
    "stat.tag.hands": "手发红光",
    "stat.tag.desc.confused": "走路可能走偏。结束时会有提示；持续时间随机，不显示剩余回合。",
    "stat.tag.desc.blind": "看不见周围。结束时会有提示；持续时间随机，不显示剩余回合。",
    "stat.tag.desc.halu": "看到的怪物和物品都是乱的。结束时会有提示；持续时间随机，不显示剩余回合。",
    "stat.tag.desc.haste": "行动加快。结束时会有提示；持续时间随机，不显示剩余回合。",
    "stat.tag.desc.levit": "浮在空中：捡不起东西、下不了楼。结束时会有提示；持续时间随机，不显示剩余回合。",
    "stat.tag.desc.hands": "下一次打中怪物时让它混乱，红光随之消失。",
    "stat.started": "开始：{msg}",
    "stat.weak.desc": "因为中毒、被咬等原因掉了多少力量（还没补回来的）。",
    "stat.cause.bite": "被响尾蛇咬（{n}）", "stat.cause.dart": "毒镖陷阱（{n}）",
    "stat.cause.poison": "药水（{n}）",
    "stat.cause.short.bite": "被响尾蛇咬 {n} 次", "stat.cause.short.dart": "毒镖陷阱 {n} 次",
    "stat.cause.short.poison": "药水 {n} 点",
    "stat.recovered": "已恢复 {n}",
    "stat.list.sep": "，",
    "stat.str.title": "力量 {n}", "stat.str.initial": "初始 {n}", "stat.str.potion": "药水 {n}",
    "stat.str.ring.left": "左手戒指 {n}", "stat.str.ring.right": "右手戒指 {n}",
    "stat.str.weak": "虚弱 {n}（{causes}）",
    "stat.str.pos": "正面：{items}", "stat.str.neg": "负面：{items}", "stat.str.other": "其他 {n}",
    "stat.click": "点击固定；再点或 Esc 关闭",
    # the status line (frontend/statusbar.py; {n} is where the number goes)
    "sb.floor": "第 {n} 层", "sb.gold": "金币 {n}", "sb.hp": "生命 {n}", "sb.str": "力量 {n}",
    "sb.arm": "护甲 {n}", "sb.lv": "等级 {n}", "sb.exp": "经验 {n}", "sb.max": "（最高级）", "sb.turn": "回合 {n}",
    "sb.tip.title": "等级 {lv}　经验 {exp} / {next}",
    "sb.tip.title_max": "等级 {lv}　经验 {exp}（最高级）",
    "sb.tip.need": "再得 {need} 点经验就升到等级 {to}。打败怪物能得到经验。",
    "sb.tip.hpup": "每升一级，生命上限增加 1 到 10 点。",
    "sb.tip.drained": "你被幽魂吸走了一级。不过经验已经够升回去了：下次得到经验（打败怪物）时，就会升回等级 {to}。",
    "sb.tip.max": "这是最高的等级，再多的经验也不会再升级了。",
    "sb.tip.arm_title": "护甲 {n}",
    "sb.tip.arm": "护甲越高，越不容易被打中。这个数只算身上穿的护甲，不算防护戒指的加成（原版就是这样显示的）。",
})

UI3.update({
    "tip.orig": "游戏里的名字：{name}",
    "disc.orig": "（{name}）",
})
UI3.update({
    "disc.nonote": "（点一下写备注）",
    "disc.help": "Tab／左右／数字 1–6：切换标签   上下：选择   回车或点击：写备注   Esc：关闭",
})

# key reference
UI3.update({
    "keyref.other": "其他",
    "keyref.quit": "按 Ctrl+C：任何时候都能放弃本局（游戏会再问一次是否真的退出）",
    "keyref.quit.modern": "放弃本局：打开菜单选「放弃本局」，任何时候都可以",
})

# Fixed rule information (frontend/rules.py)
UI3.update({
    "tip.dice": "伤害骰：手持 {w}，投掷 {t}",
    "tip.dice.arrow": "伤害骰：用弓射出 {t}（再加弓的加值），不用弓扔出去或拿在手里 {w}",
    "tip.dice.bow": "伤害骰：拿在手里打 {w}；用来射箭",
    "mon.stats": "等级 {lvl}，护甲 {arm}（和你的护甲一样，越大越难打中），攻击 {dmg}",
    "mon.dmg.none": "不伤血",
    "mon.dmg.flytrap": "抓住你",
    "mon.flags": "特点：{list}",
    "mon.flag.mean": "凶（你走近时多半会醒）",
    "mon.flag.fly": "会飞（离你 3 格以上时一回合走两步）",
    "mon.flag.greed": "贪金（先去守房间里的金子）",
    "mon.flag.invis": "隐形",
    "mon.flag.haste": "第 30 层起加速",
    "mon.deep": "第 26 层以后按层数加强：等级 +{n}，护甲 +{n}（已算在上面）；生命是随机的，看不出来",
    "list.sep": "、",
})

# Background music (frontend/music.py)
UI3.update({
    "set.music": "背景音乐",
    "set.music.none": "（没有找到音乐文件）",
    "set.music_volume": "音乐音量",
})

# Game logs (frontend/gamelog.py)
UI3.update({
    "title.logs": "打开对局记录文件夹",
    "menu.logs": "打开对局记录文件夹",
    "logs.opened": "对局记录在这个文件夹里：{path}",
    "logs.failed": "打不开对局记录文件夹：{path}",
})

# Keeping a game log forever (frontend/gamelog.py GameLogStore.keep_copy)
UI3.update({
    "end.keep": "永久保留这一局",
    "end.kept": "已保留",
    "end.keep.key": "（{key}）",
    "end.kept.where": "复制到了「永久保留」文件夹，不会被自动删掉：{path}",
    "end.keep.failed": "没能复制这一局的记录（{err}）",
})

# Watching the computer play (frontend/aiwatch.py)
UI3.update({
    "title.ai": "看 AI 打",
    "ai.menu.title": "AI 自己打，它只看得到你也看得到的东西",
    "ai.menu.win": "第一次通关的那一局（录好的）",
    "ai.menu.new": "新开一局",
    "ai.menu.best": "连打 {n} 局，看走得最深的一局",
    "ai.playing": "AI 正在打第 {i} 局（共 {n} 局）：第 {lv} 层，{t} 回合　　Esc 停下",
    "ai.missing": "AI 的程序还没有编译（见 README「怎么运行」第 4 步）",
    "ai.failed": "AI 这一局的记录写不进去（{err}）",
})

# Watching a recorded game (frontend/watch.py)
UI3.update({
    "title.watch": "观看对局记录",
    "watch.none": "还没有对局记录可以看。先玩一局吧。",
    "watch.title": "观看对局记录",
    "watch.col.kept": "永久保留（{n}）",
    "watch.col.recent": "最近的对局（{n}）",
    "watch.col.empty": "（还没有）",
    "watch.col.kept_hint": "在结局页点「永久保留这一局」，或者把记录文件放进对局记录文件夹里的 kept 文件夹，就会出现在这里。",
    "watch.list.keys": "↑↓ 选一份　←→ 换一栏　回车 开始看　Esc 返回",
    "watch.res.died": "死亡",
    "watch.res.won": "获胜",
    "watch.res.quit": "放弃",
    "watch.res.error": "出错中止",
    "watch.res.saved": "存档了（没玩完）",
    "watch.res.playing": "没玩完",
    "watch.row.level": "第 {n} 层",
    "watch.bad": "打不开这份记录（{name}，{err}）",
    "watch.version": "这份记录来自另一个版本的游戏（{rules}，现在是 {now}），放出来可能和当时不一样",
    "watch.empty": "这份记录里一步都没有",
    "watch.ended": "录像到这里就没有了（这一局存档了，或者还没玩完）",
    "watch.broken": "放到这里出错了，只好停下（{err}）。这份记录可能来自另一个版本的游戏，或者文件被改过",
    "watch.no_next_level": "后面没有新的一层了",
    "watch.levels.title": "跳到哪一层",
    "watch.levels.item": "第 {n} 层（从第 {step} 步起）",
    "watch.result.title": "这一局的结果",
    "watch.result.who": "角色：{name}",
    "watch.result.ai": "玩家：AI（{recipe}）",
    "watch.result.how": "结局：{res}",
    "watch.result.level": "到达第 {n} 层",
    "watch.result.cause": "死因：{cause}",
    "watch.result.score": "分数：{n}",
    "watch.result.turns": "一共 {n} 回合",
    "watch.st.playing": "▶ 播放中",
    "watch.st.paused": "暂停中",
    "watch.st.done": "■ 放完了",
    "watch.st.speed": "{x} 倍速",
    "watch.st.pos": "第 {i}/{n} 步　第 {lv} 层　回合 {t}",
    "watch.btn.pause": "暂停",
    "watch.btn.play": "继续",
    "watch.btn.step": "单步",
    "watch.btn.bar": "隐藏",
    "watch.btn.thoughts": "想法：开",
    "watch.btn.thoughts.off": "想法：关",
    "watch.btn.slower": "慢一点",
    "watch.btn.faster": "快一点",
    "watch.btn.next": "下一层",
    "watch.btn.levels": "选一层",
    "watch.btn.near_end": "到结局前",
    "watch.btn.restart": "从头放",
    "watch.btn.back": "返回列表",
    "watch.thought": "想法",
    "watch.end.restart": "再看一遍（{key}）",
    "watch.end.back": "返回（Esc）",
    "watch.end.page": "第 {i}/{n} 页　空格翻页",
})

# Camera that follows you, dragging the map, minimap (frontend/camera.py)
UI3.update({
    "cam.back": "回到主角",
    "cam.back.key": "（{key}）",
    "detect.hint": "小地图上的紫点是探测到的位置，点小地图可以过去看。按空格或回车结束。",
    "detect.hint.nomini": "带框的格子是探测到的位置，可以拖动画面去看。按空格或回车结束。",
    "detect.tip.magic": "探测到的魔法",
    "detect.tip.food": "探测到的食物",
    "hint.minimap": "小地图：整层分成九块。点哪一块，画面就移到那一块里你见过的房间（没去过的那一块点了没有反应）。看完按「回到主角」。",
    "set.hero_look": "主角形象",
    "set.hero_look.a1": "戴帽提灯的冒险者",
    "set.hero_look.c3": "灯芯毛球",
    "set.hero_look.d1": "红围巾剑士",
    "set.hero_look.d2": "斗笠行者",
    "set.hero_look.locked": "（未开放）",
    "set.minimap": "右上角的小地图",
    "keyref.drag": "按住左键拖动地图 = 看看别处（不会走动）；点右上角的小地图 = 看那一块里你见过的房间；"
                   "Esc、「回到主角」按钮或做任何动作 = 画面回到你身上",
    # animation speed (sliding when walking, attacking, the white flash when hit, thrown things flying, monsters dissolving when defeated)
    "set.anim.normal": "正常", "set.anim.fast": "快", "set.anim.off": "关（一步一跳，没有动画）",
})

# ---- the codex
UI3.update({
    "codex.title": "图鉴",
    "codex.unlock_all": "全部解锁：{state}",
    "codex.on": "开", "codex.off": "关",
    "codex.close": "关闭",
    "codex.locked_row": "？？？（{n} 种）",
    "codex.locked.name": "？？？",
    "codex.locked.monster": "还没解锁：在地牢里见到它就会解锁（被它打败也算）。",
    "codex.locked.random": "还没解锁：游戏显示出它的名字时解锁——用掉以后游戏认出了它、读鉴定卷轴，或者通关时结算。",
    "codex.locked.item": "还没解锁：放进背包就会解锁。",
    "codex.locked.terrain": "还没解锁：在地牢里见到就会解锁（暗门、隐藏的通道要搜出来；陷阱的种类要知道是哪一种）。",
    "codex.new": "新",
    "codex.dispname": "显示名：",
    "codex.dispname.none": "（没起，用原名）",
    "codex.dispname.edit": "改显示名",
    "codex.dispname.save": "保存",
    "codex.edit.hint": "输入显示名，回车保存，Esc 取消；空着保存 = 用原名。以后每一局认出它时，背包里都显示这个名字。",
    "codex.this_game": "这一局",
    "codex.map.known": "{look} = {name}（游戏认出了）",
    "codex.map.msg": "{look} = {name}（看消息认出的）",
    "codex.first": "第一次解锁：{date}（{how}）",
    "codex.how.seen": "见到了", "codex.how.known": "游戏认出了", "codex.how.pack": "放进了背包",
    "codex.how.killed": "被它打败", "codex.how.found": "搜出来了", "codex.how.won": "通关结算",
    "codex.footer": "←→ / Tab：换页    ↑↓：选条目    PgUp / PgDn / 滚轮：翻看    Esc：关闭",
    "codex.footer_name": "←→ / Tab：换页    ↑↓：选条目    回车：改显示名    PgUp / PgDn / 滚轮：翻看    Esc：关闭",
    "codex.confirm": "打开「全部解锁」以后，所有条目都能看，包括还没见过的。随时可以关掉，关掉以后回到你自己解锁的进度。",
    "codex.confirm.yes": "打开", "codex.confirm.no": "不了",
    "codex.weapon_line": "拿在手里 {w}　扔出去 {t}",
    "codex.armor_line": "护甲值 {a}",
    "codex.group_count": "{name}  {a} / {b}",
    "use.last": "上次用它：第 {turn} 回合，{what}",
    "menu.codex": "图鉴",
    "title.codex": "图鉴",
    "set.codex_open": "打开图鉴",
    "set.codex_all": "图鉴：全部解锁",
    "fn.keyref": "图鉴（帮助）",
    "btn.help.desc": "图鉴：玩法、规则，见过的怪物、道具、地形",
})

UI3.update({
    "crash.title": "ROGUE 出错了",
    "crash.body": ("游戏出了点问题，只好先关掉，真抱歉。\n\n"
                   "出错的详细情况记在这个文件里：\n{path}\n\n"
                   "方便的话，把这个文件发给作者，帮忙找出问题。谢谢！"),
})
