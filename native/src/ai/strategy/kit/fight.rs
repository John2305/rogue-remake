//! Tools in a fight: hit and step back from a slowed monster, polymorph a sleeper, throw what is at hand.
use super::*;
fn wand(w: &World, k: i32, known: bool) -> Option<&PackItem> {
    w.pack
        .iter()
        .filter(|i| i.cls == '/' && i.which == Some(k) && i.arm.map_or(!known, |n| n > 0))
        .min_by_key(|i| i.letter)
}
fn nearest<'w>(w: &World, mons: &[&'w Mon]) -> Vec<&'w Mon> {
    let mut m = mons.to_vec();
    m.sort_by_key(|m| (nav::chebyshev(m.pos, w.me.pos), m.ident));
    m
}
impl Strategy {
    pub fn kit_poly_near(&mut self, w: &World) -> Option<Decision> {
        self.kit_poly_near_range(w, 1, 3)
    }
    pub fn kit_poly_near_range(&mut self, w: &World, r: i32, since: i32) -> Option<Decision> {
        if self.kit.polyd.is_empty() {
            return None;
        }
        let mut mons = w.monsters.iter().collect::<Vec<_>>();
        mons.sort_by_key(|x| x.ident);
        for m in mons {
            let Some(&t) = self.kit.polyd.get(&m.ident) else {
                continue;
            };
            if m.awake != Some(false)
                || m.held == Some(true)
                || !self.deep_mean(m)
                || r == 1 && w.turn - t > since
                || nav::chebyshev(m.pos, w.me.pos) > r
                || self.deep_is_carrier(w, m) && self.duel(w, &[m], true).p_win >= 0.9
            {
                continue;
            }
            for j in move_list(w) {
                let p = pos(j);
                if w.map.trap.contains_key(&j)
                    || nav::chebyshev(p, m.pos) <= r
                    || w.monsters.iter().any(|x| {
                        x.pos == p || x.awake != Some(false) && nav::chebyshev(p, x.pos) <= 1
                    })
                {
                    continue;
                }
                return Some(decision(
                    Intent::Step(nav::dir_key(w.me.pos, p)?),
                    "poly.step_away",
                    args!("m"=>m.kind),
                    Goal::numbered("polyaway", m.ident),
                    true,
                    "polyaway",
                    None,
                ));
            }
        }
        None
    }
    fn two_step(&self, w: &World, m: &Mon, j: usize) -> usize {
        let occ: HashSet<_> = w
            .monsters
            .iter()
            .filter(|x| x.ident != m.ident)
            .map(|x| idx(x.pos))
            .collect();
        let mi = idx(m.pos);
        let here = idx(w.me.pos);
        let pj = pos(j);
        let next = nav::moves(w.map.nav(), mi, None)
            .into_iter()
            .filter(|c| !occ.contains(c) && *c != here && *c != j)
            .chain(std::iter::once(mi))
            .min_by_key(|c| (nav::chebyshev(pos(*c), pj), *c))
            .unwrap();
        nav::moves(w.map.nav(), j, None)
            .into_iter()
            .filter(|c| {
                !occ.contains(c)
                    && !w.map.trap.contains_key(c)
                    && *c != next
                    && *c != here
                    && nav::chebyshev(pos(*c), pos(next)) >= 2
            })
            .count()
    }
    pub fn kit_retreat_steps(&self, w: &World, m: &Mon) -> Option<usize> {
        self.retreat_with_space(w, m)
    }
    fn retreat_with_space(&self, w: &World, m: &Mon) -> Option<usize> {
        let dragon = glyph(m) == 'D' && m.cancelled != Some(true);
        nav::moves(w.map.nav(), idx(w.me.pos), None)
            .into_iter()
            .filter_map(|j| {
                let p = pos(j);
                if w.map.trap.contains_key(&j)
                    || w.monsters.iter().any(|x| {
                        x.pos == p
                            || (x.awake != Some(false) || x.ident == m.ident)
                                && nav::chebyshev(p, x.pos) <= 1
                    })
                {
                    return None;
                }
                let (dy, dx) = ((p.0 - m.pos.0).abs(), (p.1 - m.pos.1).abs());
                if dragon && (dy == 0 || dx == 0 || dy == dx) {
                    return None;
                }
                let n = self.two_step(w, m, j);
                (n > 0).then(|| {
                    (
                        n,
                        nav::moves(w.map.nav(), j, None).len(),
                        std::cmp::Reverse(j),
                    )
                })
            })
            .max()
            .map(|(_, _, j)| j.0)
    }

