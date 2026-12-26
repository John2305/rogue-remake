//! Make room in a full pack for the amulet, and step over a scare-monster scroll on the floor.
use super::{support::*, turn::Strategy};
use crate::ai::act::use_info;
use crate::ai::{
    act::{Decision, Goal, Intent, Thought},
    knowledge as k,
    model::{FloorItem, World},
    nav::{self, Traps, idx, pos},
};
use std::collections::HashSet;
impl Strategy {
    pub fn room_for_amulet(&mut self, w: &World, d: &Decision) -> Option<Decision> {
        if w.amulet || w.pack_count < k::MAXPACK || w.depth < k::AMULETLEVEL {
            return None;
        }
        let it = w.items.iter().find(|it| it.cls == k::AMULET)?;
        (d.goal == Some(Goal::at("item", it.pos))
            || w.me.pos == it.pos
                && !matches!(d.rule.as_str(), "flee" | "rescue" | "held")
                && !w
                    .monsters
                    .iter()
                    .any(|m| m.awake != Some(false) && nav::chebyshev(m.pos, w.me.pos) <= 1))
        .then(|| self.free_a_slot(w, it))
        .flatten()
    }
    pub fn free_a_slot(&mut self, w: &World, it: &FloorItem) -> Option<Decision> {
        if w.pack_count < k::MAXPACK {
            return None;
        }
        let j = self.items_junk(w).or_else(|| {
            w.pack
                .iter()
                .filter(|i| i.in_use.is_empty() && !matches!(i.cls, k::FOOD | k::AMULET))
                .min_by_key(|i| {
                    let rank = if i.cls == ')' && matches!(i.which, Some(k::BOW | k::ARROW)) {
                        6
                    } else {
                        ")]?!=/".find(i.cls).unwrap_or(6)
                    };
                    (rank, i.known == Some(true), i.letter)
                })
        })?;
        let here = idx(w.me.pos);
        if !self.can_drop_here(w) {
            let mut bad: HashSet<_> = w.monsters.iter().map(|m| idx(m.pos)).collect();
            let mut danger = HashSet::new();
            for m in w.monsters.iter().filter(|m| m.awake != Some(false)) {
                for dy in -1..=1 {
                    for dx in -1..=1 {
                        danger.extend(nav::ring_cell((m.pos.0 + dy, m.pos.1 + dx)));
                    }
                }
            }
            danger.remove(&here);
            bad.extend(danger);
            let (_, c) = nav::dist_map(w.map.nav(), here, &[], &[], true)
                .iter()
                .filter_map(|(c, &d)| {
                    ((1..=15).contains(&d)
                        && !bad.contains(&c)
                        && !w.map.trap.contains_key(&c)
                        && ".#".contains(w.map.pch[c])
                        && w.stairs != Some(pos(c)))
                    .then_some((d, c))
                })
                .min()?;
            let path = nav::path(
                w.map.nav(),
                here,
                &[c],
                &bad.into_iter().collect::<Vec<_>>(),
                &[],
                Traps::Never,
            )?;
            return Some(decision(
                Intent::Step(nav::dir_key(w.me.pos, pos(*path.first()?))?),
                Thought::new("pack.room_amulet"),
                Goal::at("item", it.pos),
                true,
                "fetch",
            ));
        }
        let key = super::items::item_arg(j.cls, j.which);
        let th = Thought::new("pack.drop").with("it", &key);
        let mut d = decision(
            Intent::Drop(j.letter),
            th,
            letter_goal("drop", j.letter),
            false,
            "loot",
        );
        d.info = Some(use_info("drop", &key));
        Some(d)
    }
    pub fn step_over_scroll(&mut self, w: &World, d: &Decision) -> Option<Decision> {
        let Intent::Step(dir) = d.intent else {
            return None;
        };
        if !self
            .items_avoid_cells(w)
            .contains(&idx(nav::step(w.me.pos, dir)?))
        {
            return None;
        }
        Some(Decision {
            intent: Intent::StepOver(dir),
            ..d.clone()
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::ai::cognition::map::LevelMap;
    use crate::ai::model::{Mon, PackItem};
    use std::rc::Rc;

    /// The hero on a door at (1,1) with a full pack, the amulet under him and an orc at (1,0), on
    /// the left edge of the map.
    fn full_pack_on_a_door() -> (World, FloorItem) {
        let mut m = LevelMap::new();
        m.depth = 26;
        for x in 1..=6 {
            let i = idx((1, x));
            m.known[i] = 1;
            let c = if x == 1 { '+' } else { '.' };
            m.ground[i] = c;
            m.pch[i] = c;
            m.walk[i] = 1;
            m.stepok[i] = 1;
        }
        let mut w = World::default();
        w.depth = 26;
        w.me.pos = (1, 1);
        w.me.hp = 20;
        w.me.max_hp = 20;
        w.pack_count = k::MAXPACK;
        w.pack.push(PackItem {
            letter: 'a',
            cls: ']',
            name: "ring mail".into(),
            count: 1,
            ..PackItem::default()
        });
        w.monsters.push(Mon {
            ident: 1,
            letter: 'O',
            pos: (1, 0),
            visible: true,
            ..Mon::default()
        });
        w.map = Rc::new(m);
        let amulet = FloorItem {
            pos: (1, 1),
            cls: k::AMULET,
            which: None,
            count: 1,
            hplus: None,
            dplus: None,
            arm: None,
            cursed: None,
            found: None,
            known: None,
            dmg: None,
        };
        (w, amulet)
    }

    #[test]
    fn he_steps_off_a_door_to_make_room_for_the_amulet() {
        let (w, it) = full_pack_on_a_door();
        let mut p = Strategy::new();
        let d = p.free_a_slot(&w, &it).expect("a step off the door");
        assert_eq!(d.intent, Intent::Step('l'));
    }
}
