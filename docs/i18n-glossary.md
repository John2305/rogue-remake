# English / Chinese glossary (the word list of the Chinese language pack)

> **The Chinese language pack `frontend/i18n/zh.py` reads the tables of this file at start-up**: change the Chinese column here and every place the game uses that word (messages, item names, the pack, discoveries, the tombstone, the score list, ...) follows, without changing any code.
>
> Format: the category code is in the brackets at the end of each table heading (the program looks tables up by it; do not change it); in each row the first column is the original English (exactly as in the 5.4.4 source, in backticks), the second the Chinese, the third optional notes. Leave the Chinese column empty or delete a row and that word is shown in English. Text outside the tables is not read by the program.
>
> Font: Chinese text uses Fusion Pixel Font 12px (`frontend/assets/fonts/`). `tests/test_i18n_zh.py` checks that every character used by this table and the Chinese language pack is in the font; run it after changing words.
>
> Translation principles: concise, like a commercially released Chinese game; one word, one translation throughout; transliteration only for proper names without an established translation. The random syllable titles of scrolls (e.g. `jowexuni arg glentazon`) are "spells" the original makes up at random and are kept untranslated. Names the player gives, the character name and save file names are shown as they are as well.

## 1. Monsters（monster）

The 26 monsters, in alphabetical order. "the bat" in a message becomes "蝙蝠" (Chinese has no articles).

| English | Chinese | Notes |
|---|---|---|
| `aquator` | 锈蚀怪 | A; its attack rusts armor |
| `bat` | 蝙蝠 | B |
| `centaur` | 半人马 | C |
| `dragon` | 巨龙 | D; breathes fire |
| `emu` | 鸸鹋 | E |
| `venus flytrap` | 捕蝇草 | F |
| `griffin` | 狮鹫 | G |
| `hobgoblin` | 大地精 | H |
| `ice monster` | 冰怪 | I; freezes the player |
| `jabberwock` | 炸脖龙 | J; the name from Yuen Ren Chao's translation of the Alice books |
| `kestrel` | 红隼 | K |
| `leprechaun` | 小矮妖 | L; steals gold |
| `medusa` | 美杜莎 | M; her gaze confuses |
| `nymph` | 妖精 | N; steals magic items |
| `orc` | 兽人 | O |
| `phantom` | 幻影 | P; invisible |
| `quagga` | 斑驴 | Q |
| `rattlesnake` | 响尾蛇 | R; its bite lowers strength |
| `snake` | 蛇 | S |
| `troll` | 巨魔 | T |
| `black unicorn` | 黑独角兽 | U |
| `vampire` | 吸血鬼 | V |
| `wraith` | 幽魂 | W; drains experience |
| `xeroc` | 拟态怪 | X; disguises itself as an item |
| `yeti` | 雪人 | Y |
| `zombie` | 僵尸 | Z |

## 2. Real names of potions（potion）

Item names are built as "name + 药水", e.g. "治疗药水".

| English | Chinese | Notes |
|---|---|---|
| `confusion` | 混乱 | |
| `hallucination` | 幻觉 | |
| `poison` | 剧毒 | |
| `gain strength` | 增力 | |
| `see invisible` | 识隐 | |
| `healing` | 治疗 | |
| `monster detection` | 怪物探测 | |
| `magic detection` | 魔法探测 | |
| `raise level` | 升级 | |
| `extra healing` | 强效治疗 | |
| `haste self` | 加速 | |
| `restore strength` | 恢复力量 | |
| `blindness` | 失明 | |
| `levitation` | 漂浮 | |

## 3. Real names of scrolls（scroll）

Item names are built as "name + 卷轴", e.g. "传送卷轴".

| English | Chinese | Notes |
|---|---|---|
| `monster confusion` | 迷惑怪物 | |
| `magic mapping` | 魔法地图 | |
| `hold monster` | 定身 | |
| `sleep` | 睡眠 | |
| `enchant armor` | 强化护甲 | |
| `identify potion` | 鉴定药水 | |
| `identify scroll` | 鉴定卷轴 | |
| `identify weapon` | 鉴定武器 | |
| `identify armor` | 鉴定护甲 | |
| `identify ring, wand or staff` | 鉴定戒指与魔杖 | |
| `scare monster` | 恐吓怪物 | |
| `food detection` | 食物探测 | |
| `teleportation` | 传送 | |
| `enchant weapon` | 强化武器 | |
| `create monster` | 召唤怪物 | |
| `remove curse` | 解除诅咒 | |
| `aggravate monsters` | 激怒怪物 | |
| `protect armor` | 护甲防护 | |

