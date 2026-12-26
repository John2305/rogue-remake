use super::*;
use crate::ai::cognition::map::LevelMap;
use crate::ai::model::Est;
use std::rc::Rc;

/// A walked passage on row 9 of level 5 with the hero at (9,45), dressed and unhurt.
fn world() -> World {
    let mut m = LevelMap::new();
    m.depth = 5;
    for x in 31..=60 {
        let i = idx((9, x));
        m.known[i] = 1;
        m.ground[i] = '#';
        m.pch[i] = '#';
        m.walk[i] = 1;
        m.stepok[i] = 1;
        m.stood[i] = 1;
    }
    m.here = Some(idx((9, 45)));
    let mut w = World::default();
    w.depth = 5;
    w.turn = 500;
    w.me.pos = (9, 45);
    w.me.hp = 20;
    w.me.max_hp = 20;
    w.me.armor = Some(PackItem {
        letter: 'a',
        cls: ']',
        count: 1,
        ..Default::default()
    });
    w.me.weapon = Some(PackItem {
        letter: 'b',
        cls: ')',
        count: 1,
        ..Default::default()
    });
    w.map = Rc::new(m);
    w
}

/// The hero at (4,4) inside a lit room (floor rows 3..=6, columns 3..=12) of level 5.
fn room_world() -> World {
    let mut m = LevelMap::new();
    m.depth = 5;
    for y in 2..=7 {
        for x in 2..=13 {
            let i = idx((y, x));
            let wall = y == 2 || y == 7 || x == 2 || x == 13;
            let ch = if !wall {
                '.'
            } else if y == 2 || y == 7 {
                '-'
            } else {
                '|'
            };
            m.known[i] = 1;
            m.ground[i] = ch;
            m.pch[i] = ch;
            if !wall {
                m.walk[i] = 1;
                m.stepok[i] = 1;
            }
        }
    }
    m.here = Some(idx((4, 4)));
    let mut w = world();
    w.me.pos = (4, 4);
    w.rooms = vec![(2, 2, 6, 12)];
    w.room_dark = vec![false];
    w.rooms_slot = vec![0];
    w.map = Rc::new(m);
    w
}

/// The passage on level 20, two unidentified wands and a griffin next to the hero.
fn chase() -> World {
    let mut w = world();
    w.depth = 20;
    w.pack = vec![wand('x'), wand('y')];
    w.monsters = vec![foe('G')];
    w.monsters[0].dmg = "1x5".into();
    w
}

fn tree(w: &World) -> Tree<'_> {
    Tree::new(w.map.nav(), idx(w.me.pos), &[], &[], false)
}

fn scroll(letter: char, which: Option<i32>) -> PackItem {
    PackItem {
        letter,
        cls: '?',
        count: 1,
        which,
        known: which.map(|_| true),
        ..Default::default()
    }
}

fn potion(letter: char, which: Option<i32>) -> PackItem {
    PackItem {
        cls: '!',
        ..scroll(letter, which)
    }
}

fn wand(letter: char) -> PackItem {
    PackItem {
        letter,
        cls: '/',
        count: 1,
        ..Default::default()
    }
}

fn exactly(n: f64) -> Est {
    Est {
        lo: n,
        mean: n,
        hi: n,
    }
}

fn mon(ident: i32, pos: Pos, visible: bool, awake: Option<bool>) -> Mon {
    Mon {
        ident,
        letter: 'K',
        kind: Some('K'),
        pos,
        visible,
        awake,
        hp: exactly(1.),
        lvl: 1,
        ac: 10,
        dmg: "0d0".into(),
        ..Default::default()
    }
}

/// An awake monster of the given kind, number 8, just east of the hero in the passage.
fn foe(kind: char) -> Mon {
    Mon {
        letter: kind,
        kind: Some(kind),
        ..mon(8, (9, 46), true, Some(true))
    }
}

const SWING: Intent = Intent::Attack {
    dir: 'l',
    target: Some(8),
};

