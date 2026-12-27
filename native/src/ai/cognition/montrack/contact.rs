//! Public evidence of a stationary melee collision, valid for the next decision.
use super::*;

fn unreliable(me: &Me) -> bool {
    [me.blind, me.confused, me.halluc].contains(&Some(true))
}

impl MonTrack {
    /// Discard only the backlog, before update() processes any attacks in
    /// this command. A successful hold does not identify the frozen foe.
    pub(in crate::ai::cognition) fn forget_before_hold(&mut self, acc: &Acc) -> bool {
        if !msg_recs(&acc.message_records)
            .iter()
            .any(|r| r.id == "scr.hold")
        {
            return false;
        }
        self.unseen_hits.clear();
        true
    }

    /// A blow that killed something unseen also ends the evidence it left. Whoever else is about
    /// will strike again and be heard.
    pub(in crate::ai::cognition) fn forget_unseen_dead(&mut self, acc: &Acc) {
        if msg_recs(&acc.message_records).iter().any(|r| {
            r.id == "defeated"
                && sub(r, "mon")
                    .or_else(|| sub(r, "ee"))
                    .is_some_and(is_unseen)
        }) {
            self.unseen_hits.clear();
        }
    }

    /// Retire the previous contact before matching the new frame. A
    /// post-redraw ray query could instead remove the replacement.
    pub(super) fn replacement(&self, view: &PublicView, acc: &Acc, w: &World) -> Option<i32> {
        if !w.amulet && w.depth < 13
            || self.last_cmd != "z"
            || view.waiting.kind != "command"
            || self.prev_pos? != w.me.pos
            || acc.turns != 1
            || unreliable(self.me_prev.as_ref()?)
            || w.me.halluc == Some(true)
            || w.me.blind == Some(true)
        {
            return None;
        }
        let letter = self.cmd_item()?;
        let it = self
            .pack_prev
            .iter()
            .find(|i| i.letter == letter && i.cls == '/')?;
        let unknown = it.which.is_none();
        if !unknown && it.which != Some(k::WS_POLYMORPH) {
            return None;
        }
        let dir = self.cmd_dir()?;
        let p = (w.me.pos.0 + dir.0, w.me.pos.1 + dir.1);
        if !seen(&self.prev_vis, p) || !seen(&view.visible, p) {
            return None;
        }
        let before = *self.prev_screen.get(p.0 as usize)?.get(p.1 as usize)?;
        let after = *view.screen.get(p.0 as usize)?.get(p.1 as usize)?;
        if !before.is_ascii_uppercase()
            || !after.is_ascii_uppercase()
            || before == after
            || msg_recs(&acc.message_records)
                .iter()
                .any(|r| matches!(r.id, "zap.bad" | "zap.nothing" | "defeated"))
        {
            return None;
        }
        let old = self
            .tracks
            .values()
            .find(|t| t.on_screen && t.lost_at.is_none() && t.pos == p && t.letter == before)?;
        // The old direction was selected while clear. A subsequent gaze
        // confuses the *next* move. It does not change the displayed glyph.
        let gaze = w.me.confused == Some(true);
        if gaze
            && !(after == 'M'
                && msg_recs(&acc.message_records)
                    .iter()
                    .any(|r| r.id == "gaze"))
        {
            return None;
        }
        if unknown {
            // Only split an isolated contact. A previously unseen letter in
            // the same square need not identify the wand. A nearby matching
            // glyph may instead be the old monster moving out of the way.
            if self
                .tracks
                .values()
                .any(|t| t.on_screen && t.pos != p && t.letter == after && chebyshev(p, t.pos) <= 2)
                || view.screen.iter().enumerate().any(|(y, row)| {
                    row.iter()
                        .enumerate()
                        .any(|(x, &c)| c == before && chebyshev(p, (y as i32, x as i32)) <= 2)
                })
            {
                return None;
            }
        }
        Some(old.id)
    }

    /// A glyph vanished without a melee report. This is neither evidence
    /// of a particular wand type nor proof that the adjacent tile is safe.
    pub(in crate::ai::cognition) fn quiet_zap(
        &self,
        view: &PublicView,
        acc: &Acc,
        w: &World,
    ) -> Option<String> {
        self.disappeared(view, acc, w, false)
    }

