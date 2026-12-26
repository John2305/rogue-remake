//! How much food is left in the stomach: a range, because rings use it up at random.
use super::*;

impl SelfState {
    pub(super) fn food(&mut self, v: &PublicView, recs: &[Record], dt_lo: i32, dt_hi: i32) {
        let (mut lo, mut hi) = (self.food_lo, self.food_hi);
        let mut c_hi = 0;
        if dt_hi != 0 {
            let mut c_lo = 1 - i32::from(self.amulet);
            c_hi = c_lo;
            for ring in &self.rings {
                let costs = match ring {
                    Some(0 | 1 | 2 | 12 | 13) => (1, 1),
                    Some(3 | 4 | 7 | 8) => (0, 1),
                    Some(5 | 6 | 11) => (0, 0),
                    Some(9) => (2, 2),
                    Some(10) => (-1, 0),
                    _ => (0, 0),
                };
                c_lo += costs.0;
                c_hi += costs.1;
            }
            if matches!(self.cmd, Some('P' | 'R')) {
                c_hi += 2;
                c_lo -= 2;
            }
            if v.status.hunger == "Faint" || hi <= 0 {
                c_lo = c_lo.min(1);
                c_hi = c_hi.max(1);
            }
            c_hi = c_hi.max(1);
            lo -= c_hi * dt_hi;
            hi -= c_lo * if c_lo < 0 { dt_hi } else { (dt_lo - 1).max(0) };
        }
        for _ in recs
            .iter()
            .filter(|r| r.id.starts_with("eat.") && r.id != "eat.inedible")
        {
            lo = (self.food_lo.max(0) + 1100).min(2000) - c_hi * dt_hi;
            hi = (hi.max(0) + 1499).min(2000);
        }
        let hunger = v.status.hunger.as_str();
        match hunger {
            "" => lo = lo.max(297),
            "Hungry" => {
                lo = lo.max(147);
                hi = hi.min(299);
            }
            "Weak" => {
                lo = lo.max(-851);
                hi = hi.min(149);
            }
            "Faint" => hi = hi.min(0),
            _ => {}
        }
        lo = lo.max(-900);
        hi = hi.max(lo);
        self.food_lo = v.hunger_left.unwrap_or(lo);
        self.food_hi = v.hunger_left.unwrap_or(hi);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::ai::cognition::test_support::frame;

    fn state(n: i32) -> SelfState {
        let mut s = SelfState::new();
        s.food_lo = n;
        s.food_hi = n;
        s
    }

    #[test]
    fn a_turn_costs_one_food_and_a_free_command_costs_none() {
        let mut s = state(1103);
        s.note_keys("T", "command");
        for id in ["takeoff.none", "cursed"] {
            s.food(&frame((8, 8)), &[Record::new(id)], 0, 0);
            assert_eq!((s.food_lo, s.food_hi), (1103, 1103));
        }
        s.note_keys("s", "command");
        // The upper bound allows for a turn that has not been charged yet.
        s.food(&frame((8, 8)), &[], 1, 1);
        assert_eq!((s.food_lo, s.food_hi), (1102, 1103));
    }

    #[test]
    fn a_meal_never_fills_the_stomach_beyond_its_limit() {
        for (rings, amulet) in [
            (vec![Some(10), Some(10)], false),
            (vec![Some(10)], true),
            (vec![], false),
        ] {
            let mut s = state(1983);
            s.rings = rings;
            s.amulet = amulet;
            s.food(&frame((8, 8)), &[Record::new("eat.fruit")], 1, 1);
            assert_eq!((s.food_lo, s.food_hi), (1999, 2000));
        }
    }
}