fn zap(letter: char) -> Intent {
    Intent::Zap {
        dir: 'l',
        target: Some(8),
        letter,
    }
}

// Unknown scrolls and the known ones

#[test]
fn an_unknown_scroll_is_read_on_the_spot_early_and_only_at_the_stairs_later() {
    let mut w = world();
    w.pack = vec![scroll('c', None), scroll('d', None)];
    w.stairs = Some((9, 31));
    let mut p = Strategy::new();
    assert_eq!(p.trial_upkeep(&w).unwrap().intent, Intent::Read('c'));
    w.depth = 13;
    assert!(p.trial_upkeep(&w).is_none());
    assert!(p.trial_at_stairs(&w).is_none());
    w.stairs = Some(w.me.pos);
    assert_eq!(p.trial_at_stairs(&w).unwrap().intent, Intent::Read('c'));
}

#[test]
fn identify_goes_to_an_unknown_wand_with_charges_before_a_ring_on_early_levels() {
    let mut w = world();
    w.depth = 7;
    let shared = ItemFilter::Code(-2);
    let pick = |w: &World| identify_pick(w, Some(&shared));
    w.pack = vec![
        PackItem {
            cls: '=',
            ..scroll('j', None)
        },
        PackItem {
            cls: '=',
            ..scroll('m', None)
        },
        wand('s'),
    ];
    assert_eq!(pick(&w), Some('s'));
    // The prompt of a scroll that only takes rings.
    assert_eq!(identify_pick(&w, Some(&ItemFilter::Class('='))), Some('j'));
    w.pack[2].arm = Some(0);
    assert_eq!(pick(&w), Some('j'));
    w.pack[2].arm = None;
    w.pack[2].which = Some(k::WS_LIGHT);
    assert_eq!(pick(&w), Some('j'));
    w.pack[2].which = None;
    w.depth = 13;
    assert_eq!(pick(&w), Some('j'));
    w.depth = 12;
    assert_eq!(pick(&w), Some('s'));
    w.amulet = true;
    assert_eq!(pick(&w), Some('j'));
}

#[test]
fn a_known_magic_mapping_is_read_on_arrival_down_to_level_25() {
    let mut w = world();
    w.depth = 22;
    w.pack = vec![scroll('c', Some(k::S_MAP))];
    let t = tree(&w);
    let mut p = Strategy::new();
    assert_eq!(
        p.explore_map_scroll(&w, &t).unwrap().intent,
        Intent::Read('c')
    );
    let mut mid = w.clone();
    mid.depth = 15;
    assert!(p.explore_map_scroll(&mid, &t).is_some());
    let mut low = w.clone();
    low.depth = 26;
    assert!(p.explore_map_scroll(&low, &t).is_none());
    let mut known = w.clone();
    known.stairs = Some((9, 31));
    assert!(p.explore_map_scroll(&known, &t).is_none());
}

// Potions

#[test]
fn a_potion_tried_on_the_way_home_needs_quiet_good_odds_and_an_unknown_colour() {
    let mut p = Strategy::new();
    let mut w = world();
    w.depth = 20;
    w.turn = 100;
    w.level_turns = 15;
    w.me.hp = 55;
    w.me.max_hp = 55;
    w.amulet = true;
    w.pack = vec![PackItem {
        count: 2,
        ..potion('z', None)
    }];
    w.item_odds = vec![('z', vec![(k::P_HEALING, 0.7), (k::P_POISON, 0.3)])];
    assert_eq!(p.return_sample(&w).unwrap().intent, Intent::Quaff('z'));
    w.me.hp = 23;
    assert!(p.return_sample(&w).is_none());
    w.me.hp = 55;
    w.amulet = false;
    assert!(p.return_sample(&w).is_none());
    w.amulet = true;
    w.item_odds[0].1 = vec![(k::P_LSD, 0.85), (k::P_RAISE, 0.15)];
    assert!(p.return_sample(&w).is_none());
    w.pack[0].which = Some(k::P_HEALING);
    assert!(p.return_sample(&w).is_none());
}

