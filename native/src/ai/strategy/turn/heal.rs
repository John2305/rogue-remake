//! Walk ahead of pursuers while natural healing outpaces them.
//!
//! chase.c: a monster that has to move next to the hero does not strike in the same turn, and a
//! flyer moves a second time only when the first move left it two squares away. A step onto a
//! square no pursuer can reach across is therefore free. daemons.c: from experience level 8 the
//! hero heals rnd(level - 7) + 1 points every third quiet turn. Monsters never heal.
//!
//! The search uses the player's own map. Unseen squares beside the floor of a dark room count as
//! probable floor, but never for the step taken now.
use super::*;
use crate::ai::nav::{Chaser, DistMap, NavMap};

/// How many free steps are looked for, how many positions are tried, and what a step onto a
/// square nobody has seen yet is worth.
const HORIZON: u8 = 24;
const NODES: usize = 1200;
const FOG: f32 = 0.75;

#[derive(Clone)]
pub struct State {
    /// The turn of the last step of the walk under way.
    walk: Option<i32>,
    /// Steps spent on this level.
    used: i32,
    /// Hit points at the last step of a walk, and the turn of the last blow taken on one.
    hp: i32,
    struck: i32,
    /// No walks before this turn.
    pause: i32,
}
impl Default for State {
    fn default() -> Self {
        Self {
            walk: None,
            used: 0,
            hp: 0,
            struck: -99,
            pause: 0,
        }
    }
}
impl State {
    pub fn walking(&self) -> bool {
        self.walk.is_some()
    }
}

enum Seen {
    Open,
    Done(u8, f32),
}

/// The search for free steps: where the hero may go, who follows, and what has been tried.
struct Lane<'a> {
    lm: NavMap<'a>,
    ok: &'a [u8],
    fog: &'a [u8],
    kinds: &'a [Chaser],
    occupied: &'a [usize],
    far: HashMap<usize, DistMap>,
    seen: HashMap<(usize, Vec<usize>), Seen>,
    nodes: usize,
}

impl Lane<'_> {
    /// Free steps from here, each with the pursuers' answer. Known and open squares first.
    fn options(&mut self, me: usize, foes: &[usize]) -> Vec<(usize, Vec<usize>)> {
        let mut out = Vec::with_capacity(8);
        for j in nav::moves(self.lm, me, Some(self.ok)) {
            if foes.contains(&j) || self.occupied.contains(&j) {
                continue;
            }
            if let Some(next) =
                nav::chasers_move(self.lm, j, foes, self.kinds, self.occupied, &mut self.far)
            {
                out.push((j, next));
            }
        }
        out.sort_by_key(|(j, _)| {
            let ways_on = nav::moves(self.lm, *j, Some(self.ok)).len();
            (self.fog[*j], std::cmp::Reverse(ways_on))
        });
        out
    }

    /// How many more free steps can follow, at most `left`. A position met again is a loop.
    fn reach(&mut self, me: usize, foes: &[usize], left: u8) -> f32 {
        if left == 0 {
            return 0.;
        }
        let key = (me, foes.to_vec());
        match self.seen.get(&key) {
            Some(Seen::Open) => return f32::from(left),
            Some(&Seen::Done(l, v)) if l >= left || v < 0.9 * f32::from(l) => {
                return v.min(f32::from(left));
            }
            _ => {}
        }
        if self.nodes >= NODES {
            return 0.;
        }
        self.nodes += 1;
        self.seen.insert(key.clone(), Seen::Open);
        let mut best = 0f32;
        for (j, next) in self.options(me, foes) {
            let worth = if self.fog[j] != 0 { FOG } else { 1. };
            best = best.max(worth * (1. + self.reach(j, &next, left - 1)));
            if best >= 0.98 * f32::from(left) {
                break;
            }
        }
        self.seen.insert(key, Seen::Done(left, best));
        best
    }
}

