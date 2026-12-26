//! On the shallow levels time and food are worth more than hit points: a hero who is well enough
//! goes on instead of resting, as long as nothing is wrong.
use super::turn::Strategy;
use crate::ai::{
    knowledge as k,
    model::World,
    nav::{self, idx},
};

/// Searches on a level with nothing reachable left to explore that mean the hero is stuck.
const STUCK_SEARCHES: i32 = 30;
/// Turns on a level without finding the stairs that mean the hero is stuck.
const STUCK_TURNS: i32 = 800;
/// Least chance against a typical monster of this level and the next, at the current hit points.
const PRESS_ON_ODDS: f64 = 0.85;

#[derive(Clone, Default)]
pub struct State {
    depth: Option<i32>,
    arrived: i32,
    /// Out of food, or stuck on this level.
    trouble: bool,
}

impl Strategy {
    pub fn note_trouble(&mut self, w: &World) {
        let arriving = self.press_on.depth != Some(w.depth);
        if arriving {
            self.press_on.depth = Some(w.depth);
            self.press_on.arrived = w.turn;
        }
        self.press_on.trouble = !w.amulet && (out_of_food(w) || !arriving && self.stuck(w));
    }
    fn stuck(&self, w: &World) -> bool {
        if w.stairs.is_some() {
            return false;
        }
        if w.turn - self.press_on.arrived >= STUCK_TURNS {
            return true;
        }
        self.searched_at.values().sum::<i32>() >= STUCK_SEARCHES && {
            let frontier = w.map.frontiers();
            let dist = nav::dist_map(w.map.nav(), idx(w.me.pos), &[], &[], true);
            !frontier.iter().any(|f| dist.contains(f.0))
        }
    }

    /// True when the hero should go on although he is not fully healed.
    pub(super) fn press_on(&self, w: &World, stage: i32, ratio: f64, hunted: bool) -> bool {
        !hunted
            && !w.amulet
            && !self.press_on.trouble
            && w.depth <= self.params.press_on_depth
            && ratio >= self.params.press_on_hp
            && self.calm(w, stage)
            && k::gear_score(&self.fighter(w), w.depth.max(1)) >= PRESS_ON_ODDS
    }
    /// The hero walks and sees normally, no monster is in view and none that may be awake is near.
    fn calm(&self, w: &World, stage: i32) -> bool {
        let me = &w.me;
        stage < 2
            && me.blind != Some(true)
            && me.halluc != Some(true)
            && me.confused != Some(true)
            && me.held != Some(true)
            && !w.monsters.iter().any(|m| {
                m.visible
                    || (m.awake != Some(false)
                        && nav::chebyshev(m.pos, me.pos) <= self.params.safe_radius)
            })
    }
}

fn out_of_food(w: &World) -> bool {
    matches!(w.me.hunger.as_str(), "Hungry" | "Weak" | "Faint") && w.food_items().next().is_none()
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::ai::model::{Mon, PackItem};

    /// Level 2, nothing in view, a mace in hand.
    fn shallow(hp: i32) -> World {
        let mut w = World::default();
        w.depth = 2;
        w.me.pos = (9, 45);
        w.me.hp = hp;
        w.me.max_hp = 20;
        w.me.lvl = 3;
        w.me.strength = 16;
        w.me.max_str = 16;
        w.me.ac = 6;
        w.me.w_dmg = "2x4".into();
        w.me.w_hplus = 1;
        w.me.w_dplus = 1;
        w
    }

    fn goes_on(s: &Strategy, w: &World) -> bool {
        s.press_on(w, 0, f64::from(w.me.hp) / f64::from(w.me.max_hp), false)
    }

    #[test]
    fn goes_on_from_sixty_percent_of_the_hit_points() {
        let s = Strategy::new();
        assert!(goes_on(&s, &shallow(12)));
        assert!(!goes_on(&s, &shallow(11)));
    }

    #[test]
    fn rests_when_anything_is_wrong() {
        let s = Strategy::new();
        assert!(s.press_on(&shallow(14), 1, 0.7, false));
        assert!(!s.press_on(&shallow(14), 2, 0.7, false), "no progress");
        assert!(!s.press_on(&shallow(14), 0, 0.7, true), "a pursuer");
        let mut w = shallow(14);
        w.me.blind = Some(true);
        assert!(!goes_on(&s, &w));
        let mut w = shallow(14);
        w.amulet = true;
        assert!(!goes_on(&s, &w));
        // asleep in view, or out of view and perhaps awake
        for (visible, awake, rests) in [
            (true, Some(false), true),
            (false, None, true),
            (false, Some(false), false),
        ] {
            let mut w = shallow(14);
            let pos = (9, 40);
            w.monsters.push(Mon {
                letter: 'K',
                pos,
                visible,
                awake,
                ..Mon::default()
            });
            assert_eq!(goes_on(&s, &w), !rests);
        }
    }

    #[test]
    fn rests_when_a_typical_monster_here_is_not_beaten_often_enough() {
        let s = Strategy::new();
        let mut w = shallow(4);
        w.me.max_hp = 6;
        w.me.lvl = 1;
        w.me.w_dmg = "1x2".into();
        w.me.w_hplus = 0;
        w.me.w_dplus = 0;
        assert!(k::gear_score(&s.fighter(&w), 2) < PRESS_ON_ODDS);
        assert!(!goes_on(&s, &w));
    }

    #[test]
    fn below_level_ten_even_a_strong_hero_rests() {
        let s = Strategy::new();
        let mut w = shallow(210);
        w.me.max_hp = 300;
        w.me.lvl = 12;
        w.me.ac = 0;
        w.me.w_dmg = "6x6".into();
        w.depth = 10;
        assert!(goes_on(&s, &w));
        w.depth = 11;
        assert!(k::gear_score(&s.fighter(&w), 11) >= PRESS_ON_ODDS);
        assert!(!goes_on(&s, &w));
    }

    #[test]
    fn hunger_without_food_is_trouble() {
        let mut s = Strategy::new();
        let mut w = shallow(14);
        w.me.hunger = "Hungry".into();
        s.note_trouble(&w);
        assert!(!goes_on(&s, &w));
        w.pack.push(PackItem {
            letter: 'a',
            cls: k::FOOD,
            count: 1,
            ..PackItem::default()
        });
        s.note_trouble(&w);
        assert!(goes_on(&s, &w));
    }

    #[test]
    fn a_long_stay_without_finding_the_stairs_is_trouble_until_the_next_level() {
        let mut s = Strategy::new();
        let mut w = shallow(14);
        w.turn = 100;
        s.note_trouble(&w);
        w.turn += STUCK_TURNS - 1;
        s.note_trouble(&w);
        assert!(goes_on(&s, &w));
        w.turn += 1;
        s.note_trouble(&w);
        assert!(!goes_on(&s, &w));
        let mut found = w.clone();
        found.stairs = Some((3, 3));
        s.note_trouble(&found);
        assert!(goes_on(&s, &found));
        w.depth = 3;
        s.note_trouble(&w);
        assert!(goes_on(&s, &w));
    }

    #[test]
    fn many_searches_with_nothing_left_to_explore_are_trouble() {
        let mut s = Strategy::new();
        let w = shallow(14);
        s.note_trouble(&w);
        s.searched_at.insert(w.me.pos, STUCK_SEARCHES - 1);
        s.note_trouble(&w);
        assert!(goes_on(&s, &w));
        s.searched_at.insert((9, 46), 1);
        s.note_trouble(&w);
        assert!(!goes_on(&s, &w));
    }
}