#[test]
fn a_colour_that_may_blind_waits_until_a_cure_is_known() {
    let mut w = world();
    w.depth = 15;
    w.stairs = Some(w.me.pos);
    w.me.max_str = 16;
    w.me.strength = 9;
    w.pack = vec![potion('c', None)];
    w.item_odds = vec![(
        'c',
        vec![
            (k::P_RESTORE, 0.55),
            (k::P_BLIND, 0.05),
            (k::P_HEALING, 0.4),
        ],
    )];
    let mut p = Strategy::new();
    assert!(p.trial_at_stairs(&w).is_none());
    w.pack.push(potion('h', Some(k::P_XHEAL)));
    assert_eq!(p.trial_at_stairs(&w).unwrap().intent, Intent::Quaff('c'));
}

#[test]
fn poison_against_hallucination_must_keep_every_combat_bonus() {
    let mut w = world();
    w.me.halluc = Some(true);
    w.me.strength = 12;
    w.extra = fields!("halluc_wait_lo"=>500);
    w.pack.push(potion('q', Some(k::P_POISON)));
    let mut p = Strategy::new();
    assert_eq!(p.short_recovery(&w).unwrap().intent, Intent::Quaff('q'));
    // Losing one to three points would cost a bonus here.
    for s in [6, 9, 16, 17, 19] {
        w.me.strength = s;
        assert!(p.short_recovery(&w).is_none());
    }
    w.me.strength = 15;
    w.me.rings.push(PackItem {
        cls: '=',
        which: Some(k::R_SUSTSTR),
        ..Default::default()
    });
    assert!(p.short_recovery(&w).is_none());
    w.pack.push(potion('c', Some(k::P_XHEAL)));
    assert_eq!(p.short_recovery(&w).unwrap().intent, Intent::Quaff('c'));
}

#[test]
fn a_strong_hero_leaves_a_single_potion_that_is_more_likely_to_harm() {
    let mut w = world();
    w.depth = 12;
    w.stairs = Some(w.me.pos);
    w.me.max_str = 17;
    w.me.strength = 17;
    let pot = potion('z', None);
    w.item_odds = vec![('z', vec![(k::P_POISON, 0.5), (k::P_RESTORE, 0.5)])];
    let mut p = Strategy::new();
    assert!(p.keep_dose(&w, &pot));
    // Some strength to win back.
    w.me.strength = 16;
    assert!(!p.keep_dose(&w, &pot));
    // A known remedy for the poison.
    w.me.strength = 17;
    w.pack.push(potion('r', Some(k::P_RESTORE)));
    assert!(!p.keep_dose(&w, &pot));
    w.pack.pop();
    w.item_odds[0].1 = vec![(k::P_STRENGTH, 0.25), (k::P_HEALING, 0.75)];
    assert!(!p.keep_dose(&w, &pot));
}

#[test]
fn a_very_weak_hero_risks_one_unknown_colour_at_the_stairs() {
    let mut w = world();
    w.depth = 8;
    w.me.strength = 5;
    w.me.max_str = 16;
    w.me.food.lo = 1200.;
    w.stairs = Some(w.me.pos);
    w.pack.push(potion('d', None));
    w.item_odds.push((
        'd',
        vec![
            (k::P_RESTORE, 0.15),
            (k::P_BLIND, 0.04),
            (k::P_LSD, 0.05),
            (k::P_HEALING, 0.32),
            (k::P_MFIND, 0.44),
        ],
    ));
    let mut p = Strategy::new();
    assert_eq!(p.recovery_bid(&w).unwrap().intent, Intent::Quaff('d'));
    assert!(p.recovery_bid(&w).is_none(), "once a level");
    for j in 0..7 {
        let mut v = w.clone();
        match j {
            0 => v.amulet = true,
            1 => v.stairs = None,
            2 => v.me.food.lo = 150.,
            3 => v.me.halluc = Some(true),
            4 => v.me.strength = 12,
            5 => v.pack.push(potion('h', Some(k::P_HEALING))),
            _ => v.item_odds.clear(),
        }
        assert!(Strategy::new().recovery_bid(&v).is_none(), "case {j}");
    }
}

