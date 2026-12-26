//! Structured messages visible at the user interface.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Value {
    Text(String),
    Number(i64),
    Flag(bool),
    Record(Record),
    Tuple(Vec<Value>),
    None,
}

impl From<&str> for Value {
    fn from(s: &str) -> Self {
        Self::Text(s.to_owned())
    }
}
impl From<String> for Value {
    fn from(s: String) -> Self {
        Self::Text(s)
    }
}
impl From<i32> for Value {
    fn from(i: i32) -> Self {
        Self::Number(i64::from(i))
    }
}
impl From<bool> for Value {
    fn from(b: bool) -> Self {
        Self::Flag(b)
    }
}
impl From<Record> for Value {
    fn from(record: Record) -> Self {
        Self::Record(record)
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Record {
    pub id: &'static str,
    pub args: Vec<(&'static str, Value)>,
}

impl Record {
    pub fn new(id: &'static str) -> Self {
        Self {
            id,
            args: Vec::new(),
        }
    }

    pub fn arg(mut self, name: &'static str, value: impl Into<Value>) -> Self {
        self.args.push((name, value.into()));
        self
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Tag {
    Pending,
    Raw,
    Structured(Record),
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Part {
    pub tag: Tag,
    pub text: String,
    pub split: &'static str,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct MessageRecord {
    pub parts: Vec<Part>,
    pub capitalize: bool,
}
