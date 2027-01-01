//! One blow, one step back, and telling a slow wand by what it did.
//!
//! sticks.c, WS_SLOW_M: the creature still answers the zap itself (t_turn is
//! set). From then on move_monst lets it act on every other turn. In a turn it
//! sits out the hero strikes. In a turn it acts he stands where it cannot
//! strike, and it spends that turn coming after him. Which turn is which is
//! read off the screen after every command: it struck, or it moved.
//!
//! An awake creature beside the hero strikes every turn (chase.c, do_chase).
//! One that answered a zap and lets the next turn pass has been slowed by it.
//! Both rules see only the screen, and both count from the first arrival on
//! level 17, like walking on to heal (`turn/heal.rs`).
use super::*;
use crate::ai::nav::NavMap;

/// Creatures a deep hero should not trade blows with.
fn big(m: &Mon) -> bool {
    matches!(glyph(m), 'D' | 'G' | 'J' | 'M' | 'U' | 'T')
}
fn squared(a: Pos, b: Pos) -> i32 {
    (a.0 - b.0).pow(2) + (a.1 - b.1).pow(2)
}

/// What the last command was given on, to compare the next screen with.
#[derive(Clone, Debug)]
struct Seen {
    depth: i32,
    ident: i32,
    kind: char,
    turn: i32,
    hp: i32,
    pos: Pos,
    swung: bool,
}
impl Seen {
    fn new(w: &World, m: &Mon, swung: bool) -> Self {
        Self {
            depth: w.depth,
            ident: m.ident,
            kind: glyph(m),
            turn: w.turn,
            hp: w.me.hp,
            pos: m.pos,
            swung,
        }
    }
    /// The same creature now. A track can break while it stays the only one of its kind here.
    fn find<'w>(&self, w: &'w World) -> Option<&'w Mon> {
        if w.depth != self.depth {
            return None;
        }
        w.monsters
            .iter()
            .find(|m| m.ident == self.ident && m.visible)
            .or_else(|| {
                let mut same = w.monsters.iter().filter(|m| {
                    m.visible && glyph(m) == self.kind && nav::chebyshev(m.pos, w.me.pos) <= 3
                });
                same.next().filter(|_| same.next().is_none())
            })
    }
    /// It struck or moved since. One message a swing is the hero's own.
    fn acted(&self, w: &World, m: &Mon) -> bool {
        let blows = w
            .events
            .iter()
            .filter(|e| matches!(e.as_str(), "hit" | "miss"))
            .count();
        w.me.hp < self.hp
            || m.pos != self.pos
            || blows > usize::from(self.swung)
            || w.events
                .iter()
                .any(|e| e == "gaze" || e.starts_with("bolt."))
    }
}

#[derive(Clone, Debug)]
struct Partner {
    seen: Seen,
    /// The coming turn is one it sits out.
    idle: bool,
    /// Blows taken in a row. Nothing slowed lands two.
    row: i32,
    steps: i32,
    /// Taken for slowed on the evidence of its silence, not of a named wand.
    guessed: bool,
}

/// An unnamed wand zapped at the creature beside the hero.
#[derive(Clone, Debug)]
struct Probe {
    seen: Seen,
    zapped: i32,
    look: String,
    letter: char,
    answered: bool,
}

#[derive(Clone, Debug, Default)]
pub struct State {
    partner: Option<Partner>,
    probe: Option<Probe>,
    /// Appearance of the wand that was seen to slow somebody, for the rest of the game.
    look: Option<String>,
    refuted: BTreeSet<String>,
}
impl State {
    pub(super) fn new_level(&mut self) {
        self.partner = None;
        self.probe = None;
    }
}

