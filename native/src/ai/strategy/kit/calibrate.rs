//! The order in which the strong tools are used, by opponent, and corrections to their odds.
use super::*;
impl Strategy {
    pub fn kit_order_pick(
        &mut self,
        w: &World,
        order: &[&Mon],
        eff: &[Tool],
        p0: f64,
        gain: f64,
    ) -> Option<usize> {
        let m = order[0];
        let need = self.need(w);
        let k = glyph(m);
        let key = if w.me.held == Some(true) && order.iter().any(|m| glyph(m) == 'F') {
            "F"
        } else if order
            .iter()
            .filter(|m| m.awake != Some(false) && self.duel(w, &[m], true).p_win < need)
            .count()
            >= 2
        {
            "many"
        } else {
            match k {
                'D' if m.cancelled != Some(true) => "D",
                'D' => "J",
                'M' if m.cancelled != Some(true)
                    && m.gazed != Some(true)
                    && w.me.blind != Some(true)
                    && w.me.halluc != Some(true) =>
                {
                    "M0"
                }
                'M' => "M1",
                'G' => "G",
                'J' => "J",
                'U' => "U",
                _ => "other",
            }
        };
        // The tools in the order they are worth using, by opponent.
        let best_first = match key {
            "many" => "scroll.hold scroll.scare scroll.teleport wand.poly wand.away",
            "D" => "wand.poly scroll.hold wand.away wand.cancel scroll.teleport wand.slow",
            "M0" => "wand.cancel scroll.hold wand.poly wand.away wand.bolt scroll.teleport",
            "M1" => {
                "wand.drain scroll.scare scroll.confuse wand.slow potion.haste \
                 scroll.teleport wand.poly scroll.hold wand.away"
            }
            "G" => {
                "scroll.scare wand.poly scroll.hold wand.slow wand.away \
                 scroll.confuse potion.haste scroll.teleport"
            }
            "J" => {
                "scroll.scare scroll.confuse wand.slow scroll.teleport \
                 wand.poly scroll.hold wand.away"
            }
            "U" => {
                "wand.drain scroll.scare scroll.confuse wand.slow potion.haste wand.bolt \
                 scroll.teleport wand.poly scroll.hold wand.away"
            }
            "F" => "wand.cancel scroll.teleport wand.away wand.poly",
            _ => {
                "wand.bolt wand.drain wand.slow scroll.confuse potion.haste \
                 scroll.scare scroll.teleport wand.poly"
            }
        };
        let mut seq: Vec<_> = best_first.split_whitespace().collect();
        if key == "many"
            && order.iter().any(|m| {
                m.cancelled != Some(true)
                    && (glyph(m) == 'D' || glyph(m) == 'M' && m.gazed != Some(true))
            })
        {
            seq.retain(|n| *n != "scroll.scare");
        }
        if key == "D" && self.kit_has(w, '?', k::S_SCARE) {
            seq.retain(|n| *n != "wand.cancel");
            seq.insert(0, "wand.cancel");
        }
        if w.me.confused == Some(true) && seq.contains(&"scroll.scare") {
            seq.retain(|n| *n != "scroll.scare");
            seq.insert(0, "scroll.scare");
        }
        let ok = eff
            .iter()
            .enumerate()
            .filter(|(_, t)| t.p1 >= p0 + gain && t.p1 >= self.params.tool_order_min)
            .collect::<Vec<_>>();
        if ok.is_empty() {
            return None;
        }
        let drain = self.deep_drain_kills(w, m);
        let rank = |t: &Tool| {
            if t.name == "wand.drain" && !drain {
                98
            } else {
                seq.iter().position(|n| *n == t.name).unwrap_or(99)
            }
        };
        ok.into_iter()
            .min_by(|(_, a), (_, b)| {
                rank(a)
                    .cmp(&rank(b))
                    .then_with(|| b.p1.total_cmp(&a.p1))
                    .then(a.item.letter.cmp(&b.item.letter))
            })
            .map(|(i, _)| i)
    }
    pub(super) fn kit_drain_bad(&self, w: &World, grp: &[&Mon]) -> bool {
        if grp.is_empty() {
            return false;
        }
        if grp.len() as i32 > self.params.drain_max_n {
            return true;
        }
        let need = self.need(w);
        if grp.iter().any(|m| {
            m.awake == Some(false)
                && m.held != Some(true)
                && self.deep_mean(m)
                && self.duel(w, &[m], true).p_win < need
        }) {
            return true;
        }
        let loss = w.me.hp / 2 / grp.len() as i32;
        let left = grp
            .iter()
            .filter(|m| m.awake != Some(false) && m.hp.hi > f64::from(loss))
            .copied()
            .collect::<Vec<_>>();
        !left.is_empty()
            && left.iter().map(|m| self.stair_burst_of(w, m)).sum::<i32>() >= w.me.hp - w.me.hp / 2
    }
    fn calibrate(&mut self, w: &World, order: &[&Mon], t: &Tool, exit: Option<i32>) -> Option<f64> {
        let m0 = order[0];
        let k = glyph(m0);
        let many = order.iter().filter(|m| m.awake != Some(false)).count() >= 2;
        let tgt = order
            .iter()
            .copied()
            .find(|m| Some(m.ident) == t.target)
            .unwrap_or(m0);
        let tk = glyph(tgt);
        let mut p = t.p1;
        if t.target.is_some() && tgt.held == Some(true) {
            return None;
        }
        match t.name.as_str() {
            "scroll.teleport" => {
                p = if many {
                    self.params.p_tele_many
                } else if k == 'G' {
                    self.params.p_tele_fly
                } else if k == 'D' && m0.cancelled != Some(true) {
                    self.params.p_tele_dragon
                } else {
                    self.params.p_tele_walk
                };
            }
            "wand.away" => {
                if self.deep_is_carrier(w, tgt) && self.kit.stage != 3 {
                    return None;
                }
                if self.kit.clock.is_some_and(|(d, end, id)| {
                    d == w.depth
                        && id == Some(tgt.ident)
                        && w.turn < end
                        && exit.is_none_or(|n| n > self.params.rezap_exit)
                }) {
                    return None;
                }
                if tk == 'D' && tgt.cancelled != Some(true) && !many {
                    p = p.max(self.params.p_away_dragon);
                } else if tk == 'M' && tgt.cancelled != Some(true) && tgt.gazed != Some(true) {
                    p = p.min(self.params.p_away_medusa);
                } else if tk == 'G' && exit.is_none_or(|n| n > 20) {
                    p = p.min(self.params.p_away_fly);
                }
            }
            "scroll.scare"
                if k == 'M'
                    && m0.cancelled != Some(true)
                    && m0.gazed != Some(true)
                    && w.me.halluc != Some(true)
                    && w.me.blind != Some(true) =>
            {
                p = p.min(self.params.p_scare_medusa)
            }
            "scroll.hold" if self.deep_is_carrier(w, m0) && self.kit.stage != 3 => {
                return None;
            }
            "wand.slow" => {
                let need = self.need(w);
                if tgt.held == Some(true)
                    || w.monsters.iter().any(|m| {
                        m.ident != tgt.ident
                            && m.awake != Some(false)
                            && m.targets_me != Some(false)
                            && !m.disguised
                            && m.held != Some(true)
                            && nav::chebyshev(m.pos, w.me.pos) <= 2
                            && self.duel(w, &[m], true).p_win < need
                    })
                {
                    return None;
                }
                let r2 = self.kit_retreat_steps(w, tgt);
                if tk == 'D'
                    && tgt.cancelled != Some(true)
                    && !(nav::chebyshev(tgt.pos, w.me.pos) <= 1
                        && w.me.hp > self.params.slow_dragon_hp
                        && !self.kit_dragon_outs(w, tgt, true)
                        && r2.is_some())
                {
                    return None;
                }
                if r2.is_some() {
                    p = p.max(if tgt.flies() {
                        self.params.p_slow_retreat_fly
                    } else {
                        self.params.p_slow_retreat
                    });
                } else if exit.is_some() && !tgt.flies() {
                    p = p.max(self.params.p_slow_exit);
                }
            }
            "wand.cancel" => match tk {
                'F' if w.me.held == Some(true) => p = p.max(self.params.p_cancel_flytrap),
                'F' => {}
                'D' | 'M'
                    if self.items.entry.as_deref() == Some("e1")
                        && nav::chebyshev(tgt.pos, w.me.pos) < 2 =>
                {
                    return None;
                }
                'D' | 'M' => {}
                _ if "WVIRA".contains(tk) && p >= self.need(w) => {}
                _ => return None,
            },
            "wand.bolt" => {
                let weak = tgt.hp.hi <= f64::from(self.params.bolt_hp);
                if "JGD".contains(tk) && !weak {
                    return None;
                }
                if self.items.entry.as_deref() == Some("e1") {
                    let d = nav::chebyshev(tgt.pos, w.me.pos);
                    if !("UMVTP".contains(tk) || weak)
                        || d < 2
                        || d > self.params.bolt_range
                        || t.back
                    {
                        return None;
                    }
                } else if t.back && w.me.hp <= self.params.bolt_back_hp {
                    return None;
                }
            }
            "potion.haste" => {
                if order.len() == 1
                    && ("UVT".contains(k)
                        || k == 'M' && (m0.gazed == Some(true) || m0.cancelled == Some(true)))
                    && self.kit_retreat_steps(w, m0).is_some()
                {
                    let fighter = self.fighter(w);
                    p = p.max(k::duel_after_shots(
                        &fighter,
                        &[self.foe(m0)],
                        self.params.haste_rounds,
                        &fighter,
                        &[],
                    ));
                }
                if exit.is_some_and(|n| n <= 8) {
                    p = p.max(self.params.p_slow_walk);
                }
            }
            "scroll.confuse" if !many => {
                p = if k == 'G' {
                    self.params.p_conf_fly
                } else {
                    self.params.p_conf_walk
                }
            }
            "wand.drain"
                if self.items.entry.as_deref() == Some("e1") && p < self.params.drain_e1_p =>
            {
                return None;
            }
            "wand.poly"
                if t.item.arm == Some(1)
                    && !self.kit.last_ok
                    && !(matches!(tk, 'D' | 'G')
                        || tk == 'M' && tgt.gazed != Some(true) && tgt.cancelled != Some(true)) =>
            {
                return None;
            }
            _ => {}
        }
        Some(p.min(1.))
    }
    pub fn kit_adjust(
        &mut self,
        w: &World,
        order: &[&Mon],
        tools: Vec<Tool>,
        stage: i32,
    ) -> Vec<Tool> {
        if order.is_empty() {
            return tools;
        }
        self.kit.stage = stage;
        let exit = w
            .stairs
            .and_then(|s| path(w, idx(w.me.pos), idx(s), &[], Traps::Ok).map(|p| p.len() as i32));
        self.kit.last_ok = stage == 3 || self.deep_is_cut(w);
        let group = items::drain_group(w);
        let held = group.iter().any(|m| m.held == Some(true));
        let bad = self.kit_drain_bad(w, &group);
        let mut out = Vec::with_capacity(tools.len());
        for mut t in tools {
            if t.name == "wand.drain" && held {
                continue;
            }
            if t.name == "wand.drain" && bad {
                continue;
            }
            if let Some(p) = self.calibrate(w, order, &t, exit) {
                t.p1 = p;
                out.push(t);
            }
        }
        out
    }
}
