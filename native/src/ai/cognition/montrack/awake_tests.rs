//! When a visible monster is thought to be awake or asleep.
use super::*;
use crate::ai::cognition::test_support::{events, frame};
use std::rc::Rc;

/// A monster square `p` with plain floor on it, seen by a hero one step to the east.
fn scene(depth: i32, p: Pos) -> (MonTrack, World, PublicView) {
    let mut m = MonTrack::new();
    m.new_level();
    let mut w = World {
        depth,
        extra: Value::object(),
        ..Default::default()
    };
    w.me.pos = (p.0, p.1 + 1);
    let map = Rc::make_mut(&mut w.map);
    map.known[idx(p)] = 1;
    map.ground[idx(p)] = '.';
    let mut v = frame(w.me.pos);
    v.visible[idx(p)] = true;
    (m, w, v)
}

/// Shows `c` on `p` at this turn and returns whether the monster there is awake.
fn observe(
    m: &mut MonTrack,
    w: &mut World,
    v: &mut PublicView,
    p: Pos,
    c: char,
    turn: i32,
) -> Option<bool> {
    v.screen[p.0 as usize][p.1 as usize] = c;
    w.turn = turn;
    m.update(v, &Acc::default(), w);
    w.monsters.iter().find(|t| t.pos == p).and_then(|t| t.awake)
}

#[test]
fn a_monster_that_appears_on_empty_floor_is_not_yet_known_to_be_awake() {
    let p = (12, 41);
    for (c, item) in [
        ('O', false),
        ('P', false),
        ('X', false),
        ('K', false),
        ('K', true),
        ('F', false),
    ] {
        let (mut m, mut w, mut v) = scene(8, p);
        observe(&mut m, &mut w, &mut v, p, '.', 1);
        if item {
            Rc::make_mut(&mut w.map).items.insert(idx(p), '*');
        }
        assert_eq!(observe(&mut m, &mut w, &mut v, p, c, 2), None);
        // Three turns without a step look like sleep, except for a flytrap, which never moves.
        assert_eq!(
            observe(&mut m, &mut w, &mut v, p, c, 5),
            (c != 'F').then_some(false)
        );
    }
}

#[test]
fn two_monsters_of_one_kind_are_not_mistaken_for_one_that_moved() {
    let p = (5, 41);
    let (mut m, mut w, mut v) = scene(5, p);
    v.screen[5][40] = 'K';
    v.visible[idx((5, 40))] = true;
    observe(&mut m, &mut w, &mut v, p, ' ', 1);
    assert_eq!(observe(&mut m, &mut w, &mut v, p, 'K', 2), None);
}

#[test]
fn a_step_shows_a_monster_awake_until_it_stands_still_for_three_turns() {
    // The emu steps from (19,42) onto a floor cell the hero could already see.
    let p = (18, 43);
    let (mut m, mut w, mut v) = scene(1, p);
    v.screen[18][44] = '.';
    w.me.pos = (17, 44);
    v.screen[17][44] = '@';
    v.screen[19][42] = 'E';
    v.visible[idx((19, 42))] = true;
    observe(&mut m, &mut w, &mut v, p, '.', 286);
    v.screen[19][42] = '.';
    assert_eq!(observe(&mut m, &mut w, &mut v, p, 'E', 287), Some(true));
    for turn in 288..=290 {
        m.note_keys(".", "command");
        assert_eq!(
            observe(&mut m, &mut w, &mut v, p, 'E', turn),
            Some(turn < 290)
        );
    }
}

#[test]
fn a_fight_shows_a_monster_awake_and_a_scroll_of_hold_freezes_it() {
    let p = (16, 11);
    let (mut m, mut w, mut v) = scene(22, p);
    observe(&mut m, &mut w, &mut v, p, 'G', 1);
    m.note_keys("h", "command");
    w.turn = 2;
    m.update(&v, &events(&["hit"]), &mut w);
    m.note_keys(".", "command");
    assert_eq!(observe(&mut m, &mut w, &mut v, p, 'G', 3), Some(true));
    m.note_keys("r", "command");
    w.turn = 4;
    m.update(&v, &events(&["scr.hold"]), &mut w);
    assert_eq!(w.monsters[0].held, Some(true));
    assert_eq!(w.monsters[0].awake, Some(false));
    m.note_keys(".", "command");
    assert_eq!(observe(&mut m, &mut w, &mut v, p, 'G', 10), Some(false));
}

#[test]
fn a_still_monster_seems_asleep_until_it_is_attacked() {
    let p = (4, 6);
    let (mut m, mut w, mut v) = scene(1, p);
    assert_eq!(observe(&mut m, &mut w, &mut v, p, 'K', 1), None);
    assert_eq!(observe(&mut m, &mut w, &mut v, p, 'K', 4), Some(false));
    m.note_keys("h", "command");
    w.turn = 5;
    m.update(&v, &events(&["miss"]), &mut w);
    assert_eq!(w.monsters[0].awake, Some(true));
    m.note_keys(".", "command");
    assert_eq!(observe(&mut m, &mut w, &mut v, p, 'K', 7), Some(true));
    assert_eq!(observe(&mut m, &mut w, &mut v, p, 'K', 8), Some(false));
}
