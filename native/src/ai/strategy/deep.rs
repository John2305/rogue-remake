//! Amulet retrieval, rescue reserves and threat-aware planning on deep levels.
use super::{explore::dec, tether, turn::Strategy};
use crate::ai::act::use_info;
use crate::ai::act::{Decision, Goal, Intent, Thought};
use crate::ai::cognition::map::{Rect, SearchOptions};
use crate::ai::knowledge as k;
use crate::ai::model::{FloorItem, Mon, PackItem, World};
use crate::ai::nav::{self, Pos, Traps, Tree, idx, pos};
use crate::ai::value::Value;
use std::cell::Cell;
use std::collections::{BTreeMap, HashSet};
mod carry;
mod hunt;
mod rest;
mod zones;

#[derive(Clone, Default)]
pub struct State {
    pub depth: Option<i32>,
    pub carry_none: bool,
    pub carry_polys: BTreeMap<i32, i32>,
    pub carry_waited: BTreeMap<i32, i32>,
    pub hunter_seen: Option<(i32, char)>,
    pub cut_td: Option<(i32, usize)>,
    pub hunt_ok: Option<(i32, i32)>,
    cut_cache: Cell<Option<((i32, Pos, i32, usize), bool)>>,
    up_cache: Cell<Option<((i32, Pos, i32), bool)>>,
}
pub enum RestCap {
    Skip,
    Rest,
    Go(Decision),
}
fn kind(m: &Mon) -> char {
    m.kind.unwrap_or(m.letter)
}
fn amulet(w: &World) -> Option<&FloorItem> {
    if w.amulet || w.depth < k::AMULETLEVEL {
        None
    } else {
        w.items.iter().find(|it| it.cls == k::AMULET)
    }
}
fn carrier(w: &World) -> Option<&Mon> {
    let (id, _) = w.amulet_carrier?;
    if amulet(w).is_some() {
        None
    } else {
        w.monsters.iter().find(|m| m.ident == id)
    }
}
impl Strategy {
    pub fn deep_new_level(&mut self, w: &World) {
        let s = &mut self.deep;
        s.depth = Some(w.depth);
        s.carry_polys.clear();
        s.carry_waited.clear();
        s.carry_none = false;
        s.hunter_seen = None;
        s.cut_td = None;
        s.hunt_ok = None;
    }
    pub fn deep_mean(&self, m: &Mon) -> bool {
        if let Some(mean) = m.mean {
            return mean;
        }
        Self::mean(m)
    }
    pub fn deep_is_carrier(&self, w: &World, m: &Mon) -> bool {
        !w.amulet && w.amulet_carrier.is_some_and(|(n, _)| m.ident == n)
    }
    pub fn deep_keep_zero(&self, w: &World, order: &[&Mon]) -> bool {
        order.iter().any(|m| self.deep_is_carrier(w, m))
            || self
                .deep
                .hunt_ok
                .is_some_and(|(d, id)| d == w.depth && order.iter().any(|m| m.ident == id))
    }
    pub fn deep_keep_value(&self, w: &World, name: &str, stage: i32, hard_names: &[&str]) -> f64 {
        let p = &self.params;
        let hard = hard_names.contains(&name);
        let mut v = if w.amulet && w.depth <= 21 {
            return 0.;
        } else if w.amulet || w.depth >= k::AMULETLEVEL {
            if hard {
                p.tool_keep_deep.0
            } else {
                p.tool_keep_deep.1
            }
        } else {
            p.tool_keep
                .iter()
                .find(|(top, _, _)| w.depth <= *top)
                .map_or(0., |(_, h, s)| if hard { *h } else { *s })
        };
        if hard && v > 0. {
            let n = tether::hard(w);
            if n <= p.tool_keep_last_n {
                v += p.tool_keep_last;
            } else if n >= p.keep_many {
                v /= 2.;
            }
        }
        if name == "scroll.hold" && !w.amulet && (13..=21).contains(&w.depth) {
            v += 0.05;
        }
        if stage == 3 {
            v /= 2.;
        }
        v
    }
    pub fn deep_plan_cost(&self, w: &World, target: Pos, blocked: &HashSet<usize>) -> Option<f64> {
        w.map
            .first_plan_cost(w.me.pos, target, blocked.iter().copied().collect())
    }
    pub fn deep_is_cut(&self, w: &World) -> bool {
        let key = (w.turn, w.me.pos, w.depth, w.monsters.len());
        if let Some((_, v)) = self.deep.cut_cache.get().filter(|(k, _)| *k == key) {
            return v;
        }
        let cut = w.stairs.is_some_and(|st| {
            let walls = self.walls(w);
            let walls = walls.into_iter().collect::<Vec<_>>();
            nav::path(
                w.map.nav(),
                idx(w.me.pos),
                &[idx(st)],
                &walls,
                &[],
                Traps::Ok,
            )
            .is_none()
                && !w
                    .map
                    .search_plan(
                        w.me.pos,
                        &[st],
                        &SearchOptions {
                            blocked: walls,
                            ..Default::default()
                        },
                    )
                    .is_empty()
        });
        self.deep.cut_cache.set(Some((key, cut)));
        cut
    }
    pub fn deep_up_escape(&self, w: &World) -> bool {
        let key = (w.turn, w.me.pos, w.depth);
        if let Some((_, v)) = self.deep.up_cache.get().filter(|(k, _)| *k == key) {
            return v;
        }
        let ok = w.stairs.is_some_and(|p| {
            w.me.pos == p
                || nav::path(
                    w.map.nav(),
                    idx(w.me.pos),
                    &[idx(p)],
                    &self.cells_near_monsters(w).into_iter().collect::<Vec<_>>(),
                    &[],
                    Traps::Avoid,
                )
                .is_some()
        });
        self.deep.up_cache.set(Some((key, ok)));
        ok
    }
    pub fn deep_up_leave(&mut self, w: &World) -> Option<Decision> {
        if !w.amulet || w.stairs != Some(w.me.pos) || w.me.levit == Some(true) {
            return None;
        }
        let mut mons: Vec<_> = w.monsters.iter().collect();
        mons.sort_by_key(|m| (nav::chebyshev(m.pos, w.me.pos), m.ident));
        for m in mons {
            if m.awake == Some(false)
                || m.targets_me == Some(false)
                || m.disguised
                || m.held == Some(true)
            {
                continue;
            }
            if nav::chebyshev(m.pos, w.me.pos) > self.params.up_see {
                break;
            }
            let p = self.duel(w, &[m], true).p_win;
            if p < 0.9 {
                return Some(dec(
                    Intent::Ascend,
                    Thought::new("stairs.return_up")
                        .with("m", m.kind)
                        .with("p", Self::pct(p)),
                    Goal::at("up", w.me.pos),
                    false,
                    "up",
                    None,
                ));
            }
        }
        None
    }
    pub fn deep_up_pickup(&mut self, w: &World, tree: &Tree) -> Option<Decision> {
        if !w.amulet {
            return None;
        }
        let come: Vec<_> = w
            .monsters
            .iter()
            .filter(|m| {
                m.awake != Some(false)
                    && m.targets_me != Some(false)
                    && !m.disguised
                    && m.held != Some(true)
                    && !Self::erratic(m)
                    && tree
                        .dist_to(idx(m.pos))
                        .is_some_and(|d| d <= self.params.up_fetch)
            })
            .collect();
        if come.is_empty() {
            return None;
        }
        let order = self.order(w, &come);
        let p = self.duel(w, &order, true).p_win;
        if p >= self.need(w) || self.deep_up_escape(w) {
            return None;
        }
        let adj = order
            .iter()
            .any(|m| nav::can_step(w.map.nav(), w.me.pos, m.pos));
        let d = self.items_rescue(w, &order, p, adj, 2, false);
        d
    }
    pub fn deep_confused(&mut self, w: &World, awake: &[&Mon]) -> Option<Decision> {
        if w.me.confused != Some(true) {
            return None;
        }
        let near: Vec<_> = w
            .monsters
            .iter()
            .filter(|m| {
                m.awake != Some(false)
                    && m.targets_me != Some(false)
                    && !m.disguised
                    && nav::chebyshev(m.pos, w.me.pos) <= 2
            })
            .collect();
        if near.is_empty() {
            return None;
        }
        let order = self.order(w, &near);
        let p = self.duel(w, &order, true).p_win;
        let adj = order
            .iter()
            .any(|m| nav::can_step(w.map.nav(), w.me.pos, m.pos));
        if p < self.need(w) {
            self.items.wand_scale = 0.8;
            let d = self.items_rescue(w, &order, p, adj, 2, false);
            self.items.wand_scale = 1.;
            if d.is_some() {
                return d;
            }
        }
        if !awake.is_empty() {
            let m = self.order(w, awake)[0];
            return Some(dec(
                Intent::Attack {
                    dir: nav::dir_key(w.me.pos, m.pos)?,
                    target: Some(m.ident),
                },
                Thought::new("state.confused_stand")
                    .with("m", m.kind)
                    .with("p", Self::pct(p)),
                Goal::numbered("mon", m.ident),
                false,
                "fight",
                None,
            ));
        }
        let m = order[0];
        Some(dec(
            Intent::Search(1),
            Thought::new("state.confused_wait").with("m", m.kind),
            Goal::at("confused", w.me.pos),
            true,
            "confused",
            None,
        ))
    }
}