#[test]
fn a_spare_dose_allows_a_quiet_trial_on_the_middle_levels() {
    let mut w = world();
    w.depth = 11;
    w.me.strength = 16;
    w.me.max_str = 16;
    w.me.food.lo = 1250.;
    w.pack.push(PackItem {
        count: 2,
        ..potion('d', None)
    });
    w.item_odds.push((
        'd',
        vec![
            (k::P_STRENGTH, 0.21),
            (k::P_BLIND, 0.04),
            (k::P_LSD, 0.08),
            (k::P_POISON, 0.05),
            (k::P_HEALING, 0.62),
        ],
    ));
    let mut p = Strategy::new();
    assert_eq!(p.trial_upkeep(&w).unwrap().intent, Intent::Quaff('d'));
    assert!(p.stack_trial(&w).is_none(), "once a level");
    for j in 0..12 {
        let mut v = w.clone();
        match j {
            0 => v.amulet = true,
            1 => v.depth = 10,
            2 => v.depth = 17,
            3 => v.me.food.lo = 120.,
            4 => v.me.hp = 17,
            5 => v.me.strength = 17,
            6 => v.pack[0].count = 1,
            7 => v.pack[0].which = Some(k::P_LSD),
            8 => v.item_odds[0].1[2].1 = 0.17,
            9 => v.item_odds[0].1[1].1 = 0.11,
            10 => v.item_odds[0].1[3].1 = 0.15,
            _ => v.item_odds.clear(),
        }
        assert!(Strategy::new().stack_trial(&v).is_none(), "case {j}");
    }
}

#[test]
fn a_trial_at_the_stairs_counts_on_other_colours_for_the_cure() {
    let mut w = world();
    w.depth = 10;
    w.me.strength = 12;
    w.me.max_str = 16;
    for letter in "fgh".chars() {
        w.pack.push(PackItem {
            count: if letter == 'f' { 3 } else { 1 },
            ..potion(letter, None)
        });
        w.item_odds.push((
            letter,
            vec![
                (k::P_RESTORE, 0.24),
                (k::P_BLIND, 0.03),
                (k::P_LSD, 0.05),
                (k::P_HEALING, 0.29),
                (k::P_MFIND, 0.39),
            ],
        ));
    }
    w.pack.push(PackItem {
        cls: ':',
        count: 1,
        letter: 'r',
        ..Default::default()
    });
    let mut p = Strategy::new();
    assert!(p.trial_upkeep(&w).is_none());
    w.stairs = Some(w.me.pos);
    assert_eq!(p.trial_at_stairs(&w).unwrap().intent, Intent::Quaff('f'));
    assert!(p.trial_at_stairs(&w).is_none(), "once a level");
    for j in 0..11 {
        let mut v = w.clone();
        match j {
            0 => v.me.strength = 16,
            1 => v.pack[0].count = 1,
            2 => v.item_odds[0].1 = vec![(k::P_BLIND, 0.2), (k::P_RESTORE, 0.8)],
            3 => v.item_odds[0].1 = vec![(k::P_LSD, 0.2), (k::P_RESTORE, 0.77), (k::P_BLIND, 0.03)],
            4 => v.item_odds[1].1 = vec![(k::P_POISON, 1.)],
            5 => v.me.halluc = Some(true),
            6 => v.depth = 13,
            7 => v.amulet = true,
            8 => v.me.hp = 12,
            9 => v.monsters.push(mon(11, (9, 48), true, Some(false))),
            // Without the ration.
            _ => {
                v.pack.pop();
            }
        }
        assert!(Strategy::new().sample_trial(&v).is_none(), "case {j}");
    }
}

