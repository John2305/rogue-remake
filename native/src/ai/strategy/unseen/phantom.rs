//! Choose between a directed attack and an escape after public melee contact.
use super::*;

/// Conditional logit, in tenths, for an anonymous melee attack after one
/// step. A pursuer that attacked twice usually stood beside both squares.
/// The coefficients were fitted offline on separate level-17 games.
/// Inputs are offsets, not dungeon coordinates. Only relative scores matter.
fn bearing_score(old: Pos, here: Pos, cell: Pos, repeated: bool) -> i32 {
    let walk = (here.0 - old.0, here.1 - old.1);
    let swing = (cell.0 - here.0, cell.1 - here.1);
    let (y, x) = ((cell.0 - old.0).abs(), (cell.1 - old.1).abs());
    let d = x.max(y);
    let axis = x == 0 || y == 0;
    let terms = [
        (d == 0, -23),
        (d == 1, 8),
        (d == 1 && repeated, 25),
        (swing == walk, 2),
        (swing.0 != 0 && swing.1 != 0, -1),
        (axis, -4),
        (axis && d == 1, 11),
        (x + y == 2 && d == 2, 8),
    ];
    terms
        .into_iter()
        .filter_map(|(active, n)| active.then_some(n))
        .sum()
}

pub(super) fn bearing_key(w: &World, choices: &[(bool, usize, usize, char)]) -> Option<char> {
    if w.extra.get("unseen_attack")?.get("turn")?.as_int()? != i64::from(w.turn) {
        return None;
    }
    let xy = w.extra.get("attack_origin")?.as_array()?;
    let old = (xy.first()?.as_int()? as i32, xy.get(1)?.as_int()? as i32);
    let here = w.me.pos;
    let repeated = truth(w.extra.get("attacked_before"));
    choices
        .iter()
        .filter_map(|&(_, _, order, key)| {
            let cell = nav::step(here, key)?;
            Some((-bearing_score(old, here, cell, repeated), order, key))
        })
        .min()
        .map(|v| v.2)
}

impl Strategy {
    pub(super) fn contact_cell(w: &World) -> Option<Pos> {
        let evidence = w.extra.get("melee_contact")?;
        if w.depth < 13
            || evidence.get("depth")?.as_int()? != i64::from(w.depth)
            || evidence.get("turn")?.as_int()? != i64::from(w.turn)
            || evidence.get("origin")? != &Value::from(w.me.pos)
        {
            return None;
        }
        let point = evidence.get("cell")?.as_array()?;
        let cell = (
            i32::try_from(point.first()?.as_int()?).ok()?,
            i32::try_from(point.get(1)?.as_int()?).ok()?,
        );
        (nav::adjacent(w.me.pos, cell) && w.mon_at(cell).is_none()).then_some(cell)
    }

    // A named enemy is not required to use a remedy. A directional wand,
    // however, needs a fresh collision, never just the guessed bearing.
    pub(super) fn unseen_rescue(&mut self, w: &World, attacked: bool) -> Option<Decision> {
        let m = &w.me;
        if !w.sound_window()
            || self.stage != 0
            || w.stairs.is_some()
            || m.max_hp <= 0
            || m.hp > 24
            || m.hp * 2 > m.max_hp
            || [m.blind, m.halluc, m.confused, m.held].contains(&Some(true))
        {
            return None;
        }
        let cell = Self::contact_cell(w);
        if cell.is_none() && !attacked {
            return None;
        }
        if m.max_hp - m.hp >= m.lvl * 2 {
            for kind in [k::P_HEALING, k::P_XHEAL] {
                if let Some(i) = item(w, '!', kind).filter(|i| i.known == Some(true) && i.count > 0)
                {
                    let goal = text_goal("quaff", i.letter);
                    if self.blacklist.contains(&goal) {
                        continue;
                    }
                    let info = use_info("quaff", k::POTIONS[kind as usize]);
                    return Some(dec(
                        Intent::Quaff(i.letter),
                        Thought::new("unseen.aid"),
                        goal,
                        false,
                        "unseen",
                        Some(info),
                    ));
                }
            }
        }
        if attacked
            && let Some(i) =
                item(w, '?', k::S_HOLD).filter(|i| i.known == Some(true) && i.count > 0)
            && !self.blacklist.contains(&text_goal("read", i.letter))
        {
            let info = use_info("read", "hold monster");
            return Some(dec(
                Intent::Read(i.letter),
                Thought::new("unseen.hold"),
                text_goal("read", i.letter),
                false,
                "unseen",
                Some(info),
            ));
        }
        let cell = cell?;
        let dir = nav::dir_key(m.pos, cell)?;
        for kind in [k::WS_TELAWAY, k::WS_POLYMORPH] {
            // A transformation can make the threat far worse.
            if kind == k::WS_POLYMORPH && m.hp > 16 {
                continue;
            }
            if let Some(i) = w.pack.iter().find(|i| {
                i.cls == '/'
                    && i.count > 0
                    && i.known == Some(true)
                    && i.which == Some(kind)
                    && i.arm.is_some_and(|n| n > 0)
            }) {
                let info = use_info("zap", k::STICKS[kind as usize]);
                return Some(dec(
                    Intent::Zap {
                        dir,
                        letter: i.letter,
                        target: None,
                    },
                    Thought::new("zap.contact"),
                    Goal::at("unseen", cell),
                    false,
                    "unseen",
                    Some(info),
                ));
            }
        }
        None
    }

