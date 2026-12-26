//! Immediate survival when the usual lower bound on a duel gain is out of reach.
use super::*;

fn lethal(damage: &[f64], hp: i32) -> f64 {
    damage
        .iter()
        .skip(hp.max(0) as usize)
        .sum::<f64>()
        .clamp(0., 1.)
}

fn after_healing(me: &Fighter, max_hp: i32, damage: &[f64], sides: i32) -> f64 {
    // Use the full roll distribution. Ignore a possible maximum HP bonus.
    k::dice_dist(me.lvl, sides)
        .into_iter()
        .enumerate()
        .map(|(amount, p)| p * lethal(damage, max_hp.min(me.hp + amount as i32)))
        .sum()
}

impl Strategy {
    /// Compare the next reply only when the other plans have left us
    /// attacking. Keep any chance of a free blow, even a tentative one.
    pub(in crate::ai::strategy) fn before_blow(
        &mut self,
        w: &World,
        d: &Decision,
    ) -> Option<Decision> {
        let Intent::Attack { dir, target } = d.intent else {
            return None;
        };
        let me = &w.me;
        if (!w.amulet && w.depth < 17)
            || me.hp <= 0
            || me.hp * 2 > me.max_hp
            || !(1..=21).contains(&me.lvl)
            || [me.hasted, me.can_confuse, me.confused, me.blind, me.halluc].contains(&Some(true))
            || me.frozen.unwrap_or(0) > 0
            || me.hunger == "Faint"
            || Self::bow_in_hand(w)
            || w.stairs == Some(me.pos)
            || d.thought.id == "hitrun.maybe_hit"
        {
            return None;
        }
        let m = w.monsters.iter().find(|m| {
            m.visible
                && !m.disguised
                && m.awake == Some(true)
                && target.is_none_or(|id| id == m.ident)
                && nav::chebyshev(m.pos, me.pos) == 1
                && nav::dir_key(me.pos, m.pos) == Some(dir)
        })?;
        if !matches!(m.kind, Some('G' | 'J' | 'U' | 'T' | 'D' | 'M' | 'Y' | 'X'))
            || [m.slowed, m.held, m.confused, m.hasted].contains(&Some(true))
            || m.acts_next == Some(false)
            || self.apparent_turn(w, m) == Some(false)
            || !(1. <= m.hp.lo && m.hp.lo <= m.hp.mean && m.hp.mean <= m.hp.hi)
            || w.monsters.iter().any(|a| {
                a.ident != m.ident && a.awake != Some(false) && nav::chebyshev(a.pos, me.pos) <= 2
            })
        {
            return None;
        }
        let dose = [
            (k::P_XHEAL, 8, "potion.xheal"),
            (k::P_HEALING, 4, "potion.heal"),
        ];
        let (i, sides) = dose.into_iter().find_map(|(kind, sides, name)| {
            let i = find(w, '!', &[kind])?;
            (!self.blacklist.contains(&goal!("quaff", i.letter))
                && !self.blacklist.contains(&goal!("rescue", name)))
            .then_some((i, sides))
        })?;
        let f = self.fighter(w);
        let foe = self.foe(m);
        let reply = k::foe_round(&f, &foe);
        let risk = lethal(&reply, me.hp);
        if risk < 0.45 {
            return None;
        }
        // Give the attack the benefit of the low end of the tracked HP
        // interval. A potion must beat even this optimistic alternative.
        let (_, mine) = k::my_round(&f, &foe);
        let finish = lethal(&mine, m.hp.lo.ceil() as i32);
        if finish > 0.20
            || risk * (1. - finish) - after_healing(&f, me.max_hp, &reply, sides) < 0.18
        {
            return None;
        }
        Some(self.quaff(
            i,
            "quaff.survive",
            fields!("hp"=>me.hp,"max"=>me.max_hp,"m"=>m.kind),
        ))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::ai::model::Est;

    /// An ogre next to a badly hurt hero who carries one drink, `g`.
    fn contact() -> World {
        let mut w = World::default();
        w.depth = 20;
        w.me.pos = (9, 43);
        w.me.hp = 12;
        w.me.max_hp = 61;
        w.me.ac = 9;
        w.me.lvl = 9;
        w.me.strength = 16;
        w.me.w_dmg = "2x4".into();
        w.me.w_hplus = 2;
        w.me.w_dplus = 1;
        let m = Mon {
            ident: 1,
            kind: Some('U'),
            letter: 'U',
            visible: true,
            awake: Some(true),
            pos: (8, 42),
            lvl: 7,
            ac: -2,
            dmg: "1x9/1x9/2x9".into(),
            hp: Est {
                lo: 20.,
                mean: 35.,
                hi: 42.,
            },
            ..Default::default()
        };
        let i = PackItem {
            letter: 'g',
            cls: '!',
            count: 1,
            ..Default::default()
        };
        w.monsters.push(m);
        w.pack.push(i);
        w
    }

    #[test]
    fn a_known_healing_potion_replaces_a_hopeless_blow_before_a_likely_lethal_reply() {
        let mut w = contact();
        let mut s = Strategy::new();
        let mut d = dec(
            Intent::Attack {
                dir: 'y',
                target: Some(1),
            },
            Thought::new("fight"),
            goal!("mon", 1),
            false,
            "fight",
            None,
        );
        assert!(s.before_blow(&w, &d).is_none());
        w.pack[0].which = Some(k::P_HEALING);
        let chosen = s.before_blow(&w, &d).unwrap();
        assert!(matches!(chosen.intent, Intent::Quaff('g')));
        assert_eq!(chosen.thought.id, "quaff.survive");
        w.depth = 16;
        assert!(s.before_blow(&w, &d).is_none());
        w.amulet = true;
        assert!(s.before_blow(&w, &d).is_some());
        w.monsters[0].hp.lo = 1.;
        assert!(s.before_blow(&w, &d).is_none());
        w.monsters[0].hp.lo = 20.;
        w.me.hasted = Some(true);
        assert!(s.before_blow(&w, &d).is_none());
        w.me.hasted = None;
        w.monsters[0].acts_next = Some(false);
        assert!(s.before_blow(&w, &d).is_none());
        w.monsters[0].acts_next = None;
        d.intent = Intent::Ascend;
        assert!(s.before_blow(&w, &d).is_none());
    }
}
