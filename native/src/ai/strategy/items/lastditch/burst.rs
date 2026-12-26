//! Local duel with a finite supply of direct spells. All probabilities
//! are analytical, with no calls to a game or a random source.
use super::*;
mod hidden;

struct Table {
    cols: usize,
    best: Vec<f64>,
    reply: Vec<f64>,
}
impl Table {
    fn new(hp: usize, foe: usize) -> Self {
        let size = (hp + 1) * (foe + 1);
        Self {
            cols: hp + 1,
            best: vec![0.; size],
            reply: vec![0.; size],
        }
    }
}

// A hit that finishes the foe suppresses its reply. Otherwise use the
// continuation value after the reply (or before it for a free action).
fn hit(dist: &[f64], left: usize, h: usize, cols: usize, next: &[f64]) -> f64 {
    dist.iter()
        .enumerate()
        .map(|(d, p)| {
            if d >= left {
                *p
            } else {
                p * next[(left - d) * cols + h]
            }
        })
        .sum()
}

struct Spell {
    hit: Vec<f64>,
    // Total probability of doing nothing or hurting ourselves by d HP.
    miss: Vec<f64>,
}
impl Spell {
    fn value(&self, t: &Table, x: usize, h: usize, free: bool) -> f64 {
        let after = if free { &t.best } else { &t.reply };
        let i = x * t.cols + h;
        hit(&self.hit, x, h, t.cols, after)
            + self
                .miss
                .iter()
                .take(h)
                .enumerate()
                .map(|(d, p)| p * after[i - d])
                .sum::<f64>()
    }
}

// At each number of charges, compute the chance of surviving by remaining
// enemy HP then hero HP. A mutual miss leads back to exactly this state.
// Divide out that one self-loop. Other melee outcomes lower at least one
// HP, and a spell always moves to the previous charge table.
fn solve(t: &mut Table, option: Option<(&Spell, &Table)>, mine: &[f64], reply: &[f64]) {
    let cols = t.cols;
    let stay = mine[0] * reply[0];
    for x in 1..t.best.len() / cols {
        for h in 1..cols {
            let i = x * cols + h;
            let loss: f64 = reply
                .iter()
                .take(h)
                .enumerate()
                .skip(1)
                .map(|(d, p)| p * t.best[i - d])
                .sum();
            // The current entry is still zero, so the no-damage term
            // needs only the part where the player loses HP.
            let rest = hit(mine, x, h, cols, &t.reply) + mine[0] * loss;
            let melee = if stay < 1. { rest / (1. - stay) } else { 0. };
            let zap = option.map_or(0., |(s, prev)| s.value(prev, x, h, false));
            t.best[i] = melee.max(zap).clamp(0., 1.);
            t.reply[i] = loss + reply[0] * t.best[i];
        }
    }
}

fn compare(
    mine: &[f64],
    reply: &[f64],
    shot: &Spell,
    h: usize,
    points: &[usize],
    stock: usize,
    free: bool,
) -> (f64, f64) {
    let x = *points.iter().max().unwrap();
    let mut prev = Table::new(h, x);
    solve(&mut prev, None, mine, reply);
    let mut now = Table::new(h, x);
    for j in 1..=stock {
        solve(&mut now, Some((shot, &prev)), mine, reply);
        if j < stock {
            prev = now;
            now = Table::new(h, x);
        }
    }
    let mut wait = 0.;
    let mut zap = 0.;
    for &u in points {
        wait += if free {
            now.best[u * now.cols + h]
        } else {
            hit(mine, u, h, now.cols, &now.reply)
        };
        zap += shot.value(&prev, u, h, free);
    }
    (wait / points.len() as f64, zap / points.len() as f64)
}

fn spell(w: &World, m: &Mon, known: bool, back: bool) -> Spell {
    let save = k::save_magic_mon(m.lvl);
    let avail = if known { 1. } else { 0.7 };
    let self_hit = if back {
        1. - k::save_magic(w.me.lvl, w.me.ring_ac)
    } else {
        0.
    };
    let bonus = k::add_dam(w.me.strength);
    let dist = k::dice_dist(6, 6);
    let mut hit = vec![0.; dist.len() + bonus.max(0) as usize];
    let mut miss = vec![0.; dist.len()];
    miss[0] = 1. - avail + avail * save * (1. - self_hit);
    for (d, p) in dist.into_iter().enumerate() {
        hit[(d as i32 + bonus).max(0) as usize] += avail * (1. - save) * p;
        miss[d] += avail * save * self_hit * p;
    }
    Spell { hit, miss }
}

