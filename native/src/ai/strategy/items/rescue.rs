//! A fight goes badly: compare the scrolls and potions that could turn it.
use super::*;
impl Strategy {
    fn safe_exit(&mut self, w: &World, order: &[&Mon]) -> bool {
        if w.stairs.is_none() || order.is_empty() {
            return false;
        }
        let ch: Vec<_> = order
            .iter()
            .copied()
            .filter(|m| m.awake != Some(false))
            .collect();
        if ch.iter().any(|m| m.flies() || m.hasted == Some(true)) {
            return false;
        }
        self.flee_route(w, order[0])
            .0
            .is_some_and(|p| !p.is_empty() && self.strict_ok(w, &ch, &p))
    }
    fn base_tools(&mut self, w: &World, order: &[&Mon], adj: bool, stage: i32) -> Vec<Tool> {
        let mut out = Vec::new();
        let me = &w.me;
        let f = self.fighter(w);
        let foes = order.iter().map(|m| self.foe(m)).collect::<Vec<_>>();
        if let Some(i) = find(w, '?', &[k::S_CONFUSE]).filter(|_| me.can_confuse != Some(true)) {
            let p = k::duel(
                &f,
                &foes,
                DuelOptions {
                    first: !adj,
                    confuse_q: Some(self.params.confuse_q),
                    ..Default::default()
                },
            )
            .p_win;
            out.push(Tool::new("scroll.confuse", 2, p, i, "read.confuse"));
        }
        if let Some(i) = find(w, '!', &[k::P_HASTE]).filter(|_| me.hasted != Some(true)) {
            let n = self.params.haste_rounds;
            let p = k::duel(
                &f,
                &foes,
                DuelOptions {
                    haste: n,
                    ..Default::default()
                },
            )
            .p_win;
            out.push(Tool::new("potion.haste", 2, p, i, "quaff.haste"));
        }
        if me.lvl > self.params.heal_early_lvl && me.hp < me.max_hp {
            for (which, sides) in [(k::P_HEALING, 4), (k::P_XHEAL, 8)] {
                let Some(i) = find(w, '!', &[which]) else {
                    continue;
                };
                let mut dist = vec![0.; (me.max_hp + 3) as usize];
                for (v, q) in k::dice_dist(me.lvl, sides).into_iter().enumerate() {
                    if q == 0. {
                        continue;
                    }
                    let h = me.hp + v as i32;
                    let dest = if h <= me.max_hp {
                        h
                    } else {
                        me.max_hp + 1 + i32::from(sides == 8 && h > me.max_hp + me.lvl + 1)
                    };
                    dist[dest as usize] += q;
                }
                let mut p = k::duel_mixed(
                    &Fighter {
                        hp: me.max_hp + 2,
                        ..f.clone()
                    },
                    &dist,
                    &foes,
                    !adj,
                    4,
                );
                if stage == 3 && self.safe_exit(w, order) {
                    p = p.max(self.params.escape_p);
                }
                out.push(Tool::new(
                    if sides == 4 {
                        "potion.heal"
                    } else {
                        "potion.xheal"
                    },
                    2,
                    p,
                    i,
                    "quaff.heal",
                ));
            }
        }
        let dragon = w.monsters.iter().any(|m| {
            glyph(m) == 'D' && m.awake != Some(false) && nav::chebyshev(m.pos, me.pos) <= 6
        });
        if let Some(i) = find(w, '?', &[k::S_SCARE])
            .filter(|_| self.can_drop_here(w) && !dragon && me.held != Some(true))
        {
            out.push(Tool::new(
                "scroll.scare",
                1,
                self.params.p_scare,
                i,
                "scare.drop",
            ));
        }
        if let Some(i) = find(w, '?', &[k::S_HOLD]).filter(|_| me.held != Some(true)) {
            let ch: Vec<_> = w
                .monsters
                .iter()
                .filter(|m| {
                    m.awake != Some(false)
                        && m.targets_me != Some(false)
                        && nav::chebyshev(m.pos, me.pos) <= 6
                })
                .collect();
            if !ch.is_empty() && ch.iter().all(|m| nav::chebyshev(m.pos, me.pos) <= 2) {
                out.push(Tool::new(
                    "scroll.hold",
                    1,
                    self.params.p_hold,
                    i,
                    "read.hold",
                ));
            } else {
                let hitters: Vec<_> = w
                    .monsters
                    .iter()
                    .filter(|m| self.stair_burst_of(w, m) > 0)
                    .collect();
                if !hitters.is_empty() && hitters.iter().all(|m| nav::chebyshev(m.pos, me.pos) <= 2)
                {
                    let outside = ch
                        .into_iter()
                        .filter(|m| nav::chebyshev(m.pos, me.pos) > 2)
                        .collect::<Vec<_>>();
                    let po = if outside.is_empty() {
                        1.
                    } else {
                        let ordered = self.order(w, &outside);
                        let fs = ordered.into_iter().map(|m| self.foe(m)).collect::<Vec<_>>();
                        k::duel(&f, &fs, Default::default()).p_win
                    };
                    out.push(Tool::new(
                        "scroll.hold",
                        1,
                        self.params.p_hold * po,
                        i,
                        "read.hold",
                    ));
                }
            }
        }
        if let Some(i) = find(w, '?', &[k::S_TELEP]) {
            let fast = order.iter().any(|m| m.flies() || m.hasted == Some(true));
            if !self.safe_exit(w, order) {
                out.push(Tool::new(
                    "scroll.teleport",
                    1,
                    if fast {
                        self.params.p_teleport_fast
                    } else {
                        self.params.p_teleport
                    },
                    i,
                    "read.teleport",
                ));
            }
        }
        out
    }
    pub fn items_rescue(
        &mut self,
        w: &World,
        order: &[&Mon],
        p0: f64,
        adj: bool,
        stage: i32,
        stay: bool,
    ) -> Option<Decision> {
        if order.is_empty() {
            return None;
        }
        if stay {
            self.items.stay = true;
        }
        let d = self.rescue_chain(w, order, p0, adj, stage, stay);
        if stay {
            self.items.stay = false;
        }
        d
    }
    fn rescue_chain(
        &mut self,
        w: &World,
        order: &[&Mon],
        mut p0: f64,
        adj: bool,
        stage: i32,
        stay: bool,
    ) -> Option<Decision> {
        if stage == 1 && self.items.allow.is_none() {
            if let Some(d) = self.kit_drain_kill(w) {
                return Some(d);
            }
        }
        if stage == 1 && p0 >= self.params.tool_below {
            return None;
        }
        if stage >= 2 && Self::exit_here(w) && !stay {
            return Some(self.leave_now(w, Some(order[0]), "rescue.stairs", Value::object()));
        }
        let tools = self.base_tools(w, order, adj, stage);
        let mut tools = self.deep_carry_filter(w, order, stage, tools, |t| &t.name);
        if let Some(allow) = &self.items.allow {
            tools.retain(|t| allow.contains(&t.name));
        }
        if stage >= 2 {
            if order[0].slowed == Some(true) {
                let fs = order.iter().map(|m| self.foe(m)).collect::<Vec<_>>();
                p0 = p0.max(
                    k::duel(
                        &self.fighter(w),
                        &fs,
                        DuelOptions {
                            slow0: true,
                            ..Default::default()
                        },
                    )
                    .p_win,
                );
            }
            let gain = if stage == 3 {
                self.params.burst_gain
            } else {
                self.params.tool_gain
            };
            let (pick, all) = self.items_choose(w, order, p0, adj, tools, gain, stage);
            if pick.is_none()
                && stage == 2
                && let Some((base, shot)) = self.direct_spell(w, order, adj)
            {
                return Some(self.use_tool(w, order, base, &shot));
            }
            let which = pick.and_then(|i| all.get(i));
            let Some(t) = which else {
                return None;
            };
            return Some(self.use_tool(w, order, p0, t));
        }
        if tools.is_empty() {
            return None;
        }
        let best = first_max(&tools).unwrap();
        let pick = if stage == 1 {
            [
                "scroll.confuse",
                "potion.haste",
                "potion.heal",
                "potion.xheal",
            ]
            .iter()
            .find_map(|n| {
                tools.iter().find(|t| {
                    t.name == *n
                        && t.p1 >= self.params.tool_below
                        && t.p1 - p0 >= self.params.rescue_gain
                })
            })
        } else {
            (best.p1
                >= p0
                    + if stage == 3 {
                        self.params.burst_gain
                    } else {
                        self.params.rescue_gain
                    })
            .then_some(best)
        };
        let Some(p) = pick else {
            return None;
        };
        Some(self.use_tool(w, order, p0, p))
    }
    pub(super) fn use_tool(&mut self, w: &World, order: &[&Mon], p0: f64, t: &Tool) -> Decision {
        let m = order
            .iter()
            .copied()
            .find(|m| Some(m.ident) == t.target)
            .unwrap_or(order[0]);
        let i = &t.item;
        let key = t.name.as_str();
        let id = t.tid.as_str();
        let g = goal!("rescue", key);
        let (pc, pp) = (Self::pct(p0), Self::pct(t.p1));
        if key.starts_with("gamble.") {
            let (verb, item, intent) = match key {
                "gamble.zap" => (
                    "zap",
                    "unknown wand",
                    Intent::Zap {
                        dir: t.dir.unwrap_or('h'),
                        letter: i.letter,
                        target: t.target,
                    },
                ),
                "gamble.quaff" => ("quaff", "unknown potion", Intent::Quaff(i.letter)),
                _ => ("read", "unknown scroll", Intent::Read(i.letter)),
            };
            let mut info = trial::use_info(verb, item, id, p0, t.p1, false);
            if key == "gamble.zap"
                && nav::chebyshev(w.me.pos, m.pos) == 1
                && t.dir.is_some()
                && t.dir == nav::dir_key(w.me.pos, m.pos)
            {
                info.set("trial_contact", m.ident);
            }
            return dec(
                intent,
                th!(id,"m"=>m.kind,"p0"=>pc,"p1"=>pp),
                g,
                false,
                "rescue",
                Some(info),
            );
        }
        let (verb, key, th, intent) = if i.cls == '/' {
            let th = if matches!(id, "zap.bolt" | "zap.missile" | "zap.poly" | "zap.drain") {
                th!(id,"m"=>m.kind,"p0"=>pc,"p1"=>pp)
            } else {
                th!(id,"m"=>m.kind)
            };
            (
                "zap",
                k::kind_name('/', i.which),
                th,
                Intent::Zap {
                    dir: t.dir.unwrap_or('h'),
                    letter: i.letter,
                    target: t.target,
                },
            )
        } else if i.cls == '!' {
            let th = if id == "quaff.heal" {
                th!(id,"pot"=>item(i),"p0"=>pc,"p1"=>pp,"hp"=>w.me.hp,"max"=>w.me.max_hp)
            } else {
                th!(id,"m"=>m.kind,"p0"=>pc)
            };
            (
                "quaff",
                k::kind_name('!', i.which),
                th,
                Intent::Quaff(i.letter),
            )
        } else if key == "scroll.scare" {
            self.items.scare_cell = Some(idx(w.me.pos));
            self.items.scare_since = w.turn;
            self.items.dropped_scare.insert(idx(w.me.pos));
            (
                "scare",
                "scare monster",
                th!(id,"m"=>m.kind,"scr"=>item(i)),
                Intent::Drop(i.letter),
            )
        } else {
            let th = if id == "read.confuse" {
                th!(id,"m"=>m.kind,"p0"=>pc)
            } else {
                th!(id,"m"=>m.kind)
            };
            (
                "read",
                k::kind_name('?', i.which),
                th,
                Intent::Read(i.letter),
            )
        };
        let info = use_info(verb, key);
        dec(intent, th, g, false, "rescue", Some(info))
    }
}
fn first_max(tools: &[Tool]) -> Option<&Tool> {
    tools.iter().reduce(|a, b| if b.p1 > a.p1 { b } else { a })
}
