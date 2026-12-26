//! When to eat: as late as is safe, because a meal fills the stomach to a fixed limit.
use super::*;

impl Strategy {
    /// Turns the food in the stomach and in the pack will last.
    pub fn food_reserve(&self, w: &World) -> i32 {
        let rations: i32 = w.food_items().map(|it| it.count).sum();
        (w.me.food.lo.max(0.) + f64::from(rations * self.params.ration_turns)) as i32
    }
    /// Put the meal off? The caller has made sure there is a ration in the pack.
    pub(super) fn defer_meal(&self, w: &World, stage: i32) -> bool {
        let m = &w.me;
        if w.amulet
            || !(1..=12).contains(&w.depth)
            || m.mon_plus4 != Some(true)
            || stage > 0
            || [m.held, m.blind, m.halluc, m.confused].contains(&Some(true))
        {
            return false;
        }
        if m.hunger == "Hungry" {
            return true;
        }
        if m.hunger != "Weak" || m.food.lo < -48. {
            return false;
        }
        if m.food.lo > 30. {
            return true;
        }
        // Never rely on the true countdown. Random ring consumption, missed
        // observations or a newly seen threat can make a wait unsafe.
        m.food.hi - m.food.lo <= 18.
            && m.rings.is_empty()
            && m.max_hp > 0
            && 4 * m.hp >= 3 * m.max_hp
            && w.extra.get("unseen_attack").is_none()
            && w.extra.get("melee_contact").is_none()
            && !w
                .monsters
                .iter()
                .any(|e| e.visible || nav::chebyshev(e.pos, m.pos) <= 12)
            && !self.blacklist.contains(&Goal::at("rest", m.pos))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_meal_waits_until_the_hero_is_weak_but_not_near_fainting_or_in_danger() {
        let mut w = World::default();
        w.depth = 4;
        w.me.pos = (5, 7);
        w.me.hp = 30;
        w.me.max_hp = 30;
        w.me.mon_plus4 = Some(true);
        w.me.hunger = "Hungry".into();
        let s = Strategy::new();
        assert!(s.defer_meal(&w, 0));
        w.me.hunger = "Weak".into();
        assert!(s.defer_meal(&w, 0));
        assert!(!s.defer_meal(&w, 1));
        w.me.food.hi = 80.;
        assert!(!s.defer_meal(&w, 0));
        w.me.food.hi = 0.;
        w.me.food.lo = -49.;
        assert!(!s.defer_meal(&w, 0));
        w.me.food.lo = 0.;
        w.monsters.push(Mon {
            pos: (5, 8),
            ..Mon::default()
        });
        assert!(!s.defer_meal(&w, 0));
        w.monsters.clear();
        w.me.hunger = "Faint".into();
        assert!(!s.defer_meal(&w, 0));
        w.me.hunger = "Hungry".into();
        w.me.mon_plus4 = Some(false);
        assert!(!s.defer_meal(&w, 0));
    }
}
