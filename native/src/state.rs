//! The complete state of a game as text. `Game.state_digest` in core/ hashes the same text.
use std::fmt::Write;

use crate::dungeon::{Coord, RoomId};
use crate::inventory::Identification;
use crate::item_tables::{
    ARM_INFO, ObjectKind, POT_INFO, RING_INFO, SCR_INFO, THINGS_PROB, WEAP_INFO, WS_INFO,
};
use crate::items::Item;
use crate::level::{Destination, Level, Monster};
use crate::screen::HUNGER;
use crate::world::World;
use pyo3::{
    Python,
    types::{PyAnyMethods, PyString, PyStringMethods},
};

fn quoted(s: &str) -> String {
    // CPython determines printability using its Unicode database. This preserves
    // the interpreter's exact repr for non-ASCII player names and inventory labels.
    if !s.is_ascii() {
        return Python::attach(|py| {
            PyString::new(py, s)
                .repr()
                .unwrap()
                .to_str()
                .unwrap()
                .to_owned()
        });
    }
    let q = if s.contains('\'') && !s.contains('"') {
        '"'
    } else {
        '\''
    };
    let mut out = String::with_capacity(s.len() + 2);
    out.push(q);
    for c in s.chars() {
        match c {
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            '\\' => out.push_str("\\\\"),
            x if x == q => {
                out.push('\\');
                out.push(c);
            }
            x if x.is_ascii_control() => write!(out, "\\x{:02x}", x as u32).unwrap(),
            _ => out.push(c),
        }
    }
    out.push(q);
    out
}
fn ch(c: char) -> String {
    let mut buf = [0; 4];
    quoted(c.encode_utf8(&mut buf))
}
fn option(s: Option<&str>) -> String {
    s.map_or_else(|| "None".into(), quoted)
}
fn number(s: Option<u32>) -> String {
    s.map_or_else(|| "None".into(), |n| n.to_string())
}
fn b(v: bool) -> &'static str {
    if v { "True" } else { "False" }
}
fn xy(v: Coord) -> String {
    format!("({},{})", v.y, v.x)
}
fn room(v: Option<RoomId>) -> String {
    match v {
        Some(RoomId::Room(i)) => format!("rooms[{i}]"),
        Some(RoomId::Passage(i)) => format!("passages[{i}]"),
        None => "None".into(),
    }
}
fn join<T: ToString>(xs: impl IntoIterator<Item = T>, sep: &str) -> String {
    xs.into_iter()
        .map(|x| x.to_string())
        .collect::<Vec<_>>()
        .join(sep)
}
fn list(xs: impl IntoIterator<Item = String>) -> String {
    format!("[{}]", join(xs, ", "))
}
fn uids(xs: &[Item]) -> String {
    join(xs.iter().map(|o| o.uid), " ")
}
fn stats(
    strength: i32,
    exp: i32,
    lvl: i32,
    armor: i32,
    hp: i64,
    damage: &str,
    maxhp: i64,
) -> String {
    format!(
        "Stats(s_str={strength}, s_exp={exp}, s_lvl={lvl}, s_arm={armor}, s_hpt={hp}, s_dmg={}, s_maxhp={maxhp})",
        quoted(damage)
    )
}
fn dest(m: &Monster, level: &Level, pack: &[Item]) -> String {
    match m.dest {
        None => "none".into(),
        Some(Destination::Hero) => "hero".into(),
        Some(Destination::Gold(i)) => format!("gold:rooms[{i}]"),
        Some(Destination::Item(id)) => {
            if level.objects.iter().any(|o| o.uid == id) {
                return format!("item:{id}");
            }
            if pack.iter().any(|o| o.uid == id) {
                return format!("pack:{id}");
            }
            if level
                .monsters
                .iter()
                .any(|m| m.pack.iter().any(|o| o.uid == id))
            {
                return format!("mpack:{id}");
            }
            let (_, pos) = level
                .detached_item_positions
                .iter()
                .find(|(uid, _)| *uid == id)
                .expect("detached destination retains its position");
            format!("other:{}", xy(*pos))
        }
    }
}

fn info(
    table: &[ObjectKind],
    known: &[Identification],
    ring_worth: Option<&[i32]>,
    bolt: bool,
) -> String {
    let mut prob = 0;
    let mut rows = Vec::new();
    for (i, obj) in table.iter().enumerate() {
        prob += obj.probability;
        let worth = ring_worth.map_or(obj.worth, |w| w[i]);
        let id = known.get(i);
        rows.push(format!(
            "{prob}/{worth}/{}/{}",
            b(id.is_some_and(|id| id.known)),
            option(id.and_then(|id| id.guess.as_deref()))
        ));
    }
    if bolt {
        rows.push("0/0/False/None".into());
    }
    format!("info {}", rows.join(" "))
}