#[test]
fn known_strength_is_drunk_at_once_but_lost_strength_is_restored_first() {
    let mut w = world();
    w.depth = 9;
    w.me.strength = 14;
    w.me.max_str = 16;
    w.pack.push(potion('g', Some(k::P_STRENGTH)));
    let mut p = Strategy::new();
    assert_eq!(p.potion_upkeep(&w).unwrap().intent, Intent::Quaff('g'));
    w.pack.push(potion('h', Some(k::P_RESTORE)));
    assert_eq!(p.potion_upkeep(&w).unwrap().intent, Intent::Quaff('h'));
    w.me.strength = 16;
    assert_eq!(p.potion_upkeep(&w).unwrap().intent, Intent::Quaff('g'));
}

// Unknown wands in a fight

#[test]
fn a_wand_that_did_not_stop_a_foe_is_not_tried_again_on_that_foe() {
    let mut w = world();
    w.depth = 13;
    w.pack = vec![wand('x'), wand('y')];
    w.monsters = vec![foe('T')];
    let mut p = Strategy::new();
    let mut info = use_info("zap", "unknown wand", "gamble.zap", 0., 0., false);
    p.items_record_trial_use(&w, &info, 'x');
    assert!(p.items.trial.replies.is_empty());
    info.set("trial_contact", 8);
    p.items_record_trial_use(&w, &info, 'x');
    w.turn += 1;
    w.events = vec!["hit".into(), "miss".into()];
    p.items_trial_tick(&w);
    assert!(p.answered_wand(&w, &w.pack[0], true));
    assert!(!p.answered_wand(&w, &w.pack[1], true));
    assert!(!p.answered_wand(&w, &w.pack[0], false));
    w.turn += 1;
    w.events = vec!["hit".into()];
    p.items_trial_tick(&w);
    assert!(p.answered_wand(&w, &w.pack[0], true));
    for change in 0..6 {
        let mut v = w.clone();
        match change {
            0 => v.me.pos.0 += 1,
            1 => v.monsters[0].ident += 1,
            2 => v.monsters[0].visible = false,
            3 => v.monsters.push(mon(9, (9, 44), true, Some(true))),
            4 => v.me.halluc = Some(true),
            _ => v.depth += 1,
        }
        assert!(!p.answered_wand(&v, &v.pack[0], true), "case {change}");
    }
    // Losing sight of the foe for a turn ends it.
    w.monsters[0].visible = false;
    p.items_trial_tick(&w);
    w.monsters[0].visible = true;
    assert!(!p.answered_wand(&w, &w.pack[0], true));
    // A zap with a message of its own says nothing about the reply.
    p.items_record_trial_use(&w, &info, 'x');
    w.turn += 1;
    w.events = vec!["zap.nothing".into(), "hit".into()];
    p.items_trial_tick(&w);
    assert!(p.items.trial.replies.is_empty());
}

#[test]
fn the_unknown_wand_just_zapped_rests_for_one_turn_on_the_way_down() {
    let mut w = world();
    let (a, b) = (wand('a'), wand('b'));
    let p = Strategy::new();
    w.extra = fields!("last_zap_letter" => "a");
    for depth in [13, 17] {
        w.depth = depth;
        assert!(p.pause_wand(&w, &a, true));
        assert!(!p.pause_wand(&w, &a, false));
        assert!(!p.pause_wand(&w, &b, true));
    }
    w.depth = k::AMULETLEVEL;
    assert!(!p.pause_wand(&w, &a, true));
    w.depth = 17;
    w.amulet = true;
    assert!(!p.pause_wand(&w, &a, true));
    w.amulet = false;
    w.extra = Value::object();
    assert!(!p.pause_wand(&w, &a, true));
}

#[test]
fn a_foe_just_sent_away_is_not_sent_away_again_until_the_time_is_up() {
    let mut w = world();
    w.depth = 22;
    w.me.hp = 10;
    let foe = Mon {
        ident: 7,
        ..foe('G')
    };
    let away = PackItem {
        arm: Some(2),
        which: Some(k::WS_TELAWAY),
        ..wand('o')
    };
    let mut tool = Tool::new("wand.away", 2, 0.9, &away, "wand.away");
    tool.dir = Some('l');
    tool.target = Some(foe.ident);
    let allowed = |end: i32| {
        let mut p = Strategy::new();
        p.kit.clock = Some((w.depth, end, Some(foe.ident)));
        !p.kit_adjust(&w, &[&foe], vec![tool.clone()], 2).is_empty()
    };
    assert!(!allowed(w.turn + 5));
    assert!(allowed(w.turn));
}

