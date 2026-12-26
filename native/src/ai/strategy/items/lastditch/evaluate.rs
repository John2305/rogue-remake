//! The chance of winning after each wand, in each direction it could be fired.
use super::*;

use k::Foe;
fn duel(f: &Fighter, a: &[Foe], pre: &[&Foe]) -> f64 {
    k::duel(
        f,
        a,
        DuelOptions {
            pre,
            ..Default::default()
        },
    )
    .p_win
}
fn mixed(f: &Fighter, dist: &[f64], arr: &[Foe], pre: &[&Foe]) -> f64 {
    let total = crate::ai::knowledge::py_sum(dist.iter().skip(1).copied());
    if total <= 0. {
        return 0.;
    }
    let step = total / 4.;
    let (mut out, mut mass, mut weight) = (0., 0., 0.);
    let sample = |w: f64, m: f64| {
        m * duel(
            &Fighter {
                hp: ((w / m).round_ties_even() as i32).max(1),
                ..f.clone()
            },
            arr,
            pre,
        )
    };
    for (h, &x) in dist.iter().enumerate().skip(1) {
        if x <= 0. {
            continue;
        }
        mass += x;
        weight += x * h as f64;
        if mass >= step - 1e-12 {
            out += sample(weight, mass);
            mass = 0.;
            weight = 0.;
        }
    }
    if mass > 0. {
        out += sample(weight, mass);
    }
    out.min(1.)
}
fn shifted(d: &[f64], bonus: i32) -> Vec<f64> {
    let mut out = vec![0.; d.len() + bonus.max(0) as usize];
    for (v, x) in d.iter().enumerate() {
        if *x != 0. {
            out[(v as i32 + bonus).max(0) as usize] += x;
        }
    }
    out
}
impl Strategy {
    fn escape_without(&mut self, w: &World, gone: i32, mons: &[&Mon]) -> bool {
        if w.stairs.is_none() {
            return false;
        }
        if w.stairs == Some(w.me.pos) && w.me.levit != Some(true) {
            return true;
        }
        let chasers: Vec<_> = mons
            .iter()
            .copied()
            .filter(|m| m.awake != Some(false))
            .collect();
        if chasers.iter().any(|m| m.flies() || m.hasted == Some(true)) {
            return false;
        }
        let mut w2 = w.clone();
        w2.monsters.retain(|m| m.ident != gone);
        let tgt = chasers
            .first()
            .copied()
            .or_else(|| mons.first().copied())
            .or_else(|| w.monsters.first());
        let Some(tgt) = tgt else { return false };
        self.flee_route(&w2, tgt)
            .0
            .is_some_and(|p| !p.is_empty() && self.strict_ok(&w2, &chasers, &p))
    }
    pub fn items_wand_tools(&mut self, w: &World, order: &[&Mon]) -> Vec<Tool> {
        let me = &w.me;
        let f = self.fighter(w);
        let foes = order.iter().map(|m| self.foe(m)).collect::<Vec<_>>();
        let arch = self.arch_view(w);
        let adj: Vec<_> = order
            .iter()
            .enumerate()
            .filter(|(_, m)| nav::can_step(w.map.nav(), me.pos, m.pos))
            .map(|(i, _)| i)
            .collect();
        let pre: Vec<_> = adj.iter().map(|i| &foes[*i]).collect();
        let mut out = vec![];
        for it in &w.pack {
            if it.cls != '/' || it.count <= 0 || it.arm.is_some_and(|c| c <= 0) {
                continue;
            }
            let Some(k) = it.which else { continue };
            let Some(name) = wand_name(k) else { continue };
            let mut best: Option<(f64, char, Option<i32>, bool)> = None;
            if k == k::WS_DRAIN {
                if me.hp < 2 {
                    continue;
                }
                let group = drain_group(w);
                if group.is_empty() {
                    continue;
                }
                let n = me.hp / 2;
                let loss = n / group.len() as i32;
                let mut left = vec![];
                let mut ready = vec![];
                for m in order.iter().copied().chain(
                    group
                        .iter()
                        .copied()
                        .filter(|m| !order.iter().any(|o| o.ident == m.ident)),
                ) {
                    let mut fo = self.foe(m);
                    if group.iter().any(|x| x.ident == m.ident) {
                        fo.hp -= loss;
                        if fo.hp <= 0 {
                            continue;
                        }
                    }
                    if nav::can_step(w.map.nav(), me.pos, m.pos) {
                        ready.push(left.len());
                    }
                    left.push(fo);
                }
                let pre = ready.iter().map(|i| &left[*i]).collect::<Vec<_>>();
                let p = if n > 0 {
                    duel(&Fighter { hp: n, ..f.clone() }, &left, &pre)
                } else {
                    0.
                };
                best = Some((p, 'h', None, false));
            } else {
                let missile = k == k::WS_MISSILE;
                let bolt = matches!(k, k::WS_ELECT | k::WS_FIRE | k::WS_COLD);
                if missile && me.weapon.is_none() {
                    continue;
                }
                for (id, (dir, m, back)) in aim(
                    w,
                    order,
                    if bolt {
                        "bolt"
                    } else if missile {
                        "missile"
                    } else {
                        "ray"
                    },
                    arch,
                ) {
                    if (k == k::WS_POLYMORPH && it.known == Some(true))
                        && !m.visible
                        && m.invisible != Some(true)
                        && glyph(m) != 'P'
                        && w.me.blind != Some(true)
                        && w.me.halluc != Some(true)
                    {
                        continue;
                    }
                    let i = order.iter().position(|x| x.ident == id).unwrap();
                    let rest = foes
                        .iter()
                        .enumerate()
                        .filter(|(j, _)| *j != i)
                        .map(|(_, f)| f.clone())
                        .collect::<Vec<_>>();
                    let arr = std::iter::once(foes[i].clone())
                        .chain(rest.iter().cloned())
                        .collect::<Vec<_>>();
                    let pre_rest = adj
                        .iter()
                        .copied()
                        .filter(|j| *j != i)
                        .map(|j| &foes[j])
                        .collect::<Vec<_>>();
                    let p = if bolt || missile {
                        if k == k::WS_FIRE && glyph(m) == 'D' {
                            continue;
                        }
                        let sv = k::save_magic_mon(m.lvl);
                        let dd = if bolt {
                            k::dice_dist(6, 6)
                        } else {
                            k::dice_dist(1, 4)
                        };
                        let bonus = k::add_dam(me.strength)
                            + if missile {
                                1 + me.weapon.as_ref().and_then(|x| x.dplus).unwrap_or(0)
                            } else {
                                0
                            };
                        // after_damage identifies the monster killed by the shot by reference.
                        let shot_pre: Vec<_> = adj
                            .iter()
                            .map(|&j| {
                                let pos = if j == i {
                                    0
                                } else if j < i {
                                    j + 1
                                } else {
                                    j
                                };
                                &arr[pos]
                            })
                            .collect();
                        let hit = k::duel_after_dist(&f, &arr, &shifted(&dd, bonus), &shot_pre);
                        let mut miss = duel(&f, &arr, &pre);
                        if back {
                            let q = 1. - k::save_magic(me.lvl, me.ring_ac);
                            let hurt = {
                                let mut hd = vec![0.; (me.hp + 1) as usize];
                                for (v, &x) in dd.iter().enumerate() {
                                    if x != 0. && me.hp > v as i32 {
                                        hd[me.hp as usize - v] += x;
                                    }
                                }
                                mixed(&f, &hd, &arr, &pre)
                            };
                            miss = (1. - q) * miss + q * hurt;
                        }
                        (1. - sv) * hit + sv * miss
                    } else if k == k::WS_TELAWAY {
                        if rest.is_empty() {
                            self.params.p_wand_away
                        } else {
                            let mut pr = if rest.is_empty() {
                                1.
                            } else {
                                duel(&f, &rest, &pre_rest)
                            };
                            let rem: Vec<_> =
                                order.iter().copied().filter(|m| m.ident != id).collect();
                            if self.escape_without(w, id, &rem) {
                                pr = pr.max(0.95);
                            }
                            if it.arm.unwrap_or(0) >= 2 {
                                let first = order.iter().position(|m| m.ident != id).unwrap();
                                let pre2 = adj
                                    .iter()
                                    .filter(|&&j| j != i && j != first)
                                    .map(|j| &foes[*j])
                                    .collect::<Vec<_>>();
                                let p2 = if rest.len() == 1 {
                                    1.
                                } else {
                                    duel(&f, &rest[1..], &pre2)
                                };
                                pr = pr.max(self.params.p_wand_away * p2);
                            }
                            self.params.p_wand_away * pr
                        }
                    } else if k == k::WS_SLOW_M {
                        if m.slowed == Some(true) || m.hasted == Some(true) && !(w.depth >= 30) {
                            continue;
                        }
                        let p = k::duel(
                            &f,
                            &arr,
                            DuelOptions {
                                pre: &pre,
                                slow0: true,
                                ..Default::default()
                            },
                        )
                        .p_win;
                        p
                    } else if k == k::WS_POLYMORPH {
                        let pr = if rest.is_empty() {
                            1.
                        } else {
                            duel(&f, &rest, &pre_rest)
                        };
                        let near = nav::chebyshev(m.pos, me.pos) <= 1;
                        let mut p = 0.;
                        for c in 'A'..='Z' {
                            let safe =
                                k::monster(c).is_some_and(|x| x.flags & k::ISMEAN == 0) && c != 'O';
                            let safe_win = self.params.p_poly_safe * pr;
                            if safe || !near {
                                p += safe_win / 26.;
                                continue;
                            }
                            let pw = if c == 'O' { 1. } else { 2. / 3. };
                            let a = std::iter::once(k::typical_foe(c, w.depth.max(1)))
                                .chain(rest.iter().cloned())
                                .collect::<Vec<_>>();
                            p += (pw * duel(&f, &a, &pre_rest) + (1. - pw) * safe_win) / 26.;
                        }
                        p
                    } else {
                        let plain = (k::dice_max(&foes[i].dmg) > 0).then(|| Foe {
                            kind: '_',
                            ..foes[i].clone()
                        });
                        let a = plain
                            .iter()
                            .cloned()
                            .chain(rest.iter().cloned())
                            .collect::<Vec<_>>();
                        let mut pre2 = pre_rest;
                        if let Some(p) = plain.as_ref() {
                            if pre.iter().any(|fo| **fo == foes[i]) {
                                pre2.insert(0, p);
                            }
                        }
                        if a.is_empty() {
                            1.
                        } else {
                            duel(&f, &a, &pre2)
                        }
                    };
                    if best.is_none_or(|(old, _, _, _)| p > old) {
                        best = Some((p, dir, Some(id), back));
                    }
                }
            }
            if let Some((p, dir, id, back)) = best {
                let mut t = Tool::new(name, wand_tier(k), p.min(1.), it, wand_tid(name));
                t.dir = Some(dir);
                t.target = id;
                t.back = back;
                out.push(t);
            }
        }
        out
    }
    pub fn items_block_zap(&mut self, w: &World, m: &Mon) -> Option<Decision> {
        let wands = w.pack.iter().filter(|i| {
            i.cls == '/'
                && matches!(i.which, Some(k::WS_TELAWAY | k::WS_POLYMORPH))
                && i.arm.is_none_or(|n| n > 0)
        });
        let it = wands.min_by_key(|i| (i.which != Some(k::WS_TELAWAY), i.letter))?;
        if nav::chebyshev(m.pos, w.me.pos) >= 2 {
            for (_, dir) in nav::DIR_KEYS {
                if ray_target(w, dir, None).is_some_and(|t| t.ident == m.ident) {
                    let info = use_info("zap", k::kind_name('/', it.which));
                    return Some(dec(
                        Intent::Zap {
                            dir,
                            letter: it.letter,
                            target: Some(m.ident),
                        },
                        th!("block.zap","m"=>m.kind),
                        goal!("blocker", m.ident),
                        true,
                        "blocker",
                        Some(info),
                    ));
                }
            }
        }
        let mut moves = nav::moves(w.map.nav(), idx(w.me.pos), None);
        moves.sort_unstable();
        for j in moves {
            let p = nav::pos(j);
            if w.map.trap.contains_key(&j)
                || w.monsters.iter().any(|m| nav::chebyshev(p, m.pos) <= 1)
                || nav::chebyshev(p, m.pos) < 2
            {
                continue;
            }
            if nav::DIR_KEYS
                .iter()
                .any(|(_, d)| ray_target(w, *d, Some(p)).is_some_and(|t| t.ident == m.ident))
            {
                return Some(dec(
                    Intent::Step(nav::dir_key(w.me.pos, p)?),
                    th!("block.aim","m"=>m.kind),
                    goal!("blocker", m.ident),
                    true,
                    "blocker",
                    None,
                ));
            }
        }
        None
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::rc::Rc;

    #[test]
    fn a_blocker_is_sent_away_before_it_is_polymorphed() {
        let wand = |letter, which| PackItem {
            cls: '/',
            letter,
            which: Some(which),
            known: Some(true),
            arm: Some(1),
            count: 1,
            ..Default::default()
        };
        let mut w = World {
            depth: 24,
            level_turns: 40,
            amulet: true,
            ..Default::default()
        };
        w.me.pos = (5, 5);
        w.me.hp = 35;
        w.me.max_hp = 40;
        w.monsters.push(Mon {
            ident: 2,
            pos: (5, 7),
            letter: 'G',
            kind: Some('G'),
            awake: Some(false),
            ..Default::default()
        });
        Rc::make_mut(&mut w.map).pch[idx((5, 6))] = '.';
        w.pack = vec![wand('a', k::WS_POLYMORPH), wand('b', k::WS_TELAWAY)];
        let choose = |w: &World| {
            Strategy::new()
                .items_block_zap(w, &w.monsters[0])
                .map(|d| d.intent)
        };
        assert_eq!(
            choose(&w),
            Some(Intent::Zap {
                dir: 'l',
                letter: 'b',
                target: Some(2)
            })
        );
        w.pack[1].arm = Some(0);
        assert_eq!(
            choose(&w),
            Some(Intent::Zap {
                dir: 'l',
                letter: 'a',
                target: Some(2)
            })
        );
        w.pack[0].arm = Some(0);
        assert_eq!(choose(&w), None);
    }
}