pub fn canonical(w: &World, playing: bool) -> String {
    let r = &w.runtime;
    let lv = &w.level;
    let g = &lv.dungeon;
    let s = &w.sight;
    let a = &r.inventory;
    let p = &r.player;
    let opts = &r.options;
    let io = &r.io;
    let list_state = &r.listing;
    let mut v = Vec::<String>::new();
    v.push(format!(
        "rng {} {} uid {}",
        w.streams.game.state(),
        w.streams.display.state(),
        lv.last_uid
    ));
    v.push(format!("ch {}", String::from_utf8_lossy(&g.chars)));
    v.push(format!("fl {}", join(g.flags, ",")));
    v.push(format!(
        "mo {}",
        join(
            lv.monster_cells
                .iter()
                .map(|id| id.map_or_else(|| "-".into(), |n| n.to_string())),
            ","
        )
    ));
    v.push(format!("sc {}", s.screen.chars.iter().collect::<String>()));
    v.push(format!(
        "so {}",
        s.screen
            .standout
            .iter()
            .map(|x| if *x { '1' } else { '0' })
            .collect::<String>()
    ));
    for (id, x) in g
        .rooms
        .iter()
        .enumerate()
        .map(|(i, r)| (RoomId::Room(i), r))
        .chain(
            g.passages
                .iter()
                .enumerate()
                .map(|(i, r)| (RoomId::Passage(i), r)),
        )
    {
        v.push(format!(
            "room {} {} {} {} {} {} {} {}",
            room(Some(id)),
            xy(x.pos),
            xy(x.size),
            xy(x.gold),
            x.gold_value,
            x.flags,
            x.exits.len(),
            join(x.exits.iter().copied().map(xy), " ")
        ));
    }
    let nil = ch('\0');
    v.push(format!(
        "mon 1 {} False {nil} {nil} {nil} none {} {} {} {}",
        xy(lv.hero),
        lv.player_flags,
        stats(
            r.strength,
            r.experience,
            p.level,
            r.armor,
            p.hp,
            &r.damage,
            p.max_hp
        ),
        room(lv.hero_room),
        uids(&a.items)
    ));
    for m in &lv.monsters {
        v.push(format!(
            "mon {} {} {} {} {} {} {} {} {} {} {}",
            m.uid,
            xy(m.pos),
            b(m.turn),
            ch(m.kind.into()),
            ch(m.disguise.into()),
            ch(m.old_char.into()),
            dest(m, lv, &a.items),
            m.flags,
            stats(
                m.strength,
                m.experience,
                m.level,
                m.armor,
                m.hp.into(),
                &m.damage,
                m.max_hp.into()
            ),
            room(m.room),
            uids(&m.pack)
        ));
    }
    for o in lv
        .objects
        .iter()
        .chain(&a.items)
        .chain(lv.monsters.iter().flat_map(|m| &m.pack))
    {
        v.push(format!(
            "obj {} {} {} {} {} {} {} {} {} {} {} {} {} {} {}",
            o.uid,
            ch(o.class.into()),
            xy(o.pos),
            o.launcher,
            ch(o.letter.into()),
            o.damage,
            o.hurled,
            o.count,
            o.which,
            o.hit,
            o.damage_bonus,
            o.arm,
            o.flags,
            o.group,
            option(o.label.as_deref())
        ));
    }
    v.push(format!("lvl_obj {}", uids(&lv.objects)));
    v.push(format!(
        "cur {} {} {} [{}] {}",
        number(a.armor),
        number(a.weapon),
        list(a.rings.map(number)),
        join(a.used.map(b), ", "),
        stats(r.max_strength, 0, 1, 10, 12, "1x4", 12)
    ));
    v.push(format!(
        "picks {} {}",
        number(a.last_pick),
        number(a.previous_pick)
    ));
    macro_rules! fields { ($( $key:literal => $value:expr ),+ $(,)?) => {
        $( v.push(format!("{} {}", $key, $value)); )+
    } }
    fields!(
        "level"=>lv.depth, "max_level"=>lv.max_depth, "purse"=>r.gold, "no_food"=>lv.items.no_food,
        "hungry_state"=>p.hungry_state,"inpack"=>a.slots,"quiet"=>p.quiet,"vf_hit"=>r.battle.vf_hit,
        "no_command"=>p.no_command,"no_move"=>r.no_move,"count"=>r.chase.count,"amulet"=>b(a.amulet),
        "between"=>p.between,"group"=>lv.items.group,"food_left"=>p.food_left,"ntraps"=>lv.ntraps,"seenstairs"=>b(lv.seen_stairs),
        "after"=>b(s.after),"running"=>b(s.running),"to_death"=>b(r.chase.to_death),"kamikaze"=>b(r.chase.kamikaze),
        "door_stop"=>b(s.door_stop),"firstmove"=>b(s.first_move),"max_hit"=>r.battle.max_hit,"mpos"=>io.position,
        "newpos"=>io.new_position,"huh"=>quoted(&io.last),"msgbuf"=>quoted(&io.buffer),"turn"=>r.turn,
        "_pnum"=>g.passage_number,"_newpnum"=>b(g.new_passage_number),"again"=>b(r.again),"has_hit"=>b(r.chase.has_hit),
        "move_on"=>b(r.move_on),"q_comm"=>b(r.explicit_quit),"stat_msg"=>b(r.stat_msg),"inv_describe"=>b(opts.inv_describe),
        "playing"=>b(playing),"take"=>ch(r.motion.take.into()),"runch"=>ch(s.run_key.into()),"dir_ch"=>ch(r.dir_key),
        "last_comm"=>ch(r.last_command),"last_dir"=>ch(r.last_direction),"l_last_comm"=>ch(r.previous_command),
        "l_last_dir"=>ch(r.previous_direction),"n_objs"=>list_state.object_count,"lastscore"=>r.last_score,"terse"=>b(opts.terse),
        "fight_flush"=>b(opts.flush),"jump"=>b(opts.jump),"see_floor"=>b(opts.see_floor),"passgo"=>b(opts.passgo),
        "tombstone"=>b(opts.tombstone),"inv_type"=>match opts.inven.as_str() {"slow"=>1,"clear"=>2,_=>0},
        "whoami"=>quoted(&opts.name),"fruit"=>quoted(&opts.fruit),"file_name"=>quoted(&opts.file),"countch"=>ch(r.count_key),
        "direction"=>ch(r.direction),"newcount"=>b(r.new_count),"line_cnt"=>list_state.line_count,"newpage"=>b(list_state.new_page),
        "lastfmt"=>option(list_state.last_format.as_deref()),"lastarg"=>option(list_state.last_arg.as_deref()),
        "addline_maxlen"=>list_state.max_length,"prbuf"=>quoted(&r.format_buffer),"lower_msg"=>b(io.lower),
        "save_msg"=>b(io.save),"msg_esc"=>b(io.escape),"mon_dmg"=>list(lv.monster_damage.iter().map(|x| quoted(x)))
    );
    v.push(format!(
        "pos {} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {}",
        xy(lv.stairs),
        xy(s.old_pos),
        room(s.old_room),
        xy(r.chase.delta),
        xy(lv.treasure_pos),
        xy(r.motion.nh),
        xy(r.saved_delta),
        xy(r.chase.chase_this),
        xy(r.chase.ch_ret),
        xy(r.motion.wander_cp),
        xy(r.motion.tele_c),
        xy(r.battle.fall_pos),
        xy(r.create_pos),
        r.zap_bolt.launcher,
        option(r.knowledge.bolt_name.as_deref()),
        b(r.battle.fix_target_running),
        r.cmd_remaining
    ));
    let mut sum = 0;
    v.push(format!(
        "info {}",
        join(
            THINGS_PROB.map(|n| {
                sum += n;
                format!("{sum}/0/False/None")
            }),
            " "
        )
    ));
    let k = &r.knowledge;
    let names = &lv.items.names;
    v.extend([
        info(&POT_INFO, &k.potions, None, false),
        info(&SCR_INFO, &k.scrolls, None, false),
        info(&RING_INFO, &k.rings, Some(&names.ring_worth), false),
        info(&WS_INFO, &k.sticks, None, false),
        info(&WEAP_INFO, &[], None, true),
        info(&ARM_INFO, &[], None, false),
    ]);
    v.push(format!(
        "names {} {} {} {} {}",
        list(names.scrolls.iter().map(|s| quoted(s))),
        list(names.colors.map(quoted)),
        list(names.stones.map(quoted)),
        list(names.materials.map(quoted)),
        list(names.stick_types.map(quoted))
    ));
    v.push(format!(
        "daemons {}",
        join(
            r.timers.slots.iter().map(|d| format!(
                "{}/{}/{}/{}",
                d.phase,
                d.function.map_or("None", |f| f.name()),
                d.arg,
                d.time
            )),
            " "
        )
    ));
    let st = &r.status;
    let shown = st.shown.map_or_else(
        || "None".into(),
        |t| {
            format!(
                "({}, {}, {}, {}, {}, {}, {}, {}, {}, {})",
                t.depth,
                t.gold,
                t.hp,
                t.max_hp,
                t.strength,
                t.max_strength,
                10 - t.armor_class,
                t.experience_level,
                t.experience,
                quoted(HUNGER[t.hunger])
            )
        },
    );
    v.push(format!(
        "status {} {} {} {} {} {} {} {} {}",
        st.hp_width,
        st.hunger,
        st.depth,
        st.gold,
        st.hp,
        st.armor_class,
        st.strength,
        st.experience,
        shown
    ));
    v.push(format!(
        "log {}",
        list(lv.logs.iter().map(|l| {
            format!(
                "({}, {}, {}, {})",
                quoted(l.kind),
                l.depth,
                l.pos
                    .map_or_else(|| "None".into(), |p| format!("({}, {})", p.y, p.x)),
                quoted(&l.detail)
            )
        }))
    ));
    v.join("\n")
}