// The rhythm of a foe that seems to act every other turn

#[test]
fn a_swing_without_an_answer_suggests_a_slow_foe() {
    let mut w = world();
    w.depth = 17;
    w.monsters = vec![foe('U')];
    let mut p = Strategy::new();
    p.note_beat(
        &w,
        &Intent::Attack {
            dir: 'h',
            target: Some(8),
        },
    );
    assert!(p.items.trial.beat.is_none());
    p.note_beat(&w, &SWING);
    w.turn += 1;
    w.events = vec!["hit".into()];
    assert_eq!(p.apparent_turn(&w, &w.monsters[0]), Some(true));
    for change in 0..10 {
        let mut v = w.clone();
        match change {
            0 => v.turn += 1,
            1 => v.me.can_confuse = Some(true),
            2 => v.monsters[0].ident += 1,
            3 => v.monsters[0].visible = false,
            4 => v.events.push("miss".into()),
            5 => v.me.hp -= 1,
            6 => v.monsters[0].pos = (9, 44),
            7 => v.me.hasted = Some(true),
            8 => v.me.confused = Some(true),
            _ => v.monsters.push(mon(9, (9, 42), true, Some(true))),
        }
        assert_eq!(p.apparent_turn(&v, &v.monsters[0]), None, "case {change}");
    }
    // Step back before its turn. It follows without a blow, then it is our turn to strike.
    let act = p.kit_hit_run(&w, &tree(&w), &[&w.monsters[0]]).unwrap();
    assert!(matches!(act.intent, Intent::Step('h')));
    p.note_beat(&w, &act.intent);
    w.turn += 1;
    w.me.pos = (9, 44);
    w.monsters[0].pos = (9, 45);
    w.events.clear();
    assert_eq!(p.apparent_turn(&w, &w.monsters[0]), Some(false));
    p.note_beat(&w, &SWING);
    w.turn += 1;
    w.events = vec!["miss".into(), "miss".into()];
    assert_eq!(p.apparent_turn(&w, &w.monsters[0]), None);
}

#[test]
fn a_griffin_that_strikes_out_of_turn_ends_the_rhythm() {
    let mut w = world();
    w.depth = 21;
    w.pack = vec![wand('x')];
    w.monsters = vec![foe('G')];
    let mut p = Strategy::new();
    p.note_beat(&w, &zap('x'));
    assert!(p.items.trial.beat.is_none());
    p.note_beat(&w, &SWING);
    w.turn += 1;
    w.events = vec!["hit".into()];
    assert_eq!(p.apparent_turn(&w, &w.monsters[0]), Some(true));
    p.note_beat(&w, &Intent::Step('h'));
    w.turn += 1;
    w.me.pos = (9, 44);
    w.monsters[0].pos = (9, 45);
    w.events = vec!["miss".into()];
    assert_eq!(p.apparent_turn(&w, &w.monsters[0]), None);
}