/// The player's map with the two fighters' own squares open.
struct Floor<'a> {
    walk: Vec<u8>,
    stepok: Vec<u8>,
    ok: Vec<u8>,
    traps: &'a [bool],
    stood: &'a [u8],
    others: Vec<Pos>,
    dragon: bool,
}
impl<'a> Floor<'a> {
    fn new(w: &'a World, m: &Mon, avoid: &HashSet<usize>) -> Self {
        let map = &w.map;
        let (mut walk, mut stepok) = (map.walk.clone(), map.stepok.clone());
        for p in [m.pos, w.me.pos] {
            walk[idx(p)] = 1;
            stepok[idx(p)] = 1;
        }
        let mut ok = walk.clone();
        for (i, o) in ok.iter_mut().enumerate() {
            if avoid.contains(&i) || map.trap.contains_key(&i) {
                *o = 0;
            }
        }
        let others: Vec<Pos> = w
            .monsters
            .iter()
            .filter(|x| x.ident != m.ident)
            .map(|x| x.pos)
            .collect();
        for &p in &others {
            ok[idx(p)] = 0;
        }
        Self {
            walk,
            stepok,
            ok,
            others,
            traps: map.nav().traps,
            stood: &map.stood,
            dragon: glyph(m) == 'D' && m.cancelled != Some(true),
        }
    }
    fn nav(&self) -> NavMap<'_> {
        NavMap {
            walk: &self.walk,
            stepok: &self.stepok,
            traps: self.traps,
        }
    }
    fn strikes(&self, m: Pos, at: Pos) -> bool {
        nav::can_step(self.nav(), m, at)
    }
    fn steps(&self, from: Pos, m: Pos) -> Vec<Pos> {
        nav::moves(self.nav(), idx(from), Some(&self.ok))
            .into_iter()
            .map(pos)
            .filter(|&p| p != m)
            .collect()
    }
    /// Steps after which it cannot strike, with nobody else beside them.
    fn away(&self, from: Pos, m: Pos) -> Vec<Pos> {
        self.steps(from, m)
            .into_iter()
            .filter(|&p| {
                !self.strikes(m, p) && !self.others.iter().any(|&o| nav::chebyshev(o, p) <= 1)
            })
            .collect()
    }
    /// Where it goes when the hero has stepped to `hero`.
    fn follow(&self, m: Pos, hero: Pos) -> Pos {
        nav::moves(self.nav(), idx(m), None)
            .into_iter()
            .map(pos)
            .filter(|&p| p != hero && !self.others.contains(&p))
            .chain(std::iter::once(m))
            .min_by_key(|&p| (squared(p, hero), p))
            .unwrap_or(m)
    }
    /// How often he can step out of reach again, at most `left` times.
    fn room(&self, hero: Pos, m: Pos, left: i32, been: &mut Vec<Pos>) -> i32 {
        let mut best = 0;
        if left == 0 {
            return 0;
        }
        for p in self.away(hero, m) {
            if been.contains(&p) {
                continue;
            }
            been.push(p);
            best = best.max(1 + self.room(p, self.follow(m, p), left - 1, been));
            been.pop();
            if best == left {
                break;
            }
        }
        best
    }
    /// Out of reach with the most room behind. Out of a dragon's line of fire when that is free.
    fn best_away(&self, hero: Pos, m: Pos) -> Option<Pos> {
        self.away(hero, m).into_iter().max_by_key(|&p| {
            let next = self.follow(m, p);
            let (dy, dx) = ((p.0 - m.0).abs(), (p.1 - m.1).abs());
            let aside = self.dragon && dy != 0 && dx != 0 && dy != dx;
            (
                self.room(p, next, 5, &mut vec![hero, p]) + i32::from(aside),
                self.stood[idx(p)] != 0,
                std::cmp::Reverse(p),
            )
        })
    }
    /// No way back from here: use a turn it sits out to reach a square that has one.
    fn turn_round(&self, hero: Pos, m: Pos) -> Option<Pos> {
        self.steps(hero, m)
            .into_iter()
            .filter_map(|p| {
                self.away(p, m)
                    .into_iter()
                    .map(|q| self.room(q, self.follow(m, q), 4, &mut vec![p, q]))
                    .max()
                    .map(|n| (n, std::cmp::Reverse(p)))
            })
            .max()
            .map(|(_, p)| p.0)
    }
}

