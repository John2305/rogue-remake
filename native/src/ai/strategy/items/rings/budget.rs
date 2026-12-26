//! Food on the way up. Carrying the amulet removes the player's own
//! consumption. Rings still cost food and zero food is already dangerous.
use super::*;

fn worn(i: &PackItem) -> bool {
    i.cls == '=' && matches!(i.in_use.as_str(), "left" | "right")
}

// Expected cost in fifteenths of a ration point. No credit for slow
// digestion, and no assumptions about the identity of an unknown ring.
fn price(i: &PackItem) -> i64 {
    match i.which {
        Some(5 | 6 | 10 | 11) => 0,
        Some(4) => 3,
        Some(3 | 7 | 8) => 5,
        Some(0 | 1 | 2 | 12 | 13) => 15,
        _ => 30,
    }
}

fn funded(w: &World, cost: i64) -> bool {
    let rations: i64 = w.food_items().map(|i| i64::from(i.count.max(0))).sum();
    let stock = w.me.food.lo.max(0.) as i64 + 1100 * rations;
    // Allow one extra floor for detours, then a margin before fainting.
    let turns = (i64::from(w.depth.max(1)) + 1) * 280;
    cost == 0 || (stock - 100) * 15 >= turns * cost
}

impl Strategy {
    pub(super) fn delay_return_swap(&self, w: &World) -> bool {
        w.amulet
            && w.extra
                .get("unseen_attack")
                .and_then(|e| e.get("turn"))
                .and_then(Value::as_int)
                .is_some_and(|t| (0..=2).contains(&(i64::from(w.turn) - t)))
    }

    pub(in crate::ai::strategy) fn ring_fits_return(
        &self,
        w: &World,
        candidate: &PackItem,
    ) -> bool {
        if !w.amulet || price(candidate) == 0 {
            return true;
        }
        let other: i64 = w
            .pack
            .iter()
            .filter(|i| worn(i) && i.letter != candidate.letter)
            .map(price)
            .sum();
        !self.return_rings_off && funded(w, price(candidate) + other)
    }

    pub(in crate::ai::strategy) fn return_ring_budget(&mut self, w: &World) -> Option<Decision> {
        if !self.return_rings_off && !funded(w, w.pack.iter().filter(|i| worn(i)).map(price).sum())
        {
            self.return_rings_off = true;
        }
        if !self.return_rings_off || w.stairs == Some(w.me.pos) {
            return None;
        }
        // Eating and escaping immediate contact have priority over a swap.
        if w.me.hunger == "Faint"
            || self.delay_return_swap(w)
            || w.monsters.iter().any(|m| {
                m.awake != Some(false)
                    && nav::chebyshev(m.pos, w.me.pos) <= if m.flies() { 2 } else { 1 }
            })
        {
            return None;
        }
        let ring = w
            .pack
            .iter()
            .filter(|i| {
                worn(i)
                    && price(i) > 0
                    && i.cursed != Some(true)
                    && !self.blacklist.contains(&goal!("ring", i.letter))
            })
            .max_by_key(|i| price(i))?;
        Some(self.ring_decision(w, ring, false))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn ring(letter: char, hand: &str, which: i32) -> PackItem {
        PackItem {
            letter,
            cls: '=',
            which: Some(which),
            count: 1,
            in_use: hand.into(),
            known: Some(true),
            ..Default::default()
        }
    }
    #[test]
    fn rings_the_food_cannot_pay_for_come_off_for_the_whole_way_home() {
        let mut p = Strategy::new();
        let mut w = World {
            amulet: true,
            depth: 26,
            extra: Value::object(),
            ..World::default()
        };
        w.pack = vec![
            ring('a', "left", 12),
            ring('b', "right", 9),
            ring('c', "", 3),
        ];
        w.turn = 50;
        w.extra.set(
            "unseen_attack",
            Value::fields([("turn", 50.into()), ("n", 1.into())]),
        );
        assert!(p.return_ring_budget(&w).is_none());
        w.turn += 3;
        assert!(matches!(
            p.return_ring_budget(&w).unwrap().intent,
            Intent::RemoveRing('r')
        ));
        w.pack[1].in_use.clear();
        assert!(matches!(
            p.return_ring_budget(&w).unwrap().intent,
            Intent::RemoveRing('l')
        ));
        w.pack[0].in_use.clear();
        w.depth = 1;
        w.me.food.lo = 9999.;
        assert!(!p.ring_fits_return(&w, &w.pack[0]));
        assert!(p.wanted_rings(&w).is_empty());
        assert!(p.ring_fits_return(&w, &ring('d', "", 10)));
        w.amulet = false;
        assert!(p.ring_fits_return(&w, &w.pack[0]));
    }
    #[test]
    fn slow_digestion_is_free_and_a_cursed_ring_is_not_tried_again() {
        let mut w = World {
            depth: 1,
            amulet: true,
            extra: Value::object(),
            ..World::default()
        };
        w.pack = vec![ring('a', "left", 10), ring('b', "right", 12)];
        let mut p = Strategy::new();
        w.me.food.lo = 680.;
        assert!(p.ring_fits_return(&w, &w.pack[1]));
        assert!(!p.ring_fits_return(&w, &ring('c', "", 7)));
        assert!(p.return_ring_budget(&w).is_none() && !p.return_rings_off);
        w.me.food.lo = 1.;
        w.pack[1].cursed = Some(true);
        assert!(p.return_ring_budget(&w).is_none() && p.return_rings_off);
    }
}