impl Strategy {
    pub(super) fn arch_view(&self, w: &World) -> bool {
        (w.depth >= 13 || w.amulet)
            && ![w.me.blind, w.me.halluc, w.me.confused].contains(&Some(true))
    }

    pub(in crate::ai::strategy::items) fn direct_spell(
        &mut self,
        w: &World,
        order: &[&Mon],
        adjacent: bool,
    ) -> Option<(f64, Tool)> {
        let [m] = order else { return None };
        let me = &w.me;
        if !self.arch_view(w)
            || self.items.stay
            || self.items.allow.is_some()
            || self.items.min_p1 != 0.
            || self.items.wand_scale != 1.
            || self.blacklist.contains(&goal!("rescue", "wand.bolt"))
            || vflag(&w.extra, "unseen_attack")
            || Self::bow_in_hand(w)
            || me.hp < 1
            || me.hp > 180
            || me.lvl < 1
            || w.stairs == Some(me.pos)
            || me.hunger == "Faint"
            || me.frozen.unwrap_or(0) > 0
            || me.held == Some(true)
            || me.hasted == Some(true)
            || me.can_confuse == Some(true)
            || !m.visible
            || m.disguised
            || m.awake != Some(true)
            || m.targets_me == Some(false)
            || [m.hasted, m.held, m.confused, m.slowed].contains(&Some(true))
            || !matches!(
                m.kind,
                Some('U' | 'J' | 'T' | 'G' | 'Y' | 'C' | 'Q' | 'X' | 'W' | 'V' | 'D' | 'M')
            )
            || m.kind == Some('M') && m.gazed != Some(true) && m.cancelled != Some(true)
            || !(1. <= m.hp.lo && m.hp.lo <= m.hp.mean && m.hp.mean <= m.hp.hi && m.hp.hi <= 200.)
            || w.monsters.iter().any(|u| {
                u.ident != m.ident && u.awake != Some(false) && nav::chebyshev(me.pos, u.pos) <= 3
            })
        {
            return None;
        }
        let range = nav::chebyshev(me.pos, m.pos);
        if adjacent {
            if range != 1 || !nav::can_step(w.map.nav(), me.pos, m.pos) {
                return None;
            }
        } else if range != 2 || m.flies() || m.kind == Some('D') {
            return None;
        }
        let pick = w
            .pack
            .iter()
            .filter(|i| {
                i.cls == '/'
                    && i.count > 0
                    && i.arm.is_none_or(|n| n > 0)
                    && matches!(i.which, Some(k::WS_ELECT | k::WS_COLD | k::WS_FIRE))
                    && !(m.kind == Some('D') && i.which == Some(k::WS_FIRE))
            })
            .min_by_key(|i| (i.arm.is_none(), -i.arm.unwrap_or(0), i.letter))?;
        let (dir, _, back) = aim(w, order, "bolt", true).remove(&m.ident)?;
        let fighter = self.fighter(w);
        let foe = self.foe(m);
        let mine = k::my_round(&fighter, &foe).1;
        let reply = k::foe_round(&fighter, &foe);
        // Five HP hypotheses, not a claim that the public bounds encode
        // exact quantiles. Only the first action is executed.
        let (lo, center, hi) = (m.hp.lo, m.hp.mean, m.hp.hi);
        let points = [
            lo * 0.8 + center * 0.2,
            lo * 0.4 + center * 0.6,
            center,
            hi * 0.4 + center * 0.6,
            hi * 0.8 + center * 0.2,
        ]
        .map(|p| p.round_ties_even() as usize);
        let stock = pick.arm.unwrap_or(1).min(2) as usize;
        let effect = spell(w, m, pick.arm.is_some(), back);
        let (base, p) = compare(
            &mine,
            &reply,
            &effect,
            me.hp as usize,
            &points,
            stock,
            !adjacent,
        );
        let margin = 0.002 + 0.04 * base;
        if p <= base + margin {
            return None;
        }
        let mut t = Tool::new("wand.bolt", 2, p.min(1.), pick, "zap.bolt");
        t.dir = Some(dir);
        t.target = Some(m.ident);
        t.back = back;
        Some((base, t))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::rc::Rc;

    #[test]
    fn an_occupied_door_does_not_stop_the_outgoing_bolt() {
        let mut w = World {
            depth: 17,
            ..Default::default()
        };
        w.me.pos = (9, 21);
        w.monsters.push(Mon {
            pos: (9, 22),
            visible: true,
            ident: 3,
            kind: Some('U'),
            letter: 'U',
            ..Default::default()
        });
        let map = Rc::make_mut(&mut w.map);
        map.pch[idx((9, 22))] = '+';
        map.pch[idx((9, 23))] = '.';
        map.pch[idx((9, 24))] = '|';
        assert!(bolt(&w, 'l', false).0.is_none());
        let (target, back) = bolt(&w, 'l', true);
        assert_eq!(target.unwrap().ident, 3);
        assert!(back);
        Rc::make_mut(&mut w.map).pch[idx((9, 24))] = '.';
        assert!(!bolt(&w, 'l', true).1);
        w.monsters[0].visible = false;
        assert!(bolt(&w, 'l', true).0.is_none());
        w.monsters[0].visible = true;
        w.monsters[0].disguised = true;
        assert!(bolt(&w, 'l', true).0.is_none());
    }

    #[test]
    fn mutual_misses_and_a_second_charge_enter_the_comparison() {
        let mut t = Table::new(1, 1);
        let fair = &[0.5, 0.5];
        solve(&mut t, None, fair, fair);
        assert!((t.best[3] - 2. / 3.).abs() < 1e-12);
        let spell = Spell {
            hit: vec![0., 0., 1.],
            miss: vec![0.],
        };
        let weak = &[1.0];
        let always = &[0., 1.];
        assert_eq!(compare(weak, always, &spell, 2, &[4], 1, false), (0., 0.));
        assert_eq!(compare(weak, always, &spell, 2, &[4], 2, false), (0., 1.));
        assert_eq!(compare(weak, always, &spell, 1, &[4], 2, true), (0., 1.));
        // If both plans already win, no reason to spend the charge.
        assert_eq!(compare(always, always, &spell, 1, &[1], 2, false), (1., 1.));
    }

    #[test]
    fn a_saved_spell_can_hurt_the_player_before_the_reply() {
        let a = Spell {
            hit: vec![0., 0.5],
            miss: vec![0.5],
        };
        let b = Spell {
            hit: vec![0., 0.5],
            miss: vec![0., 0.5],
        };
        let check = |s: &Spell| compare(&[0., 1.], &[0., 1.], s, 2, &[2], 1, true).1;
        assert_eq!(check(&a), 1.);
        assert_eq!(check(&b), 0.5);
    }

    #[test]
    fn a_charged_spell_can_rescue_a_lost_stand_but_only_in_clear_sight() {
        let mut w = World {
            depth: 21,
            ..Default::default()
        };
        w.me.pos = (9, 21);
        w.me.hp = 1;
        w.me.lvl = 7;
        w.me.ac = 8;
        w.me.strength = 16;
        w.me.w_dmg = "2x4".into();
        w.monsters.push(Mon {
            pos: (9, 22),
            visible: true,
            ident: 7,
            kind: Some('G'),
            letter: 'G',
            lvl: 13,
            ac: -2,
            dmg: "4x8".into(),
            awake: Some(true),
            targets_me: Some(true),
            hp: crate::ai::model::Est {
                lo: 20.,
                mean: 20.,
                hi: 20.,
            },
            ..Default::default()
        });
        w.pack.push(PackItem {
            letter: 'b',
            cls: '/',
            which: Some(k::WS_FIRE),
            count: 1,
            arm: Some(2),
            ..Default::default()
        });
        let map = Rc::make_mut(&mut w.map);
        for x in 21..=24 {
            let i = idx((9, x));
            map.pch[i] = if x == 22 { '+' } else { '.' };
            map.stepok[i] = 1;
            map.walk[i] = 1;
        }
        let go = |w: &World| Strategy::new().direct_spell(w, &[&w.monsters[0]], true);
        let (base, shot) = go(&w).unwrap();
        assert!(shot.p1 > base && shot.dir == Some('l') && shot.target == Some(7));
        w.depth = 7;
        assert!(go(&w).is_none());
        w.depth = 21;
        w.me.confused = Some(true);
        assert!(go(&w).is_none());
        w.me.confused = Some(false);
        w.monsters[0].kind = Some('D');
        assert!(go(&w).is_none());
        w.monsters[0].kind = Some('G');
        w.pack[0].arm = Some(0);
        assert!(go(&w).is_none());
    }

    #[test]
    fn the_outcomes_of_a_spell_add_up_to_one() {
        let mut w = World::default();
        let m = Mon {
            lvl: 8,
            ..Default::default()
        };
        w.me.lvl = 6;
        for s in [3, 16, 21] {
            w.me.strength = s;
            for known in [true, false] {
                for back in [true, false] {
                    let p = spell(&w, &m, known, back);
                    assert!((p.hit.iter().chain(&p.miss).sum::<f64>() - 1.).abs() < 1e-12);
                    assert_eq!(p.miss[6] > 0., back);
                }
            }
        }
    }
}
