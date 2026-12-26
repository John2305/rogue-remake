//! Which rings to wear: what they do against the food they cost.
use super::*;
mod budget;
fn name(k: Option<i32>, default: &str) -> &str {
    k.filter(|n| matches!(n, 0 | 1 | 2 | 7 | 8 | 9 | 10 | 12 | 13))
        .map(|i| k::kind_name('=', Some(i)))
        .unwrap_or(default)
}
impl Strategy {
    pub(in crate::ai::strategy) fn ring_score(&self, w: &World, i: &PackItem) -> f64 {
        let Some(k) = i.which else { return 0. };
        if matches!(k, 3 | 4 | 5 | 6 | 11) || i.cursed == Some(true) {
            return 0.;
        }
        let p = i.arm.unwrap_or(0);
        if matches!(k, 0 | 1 | 7 | 8) && p <= 0 {
            return 0.;
        }
        let me = &w.me;
        match k {
            12 if !i.in_use.is_empty() && w.depth >= self.params.stealth_depth - 1
                || w.depth >= 13
                || w.amulet =>
            {
                100.
            }
            0 => f64::from(90 + p),
            9 if me.lvl <= 11 || w.depth >= 22 => {
                if me.hp < me.max_hp {
                    80.
                } else if !i.in_use.is_empty() {
                    10.
                } else {
                    0.
                }
            }
            7 | 8 => f64::from(60 + p),
            1 => {
                let base = me.strength
                    - if matches!(i.in_use.as_str(), "left" | "right") {
                        p
                    } else {
                        0
                    };
                let (a, b) = (k::str_value(base), k::str_value(base + p));
                if b.0 > a.0 || b.1 > a.1 {
                    f64::from(60 + p)
                } else {
                    0.
                }
            }
            13 if (9..=18).contains(&w.depth) && me.armor.is_some() => 40.,
            2 if (3..=12).contains(&w.depth) => 30.,
            10 => 20.,
            _ => 0.,
        }
    }
    pub(super) fn ring_value(&self, k: Option<i32>, cursed: Option<bool>, arm: Option<i32>) -> i32 {
        let Some(k) = k else { return 0 };
        if matches!(k, 3 | 4 | 5 | 6 | 11)
            || cursed == Some(true)
            || matches!(k, 0 | 1 | 7 | 8) && arm.unwrap_or(0) <= 0
        {
            return 0;
        }
        match k {
            12 => 30,
            0 => 25,
            9 => 20,
            _ => 10,
        }
    }
    fn wanted_rings<'w>(&self, w: &'w World) -> Vec<&'w PackItem> {
        let reserve = self.food_reserve(w);
        let mut c: Vec<_> = w
            .pack
            .iter()
            .filter(|i| i.cls == '=')
            .map(|i| (self.ring_score(w, i), i))
            .collect();
        c.sort_by(|(a, i), (b, j)| b.total_cmp(a).then(i.letter.cmp(&j.letter)));
        let mut out = vec![];
        let mut eaters = 0;
        let starving = matches!(w.me.hunger.as_str(), "Weak" | "Faint")
            && w.food_items().next().is_none()
            && !w.amulet;
        for (sc, i) in c {
            if sc <= 0. || out.len() >= 2 {
                continue;
            }
            if !self.ring_fits_return(w, i) {
                continue;
            }
            let eats = i.which != Some(10);
            if i.which == Some(12) {
                if !starving {
                    out.push(i);
                }
                continue;
            }
            let limit = if w.amulet || reserve >= self.params.ring_food_two {
                2
            } else if reserve >= self.params.ring_food_one {
                1
            } else {
                0
            };
            if eats && eaters >= limit {
                continue;
            }
            out.push(i);
            eaters += i32::from(eats);
        }
        out
    }
    fn ring_decision(&mut self, w: &World, i: &PackItem, on: bool) -> Decision {
        let id = if on { "ring.on" } else { "ring.off" };
        let key = name(i.which, "ring");
        let info = use_info(if on { "wear" } else { "takeoff" }, key);
        let intent = if on {
            Intent::PutOn {
                letter: i.letter,
                hand: if w.pack.iter().any(|x| x.cls == '=' && x.in_use == "left") {
                    'r'
                } else {
                    'l'
                },
            }
        } else {
            Intent::RemoveRing(if i.in_use == "left" { 'l' } else { 'r' })
        };
        dec(
            intent,
            th!(id,"it"=>item(i)),
            goal!("ring", i.letter),
            false,
            "equip",
            Some(info),
        )
    }
    pub(super) fn items_ring_upkeep(&mut self, w: &World) -> Option<Decision> {
        if self.delay_return_swap(w) {
            return None;
        }
        let wanted = self.wanted_rings(w);
        let worn: Vec<_> = w
            .pack
            .iter()
            .filter(|i| i.cls == '=' && matches!(i.in_use.as_str(), "left" | "right"))
            .collect();
        if let Some(i) = worn
            .iter()
            .copied()
            .find(|i| i.cursed != Some(true) && !wanted.iter().any(|x| x.letter == i.letter))
        {
            return Some(self.ring_decision(w, i, false));
        }
        if worn.len() < 2 {
            if let Some(i) = wanted
                .into_iter()
                .find(|x| !worn.iter().any(|i| i.letter == x.letter))
            {
                return Some(self.ring_decision(w, i, true));
            }
        }
        None
    }
}
