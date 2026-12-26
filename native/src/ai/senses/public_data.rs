//! Data reported by the visible interface and accumulated between decisions.
use crate::ai::nav::Pos;
use crate::input::Request;
use crate::messages::{MessageRecord, Record};

#[derive(Clone, Debug, PartialEq)]
pub struct InvLine {
    pub letter: char,
    pub name: String,
    pub type_char: char,
    pub in_use: &'static str,
    pub name_record: Record,
    pub appearance: String,
}
#[derive(Clone, Debug, PartialEq)]
pub struct Discovery {
    pub appearance: String,
    pub name: Option<String>,
    pub guess: Option<String>,
}
#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct PublicStatus {
    pub level: i32,
    pub gold: i32,
    pub hp: i32,
    pub max_hp: i32,
    pub strength: i32,
    pub max_str: i32,
    pub arm: i32,
    pub exp_level: i32,
    pub exp: i32,
    pub hunger: String,
}
#[derive(Clone, Debug)]
pub struct PublicView {
    pub screen: Vec<Vec<char>>,
    pub standout: Vec<Pos>,
    pub visible: Vec<bool>,
    pub status: PublicStatus,
    pub inventory: Vec<InvLine>,
    pub discoveries: Vec<(char, Vec<Discovery>)>,
    pub waiting: Request,
    pub row0_record: Option<MessageRecord>,
    pub hunger_left: Option<i32>,
}
/// What one input brought: the messages and how many turns passed.
#[derive(Clone, Debug)]
pub struct StepResult {
    pub messages: Vec<String>,
    pub turns: i32,
    pub message_records: Vec<MessageRecord>,
}
/// The same, added up since the last decision.
#[derive(Clone, Debug, Default)]
pub struct Acc {
    pub message_records: Vec<MessageRecord>,
    pub turns: i32,
}

impl Acc {
    pub fn append(&mut self, result: &StepResult) {
        self.message_records
            .extend_from_slice(&result.message_records);
        self.turns += result.turns;
    }
}

/// Everything the player learns between two commands.
#[derive(Clone, Debug)]
pub struct Observation {
    pub view: PublicView,
    pub result: Option<StepResult>,
    pub acc: Acc,
}