    pub(super) fn note_exchange(&mut self, w: &World) {
        let last = self.unseen.exchange.take();
        if !w.sound_window()
            || [
                w.me.blind,
                w.me.held,
                w.me.confused,
                w.me.halluc,
                w.me.hasted,
            ]
            .contains(&Some(true))
            || truth(w.extra.get("heard_hold"))
        {
            return;
        }
        let Some(cell) = Self::contact_cell(w) else {
            return;
        };
        let prior = match last {
            Some((t, p, q, n)) if p == w.me.pos && q == cell && w.turn == t + 1 => n,
            _ => 0,
        };
        let msg = w
            .extra
            .get("melee_contact")
            .and_then(|v| v.get("message"))
            .and_then(Value::as_str);
        let hits = match msg {
            // The last bin means too many hits to trust the estimate.
            Some("hit") => (prior + 1).min(5),
            Some("miss") => prior,
            _ => return,
        };
        self.unseen.exchange = Some((w.turn, w.me.pos, cell, hits));
    }

    fn answer_unseen(&mut self, w: &World, cell: Pos) -> Option<Decision> {
        if w.stairs.is_some() {
            return None;
        }
        self.answer_collision(w, cell)
    }

    // A known exit is still the first choice unless the very step toward
    // it just produced a fresh collision and an immediate anonymous reply.
    pub(super) fn blocked_stairs(&mut self, w: &World, step: usize) -> Option<Decision> {
        if self.stage != 0
            || w.stairs.is_none()
            || w.stairs == Some(w.me.pos)
            || w.me.hp > 25
            || w.me.hp * 2 > w.me.max_hp
            || !w.sound_window()
        {
            return None;
        }
        let cell = Self::contact_cell(w)?;
        if step != idx(cell) {
            return None;
        }
        self.answer_collision(w, cell)
    }

    fn answer_collision(&mut self, w: &World, cell: Pos) -> Option<Decision> {
        let (t, p, q, hits) = self.unseen.exchange?;
        let incoming = w.extra.get("unseen_attack")?;
        if t != w.turn
            || p != w.me.pos
            || q != cell
            || incoming.get("turn")?.as_int()? != i64::from(t)
            || w.me.hp * 2 > w.me.max_hp
            || w.me.hunger == "Faint"
            || w.me.can_confuse == Some(true)
            || self.blacklist.contains(&Goal::at("unseen", cell))
            || self
                .unseen
                .recent_control
                .is_some_and(|(_, at)| w.turn - at <= 6)
            || w.monsters
                .iter()
                .any(|m| m.visible && nav::chebyshev(m.pos, p) <= 3)
        {
            return None;
        }
        let d = self.hidden_ray(w, cell, hits)?;
        self.unseen.recent_control = Some((cell, w.turn));
        Some(d)
    }