#[test]
fn a_known_slow_that_drew_a_single_reply_allows_the_first_swing() {
    let mut w = chase();
    w.pack[0].which = Some(k::WS_SLOW_M);
    let mut p = Strategy::new();
    p.note_beat(&w, &zap('x'));
    w.turn += 1;
    w.events = vec!["hit".into()];
    w.me.hp -= 6;
    assert_eq!(p.apparent_turn(&w, &w.monsters[0]), None);
    p.slow_at.insert(8, w.turn - 1);
    assert_eq!(p.apparent_turn(&w, &w.monsters[0]), Some(false));
    for j in 0..11 {
        let mut a = w.clone();
        match j {
            0 => a.me.pos.1 -= 1,
            1 => a.turn += 1,
            2 => a.events.push("hit".into()),
            3 => a.events = vec!["zap.nothing".into()],
            4 => a.me.confused = Some(true),
            5 => a.monsters[0].visible = false,
            6 => a.monsters[0].ident += 1,
            7 => a.amulet = true,
            8 => a.stairs = Some(a.me.pos),
            9 => a.monsters[0].hasted = Some(true),
            _ => a.monsters.push(mon(17, (9, 43), true, Some(true))),
        }
        assert_eq!(p.apparent_turn(&a, &a.monsters[0]), None, "case {j}");
    }
    p.note_beat(&w, &SWING);
    w.turn += 1;
    assert_eq!(p.apparent_turn(&w, &w.monsters[0]), Some(true));
    w.me.hp -= 1;
    assert_eq!(p.apparent_turn(&w, &w.monsters[0]), None);
}

#[test]
fn stepping_back_around_a_corner_keeps_the_rhythm() {
    let mut w = chase();
    w.me.pos = (9, 31);
    w.monsters[0].pos = (9, 32);
    let map = Rc::make_mut(&mut w.map);
    map.here = Some(idx(w.me.pos));
    for y in 10..=14 {
        let i = idx((y, 31));
        map.known[i] = 1;
        map.ground[i] = '#';
        map.pch[i] = '#';
        map.walk[i] = 1;
        map.stepok[i] = 1;
        map.stood[i] = 1;
    }
    let mut p = Strategy::new();
    p.note_beat(&w, &SWING);
    w.turn += 1;
    w.events = vec!["hit".into()];
    let m = &w.monsters[0];
    // With the corner open the foe could cut across it.
    let mut open = w.clone();
    Rc::make_mut(&mut open.map).stepok[idx((10, 32))] = 1;
    assert!(p.kit_hit_run(&open, &tree(&open), &[m]).is_none());
    let action = p.kit_hit_run(&w, &tree(&w), &[m]).unwrap();
    assert!(matches!(action.intent, Intent::Step('j')));
    p.note_beat(&w, &action.intent);
    w.turn += 1;
    w.me.pos = (10, 31);
    w.monsters[0].pos = (9, 31);
    w.events.clear();
    assert_eq!(p.apparent_turn(&w, &w.monsters[0]), Some(false));
    w.events.push("miss".into());
    assert_eq!(p.apparent_turn(&w, &w.monsters[0]), None);
}

#[test]
fn a_free_turn_at_the_wall_is_spent_stepping_around_the_foe() {
    let mut w = room_world();
    w.depth = 20;
    w.me.pos = (3, 7);
    Rc::make_mut(&mut w.map).here = Some(idx(w.me.pos));
    w.monsters.push(Mon {
        pos: (4, 7),
        hp: exactly(55.),
        ..foe('U')
    });
    w.pack = vec![PackItem {
        which: Some(k::WS_SLOW_M),
        ..wand('x')
    }];
    let mut p = Strategy::new();
    p.note_beat(
        &w,
        &Intent::Zap {
            dir: 'j',
            target: Some(8),
            letter: 'x',
        },
    );
    p.slow_at.insert(8, w.turn);
    w.turn += 1;
    w.events = vec!["miss".into()];
    let action = p.kit_hit_run(&w, &tree(&w), &[&w.monsters[0]]).unwrap();
    let Intent::Step(dir) = action.intent else {
        panic!("expected a sidestep")
    };
    p.note_beat(&w, &action.intent);
    w.me.pos = nav::step(w.me.pos, dir).unwrap();
    assert!(nav::can_step(w.map.nav(), w.me.pos, w.monsters[0].pos));
    w.turn += 1;
    assert_eq!(p.apparent_turn(&w, &w.monsters[0]), None);
    w.events.clear();
    assert_eq!(p.apparent_turn(&w, &w.monsters[0]), Some(true));
    let back = p.kit_hit_run(&w, &tree(&w), &[&w.monsters[0]]).unwrap();
    let Intent::Step(dir) = back.intent else {
        panic!("expected a retreat")
    };
    assert_eq!(
        nav::chebyshev(nav::step(w.me.pos, dir).unwrap(), w.monsters[0].pos),
        2
    );
    w.me.hp -= 1;
    assert_eq!(p.apparent_turn(&w, &w.monsters[0]), None);
}

