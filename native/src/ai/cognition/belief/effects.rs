//! Resolve item uses only from the publicly visible outcome and the earlier inventory.
use super::*;
use crate::ai::nav::chebyshev;
fn potion(id: &str) -> Option<i32> {
    Some(match id {
        "pot.seeinvis" => k::P_SEEINVIS,
        "pot.restore" => k::P_RESTORE,
        "pot.confuse" => k::P_CONFUSE,
        "pot.confuse.halu" => k::P_CONFUSE,
        "pot.heal" => k::P_HEALING,
        "pot.xheal" => k::P_XHEAL,
        "pot.strength" => k::P_STRENGTH,
        "pot.raise" => k::P_RAISE,
        "pot.haste" => k::P_HASTE,
        "haste.faint" => k::P_HASTE,
        "pot.blind" => k::P_BLIND,
        "pot.blind.halu" => k::P_BLIND,
        "pot.levit" => k::P_LEVIT,
        "pot.levit.halu" => k::P_LEVIT,
        "pot.lsd" => k::P_LSD,
        "pot.lsd.halu" => k::P_LSD,
        "pot.poison" => k::P_POISON,
        "pot.poison.sust" => k::P_POISON,
        "pot.magic" => k::P_TFIND,
        _ => return None,
    })
}
fn scroll(id: &str) -> Option<i32> {
    Some(match id {
        "scr.confuse" => k::S_CONFUSE,
        "scr.enchant_armor" => k::S_ARMOR,
        "scr.enchant_weapon" => k::S_ENCH,
        "scr.remove" => k::S_REMOVE,
        "scr.remove.halu" => k::S_REMOVE,
        "scr.aggr" => k::S_AGGR,
        "scr.protect" => k::S_PROTECT,
        "scr.scare" => k::S_SCARE,
        "scr.create.none" => k::S_CREATE,
        "scr.food.none" => k::S_FDET,
        "scr.food" => k::S_FDET,
        "scr.map" => k::S_MAP,
        "scr.sleep" => k::S_SLEEP,
        "scr.hold" => k::S_HOLD,
        _ => return None,
    })
}

impl ItemsBelief {
    fn learn(&mut self, c: char, app: &str, kind: i32, known: &BTreeMap<char, Known>) {
        let class = self.classes.entry(c).or_default();
        if app.is_empty() || known[&c].contains_key(app) || class.known.contains_key(app) {
            return;
        }
        class.known.insert(app.into(), kind);
        class.narrow.remove(app);
        self.learned.push((c, app.into(), kind));
    }

    fn narrow(&mut self, c: char, app: &str, candidates: BTreeSet<i32>) {
        let class = self.classes.entry(c).or_default();
        let subset = class.narrow.get(app).map(|prev| {
            prev.intersection(&candidates)
                .copied()
                .collect::<BTreeSet<_>>()
        });
        class.narrow.insert(
            app.into(),
            subset.filter(|s| !s.is_empty()).unwrap_or(candidates),
        );
    }

