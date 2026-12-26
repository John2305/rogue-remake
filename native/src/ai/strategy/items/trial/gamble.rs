//! Unknown items as a last hope: what they could be, weighed by the odds.
use super::*;
impl Strategy {
    pub(super) fn answered_wand(&self, w: &World, i: &PackItem, adjacent: bool) -> bool {
        adjacent
            && i.cls == '/'
            && i.which.is_none()
            && self
                .items
                .trial
                .replies
                .iter()
                .any(|p| p.confirmed && p.same(w) && p.appearance == app(i))
    }
    pub(super) fn pause_wand(&self, w: &World, i: &PackItem, adjacent: bool) -> bool {
        adjacent
            && w.pause_window()
            && w.extra
                .get("last_zap_letter")
                .and_then(Value::as_str)
                .is_some_and(|s| s.chars().eq([i.letter]))
    }
    pub(in crate::ai::strategy::items) fn items_gamble(
        &mut self,
        w: &World,
        order: &[&Mon],
        p0: f64,
        adjacent: bool,
    ) -> Vec<Tool> {
        let mut out = vec![];
        if order.is_empty() {
            return out;
        }
        for i in unknown(w, '/') {
            if i.arm.is_some_and(|n| n <= 0) {
                continue;
            }
            if self.pause_wand(w, i, adjacent) {
                continue;
            }
            if self.answered_wand(w, i, adjacent) {
                continue;
            }
            let odds = w.kind_odds(i);
            if odds.is_empty() {
                continue;
            }
            let mut per = Vec::new();
            for (k, q) in odds {
                if q <= 0. {
                    continue;
                }
                if lastditch::wand_name(k).is_some() {
                    let mut fake = i.clone();
                    fake.which = Some(k);
                    let mut w2 = w.clone();
                    w2.pack = vec![fake];
                    let tools = self.items_wand_tools(&w2, order);
                    if let Some(t) = tools.first() {
                        per.push((
                            q,
                            t.p1,
                            Some(if k == k::WS_DRAIN { None } else { t.dir }),
                            t.target,
                        ));
                        continue;
                    }
                }
                let bad = matches!(k, k::WS_HASTE_M | k::WS_INVIS | k::WS_TELTO);
                per.push((q, p0 * if bad { 0.5 } else { 1. }, None, None));
            }
            let mut dirs = per
                .iter()
                .filter_map(|(_, _, d, _)| d.flatten())
                .collect::<BTreeSet<_>>();
            if dirs.is_empty() {
                let m = order[0];
                let (dy, dx) = (
                    (m.pos.0 - w.me.pos.0).signum(),
                    (m.pos.1 - w.me.pos.1).signum(),
                );
                dirs.insert(
                    nav::DIR_KEYS
                        .iter()
                        .find(|(d, _)| *d == (dy, dx))
                        .map(|(_, k)| *k)
                        .unwrap_or('h'),
                );
            }
            let mut best = None;
            for dk in dirs {
                let (mut e, mut tgt) = (0., None);
                for (q, p1, d, t) in &per {
                    match d {
                        None => e += q * p1,
                        Some(Some(dir)) if *dir != dk => e += q * p0,
                        _ => {
                            e += q * p1;
                            if tgt.is_none() {
                                tgt = *t;
                            }
                        }
                    }
                }
                if best.is_none_or(|(s, _, _)| e > s) {
                    best = Some((e, dk, tgt));
                }
            }
            if let Some((e, dk, tgt)) = best {
                let mut t = Tool::new("gamble.zap", 4, e.min(1.), i, "gamble.zap");
                t.dir = Some(dk);
                t.target = tgt.or(Some(order[0].ident));
                out.push(t);
            }
        }
        let inputs = |c| {
            let un = unknown(w, c);
            let fresh = fresh(w, c, un.clone());
            if fresh.is_empty() {
                un.into_iter().take(1).collect()
            } else {
                fresh
            }
        };
        if p0 < 0.3 {
            let f = self.fighter(w);
            let foes = order.iter().map(|m| self.foe(m)).collect::<Vec<_>>();
            let pre = foes.iter().collect::<Vec<_>>();
            for i in inputs('!') {
                let odds = w.kind_odds(i);
                if odds.is_empty() {
                    continue;
                }
                let mut e = 0.;
                for (k, q) in odds {
                    let p = match k {
                        k::P_HEALING | k::P_XHEAL => {
                            let scale = if k == k::P_HEALING { 2.5 } else { 4.5 };
                            let hp = (w.me.max_hp + 1).min(
                                w.me.hp + (f64::from(w.me.lvl) * scale).round_ties_even() as i32,
                            );
                            k::duel(
                                &Fighter { hp, ..f.clone() },
                                &foes,
                                DuelOptions {
                                    pre: &pre,
                                    ..Default::default()
                                },
                            )
                            .p_win
                        }
                        k::P_HASTE => {
                            k::duel(
                                &f,
                                &foes,
                                DuelOptions {
                                    pre: &pre,
                                    haste: self.params.haste_rounds,
                                    ..Default::default()
                                },
                            )
                            .p_win
                        }
                        k if BAD.contains(&k) => p0 * 0.5,
                        _ => p0,
                    };
                    e += q * p;
                }
                out.push(Tool::new("gamble.quaff", 4, e.min(1.), i, "gamble.quaff"));
            }
        }
        if p0 < 0.15 {
            for i in inputs('?') {
                let odds = w.kind_odds(i);
                if odds.is_empty() {
                    continue;
                }
                let e = odds
                    .into_iter()
                    .map(|(k, q)| {
                        q * match k {
                            k::S_TELEP => 0.9,
                            k::S_HOLD if adjacent => 0.85,
                            k::S_SLEEP => 0.,
                            _ => p0,
                        }
                    })
                    .sum::<f64>();
                out.push(Tool::new("gamble.read", 4, e.min(1.), i, "gamble.read"));
            }
        }
        out
    }
}