## 4. Real names of rings（ring）

Item names are built as "name + 戒指", e.g. "再生戒指".

| English | Chinese | Notes |
|---|---|---|
| `protection` | 防护 | |
| `add strength` | 力量 | |
| `sustain strength` | 力量维持 | |
| `searching` | 搜索 | |
| `see invisible` | 识隐 | |
| `adornment` | 装饰 | |
| `aggravate monster` | 激怒 | |
| `dexterity` | 灵巧 | |
| `increase damage` | 增伤 | |
| `regeneration` | 再生 | |
| `slow digestion` | 缓食 | |
| `teleportation` | 传送 | |
| `stealth` | 潜行 | |
| `maintain armor` | 护甲保养 | |

## 5. Real names of wands / staffs（stick）

Item names are built as "name + 魔杖 / 法杖", e.g. "闪电魔杖", "闪电法杖" (in the original each kind is randomly a wand or a staff).

| English | Chinese | Notes |
|---|---|---|
| `light` | 照明 | |
| `invisibility` | 隐形 | |
| `lightning` | 闪电 | |
| `fire` | 火焰 | |
| `cold` | 寒冰 | |
| `polymorph` | 变形 | |
| `magic missile` | 魔法飞弹 | |
| `haste monster` | 怪物加速 | |
| `slow monster` | 怪物减速 | |
| `drain life` | 吸取生命 | |
| `nothing` | 无用 | |
| `teleport away` | 传离 | |
| `teleport to` | 传近 | |
| `cancellation` | 消魔 | |

## 6. Wand or staff（kind）

| English | Chinese | Notes |
|---|---|---|
| `wand` | 魔杖 | made of metal |
| `staff` | 法杖 | made of wood |

## 7. Weapons（weapon）

Includes the three bolts fired by wands (the original borrows the last entry of the weapon table and renames it bolt / flame / ice for the moment).

| English | Chinese | Notes |
|---|---|---|
| `mace` | 钉锤 | |
| `long sword` | 长剑 | |
| `short bow` | 短弓 | |
| `arrow` | 箭 | |
| `dagger` | 匕首 | |
| `two handed sword` | 双手剑 | |
| `dart` | 飞镖 | |
| `shuriken` | 手里剑 | |
| `spear` | 长矛 | |
| `bolt` | 闪电 | the bolt of a wand of lightning |
| `flame` | 火焰 | the bolt of a wand of fire, dragon fire |
| `ice` | 冰霜 | the bolt of a wand of cold |

## 8. Measure words for weapons（measure）

Used for stacks of several (e.g. "28 支箭"); weapons not listed use "把".

| English | Chinese | Notes |
|---|---|---|
| `mace` | 把 | |
| `long sword` | 把 | |
| `short bow` | 张 | |
| `arrow` | 支 | |
| `dagger` | 把 | |
| `two handed sword` | 把 | |
| `dart` | 支 | |
| `shuriken` | 枚 | |
| `spear` | 支 | |

## 9. Armor（armor）

| English | Chinese | Notes |
|---|---|---|
| `leather armor` | 皮甲 | |
| `ring mail` | 环甲 | |
| `studded leather armor` | 镶钉皮甲 | |
| `scale mail` | 鳞甲 | |
| `chain mail` | 锁子甲 | |
| `splint mail` | 板条甲 | |
| `banded mail` | 条带甲 | |
| `plate mail` | 板甲 | |

## 10. Potion colours（color）

The random looks of potions; also used for random colours while hallucinating and the various "glows <colour>" messages.

| English | Chinese | Notes |
|---|---|---|
| `amber` | 琥珀色 | |
| `aquamarine` | 海蓝色 | |
| `black` | 黑色 | |
| `blue` | 蓝色 | |
| `brown` | 棕色 | |
| `clear` | 透明 | |
| `crimson` | 深红色 | |
| `cyan` | 青色 | |
| `ecru` | 米黄色 | |
| `gold` | 金色 | |
| `green` | 绿色 | |
| `grey` | 灰色 | |
| `magenta` | 品红色 | |
| `orange` | 橙色 | |
| `pink` | 粉红色 | |
| `plaid` | 格子花纹 | |
| `purple` | 紫色 | |
| `red` | 红色 | |
| `silver` | 银色 | |
| `tan` | 棕褐色 | |
| `tangerine` | 橘红色 | |
| `topaz` | 黄玉色 | |
| `turquoise` | 绿松石色 | |
| `vermilion` | 朱红色 | |
| `violet` | 紫罗兰色 | |
| `white` | 白色 | |
| `yellow` | 黄色 | |