/// Up to three layers of unseen squares next to the known floor of a dark room. What stays blank
/// beside a square the hero has stood on is rock: floor and passages show from there.
fn fog(w: &World) -> Vec<u8> {
    let m = &w.map;
    let mut out = vec![0u8; m.walk.len()];
    let mut ring: Vec<usize> = (0..m.walk.len())
        .filter(|&i| m.known[i] != 0 && m.ground[i] == '.')
        .collect();
    for _ in 0..3 {
        let mut next = Vec::new();
        for &i in &ring {
            let (y, x) = pos(i);
            for dy in -1..=1 {
                for dx in -1..=1 {
                    let p = (y + dy, x + dx);
                    if !(1..=21).contains(&p.0) || !(1..=78).contains(&p.1) {
                        continue;
                    }
                    let j = idx(p);
                    if m.known[j] == 0 && m.walk[j] == 0 && m.near_stood[j] == 0 && out[j] == 0 {
                        out[j] = 1;
                        next.push(j);
                    }
                }
            }
        }
        ring = next;
    }
    out
}

/// Hit points a quiet turn brings on average (daemons.c, doctor).
pub(super) fn healing(w: &World) -> f32 {
    let lvl = w.me.lvl;
    let own = if lvl < 8 {
        1. / (21 - 2 * lvl).max(1) as f32
    } else {
        (lvl - 6) as f32 / 6.
    };
    let rings = &w.me.rings;
    own + rings.iter().filter(|r| r.which == Some(k::R_REGEN)).count() as f32
}

impl Strategy {
    /// Struck twice on the way: somebody is faster than he looks (hasted by a wand tried on him,
    /// or unseen). Do something else for a while.
    fn walk_fails(&mut self, w: &World, going: bool) -> bool {
        if going && w.me.hp < self.heal.hp {
            let last = std::mem::replace(&mut self.heal.struck, w.turn);
            if w.turn - last <= 6 {
                self.heal.pause = w.turn + self.params.heal_walk_break;
            }
        }
        w.turn < self.heal.pause
    }

    /// The best free step ahead of `foes` and how many can follow from there.
    fn free_step(&self, w: &World, tree: &Tree, foes: &[&Mon]) -> Option<(f64, usize)> {
        let fog = fog(w);
        let m = &w.map;
        let (mut walk, mut stepok, mut ok) = (m.walk.clone(), m.stepok.clone(), tree.ok.clone());
        for i in (0..fog.len()).filter(|&i| fog[i] != 0) {
            walk[i] = 1;
            stepok[i] = 1;
            ok[i] = 1;
        }
        let (cells, mut kinds, kept) = self.stair_kite_set(w, foes);
        // Letters mean nothing while hallucinating: expect flyers.
        if w.me.halluc == Some(true) {
            kinds.iter_mut().for_each(|k| k.fly = true);
        }
        let occupied: Vec<_> = w
            .monsters
            .iter()
            .filter(|n| !kept.iter().any(|k| k.ident == n.ident))
            .map(|n| idx(n.pos))
            .collect();
        let mut lane = Lane {
            lm: NavMap {
                walk: &walk,
                stepok: &stepok,
                traps: m.nav().traps,
            },
            ok: &ok,
            fog: &fog,
            kinds: &kinds,
            occupied: &occupied,
            far: HashMap::new(),
            seen: HashMap::new(),
            nodes: 0,
        };
        let mut best: Option<(f64, usize)> = None;
        for (j, next) in lane.options(idx(w.me.pos), &cells) {
            // Later steps may assume floor beside an unseen square. This one may not: a diagonal
            // past an unseen wall would not move the hero at all.
            if fog[j] != 0 || !nav::can_step(m.nav(), w.me.pos, pos(j)) {
                continue;
            }
            let free = f64::from(1. + lane.reach(j, &next, HORIZON - 1));
            if best.is_none_or(|b| free > b.0) {
                best = Some((free, j));
            }
        }
        best
    }

    /// The next blow could kill. A step nobody can answer costs neither blood nor a potion, so it
    /// comes before any tool.
    pub(super) fn heal_walk_first(&mut self, w: &World, tree: &Tree) -> Option<Decision> {
        let walk = self.heal.walk;
        let step = self.heal_walk(w, tree);
        if step.is_none() {
            self.heal.walk = walk;
        }
        step
    }

