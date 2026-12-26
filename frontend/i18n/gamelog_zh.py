"""Chinese (bilingual) text of the game-log file format (frontend/gamelog.py).

A game log is always written bilingually, Chinese / English, whatever the interface language is.
The reader in frontend/gamelog.py matches these exact strings, so changing any of them would stop
older logs from being read.
"""

import re

TITLE = "ROGUE 对局记录 / game log"
STEPS_HEAD = "---- 每一步 / steps ----"
END_HEAD = "---- 结局 / result ----"
# Step line: step number, turn, dungeon level, optional hit points (now/max), keys.
STEP_LINE = "第 %d 步  回合 %s  第 %s 层  生命 %s  %s: %s"
STEP_RE = re.compile(r"^第 (\d+) 步  回合 (\S+)  第 (\S+) 层  (?:生命 (\S+)  )?按键(\(自动\))?: (.*)$")
KEYS_TAG = "按键"
KEYS_TAG_AUTO = "按键(自动)"
EMPTY_KEYS = "(空)"
PLAYER_HUMAN = "人 / human"
THOUGHT_MARK = "    ※ 想法 / thought: "     # why the computer chose this step (only in its own games)
THOUGHT_SAME = "〃"                          # the same thought as on the step before
UNDO_LINE = "撤回 %d 步：%s"
UNDO_RE = re.compile(r"^撤回 (\d+) 步")
RESUME_MARK = "---- 读档继续 / continued from a save"
SUSPEND_MARKS = ("---- 存档退出 / saved and quit", "---- 关窗，已自动存档 / window closed, game saved")
ABANDON_LINE = "---- 这一局到这里就没有再继续了 / the game was left here: %s ----"
REOPEN_LINE = "---- 存档没有写成，接着玩 / the save could not be written, playing on: %s ----"
UNDO_TEXT = {
    "resend": "你在「--More--」处中止了上一步，游戏改按了下面的键（上一步不算）",
    "save": "存档命令本身不算进这一局（读档以后从按存档之前接着玩）",
    "back": "游戏退回到了这几步之前（例如存档没有写成、回到按存档之前）",
}
RESULT = {"died": "死亡", "won": "获胜", "quit": "放弃本局", "error": "游戏内部出错，中止"}
SUMMARY = "# 结局：%s。到达第 %s 层"
SUMMARY_CAUSE = "，死因：%s"
SUMMARY_TAIL = "，分数 %s，一共 %d 回合。"
BACKFILL = ("# 这一局是从存档接着玩的，原来的对局记录找不到了：下面先补写存档里已有的按键（没有消息）。",
            "# This game was continued from a save whose log was not found: the keys already in the"
            " save come first (without messages).")

HEADER_COMMENT = """\
# 这份文件记下了一局游戏：开局的「种子」（决定地牢和一切随机事件的数）和按下的每一个键。
# 用它可以把这一局一步不差地重新走一遍。遇到奇怪的情况，可以把这个文件发给作者。
# This file records one game: its seed (the number that decides the dungeon and all random events)
# and every key pressed, so the game can be replayed exactly. If something strange happened,
# you can send this file to the author.
#"""

STEPS_COMMENT = """\
#
# 下面一步一行：第几步、回合数、在第几层、这一步发给游戏的键。缩进的几行是这一步游戏说的话（中文 ／ 英文原文）。
# 按键之间用空格隔开：SPACE = 空格键，ENTER = 回车，ESC = Esc 键，^C = Ctrl+C（^ 加字母 = Ctrl 加那个字母），
# U+XXXX = 特殊字符。「按键(自动)」是画面替你按的（例如背包里没有合适的东西时自动按的 *、射箭时自动选的箭）。
# 「撤回 N 步」= 上面最后 N 步不算了（例如你在「--More--」处按 Esc 中止了一串动作）。
# 「生命 12/16」= 这一步之后的生命值（现在 / 最多）。
# One step per line: step, turn, dungeon level, hit points (now/max), keys sent to the game; the indented lines are
# what the game said (Chinese / original English). Keys are separated by spaces (SPACE, ENTER, ESC, ^C = Ctrl+C,
# U+XXXX = special character). "按键(自动)" = pressed for you by the game screen. "撤回 N 步" = the last N steps
# above no longer count."""

THOUGHTS_COMMENT = """\
# 「※ 想法」一行是电脑（AI）为什么走这一步，「〃」= 和上一步一样。
# A "※ 想法 / thought" line says why the computer chose that step; "〃" = the same reason as on the step before."""

# Separator between the Chinese and the English text of a message or thought line.
SEP = " ／ "
PAIR = "%s" + SEP + "%s"