    pub fn kit_hit_run(&mut self, w: &World, t: &Tree, adj: &[&Mon]) -> Option<Decision> {
        if adj.len() != 1 || w.me.held == Some(true) || w.me.confused == Some(true) {
            return None;
        }
        let m = adj[0];
        let k = glyph(m);
        if matches!(k, 'F' | 'I') {
            return None;
        }
        if w.monsters.iter().any(|o| {
            o.ident != m.ident
                && o.awake != Some(false)
                && o.targets_me != Some(false)
                && !o.disguised
                && o.held != Some(true)
                && t.dist_to(idx(o.pos))
                    .is_some_and(|d| d <= self.params.hitrun_near)
        }) {
            return None;
        }
        let tentative = self.apparent_turn(w, m);
        let acts = if let Some(step) = tentative {
            step
        } else if m.slowed == Some(true) && m.hasted != Some(true) && m.acts_next.is_some() {
            m.acts_next?
        } else if w.me.hasted == Some(true) && m.hasted != Some(true) {
            self.act_turn == Some(w.turn)
        } else {
            return None;
        };
        let g = Goal::numbered("mon", m.ident);
        let hit = Intent::Attack {
            dir: nav::dir_key(w.me.pos, m.pos)?,
            target: Some(m.ident),
        };
        if acts {
            let ordinary = self.retreat_with_space(w, m);
            let alternate = if tentative.is_some() {
                self.try_corner(w, m, ordinary)
            } else {
                None
            };
            if let Some(j) = alternate.map(|v| v.0).or(ordinary) {
                let thought = if let Some((_, label)) = alternate {
                    if label == "bend" {
                        "hitrun.bend"
                    } else {
                        "hitrun.maybe_back"
                    }
                } else if tentative.is_some() {
                    "hitrun.maybe_back"
                } else {
                    "hitrun.back"
                };
                return Some(decision(
                    Intent::Step(nav::dir_key(w.me.pos, pos(j))?),
                    thought,
                    args!("m"=>m.kind),
                    g,
                    true,
                    "fight",
                    None,
                ));
            }
            if tentative.is_some() {
                return None;
            }
            if w.me.hp > self.stair_burst_of(w, m) {
                return Some(decision(
                    hit,
                    "hitrun.stand",
                    args!("m"=>m.kind,"hp"=>w.me.hp),
                    g,
                    false,
                    "fight",
                    None,
                ));
            }
            return None;
        }
        if tentative == Some(false)
            && let Some(j) = self.try_wheel(w, m)
        {
            return Some(decision(
                Intent::Step(nav::dir_key(w.me.pos, pos(j))?),
                "hitrun.wheel",
                args!("m"=>m.kind),
                g,
                true,
                "fight",
                None,
            ));
        }
        let thought = if tentative.is_some() {
            "hitrun.maybe_hit"
        } else {
            "hitrun.hit"
        };
        Some(decision(
            hit,
            thought,
            args!("m"=>m.kind),
            g,
            false,
            "fight",
            None,
        ))
    }
    pub fn kit_dragon_outs(&self, w: &World, m: &Mon, cancel: bool) -> bool {
        charges(w, k::WS_POLYMORPH)
            + charges(w, k::WS_TELAWAY)
            + if cancel { charges(w, k::WS_CANCEL) } else { 0 }
            > 0
            || self.kit_has(w, '?', k::S_HOLD) && nav::chebyshev(m.pos, w.me.pos) <= 2
    }
    pub fn kit_drain_kill(&mut self, w: &World) -> Option<Decision> {
        if w.me.hp < 2 {
            return None;
        }
        let i = wand(w, k::WS_DRAIN, false)?;
        let group = items::drain_group(w);
        if group.is_empty() || group.len() as i32 > self.params.drain_max_n {
            return None;
        }
        let need = self.need(w);
        if group.iter().any(|m| {
            m.held == Some(true)
                || m.awake == Some(false)
                    && self.deep_mean(m)
                    && self.duel(w, &[m], true).p_win < need
        }) {
            return None;
        }
        let strong = group
            .iter()
            .copied()
            .filter(|m| {
                m.awake != Some(false)
                    && m.targets_me != Some(false)
                    && !m.disguised
                    && self.duel(w, &[m], true).p_win < need
            })
            .collect::<Vec<_>>();
        let m = *strong.first()?;
        let loss = w.me.hp / 2 / group.len() as i32;
        if strong.iter().any(|m| m.hp.hi > f64::from(loss)) {
            return None;
        }
        let left = group
            .iter()
            .copied()
            .filter(|m| m.awake != Some(false) && m.hp.hi > f64::from(loss))
            .collect::<Vec<_>>();
        if !left.is_empty()
            && left.iter().map(|m| self.stair_burst_of(w, m)).sum::<i32>() >= w.me.hp - w.me.hp / 2
        {
            return None;
        }
        let info = use_info("zap", k::STICKS[k::WS_DRAIN as usize]);
        Some(decision(
            Intent::Zap {
                dir: 'h',
                letter: i.letter,
                target: Some(m.ident),
            },
            "zap.drain_kill",
            args!("m"=>m.kind,"n"=>group.len()),
            gtext("rescue", "wand.drain"),
            false,
            "rescue",
            Some(info),
        ))
    }
    pub fn kit_cancel_dragon(&mut self, w: &World, rng: &[&Mon]) -> Option<Decision> {
        let i = wand(w, k::WS_CANCEL, false)?;
        let scare = self.kit_has(w, '?', k::S_SCARE);
        for m in nearest(w, rng) {
            if glyph(m) != 'D'
                || m.cancelled == Some(true)
                || m.awake == Some(false)
                || m.targets_me == Some(false)
                || self.kit_dragon_outs(w, m, false) && !scare
            {
                continue;
            }
            if let Some(dir) = line(w, m.ident, None) {
                let info = use_info("zap", k::STICKS[k::WS_CANCEL as usize]);
                return Some(decision(
                    Intent::Zap {
                        dir,
                        letter: i.letter,
                        target: Some(m.ident),
                    },
                    "zap.cancel_dragon",
                    Value::object(),
                    gtext("rescue", "wand.cancel"),
                    false,
                    "rescue",
                    Some(info),
                ));
            }
        }
        None
    }
    pub fn kit_conf_throw(&mut self, w: &World, ch: &[&Mon]) -> Option<Decision> {
        if w.me.can_confuse != Some(true) {
            return None;
        }
        let i = self.throw_item(w).or_else(|| {
            w.pack
                .iter()
                .filter(|i| {
                    i.cls == ')' && i.which == Some(k::ARROW) && i.in_use.is_empty() && i.count > 0
                })
                .min_by_key(|i| i.letter)
        })?;
        for m in nearest(w, ch) {
            let d = nav::chebyshev(m.pos, w.me.pos);
            if d < 2 || d > self.params.conf_throw_max || m.confused == Some(true) {
                continue;
            }
            if let Some(dir) = self.line(w, m.pos, None) {
                return Some(decision(
                    Intent::Throw {
                        dir,
                        letter: i.letter,
                        target: Some(m.ident),
                    },
                    "throw.confuse",
                    args!("m"=>m.kind),
                    Goal::numbered("shoot", m.ident),
                    false,
                    "shoot",
                    None,
                ));
            }
        }
        None
    }
    pub fn kit_throw_pick(
        &mut self,
        w: &World,
        cands: &[&Mon],
        bl: &HashSet<Goal>,
    ) -> Option<Decision> {
        let i = self.throw_item(w)?;
        let need = self.need(w);
        for m in nearest(w, cands) {
            let d = nav::chebyshev(m.pos, w.me.pos);
            let g = Goal::numbered("shoot", m.ident);
            if d < 2
                || d > self.params.throw_max
                || m.disguised
                || Self::erratic(m)
                || bl.contains(&g)
            {
                continue;
            }
            let Some(dir) = self.line(w, m.pos, None) else {
                continue;
            };
            let melee = self.duel(w, &[m], true).p_win;
            let shoot = k::duel_after_shots(
                &Self::throw_fighter(w, i),
                &[self.foe(m)],
                (d - 1).max(1),
                &self.fighter(w),
                &[],
            );
            let worth_it = w.me.can_confuse == Some(true)
                || shoot >= need && need > melee
                || need <= melee && melee < self.params.throw_hi;
            if !worth_it {
                continue;
            }
            return Some(decision(
                Intent::Throw {
                    dir,
                    letter: i.letter,
                    target: Some(m.ident),
                },
                "throw.far",
                args!("m"=>m.kind,"p"=>Self::pct(shoot),"n"=>i.count),
                g,
                false,
                "shoot",
                None,
            ));
        }
        None
    }
    pub fn kit_raise_before(&mut self, w: &World, d: &Decision) -> Option<Decision> {
        if !matches!(d.intent, Intent::Descend)
            || w.depth != 21
            || matches!(d.rule.as_str(), "flee" | "rescue")
        {
            return None;
        }
        let i = w
            .pack
            .iter()
            .filter(|i| i.cls == '!' && i.which == Some(k::P_RAISE))
            .min_by_key(|i| i.letter)?;
        let info = use_info("quaff", k::POTIONS[k::P_RAISE as usize]);
        Some(decision(
            Intent::Quaff(i.letter),
            "quaff.level_deep",
            Value::object(),
            gtext("quaff", &i.letter.to_string()),
            false,
            "potion",
            Some(info),
        ))
    }
    pub fn kit_cancel_opt<'w>(
        &self,
        w: &'w World,
        halos: &[&HashSet<usize>],
    ) -> Option<(&'w Mon, char, &'w PackItem)> {
        let i = wand(w, k::WS_CANCEL, true)?;
        for dir in directions() {
            let Some(m) = items::ray_target(w, dir, None) else {
                continue;
            };
            if m.cancelled == Some(true) || nav::chebyshev(m.pos, w.me.pos) < 2 {
                continue;
            }
            let g = glyph(m);
            if (g == 'D' || g == 'M' && m.gazed != Some(true))
                && (halos.iter().any(|h| h.contains(&idx(m.pos)))
                    || g == 'M' && m.awake != Some(false))
            {
                return Some((m, dir, i));
            }
        }
        None
    }
    pub fn kit_bow_ok(&self, w: &World, m: &Mon, dist: i32, need: f64) -> bool {
        if w.depth < self.params.bow_strict_depth {
            return true;
        }
        if dist < self.params.bow_strict_dist || self.line(w, m.pos, None).is_none() {
            return false;
        }
        let Some((bow, arrows)) = Self::bow_kit(w) else {
            return false;
        };
        let melee = self.melee_p(w, m);
        let shots = k::duel_after_shots(
            &Self::shoot_fighter(w, bow, arrows),
            &[self.foe(m)],
            (dist - 1).max(1),
            &self.fighter(w),
            &[],
        );
        melee < need && need <= shots
    }
}