    pub(super) fn heal_walk(&mut self, w: &World, tree: &Tree) -> Option<Decision> {
        let me = &w.me;
        let walk = self.heal.walk.take().filter(|turn| w.turn - turn <= 2);
        let going = walk.is_some();
        if !w.walks_to_heal
            || me.hp <= 0
            || me.lvl < self.params.heal_walk_lvl && healing(w) < 1.
            || me.hunger == "Faint"
            || [me.confused, me.held, me.blind].contains(&Some(true))
            || me.frozen.unwrap_or(0) > 0
            || me.stuck_trap.unwrap_or(0) > 0
            || self.heal.used >= self.params.heal_walk_max
        {
            return None;
        }
        if walk == Some(w.turn) {
            // The last step took no time. Something unseen is in the way.
            self.heal.used += 20;
            return None;
        }
        if self.walk_fails(w, going) {
            return None;
        }
        let enough = if going {
            self.params.heal_walk_until
        } else {
            self.params.heal_walk_below
        };
        if f64::from(me.hp) >= enough * f64::from(me.max_hp) {
            return None;
        }
        let foes: Vec<&Mon> = w
            .monsters
            .iter()
            .filter(|m| {
                m.awake != Some(false)
                    && m.targets_me != Some(false)
                    && !m.disguised
                    && m.held != Some(true)
                    && nav::chebyshev(m.pos, me.pos) <= 8
            })
            .collect();
        // A dragon does not have to come close.
        let dragon = |m: &&Mon| kind(m) == 'D' && m.cancelled != Some(true);
        if foes.len() > 4
            || !foes.iter().any(|m| nav::chebyshev(m.pos, me.pos) <= 2)
            || me.halluc != Some(true) && foes.iter().any(dragon)
        {
            return None;
        }
        let order = self.order(w, &foes);
        // A weak hero has no turns to give away, except where the fight would be his last.
        let odds = if me.hunger == "Weak" {
            self.params.heal_walk_odds_weak
        } else {
            self.params.heal_walk_odds
        };
        if !going && self.duel(w, &order, true).p_win >= odds {
            return None;
        }
        let need = if going {
            1.
        } else {
            self.params.heal_walk_free
        };
        let (_, first) = self
            .free_step(w, tree, &foes)
            .filter(|&(free, _)| free >= need)?;
        self.heal.walk = Some(w.turn);
        self.heal.used += 1;
        self.heal.hp = me.hp;
        let foe = order[0];
        let mut d = self.step(
            w,
            &[first],
            Thought::new("flee.heal")
                .with("m", foe.kind)
                .with("hp", me.hp)
                .with("max", me.max_hp),
            Some(Goal::numbered("recover", foe.ident)),
            true, // healing is progress for the guard, `heal_walk_max` bounds the steps on a level
            "flee",
        );
        d.info = Some(Value::fields([("guard_keep", true.into())]));
        Some(d)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::ai::cognition::map::LevelMap;
    use crate::ai::model::Est;
    use std::rc::Rc;

    /// A lit room of 5 by 12 squares, a griffin next to a wounded hero of level 11.
    fn room() -> World {
        let mut w = World {
            depth: 23,
            max_depth: 26,
            walks_to_heal: true,
            turn: 80,
            ..Default::default()
        };
        w.me.pos = (10, 30);
        w.me.hp = 20;
        w.me.max_hp = 65;
        w.me.lvl = 11;
        w.me.ac = -6;
        w.monsters.push(Mon {
            ident: 3,
            pos: (10, 29),
            kind: Some('G'),
            letter: 'G',
            awake: Some(true),
            visible: true,
            targets_me: Some(true),
            lvl: 13,
            ac: 2,
            dmg: "4x3/3x5".into(),
            hp: Est {
                lo: 58.,
                hi: 58.,
                mean: 58.,
            },
            ..Default::default()
        });
        let m = Rc::make_mut(&mut w.map);
        for y in 7..=13 {
            for x in 26..=39 {
                let free = (8..=12).contains(&y) && (27..=38).contains(&x);
                put(m, (y, x), if free { '.' } else { '|' });
            }
        }
        w
    }
    fn put(m: &mut LevelMap, p: Pos, c: char) {
        let i = idx(p);
        m.known[i] = 1;
        m.ground[i] = c;
        m.pch[i] = c;
        m.walk[i] = u8::from(!"|-".contains(c));
        m.stepok[i] = m.walk[i];
    }
    fn go(w: &World, s: &mut Strategy) -> Option<Intent> {
        let t = Tree::new(w.map.nav(), idx(w.me.pos), &[], &[], false);
        s.heal_walk(w, &t).map(|d| d.intent)
    }

    #[test]
    fn a_wounded_hero_walks_ahead_and_stays_out_of_reach() {
        let mut w = room();
        let mut s = Strategy::new();
        for _ in 0..6 {
            let Some(Intent::Step(key)) = go(&w, &mut s) else {
                panic!("no step")
            };
            let to = nav::step(w.me.pos, key).unwrap();
            assert_eq!(nav::chebyshev(to, w.monsters[0].pos), 2, "{to:?}");
            let griffin = Chaser {
                fly: true,
                haste: false,
            };
            let next = nav::chasers_move(
                w.map.nav(),
                idx(to),
                &[idx(w.monsters[0].pos)],
                &[griffin],
                &[],
                &mut HashMap::new(),
            )
            .expect("a free step");
            w.me.pos = to;
            w.monsters[0].pos = pos(next[0]);
            w.turn += 1;
        }
    }

    #[test]
    fn healthy_low_level_or_dizzy_heroes_and_dragons_are_left_to_the_other_rules() {
        let none = |change: &dyn Fn(&mut World)| {
            let mut w = room();
            change(&mut w);
            assert!(go(&w, &mut Strategy::new()).is_none());
        };
        none(&|w| w.walks_to_heal = false);
        none(&|w| w.me.hp = 64);
        none(&|w| w.me.lvl = 7);
        none(&|w| w.me.confused = Some(true));
        none(&|w| w.monsters[0].kind = Some('D'));
        none(&|w| w.me.hunger = "Faint".into());
        none(&|w| (w.me.pos, w.monsters[0].pos) = ((8, 38), (9, 37))); // a corner
        let mut w = room();
        w.me.hunger = "Weak".into();
        assert!(
            go(&w, &mut Strategy::new()).is_some(),
            "the griffin would kill him first"
        );
    }

    #[test]
    fn two_blows_on_the_way_end_the_walk_for_a_while() {
        let mut w = room();
        let mut s = Strategy::new();
        assert!(go(&w, &mut s).is_some());
        for (turn, hp, walks) in [
            (81, 15, true),
            (82, 10, false),
            (83, 10, false),
            (110, 10, false),
            (130, 10, true),
        ] {
            w.turn = turn;
            w.me.hp = hp;
            assert_eq!(go(&w, &mut s).is_some(), walks, "turn {turn}");
        }
    }

    #[test]
    fn a_bend_of_a_passage_is_walked_past_a_dark_room() {
        // One square of the dark room's wall was never drawn. Guessed floor behind it reached the
        // corner of the passage, and the griffin seemed able to strike across solid rock.
        let mut w = room();
        w.me.pos = (15, 32);
        w.monsters[0].pos = (14, 32);
        let m = Rc::make_mut(&mut w.map);
        for v in [&mut m.known, &mut m.walk, &mut m.stepok] {
            v.fill(0);
        }
        m.ground.fill(' ');
        for x in 31..=33 {
            put(m, (12, x), '.');
            put(m, (13, x), if x == 32 { '+' } else { '-' });
        }
        let way: Vec<Pos> = std::iter::once((14, 32))
            .chain((32..=60).map(|x| (15, x)))
            .collect();
        for &p in &way {
            put(m, p, '#');
        }
        let ask = |w: &World| go(w, &mut Strategy::new());
        assert!(ask(&w).is_none(), "not known to be rock yet");
        let m = Rc::make_mut(&mut w.map);
        for (y, x) in way {
            for j in (y - 1..=y + 1).flat_map(|b| (x - 1..=x + 1).map(move |a| idx((b, a)))) {
                m.near_stood[j] = 1;
            }
        }
        assert_eq!(ask(&w), Some(Intent::Step('l')));
    }
}
