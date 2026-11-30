[English](README.md) | **简体中文** | [日本語](README.ja.md)

# Rogue 5.4.4 像素风复刻版

这是 **Rogue**（1980）的复刻。「Roguelike」这个词就来自这款地牢探索游戏。复刻以它最后一个官方版本
**Rogue 5.4.4**（RogueForge，2007 年）为准。

规则照原版的 C 源码实现：怪物、道具、战斗、饥饿、陷阱和地牢生成，都和 5.4.4 的表现一致。画面和操作则是
为今天的玩家重新做的：32×32 像素美术、动画、现代键位、鼠标操作、游戏内百科（「图鉴」），还有随时可以
切换的英文 / 简体中文界面。

用 Python 3.14 和 pygame-ce 编写。

![亮着灯的房间里的一场战斗](docs/images/gameplay.png)

| | |
|---|---|
| ![背包](docs/images/inventory.png) | ![图鉴：怪物页](docs/images/codex.png) |
| 背包列表（画面下方始终显示装备和背包） | 图鉴：遇到怪物、认出道具之后，相应的条目就会解锁 |

![中文界面](docs/images/chinese-ui.png)

*同一款游戏的中文界面（按 F2 切换）。*

## 如何运行（Windows）

最省事的办法：到 [Releases 页面](https://github.com/John2305/rogue-remake/releases)下载
`ROGUE-v0.2.1-windows.zip`，解压后双击 `ROGUE-v0.2.1-windows` 文件夹里的 `ROGUE.exe` 即可，不需要安装 Python。

下面是从源码运行的步骤。

1. 从 [python.org](https://www.python.org/downloads/) 安装 **Python 3.14**。
2. 在仓库文件夹里创建虚拟环境，并安装唯一的依赖：

   ```powershell
   py -3.14 -m venv .venv
   .venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

3. 启动游戏：

   ```powershell
   .venv\Scripts\python.exe -m frontend
   ```

游戏启动时是英文界面，随时按 F2 就能切换到简体中文（选择会被记住）。第一次启动时会问你用哪套键位（现代键位
或原版 Rogue 键位），之后也可以在「设置」里更改。常用的启动参数：`--lang en` / `--lang zh`、`--fullscreen`
（游戏中按 Alt+Enter 切换全屏）、`--seed N`（用指定的种子开一局新游戏）。

设置、存档、排行榜和对局记录保存在仓库文件夹里的 `userdata/` 和 `saves/` 中（两者都已被 git 忽略）。

背景音乐是可选的：仓库里没有附带任何曲子。如果想听音乐，把你自己的 `game.ogg` 放进 `frontend/assets/music/`
即可（详见该文件夹里的 README）。没有曲子时游戏照常运行，只是没有声音。

## 怎么玩

你要一层层深入「末日地牢」，沿途捡道具、打怪物。目标是在第 26 层或更深处找到岩德护身符，再把它带回地面。
每局的地牢都不一样，角色一死，这局游戏就结束了。你不行动，什么都不会动，所以尽可以慢慢考虑每一步。

现代键位（默认）：

| 按键 | 动作 |
|---|---|
| W A S D、Q E Z C（或方向键 / 小键盘） | 移动，Q E Z C 是斜向移动。按住不放就会一直走 |
| X | 搜索（原地等一回合，同时寻找暗门）；按住不放就会一直搜 |
| V | 休息一回合 |
| L | 走下楼梯 |
| G | 捡起 |
| I 或 Tab | 背包 |
| U | 使用道具（喝、读、吃、穿……根据道具自动选择） |
| 右键点击背包里的道具 | 列出可以对它做的所有操作 |
| F1 | 图鉴（玩法、怪物、道具、地形、规则） |
| F2 | 切换英文 / 中文 |
| F5 / F6 | 查看楼梯位置 / 镜头回到主角 |
| Esc | 关闭窗口、取消，或打开菜单（存档、退出、设置） |

所有按键都可以在「设置」里重新绑定。「原版」键位使用经典的 Rogue 按键（`hjklyubn` 移动、`s` 搜索、
`q` 喝药水等）。

## 技术说明

- **游戏逻辑与画面完全分离。** `core/` 包含全部游戏规则，不依赖 pygame，也不做任何屏幕或键盘的输入输出。
  `frontend/` 负责绘制画面和处理输入，并且只通过 `core` 的公开接口（`core/__init__.py`）与之交互。
  每一个按钮、每一次鼠标点击、每一个现代键位的按键，在送进 `core` 之前都会先翻译成原版 Rogue 的按键。
- **确定性。** 所有随机数都来自 `core` 内部一个带种子的随机数发生器，它重现了原版的发生器（同样的 C 表达式，
  包括 32 位溢出）。同一个种子加上同一串按键，总会得到同一局游戏，因此存档其实就是「种子 + 记录下的按键」，
  读档就是把这些按键重放一遍。只影响显示的随机调用（例如「你打中了」/「你没打中」的措辞）使用另一个发生器，
  所以显示选项不会改变游戏本身。
- **紧贴原版源码。** 动手实现之前，先把 5.4.4 的 C 代码逐个函数读了一遍，整理成规则规格书（`docs/spec/`）。
  随机数的调用顺序与 C 代码保持一致。原版中的 bug 和未定义行为在 `docs/spec/quirks.md` 里逐条列出（共 78 条），
  每条都写明了处理方式：保留原版行为（默认），或者做成一个默认关闭的修正选项。
- **输入模型。** 原版是在函数执行到一半时直接读取键盘的。这里每个需要读键的函数都写成 Python 生成器，
  用 `yield` 交出一个「需要输入」的请求。这样 C 的控制流几乎可以逐行移植过来，而按键从哪里来则由调用方决定。
- **文字模式。** `core` 维护着和原版一样的 80×24 字符屏幕。例如
  `.venv\Scripts\python.exe tools\gen_level.py --seed 12345 --level 5` 会把生成的一层地牢以文字形式打印出来。
- **测试。** `.venv\Scripts\python.exe -m unittest` 会运行 516 个针对规则和界面的测试（不会打开窗口）。

仓库结构：

```
core/        游戏规则（不依赖 pygame）
frontend/    pygame-ce 界面：绘制、动画、输入、图鉴、多语言
  assets/    32×32 的角色图和图标、像素字体、音乐文件夹（空）
docs/spec/   根据原版源码整理的规则规格书
docs/i18n-glossary.md   怪物和道具的中英文名称对照（游戏运行时读取）
tools/       字体生成工具、文字模式的地图打印工具
tests/       单元测试
LICENSES/    原版 Rogue、中文字体和 pygame-ce 的许可证
```

## 另一项进行中的工作

还有一项工作仍在开发中，不包含在这个仓库里：一个基于同一套游戏逻辑、能自己玩 Rogue 的程序。
视频（Bilibili）：https://www.bilibili.com/video/BV1tKy8zdE5B/

## 许可证与致谢

- **本项目自己的代码和像素美术**采用与原版 Rogue 相同的 3 条款 BSD 许可证发布，见 [`LICENSE`](LICENSE)。
  两者都是为本项目制作的，没有取自其他游戏（下面的中文字体是唯一的外部素材）。
- **Rogue** 由 Michael Toy、Glenn Wichman 和 Ken Arnold 创作。5.4.4 版
  Copyright (C) 1980-1983, 1985, 1999 Michael Toy, Ken Arnold and Glenn Wichman，移植工作由
  Nicholas J. Kisseberth 完成，以 3 条款 BSD 许可证发布。原版完整的版权声明和许可证见
  [`LICENSES/Rogue-5.4.4-LICENSE.TXT`](LICENSES/Rogue-5.4.4-LICENSE.TXT)。本仓库不包含原版源码本身。
- **缝合像素字体（Fusion Pixel Font）**，作者 TakWolf（用于显示中文），SIL Open Font License 1.1：
  [`LICENSES/fusion-pixel-font/`](LICENSES/fusion-pixel-font/)。
- **pygame-ce** 2.5.8，GNU LGPL 2.1 或更高版本，通过 `requirements.txt` 另行安装：
  [`LICENSES/pygame-ce/`](LICENSES/pygame-ce/)。

详见 [`LICENSES/README.md`](LICENSES/README.md)。
