//! Which weapon and armour to wear, and when there is time to change.
use super::*;
pub(super) fn base(w: &World) -> Fighter {
    let mut f = w.me.fighter(Some(w.me.max_hp));
    if w.me
        .weapon
        .as_ref()
        .is_some_and(|i| i.which == Some(k::BOW))
    {
        f.dmg = k::PLAYER_FIST.into();
        f.hplus = 0;
        f.dplus = 0;
    }
    f
}
pub(super) fn weapon_fighter(
    w: &World,
    dmg: Option<&str>,
    hit: Option<i32>,
    damage: Option<i32>,
) -> Fighter {
    let ring = |k| {
        w.me.rings
            .iter()
            .filter(|r| r.which == Some(k))
            .map(|r| r.arm.unwrap_or(0))
            .sum::<i32>()
    };
    Fighter {
        dmg: dmg
            .filter(|s| !s.is_empty())
            .unwrap_or(k::PLAYER_FIST)
            .into(),
        hplus: hit.unwrap_or(0) + ring(7),
        dplus: damage.unwrap_or(0) + ring(8),
        ..base(w)
    }
}
pub(super) fn weapon(w: &World, i: &PackItem) -> Fighter {
    weapon_fighter(w, i.dmg.as_deref(), i.hplus, i.dplus)
}
pub(super) fn armor(w: &World, arm: Option<i32>) -> Fighter {
    Fighter {
        arm: arm.unwrap_or(k::PLAYER_BASE_ARM) - w.me.ring_ac,
        ..base(w)
    }
}
pub(super) fn score(w: &World, f: &Fighter) -> f64 {
    k::gear_score(f, w.depth.max(1))
}
pub(super) fn future(w: &World, f: &Fighter) -> f64 {
    k::gear_score(
        &Fighter {
            lvl: f.lvl + 3,
            hp: f.hp + 16,
            ..f.clone()
        },
        w.depth.max(1) + 4,
    )
}
impl Strategy {
    // Local win odds saturate against weak foes: on the upper levels a mace wins as surely as a
    // two-handed sword. So the newest player also compares equipment on a hero of level 8 facing
    // what lives on level 17. This is a preference for lasting improvements, never a probability
    // used in a fight.
    pub(super) fn investment(&self, w: &World, f: &Fighter) -> f64 {
        let local = score(w, f);
        if !w.handy || w.depth > 12 || w.amulet {
            return local;
        }
        let reference = Fighter {
            lvl: f.lvl.max(8),
            hp: f.hp.max(50),
            ..f.clone()
        };
        (2. * local + k::gear_score(&reference, 17)) / 3.
    }
    pub(super) fn can_uncurse(&self, w: &World, cls: char) -> bool {
        find(
            w,
            '?',
            &[if cls == ']' { k::S_ARMOR } else { k::S_ENCH }, k::S_REMOVE],
        )
        .is_some()
    }
    fn usable(&self, w: &World, it: &PackItem) -> bool {
        !it.in_use.is_empty() || it.cursed != Some(true) || self.can_uncurse(w, it.cls)
    }
    pub(super) fn best_weapon<'w>(&self, w: &'w World) -> Option<&'w PackItem> {
        self.rank_weapon(w, false)
    }
    pub(super) fn rank_weapon<'w>(&self, w: &'w World, fighting: bool) -> Option<&'w PackItem> {
        w.pack
            .iter()
            .filter(|i| {
                i.cls == ')'
                    && !matches!(i.which, Some(k::BOW | k::ARROW))
                    && i.dmg.as_ref().is_some_and(|s| !s.is_empty())
                    && self.usable(w, i)
            })
            .map(|i| {
                let f = weapon(w, i);
                (
                    if fighting {
                        score(w, &f)
                    } else {
                        self.investment(w, &f)
                    },
                    i,
                )
            })
            .max_by(|(a, x), (b, y)| {
                a.total_cmp(b)
                    .then_with(|| (x.in_use == "weapon").cmp(&(y.in_use == "weapon")))
                    .then_with(|| y.letter.cmp(&x.letter))
            })
            .map(|(_, i)| i)
    }
    pub(super) fn armor_score(&self, w: &World, it: &PackItem) -> f64 {
        let arm = it.arm;
        self.investment(w, &armor(w, arm))
    }
    pub(super) fn best_armor<'w>(&mut self, w: &'w World) -> Option<&'w PackItem> {
        let mut best: Option<(f64, &PackItem)> = None;
        for i in &w.pack {
            if i.cls != ']' || !self.usable(w, i) {
                continue;
            }
            let s = self.armor_score(w, i);
            if best.is_none_or(|(b, j)| {
                (s, i.in_use == "armor", std::cmp::Reverse(i.letter))
                    > (b, j.in_use == "armor", std::cmp::Reverse(j.letter))
            }) {
                best = Some((s, i));
            }
        }
        best.map(|(_, i)| i)
    }
    pub(super) fn better_armor(&mut self, w: &World) -> bool {
        let Some(a) = &w.me.armor else { return false };
        self.best_armor(w).is_some_and(|b| {
            b.letter != a.letter
                && self.armor_score(w, b)
                    > self.investment(w, &armor(w, a.arm)) + self.params.gear_margin
        })
    }
    pub(super) fn better_weapon(&self, w: &World) -> bool {
        let Some(a) = &w.me.weapon else { return false };
        self.best_weapon(w).is_some_and(|b| {
            b.letter != a.letter
                && self.investment(w, &weapon(w, b))
                    > self.investment(w, &base(w)) + self.params.gear_margin
        })
    }

    pub(super) fn wear_back(&mut self, w: &World, force: bool) -> Option<Decision> {
        if w.me.armor.is_some() {
            return None;
        }
        let ba = self.best_armor(w)?;
        for m in &w.monsters {
            if glyph(m) == 'A'
                && !m.disguised
                && (m.awake != Some(false) && nav::chebyshev(m.pos, w.me.pos) <= 10
                    || self.commit == Some(goal!("mon", m.ident)))
                && (!force || nav::chebyshev(m.pos, w.me.pos) <= 2)
            {
                return None;
            }
        }
        let plan = self.items.armor_plan.take();
        let th = if matches!(plan, Some(ArmorPlan::Rust)) {
            th!("rust.on","m"=>"A","arm"=>item(ba))
        } else {
            th!("equip.wear","arm"=>item(ba),"a"=>10-w.me.ac,"b"=>10-ba.arm.map(|a|a-w.me.ring_ac).unwrap_or(10))
        };
        let info = use_info("wear", &item(ba));
        Some(dec(
            Intent::Wear(ba.letter),
            th,
            goal!("wear", ba.letter),
            false,
            "equip",
            Some(info),
        ))
    }
    pub(super) fn equip_upkeep(&mut self, w: &World, t: &Tree) -> Option<Decision> {
        if let Some(d) = self.wear_back(w, false) {
            return Some(d);
        }
        if let Some(old) =
            w.me.armor
                .as_ref()
                .filter(|i| i.cursed != Some(true) && safe(w, t, self.params.safe_radius, false))
        {
            if let Some(ba) = self.best_armor(w).filter(|i| i.letter != old.letter) {
                let cur = self.investment(w, &armor(w, old.arm));
                let new = self.armor_score(w, ba);
                if new > cur + self.params.gear_margin {
                    self.items.armor_plan = Some(ArmorPlan::Swap);
                    let info = use_info("takeoff", &item(old));
                    return Some(dec(
                        Intent::TakeOff,
                        th!("equip.takeoff","arm"=>item(ba),"old"=>item(old)),
                        goal!("armor", "swap", ba.letter),
                        false,
                        "equip",
                        Some(info),
                    ));
                }
            }
        }
        let wp = w.me.weapon.as_ref();
        if wp.is_some_and(|i| i.which == Some(k::BOW) || i.cursed == Some(true)) {
            return None;
        }
        let bw = self.best_weapon(w)?;
        if wp.is_some_and(|p| p.letter == bw.letter) {
            return None;
        }
        let mut f = base(w);
        if wp.is_none() {
            f.dmg = k::PLAYER_FIST.into();
            f.hplus = 0;
            f.dplus = 0;
        }
        let cur = self.investment(w, &f);
        let new = self.investment(w, &weapon(w, bw));
        let g = goal!("arm", bw.letter);
        if new <= cur + self.params.gear_margin || self.blacklist.contains(&g) {
            return None;
        }
        let info = use_info("wield", &item(bw));
        Some(dec(
            Intent::Wield(bw.letter),
            th!("equip.wield","wp"=>item(bw),"oldw"=>wp.map(item).unwrap_or_else(||")mace".into()),"p0"=>Self::pct(cur),"p1"=>Self::pct(new)),
            g,
            false,
            "equip",
            Some(info),
        ))
    }
    pub(super) fn rust_huntable(&self, w: &World, m: &Mon) -> bool {
        if w.me.rust_safe == Some(true) {
            return true;
        }
        w.me.armor.as_ref().is_some_and(|a| a.cursed != Some(true))
            && self.items.rust_off.get(&m.ident).copied().unwrap_or(0) < self.params.rust_max_off
            && !w.monsters.iter().any(|x| {
                x.awake != Some(false) && glyph(x) != 'A' && nav::chebyshev(x.pos, m.pos) <= 8
            })
    }
    pub fn items_rust_guard(&mut self, w: &World, t: &Tree, adjacent: &[&Mon]) -> Option<Decision> {
        let r = self.params.rust_see;
        let me = &w.me;
        if me.armor.is_none() && matches!(self.items.armor_plan, Some(ArmorPlan::Rust)) {
            let nearby = |m: &&Mon| m.awake != Some(false) && nav::chebyshev(m.pos, me.pos) <= r;
            let aq = w.monsters.iter().filter(nearby).any(|m| glyph(m) == 'A');
            let others: Vec<_> = w
                .monsters
                .iter()
                .filter(nearby)
                .filter(|m| glyph(m) != 'A' && m.targets_me != Some(false))
                .collect();
            if !others.is_empty() && !aq {
                let f = self.fighter(w);
                let foes = self
                    .order(w, &others)
                    .into_iter()
                    .map(Mon::foe)
                    .collect::<Vec<_>>();
                let p = k::duel(&f, &foes, DuelOptions::default()).p_win;
                let o = others
                    .into_iter()
                    .min_by_key(|m| nav::chebyshev(m.pos, me.pos))
                    .unwrap();
                if p < 0.8 && nav::chebyshev(o.pos, me.pos) >= 3 {
                    let ba = self.best_armor(w)?;
                    self.items.armor_plan = None;
                    let info = use_info("wear", &item(ba));
                    return Some(dec(
                        Intent::Wear(ba.letter),
                        th!("rust.redress","m"=>o.kind,"arm"=>item(ba)),
                        goal!("wear", ba.letter),
                        false,
                        "equip",
                        Some(info),
                    ));
                }
            }
            return None;
        }
        let arm = me.armor.as_ref()?;
        if me.rust_safe == Some(true) || arm.cursed == Some(true) {
            return None;
        }
        let a = w
            .monsters
            .iter()
            .filter(|m| {
                glyph(m) == 'A'
                    && !m.disguised
                    && (m.awake != Some(false)
                        && m.targets_me != Some(false)
                        && nav::chebyshev(m.pos, me.pos) <= r
                        || self.commit == Some(goal!("mon", m.ident))
                            && t.dist_to(idx(m.pos)).filter(|d| *d != 0).unwrap_or(99) <= 3
                        || adjacent.iter().any(|x| x.ident == m.ident))
            })
            .min_by_key(|m| (nav::chebyshev(m.pos, me.pos), m.ident))?;
        let g = goal!("armor", "rust", a.ident);
        if self.items.rust_off.get(&a.ident).copied().unwrap_or(0) >= self.params.rust_max_off
            || self.blacklist.contains(&g)
        {
            return None;
        }
        let others: Vec<_> = w
            .monsters
            .iter()
            .filter(|m| {
                glyph(m) != 'A'
                    && m.awake != Some(false)
                    && m.targets_me != Some(false)
                    && nav::chebyshev(m.pos, me.pos) <= 8
            })
            .collect();
        if !others.is_empty() {
            let mut f = self.fighter(w);
            f.arm = k::PLAYER_BASE_ARM - me.ring_ac;
            let foes = self
                .order(w, &others)
                .into_iter()
                .map(Mon::foe)
                .collect::<Vec<_>>();
            if k::duel(&f, &foes, DuelOptions::default()).p_win < self.params.rust_others_ok {
                return None;
            }
        }
        *self.items.rust_off.entry(a.ident).or_default() += 1;
        self.items.armor_plan = Some(ArmorPlan::Rust);
        let info = use_info("takeoff", &item(arm));
        Some(dec(
            Intent::TakeOff,
            th!("rust.off","m"=>a.kind),
            g,
            false,
            "rust",
            Some(info),
        ))
    }
}