## 11. Ring stones（stone）

| English | Chinese | Notes |
|---|---|---|
| `agate` | 玛瑙 | |
| `alexandrite` | 变石 | |
| `amethyst` | 紫水晶 | |
| `carnelian` | 红玉髓 | |
| `diamond` | 钻石 | |
| `emerald` | 祖母绿 | |
| `germanium` | 锗 | |
| `granite` | 花岗岩 | |
| `garnet` | 石榴石 | |
| `jade` | 翡翠 | |
| `kryptonite` | 氪石 | |
| `lapis lazuli` | 青金石 | |
| `moonstone` | 月长石 | |
| `obsidian` | 黑曜石 | |
| `onyx` | 缟玛瑙 | |
| `opal` | 蛋白石 | |
| `pearl` | 珍珠 | |
| `peridot` | 橄榄石 | |
| `ruby` | 红宝石 | |
| `sapphire` | 蓝宝石 | |
| `stibotantalite` | 锑钽矿 | |
| `tiger eye` | 虎眼石 | |
| `topaz` | 黄玉 | |
| `turquoise` | 绿松石 | |
| `taaffeite` | 塔菲石 | |
| `zircon` | 锆石 | |

## 12. Staff woods（wood）

| English | Chinese | Notes |
|---|---|---|
| `avocado wood` | 鳄梨木 | |
| `balsa` | 轻木 | |
| `bamboo` | 竹 | |
| `banyan` | 榕木 | |
| `birch` | 桦木 | |
| `cedar` | 雪松木 | |
| `cherry` | 樱桃木 | |
| `cinnibar` | 朱砂木 | spelled this way in the original |
| `cypress` | 柏木 | |
| `dogwood` | 山茱萸木 | |
| `driftwood` | 浮木 | |
| `ebony` | 乌木 | |
| `elm` | 榆木 | |
| `eucalyptus` | 桉木 | |
| `fall` | 秋木 | |
| `hemlock` | 铁杉木 | |
| `holly` | 冬青木 | |
| `ironwood` | 铁木 | |
| `kukui wood` | 石栗木 | |
| `mahogany` | 桃花心木 | |
| `manzanita` | 熊果木 | |
| `maple` | 枫木 | |
| `oaken` | 橡木 | |
| `persimmon wood` | 柿木 | |
| `pecan` | 山核桃木 | |
| `pine` | 松木 | |
| `poplar` | 杨木 | |
| `redwood` | 红杉木 | |
| `rosewood` | 紫檀木 | |
| `spruce` | 云杉木 | |
| `teak` | 柚木 | |
| `walnut` | 胡桃木 | |
| `zebrawood` | 斑马木 | |

## 13. Wand metals（metal）

| English | Chinese | Notes |
|---|---|---|
| `aluminum` | 铝 | |
| `beryllium` | 铍 | |
| `bone` | 骨 | |
| `brass` | 黄铜 | |
| `bronze` | 青铜 | |
| `copper` | 铜 | |
| `electrum` | 琥珀金 | |
| `gold` | 金 | |
| `iron` | 铁 | |
| `lead` | 铅 | |
| `magnesium` | 镁 | |
| `mercury` | 汞 | |
| `nickel` | 镍 | |
| `pewter` | 白镴 | |
| `platinum` | 铂 | |
| `steel` | 钢 | |
| `silver` | 银 | |
| `silicon` | 硅 | |
| `tin` | 锡 | |
| `titanium` | 钛 | |
| `tungsten` | 钨 | |
| `zinc` | 锌 | |

## 14. Traps（trap）

| English | Chinese | Notes |
|---|---|---|
| `a trapdoor` | 活板门 | falls to the next level |
| `an arrow trap` | 箭矢陷阱 | |
| `a sleeping gas trap` | 催眠瓦斯陷阱 | |
| `a beartrap` | 捕兽夹 | |
| `a teleport trap` | 传送陷阱 | |
| `a poison dart trap` | 毒镖陷阱 | |
| `a rust trap` | 锈蚀陷阱 | |
| `a mysterious trap` | 神秘陷阱 | |

