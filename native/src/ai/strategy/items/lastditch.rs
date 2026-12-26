//! The last resort in a losing fight: every tool in the pack, with the chance it gives.
use super::*;
mod burst;
mod choice;
mod corner;
mod evaluate;
mod pressure;
pub const HARD_TOOLS: [&str; 5] = [
    "scroll.scare",
    "scroll.hold",
    "scroll.teleport",
    "wand.poly",
    "wand.away",
];
pub fn wand_name(k: i32) -> Option<&'static str> {
    Some(match k {
        k::WS_TELAWAY => "wand.away",
        k::WS_SLOW_M => "wand.slow",
        k::WS_ELECT | k::WS_FIRE | k::WS_COLD => "wand.bolt",
        k::WS_MISSILE => "wand.missile",
        k::WS_DRAIN => "wand.drain",
        k::WS_POLYMORPH => "wand.poly",
        k::WS_CANCEL => "wand.cancel",
        _ => return None,
    })
}
pub fn wand_tier(k: i32) -> i32 {
    match k {
        k::WS_TELAWAY | k::WS_SLOW_M => 1,
        k::WS_POLYMORPH | k::WS_CANCEL => 3,
        _ => 2,
    }
}
fn wand_tid(name: &str) -> &'static str {
    match name {
        "wand.away" => "zap.away",
        "wand.slow" => "zap.slow",
        "wand.bolt" => "zap.bolt",
        "wand.missile" => "zap.missile",
        "wand.drain" => "zap.drain",
        "wand.poly" => "zap.poly",
        "wand.cancel" => "zap.cancel",
        _ => unreachable!(),
    }
}
#[derive(Clone, Debug)]
pub struct Tool {
    pub name: String,
    pub tier: i32,
    pub p1: f64,
    pub item: PackItem,
    pub tid: String,
    pub dir: Option<char>,
    pub target: Option<i32>,
    pub back: bool,
}
impl Tool {
    pub fn new(name: &str, tier: i32, p1: f64, i: &PackItem, tid: &str) -> Self {
        Self {
            name: name.into(),
            tier,
            p1,
            item: i.clone(),
            tid: tid.into(),
            dir: None,
            target: None,
            back: false,
        }
    }
}
fn inside(p: Pos) -> bool {
    (1..=22).contains(&p.0) && (0..80).contains(&p.1)
}
fn ray<'w>(w: &'w World, dir: char, src: Option<Pos>, walls: &str) -> Option<&'w Mon> {
    let mut p = src.unwrap_or(w.me.pos);
    loop {
        p = nav::step(p, dir)?;
        if !inside(p) {
            return None;
        }
        if let Some(m) = w.monsters.iter().rev().find(|m| m.pos == p && !m.disguised) {
            return Some(m);
        }
        if walls.contains(w.map.pch[idx(p)]) {
            return None;
        }
    }
}
pub fn ray_target(w: &World, dir: char, src: Option<Pos>) -> Option<&Mon> {
    ray(w, dir, src, " |-")
}
fn bolt(w: &World, dir: char, arch: bool) -> (Option<&Mon>, bool) {
    let mut p = w.me.pos;
    let mut target = None;
    for n in 1..=k::BOLT_LENGTH {
        p = nav::step(p, dir).unwrap();
        if !inside(p) {
            return (target, n <= 3);
        }
        let tile = w.map.pch[idx(p)];
        // An identified visible monster covers the doorway. A recalled
        // position outside sight cannot certify that the door is occupied.
        let covered = arch
            && tile == '+'
            && w.monsters
                .iter()
                .any(|m| m.pos == p && m.visible && !m.disguised && m.kind.is_some());
        if !covered && " |-+".contains(tile) {
            return (target, n <= 3);
        }
        if target.is_none() {
            target = w.monsters.iter().rev().find(|m| m.pos == p);
        }
    }
    (target, false)
}
pub fn my_room(w: &World) -> Option<(i32, i32, i32, i32)> {
    let (y, x) = w.me.pos;
    w.rooms
        .iter()
        .copied()
        .find(|&(ry, rx, h, wd)| ry < y && y < ry + h - 1 && rx < x && x < rx + wd - 1)
}
pub fn drain_group_opt(w: &World) -> Option<Vec<&Mon>> {
    if let Some((ry, rx, h, wd)) = my_room(w) {
        return Some(
            w.monsters
                .iter()
                .filter(|m| {
                    let (y, x) = m.pos;
                    ry <= y && y < ry + h && rx <= x && x < rx + wd
                })
                .collect(),
        );
    }
    let hero = w.me.pos;
    let ground = &w.map.pch;
    if !"#+".contains(ground[idx(hero)]) {
        return None;
    }
    let mut seen = HashSet::from([hero]);
    let mut todo = vec![hero];
    while let Some((y, x)) = todo.pop() {
        for dy in -1..=1 {
            for dx in -1..=1 {
                let p = (y + dy, x + dx);
                if inside(p) && ground[idx(p)] == '#' && seen.insert(p) {
                    todo.push(p);
                }
            }
        }
    }
    let mut out: Vec<_> = w
        .monsters
        .iter()
        .filter(|m| m.pos != hero && seen.contains(&m.pos) && ground[idx(m.pos)] != '+')
        .collect();
    if ground[idx(hero)] == '+' {
        if let Some(&(ry, rx, h, wd)) = w.rooms.iter().find(|&&(ry, rx, h, wd)| {
            ry <= hero.0 && hero.0 < ry + h && rx <= hero.1 && hero.1 < rx + wd
        }) {
            out.extend(w.monsters.iter().filter(|m| {
                let (y, x) = m.pos;
                ry < y && y < ry + h - 1 && rx < x && x < rx + wd - 1
            }));
        }
    }
    Some(out)
}
pub fn drain_group(w: &World) -> Vec<&Mon> {
    drain_group_opt(w).unwrap_or_default()
}
fn aim<'w>(
    w: &'w World,
    order: &[&Mon],
    how: &str,
    arch: bool,
) -> BTreeMap<i32, (char, &'w Mon, bool)> {
    let mut out = BTreeMap::new();
    for (_, dir) in nav::DIR_KEYS {
        let (m, back) = match how {
            "bolt" => bolt(w, dir, arch),
            "missile" => (ray(w, dir, None, " |-+"), false),
            _ => (ray_target(w, dir, None), false),
        };
        if let Some(m) = m.filter(|m| order.iter().any(|x| m.ident == x.ident)) {
            out.entry(m.ident).or_insert((dir, m, back));
        }
    }
    out
}
