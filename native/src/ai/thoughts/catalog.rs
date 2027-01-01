//! The wording of every reason, in Chinese and English.
pub(super) fn templates(id: &str) -> Option<(&'static str, &'static str)> {
    Some(match id {
        "game.start" => (
            "开始！目标：一层一层往下走，尽量活得久",
            "Here we go. Goal: go down floor by floor and stay alive",
        ),
        "return.relocate" => (
            "本地搜路已久，读传送卷轴换一区找楼梯",
            "Relocating after a long search for the exit",
        ),
        "get.food" => (
            "那边有吃的，去拿（{n} 步）",
            "Food over there. Going to get it ({n} steps)",
        ),
        "get.gold" => (
            "那边有金子，去拿（{n} 步）",
            "Gold over there. Going to get it ({n} steps)",
        ),
        "get.arrows" => (
            "射出去的箭掉在那边，捡回来（{n} 步）",
            "One of my arrows is over there. Picking it up ({n} steps)",
        ),
        "get.amulet" => (
            "那就是护身符！去拿（{n} 步）",
            "That's the Amulet! Going to get it ({n} steps)",
        ),
        "hunt.go" => (
            "那只{m}打得过（胜算 {p}%），过去打它挣经验",
            "I can beat that {m} ({p}%). Going after it for experience",
        ),
        "fight.attack" => (
            "打旁边这只{m}（胜算 {p}%）",
            "Attacking the {m} next to me ({p}% to win)",
        ),
        "fight.risky" => (
            "这只{m}有点悬（胜算 {p}%），先打着看",
            "This {m} is risky ({p}% to win). Fighting for now",
        ),
        "fight.cornered" => (
            "打不过这只{m}（胜算 {p}%），可又跑不掉，只能拼了",
            "Can't beat this {m} ({p}%) and can't get away. Fighting anyway",
        ),
        "fight.risky_stuck" => (
            "生命 {hp}/{max}，{m}有点悬（胜算 {p}%），跑不掉只能打",
            "Only {hp}/{max} health and the {m} is risky ({p}%), but I can't get away",
        ),
        "fight.blocker" => (
            "这只{m}挡在路上（胜算 {p}%），只好打过去",
            "The {m} is blocking the way ({p}% to win). Fighting through",
        ),
        "fight.wait" => (
            "{m}正朝我走来，站着等它，这样我先出手",
            "The {m} is coming. Waiting here so I strike first",
        ),
        "fight.brace" => (
            "打不过{m}（胜算 {p}%）又跑不掉，站着等它，好先出手",
            "Can't beat or outrun the {m} ({p}%). Waiting so I strike first",
        ),
        "arm.bow" => (
            "{m}正朝我走来，先换上弓，趁它没过来射几箭",
            "The {m} is coming. Switching to my bow to shoot it first",
        ),
        "shoot.far" => (
            "{m}还在远处，朝它射一箭（胜算 {p}%，还有 {n} 支箭）",
            "The {m} is still away. Shooting an arrow ({p}% to win, {n} arrows)",
        ),
        "fight.shoot" => (
            "{m}贴上来了，接着用弓近距离射它（胜算 {p}%）",
            "The {m} is next to me. Shooting it point-blank ({p}% to win)",
        ),
        "arm.melee_fight" => (
            "要近身打{m}了，换回近战武器（胜算 {p}%）",
            "Close fight with the {m}. Switching back to my melee weapon ({p}%)",
        ),
        "arm.melee" => (
            "附近没有要射的怪了，把弓换回近战武器",
            "Nothing left to shoot. Switching back to my melee weapon",
        ),
        "arm.melee_early" => (
            "{m}下一步就到身边，趁现在换回近战武器（胜算 {p}%）",
            "The {m} reaches me next turn. Switching to my melee weapon now ({p}%)",
        ),
        "fight.erratic" => (
            "{m}乱飞着缠上来了，就地打它，飞开了也不追（胜算 {p}%）",
            "The {m} flutters around me. Fighting here, not chasing it ({p}% to win)",
        ),
        "wait.erratic" => (
            "{m}乱飞，追它没用：原地等它自己飞回来",
            "The {m} flies at random. Not chasing; waiting for it here",
        ),
        "ranged.flee" => (
            "{m}会隔空喷火，站着等只会挨烧：往楼梯跑（{n} 步）",
            "The {m} breathes fire from afar. Running for the stairs ({n} steps)",
        ),
        "ranged.approach" => (
            "{m}会隔空喷火，等它过来只会挨烧：冲上去打（胜算 {p}%）",
            "The {m} breathes fire from afar. Rushing in to fight it ({p}% to win)",
        ),
        "ranged.dodge" => (
            "别和{m}站在一条直线上，它会喷火：挪开一步",
            "Stepping out of the {m}'s line of fire",
        ),
        "ranged.wait" => (
            "躲在{m}喷不到火的地方，等它过来再打（胜算 {p}%）",
            "Out of the {m}'s line of fire, waiting for it to come ({p}% to win)",
        ),
        "ice.go" => (
            "{m}会把人冻住，不能近身打：走到能射它的地方（{n} 步）",
            "The {m} freezes you up close. Going where I can shoot it ({n} steps)",
        ),
        "ice.bow" => (
            "从远处射{m}挣经验，先换上弓",
            "Shooting the {m} from afar for experience. Switching to my bow",
        ),
        "ice.shoot" => (
            "{m}离得够远，走过来之前多半就被射死：射它（胜算 {p}%）",
            "The {m} will likely die before it reaches me. Shooting ({p}% to win)",
        ),
        "ice.flee" => (
            "{m}会把人冻住、冻久了会死，我又没箭：往楼梯跑（{n} 步）",
            "The {m} can freeze me to death; no arrows. To the stairs ({n} steps)",
        ),
        "ice.avoid" => (
            "{m}多半睡着（贴着它也不会醒），近身只有 {p}%：走开一步",
            "The {m} is likely asleep. Only {p}% up close: stepping away",
        ),
        "ice.run" => (
            "{m}会冻死人，近身只有 {p}%：不和它打，往楼梯跑（{n} 步）",
            "The {m} can freeze me ({p}% up close). Running to the stairs ({n} steps)",
        ),
        "quaff.heal" => (
            "生命只剩 {hp}/{max}，喝{pot}（胜算 {p0}%→{p1}%）",
            "Only {hp}/{max} health. Drinking a {pot} ({p0}%→{p1}%)",
        ),
        "quaff.heal_early" => (
            "等级还低，{pot}回不了几点血：现在喝掉涨生命上限",
            "Low level: a {pot} heals little. Drinking it now for max health",
        ),
        "quaff.heal_spare" => (
            "{pot}有富余：满血时喝掉，生命上限能涨一点",
            "A spare {pot}: at full health it raises my max health",
        ),
        "quaff.strength" => (
            "喝{pot}：力量 {a}→{b}，打得更准更重",
            "Drinking a {pot}: strength {a}→{b}, better hits",
        ),
        "quaff.restore" => (
            "力量被毒掉了（{a}，本来 {b}），喝{pot}补回来",
            "Poison cut my strength ({a} of {b}). A {pot} fixes it",
        ),
        "quaff.level" => (
            "喝{pot}，直接升到 {d} 级",
            "Drinking a {pot}: straight up to level {d}",
        ),
        "quaff.haste" => (
            "{m}难打（胜算 {p0}%），喝加速药水：这几回合我动两次",
            "The {m} is tough ({p0}%). Haste potion: I act twice a turn for a while",
        ),
        "read.armor" => (
            "读{scr}：护甲更结实（防护 {a}→{b}）",
            "Reading a {scr}: tougher armor (armor {a}→{b})",
        ),
        "read.weapon" => (
            "读{scr}：手里的{wp}更好用了",
            "Reading a {scr}: my {wp} gets better",
        ),
        "read.protect" => (
            "读{scr}：以后护甲不怕生锈",
            "Reading a {scr}: my armor can no longer rust",
        ),
        "read.uncurse" => (
            "{arm}被诅咒了放不下，读解除诅咒卷轴解开",
            "My {arm} is cursed and stuck. Reading remove curse",
        ),
        "read.map" => (
            "去楼梯的路被暗门隔开了，读{scr}：整层的暗门都会现形",
            "Hidden doors block the stairs. Reading a {scr}",
        ),
        "read.confuse" => (
            "{m}难打（胜算 {p0}%），先读迷惑卷轴：打中它就乱走",
            "The {m} is tough ({p0}%). Confusion scroll: my next hit confuses it",
        ),
        "read.hold" => (
            "被{m}堵住了，读定身卷轴：身边的怪物全定在原地",
            "Cornered by the {m}. Hold scroll: everything near me freezes",
        ),
        "read.teleport" => (
            "打不过{m}又跑不掉，读传送卷轴换个地方",
            "Can't beat or outrun the {m}. Teleport scroll: jump elsewhere",
        ),
        "scare.drop" => (
            "打不过{m}：把恐吓卷轴丢在脚下，站上面它不敢打我",
            "Can't beat the {m}. On a dropped scare scroll it won't attack",
        ),
        "scare.fight" => (
            "站在卷轴上{m}不敢还手，放心打它",
            "Standing on the scroll, the {m} dares not hit back. Attacking",
        ),
        "scare.rest" => (
            "站在卷轴上很安全，歇到满血再走（{hp}/{max}）",
            "Safe on the scroll. Resting to full health first ({hp}/{max})",
        ),
        "scare.leave" => (
            "安全了。这张卷轴再捡会化成灰，留在这里",
            "Safe now. The scroll would crumble if picked up again, so I leave it",
        ),
        "equip.wield" => (
            "换上{wp}，比{oldw}厉害（平均胜算 {p0}%→{p1}%）",
            "Wielding the {wp}: beats my {oldw} ({p0}%→{p1}% avg)",
        ),
        "equip.takeoff" => (
            "{arm}更结实，先把身上的{old}脱下来",
            "The {arm} is tougher. Taking off my {old} first",
        ),
        "equip.wear" => (
            "穿上{arm}（防护 {a}→{b}）",
            "Putting on the {arm} (armor {a}→{b})",
        ),
        "rust.off" => (
            "{m}只会锈坏护甲、伤不了人：先脱掉护甲再打",
            "The {m} only rusts armor and can't hurt me. Armor off first",
        ),
        "rust.on" => (
            "{m}解决了，把{arm}穿回去",
            "The {m} is dealt with. Putting my {arm} back on",
        ),
        "rust.redress" => (
            "{m}正朝我走来，先把{arm}穿回去",
            "The {m} is coming. Putting my {arm} back on first",
        ),
        "get.item" => (
            "那边有{it}，去拿（{n} 步）",
            "There is a {it} over there. Going to get it ({n} steps)",
        ),
        "pack.drop" => (
            "背包满了：丢掉用不上的{it}腾地方",
            "Pack full. Dropping the {it} I have no use for",
        ),
        "pack.room_amulet" => (
            "背包满了捡不起护身符：先挪开一步，丢掉一件再回来",
            "Pack full, can't pick up the Amulet. Stepping aside to drop something",
        ),
        "nap.read" => (
            "读睡眠卷轴睡一觉：原版有个怪癖，睡醒后怪物打我没那么准",
            "Sleep scroll: by a quirk of the original, monsters miss me more after I wake",
        ),
        "nap.trap" => (
            "去踩催眠陷阱睡一觉：睡醒后怪物打我没那么准（{n} 步）",
            "Stepping on a sleep trap: after waking, monsters miss me more ({n} steps)",
        ),
        "nap.delay" => (
            "口粮留到醒来再吃，趁这里安静搜一搜。醒来后怪物较难打中我",
            "Saving a ration for when I wake up. Searching while it is quiet. Foes hit less often after I wake",
        ),
        "nap.eat" => (
            "趁还没饿先吃：一变饿，怪物打我又会变准",
            "Eating before I get hungry: hunger would make monsters hit me more",
        ),
        "fight.held" => (
            "被捕蝇草抓住了，走不了，只能打它",
            "The flytrap has me. Can't move, so I attack it",
        ),
        "flee.stairs" => (
            "打不过这只{m}（胜算 {p}%），往楼梯跑（{n} 步）",
            "Can't beat this {m} ({p}%). Running for the stairs ({n} steps)",
        ),
        "flee.lowhp" => (
            "生命 {hp}/{max}，{m}有点悬（{p}%），去楼梯（{n} 步）",
            "{hp}/{max} health, {m} is risky ({p}%). To the stairs ({n} steps)",
        ),
        "flee.descend" => (
            "到楼梯了，下楼甩掉它",
            "Reached the stairs. Going down to lose it",
        ),
        "stairs.retreat" => (
            "打{m}没把握（胜算 {p}%），先退到楼梯上再打（{n} 步）",
            "The {m} is a risky fight ({p}%). To the stairs first ({n} steps)",
        ),
        "stairs.wait" => (
            "站在楼梯上等{m}过来：情况不妙随时能下楼",
            "Waiting on the stairs for the {m}. I can leave the moment it goes badly",
        ),
        "stairs.fight" => (
            "站在楼梯上打{m}：它这回合打不死我（生命 {hp}/{max}）",
            "Fighting the {m} from the stairs. It can't kill me this turn ({hp}/{max})",
        ),
        "stairs.escape" => (
            "{m}这回合可能打死我（生命 {hp}），下楼，它跟不来",
            "The {m} could kill me this turn ({hp} left). Downstairs: it can't follow",
        ),
        "stairs.escape_up" => (
            "{m}这回合可能打死我（生命 {hp}），上楼，它跟不来",
            "The {m} could kill me this turn ({hp} left). Upstairs: it can't follow",
        ),
        "stairs.leave" => (
            "打{m}没把握（{p}%），趁它没贴上来先下楼",
            "Little chance against the {m} ({p}%). Going down before it reaches me",
        ),
        "stairs.leave_up" => (
            "打{m}没把握（{p}%），趁它没贴上来先上楼",
            "Little chance against the {m} ({p}%). Going up before it reaches me",
        ),
        "stairs.base" => (
            "新的一层：先去楼梯边，确认路通了再回来拿东西（{n} 步）",
            "New floor: checking I can reach the stairs before anything else ({n} steps)",
        ),
        "stairs.open" => (
            "去楼梯的路被暗门隔开了：先去把它找出来（{n} 步）",
            "A hidden door cuts me off from the stairs. Finding it first ({n} steps)",
        ),
        "stairs.open_search" => (
            "这面墙后面有通往楼梯的暗门，搜一搜",
            "A hidden door to the stairs is behind this wall. Searching",
        ),
        "flee.ascend" => (
            "到楼梯了，带着护身符上楼甩掉它",
            "Reached the stairs. Going up with the Amulet to lose it",
        ),
        "search.item" => (
            "{it}在暗门后面走不到：去那边找暗门（{n} 步）",
            "Behind a hidden door: the {it}. Going to search ({n} steps)",
        ),
        "search.item_here" => (
            "{it}就在这面墙后面，搜一搜暗门",
            "The {it} is behind this wall. Searching for a hidden door",
        ),
        "zap.away" => (
            "打不过{m}又跑不掉：用魔杖把它传送到别处",
            "Can't beat or outrun the {m}. My wand sends it somewhere else",
        ),
        "zap.slow_dance" => (
            "{m}贴上来了：先用魔杖让它变慢，再打一下退一步",
            "The {m} is on me. Slowing it first, then one blow, one step back",
        ),
        "hitrun.saw_slow" => (
            "{m}隔一回合才动一下：刚才那根是减速魔杖。退开一格",
            "The {m} moves only every other turn. That wand slows monsters. Stepping back",
        ),
        "hitrun.wait" => (
            "{m}变慢了，等它自己走过来",
            "The {m} is slow. Letting it come to me",
        ),
        "hitrun.leave" => (
            "{m}变慢了，追不上我：直接去楼梯",
            "The {m} is too slow to follow. Walking to the stairs",
        ),
        "zap.slow" => (
            "打不过{m}又跑不掉：用魔杖让它变慢，隔一回合才动一次",
            "Can't beat or outrun the {m}. My wand slows it down",
        ),
        "zap.bolt" => (
            "打不过{m}又跑不掉：用魔杖射它（胜算 {p0}%→{p1}%）",
            "Can't beat or outrun the {m}. Wand blast ({p0}%→{p1}%)",
        ),
        "zap.missile" => (
            "打不过{m}又跑不掉：用魔法飞弹魔杖打它（{p0}%→{p1}%）",
            "Can't beat or outrun the {m}. Magic missile ({p0}%→{p1}%)",
        ),
        "zap.drain" => (
            "打不过{m}：用吸取生命魔杖，我和怪一起掉血（{p0}%→{p1}%）",
            "Can't beat the {m}. Draining life from all here ({p0}%→{p1}%)",
        ),
        "zap.poly" => (
            "打不过{m}，赌一把：用魔杖把它变成别的怪物（{p0}%→{p1}%）",
            "Can't beat the {m}. Gamble: polymorph it ({p0}%→{p1}%)",
        ),
        "zap.cancel" => (
            "打不过{m}又跑不掉：用魔杖去掉它的特殊本事",
            "Can't beat or outrun the {m}. My wand strips its powers",
        ),
        "zap.contact" => (
            "朝刚才碰到东西的那一格用杖",
            "Aim my wand at the cell where I just made contact",
        ),
        "eat.hungry" => ("饿了，吃点东西", "Hungry. Eating"),
        "food.none" => (
            "饿了，可是没吃的了：别的都不管，往下走找吃的",
            "Hungry with no food left. Heading down to find some",
        ),
        "rest.stairs" => (
            "到楼梯上歇：有怪来了随时能走（{n} 步）",
            "Resting on the stairs, so I can leave if anything shows up ({n} steps)",
        ),
        "rest.search" => (
            "生命没满（{hp}/{max}），原地搜一搜等回满，顺便找暗门",
            "Health {hp}/{max}. Searching in place until full (may find a hidden door)",
        ),
        "rest.search_stairs" => (
            "生命没满（{hp}/{max}），在楼梯上搜一搜等回满再走",
            "Health not full ({hp}/{max}). Searching on the stairs until full before moving on",
        ),
        "rest.blocker" => (
            "{m}挡在路上，我先歇到满血再说（生命 {hp}/{max}）",
            "The {m} blocks the way. Resting to full health first ({hp}/{max})",
        ),
        "block.wait" => (
            "{m}挡在唯一的路上，我打不过它（胜算 {p}%）：先不去惹它，等等看",
            "The {m} blocks the only way; I can't beat it ({p}%). Leaving it alone",
        ),
        "stairs.go" => (
            "这一层没什么要做的了，去楼梯（{n} 步）",
            "Nothing left to do here. Heading to the stairs ({n} steps)",
        ),
        "stairs.budget" => (
            "在这一层待得够久了（{t} 回合），去楼梯（{n} 步）",
            "Spent long enough on this floor ({t} turns). Heading to the stairs ({n} steps)",
        ),
        "stairs.descend" => ("下楼，去第 {d} 层", "Going down to floor {d}"),
        "stairs.ascend" => (
            "带着护身符往上走，回第 {d} 层",
            "Carrying the Amulet up to floor {d}",
        ),
        "stairs.out" => (
            "带着护身符走上最后一段楼梯，出去了！",
            "Up the last stairs and out, with the Amulet!",
        ),
        "unseen.aid" => (
            "有看不见的敌人在近处，先喝药争取反击的机会",
            "An unseen foe is close. Drinking a potion to give myself a chance to fight back",
        ),
        "search.hidden" => (
            "路被堵住了，这面墙后面有暗门，搜一搜",
            "The way is blocked. There's a hidden door here, so I search",
        ),
        "search.go" => (
            "去那边找暗门（{n} 步）",
            "Going over there to look for a hidden door ({n} steps)",
        ),
        "avoid.trap" => ("前面有陷阱，绕过去", "A trap ahead. Going around it"),
        "state.confused" => (
            "头晕，走不直：原地等它过去",
            "Dizzy and can't walk straight. Waiting it out",
        ),
        "sys.prompt" => (
            "游戏在问问题，先回答它",
            "The game is asking something. Answering",
        ),
        "sys.error" => (
            "我的程序出错了，这一局到此为止",
            "My program hit an error. Ending this game",
        ),
        "ring.on" => ("戴上{it}", "Putting on the {it}"),
        "ring.off" => ("摘下{it}", "Taking off the {it}"),
        "stairs.trapdoor" => (
            "那边有陷阱门，比楼梯近：踩上去直接到下一层（{n} 步）",
            "A trapdoor is closer than the stairs. It drops me a floor ({n} steps)",
        ),
        "flee.trapdoor" => (
            "打不过{m}（胜算 {p}%），去踩陷阱门掉到下一层（{n} 步）",
            "Can't beat the {m} ({p}%). Taking the trapdoor down ({n} steps)",
        ),
        "flee.teleport_trap" => (
            "打不过{m}（胜算 {p}%），去踩传送陷阱换个地方（{n} 步）",
            "Can't beat the {m} ({p}%). Using the teleport trap ({n} steps)",
        ),
        "hitrun.wheel" => (
            "快退到墙边了，趁{m}可能还没动，先绕到侧面",
            "Near the wall. Trying to sidestep before the {m} moves",
        ),
        "hitrun.bend" => (
            "沿通道拐弯，试着让{m}追到刚才的位置",
            "Turning the corner to let the {m} follow into my old spot",
        ),
        "hitrun.maybe_back" => (
            "{m}刚才没还手，可能变慢了，退一步看看",
            "The {m} didn't hit back. It might be slow. Stepping away",
        ),
        "hitrun.maybe_hit" => (
            "{m}刚追上来，或许来得及打它一下",
            "The {m} just caught up. I may have time for a swing",
        ),
        "hitrun.hit" => (
            "{m}这一回合不动：打它一下",
            "The {m} won't move this turn. Hitting it",
        ),
        "hitrun.back" => (
            "{m}这一回合要动：退开一格，它打不到我",
            "The {m} moves this turn. Stepping back so it can't hit me",
        ),
        "zap.drain_kill" => (
            "吸取生命能把这里的怪（{n} 只）全部打死：现在就放",
            "Drain life will kill all {n} monsters here. Using it now",
        ),
        "throw.far" => (
            "{m}走过来了：扔投掷物（还有 {n} 件，这样打赢 {p}%）",
            "The {m} is coming. Throwing at it ({n} left, {p}% to win)",
        ),
        "get.thrown" => (
            "捡回扔出去的东西（{n} 步）",
            "Picking up what I threw ({n} steps)",
        ),
        "explore.retry_door" => (
            "没有别的路了，再试一次先前绕开的门（{n} 步）",
            "No other route left. Trying a skipped door again ({n} steps)",
        ),
        "explore.door" => (
            "去看看那扇门外面通到哪里（{n} 步）",
            "Going to see where that door leads ({n} steps)",
        ),
        "explore.passage" => (
            "顺着通道往前走，看看通到哪里（{n} 步）",
            "Following the corridor to see where it goes ({n} steps)",
        ),
        "explore.dark" => (
            "这间房是暗的，走一走看看里面有什么（{n} 步）",
            "This room is dark. Walking around to see what's in it ({n} steps)",
        ),
        "explore.stairs" => (
            "还没找到楼梯，接着探路（{n} 步）",
            "Haven't found the stairs yet. Exploring on ({n} steps)",
        ),
        "explore.monster" => (
            "刚才有怪物挡着的地方还没看清，过去看看（{n} 步）",
            "A monster was in the way there. Going back to check that spot ({n} steps)",
        ),
        "unseen.hit" => (
            "有看不见的东西在打我：朝它可能在的那一格打",
            "Something I can't see is hitting me. Swinging where it might be",
        ),
        "unseen.see" => (
            "有看不见的东西在打我：喝识隐药水把它照出来",
            "Something invisible is hitting me. Drinking see invisible",
        ),
        "unseen.hold" => (
            "看不见是谁在打我，读定身卷轴试着困住附近的敌人",
            "I can't see my attacker. Trying a hold scroll to freeze nearby enemies.",
        ),
        "unseen.flee" => (
            "有看不见的东西在打我：先离开这里",
            "Something I can't see is hitting me. Getting away from here",
        ),
        "mimic.check" => (
            "前面那件东西可能是拟态怪变的，生命不够（{hp}/{max}），先歇",
            "That item might be a mimic and I'm low ({hp}/{max}). Resting first",
        ),
        "dark.enter" => (
            "要进一间没看过的暗房，生命不够（{hp}/{max}），先在门外歇",
            "About to enter an unseen dark room at {hp}/{max}. Resting outside first",
        ),
        "explore.reach" => (
            "楼梯看见了，可还不知道怎么过去：先去没走过的地方看看（{n} 步）",
            "I can see the stairs but not a way there. Exploring first ({n} steps)",
        ),
        "explore.amulet" => (
            "护身符还没见到，把这一层看完（{n} 步）",
            "No sign of the Amulet yet. Looking over the whole level ({n} steps)",
        ),
        "search.rest_spot" => (
            "楼梯还没找到：先去搜索站位（{n} 步）再歇，歇的时候顺带搜",
            "Stairs still unknown. Walking to a search spot ({n} steps) to rest there, searching as I rest",
        ),
        "search.gap" => (
            "通道走到这儿断了，多半藏着路：搜一搜（第 {n} 次）",
            "The corridor stops here. Likely a hidden way on. Searching (try {n})",
        ),
        "search.deadend" => (
            "去那条通道的断头搜一搜（{n} 步）",
            "Going to search at the corridor's dead end ({n} steps)",
        ),
        "search.door_out" => (
            "这扇门外面没有路，肯定藏着：搜（第 {n} 次）",
            "This door opens onto nothing. A hidden passage for sure. Searching (try {n})",
        ),
        "search.seam" => (
            "楼梯还没找到，补搜附近可能遗漏的出口（最多 {n} 次）",
            "Stairs still unknown. Checking for a missed exit nearby (up to {n} searches)",
        ),
        "search.sweep" => (
            "楼梯仍没找到，补搜附近遗漏的墙段（最多 {n} 次）",
            "Stairs still unknown. Checking a missed stretch of wall (up to {n} searches)",
        ),
        "search.wall" => (
            "这面墙后面多半还有房间：沿墙搜一搜（第 {n} 次）",
            "Probably another room behind this wall. Searching along it (try {n})",
        ),
        "search.only" => (
            "没去过的地方只剩这一处能通：搜到找出来为止",
            "This is the only place the rest can connect. Searching until I find it",
        ),
        "search.spot" => (
            "去那边搜暗门（{n} 步）",
            "Going over there to search for a hidden way ({n} steps)",
        ),
        "trap.door.use" => (
            "那是个活板门，跳下去就到下一层（{n} 步）",
            "That's a trapdoor. Dropping through it to the next floor ({n} steps)",
        ),
        "trial.read" => (
            "试读一张没读过的卷轴（有 {n} 张）",
            "Trying an unread scroll ({n} of them)",
        ),
        "trial.quaff" => (
            "试喝一瓶没喝过的药水（有 {n} 瓶）",
            "Trying an unknown potion ({n} of them)",
        ),
        "trial.zap" => (
            "{m}打不过我：拿没认出的魔杖朝它试一下",
            "The {m} is no match for me. Trying an unknown wand on it",
        ),
        "state.blind" => (
            "看不见了，身边也没有怪：原地等眼睛好",
            "I'm blind and nothing is near. Waiting until I can see again",
        ),
        "quaff.flat" => (
            "现在少几点力量也不影响近战，喝毒药解除幻觉，省下等候的口粮",
            "Losing a few strength points would keep my melee bonuses. Use poison to clear the visions and save food",
        ),
        "quaff.clear" => (
            "幻觉还要持续很久，喝强效治疗药恢复清醒",
            "These visions could last a long time. Clear them with extra healing",
        ),
        "quaff.survive" => (
            "只剩 {hp}/{max} 生命，一击很难打倒{m}，先喝{pot}扛住还击",
            "At {hp}/{max} health, one blow is unlikely to finish the {m}. Drink a {pot} to survive the reply",
        ),
        "quaff.threshold" => (
            "前面的房门还没进过，先喝{pot}，尽量别惊醒屋里的怪物",
            "A new doorway ahead. Drink a {pot} to slip in quietly",
        ),
        "state.halluc" => (
            "眼前全是幻象，认不出哪里是楼梯：原地等它过去",
            "Everything looks strange and I can't tell where the stairs are. Waiting it out",
        ),
        "trial.cure" => (
            "看不见了：喝认得的药治好眼睛",
            "I'm blind. Drinking a potion I know cures it",
        ),
        "trial.identify" => (
            "读{scr}，认一认背包里没认出的东西",
            "Reading the {scr} on something I don't know yet",
        ),
        "gamble.zap" => (
            "打不过{m}（{p0}%），赌一把：朝它放没认出的魔杖（估计 {p1}%）",
            "Can't beat the {m} ({p0}%). Gambling on an unknown wand ({p1}%)",
        ),
        "gamble.quaff" => (
            "打不过{m}（{p0}%），赌一把：喝没认出的药水（估计 {p1}%）",
            "Can't beat the {m} ({p0}%). Gambling on an unknown potion ({p1}%)",
        ),
        "gamble.read" => (
            "打不过{m}（{p0}%），赌一把：读没读过的卷轴（估计 {p1}%）",
            "Can't beat the {m} ({p0}%). Gambling on an unread scroll ({p1}%)",
        ),
        "map.read" => (
            "这层的楼梯还没影儿，读魔法地图卷轴省下找路的工夫",
            "No stairs in sight. Reading the magic mapping scroll to save the search",
        ),
        "explore.light" => (
            "用照明魔杖看清暗房里还没探过的地面",
            "Lighting this room to inspect the unexplored floor",
        ),
        "flee.explore" => (
            "打不过{m}，楼梯还没找到：带着它往没去过的地方走",
            "Can't beat the {m}, no stairs yet. Leading it on into unexplored ground",
        ),
        "flee.held_stairs" => (
            "被{m}抓住了，可我正站在楼梯上：直接离开这一层（胜算 {p}%）",
            "Held by the {m}, but I'm on the stairs. Leaving this floor ({p}%)",
        ),
        "flee.heal" => (
            "{m}跟得上我，可我一直走它就打不着：边走边回血（{hp}/{max}）",
            "The {m} can follow but not strike while I keep walking. Healing on the move ({hp}/{max})",
        ),
        "flee.beat" => (
            "打不过{m}（胜算 {p}%），我能先到楼梯：就走（{n} 步）",
            "Can't beat the {m} ({p}%), but I'll reach the stairs first ({n} steps)",
        ),
        "flee.kite" => (
            "{m}比我快，但我能一路不让它贴身：去楼梯（{n} 步）",
            "The {m} is faster, but I can keep out of reach to the stairs ({n} steps)",
        ),
        "stairs.return_up" => (
            "回家的路上不打没把握的仗：{m}过来了（胜算 {p}%），上楼",
            "On the way home I skip risky fights. The {m} is coming ({p}%). Going up",
        ),
        "stairs.floor" => (
            "生命只剩 {hp}/{max}，这一仗赢面不大（{p}%）：从楼梯走",
            "Down to {hp}/{max} with only {p}% to win. Leaving by the stairs",
        ),
        "stairs.lock" => (
            "{m}在找我，打不过（胜算 {p}%）：直接去楼梯（{n} 步）",
            "The {m} hunts me; I can't win ({p}%). Straight to the stairs ({n} steps)",
        ),
        "block.never" => (
            "{m}睡在唯一的路上，打它必输（胜算 {p}%）：不碰它，等着",
            "The {m} sleeps on my only way; I can't win ({p}%). Leaving it be",
        ),
        "block.away" => (
            "先离开睡着的{m}身边，别把它吵醒",
            "Stepping away from the sleeping {m} so it doesn't wake",
        ),
        "block.aim" => (
            "挪一步，用魔杖对准挡路的{m}",
            "One step to line up my wand on the {m} that blocks the way",
        ),
        "block.zap" => (
            "用魔杖把挡路的{m}弄走",
            "Using a wand to get the {m} out of my way",
        ),
        "block.teleport" => (
            "挡路的{m}弄不走：读传送卷轴换个地方",
            "Can't get past the {m}. Reading teleportation to land elsewhere",
        ),
        "rest.away" => (
            "先离开睡着的{m}身边再歇，别把它吵醒",
            "Moving away from the sleeping {m} before resting",
        ),
        "rest.first" => (
            "去楼梯要经过睡着的{m}，先在这里歇满（{hp}/{max}）",
            "The stairs route passes the sleeping {m}. Resting here first ({hp}/{max})",
        ),
        "rest.go_stairs" => (
            "这么深的地方只在楼梯上歇：先去楼梯（{n} 步）",
            "This deep I only rest on the stairs. Going there first ({n} steps)",
        ),
        "rescue.stairs" => (
            "正站在楼梯上：不用道具，直接离开这一层",
            "I'm on the stairs. No need for items; leaving this floor",
        ),
        "search.amulet" => (
            "护身符在暗门后面走不到：去那边找暗门（{n} 步）",
            "The Amulet is behind a hidden door. Going over to search for it ({n} steps)",
        ),
        "search.amulet_here" => (
            "护身符就在这面墙后面，搜一搜暗门",
            "The Amulet is behind this wall. Searching for a hidden door",
        ),
        "get.amulet_onway" => (
            "护身符就在去楼梯的路上（多走 {a} 步）：顺手拿上（{n} 步）",
            "The Amulet is on my way to the stairs ({a} extra steps). Grabbing it ({n} steps)",
        ),
        "get.amulet_hunted" => (
            "{m}还远：抢先去拿护身符（{n} 步）",
            "The {m} is still far off. Grabbing the Amulet first ({n} steps)",
        ),
        "carry.hunt" => (
            "护身符在{m}身上，它睡着、打得过：去打它",
            "The {m} has the Amulet and is asleep. I can beat it: attacking",
        ),
        "carry.wait" => (
            "护身符在{m}身上：站着等它过来",
            "The {m} has the Amulet. Waiting here for it to come to me",
        ),
        "carry.scare" => (
            "护身符在{m}身上：丢下恐吓卷轴站上去，打死它",
            "The {m} has the Amulet. Standing on a dropped scare scroll to kill it",
        ),
        "carry.poly" => (
            "护身符在{m}身上：隔着距离把它变成别的怪物",
            "The {m} has the Amulet. Polymorphing it from a distance",
        ),
        "rest.near_trap" => (
            "先走到传送陷阱旁边再歇（{n} 步）：来了打不过的就踩上去",
            "Resting next to a teleport trap ({n} steps): if trouble comes, I step on it",
        ),
        "state.confused_stand" => (
            "头晕走不直，不逃：原地打这只{m}（胜算 {p}%）",
            "Dizzy, so no running: fighting the {m} where I stand ({p}%)",
        ),
        "state.confused_wait" => (
            "头晕走不直，{m}就在附近：不乱走，原地等",
            "Dizzy and the {m} is close. Not stumbling around; waiting here",
        ),
        "cut.trapdoor" => (
            "楼梯被暗门隔开了，这一侧有陷阱门：走它下楼（{n} 步）",
            "The stairs are cut off, but there's a trapdoor on my side. Taking it ({n} steps)",
        ),
        "cut.search_on" => (
            "{m}在过来，可楼梯还没找到：站在这里接着找暗门",
            "The {m} is coming, but the stairs are still hidden. Searching on",
        ),
        "cut.walk_on" => (
            "{m}在过来：先接着走到找暗门的地方（{n} 步）",
            "The {m} is coming. Moving on to my search spot ({n} steps)",
        ),
        "kit.aim" => (
            "挪一步对准{m}，好放魔杖",
            "Stepping to line up a wand on the {m}",
        ),
        "scare.back" => (
            "回到丢下的恐吓卷轴上（不捡），站桩打{m}",
            "Stepping back onto my scare scroll (not picking it up) to fight the {m}",
        ),
        "scare.back_go" => (
            "{m}追来了：回丢下的恐吓卷轴那里（{n} 步）",
            "The {m} is coming. Heading back to my scare scroll ({n} steps)",
        ),
        "scare.confused" => (
            "站在恐吓卷轴上头晕：不挥不走，等它过去",
            "Dizzy on the scare scroll. Not swinging or moving until it passes",
        ),
        "quaff.levit" => (
            "喝浮空药水，飘过睡着的强怪（{n} 步）",
            "Quaffing levitation to float past the sleeping monster ({n} steps)",
        ),
        "zap.poly_cross" => (
            "隔着门把睡着的{m}变形，免得进门吵醒它",
            "Polymorphing the sleeping {m} through the door instead of waking it",
        ),
        "poly.step_away" => (
            "变出来的{m}睡着、凶恶：先退开一格",
            "The new {m} is asleep and mean. Stepping away first",
        ),
        "levit.wait" => (
            "还浮在空中：等落地再说",
            "Still levitating. Waiting to land first",
        ),
        "zap.cancel_dragon" => (
            "龙冲我来了：放取消魔杖，它就喷不了火",
            "The dragon is coming. Cancelling it so it can't breathe fire",
        ),
        "zap.cancel_cross" => (
            "隔着门取消睡着的{m}，进门以后它就伤不了我",
            "Cancelling the sleeping {m} through the door before going in",
        ),
        "throw.confuse" => (
            "手在发光：朝{m}扔一件东西，打中它就头晕",
            "My hands glow. Throwing something at the {m} to confuse it",
        ),
        "hitrun.stand" => (
            "没地方退：站着和{m}换一下（生命 {hp}）",
            "Nowhere to step back. Trading one round with the {m} ({hp} HP)",
        ),
        "quaff.level_deep" => (
            "要下第 22 层了：先喝掉升级药水",
            "About to go down to floor 22. Drinking the raise-level potion first",
        ),
        "stuck.noeffect" => (
            "这一步没走成，换个办法",
            "That move did nothing. Trying something else",
        ),
        "stuck.replan" => (
            "好一阵子没进展了，换个目标",
            "No progress for a while. Picking a new goal",
        ),
        "stuck.force_descend" => (
            "还是没进展：别的都不管了，直接找楼梯下楼",
            "Still no progress. Forgetting everything else and heading down",
        ),
        "stuck.search" => (
            "找不到路，到处搜一搜暗门",
            "Can't find a way. Searching around for hidden doors",
        ),
        "stuck.random_walk" => (
            "实在没办法，随便走走看",
            "Out of ideas. Wandering at random",
        ),
        "stuck.give_up" => (
            "怎么都走不出去，放弃这一局",
            "I can't get anywhere. Giving up this game",
        ),
        "stuck.prompt" => (
            "被一个问题卡住出不来，放弃这一局",
            "Stuck in a prompt I can't leave. Giving up this game",
        ),
        "limit.turns" => (
            "这一局太长了（已经 {n} 回合），到此为止",
            "This game has gone on too long ({n} turns). Stopping here",
        ),
        "limit.steps" => (
            "这一局太长了（已经 {n} 步），到此为止",
            "This game has gone on too long ({n} steps). Stopping here",
        ),
        _ => return None,
    })
}
