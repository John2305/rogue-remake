//! Public input prompt and its inventory filter.
use crate::messages::Record;

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum ItemFilter {
    Class(char),
    Code(i32),
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Request {
    pub kind: &'static str,
    pub prompt: String,
    pub item_type: Option<ItemFilter>,
    pub lines: Vec<String>,
    pub text: String,
    pub cursor: i32,
    pub line_records: Vec<Option<Record>>,
}

impl Request {
    pub fn new(kind: &'static str, prompt: String) -> Self {
        Self {
            kind,
            prompt,
            item_type: None,
            lines: Vec::new(),
            text: String::new(),
            cursor: -1,
            line_records: Vec::new(),
        }
    }
}