    pub(super) fn react_to_contact(&mut self, w: &World, cell: Pos) -> Option<Decision> {
        let dir = nav::dir_key(w.me.pos, cell)?;
        if !w.sound_window() || self.stage != 0 || Self::contact_cell(w) != Some(cell) {
            return None;
        }
        // Even a miss against an unseen target locates the collision.
        // Accept only a fresh observation, never an inferred monster ID.
        if let Some(d) = self.answer_unseen(w, cell) {
            return Some(d);
        }
        self.unseen.last_try = Some(dir);
        Some(dec(
            Intent::Attack { dir, target: None },
            Thought::new("unseen.hit"),
            Goal::at("unseen", cell),
            false,
            "unseen",
            None,
        ))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::ai::model::PackItem;
    use std::rc::Rc;

    /// An open patch on level 17, with a corridor cell to the west. The hero has just struck
    /// something unseen on the cell to the east.
    fn dungeon(hp: i32) -> World {
        let mut w = World {
            depth: 17,
            turn: 40,
            extra: Value::object(),
            ..Default::default()
        };
        w.me.pos = (10, 10);
        w.me.hp = hp;
        w.me.max_hp = 70;
        w.me.strength = 16;
        w.me.lvl = if hp > 1 { 16 } else { 5 };
        w.me.w_dmg = "3x8".into();
        let map = Rc::make_mut(&mut w.map);
        for y in 8..=12 {
            for x in 8..=12 {
                let i = idx((y, x));
                map.walk[i] = 1;
                map.stepok[i] = 1;
                map.known[i] = 1;
                map.ground[i] = '.';
            }
        }
        map.ground[idx((10, 9))] = '#';
        let contact = Value::fields([
            ("depth", 17.into()),
            ("turn", 40.into()),
            ("origin", w.me.pos.into()),
            ("cell", (10, 11).into()),
        ]);
        w.extra.set("melee_contact", contact);
        w
    }

    #[test]
    fn a_fresh_contact_is_struck_again_on_levels_15_to_25_of_the_descent() {
        let cell = (10, 11);
        for depth in [13, 14, 15, 17, 25, 26] {
            for amulet in [true, false] {
                let mut w = dungeon(8);
                w.depth = depth;
                w.amulet = amulet;
                w.extra.set(
                    "melee_contact",
                    Value::fields([
                        ("depth", depth.into()),
                        ("turn", 40.into()),
                        ("origin", w.me.pos.into()),
                        ("cell", cell.into()),
                    ]),
                );
                let strikes = !amulet && (15..=25).contains(&depth);
                assert_eq!(
                    Strategy::new().react_to_contact(&w, cell).map(|d| d.intent),
                    strikes.then_some(Intent::Attack {
                        dir: 'l',
                        target: None
                    }),
                    "level {depth}, amulet {amulet}"
                );
            }
        }
    }

    #[test]
    fn a_contact_is_forgotten_after_a_step_or_a_turn() {
        let mut w = dungeon(70);
        assert_eq!(Strategy::contact_cell(&w), Some((10, 11)));
        w.me.pos = (10, 9);
        assert!(Strategy::contact_cell(&w).is_none());
        w.me.pos = (10, 10);
        w.turn += 1;
        assert!(Strategy::contact_cell(&w).is_none());
    }

    #[test]
    fn an_unseen_attack_is_answered_with_a_blow_or_by_leaving_on_the_stairs() {
        let mut w = dungeon(35);
        w.extra = Value::object();
        let tree = Tree::new(w.map.nav(), idx(w.me.pos), &[], &[], false);
        let mut s = Strategy::new();
        assert!(s.unseen_attacked(&w, &tree, &[]).is_none());
        w.extra
            .set("unseen_attack", Value::fields([("turn", w.turn.into())]));
        assert!(matches!(
            s.unseen_attacked(&w, &tree, &[]).unwrap().intent,
            Intent::Attack { .. }
        ));
        w.stairs = Some(w.me.pos);
        assert_eq!(
            s.unseen_attacked(&w, &tree, &[]).unwrap().intent,
            Intent::Descend
        );
    }

    #[test]
    fn an_unknown_wand_is_not_spent_on_an_unseen_attacker() {
        let mut w = dungeon(2);
        w.me.lvl = 7;
        w.me.w_dmg = "2x4".into();
        w.me.ac = 8;
        w.pack.push(PackItem {
            letter: 'p',
            cls: '/',
            count: 1,
            ..Default::default()
        });
        w.item_odds
            .push(('p', vec![(k::WS_TELAWAY, 0.3), (k::WS_SLOW_M, 0.7)]));
        assert!(Strategy::new().hidden_ray(&w, (10, 11), 0).is_none());
        w.pack[0].which = Some(k::WS_TELAWAY);
        w.pack[0].known = Some(true);
        assert_eq!(
            Strategy::new().hidden_ray(&w, (10, 11), 0).unwrap().intent,
            Intent::Zap {
                dir: 'l',
                letter: 'p',
                target: None
            }
        );
    }

    #[test]
    fn a_wounded_hero_zaps_the_unseen_attacker_with_a_known_control_wand() {
        let mut w = dungeon(8);
        w.me.lvl = 6;
        w.me.w_dmg = "1x4".into();
        w.me.ac = 8;
        w.pack.push(PackItem {
            letter: 'z',
            cls: '/',
            count: 1,
            which: Some(k::WS_TELAWAY),
            known: Some(true),
            arm: Some(1),
            ..Default::default()
        });
        w.extra
            .set("unseen_attack", Value::fields([("turn", 40.into())]));
        let q = (10, 11);
        let go = |w: &World, hits| {
            let mut s = Strategy::new();
            s.unseen.exchange = Some((w.turn, w.me.pos, q, hits));
            s.answer_unseen(w, q)
        };
        assert_eq!(
            go(&w, 3).unwrap().intent,
            Intent::Zap {
                dir: 'l',
                letter: 'z',
                target: None
            }
        );
        assert!(go(&w, 5).is_none());
        w.me.hp = 26;
        assert!(go(&w, 3).is_none());
        w.me.hp = 8;
        w.pack[0].arm = Some(0);
        assert!(go(&w, 3).is_none());
        w.pack[0].arm = Some(1);
        w.pack[0].which = Some(k::WS_FIRE);
        assert!(go(&w, 3).is_none());
    }

    #[test]
    fn a_wand_clears_the_way_to_the_stairs_only_after_a_collision_on_it() {
        let mut w = dungeon(9);
        w.me.lvl = 6;
        w.me.w_dmg = "1x4".into();
        w.me.ac = 8;
        w.stairs = Some((10, 12));
        w.pack.push(PackItem {
            letter: 'z',
            cls: '/',
            count: 1,
            which: Some(k::WS_TELAWAY),
            known: Some(true),
            arm: Some(1),
            ..Default::default()
        });
        let mut s = Strategy::new();
        let q = (10, 11);
        w.extra
            .set("unseen_attack", Value::fields([("turn", 40.into())]));
        assert!(s.blocked_stairs(&w, idx(q)).is_none());
        w.extra.set(
            "melee_contact",
            Value::fields([
                ("depth", 17.into()),
                ("turn", 40.into()),
                ("origin", w.me.pos.into()),
                ("cell", q.into()),
                ("message", "miss".into()),
            ]),
        );
        s.unseen_note(&w);
        assert!(s.answer_unseen(&w, q).is_none());
        assert!(s.blocked_stairs(&w, idx((10, 9))).is_none());
        assert_eq!(
            s.blocked_stairs(&w, idx(q)).unwrap().intent,
            Intent::Zap {
                dir: 'l',
                letter: 'z',
                target: None
            }
        );
        assert!(s.blocked_stairs(&w, idx(q)).is_none());
        w.turn += 1;
        assert!(s.blocked_stairs(&w, idx(q)).is_none());
    }

    #[test]
    fn being_attacked_alone_never_supplies_a_direction() {
        let mut w = dungeon(8);
        w.me.lvl = 7;
        w.me.w_dmg = "2x4".into();
        w.me.ac = 8;
        w.pack.push(PackItem {
            letter: 'z',
            cls: '/',
            count: 1,
            which: Some(k::WS_TELAWAY),
            known: Some(true),
            arm: None,
            ..Default::default()
        });
        let cell = (10, 11);
        let note = |s: &mut Strategy, w: &mut World, turn: i32, msg: &str| {
            w.turn = turn;
            w.extra.set(
                "melee_contact",
                Value::fields([
                    ("depth", 17.into()),
                    ("turn", turn.into()),
                    ("origin", w.me.pos.into()),
                    ("cell", cell.into()),
                    ("message", msg.into()),
                ]),
            );
            s.unseen_note(w);
        };
        let mut s = Strategy::new();
        w.extra
            .set("unseen_attack", Value::fields([("turn", 40.into())]));
        s.unseen_note(&w);
        assert!(s.answer_unseen(&w, cell).is_none());
        note(&mut s, &mut w, 40, "miss");
        assert!(s.answer_unseen(&w, (10, 9)).is_none());
        assert_eq!(
            s.answer_unseen(&w, cell).unwrap().intent,
            Intent::Zap {
                dir: 'l',
                letter: 'z',
                target: None
            }
        );
        assert!(s.answer_unseen(&w, cell).is_none());
        s.unseen_new_level();
        assert!(s.answer_unseen(&w, cell).is_none());
        note(&mut s, &mut w, 39, "hit");
        assert!(s.answer_unseen(&w, cell).is_none());
        note(&mut s, &mut w, 40, "hit");
        assert_eq!(s.unseen.exchange.unwrap().3, 2);
        assert!(matches!(
            s.answer_unseen(&w, cell).unwrap().intent,
            Intent::Zap { dir: 'l', .. }
        ));
        note(&mut s, &mut w, 42, "miss");
        assert_eq!(s.unseen.exchange.unwrap().3, 0);
        w.me.halluc = Some(true);
        note(&mut s, &mut w, 43, "hit");
        assert!(s.unseen.exchange.is_none());
    }

    #[test]
    fn an_emergency_zap_needs_a_fresh_collision_and_a_known_charge() {
        let mut w = dungeon(13);
        w.pack.push(PackItem {
            letter: 'z',
            cls: '/',
            count: 1,
            which: Some(k::WS_TELAWAY),
            known: Some(true),
            arm: Some(1),
            ..Default::default()
        });
        let mut s = Strategy::new();
        assert_eq!(
            s.unseen_rescue(&w, false).unwrap().intent,
            Intent::Zap {
                dir: 'l',
                letter: 'z',
                target: None
            }
        );
        w.pack[0].arm = None;
        assert!(s.unseen_rescue(&w, true).is_none());
        w.pack[0].arm = Some(0);
        assert!(s.unseen_rescue(&w, true).is_none());
        w.pack[0].arm = Some(1);
        w.pack[0].known = Some(false);
        assert!(s.unseen_rescue(&w, true).is_none());
        w.pack[0].known = Some(true);
        w.turn += 1;
        assert!(s.unseen_rescue(&w, true).is_none());
        w.pack.push(PackItem {
            letter: 'p',
            cls: '!',
            count: 1,
            which: Some(k::P_HEALING),
            known: Some(true),
            ..Default::default()
        });
        assert!(s.unseen_rescue(&w, false).is_none());
        assert_eq!(
            s.unseen_rescue(&w, true).unwrap().intent,
            Intent::Quaff('p')
        );
        w.me.confused = Some(true);
        assert!(s.unseen_rescue(&w, true).is_none());
        w.me.confused = Some(false);
        w.stairs = Some((9, 10));
        assert!(s.unseen_rescue(&w, true).is_none());
    }

    #[test]
    fn after_a_hold_scroll_only_a_fresh_attack_is_answered() {
        let mut s = Strategy::new();
        let mut w = dungeon(14);
        w.extra = Value::object();
        w.pack.push(PackItem {
            letter: 's',
            cls: '?',
            count: 1,
            which: Some(k::S_HOLD),
            known: Some(true),
            ..Default::default()
        });
        let tree = Tree::new(w.map.nav(), idx(w.me.pos), &[], &[], false);
        w.extra
            .set("unseen_attack", Value::fields([("turn", 40.into())]));
        let decision = s.unseen_attacked(&w, &tree, &[]).unwrap();
        assert_eq!(decision.intent, Intent::Read('s'));
        for (lang, phrase) in [("zh", "定身卷轴"), ("en", "hold scroll")] {
            let text = crate::ai::thoughts::render(&decision.thought, lang).unwrap();
            assert!(text.contains(phrase), "{text}");
        }
        w.pack.clear();
        w.turn += 1;
        w.extra = Value::object();
        w.extra.set("heard_hold", true);
        s.unseen.hit_dir = Some('k');
        s.unseen_note(&w);
        assert!(s.unseen_attacked(&w, &tree, &[]).is_none());
        w.extra
            .set("unseen_attack", Value::fields([("turn", 41.into())]));
        assert!(matches!(
            s.unseen_attacked(&w, &tree, &[]).unwrap().intent,
            Intent::Attack { .. }
        ));
        assert!(s.unseen.hit_dir.is_none());
    }

    #[test]
    fn repeated_swings_favour_a_cell_beside_both_positions() {
        let old = (10, 9);
        let here = (10, 10);
        let rank = |cell| bearing_score(old, here, cell, true);
        assert!(rank((9, 10)) > rank((10, 11)));
        assert!(rank((9, 9)) > rank(old));
        let mut w = dungeon(50);
        w.extra.set("attack_origin", old);
        w.extra.set("attacked_before", true);
        w.extra
            .set("unseen_attack", Value::fields([("turn", 40.into())]));
        let mut p = Strategy::new();
        p.unseen.hit_dir = Some('l');
        assert!(matches!(
            p.unseen_swing(&w).unwrap().intent,
            Intent::Attack { dir: 'y' | 'b', .. }
        ));
        w.turn += 1;
        assert!(matches!(
            p.unseen_swing(&w).unwrap().intent,
            Intent::Attack { dir: 'l', .. }
        ));
    }
}