#[test]
fn a_swing_replaces_a_second_zap_after_a_single_reply_on_the_amulet_level() {
    let mut w = chase();
    w.depth = k::AMULETLEVEL;
    let mut p = Strategy::new();
    let d = Decision::new(zap('x'), "gamble.zap");
    p.note_beat(&w, &d.intent);
    w.turn += 1;
    w.events = vec!["hit".into()];
    w.me.hp -= 9;
    w.extra = fields!("last_zap"=>"x");
    for j in 0..15 {
        let mut a = w.clone();
        let mut b = d.clone();
        match j {
            0 => a.me.pos.1 -= 1,
            1 => a.turn += 1,
            2 => a.me.confused = Some(true),
            3 => a.monsters[0].ident += 1,
            4 => a.monsters[0].visible = false,
            5 => a.events.push("miss".into()),
            6 => a.events.clear(),
            7 => a.pack[0].which = Some(k::WS_SLOW_M),
            8 => a.pack[0].arm = Some(0),
            9 => b.thought.id = "zap.poly".into(),
            10 => a.extra = fields!("last_zap"=>"y"),
            11 => {
                b.intent = Intent::Zap {
                    dir: 'h',
                    target: Some(8),
                    letter: 'x',
                }
            }
            12 => a.me.halluc = Some(true),
            13 => a.monsters[0] = foe('J'),
            _ => a.monsters.push(mon(9, (9, 44), true, Some(true))),
        }
        assert!(p.swing_probe(&a, &b).is_none(), "case {j}");
    }
    assert!(p.apparent_turn(&w, &w.monsters[0]).is_none());
    let next = p.swing_probe(&w, &d).unwrap();
    assert_eq!(next.intent, SWING);
    assert!(next.info.is_none());
    p.note_beat(&w, &next.intent);
    w.turn += 1;
    w.events = vec!["miss".into()];
    assert_eq!(p.apparent_turn(&w, &w.monsters[0]), Some(true));
    w.events.push("hit".into());
    assert_eq!(p.apparent_turn(&w, &w.monsters[0]), None);
}

#[test]
fn an_unanswered_swing_turns_a_desperate_zap_into_a_step_back() {
    for (depth, amulet, expected) in [
        (23, false, false),
        (26, false, true),
        (23, true, true),
        (12, true, false),
    ] {
        let mut w = world();
        w.depth = depth;
        w.amulet = amulet;
        w.pack = vec![wand('x')];
        w.monsters = vec![foe('J')];
        let mut p = Strategy::new();
        let d = Decision::new(zap('x'), "gamble.zap");
        p.note_beat(&w, &d.intent);
        w.turn += 1;
        w.events = vec!["miss".into()];
        w.extra = fields!("last_zap"=>"x");
        assert_eq!(p.swing_probe(&w, &d).is_some(), expected);
        p.note_beat(&w, &SWING);
        w.turn += 1;
        let t = tree(&w);
        let hot = [&w.monsters[0]];
        // A known escape always goes first.
        let escape = Decision::new(Intent::Read('s'), "read.teleport");
        assert_eq!(
            p.probe_retreat(&w, &t, &hot, Some(escape.clone())),
            Some(escape)
        );
        let a = p.probe_retreat(&w, &t, &hot, Some(d.clone())).unwrap();
        assert_eq!(matches!(a.intent, Intent::Step('h')), expected);
        let mut reply = w.clone();
        reply.events.push("miss".into());
        let after = [&reply.monsters[0]];
        assert_eq!(
            p.probe_retreat(&reply, &tree(&reply), &after, Some(d.clone())),
            Some(d)
        );
    }
}
