//! Exploration, hidden passages, survey targets and level-local search accounting.
use super::turn::Strategy;
use crate::ai::act::use_info;
use crate::ai::act::{Decision, Goal, GoalPart, Intent, Thought};
use crate::ai::cognition::map::{Frontier, SearchOptions, slot_of};
use crate::ai::knowledge as k;
use crate::ai::model::{PackItem, World};
use crate::ai::nav::{self, Pos, Traps, Tree, idx, pos};
use crate::ai::value::Value;
use std::collections::HashSet;
mod pick;
mod search;

#[derive(Clone, Default)]
pub struct State {
    pub depth: Option<i32>,
    pub lv: Option<Value>,
}
fn number(v: &Value, key: &str) -> i32 {
    v.get(key).and_then(Value::as_int).unwrap_or(0) as i32
}
pub(super) fn truth(v: Option<&Value>) -> bool {
    match v {
        None | Some(Value::Null) => false,
        Some(Value::Bool(b)) => *b,
        Some(Value::Int(n)) => *n != 0,
        Some(Value::Float(n)) => *n != 0.,
        Some(Value::Str(s)) => !s.is_empty(),
        Some(Value::Array(v)) => !v.is_empty(),
        Some(Value::Object(v)) => !v.is_empty(),
    }
}
pub(super) fn item(w: &World, cls: char, kind: i32) -> Option<&PackItem> {
    w.pack
        .iter()
        .find(|i| i.cls == cls && i.which == Some(kind) && i.count > 0)
}
pub(super) fn text_goal(kind: &str, v: impl Into<String>) -> Goal {
    Goal(vec![GoalPart::Text(kind.into()), GoalPart::Text(v.into())])
}
pub(super) fn dec(
    intent: Intent,
    thought: Thought,
    goal: Goal,
    progress: bool,
    rule: &str,
    info: Option<Value>,
) -> Decision {
    Decision {
        intent,
        thought,
        goal: Some(goal),
        progress,
        rule: rule.into(),
        info,
    }
}
impl Strategy {
    pub fn explore_new_level(&mut self, w: &World) {
        let e = &mut self.explore;
        e.depth = Some(w.depth);
        e.lv = Some(Value::fields([
            ("depth", w.depth.into()),
            ("arrive", w.turn.into()),
            ("stairs", w.stairs.map(|_| 0).into()),
            ("explore", 0.into()),
        ]));
    }
    pub fn explore_tick(&mut self, w: &World) {
        let e = &mut self.explore;
        if let Some(lv) = &mut e.lv {
            if lv.get("stairs") == Some(&Value::Null) && w.stairs.is_some() {
                lv.set("stairs", w.turn - number(lv, "arrive"));
            }
        }
    }
    pub fn explore_amulet_searched(&self) -> bool {
        self.explore
            .lv
            .as_ref()
            .is_some_and(|lv| truth(lv.get("amulet_done")))
    }
    pub fn explore_amulet_done(&mut self) {
        if let Some(lv) = &mut self.explore.lv {
            lv.set("amulet_done", true);
        }
    }
    pub fn explore_light_item<'w>(
        &self,
        w: &'w World,
        why: &str,
        fr: &[Frontier],
    ) -> Option<&'w PackItem> {
        if !matches!(why, "stairs" | "amulet")
            || why == "stairs" && w.stairs.is_some()
            || w.depth < 13 && !w.amulet
            || w.me.blind == Some(true)
            || w.me.halluc == Some(true)
        {
            return None;
        }
        let (y, x) = w.me.pos;
        let slot = slot_of(w.me.pos);
        if !".^%".contains(w.map.pch[idx(w.me.pos)])
            || truth(w.extra.get("unseen_attack"))
            || !fr.iter().any(|&(_, k, s)| k == "room" && s == slot)
        {
            return None;
        }
        if !w
            .rooms
            .iter()
            .zip(&w.room_dark)
            .any(|(&(ry, rx, h, wd), &dark)| {
                dark && (ry..ry + h).contains(&y) && (rx..rx + wd).contains(&x)
            })
        {
            return None;
        }
        let it = w.pack.iter().find(|i| {
            i.cls == '/'
                && i.which == Some(k::WS_LIGHT)
                && i.count > 0
                && i.arm.is_none_or(|n| n > 0)
        })?;
        for m in &w.monsters {
            if m.visible
                && m.awake != Some(true)
                && m.held != Some(true)
                && slot_of(m.pos) == slot
                && self.deep_mean(m)
                && self.duel(w, &[m], true).p_win < self.need(w)
            {
                return None;
            }
        }
        Some(it)
    }
    fn survey_light(&mut self, w: &World, why: &str, fr: &[Frontier]) -> Option<Decision> {
        let bit = 1 << slot_of(w.me.pos);
        let used = number(self.explore.lv.as_ref()?, "lights");
        if used & bit != 0 {
            return None;
        }
        let d = self.explore_light(w, why, fr)?;
        self.explore.lv.as_mut()?.set("lights", used | bit);
        Some(d)
    }
    pub fn explore_light(&mut self, w: &World, why: &str, fr: &[Frontier]) -> Option<Decision> {
        let it = self.explore_light_item(w, why, fr)?;
        let letter = it.letter;
        let info = use_info("zap", k::STICKS[k::WS_LIGHT as usize]);
        Some(dec(
            Intent::Zap {
                dir: 'h',
                letter,
                target: None,
            },
            Thought::new("explore.light"),
            Goal::numbered("explore", idx(w.me.pos) as i32),
            true,
            "explore",
            Some(info),
        ))
    }
    /// On the way down through levels 22..=`map_keep_to` an identified magic mapping is read on
    /// arrival, as on levels 13-21, instead of waiting for the search stage.
    fn map_keep(&self, w: &World) -> bool {
        !w.amulet && (22..=self.params.map_keep_to).contains(&w.depth)
    }
    pub fn explore_map_item<'w>(&self, w: &'w World, tree: &Tree) -> Option<&'w PackItem> {
        if w.stairs.is_some() || !(w.amulet || (13..=21).contains(&w.depth) || self.map_keep(w)) {
            return None;
        }
        let it = item(w, '?', k::S_MAP)?;
        if w.monsters
            .iter()
            .any(|m| m.awake != Some(false) && tree.dist_to(idx(m.pos)).is_some_and(|n| n <= 8))
        {
            return None;
        }
        Some(it)
    }
    pub fn explore_map_scroll(&mut self, w: &World, tree: &Tree) -> Option<Decision> {
        let it = self.explore_map_item(w, tree)?;
        let letter = it.letter;
        let info = use_info("read", k::SCROLLS[k::S_MAP as usize]);
        Some(dec(
            Intent::Read(letter),
            Thought::new("map.read"),
            text_goal("read", letter),
            false,
            "scroll",
            Some(info),
        ))
    }
    pub fn explore_trapdoor(&mut self, w: &World, blocked: &HashSet<usize>) -> Option<Decision> {
        if !self.tether_trapdoor_ok(w) {
            return None;
        }
        let p = super::tether::trap_route(
            w,
            &blocked.iter().copied().collect::<Vec<_>>(),
            super::tether::T_DOOR,
        )
        .filter(|r| !r.is_empty())?;
        let last = *p.last()?;
        let n = p.len();
        let progress = self.closer(&Goal::numbered("trapdoor", last as i32), n as i32);
        Some(self.step(
            w,
            &p,
            Thought::new("trap.door.use").with("n", n),
            Some(Goal::at("stairs", pos(last))),
            progress,
            "descend",
        ))
    }
}
