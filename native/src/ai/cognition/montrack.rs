//! Public monster tracks, their ambiguous identities and inferred combat state.
use super::map::Rect;
use super::screenmap::{arg, arg_text, direction, mon_name, msg_recs, push_value, seen, sub};
use crate::ai::knowledge as k;
use crate::ai::model::{Est, Me, Mon, PackItem, World};
use crate::ai::nav::{Pos, chebyshev, idx, pos};
use crate::ai::senses::{Acc, PublicView};
use crate::ai::value::Value;
use crate::messages::{Record, Value as Arg};
use std::collections::{BTreeMap, BTreeSet};
#[cfg(test)]
mod awake_tests;
mod contact;
mod effects;
#[cfg(test)]
mod strike_tests;
mod update;

const RELINK: i32 = 20;
const ASLEEP_AFTER: i32 = 3;
const LOST_KEEP: i32 = 3;
const UNSEEN_KEEP: i32 = 3;
const FLAME_KEEP: i32 = 10;
#[derive(Debug, Clone)]
struct Track {
    id: i32,
    letter: char,
    pos: Pos,
    last: i32,
    still: i32,
    awake: Option<bool>,
    hit_me: bool,
    hp: Vec<f64>,
    hp_q: Option<(i32, i32, i32)>,
    held: Option<bool>,
    slowed: Option<bool>,
    hasted: Option<bool>,
    cancelled: Option<bool>,
    conf_until: Option<i32>,
    gazed: Option<bool>,
    away: i32,
    dist: Option<i32>,
    on_screen: bool,
    lost_at: Option<i32>,
}
impl Track {
    fn new(id: i32, letter: char, pos: Pos, turn: i32, lvl: i32) -> Self {
        Self {
            id,
            letter,
            pos,
            last: turn,
            still: turn,
            awake: None,
            hit_me: false,
            hp: k::dice_dist(lvl.max(1), 8),
            hp_q: None,
            held: Some(false),
            slowed: Some(false),
            hasted: Some(false),
            cancelled: Some(false),
            conf_until: None,
            gazed: None,
            away: 0,
            dist: None,
            on_screen: true,
            lost_at: None,
        }
    }
}
#[derive(Clone, Debug, Default)]
pub struct MonTrack {
    gold_seen: BTreeSet<usize>,
    next_id: i32,
    tracks: BTreeMap<i32, Track>,
    ice_sites: BTreeSet<Pos>,
    turn: i32,
    prev_pos: Option<Pos>,
    keys: Vec<(String, String)>,
    last_cmd: String,
    me_prev: Option<Me>,
    pack_prev: Vec<PackItem>,
    unseen_hits: Vec<i32>,
    flame_at: Option<i32>,
    pending_poly: Option<(Pos, i32)>,
    prev_vis: Vec<bool>,
    prev_screen: Vec<Vec<char>>,
    // Public player positions, never monster ids. Two decision turns.
    footprints: Vec<(i32, Pos)>,
}
impl MonTrack {
    pub fn new() -> Self {
        Self {
            next_id: 1,
            ..Default::default()
        }
    }
    pub fn new_level(&mut self) {
        self.tracks.clear();
        self.ice_sites.clear();
        self.unseen_hits.clear();
        self.flame_at = None;
        self.pending_poly = None;
        self.gold_seen.clear();
        self.footprints.clear();
    }
    pub fn note_keys(&mut self, keys: &str, waiting: &str) {
        if waiting == "command" {
            self.keys.clear();
            self.last_cmd = keys.to_owned();
        }
        self.keys.push((keys.to_owned(), waiting.to_owned()));
    }
    pub(super) fn note_observation(&mut self, w: &World, same_pack: bool) {
        self.me_prev = Some(w.me.clone());
        if same_pack {
            // The classifier moved its last observed pack into this
            // world. Level changes preserve this inventory too.
            debug_assert_eq!(self.pack_prev, w.pack);
            return;
        }
        // PackItem equality covers the complete public classification,
        // including count, worn state, charge markings, and inscriptions.
        if self.pack_prev != w.pack {
            self.pack_prev.clone_from(&w.pack);
        }
    }
    fn speed(&self, t: &Track, depth: i32) -> i32 {
        let fly = k::FLYERS.contains(t.letter);
        let hasted = t.hasted == Some(true);
        if fly || hasted || depth >= 30 { 2 } else { 1 }
    }
    fn cmd_dir(&self) -> Option<Pos> {
        self.keys
            .iter()
            .filter(|(_, w)| w == "direction")
            .find_map(|(k, _)| direction(k))
            .or_else(|| direction(&self.last_cmd))
    }
    fn cmd_item(&self) -> Option<char> {
        self.keys
            .iter()
            .find(|(k, w)| w == "item" && k.chars().count() == 1)
            .and_then(|(k, _)| k.chars().next())
    }
    fn line_target(&self, start: Pos, d: Pos, limit: i32) -> Option<i32> {
        for n in 1..=limit {
            let p = (start.0 + n * d.0, start.1 + n * d.1);
            if let Some(t) = self
                .tracks
                .values()
                .rev()
                .find(|t| t.pos == p && t.lost_at.is_none())
            {
                return Some(t.id);
            }
        }
        None
    }
    fn damage(&self, thrown: bool) -> Vec<f64> {
        let mut dice = k::PLAYER_FIST;
        let mut plus = 0;
        let mut strength = 16;
        if let Some(me) = &self.me_prev {
            dice = &me.w_dmg;
            plus = me.w_dplus;
            strength = me.strength;
            if thrown
                && let Some(it) = self
                    .pack_prev
                    .iter()
                    .find(|p| Some(p.letter) == self.cmd_item())
            {
                dice = it
                    .hurl
                    .as_deref()
                    .filter(|s| !s.is_empty())
                    .or(it.dmg.as_deref().filter(|s| !s.is_empty()))
                    .unwrap_or(dice);
                plus = it.dplus.unwrap_or(0);
            }
        }
        let mut dist = vec![0.];
        if let Some(&(n, s)) = k::parse_dice(if dice.is_empty() { "1x4" } else { dice }).first() {
            let bonus = plus + k::add_dam(strength);
            for (v, p) in k::dice_dist(n, s)
                .into_iter()
                .enumerate()
                .filter(|(_, p)| *p != 0.)
            {
                let d = (v as i32 + bonus).max(0) as usize;
                if dist.len() <= d {
                    dist.resize(d + 1, 0.);
                }
                dist[d] += p;
            }
        }
        if dist.len() == 1 { vec![0., 1.] } else { dist }
    }
}
fn sub_damage(hp: &[f64], dmg: &[f64]) -> Vec<f64> {
    let mut out = vec![0.; hp.len()];
    for (h, &ph) in hp.iter().enumerate() {
        if ph != 0. {
            for (d, &pd) in dmg.iter().take(h).enumerate() {
                if pd != 0. {
                    out[h - d] += ph * pd;
                }
            }
        }
    }
    let total = k::py_sum(out.iter().copied());
    if total <= 0. {
        return hp.to_vec();
    }
    for v in &mut out {
        *v /= total;
    }
    out
}
fn quantiles(dist: &[f64]) -> (i32, i32, i32) {
    let total = k::py_sum(dist.iter().copied());
    if total <= 0. {
        return (1, 1, 1);
    }
    let mut qs = [None; 3];
    let mut acc = 0.;
    for (v, p) in dist.iter().enumerate().filter(|(_, p)| **p != 0.) {
        acc += p / total;
        for (q, bound) in qs.iter_mut().zip([0.05, 0.7, 0.95]) {
            if q.is_none() && acc >= bound {
                *q = Some(v as i32);
            }
        }
        if qs[2].is_some() {
            break;
        }
    }
    let last = dist.iter().rposition(|p| *p != 0.).unwrap() as i32;
    (
        qs[0].filter(|i| *i != 0).unwrap_or(1),
        qs[1].filter(|i| *i != 0).unwrap_or(last),
        qs[2].filter(|i| *i != 0).unwrap_or(last),
    )
}
fn typical(depth: i32) -> char {
    k::typical_foes(depth)
        .into_iter()
        .map(|t| t.0)
        .max_by_key(|&c| (k::monster(c).unwrap().lvl, c))
        .unwrap_or('D')
}
fn stats(c: char, depth: i32) -> k::MonsterStats {
    k::monster_stats(c, depth).unwrap_or_else(|| k::monster_stats('Z', depth).unwrap())
}
fn room_of(rooms: &[Rect], slots: &[i32], p: Pos) -> Option<String> {
    rooms
        .iter()
        .zip(slots)
        .find(|&(&(y, x, h, w), _)| (y..y + h).contains(&p.0) && (x..x + w).contains(&p.1))
        .map(|(_, s)| format!("r{s}"))
}
fn no_arg(r: &Record, name: &str) -> bool {
    matches!(arg(r, name), None | Some(Arg::None))
}
fn is_unseen(r: &Record) -> bool {
    arg(r, "unseen") == Some(&Arg::Flag(true))
}
