//! Blows that arrive while the hero cannot trust the looks of things.
use super::*;
use crate::ai::cognition::test_support::{events, frame};
use crate::messages::{MessageRecord, Part, Tag};
use std::rc::Rc;

/// "The <name> hits you" once for each blow, or "something hits you" without a name.
fn blows(name: Option<&'static str>, count: usize) -> Acc {
    let er = Record::new("monster");
    let er = match name {
        Some(n) => er.arg("name", n),
        None => er.arg("unseen", true),
    };
    let part = Part {
        tag: Tag::Structured(Record::new("hit").arg("er", er).arg("ee", Arg::None)),
        text: String::new(),
        split: "",
    };
    let message = MessageRecord {
        parts: vec![part],
        capitalize: false,
    };
    Acc {
        turns: 1,
        message_records: vec![message; count],
        ..Acc::default()
    }
}

/// The hero at (8, 20) on level 21, the squares beside him known ground.
fn scene(walks_to_heal: bool, beside: &[Pos]) -> (MonTrack, World, PublicView) {
    let mut m = MonTrack::new();
    m.new_level();
    let mut w = World {
        depth: 21,
        max_depth: 21,
        walks_to_heal,
        extra: Value::object(),
        ..Default::default()
    };
    w.me.pos = (8, 20);
    let mut v = frame(w.me.pos);
    let map = Rc::make_mut(&mut w.map);
    for &p in beside {
        map.known[idx(p)] = 1;
        map.ground[idx(p)] = '.';
        v.visible[idx(p)] = true;
    }
    (m, w, v)
}

/// Something stands beside the hero for six turns. While he hallucinates it changes its looks
/// every turn.
fn stand(walks_to_heal: bool, halluc: bool, news: impl Fn(i32) -> Acc) -> (MonTrack, World) {
    let (mut m, mut w, mut v) = scene(walks_to_heal, &[(8, 21)]);
    w.me.halluc = Some(halluc);
    for (turn, c) in (1..).zip(['G', 'K', 'S', 'X', 'B', 'T']) {
        v.screen[8][21] = if halluc { c } else { 'G' };
        w.turn = turn;
        m.note_keys(".", "command");
        m.update(&v, &news(turn), &mut w);
    }
    (m, w)
}

#[test]
fn a_blow_with_a_made_up_name_still_comes_from_the_visible_neighbour() {
    let named = |_| blows(Some("bat"), 1);
    let (_, w) = stand(false, true, named);
    assert_eq!(
        w.monsters[0].awake,
        Some(false),
        "it stood still while it fought"
    );
    let (m, w) = stand(true, true, named);
    assert_eq!(w.monsters[0].awake, Some(true));
    assert!(m.unseen_hits.is_empty());
}

#[test]
fn a_sleeper_next_to_the_hero_does_not_hide_an_unseen_attacker() {
    let late = |turn| {
        if turn == 6 {
            blows(None, 1)
        } else {
            events(&[])
        }
    };
    for halluc in [false, true] {
        let (m, w) = stand(false, halluc, late);
        assert_eq!(w.monsters[0].awake, Some(false));
        assert!(m.unseen_hits.is_empty());
        let (m, w) = stand(true, halluc, late);
        assert_eq!(w.monsters[0].awake, Some(false));
        assert_eq!(m.unseen_hits, [6]);
    }
}

/// Griffins on both sides of the hero for six turns, `strikes` of them hit him in each. Who is
/// awake?
fn between(walks_to_heal: bool, strikes: usize) -> Vec<Option<bool>> {
    let sides = [(8, 19), (8, 21)];
    let (mut m, mut w, mut v) = scene(walks_to_heal, &sides);
    for (y, x) in sides {
        v.screen[y as usize][x as usize] = 'G';
    }
    for turn in 1..=6 {
        w.turn = turn;
        m.note_keys(".", "command");
        m.update(&v, &blows(Some("griffin"), strikes), &mut w);
    }
    w.monsters.iter().map(|m| m.awake).collect()
}

#[test]
fn two_griffins_that_strike_from_both_sides_are_not_asleep() {
    assert_eq!(
        between(false, 2),
        [Some(false); 2],
        "he sat down to rest between them"
    );
    assert_eq!(between(true, 2), [Some(true); 2]);
    // One message a turn: one of them fights, nobody can say which.
    assert!(!between(true, 1).contains(&Some(false)));
    // Silence: they may be sleepers after all.
    assert_eq!(between(true, 0), [Some(false); 2]);
}