## 15. Fruit（fruit）

The original's fruit name is an option (it can be changed with the `o` command). Only this default one is translated; a name the player sets is shown as it is.

| English | Chinese | Notes |
|---|---|---|
| `slime-mold` | 黏液果 | |

## 16. Item types（type）

Used in "... vanishes as it hits the ground", "you must identify a ...", and so on.

| English | Chinese | Notes |
|---|---|---|
| `potion` | 药水 | |
| `scroll` | 卷轴 | |
| `food` | 食物 | |
| `armor` | 护甲 | |
| `suit of armor` | 护甲 | |
| `ring` | 戒指 | |
| `stick` | 魔杖 | |
| `wand or staff` | 魔杖或法杖 | |
| `ring, wand or staff` | 戒指、魔杖或法杖 | |
| `weapon` | 武器 | |
| `amulet` | 护身符 | |
| `gold` | 金币 | |
| `object` | 物品 | |

## 17. Descriptions of screen characters（ident）

The `/` command asks what a character on the screen is.

| English | Chinese | Notes |
|---|---|---|
| `wall of a room` | 房间的墙 | |
| `gold` | 金子 | |
| `a staircase` | 楼梯 | |
| `door` | 门 | |
| `room floor` | 房间地板 | |
| `you` | 你自己 | |
| `passage` | 通道 | |
| `trap` | 陷阱 | |
| `potion` | 药水 | |
| `scroll` | 卷轴 | |
| `food` | 食物 | |
| `weapon` | 武器 | |
| `solid rock` | 岩石 | |
| `armor` | 护甲 | |
| `the Amulet of Yendor` | 岩德护身符 | |
| `ring` | 戒指 | |
| `wand or staff` | 魔杖或法杖 | |
| `unknown character` | 未知字符 | |

## 18. Causes of death（killer）

Monster kills use the monster names of section 1; the other causes are below.

| English | Chinese | Notes |
|---|---|---|
| `arrow` | 箭矢 | arrow trap |
| `bolt` | 闪电 | your own lightning bolt bouncing back |
| `dart` | 毒镖 | poison dart trap |
| `hypothermia` | 冻僵 | frozen by an ice monster for too long |
| `starvation` | 饥饿 | |
| `Wally the Wonder Badger` | 神奇獾瓦利 | the original's "unknown cause" |

## 19. Verbs when choosing an item（purpose）

The verbs in prompts such as "which object do you want to quaff?".

| English | Chinese | Notes |
|---|---|---|
| `quaff` | 喝 | |
| `read` | 读 | |
| `eat` | 吃 | |
| `wield` | 拿在手上 | |
| `wear` | 穿上 | |
| `put on` | 戴上 | |
| `drop` | 丢下 | |
| `throw` | 投掷 | |
| `zap with` | 挥动 | |
| `call` | 起名 | |
| `identify` | 鉴定 | |

## 20. Item use state（use）

The notes after item names in the pack.

| English | Chinese | Notes |
|---|---|---|
| `being worn` | 穿着 | |
| `weapon in hand` | 手持 | |
| `on left hand` | 左手 | |
| `on right hand` | 右手 | |

## 21. Status line and states（status）

| English | Chinese | Notes |
|---|---|---|
| `Level` | 层 | status line |
| `Gold` | 金币 | status line |
| `Hp` | 生命 | status line |
| `Str` | 力量 | status line |
| `Arm` | 护甲 | status line |
| `Exp` | 经验 | status line |
| `Hungry` | 饥饿 | hunger state |
| `Weak` | 很饿 | hunger state (all three contain "饿", so it is not confused with the strength-related "虚弱") |
| `Faint` | 饿昏 | hunger state |
| `killed` | 被杀 | score list: outcome |
| `quit` | 退出 | score list: outcome |
| `A total winner` | 大获全胜 | score list: outcome |
| `killed with Amulet` | 带着护身符被杀 | score list: outcome |

## 22. Options（option）

The options screen of the `o` command. The English option names in brackets stay as they are (the same spelling as `ROGUEOPTS`).

