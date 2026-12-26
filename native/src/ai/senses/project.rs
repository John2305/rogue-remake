//! Copy what the interface shows out of the engine. Nothing hidden may be added here.
use super::*;
use crate::dungeon::WIDTH;
use crate::inventory::{Identification, NameOptions};
use crate::item_tables::{ObjectKind, POT_INFO, RING_INFO, SCR_INFO, WS_INFO};
use crate::screen::HUNGER;
use crate::world::World as Engine;

fn discoveries(w: &Engine) -> Vec<(char, Vec<Discovery>)> {
    let a = &w.level.items.names;
    let k = &w.runtime.knowledge;
    let scrolls = a.scrolls.each_ref().map(String::as_str);
    let kinds: [(char, &[Identification], &[ObjectKind], &[&str]); 4] = [
        ('!', &k.potions, &POT_INFO, &a.colors),
        ('?', &k.scrolls, &SCR_INFO, &scrolls),
        ('=', &k.rings, &RING_INFO, &a.stones),
        ('/', &k.sticks, &WS_INFO, &a.materials),
    ];
    kinds
        .into_iter()
        .map(|(class, entries, names, looks)| {
            let mut known: Vec<_> = entries
                .iter()
                .enumerate()
                .filter(|(_, v)| v.known || v.guess.is_some())
                .map(|(i, id)| Discovery {
                    appearance: looks[i].into(),
                    name: id.known.then(|| names[i].name.into()),
                    guess: id.guess.clone(),
                })
                .collect();
            fn key(row: &Discovery) -> (&str, &str, &str) {
                (
                    &row.appearance,
                    row.name.as_deref().unwrap_or(""),
                    row.guess.as_deref().unwrap_or(""),
                )
            }
            known.sort_by(|x, y| key(x).cmp(&key(y)));
            (class, known)
        })
        .collect()
}

pub(crate) fn turn(w: &Engine) -> i32 {
    w.runtime.turn
}
pub(crate) fn inventory_letters(w: &Engine) -> Vec<(char, char)> {
    w.runtime
        .inventory
        .items
        .iter()
        .map(|it| (it.letter as char, it.class as char))
        .collect()
}
pub(crate) fn status(w: &Engine) -> PublicStatus {
    w.runtime
        .status
        .shown
        .map(|s| PublicStatus {
            level: s.depth,
            gold: s.gold,
            hp: s.hp,
            max_hp: s.max_hp,
            strength: s.strength,
            max_str: s.max_strength,
            arm: 10 - s.armor_class,
            exp_level: s.experience_level,
            exp: s.experience,
            hunger: HUNGER[s.hunger].into(),
        })
        .unwrap_or_default()
}

pub(crate) fn public(w: &Engine, waiting: Request) -> PublicView {
    let r = &w.runtime;
    let inv = &r.inventory;
    let a = &w.level.items.names;
    let opts = &r.options;
    let inventory = inv
        .items
        .iter()
        .map(|o| {
            let name = inv.name(
                o,
                &r.knowledge,
                a,
                NameOptions {
                    fruit: &opts.fruit,
                    terse: opts.terse,
                    describe: opts.inv_describe,
                },
                false,
            );
            let id = Some(o.uid);
            let in_use = if id == inv.weapon {
                "weapon"
            } else if id == inv.armor {
                "armor"
            } else if id == inv.rings[0] {
                "left"
            } else if id == inv.rings[1] {
                "right"
            } else {
                ""
            };
            let look = match o.class {
                b'!' => a.colors[o.which],
                b'?' => &a.scrolls[o.which],
                b'=' => a.stones[o.which],
                b'/' => a.materials[o.which],
                _ => "",
            };
            InvLine {
                letter: o.letter as char,
                name: name.text,
                type_char: o.class as char,
                in_use,
                name_record: name.record,
                appearance: look.into(),
            }
        })
        .collect();
    let status = status(w);
    let sc = &w.sight.screen;
    let (hunger_left, _) = r.player.estimate.display(r.player.rings);
    PublicView {
        screen: sc.chars.chunks_exact(WIDTH).map(<[char]>::to_vec).collect(),
        standout: sc
            .standout
            .iter()
            .enumerate()
            .filter_map(|(i, &v)| v.then(|| super::super::nav::pos(i)))
            .collect(),
        visible: w.sight.visible(&w.level).to_vec(),
        status,
        inventory,
        discoveries: discoveries(w),
        waiting,
        row0_record: r.io.row_record(sc).cloned(),
        hunger_left,
    }
}