    /// Confusion can redirect the ray, but the change on the screen is
    /// still observable. Require a publicly identified wand before the shot.
    pub(in crate::ai::cognition) fn empty_after_poly(
        &self,
        view: &PublicView,
        acc: &Acc,
        w: &World,
    ) -> Option<Pos> {
        let slot = self.cmd_item()?;
        let item = self
            .pack_prev
            .iter()
            .find(|i| i.letter == slot && i.cls == '/')?;
        if item.which != Some(k::WS_POLYMORPH) || item.known != Some(true) {
            return None;
        }
        self.disappeared(view, acc, w, true)?;
        let dir = self.cmd_dir()?;
        Some((w.me.pos.0 + dir.0, w.me.pos.1 + dir.1))
    }

    fn disappeared(
        &self,
        view: &PublicView,
        acc: &Acc,
        w: &World,
        allow_confusion: bool,
    ) -> Option<String> {
        let impaired = |m: &Me| {
            m.blind == Some(true)
                || m.halluc == Some(true)
                || !allow_confusion && m.confused == Some(true)
        };
        if self.last_cmd != "z"
            || view.waiting.kind != "command"
            || self.prev_pos? != w.me.pos
            || acc.turns != 1
            || impaired(self.me_prev.as_ref()?)
            || impaired(&w.me)
        {
            return None;
        }
        let dir = self.cmd_dir()?;
        let letter = self.cmd_item()?;
        let cell = (w.me.pos.0 + dir.0, w.me.pos.1 + dir.1);
        if !seen(&self.prev_vis, cell)
            || !seen(&view.visible, cell)
            || !self
                .prev_screen
                .get(cell.0 as usize)?
                .get(cell.1 as usize)?
                .is_ascii_uppercase()
            || view
                .screen
                .get(cell.0 as usize)?
                .get(cell.1 as usize)?
                .is_ascii_uppercase()
            || msg_recs(&acc.message_records).iter().any(|r| {
                matches!(
                    r.id,
                    "hit" | "miss" | "zap.bad" | "zap.nothing" | "defeated"
                )
            })
        {
            return None;
        }
        let (_, key) = crate::ai::nav::DIR_KEYS.iter().find(|(d, _)| *d == dir)?;
        Some(format!("{letter}{key}"))
    }

    /// Previous public position and incoming melee report. No target
    /// identity, track, attack direction or hit result is inferred here.
    pub(in crate::ai::cognition) fn attack_step(&self, w: &World) -> Option<(Pos, bool)> {
        let old = self.prev_pos?;
        if w.turn - self.turn != 1
            || chebyshev(old, w.me.pos) != 1
            || unreliable(self.me_prev.as_ref()?)
            || unreliable(&w.me)
        {
            return None;
        }
        Some((old, self.unseen_hits.last() == Some(&self.turn)))
    }

