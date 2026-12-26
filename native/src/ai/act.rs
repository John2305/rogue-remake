//! Strategy decisions and their exact input chunks at Rogue's command and prompt boundaries.
use super::nav::Pos;
use super::value::Value;
use crate::input::{ItemFilter, Request};

pub const CTRL_C: &str = "\x03";
pub const ESC: &str = "\x1b";

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Intent {
    Step(char),
    Attack {
        dir: char,
        target: Option<i32>,
    },
    Rest(i32),
    Search(i32),
    Descend,
    Ascend,
    Eat(char),
    Wield(char),
    Throw {
        dir: char,
        letter: char,
        target: Option<i32>,
    },
    Quaff(char),
    Read(char),
    Wear(char),
    TakeOff,
    Drop(char),
    Zap {
        dir: char,
        letter: char,
        target: Option<i32>,
    },
    PutOn {
        letter: char,
        hand: char,
    },
    RemoveRing(char),
    StepOver(char),
    Quit(String),
}

#[derive(Clone, Debug, PartialEq)]
pub struct Thought {
    pub id: String,
    pub args: Value,
}
impl Thought {
    pub fn new(id: impl Into<String>) -> Self {
        Self {
            id: id.into(),
            args: Value::object(),
        }
    }
    pub fn with(mut self, name: &str, value: impl Into<Value>) -> Self {
        self.args.set(name, value);
        self
    }
}

#[derive(Clone, Debug, PartialEq, Eq, Hash, Ord, PartialOrd)]
pub enum GoalPart {
    Text(String),
    Number(i32),
    Position(Pos),
    Null,
}

#[derive(Clone, Debug, PartialEq, Eq, Hash, Ord, PartialOrd)]
pub struct Goal(pub Vec<GoalPart>);
impl Goal {
    pub fn at(kind: &str, pos: Pos) -> Self {
        Self(vec![GoalPart::Text(kind.into()), GoalPart::Position(pos)])
    }
    pub fn numbered(kind: &str, number: i32) -> Self {
        Self(vec![GoalPart::Text(kind.into()), GoalPart::Number(number)])
    }
    pub fn kind(&self) -> &str {
        if let Some(GoalPart::Text(s)) = self.0.first() {
            s
        } else {
            ""
        }
    }
}

#[derive(Clone, Debug, PartialEq)]
pub struct Decision {
    pub intent: Intent,
    pub thought: Thought,
    pub goal: Option<Goal>,
    pub progress: bool,
    pub rule: String,
    pub info: Option<Value>,
}
impl Decision {
    pub fn new(intent: Intent, thought: impl Into<String>) -> Self {
        Self {
            intent,
            thought: Thought::new(thought),
            goal: None,
            progress: false,
            rule: String::new(),
            info: None,
        }
    }
}

/// The item a decision uses: the verb and the item's name.
pub fn use_info(verb: &str, key: &str) -> Value {
    Value::fields([("item_use", verb.into()), ("key", key.into())])
}

#[derive(Clone, Debug, Default, PartialEq)]
pub struct Pending {
    pub answers: Vec<(String, String)>,
    pub trial_use: Option<Value>,
}
impl Pending {
    pub fn set(&mut self, kind: &str, answer: impl Into<String>) {
        let answer = answer.into();
        if let Some((_, v)) = self.answers.iter_mut().find(|(k, _)| k == kind) {
            *v = answer;
        } else {
            self.answers.push((kind.into(), answer));
        }
    }
    fn take(&mut self, kind: &str) -> Option<String> {
        let i = self.answers.iter().position(|(k, _)| k == kind)?;
        Some(self.answers.remove(i).1)
    }
}

pub fn keys_for(intent: &Intent) -> (String, Pending) {
    let mut pending = Pending::default();
    let command = match *intent {
        Intent::Step(dir) | Intent::Attack { dir, .. } => dir,
        Intent::Rest(n) | Intent::Search(n) => {
            return (if n <= 1 { "s".into() } else { format!("{n}s") }, pending);
        }
        Intent::Descend => '>',
        Intent::Ascend => '<',
        Intent::TakeOff => 'T',
        Intent::Eat(letter)
        | Intent::Wield(letter)
        | Intent::Quaff(letter)
        | Intent::Read(letter)
        | Intent::Wear(letter)
        | Intent::Drop(letter) => {
            pending.set("item", letter);
            match intent {
                Intent::Eat(_) => 'e',
                Intent::Wield(_) => 'w',
                Intent::Quaff(_) => 'q',
                Intent::Read(_) => 'r',
                Intent::Wear(_) => 'W',
                _ => 'd',
            }
        }
        Intent::Throw { dir, letter, .. } | Intent::Zap { dir, letter, .. } => {
            pending.set("direction", dir);
            pending.set("item", letter);
            if matches!(intent, Intent::Throw { .. }) {
                't'
            } else {
                'z'
            }
        }
        Intent::PutOn { letter, hand } => {
            pending.set("item", letter);
            pending.set("hand", hand);
            'P'
        }
        Intent::RemoveRing(hand) => {
            pending.set("hand", hand);
            'R'
        }
        Intent::StepOver(dir) => {
            pending.set("direction", dir);
            'm'
        }
        Intent::Quit(_) => {
            pending.set("yesno", "y");
            '\x03'
        }
    };
    (command.to_string(), pending)
}

pub fn item_matches(class: char, filter: Option<&ItemFilter>) -> bool {
    match filter {
        None | Some(ItemFilter::Code(0)) => true,
        Some(ItemFilter::Code(-1)) => "!?=/".contains(class),
        Some(ItemFilter::Code(-2)) => "=/".contains(class),
        Some(ItemFilter::Class(c)) => *c == class,
        _ => false,
    }
}

#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct PromptState {
    pub last: Option<(String, String, Option<ItemFilter>)>,
    pub repeat: u32,
    pub rounds: u32,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Response {
    Planned,
    Default,
    CtrlC,
    GiveUp,
}

impl PromptState {
    pub fn reset(&mut self) {
        *self = Self::default();
    }

    pub fn answer(
        &mut self,
        request: &Request,
        pending: &mut Pending,
        pack: &[(char, char)],
        mut prefer: impl FnMut(Option<&ItemFilter>) -> Option<char>,
    ) -> (String, Response) {
        let signature = (
            request.kind.into(),
            request.prompt.clone(),
            request.item_type.clone(),
        );
        if self.last.as_ref() == Some(&signature) {
            self.repeat += 1;
        } else {
            self.last = Some(signature);
            self.repeat = 1;
        }
        if self.repeat > 6 {
            self.rounds += 1;
            self.repeat = 0;
            self.last = None;
            return (
                CTRL_C.into(),
                if self.rounds >= 3 {
                    Response::GiveUp
                } else {
                    Response::CtrlC
                },
            );
        }
        if let Some(mut answer) = pending.take(request.kind) {
            if request.kind == "line" {
                answer.push('\r');
            }
            return (answer, Response::Planned);
        }
        let answer = match request.kind {
            "yesno" => "n",
            "more" => " ",
            "item" if self.repeat > 1 => {
                let choice = prefer(request.item_type.as_ref()).or_else(|| {
                    pack.iter()
                        .find(|(_, c)| item_matches(*c, request.item_type.as_ref()))
                        .map(|(l, _)| *l)
                });
                return (choice.unwrap_or('*').to_string(), Response::Default);
            }
            _ => ESC,
        };
        (answer.into(), Response::Default)
    }
}
