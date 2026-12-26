//! Crossing a door can wake monsters beyond our current sight.
//! Levitation and stealth help only when nothing is already in pursuit.
use super::*;

fn quiet(w: &World) -> bool {
    let me = &w.me;
    (w.depth >= 17 || w.amulet)
        && me.hp > 0
        && me.frozen.unwrap_or(0) <= 0
        && me.stuck_trap.unwrap_or(0) <= 0
        && ![me.blind, me.halluc, me.held, me.confused].contains(&Some(true))
        && !w
            .events
            .iter()
            .any(|e| matches!(e.as_str(), "hit" | "miss" | "gaze" | "killed"))
        && w.extra
            .get("unseen_attack")
            .and_then(|a| a.get("turn"))
            .is_none()
}

impl Strategy {
    // Only on the way up with the amulet.
    pub(in crate::ai::strategy) fn late_lift(w: &World) -> bool {
        w.amulet && w.depth >= 17
    }

    pub(in crate::ai::strategy) fn float_at_door(
        &mut self,
        w: &World,
        d: &Decision,
    ) -> Option<Decision> {
        let Intent::Step(dir) = d.intent else {
            return None;
        };
        let me = &w.me;
        if !Self::late_lift(w)
            || self.stage != 0
            || w.stairs.is_some()
            || me.levit == Some(true)
            || self.kit_wearing_stealth(w)
            || matches!(me.hunger.as_str(), "Weak" | "Faint")
            || !quiet(w)
            || w.map.ground.get(idx(me.pos)) != Some(&'#')
            || (w.map.stairs_known
                || me.hasted == Some(true)
                || w.monsters.iter().any(|m| m.visible))
        {
            return None;
        }
        let next = nav::ring_cell(nav::step(me.pos, dir)?)?;
        if w.map.ground[next] != '+'
            || w.map.stood[next] != 0
            || w.items.iter().any(|i| i.cls == k::AMULET)
            || w.monsters.iter().any(|m| {
                idx(m.pos) == next
                    || (m.awake != Some(false)
                        && m.held != Some(true)
                        && nav::chebyshev(m.pos, me.pos) <= 7)
            })
        {
            return None;
        }
        let i = find(w, '!', &[k::P_LEVIT])?;
        if i.known != Some(true) || self.blacklist.contains(&goal!("quaff", i.letter)) {
            return None;
        }
        Some(self.quaff(i, "quaff.threshold", Value::object()))
    }

    /// Try routing around an unconfirmed contact instead of waking it.
    /// Use a temporary view so the tracker still records any movement,
    /// gaze or attack. The caller stops trying this when progress stalls.
    pub(in crate::ai::strategy) fn quiet_contacts(&mut self, w: &World) -> Option<World> {
        if !Self::late_lift(w)
            || w.me.levit != Some(true)
            || w.monsters.is_empty()
            || !quiet(w)
            || w.monsters.iter().any(|m| {
                (m.awake == Some(true) || m.targets_me == Some(true))
                    && nav::chebyshev(m.pos, w.me.pos) <= 4
            })
        {
            return None;
        }
        let unconfirmed = |m: &Mon| {
            m.visible
                && !m.disguised
                && m.awake.is_none()
                && m.targets_me != Some(true)
                && m.gazed != Some(true)
                && m.hasted != Some(true)
                && m.held != Some(true)
                && matches!(
                    m.kind,
                    Some('G' | 'U' | 'M' | 'T' | 'J' | 'D' | 'Y' | 'V' | 'W')
                )
                && nav::chebyshev(m.pos, w.me.pos) <= 2
        };
        if !w.monsters.iter().any(unconfirmed) {
            return None;
        }
        let mut view = w.clone();
        for m in &mut view.monsters {
            if unconfirmed(m) {
                m.awake = Some(false);
            }
        }
        Some(view)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::rc::Rc;

    /// On the way home in a passage, about to step through a door, with a known levitation potion.
    fn door() -> (World, Decision) {
        let mut w = World {
            depth: 20,
            amulet: true,
            ..World::default()
        };
        w.me.pos = (8, 11);
        w.me.hp = 42;
        let map = Rc::make_mut(&mut w.map);
        map.ground[idx((8, 11))] = '#';
        map.ground[idx((8, 12))] = '+';
        w.pack.push(PackItem {
            letter: 'a',
            cls: '!',
            count: 1,
            which: Some(k::P_LEVIT),
            known: Some(true),
            ..Default::default()
        });
        let d = dec(
            Intent::Step('l'),
            Thought::new("walk"),
            goal!("walk", (8, 12)),
            false,
            "walk",
            None,
        );
        (w, d)
    }

    #[test]
    fn levitation_before_a_door_needs_the_amulet_a_deep_level_and_a_known_potion() {
        let (mut w, d) = door();
        let mut s = Strategy::new();
        assert_eq!(s.float_at_door(&w, &d).unwrap().intent, Intent::Quaff('a'));
        w.amulet = false;
        assert!(s.float_at_door(&w, &d).is_none());
        w.amulet = true;
        w.depth = 16;
        assert!(s.float_at_door(&w, &d).is_none());
        w.depth = 24;
        w.pack[0].known = None;
        assert!(s.float_at_door(&w, &d).is_none());
        w.pack[0].known = Some(true);
        assert!(s.float_at_door(&w, &d).is_some());
        w.monsters.push(Mon {
            kind: Some('G'),
            pos: (8, 13),
            visible: true,
            ..Default::default()
        });
        assert!(s.float_at_door(&w, &d).is_none());
    }

    #[test]
    fn levitation_is_only_for_a_new_door_while_the_stairs_are_unknown() {
        let (mut w, d) = door();
        let mut s = Strategy::new();
        assert!(s.float_at_door(&w, &d).is_some());
        Rc::make_mut(&mut w.map).stood[idx((8, 12))] = 1;
        assert!(s.float_at_door(&w, &d).is_none());
        Rc::make_mut(&mut w.map).stood[idx((8, 12))] = 0;
        w.stairs = Some((10, 16));
        assert!(s.float_at_door(&w, &d).is_none());
        w.stairs = None;
        w.pack[0].which = None;
        assert!(s.float_at_door(&w, &d).is_none());
        w.pack[0].which = Some(k::P_LEVIT);
        // Something awake close behind.
        w.monsters.push(Mon {
            awake: Some(true),
            pos: (8, 9),
            ..Default::default()
        });
        assert!(s.float_at_door(&w, &d).is_none());
    }

    #[test]
    fn a_levitating_hero_treats_an_unconfirmed_foe_as_asleep_but_never_a_pursuer() {
        let (mut w, _) = door();
        w.monsters.push(Mon {
            kind: Some('M'),
            pos: (8, 12),
            visible: true,
            ..Default::default()
        });
        let mut s = Strategy::new();
        assert!(s.quiet_contacts(&w).is_none());
        w.me.levit = Some(true);
        assert_eq!(s.quiet_contacts(&w).unwrap().monsters[0].awake, Some(false));
        assert_eq!(w.monsters[0].awake, None);
        w.events.push("gaze".into());
        assert!(s.quiet_contacts(&w).is_none());
        w.events.clear();
        w.monsters[0].awake = Some(true);
        assert!(s.quiet_contacts(&w).is_none());
        w.monsters[0].awake = None;
        w.monsters[0].targets_me = Some(true);
        assert!(s.quiet_contacts(&w).is_none());
    }
}
