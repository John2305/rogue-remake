//! On deep levels, how far to go from the stairs: what a detour costs and what an item is worth.
use crate::ai::config::Params;
use crate::ai::knowledge as k;
use crate::ai::model::{FloorItem, World};
use crate::ai::nav::{self, DistMap, Traps, Tree, idx};
use std::collections::{BTreeSet, HashSet};
mod policy;

pub const T_DOOR: i32 = 0;
pub const T_TELEP: i32 = 4;
#[derive(Clone, Debug, Default)]
pub struct State {
    pub depth: Option<i32>,
    pub trips: i32,
    pub away: bool,
}
pub fn hard(w: &World) -> i32 {
    w.pack
        .iter()
        .map(|it| match (it.cls, it.which) {
            ('/', Some(k::WS_POLYMORPH | k::WS_TELAWAY)) => it.arm.unwrap_or(0).max(0),
            ('?', Some(k::S_SCARE | k::S_HOLD | k::S_TELEP)) => {
                if it.count == 0 {
                    1
                } else {
                    it.count
                }
            }
            _ => 0,
        })
        .sum()
}
pub fn price(w: &World, p: &Params, time: Option<f64>) -> f64 {
    let base = p
        .time_price
        .iter()
        .find(|(top, _)| w.depth <= *top)
        .or_else(|| p.time_price.last())
        .unwrap()
        .1;
    if let Some(time) = time {
        return base * time;
    }
    base * match hard(w) {
        3.. => 0.7,
        ..=1 => 1.5,
        _ => 1.,
    }
}
pub fn value(w: &World, it: &FloorItem, p: &Params) -> f64 {
    if it.cls == k::AMULET {
        return 1000.;
    }
    if it.which.is_none() && it.cls != k::FOOD {
        if w.map.dropped.get(&idx(it.pos)) == Some(&it.cls) {
            return 0.;
        }
        return match it.cls {
            '!' => 12.,
            '?' => 14.,
            '=' | '/' => 20.,
            ']' => 15.,
            ')' => 5.,
            _ => 0.,
        };
    }
    let kind = it.which.unwrap_or(-1);
    let mut v = match it.cls {
        '/' => {
            if it.arm.is_some_and(|n| n <= 0) {
                return 0.;
            }
            match kind {
                k::WS_POLYMORPH | k::WS_TELAWAY => {
                    (if kind == k::WS_POLYMORPH { 30. } else { 25. })
                        * it.arm.map_or(1., |n| n.min(5) as f64 / 5.)
                }
                k::WS_SLOW_M => 10.,
                k::WS_DRAIN => 6.,
                k::WS_ELECT | k::WS_FIRE | k::WS_COLD => 8.,
                k::WS_CANCEL => 4.,
                k::WS_MISSILE => 2.,
                _ => 0.,
            }
        }
        '?' => match kind {
            k::S_SCARE => {
                if it.found == Some(true) {
                    0.
                } else {
                    15.
                }
            }
            k::S_HOLD => 15.,
            k::S_TELEP => 10.,
            k::S_CONFUSE => 5.,
            k::S_ARMOR => 4.,
            k::S_ENCH => 2.,
            k::S_PROTECT => {
                if (9..=18).contains(&w.depth) {
                    4.
                } else {
                    2.
                }
            }
            k::S_MAP if w.depth >= 13 => p.map_value,
            k::S_SLEEP
                if w.me.mon_plus4 == Some(true)
                    && !w
                        .pack
                        .iter()
                        .any(|a| a.cls == '?' && a.which == Some(k::S_SLEEP)) =>
            {
                10.
            }
            _ => 0.,
        },
        '!' => match kind {
            k::P_HASTE => 6.,
            k::P_HEALING | k::P_XHEAL => {
                let have: i32 = w
                    .pack
                    .iter()
                    .filter(|a| a.cls == '!' && matches!(a.which, Some(k::P_HEALING | k::P_XHEAL)))
                    .map(|a| a.count)
                    .sum();
                if have >= 2 {
                    2.
                } else if kind == k::P_HEALING {
                    5.
                } else {
                    6.
                }
            }
            k::P_RAISE => 10.,
            k::P_STRENGTH => 2.,
            k::P_LEVIT if w.depth >= 17 => p.levit_value,
            _ => 0.,
        },
        ']' => it.arm.map_or(0., |a| {
            let best = w
                .pack
                .iter()
                .filter(|it| it.cls == ']')
                .filter_map(|it| it.arm)
                .min()
                .unwrap_or(k::PLAYER_BASE_ARM);
            0.0f64.max(3.5 * (best - a) as f64)
        }),
        ')' => {
            let cur = w.me.weapon.as_ref().and_then(|a| a.which);
            match kind {
                5 if cur != Some(5) => 6.,
                1 if !matches!(cur, Some(1 | 5)) => 3.,
                7 => 5.,
                k::ARROW => {
                    let have: i32 = w
                        .pack
                        .iter()
                        .filter(|a| a.cls == ')' && a.which == Some(k::ARROW))
                        .map(|a| a.count)
                        .sum();
                    if have < 15 { 6. } else { 3. }
                }
                4 | 6 => 2.,
                8 => 1.,
                _ => 0.,
            }
        }
        '=' => {
            let plus = it.arm.unwrap_or(0);
            if it.cursed == Some(true) {
                0.
            } else {
                match kind {
                    12 => p.stealth_value,
                    9 => 8.,
                    0 if plus > 0 => (4 * plus) as f64,
                    1 | 7 | 8 if plus > 0 => (2 * plus) as f64,
                    2 if (3..=12).contains(&w.depth) => 2.,
                    13 if (9..=18).contains(&w.depth) => 2.,
                    10 => 1.,
                    _ => 0.,
                }
            }
        }
        k::FOOD => {
            if w.pack
                .iter()
                .filter(|a| a.cls == k::FOOD)
                .map(|a| a.count)
                .sum::<i32>()
                < 2
            {
                10.
            } else {
                0.
            }
        }
        _ => 0.,
    };
    if v > 0.
        && matches!(
            (it.cls, kind),
            ('/', k::WS_POLYMORPH | k::WS_TELAWAY) | ('?', k::S_SCARE | k::S_HOLD | k::S_TELEP)
        )
    {
        match hard(w) {
            6.. => v *= 0.5,
            ..=1 => v *= 2.0,
            _ => {}
        }
    }
    v
}
pub fn crossings(path: &[usize], halo: &HashSet<usize>, room: &HashSet<usize>) -> i32 {
    let mut n = 0;
    let mut inside = false;
    for c in path {
        let r = room.contains(c);
        if inside != r {
            n += 1;
            inside = r;
        }
        if halo.contains(c) {
            n += 1;
        }
    }
    n
}
impl State {
    pub fn tick(&mut self, w: &World) {
        if self.depth != Some(w.depth) {
            self.depth = Some(w.depth);
            self.trips = 0;
            self.away = false;
        }
        if w.stairs == Some(w.me.pos) {
            self.away = false;
        }
    }
    pub fn note_trip(&mut self, w: &World) {
        if w.stairs == Some(w.me.pos) && !self.away {
            self.trips += 1;
            self.away = true;
        }
    }
    pub fn fetch_ok(
        &mut self,
        w: &World,
        tree: &Tree,
        it: &FloorItem,
        path: &[usize],
        halo: &HashSet<usize>,
        room: &HashSet<usize>,
        smap: Option<&DistMap>,
        item_value: f64,
        time: f64,
        door: f64,
        deep_price: Option<f64>,
        p: &Params,
    ) -> bool {
        if it.cls == k::AMULET {
            return true;
        }
        if w.depth >= 17 && self.trips >= p.tether_trips && !self.away {
            return false;
        }
        let n = path.len() as i32;
        let detour = w
            .stairs
            .and_then(|st| tree.dist_to(idx(st)))
            .zip(smap.and_then(|d| d.get(idx(it.pos)).copied()))
            .map_or(2 * n, |(d0, d2)| n + d2 - d0);
        let doors = crossings(path, halo, room);
        if it.cls == k::GOLD && w.depth <= 12 {
            true
        } else if item_value <= 0. {
            detour < p.gold_detour && doors == 0
        } else {
            let cost = detour as f64 / 100. * time + deep_price.unwrap_or(doors as f64 * door);
            item_value >= cost * p.tether_margin
        }
    }
}
pub fn exits(w: &World, kind: i32) -> BTreeSet<usize> {
    w.map
        .trap
        .iter()
        .filter(|(_, t)| t.0 == Some(kind))
        .map(|(&c, _)| c)
        .collect()
}
pub fn trap_route(w: &World, danger: &[usize], kind: i32) -> Option<Vec<usize>> {
    let goals = exits(w, kind);
    let blocked: Vec<_> = danger
        .iter()
        .copied()
        .filter(|j| !goals.contains(j))
        .collect();
    nav::path(
        w.map.nav(),
        idx(w.me.pos),
        &goals.into_iter().collect::<Vec<_>>(),
        &blocked,
        &[],
        Traps::Never,
    )
}
