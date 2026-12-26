//! Small screens and message lists shared by the cognition tests.
use crate::ai::nav::{CELLS, Pos, W, idx};
use crate::ai::senses::{Acc, PublicStatus, PublicView};
use crate::input::Request;
use crate::messages::{MessageRecord, Part, Record, Tag};

/// An empty screen with only the hero on it, waiting for a command.
pub(super) fn frame(hero: Pos) -> PublicView {
    let mut screen = vec![vec![' '; W]; CELLS / W];
    let mut visible = vec![false; CELLS];
    screen[hero.0 as usize][hero.1 as usize] = '@';
    visible[idx(hero)] = true;
    PublicView {
        screen,
        visible,
        standout: vec![],
        status: PublicStatus {
            level: 1,
            hp: 12,
            max_hp: 12,
            ..Default::default()
        },
        inventory: vec![],
        discoveries: vec![],
        waiting: Request::new("command", String::new()),
        row0_record: None,
        hunger_left: None,
    }
}

/// One turn in which the game printed these messages.
pub(super) fn events(ids: &[&'static str]) -> Acc {
    Acc {
        turns: 1,
        message_records: ids
            .iter()
            .map(|&id| MessageRecord {
                parts: vec![Part {
                    tag: Tag::Structured(Record::new(id)),
                    text: String::new(),
                    split: "",
                }],
                capitalize: false,
            })
            .collect(),
        ..Default::default()
    }
}