impl Strategy {
    /// Compare the screen with the one the last command was given on.
    pub(in crate::ai::strategy) fn watch_rhythm(&mut self, w: &World) {
        if let Some(mut d) = self.kit.dance.partner.take() {
            let past = w.turn - d.seen.turn;
            let empty = w
                .events
                .iter()
                .any(|e| matches!(e.as_str(), "zap.nothing" | "zap.bad"));
            if let Some(m) = d.seen.find(w).filter(|_| past <= 3 && !empty) {
                if past > 0 {
                    d.idle = d.seen.acted(w, m);
                    d.row = if w.me.hp < d.seen.hp { d.row + 1 } else { 0 };
                }
                if d.row < 2 {
                    self.kit.dance.partner = Some(d);
                } else {
                    // Not slowed after all, or another of its kind.
                    self.slow_at.remove(&m.ident);
                    if d.guessed
                        && let Some(look) = self.kit.dance.look.take()
                    {
                        self.kit.dance.refuted.insert(look);
                    }
                }
            }
        }
        let Some(mut p) = self.kit.dance.probe.take() else {
            return;
        };
        let past = w.turn - p.seen.turn;
        if past == 0 {
            self.kit.dance.probe = Some(p);
            return;
        }
        let Some(m) = p.seen.find(w).filter(|_| past == 1) else {
            return;
        };
        let acted = p.seen.acted(w, m);
        if !p.answered {
            let empty = w
                .events
                .iter()
                .any(|e| matches!(e.as_str(), "zap.nothing" | "zap.bad"));
            if acted && !empty {
                p.answered = true;
                self.kit.dance.probe = Some(p);
            }
        } else if acted {
            self.kit.dance.refuted.insert(p.look);
        } else if nav::can_step(w.map.nav(), m.pos, w.me.pos)
            && self.items.scare_cell != Some(idx(w.me.pos))
        {
            self.slow_at.insert(m.ident, p.zapped);
            self.kit.dance.look = Some(p.look);
            self.kit.dance.partner = Some(Partner {
                seen: Seen::new(w, m, false),
                idle: false,
                row: 0,
                steps: 0,
                guessed: true,
            });
        }
    }

    /// Call the wand by what it was seen to do, in this decision's copy of the pack.
    pub(in crate::ai::strategy) fn recall_slow(&self, local: &mut std::borrow::Cow<'_, World>) {
        let Some(look) = &self.kit.dance.look else {
            return;
        };
        if !local.walks_to_heal
            || local
                .pack
                .iter()
                .any(|i| i.cls == '/' && i.which == Some(k::WS_SLOW_M))
        {
            return;
        }
        let same: Vec<usize> = local
            .pack
            .iter()
            .enumerate()
            .filter(|(_, i)| i.cls == '/' && i.which.is_none() && items::look(i) == look)
            .map(|(n, _)| n)
            .collect();
        for n in same {
            local.to_mut().pack[n].which = Some(k::WS_SLOW_M);
        }
    }

    /// Whichever rule zapped a slow wand, the rhythm starts with that turn.
    fn note_slowed(&mut self, w: &World, d: &Decision) {
        let Intent::Zap { dir, letter, .. } = d.intent else {
            return;
        };
        let Some(i) = w.pack.iter().find(|i| i.letter == letter && i.cls == '/') else {
            return;
        };
        let guessed = i.which.is_none() && self.kit.dance.look.as_deref() == Some(items::look(i));
        if !guessed && i.which != Some(k::WS_SLOW_M) {
            return;
        }
        let Some(m) = w
            .monsters
            .iter()
            .find(|m| m.visible && nav::dir_key(w.me.pos, m.pos) == Some(dir))
        else {
            return;
        };
        self.slow_at.insert(m.ident, w.turn);
        self.kit.dance.partner = Some(Partner {
            seen: Seen::new(w, m, false),
            idle: true,
            row: 0,
            steps: 0,
            guessed,
        });
    }

    /// Remember an unnamed wand zapped at the one creature beside him, until it has answered
    /// twice or let a turn pass.
    pub(in crate::ai::strategy) fn note_probe(&mut self, w: &World, d: &Decision) {
        self.note_slowed(w, d);
        let old = self.kit.dance.probe.take();
        if [w.me.blind, w.me.halluc, w.me.held, w.me.hasted].contains(&Some(true)) {
            return;
        }
        let mut near = w.monsters.iter().filter(|m| {
            m.visible && m.awake != Some(false) && nav::chebyshev(m.pos, w.me.pos) <= 2
        });
        let (Some(m), None) = (near.next(), near.next()) else {
            return;
        };
        if let Intent::Zap { dir, letter, .. } = d.intent {
            let fresh = w
                .pack
                .iter()
                .find(|i| {
                    i.letter == letter && i.cls == '/' && i.which.is_none() && i.arm != Some(0)
                })
                .map(items::look)
                .filter(|s| !s.is_empty() && !self.kit.dance.refuted.contains(*s));
            if let Some(look) = fresh
                && nav::dir_key(w.me.pos, m.pos) == Some(dir)
                && nav::can_step(w.map.nav(), m.pos, w.me.pos)
                && !m.disguised
                && m.held != Some(true)
                && m.slowed != Some(true)
                && !"BFILNOPX".contains(glyph(m))
                && self.kit.dance.partner.is_none()
                && self.kit.dance.look.is_none()
            {
                self.kit.dance.probe = Some(Probe {
                    seen: Seen::new(w, m, false),
                    zapped: w.turn,
                    look: look.to_owned(),
                    letter,
                    answered: false,
                });
                return;
            }
        }
        if let Some(mut p) = old.filter(|p| p.seen.ident == m.ident) {
            p.seen = Seen::new(w, m, matches!(d.intent, Intent::Attack { .. }));
            self.kit.dance.probe = Some(p);
        }
    }