    pub(in crate::ai::cognition) fn melee_contact(
        &self,
        view: &PublicView,
        acc: &Acc,
        w: &World,
    ) -> Option<Value> {
        let origin = self.prev_pos?;
        if w.depth < 13
            || origin != w.me.pos
            || view.waiting.kind != "command"
            || !(0..=1).contains(&(w.turn - self.turn))
            || unreliable(self.me_prev.as_ref()?)
            || unreliable(&w.me)
        {
            return None;
        }

        // A direction supplied to a wand or thrown item does not locate an adjacent monster.
        let delta = match self.last_cmd.as_str() {
            "m" => self.cmd_dir()?,
            command => direction(command.strip_prefix('m').unwrap_or(command))?,
        };
        let cell = (origin.0 + delta.0, origin.1 + delta.1);
        if !(1..=22).contains(&cell.0) || !(0..80).contains(&cell.1) {
            return None;
        }
        let glyph = *self
            .prev_screen
            .get(cell.0 as usize)?
            .get(cell.1 as usize)?;
        if !matches!(glyph, ' ' | '.' | '#' | '+' | '%' | '^')
            || self.tracks.values().any(|t| t.on_screen && t.pos == cell)
            || view.standout.contains(&cell)
            || w.map.halu_dirty.contains(&idx(cell))
            || w.map.items.contains_key(&idx(cell))
            || view
                .screen
                .get(cell.0 as usize)?
                .get(cell.1 as usize)?
                .is_ascii_uppercase()
        {
            return None;
        }
        let records = msg_recs(&acc.message_records);
        if records.iter().any(|r| r.id == "defeated") {
            return None;
        }
        let message = records.iter().find(|r| {
            matches!(r.id, "hit" | "miss")
                && no_arg(r, "er")
                && sub(r, "ee").is_some_and(|ee| ee.id.is_empty() || is_unseen(ee))
        })?;
        Some(Value::fields([
            ("turn", w.turn.into()),
            ("depth", w.depth.into()),
            ("origin", origin.into()),
            ("cell", cell.into()),
            ("message", message.id.into()),
        ]))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::ai::cognition::test_support::{events, frame};
    use crate::messages::{MessageRecord, Part, Tag};

    fn setup() -> (MonTrack, World, PublicView) {
        let view = frame((6, 10));
        let mut w = World {
            depth: 17,
            turn: 10,
            ..World::default()
        };
        w.me.pos = (6, 10);
        let mut track = MonTrack::new();
        track.turn = 9;
        track.prev_pos = Some(w.me.pos);
        track.me_prev = Some(w.me.clone());
        track.prev_screen = view.screen.clone();
        track.note_keys("l", "command");
        (track, w, view)
    }

    /// The hero sees X to the north and zaps his wand of polymorph at it. The returned screen
    /// shows F on the same square and has not been given to the tracker yet.
    fn two_frames(depth: i32, amulet: bool) -> (MonTrack, World, PublicView) {
        let mut t = MonTrack::new();
        let mut w = World {
            depth,
            amulet,
            turn: 41,
            extra: Value::object(),
            ..Default::default()
        };
        w.me.pos = (3, 17);
        w.pack = vec![PackItem {
            letter: 'n',
            cls: '/',
            which: Some(k::WS_POLYMORPH),
            count: 1,
            ..Default::default()
        }];
        let mut v = frame(w.me.pos);
        v.visible[idx((2, 17))] = true;
        v.screen[2][17] = 'X';
        t.update(&v, &events(&[]), &mut w);
        assert_eq!(w.monsters.len(), 1);
        assert!(w.monsters[0].visible);
        t.note_observation(&w, false);
        t.note_keys("z", "command");
        t.note_keys("k", "direction");
        t.note_keys("n", "item");
        w.turn += 1;
        v.screen[2][17] = 'F';
        (t, w, v)
    }

    #[test]
    fn killing_the_unseen_foe_ends_the_evidence_it_left() {
        for (id, unseen, kept) in [
            ("hit", true, true),
            ("defeated", false, true),
            ("defeated", true, false),
        ] {
            let (mut t, _, _) = setup();
            t.unseen_hits = vec![9];
            let foe = Record::new("mon").arg("unseen", unseen);
            let part = Part {
                tag: Tag::Structured(Record::new(id).arg("mon", foe)),
                text: String::new(),
                split: "",
            };
            t.forget_unseen_dead(&Acc {
                turns: 1,
                message_records: vec![MessageRecord {
                    parts: vec![part],
                    capitalize: false,
                }],
                ..Acc::default()
            });
            assert_eq!(!t.unseen_hits.is_empty(), kept, "{id} {unseen}");
        }
    }

    #[test]
    fn a_vanished_neighbour_is_only_a_caution_after_a_named_polymorph() {
        let (mut t, mut w, mut v) = two_frames(21, false);
        t.pack_prev[0].known = Some(true);
        w.me.confused = Some(true);
        let cue = |t: &MonTrack, v: &PublicView, w: &World| t.empty_after_poly(v, &events(&[]), w);
        assert!(cue(&t, &v, &w).is_none());
        v.screen[2][17] = '.';
        assert_eq!(cue(&t, &v, &w), Some((2, 17)));
        assert!(t.quiet_zap(&v, &events(&[]), &w).is_none());
        for msg in ["hit", "miss", "zap.nothing", "defeated"] {
            assert!(t.empty_after_poly(&v, &events(&[msg]), &w).is_none());
        }
        w.me.blind = Some(true);
        assert!(cue(&t, &v, &w).is_none());
        w.me.blind = None;
        t.pack_prev[0].known = None;
        assert!(cue(&t, &v, &w).is_none());
        t.pack_prev[0].known = Some(true);
        t.pack_prev[0].which = Some(k::WS_TELAWAY);
        assert!(cue(&t, &v, &w).is_none());
    }

    #[test]
    fn hold_can_quiet_a_stationary_neighbour_without_proving_who_froze() {
        for mode in 0..10 {
            let mut t = MonTrack::new();
            let mut w = World {
                depth: 26,
                turn: 10,
                extra: Value::object(),
                ..Default::default()
            };
            w.me.pos = (6, 10);
            let mut v = frame(w.me.pos);
            v.visible[idx((7, 11))] = true;
            v.screen[7][11] = 'D';
            t.update(&v, &events(&[]), &mut w);
            t.note_observation(&w, false);
            t.note_keys("r", "command");
            t.note_keys("c", "item");
            w.turn += 1;
            let mut acc = events(&["scr.hold"]);
            match mode {
                1 => w.depth = 16,
                2 => w.me.confused = Some(true),
                3 => acc.turns = 2,
                4 => t.prev_vis[idx((7, 11))] = false,
                5 => t.me_prev.as_mut().unwrap().blind = Some(true),
                6 => v.standout.push((7, 11)),
                7 => acc = events(&["scr.loss"]),
                8 => t.prev_screen[7][11] = 'G',
                9 => t.tracks.values_mut().next().unwrap().awake = Some(true),
                _ => {}
            }
            t.update(&v, &acc, &mut w);
            let d = w.monsters.iter().find(|m| m.kind == Some('D')).unwrap();
            assert_eq!(d.held == Some(true), mode == 9, "case {mode}");
            assert_eq!(
                d.awake == Some(false),
                mode == 0 || mode == 9,
                "case {mode}"
            );
        }
    }

    #[test]
    fn an_aquator_moving_into_a_defeated_neighbours_cell_loses_stillness() {
        for mode in 0..8 {
            let mut t = MonTrack::new();
            let mut w = World {
                depth: 11,
                turn: 41,
                extra: Value::object(),
                ..Default::default()
            };
            w.me.pos = (6, 10);
            let mut v = frame(w.me.pos);
            for (y, c) in [(6, 'Y'), (7, 'A')] {
                v.visible[idx((y, 11))] = true;
                v.screen[y as usize][11] = c;
            }
            t.update(&v, &events(&[]), &mut w);
            t.note_observation(&w, false);
            let a = t.tracks.values_mut().find(|a| a.letter == 'A').unwrap();
            a.awake = Some(false);
            t.note_keys("l", "command");
            w.turn += 1;
            v.screen[6][11] = 'A';
            v.screen[7][11] = '.';
            match mode {
                1 => w.depth = 7,
                2 => w.depth = 13,
                3 => w.amulet = true,
                4 => w.me.confused = Some(true),
                5 => t.prev_vis[idx((6, 11))] = false,
                6 => v.standout.push((6, 11)),
                _ => {}
            }
            let r = if mode == 7 {
                events(&[])
            } else {
                events(&["defeated"])
            };
            t.update(&v, &r, &mut w);
            let a = w.monsters.iter().find(|m| m.kind == Some('A')).unwrap();
            assert_eq!(a.pos, (6, 11));
            // Only down to level 12: deeper, any sleeper that seems to have moved is in doubt.
            assert_eq!(
                a.awake,
                if matches!(mode, 0 | 2 | 3) {
                    None
                } else {
                    Some(false)
                },
                "case {mode}"
            );
        }
    }

    #[test]
    fn contact_shot_keeps_a_letter_on_previously_plain_terrain() {
        for variant in 0..5 {
            let (mut t, mut w, mut v) = two_frames(18, false);
            t.tracks.clear();
            t.prev_screen[2][17] = '.';
            t.pack_prev[0].known = Some(true);
            w.monsters.clear();
            v.screen[2][17] = 'G';
            match variant {
                1 => w.depth = 16,
                2 => t.pack_prev[0].known = None,
                3 => t.prev_vis[idx((2, 17))] = false,
                4 => t.me_prev.as_mut().unwrap().confused = Some(true),
                _ => {}
            }
            t.update(&v, &events(&[]), &mut w);
            assert_eq!(
                w.monsters.len(),
                usize::from(variant == 0),
                "case {variant}"
            );
            if let Some(m) = w.monsters.first() {
                assert!(m.visible);
                assert_eq!(m.kind, Some('G'));
                assert_ne!(m.awake, Some(false));
            }
        }
    }

    #[test]
    fn a_polymorphed_monster_is_a_new_one_from_level_thirteen_on_or_with_the_amulet() {
        for (depth, amulet, fresh) in [
            (12, false, false),
            (13, false, true),
            (17, false, true),
            (26, false, true),
            (23, true, true),
            (12, true, true),
        ] {
            let (mut t, mut w, v) = two_frames(depth, amulet);
            t.update(&v, &events(&[]), &mut w);
            assert_eq!(w.monsters.len(), 1);
            let m = &w.monsters[0];
            assert_eq!(m.letter, if fresh { 'F' } else { 'X' });
            assert_eq!(m.visible, fresh);
            assert_eq!(t.pending_poly.is_none(), fresh);
            if fresh {
                assert_eq!(m.kind, Some('F'));
                assert_ne!(m.awake, Some(false));
                assert_ne!(m.ident, 1);
            }
        }
    }

    #[test]
    fn a_previous_ray_does_not_put_the_new_contact_to_sleep() {
        // An earlier zap in another direction left a guess behind that a new glyph may be
        // asleep. It says nothing about the dragon this zap has just made.
        let (mut t, mut w, mut v) = two_frames(17, false);
        t.pending_poly = Some(((0, 1), w.turn - 1));
        v.screen[2][17] = 'D';
        t.update(&v, &events(&[]), &mut w);
        assert_eq!(w.monsters.len(), 1);
        let m = &w.monsters[0];
        assert!(m.visible);
        assert_eq!(m.kind, Some('D'));
        assert_ne!(m.awake, Some(false));
    }

    #[test]
    fn a_redrawn_glyph_does_not_inherit_a_lost_contacts_stillness() {
        let (mut t, mut w, mut v) = two_frames(17, false);
        let at = (2, 17);
        v.screen[2][17] = 'U';
        let old = t.next_id;
        t.next_id += 1;
        let mut lost = Track::new(old, 'U', at, w.turn - 7, 7);
        lost.on_screen = false;
        lost.lost_at = Some(w.turn - 6);
        lost.slowed = Some(true);
        t.tracks.insert(old, lost);
        // The same letter is visible on another square. Keep that track.
        let other = t.next_id;
        t.next_id += 1;
        t.tracks
            .insert(other, Track::new(other, 'U', (3, 18), w.turn - 1, 7));
        v.visible[idx((3, 18))] = true;
        v.screen[3][18] = 'U';
        t.update(&v, &events(&[]), &mut w);
        let u = w
            .monsters
            .iter()
            .find(|m| m.visible && m.pos == at)
            .unwrap();
        assert_eq!(u.kind, Some('U'));
        assert_ne!(u.awake, Some(false));
        assert_ne!(u.ident, old);
        assert!(!t.tracks.contains_key(&old));
        assert_eq!(t.tracks[&u.ident].still, w.turn);
        assert_eq!(t.tracks[&u.ident].slowed, Some(false));
        assert!(t.tracks[&other].on_screen);
        assert_eq!(t.tracks[&other].pos, (3, 18));
    }

    #[test]
    fn a_failed_polymorph_does_not_delete_the_glyph_or_sedate_a_bystander() {
        let (mut t, mut w, mut v) = two_frames(22, false);
        v.screen[2][17] = 'U';
        t.prev_screen[2][17] = 'U';
        t.tracks.get_mut(&1).unwrap().letter = 'U';
        t.update(&v, &events(&["zap.nothing"]), &mut w);
        assert_eq!(w.monsters.len(), 1);
        assert!(w.monsters[0].visible);
        assert_eq!(w.monsters[0].ident, 1);
        assert!(t.pending_poly.is_none());
        t.note_observation(&w, false);
        t.note_keys(".", "command");
        w.turn += 1;
        v.visible[idx((3, 18))] = true;
        v.screen[3][18] = 'T';
        t.update(&v, &events(&[]), &mut w);
        let bystander = w.monsters.iter().find(|m| m.letter == 'T').unwrap();
        assert_eq!(bystander.awake, None);
    }

    #[test]
    fn an_unresolved_ray_does_not_predict_sleep_for_a_different_cell() {
        for (depth, amulet, suppress) in [
            (22, false, true),
            (12, false, false),
            (26, false, true),
            (22, true, true),
        ] {
            let (mut t, mut w, mut v) = two_frames(depth, amulet);
            v.screen[2][17] = '.';
            t.update(&v, &events(&[]), &mut w);
            assert_eq!(t.pending_poly.is_none(), suppress);
            t.note_observation(&w, false);
            t.note_keys(".", "command");
            w.turn += 1;
            v.visible[idx((3, 16))] = true;
            v.screen[3][16] = 'G';
            t.update(&v, &events(&[]), &mut w);
            let bystander = w.monsters.iter().find(|m| m.letter == 'G').unwrap();
            assert_eq!(bystander.awake, (!suppress).then_some(false));
        }
    }

    #[test]
    fn same_cell_reappearance_after_a_kill_restarts_the_stillness_clock() {
        // A V disappeared. X was visible here and died. A V on the same
        // square cannot have been observed to stand still during the fight.
        for (depth, doubt) in [(12, false), (22, true)] {
            let (mut t, mut w, mut v) = two_frames(depth, false);
            t.note_observation(&w, false);
            t.note_keys("k", "command");
            let mut old = Track::new(2, 'V', (2, 17), w.turn - 7, 7);
            old.on_screen = false;
            old.lost_at = Some(w.turn - 6);
            t.tracks.insert(old.id, old);
            t.next_id = 3;
            v.screen[2][17] = 'V';
            t.update(&v, &events(&["defeated"]), &mut w);
            assert_eq!(w.monsters.len(), 1);
            assert_eq!(w.monsters[0].letter, 'V');
            assert_eq!(w.monsters[0].awake, (!doubt).then_some(false));
        }
    }

    #[test]
    fn do_not_carry_sleep_onto_the_square_a_different_glyph_vacated() {
        // A visible J takes the spot where S was. We cannot tell whether
        // this is the same J, but stillness on the old square is gone.
        for (depth, amulet, expected) in [
            (23, false, None),
            (12, false, Some(false)),
            (26, false, None),
            (23, true, None),
        ] {
            let (mut t, mut w, mut v) = two_frames(depth, amulet);
            t.note_observation(&w, false);
            t.note_keys(".", "command");
            let old = t.tracks.get_mut(&1).unwrap();
            old.letter = 'J';
            old.pos = (2, 18);
            old.awake = Some(false);
            t.prev_screen[2][17] = 'S';
            t.prev_screen[2][18] = 'J';
            v.screen[2][17] = 'J';
            t.update(&v, &events(&[]), &mut w);
            assert_eq!(w.monsters[0].pos, (2, 17));
            assert_eq!(w.monsters[0].awake, expected);
        }
    }

    #[test]
    fn a_recently_occupied_square_does_not_prove_sleep_in_a_remembered_image() {
        for (age, magic, depth, amulet, uncertain) in [
            (2, false, 23, false, true),
            (2, false, 23, true, true),
            (2, false, 10, true, true),
            (3, false, 23, false, false),
            (2, true, 23, false, false),
            (2, false, 10, false, false),
        ] {
            let mut t = MonTrack::new();
            let mut w = World {
                depth,
                amulet,
                turn: 50,
                extra: Value::object(),
                ..World::default()
            };
            let start = (6, 15);
            w.me.pos = start;
            let initial = frame(start);
            t.update(&initial, &events(&[]), &mut w);
            t.note_observation(&w, false);
            t.note_keys(if magic { "r" } else { "h" }, "command");
            w.me.pos = (6, 13);
            w.turn += age;
            let mut v = frame(w.me.pos);
            v.screen[6][15] = 'J';
            v.visible[idx(start)] = false;
            t.update(&v, &events(&[]), &mut w);
            assert_eq!(w.monsters[0].awake, (!uncertain).then_some(false));
            t.new_level();
            assert!(t.footprints.is_empty());
        }
    }

    #[test]
    fn an_unidentified_ray_can_break_track_continuity_without_identifying_the_stick() {
        let (mut t, mut w, mut v) = two_frames(19, false);
        t.pack_prev[0].which = None;
        w.pack[0].which = None;
        let old = w.monsters[0].ident;
        v.screen[2][18] = 'X';
        assert!(t.replacement(&v, &events(&[]), &w).is_none());
        v.screen[2][18] = '.';
        assert!(t.replacement(&v, &events(&["zap.nothing"]), &w).is_none());
        t.update(&v, &events(&[]), &mut w);
        assert_eq!(w.monsters.len(), 1);
        assert!(w.monsters[0].visible);
        assert_ne!(w.monsters[0].ident, old);
        assert_eq!(w.monsters[0].letter, 'F');
        assert_eq!(w.pack[0].which, None);
    }

    #[test]
    fn visible_contradictions_filter_one_position_but_keep_the_track() {
        // Another letter on the square rules the old monster out there. Bare floor does not,
        // nor does anything while the hero is being hit by something he cannot see.
        for (glyph, old, keep, hit) in [
            ('M', 'U', false, false),
            ('M', 'U', true, true),
            ('M', 'P', true, false),
            ('.', 'U', true, false),
        ] {
            let (mut t, mut w, mut v) = two_frames(19, false);
            let id = w.monsters[0].ident;
            t.tracks.get_mut(&id).unwrap().letter = old;
            t.prev_screen[2][17] = old;
            t.last_cmd.clear();
            if hit {
                t.unseen_hits.push(w.turn);
            }
            v.screen[2][17] = glyph;
            t.update(&v, &events(&[]), &mut w);
            assert!(t.tracks.contains_key(&id));
            assert_eq!(
                w.monsters.iter().any(|m| m.ident == id),
                keep,
                "{old} under {glyph}"
            );
            assert_eq!(
                w.monsters.iter().filter(|m| m.visible).count(),
                usize::from(glyph.is_ascii_uppercase())
            );
        }
    }

    #[test]
    fn a_medusa_that_gazes_at_once_is_still_recognised_as_the_polymorphed_monster() {
        let (mut t, mut w, mut v) = two_frames(25, true);
        w.me.confused = Some(true);
        v.screen[2][17] = 'M';
        // Her gaze explains the confusion. Without it the zap may have gone astray, and so it
        // may if the hero was confused before.
        assert!(t.replacement(&v, &events(&["gaze"]), &w).is_some());
        assert!(t.replacement(&v, &events(&[]), &w).is_none());
        t.me_prev.as_mut().unwrap().confused = Some(true);
        assert!(t.replacement(&v, &events(&["gaze"]), &w).is_none());
        t.me_prev.as_mut().unwrap().confused = Some(false);
        t.update(&v, &events(&["gaze"]), &mut w);
        assert_eq!(w.monsters.len(), 1);
        assert_eq!(w.monsters[0].gazed, Some(true));
        assert_eq!(w.monsters[0].letter, 'M');
        assert_eq!(w.me.confused, Some(true));
    }

    #[test]
    fn replacement_requires_reliable_consecutive_sight_and_a_known_zap() {
        for change in 0..10 {
            let (mut t, mut w, mut v) = two_frames(17, false);
            let mut a = events(&[]);
            assert!(t.replacement(&v, &a, &w).is_some());
            match change {
                0 => t.pack_prev[0].which = Some(k::WS_TELAWAY),
                1 => v.screen[2][17] = 'X',
                2 => v.screen[2][17] = '#',
                3 => v.visible[idx((2, 17))] = false,
                4 => t.prev_vis[idx((2, 17))] = false,
                5 => w.me.halluc = Some(true),
                6 => t.me_prev.as_mut().unwrap().confused = Some(true),
                7 => w.me.pos.0 += 1,
                8 => a = events(&["zap.nothing"]),
                _ => a.turns = 2,
            }
            assert!(t.replacement(&v, &a, &w).is_none(), "case {change}");
        }
    }

    #[test]
    fn only_confirmed_hold_expires_the_previous_attack() {
        let (mut t, _, _) = setup();
        t.unseen_hits.push(9);
        assert!(!t.forget_before_hold(&events(&["scr.loss"])));
        assert_eq!(t.unseen_hits, [9]);
        assert!(t.forget_before_hold(&events(&["scr.hold"])));
        assert!(t.unseen_hits.is_empty());
    }

    #[test]
    fn quiet_zap_needs_two_clear_views_and_no_contact() {
        let (mut t, mut w, mut v) = setup();
        t.note_keys("z", "command");
        t.note_keys("l", "direction");
        t.note_keys("a", "item");
        let i = idx((6, 11));
        t.prev_vis = v.visible.clone();
        t.prev_vis[i] = true;
        t.prev_screen[6][11] = 'G';
        v.screen[6][11] = '#';
        assert!(t.quiet_zap(&v, &events(&[]), &w).is_none());
        v.visible[i] = true;
        assert_eq!(t.quiet_zap(&v, &events(&[]), &w).as_deref(), Some("al"));
        for id in ["hit", "miss", "zap.nothing", "zap.bad", "defeated"] {
            assert!(t.quiet_zap(&v, &events(&[id]), &w).is_none());
        }
        v.screen[6][11] = 'T';
        assert!(t.quiet_zap(&v, &events(&[]), &w).is_none());
        v.screen[6][11] = '#';
        w.me.blind = Some(true);
        assert!(t.quiet_zap(&v, &events(&[]), &w).is_none());
        w.me.blind = Some(false);
        t.note_keys("l", "command");
        assert!(t.quiet_zap(&v, &events(&[]), &w).is_none());
    }

    fn result(id: &'static str, text: &str, incoming: bool) -> Acc {
        let unseen = Record::new("monster").arg("unseen", true);
        let record = if incoming {
            Record::new(id).arg("er", unseen).arg("ee", Arg::None)
        } else {
            Record::new(id).arg("er", Arg::None).arg("ee", unseen)
        };
        let part = Part {
            tag: Tag::Structured(record),
            text: text.to_owned(),
            split: "",
        };
        Acc {
            turns: 1,
            message_records: vec![MessageRecord {
                parts: vec![part],
                capitalize: false,
            }],
            ..Acc::default()
        }
    }

    #[test]
    fn attack_step_expires_on_a_pause_or_teleport() {
        let (mut m, mut w, _) = setup();
        m.unseen_hits.push(9);
        assert_eq!(m.attack_step(&w), None);
        w.me.pos = (6, 11);
        assert_eq!(m.attack_step(&w), Some(((6, 10), true)));
        w.turn += 1;
        assert_eq!(m.attack_step(&w), None);
        w.turn -= 1;
        w.me.pos = (6, 15);
        assert_eq!(m.attack_step(&w), None);
    }

    #[test]
    fn a_public_hit_or_miss_locates_the_cell_that_blocked_a_step() {
        let (mut t, w, v) = setup();
        for (id, text) in [("hit", "you hit"), ("miss", "you miss it")] {
            let found = t.melee_contact(&v, &result(id, text, false), &w).unwrap();
            assert_eq!(found.get("cell"), Some(&(6, 11).into()));
            assert_eq!(found.get("message"), Some(&id.into()));
        }
        t.note_keys("m", "command");
        t.note_keys("k", "direction");
        let found = t
            .melee_contact(&v, &result("miss", "you miss", false), &w)
            .unwrap();
        assert_eq!(found.get("cell"), Some(&(5, 10).into()));
    }

    #[test]
    fn direction_alone_and_contradictory_frames_give_no_cell() {
        let (mut t, mut w, v) = setup();
        let hit = result("hit", "you hit it", false);
        assert!(
            t.melee_contact(&v, &result("hit", "it hits you", true), &w)
                .is_none()
        );
        t.note_keys("z", "command");
        t.note_keys("l", "direction");
        assert!(t.melee_contact(&v, &hit, &w).is_none());
        t.note_keys("l", "command");
        w.me.pos.1 += 1;
        assert!(t.melee_contact(&v, &hit, &w).is_none());
        w.me.pos.1 -= 1;
        w.depth = 12;
        assert!(t.melee_contact(&v, &hit, &w).is_none());
        w.depth = 17;
        t.me_prev.as_mut().unwrap().confused = Some(true);
        assert!(t.melee_contact(&v, &hit, &w).is_none());
        t.me_prev.as_mut().unwrap().confused = Some(false);
        t.prev_screen[6][11] = 'T';
        assert!(t.melee_contact(&v, &hit, &w).is_none());
        t.prev_screen[6][11] = '.';
        let mut kill = hit;
        kill.message_records
            .extend(result("defeated", "you defeated it", false).message_records);
        assert!(t.melee_contact(&v, &kill, &w).is_none());
    }
}
