//! A monster carries the amulet: when to attack it, and which tools to spend on that.
use super::*;
use crate::ai::strategy::items::{drain_group, ray_target};
fn wand(w: &World, which: i32) -> Option<&PackItem> {
    w.pack
        .iter()
        .find(|it| it.cls == '/' && it.which == Some(which) && it.arm.is_none_or(|n| n > 0))
}
impl Strategy {
    pub(crate) fn deep_drain_kills(&self, w: &World, c: &Mon) -> bool {
        if w.me.hp < 2 || wand(w, k::WS_DRAIN).is_none() {
            return false;
        }
        let group = drain_group(w);
        !group.is_empty()
            && group.iter().any(|m| m.ident == c.ident)
            && !group
                .iter()
                .any(|m| m.awake == Some(false) && m.held != Some(true) && self.deep_mean(m))
            && f64::from(w.me.hp / 2 / group.len() as i32) >= c.hp.hi
    }
    pub(super) fn deep_carry_plan(
        &mut self,
        w: &World,
        tree: &Tree,
        c: &Mon,
    ) -> Option<&'static str> {
        let first = c.awake == Some(false);
        let du = self.crowd_duel(w, tree, c, first);
        if du.p_win >= self.params.hunt_ok {
            return Some("fight");
        }
        if !first {
            if self.deep_drain_kills(w, c) {
                return Some("drain");
            }
            if w.pack
                .iter()
                .any(|i| i.cls == '?' && i.which == Some(k::S_SCARE))
                && !(c.cancelled != Some(true)
                    && (kind(c) == 'D' || kind(c) == 'M' && c.gazed != Some(true)))
            {
                return Some("scare");
            }
        }
        if wand(w, k::WS_POLYMORPH).is_some()
            && self.deep.carry_polys.get(&c.ident).copied().unwrap_or(0) < self.params.carry_poly
        {
            return Some("poly");
        }
        None
    }
    pub fn deep_carry(&mut self, w: &World, tree: &Tree, stage: i32) -> Option<Decision> {
        if w.amulet || w.depth < k::AMULETLEVEL || self.deep.carry_none || stage >= 3 {
            return None;
        }
        let c = carrier(w)?;
        let Some(plan) = self.deep_carry_plan(w, tree, c) else {
            self.deep.carry_none = true;
            return None;
        };
        let me = &w.me;
        let adj = nav::can_step(w.map.nav(), me.pos, c.pos);
        let d = tree.dist_to(idx(c.pos));
        if w.monsters.iter().any(|m| {
            m.ident != c.ident
                && m.awake != Some(false)
                && m.targets_me != Some(false)
                && !m.disguised
                && nav::chebyshev(m.pos, me.pos) <= 2
        }) {
            return None;
        }
        let g = Goal::numbered("carry", c.ident);
        match plan {
            "fight" if c.awake == Some(false) => {
                let mon = Goal::numbered("mon", c.ident);
                let t = Thought::new("carry.hunt").with("m", c.kind);
                if adj {
                    return Some(dec(
                        Intent::Attack {
                            dir: nav::dir_key(me.pos, c.pos)?,
                            target: Some(c.ident),
                        },
                        t,
                        mon,
                        false,
                        "hunt",
                        None,
                    ));
                }
                let p = tree.path_to(idx(c.pos)).filter(|r| r.len() >= 2)?;
                let n = p.len();
                let progress = self.closer(&g, n as i32);
                Some(self.step(w, &p[..n - 1], t, Some(mon), progress, "hunt"))
            }
            "scare" if adj && self.can_drop_here(w) => {
                let it = w
                    .pack
                    .iter()
                    .find(|i| i.cls == '?' && i.which == Some(k::S_SCARE))?;
                let info = use_info("scare", "scare monster");
                self.items.scare_cell = Some(idx(me.pos));
                self.items.scare_since = w.turn;
                self.items.dropped_scare.insert(idx(me.pos));
                Some(dec(
                    Intent::Drop(it.letter),
                    Thought::new("carry.scare").with("m", c.kind),
                    g,
                    false,
                    "rescue",
                    Some(info),
                ))
            }
            "fight" | "scare" => {
                if adj
                    || plan == "scare" && !self.can_drop_here(w)
                    || c.targets_me == Some(false)
                    || d.is_none()
                {
                    return None;
                }
                let count = self.deep.carry_waited.entry(c.ident).or_default();
                if *count >= self.params.carry_wait {
                    return None;
                }
                *count += 1;
                Some(dec(
                    Intent::Search(1),
                    Thought::new("carry.wait").with("m", c.kind),
                    g,
                    true,
                    "wait",
                    None,
                ))
            }
            "drain" => {
                let group = drain_group(w);
                let wand = wand(w, k::WS_DRAIN)?;
                let info = use_info("zap", k::STICKS[k::WS_DRAIN as usize]);
                Some(dec(
                    Intent::Zap {
                        dir: 'h',
                        letter: wand.letter,
                        target: Some(c.ident),
                    },
                    Thought::new("zap.drain_kill")
                        .with("m", c.kind)
                        .with("n", group.len()),
                    g,
                    false,
                    "rescue",
                    Some(info),
                ))
            }
            _ => {
                let it = wand(w, k::WS_POLYMORPH)?;
                if nav::chebyshev(c.pos, me.pos) < 2 {
                    return None;
                }
                for (_, dir) in nav::DIR_KEYS {
                    if ray_target(w, dir, None).is_some_and(|m| m.ident == c.ident) {
                        *self.deep.carry_polys.entry(c.ident).or_default() += 1;
                        let info = use_info("zap", k::STICKS[k::WS_POLYMORPH as usize]);
                        return Some(dec(
                            Intent::Zap {
                                dir,
                                letter: it.letter,
                                target: Some(c.ident),
                            },
                            Thought::new("carry.poly").with("m", c.kind),
                            g,
                            true,
                            "rescue",
                            Some(info),
                        ));
                    }
                }
                None
            }
        }
    }
    pub fn deep_carry_filter<T>(
        &mut self,
        w: &World,
        order: &[&Mon],
        stage: i32,
        mut tools: Vec<T>,
        name: impl Fn(&T) -> &str,
    ) -> Vec<T> {
        if !order.iter().any(|m| self.deep_is_carrier(w, m)) {
            return tools;
        }
        if stage != 3 {
            tools.retain(|t| !matches!(name(t), "wand.away" | "scroll.teleport"));
        }
        if tools.len() > 1 && tools.iter().any(|t| name(t) != "scroll.hold") {
            tools.retain(|t| name(t) != "scroll.hold");
        }
        tools
    }
}