    /// The same silent wand again tells nothing new. A blow does: an answer to it or none.
    pub(in crate::ai::strategy) fn blow_not_rezap(
        &mut self,
        w: &World,
        d: &Decision,
    ) -> Option<Decision> {
        let Intent::Zap { dir, letter, .. } = d.intent else {
            return None;
        };
        let p = self.kit.dance.probe.as_ref()?;
        if !w.walks_to_heal
            || !p.answered
            || p.letter != letter
            || p.zapped + 1 != w.turn
            || Self::bow_in_hand(w)
        {
            return None;
        }
        let m = p.seen.find(w)?;
        if nav::dir_key(w.me.pos, m.pos) != Some(dir)
            || !nav::can_step(w.map.nav(), w.me.pos, m.pos)
        {
            return None;
        }
        let (ident, kind) = (m.ident, m.kind);
        Some(decision(
            Intent::Attack {
                dir,
                target: Some(ident),
            },
            "hitrun.maybe_hit",
            args!("m"=>kind),
            Goal::numbered("mon", ident),
            false,
            "fight",
            None,
        ))
    }

    /// Slow a dangerous creature that stands beside him unless the fight is as good as won, then
    /// strike in the turns it sits out and step back in the others, until it is dead or somebody
    /// else comes. Heroes in heavy armour do worse when they slow every one they meet: the
    /// charges are gone before the worst of the way.
    pub(in crate::ai::strategy) fn slow_dance(&mut self, w: &World) -> Option<Decision> {
        let me = &w.me;
        let partner = self.kit.dance.partner.take();
        if !w.walks_to_heal
            || me.hp <= 0
            || [me.blind, me.held].contains(&Some(true))
            || me.hunger == "Faint"
            || me.frozen.unwrap_or(0) > 0
            || me.stuck_trap.unwrap_or(0) > 0
            || w.stairs == Some(me.pos) && me.levit != Some(true)
            || self.items.scare_cell == Some(idx(me.pos))
            || w.extra
                .get("unseen_attack")
                .and_then(|a| a.get("turn"))
                .and_then(Value::as_int)
                == Some(i64::from(w.turn))
        {
            return None;
        }
        let mut near: Vec<&Mon> = w
            .monsters
            .iter()
            .filter(|m| {
                m.visible
                    && !m.disguised
                    && m.held != Some(true)
                    && (m.awake != Some(false)
                        || partner.as_ref().is_some_and(|d| d.seen.ident == m.ident))
            })
            .collect();
        near.sort_by_key(|m| (nav::chebyshev(m.pos, me.pos), m.ident));
        let m = *near.first()?;
        if nav::chebyshev(m.pos, me.pos) > 3
            || near
                .iter()
                .filter(|x| nav::chebyshev(x.pos, me.pos) <= 2)
                .count()
                > 1
        {
            return None;
        }
        let floor = Floor::new(w, m, &self.no_touch);
        let beside = floor.strikes(m.pos, me.pos);
        let resumed = || {
            // Interrupted and taken up again. The next turn may be one of its own.
            let fresh = self.slow_at.get(&m.ident).is_none_or(|t| w.turn - t >= 80);
            (beside && !fresh && m.slowed == Some(true) && me.hasted != Some(true)).then(|| {
                Partner {
                    seen: Seen::new(w, m, false),
                    idle: false,
                    row: 0,
                    steps: 1,
                    guessed: false,
                }
            })
        };
        let d = partner
            .filter(|d| {
                d.steps < self.params.slow_steps
                    && d.seen.find(w).is_some_and(|x| x.ident == m.ident)
            })
            .or_else(resumed);
        let Some(mut d) = d else {
            return self.slow_first(w, m, beside);
        };
        let attack = nav::dir_key(me.pos, m.pos).map(|dir| Intent::Attack {
            dir,
            target: Some(m.ident),
        });
        let step = |p: Pos| nav::dir_key(me.pos, p).map(Intent::Step);
        // On the way home a slowed creature is simply left behind.
        let leave = if w.amulet
            && me.confused != Some(true)
            && let Some(s) = w.stairs
        {
            nav::path(
                floor.nav(),
                idx(me.pos),
                &[idx(s)],
                &[idx(m.pos)],
                &[],
                Traps::Never,
            )
            .filter(|p| !p.is_empty() && p.len() <= 40)
            .map(|p| pos(p[0]))
            .filter(|&p| floor.ok[idx(p)] != 0 && (d.idle || !floor.strikes(m.pos, p)))
        } else {
            None
        };
        let (intent, id) = if let Some(p) = leave {
            (step(p)?, "hitrun.leave")
        } else if !beside {
            (Intent::Search(1), "hitrun.wait")
        } else if me.confused == Some(true) {
            (attack?, "hitrun.hit")
        } else if d.idle {
            if !floor.away(me.pos, m.pos).is_empty() {
                (attack?, "hitrun.hit")
            } else if let Some(p) = floor.turn_round(me.pos, m.pos) {
                (step(p)?, "hitrun.wheel")
            } else {
                (attack?, "hitrun.hit")
            }
        } else if let Some(p) = floor.best_away(me.pos, m.pos) {
            (
                step(p)?,
                if d.guessed && d.steps == 0 {
                    "hitrun.saw_slow"
                } else {
                    "hitrun.back"
                },
            )
        } else {
            (attack?, "hitrun.stand")
        };
        let swung = matches!(intent, Intent::Attack { .. });
        // Swinging a bow is no blow. Taking up the blade costs the turn.
        let blade = (swung && Self::bow_in_hand(w))
            .then(|| self.melee_weapon(w))
            .flatten()
            .map(|i| i.letter);
        d.seen = Seen::new(w, m, swung && blade.is_none());
        d.steps += 1;
        self.kit.dance.partner = Some(d);
        let moved = matches!(intent, Intent::Step(_));
        Some(decision(
            blade.map_or(intent, Intent::Wield),
            id,
            args!("m"=>m.kind,"hp"=>me.hp),
            Goal::numbered("dance", m.ident),
            moved,
            "fight",
            Some(args!("guard_keep"=>true)),
        ))
    }