    pub(super) fn resolve(
        &mut self,
        ids: &[&str],
        recs: &[Record],
        known: &BTreeMap<char, Known>,
        v: &PublicView,
        w: &mut World,
    ) {
        let Some(p) = self
            .pending
            .as_ref()
            .filter(|p| {
                p.letter.is_some()
                    && !p.app.is_empty()
                    && p.class.is_some_and(|c| CLASSES.contains(&c))
            })
            .cloned()
        else {
            return;
        };
        let c = p.class.unwrap();
        let app = p.app.as_str();
        if matches!(
            (p.cmd, c),
            ('q', '!') | ('r', '?') | ('z', '/') | ('P', '=')
        ) {
            self.classes.entry(c).or_default().tried.insert(app.into());
        }
        self.pending = None;
        if known[&c].contains_key(app) {
            return;
        }
        match (p.cmd, c) {
            ('q', '!') => {
                if let Some(k) = ids.iter().find_map(|id| potion(id)) {
                    self.learn(c, app, k, known);
                } else if ids
                    .iter()
                    .any(|id| matches!(*id, "pot.nothing" | "pot.nothing.halu"))
                {
                    self.narrow(c, app, BTreeSet::from([k::P_MFIND, k::P_TFIND]));
                } else if !v.standout.is_empty() {
                    self.learn(c, app, k::P_MFIND, known);
                }
            }
            ('r', '?') => {
                if let Some(k) = ids.iter().find_map(|id| scroll(id)) {
                    self.learn(c, app, k, known);
                } else if ids.contains(&"scr.loss") {
                    let mut support = BTreeSet::from([k::S_HOLD]);
                    if !p.weapon {
                        support.insert(k::S_ENCH);
                    }
                    if !p.armor {
                        support.insert(k::S_PROTECT);
                    }
                    if support.len() == 1 {
                        self.learn(c, app, k::S_HOLD, known);
                    } else {
                        self.narrow(c, app, support);
                    }
                } else if !ids.contains(&"scr.identify")
                    && p.pos.is_some_and(|pos| chebyshev(pos, w.me.pos) > 1)
                {
                    self.learn(c, app, k::S_TELEP, known);
                }
            }
            ('z', '/') => {
                // One observation only. A surviving threat does not identify
                // the wand and does not rule out its use in another fight.
                if w.pause_window()
                    && p.pos == Some(w.me.pos)
                    && let Some(letter) = p.letter
                {
                    w.extra.set("last_zap_letter", letter.to_string());
                }
                // Keep this cue independent of the general one-turn pause.
                // It records our own input, never an item's hidden identity.
                if (w.amulet || w.depth >= k::AMULETLEVEL)
                    && p.pos == Some(w.me.pos)
                    && let Some(letter) = p.letter
                {
                    w.extra.set("last_zap", letter.to_string());
                }
                if ids.contains(&"zap.drain.none") || ids.contains(&"zap.drain.weak") {
                    self.learn(c, app, k::WS_DRAIN, known);
                } else if !ids.contains(&"zap.nothing") {
                    let hurt = recs
                        .iter()
                        .any(|r| r.id == "hit" && matches!(arg(r, "ee"), None | Some(Arg::None)));
                    let halved =
                        p.hp.is_some_and(|n| n >= 2 && v.status.hp == n / 2 && !hurt);
                    let support = (0..k::STICKS.len() as i32)
                        .filter(|n| {
                            !matches!(
                                *n,
                                k::WS_LIGHT
                                    | k::WS_MISSILE
                                    | k::WS_ELECT
                                    | k::WS_FIRE
                                    | k::WS_COLD
                                    | k::WS_DRAIN
                            )
                        })
                        .collect::<BTreeSet<_>>();
                    if halved {
                        self.learn(c, app, k::WS_DRAIN, known);
                    } else {
                        self.narrow(c, app, support);
                    }
                }
            }
            _ => {}
        }
    }
    pub(super) fn curses(&mut self, ids: &[&str]) {
        let mark = |map: &mut BTreeMap<char, (ItemKey, bool)>, line: Option<&InvLine>, v| {
            if let Some(l) = line {
                map.insert(l.letter, (key(l), v));
            }
        };
        let worn = |kind: &str| self.inv.iter().rev().find(|l| l.in_use == kind);
        if ids.contains(&"cursed") {
            let l = match self.cmd {
                Some('T') => worn("armor"),
                Some('w') => worn("weapon"),
                Some('R' | 'd') => self
                    .answers
                    .iter()
                    .find_map(|c| {
                        self.inv
                            .iter()
                            .find(|l| l.letter == *c && !l.in_use.is_empty())
                    })
                    .or_else(|| {
                        let mut rings = self
                            .inv
                            .iter()
                            .filter(|l| matches!(l.in_use, "left" | "right"));
                        let one = rings.next();
                        if self.cmd == Some('R') && rings.next().is_none() {
                            one
                        } else {
                            None
                        }
                    }),
                _ => None,
            };
            mark(&mut self.cursed, l, true);
        }
        if ids
            .iter()
            .any(|id| matches!(*id, "scr.remove" | "scr.remove.halu"))
        {
            for l in &self.inv {
                if !l.in_use.is_empty() {
                    mark(&mut self.cursed, Some(l), false);
                }
            }
        }
        if ids.contains(&"scr.enchant_armor") {
            mark(&mut self.cursed, worn("armor"), false);
        }
        if ids.contains(&"scr.enchant_weapon") {
            mark(&mut self.cursed, worn("weapon"), false);
        }
        if ids.contains(&"scr.protect")
            && let Some(l) = worn("armor")
        {
            self.prot.insert(l.letter, key(l));
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::ai::cognition::test_support::frame;

    /// What an unknown oak wand is thought to be after a zap that took the hero from `before` to
    /// `after` hit points.
    fn zap(before: i32, after: i32, recs: &[Record]) -> ClassState {
        let mut b = ItemsBelief {
            pending: Some(Pending {
                cmd: 'z',
                letter: Some('j'),
                class: Some('/'),
                app: "oak".into(),
                hp: Some(before),
                ..Default::default()
            }),
            ..Default::default()
        };
        let ids: Vec<_> = recs.iter().map(|r| r.id).collect();
        let known = BTreeMap::from([('/', Known::new())]);
        let mut v = frame((9, 10));
        v.status.hp = after;
        let mut w = World {
            extra: Value::object(),
            ..Default::default()
        };
        b.resolve(&ids, recs, &known, &v, &mut w);
        b.classes.remove(&'/').unwrap()
    }

    #[test]
    fn halved_health_without_a_hit_means_drain_life() {
        let miss = [Record::new("miss").arg("ee", Arg::None)];
        assert_eq!(zap(11, 5, &[]).known["oak"], k::WS_DRAIN);
        assert_eq!(zap(11, 5, &miss).known["oak"], k::WS_DRAIN);
        assert!(!zap(11, 11, &miss).narrow["oak"].contains(&k::WS_DRAIN));
    }

    #[test]
    fn halved_health_with_a_hit_proves_nothing() {
        for (a, b) in [(11, 5), (54, 26), (20, 10)] {
            let c = zap(a, b, &[Record::new("hit").arg("ee", Arg::None)]);
            assert!(c.known.is_empty());
            assert!(c.narrow["oak"].len() > 1);
        }
    }

    #[test]
    fn a_drain_message_names_the_wand_and_an_empty_one_teaches_nothing() {
        for id in ["zap.drain.weak", "zap.drain.none"] {
            assert_eq!(
                zap(9, 8, &[Record::new(id), Record::new("hit")]).known["oak"],
                k::WS_DRAIN
            );
        }
        let empty = zap(8, 4, &[Record::new("zap.nothing"), Record::new("bolt.hit")]);
        assert!(empty.known.is_empty() && empty.narrow.is_empty());
        let outgoing = Record::new("hit").arg("ee", Record::new("monster"));
        assert_eq!(
            zap(11, 5, &[outgoing, Record::new("bolt.byyou")]).known["oak"],
            k::WS_DRAIN
        );
        assert!(!zap(10, 10, &[]).narrow["oak"].contains(&k::WS_DRAIN));
    }
}