| English | Chinese | Notes |
|---|---|---|
| `Terse output` | 简短消息 | terse |
| `Flush typeahead during battle` | 战斗时清空预先按下的键 | flush |
| `Show position only at end of run` | 跑步时只显示终点 | jump |
| `Show the lamp-illuminated floor` | 显示灯光照亮的地板 | seefloor |
| `Follow turnings in passageways` | 在通道拐角自动转弯 | passgo |
| `Print out tombstone when killed` | 死亡时显示墓碑 | tombstone |
| `Inventory style` | 物品栏样式 | inven |
| `Name` | 名字 | name |
| `Fruit` | 水果 | fruit |
| `Save file` | 存档文件 | file |
| `True` | 是 | switch value |
| `False` | 否 | switch value |
| `Overwrite` | 覆盖 | inventory style |
| `Slow` | 逐条 | inventory style |
| `Clear` | 清屏 | inventory style |

## 23. Help（help）

The descriptions of the `?` command (the keys on the left are shown as they are). The English column is the part of the original description after the tab; `<dir>` means "then press a direction key" and is shown as "<方向>" in Chinese.

| English | Chinese | Notes |
|---|---|---|
| `prints help` | 显示帮助 | ? |
| `identify object` | 辨认屏幕上的字符 | / |
| `left` | 向左 | h |
| `down` | 向下 | j |
| `up` | 向上 | k |
| `right` | 向右 | l |
| `up & left` | 向左上 | y |
| `up & right` | 向右上 | u |
| `down & left` | 向左下 | b |
| `down & right` | 向右下 | n |
| `run left` | 向左跑 | H |
| `run down` | 向下跑 | J |
| `run up` | 向上跑 | K |
| `run right` | 向右跑 | L |
| `run up & left` | 向左上跑 | Y |
| `run up & right` | 向右上跑 | U |
| `run down & left` | 向左下跑 | B |
| `run down & right` | 向右下跑 | N |
| `run left until adjacent` | 向左跑到有东西为止 | ^H |
| `run down until adjacent` | 向下跑到有东西为止 | ^J |
| `run up until adjacent` | 向上跑到有东西为止 | ^K |
| `run right until adjacent` | 向右跑到有东西为止 | ^L |
| `run up & left until adjacent` | 向左上跑到有东西为止 | ^Y |
| `run up & right until adjacent` | 向右上跑到有东西为止 | ^U |
| `run down & left until adjacent` | 向左下跑到有东西为止 | ^B |
| `run down & right until adjacent` | 向右下跑到有东西为止 | ^N |
| `<SHIFT><dir>: run that way` | Shift+方向：朝那边跑 | |
| `<CTRL><dir>: run till adjacent` | Ctrl+方向：跑到有东西为止 | |
| `fight till death or near death` | 战斗到一方死或濒死 | f |
| `throw something` | 投掷物品 | t |
| `move onto without picking up` | 走过去但不拾取 | m |
| `zap a wand in a direction` | 朝某方向挥动魔杖 | z |
| `identify trap type` | 辨认陷阱种类 | ^ |
| `search for trap/secret door` | 搜索陷阱和暗门 | s |
| `go down a staircase` | 下楼 | > |
| `go up a staircase` | 上楼 | < |
| `rest for a turn` | 休息一回合 | . |
| `pick something up` | 拾取物品 | , |
| `inventory` | 物品栏 | i |
| `inventory single item` | 查看单件物品 | I |
| `quaff potion` | 喝药水 | q |
| `read scroll` | 读卷轴 | r |
| `eat food` | 吃东西 | e |
| `wield a weapon` | 拿起武器 | w |
| `wear armor` | 穿上护甲 | W |
| `take armor off` | 脱下护甲 | T |
| `put on ring` | 戴上戒指 | P |
| `remove ring` | 摘下戒指 | R |
| `drop object` | 丢下物品 | d |
| `call object` | 给物品起名 | c |
| `repeat last command` | 重复上一条命令 | a |
| `print current weapon` | 显示当前武器 | ) |
| `print current armor` | 显示当前护甲 | ] |
| `print current rings` | 显示当前戒指 | = |
| `print current stats` | 显示当前状态 | @ |
| `recall what's been discovered` | 回顾已发现的物品 | D |
| `examine/set options` | 查看 / 设置选项 | o |
| `redraw screen` | 重画屏幕 | ^R |
| `repeat last message` | 重复上一条消息 | ^P |
| `cancel command` | 取消命令 | ESC |
| `save game` | 存档 | S |
| `quit` | 退出 | Q |
| `shell escape` | 暂时回到命令行 | ! |
| `fight till either of you dies` | 战斗到一方死去 | F |
| `print version number` | 显示版本号 | v |
