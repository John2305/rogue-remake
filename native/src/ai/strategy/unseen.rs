//! React to attacks by unseen monsters and uncertain public targets.
use super::{
    explore::{dec, item, text_goal, truth},
    turn::Strategy,
};
use crate::ai::act::use_info;
use crate::ai::act::{Decision, Goal, Intent, Thought};
use crate::ai::model::{Mon, World};
use crate::ai::{
    knowledge as k,
    nav::{self, Pos, Tree, idx},
    value::Value,
};
mod phantom;

const DIRS: [char; 8] = ['h', 'j', 'k', 'l', 'y', 'u', 'b', 'n'];
#[derive(Clone, Default)]
pub struct State {
    pub hit_dir: Option<char>,
    pub last_try: Option<char>,
    pub k: usize,
    recent_control: Option<(Pos, i32)>,
    pub(super) first_contact: Option<Value>,
    history: Vec<(i32, Pos, bool)>,
    exchange: Option<(i32, Pos, Pos, i32)>,
}
impl Strategy {
    pub fn unseen_new_level(&mut self) {
        self.unseen.hit_dir = None;
        self.unseen.last_try = None;
        self.unseen.recent_control = None;
        self.unseen.history.clear();
        self.unseen.exchange = None;
    }
    pub fn unseen_note(&mut self, w: &World) {
        self.note_exchange(w);
        if truth(w.extra.get("heard_hold")) {
            // The message names no target. Ignore only older evidence,
            // allowing an attack on this same turn to override it.
            self.unseen.hit_dir = None;
            self.unseen.last_try = None;
        }
        if let Some(contact) = w.extra.get("melee_contact") {
            self.unseen
                .first_contact
                .get_or_insert_with(|| contact.clone());
        }
        if let Some(last) = self.unseen.last_try.take() {
            if w.extra
                .get("hit_unseen")
                .and_then(Value::as_array)
                .is_some_and(|r| r.iter().any(|e| truth(Some(e))))
            {
                self.unseen.hit_dir = Some(last);
            }
        }
    }
    pub fn unseen_flame_recent(&self, w: &World) -> bool {
        w.extra
            .get("flame")
            .and_then(Value::as_int)
            .is_some_and(|n| i64::from(w.turn) - n <= 10)
    }
    pub fn unseen_attacked(&mut self, w: &World, tree: &Tree, awake: &[&Mon]) -> Option<Decision> {
        let ua = w.extra.get("unseen_attack").filter(|v| {
            truth(Some(v))
                && v.get("turn")
                    .and_then(Value::as_int)
                    .is_some_and(|turn| i64::from(w.turn) - turn <= 3)
        });
        let contact = Self::contact_cell(w);
        if ua.is_none() && contact.is_none() {
            return None;
        }
        if !awake.is_empty() {
            return None;
        }
        if let Some(it) = item(w, '!', k::P_SEEINVIS) {
            return Some(dec(
                Intent::Quaff(it.letter),
                Thought::new("unseen.see"),
                text_goal("quaff", it.letter),
                false,
                "unseen",
                None,
            ));
        }
        if let Some(st) = w.stairs {
            // Blind on the stairs with an attacker nearby: leave.
            if w.me.pos == st {
                return Some(dec(
                    if w.amulet {
                        Intent::Ascend
                    } else {
                        Intent::Descend
                    },
                    Thought::new("unseen.flee"),
                    Goal::at("flee", st),
                    false,
                    "unseen",
                    None,
                ));
            }
            if let Some(p) = tree.path_to(idx(st)).filter(|r| !r.is_empty()) {
                if awake.is_empty()
                    && let Some(d) = self.blocked_stairs(w, p[0])
                {
                    return Some(d);
                }
                return Some(self.step(
                    w,
                    &p,
                    Thought::new("unseen.flee"),
                    Some(Goal::at("flee", st)),
                    false,
                    "unseen",
                ));
            }
        }
        if (w.me.hp as f64) < 0.4 * w.me.max_hp as f64 {
            if let Some(it) = item(w, '?', k::S_TELEP) {
                return Some(dec(
                    Intent::Read(it.letter),
                    Thought::new("unseen.flee"),
                    text_goal("read", it.letter),
                    false,
                    "unseen",
                    None,
                ));
            }
        }
        if !awake.is_empty() {
            return None;
        }
        if let Some(d) = self.unseen_rescue(
            w,
            ua.and_then(|a| a.get("turn")).and_then(Value::as_int) == Some(i64::from(w.turn)),
        ) {
            return Some(d);
        }
        if let Some(cell) = contact
            && let Some(action) = self.react_to_contact(w, cell)
        {
            return Some(action);
        }
        ua.and_then(|_| self.unseen_swing(w))
    }
    fn unseen_swing(&mut self, w: &World) -> Option<Decision> {
        let lm = &w.map;
        let here = idx(w.me.pos);
        let mut choices = vec![];
        let hint = self.unseen.hit_dir;
        for (j, key) in DIRS.into_iter().enumerate() {
            let p = nav::step(w.me.pos, key)?;
            if !(1..=22).contains(&p.0) || !(0..80).contains(&p.1) {
                continue;
            }
            let c = idx(p);
            if lm.walk[c] == 0
                || w.mon_at(p).is_some()
                || lm.items.contains_key(&c)
                || !nav::diag_ok(lm.nav(), here, c)
            {
                continue;
            }
            choices.push((
                hint != Some(key),
                nav::moves(lm.nav(), c, None).len(),
                j,
                key,
            ));
        }
        if choices.is_empty() {
            return None;
        }
        choices.sort_unstable();
        let mut key = choices[0].3;
        if choices[0].0 {
            self.unseen.k = (self.unseen.k + 1) % choices.len();
            key = choices[self.unseen.k].3;
        }
        let sound = w.sound_window();
        if sound
            && self.stage == 0
            && let Some(dir) = phantom::bearing_key(w, &choices)
            && dir != key
        {
            key = dir;
        }
        self.unseen.last_try = Some(key);
        Some(dec(
            Intent::Attack {
                dir: key,
                target: None,
            },
            Thought::new("unseen.hit"),
            Goal::at("unseen", w.me.pos),
            false,
            "unseen",
            None,
        ))
    }
    pub fn unseen_guard_step(&mut self, w: &World, d: &Decision) -> Option<Decision> {
        let Intent::Step(key) = d.intent else {
            return None;
        };
        if matches!(d.rule.as_str(), "flee" | "unseen") {
            return None;
        }
        let me = &w.me;
        let p = &self.params;
        if w.monsters
            .iter()
            .any(|m| m.awake != Some(false) && nav::chebyshev(m.pos, me.pos) <= p.safe_radius)
        {
            return None;
        }
        let j = idx(nav::step(me.pos, key)?);
        let lm = &w.map;
        let why = if w.depth >= p.xeroc_depth
            && truth(w.extra.get("mimic_blind"))
            && lm.items.contains_key(&j)
            && !lm.dropped.contains_key(&j)
            && me.hp < me.max_hp
            && ((me.hp as f64) < p.xeroc_hp_frac * me.max_hp as f64 || me.hp <= p.xeroc_hp_min)
        {
            "mimic.check"
        } else if w.depth >= p.dark_rest_depth
            && w.unseen
            && lm.pch[j] == '+'
            && lm.stood[j] == 0
            && (me.hp as f64) < p.dark_rest_hp * me.max_hp as f64
        {
            "dark.enter"
        } else {
            return None;
        };
        Some(dec(
            Intent::Search(1),
            Thought::new(why).with("hp", me.hp).with("max", me.max_hp),
            Goal::at("rest", me.pos),
            false,
            "rest",
            None,
        ))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::ai::model::Est;

    #[test]
    fn an_adjacent_monster_in_unknown_state_is_fought_before_a_distant_awake_one() {
        let mut w = World::default();
        w.depth = 3;
        w.me.pos = (5, 5);
        w.me.hp = 10;
        w.me.max_hp = 12;
        let map = std::rc::Rc::make_mut(&mut w.map);
        for y in 3..=7 {
            for x in 3..=8 {
                let cell = idx((y, x));
                map.walk[cell] = 1;
                map.stepok[cell] = 1;
            }
        }
        for (ident, pos, awake) in [(1, (5, 6), None), (2, (5, 8), Some(true))] {
            w.monsters.push(Mon {
                ident,
                letter: 'H',
                kind: Some('H'),
                pos,
                visible: true,
                awake,
                hp: Est {
                    lo: 1.,
                    hi: 8.,
                    mean: 5.,
                },
                lvl: 1,
                ac: 5,
                dmg: "1x8".into(),
                ..Mon::default()
            });
        }
        let mons: Vec<&Mon> = w.monsters.iter().collect();
        let order = Strategy::new().order(&w, &mons);
        assert_eq!(order[0].ident, 1);
    }
}