    fn slow_first(&mut self, w: &World, m: &Mon, beside: bool) -> Option<Decision> {
        let me = &w.me;
        if !beside
            || !big(m)
            || m.targets_me == Some(false)
            || [me.halluc, me.hasted].contains(&Some(true))
        {
            return None;
        }
        let fresh = self.slow_at.get(&m.ident).is_none_or(|t| w.turn - t >= 80);
        let i = w
            .pack
            .iter()
            .filter(|i| i.cls == '/' && i.which == Some(k::WS_SLOW_M) && i.arm != Some(0))
            .min_by_key(|i| (i.arm.is_none(), i.letter))?;
        let dir = nav::dir_key(me.pos, m.pos)?;
        if !fresh || self.duel(w, &[m], true).p_win >= self.params.slow_odds {
            return None;
        }
        self.slow_at.insert(m.ident, w.turn);
        self.kit.dance.partner = Some(Partner {
            seen: Seen::new(w, m, false),
            idle: true,
            row: 0,
            steps: 0,
            guessed: false,
        });
        let info = use_info("zap", k::STICKS[k::WS_SLOW_M as usize]);
        Some(decision(
            Intent::Zap {
                dir,
                letter: i.letter,
                target: Some(m.ident),
            },
            "zap.slow_dance",
            args!("m"=>m.kind),
            Goal::numbered("mon", m.ident),
            false,
            "fight",
            Some(info),
        ))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::ai::model::Est;
    use crate::messages::Record;
    use std::borrow::Cow;
    use std::rc::Rc;

    /// A lit room of 5 by 12 squares with a jabberwock beside the hero and a wand in the pack.
    fn room(named: bool) -> World {
        let mut w = World {
            depth: 23,
            max_depth: 23,
            walks_to_heal: true,
            handy: true,
            turn: 80,
            ..Default::default()
        };
        w.extra = Value::object();
        w.me.pos = (10, 32);
        w.me.hp = 50;
        w.me.max_hp = 65;
        w.me.lvl = 11;
        w.monsters.push(Mon {
            ident: 3,
            pos: (10, 31),
            kind: Some('J'),
            letter: 'J',
            awake: Some(true),
            visible: true,
            targets_me: Some(true),
            lvl: 15,
            ac: 6,
            dmg: "2x12/2x4".into(),
            hp: Est {
                lo: 67.,
                hi: 67.,
                mean: 67.,
            },
            ..Default::default()
        });
        w.pack.push(PackItem {
            letter: 'f',
            cls: '/',
            count: 1,
            which: named.then_some(k::WS_SLOW_M),
            name_rec: Some(Record::new("stick").arg("look", "oak")),
            ..Default::default()
        });
        let m = Rc::make_mut(&mut w.map);
        for y in 7..=13 {
            for x in 26..=39 {
                let free = (8..=12).contains(&y) && (27..=38).contains(&x);
                let i = idx((y, x));
                m.known[i] = 1;
                m.ground[i] = if free { '.' } else { '|' };
                m.pch[i] = m.ground[i];
                m.walk[i] = u8::from(free);
                m.stepok[i] = u8::from(free);
            }
        }
        w
    }
    /// The game's answer: the creature acts when `turn` says so.
    fn answer(w: &mut World, intent: &Intent, acts: bool) {
        w.turn += 1;
        w.events.clear();
        match *intent {
            Intent::Step(key) => w.me.pos = nav::step(w.me.pos, key).unwrap(),
            Intent::Attack { .. } => w.events.push("miss".into()),
            _ => {}
        }
        if acts {
            let (m, me) = (w.monsters[0].pos, w.me.pos);
            if nav::can_step(w.map.nav(), m, me) {
                w.events.push("hit".into());
                w.me.hp -= 9;
            } else {
                let to = nav::moves(w.map.nav(), idx(m), None)
                    .into_iter()
                    .map(pos)
                    .min_by_key(|&p| (squared(p, me), p))
                    .unwrap();
                w.monsters[0].pos = to;
            }
        }
    }

    #[test]
    fn a_slowed_creature_never_gets_a_blow_in() {
        let mut w = room(true);
        let mut s = Strategy::new();
        let zap = s.slow_dance(&w).unwrap().intent;
        assert!(matches!(
            zap,
            Intent::Zap {
                dir: 'h',
                letter: 'f',
                target: Some(3)
            }
        ));
        answer(&mut w, &zap, true);
        let (after, mut swings) = (w.me.hp, 0);
        for n in 0..40 {
            s.watch_rhythm(&w);
            let d = s.slow_dance(&w).expect("goes on");
            swings += i32::from(matches!(d.intent, Intent::Attack { .. }));
            answer(&mut w, &d.intent, n % 2 == 1);
            assert_eq!(w.me.hp, after, "turn {n}");
        }
        assert!(swings >= 15, "{swings}");
    }

    #[test]
    fn two_blows_in_a_row_or_a_second_creature_end_it() {
        let mut w = room(true);
        let mut s = Strategy::new();
        let zap = s.slow_dance(&w).unwrap().intent;
        answer(&mut w, &zap, true);
        s.watch_rhythm(&w);
        let mut other = w.clone();
        other.monsters.push(Mon {
            ident: 9,
            pos: (11, 33),
            ..w.monsters[0].clone()
        });
        assert!(s.clone().slow_dance(&other).is_none());
        let d = s.slow_dance(&w).unwrap();
        answer(&mut w, &d.intent, true);
        s.watch_rhythm(&w);
        // It was never slowed. The next charge may be meant for another of its kind.
        assert!(matches!(
            s.slow_dance(&w).unwrap().intent,
            Intent::Zap { .. }
        ));
    }

    #[test]
    fn stairs_level_sixteen_and_an_empty_wand_are_left_alone() {
        for case in 0..7 {
            let mut w = room(true);
            match case {
                0 => w.stairs = Some(w.me.pos),
                1 => w.walks_to_heal = false,
                2 => w.pack[0].arm = Some(0),
                3 => w.monsters[0].kind = Some('V'),
                4 => w.monsters[0].pos = (10, 30),
                5 => w.me.blind = Some(true),
                _ => w.monsters[0].awake = Some(false),
            }
            assert!(Strategy::new().slow_dance(&w).is_none(), "{case}");
        }
    }

    #[test]
    fn a_fight_he_wins_anyway_costs_no_charge() {
        let mut w = room(true);
        (w.me.hp, w.me.max_hp, w.me.ac, w.me.strength) = (300, 300, -10, 18);
        (w.me.w_dmg, w.me.w_hplus) = ("10x10".into(), 10);
        w.me.food = Est {
            lo: 900.,
            hi: 900.,
            mean: 900.,
        };
        assert!(Strategy::new().slow_dance(&w).is_none());
        w.me.hp = 10;
        assert!(Strategy::new().slow_dance(&w).is_some());
    }

    #[test]
    fn with_the_amulet_he_walks_to_stairs_he_knows() {
        let mut w = room(true);
        let mut s = Strategy::new();
        w.amulet = true;
        w.stairs = Some((10, 37));
        let zap = s.slow_dance(&w).unwrap().intent;
        answer(&mut w, &zap, true);
        let hp = w.me.hp;
        for n in 0..5 {
            s.watch_rhythm(&w);
            let d = s.slow_dance(&w).unwrap();
            assert_eq!(d.thought.id, "hitrun.leave");
            answer(&mut w, &d.intent, n % 2 == 1);
        }
        assert_eq!((w.me.pos, w.me.hp), ((10, 37), hp));
    }

    fn zap(w: &World) -> Decision {
        let m = &w.monsters[0];
        decision(
            Intent::Zap {
                dir: 'h',
                letter: 'f',
                target: Some(m.ident),
            },
            "gamble.zap",
            Value::object(),
            gtext("rescue", "f"),
            false,
            "rescue",
            None,
        )
    }

    #[test]
    fn a_turn_let_pass_after_the_answer_names_the_wand() {
        for slowed in [true, false] {
            let mut w = room(false);
            let mut s = Strategy::new();
            assert!(s.slow_dance(&w).is_none());
            let first = zap(&w);
            s.note_probe(&w, &first);
            answer(&mut w, &first.intent, true);
            s.watch_rhythm(&w);
            let blow = s.blow_not_rezap(&w, &zap(&w)).unwrap();
            assert!(matches!(blow.intent, Intent::Attack { dir: 'h', .. }));
            s.note_probe(&w, &blow);
            answer(&mut w, &blow.intent, !slowed);
            s.watch_rhythm(&w);
            let mut view = Cow::Borrowed(&w);
            s.recall_slow(&mut view);
            assert_eq!(view.pack[0].which, slowed.then_some(k::WS_SLOW_M));
            assert_eq!(w.pack[0].which, None);
            let d = s.slow_dance(&view);
            assert_eq!(d.is_some(), slowed);
            if let Some(d) = d {
                assert_eq!(d.thought.id, "hitrun.saw_slow");
                assert!(matches!(d.intent, Intent::Step(_)));
            }
        }
    }

    #[test]
    fn silence_without_an_answer_or_in_company_proves_nothing() {
        for case in 0..3 {
            let mut w = room(false);
            let mut s = Strategy::new();
            if case == 1 {
                w.monsters.push(Mon {
                    ident: 9,
                    pos: (11, 33),
                    ..w.monsters[0].clone()
                });
            }
            let first = zap(&w);
            s.note_probe(&w, &first);
            answer(&mut w, &first.intent, case != 0);
            if case == 2 {
                w.events.push("zap.nothing".into());
            }
            s.watch_rhythm(&w);
            let blow = decision(
                Intent::Attack {
                    dir: 'h',
                    target: Some(3),
                },
                "fight",
                Value::object(),
                gtext("mon", "3"),
                false,
                "fight",
                None,
            );
            s.note_probe(&w, &blow);
            answer(&mut w, &blow.intent, false);
            s.watch_rhythm(&w);
            assert!(s.kit.dance.look.is_none(), "{case}");
        }
    }
}
