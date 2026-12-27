//! Lets the player play a game. This is the only place where the engine and the player meet:
//! after every input the player gets a fresh `PublicView` and the messages, and hands back keys.
use super::{
    act::Decision,
    cognition::compose::Cognition,
    config::Recipe,
    guard::{Advice, GuardWorld, Limits},
    nav::Pos,
    player::{Host, Player},
    senses::{self, Acc, Observation, PublicStatus, StepResult},
    strategy::{items, turn::Strategy},
    thoughts::LineWriter,
    value::Value,
};
use crate::commands::Driver;
use crate::input::{ItemFilter, Request};
use crate::messages::MessageRecord;
use std::collections::HashSet;

/// One input as it is written to the game log.
pub struct LogStep {
    pub number: usize,
    pub keys: String,
    pub turn: i32,
    pub level: i32,
    pub hp: i32,
    pub max_hp: i32,
    pub thought: String,
    pub messages: Vec<String>,
    pub records: Vec<MessageRecord>,
}

/// The player's memory and its place in one game.
pub struct Run {
    recipe: Recipe,
    mind: Cognition,
    brain: Strategy,
    player: Player<StepResult>,
    writer: LineWriter,
    last: Option<StepResult>,
    pack: Vec<(char, i32)>,
    outcome: Option<&'static str>,
}

impl Run {
    pub fn new(recipe: Recipe) -> Self {
        Self {
            recipe,
            mind: Cognition::new(recipe),
            brain: Strategy::new(),
            player: Player::new(Limits::default()),
            writer: LineWriter::default(),
            last: None,
            pack: vec![],
            outcome: None,
        }
    }
    pub fn recipe(&self) -> Recipe {
        self.recipe
    }
    pub fn steps(&self) -> i32 {
        self.player.steps
    }
    /// "limit" or "error" when the player stopped before the game was over.
    pub fn outcome(&self) -> Option<&'static str> {
        self.outcome
    }
    /// Why the player gave up or stopped, "" while it has not.
    pub fn stop_reason(&self) -> &str {
        &self.player.stop_reason
    }
    pub fn error_text(&self) -> &str {
        &self.player.error_text
    }

    /// Play up to `budget` inputs. Ends early when the game is over or the player stops.
    pub fn advance(&mut self, driver: &mut Driver, budget: usize) -> Result<Vec<LogStep>, String> {
        let mut log = Vec::new();
        self.go_on(driver, budget, Some(&mut log))?;
        Ok(log)
    }
    /// The same without a log, for playing many games. Returns the level now and the deepest level
    /// on the way.
    pub fn play(&mut self, driver: &mut Driver, budget: usize) -> Result<(i32, i32), String> {
        self.go_on(driver, budget, None)
    }
    fn go_on(
        &mut self,
        driver: &mut Driver,
        budget: usize,
        mut log: Option<&mut Vec<LogStep>>,
    ) -> Result<(i32, i32), String> {
        let mut host = GameHost {
            driver,
            mind: &mut self.mind,
            brain: &mut self.brain,
            pack: &mut self.pack,
            last: &mut self.last,
        };
        let mut level = host.status().level;
        let mut deepest = level;
        for _ in 0..budget {
            if host.driver.ended.is_some() || self.outcome.is_some() {
                break;
            }
            let Some((keys, thought)) = self.player.plan(&mut host) else {
                let limit = matches!(
                    self.player.stop_reason.as_str(),
                    "limit.steps" | "limit.turns"
                );
                self.outcome = Some(if limit { "limit" } else { "error" });
                break;
            };
            let res = host.send(&keys)?;
            let status = host.status();
            level = status.level;
            deepest = deepest.max(level);
            if let Some(log) = &mut log {
                log.push(LogStep {
                    number: host.driver.chunks.len(),
                    keys,
                    turn: host.turn(),
                    level,
                    hp: status.hp,
                    max_hp: status.max_hp,
                    thought: self.writer.line(thought.as_ref())?,
                    messages: res.messages.clone(),
                    records: res.message_records.clone(),
                });
            }
            self.player.after(&mut host, res);
        }
        Ok((level, deepest))
    }
}

struct GameHost<'a> {
    driver: &'a mut Driver,
    mind: &'a mut Cognition,
    brain: &'a mut Strategy,
    pack: &'a mut Vec<(char, i32)>,
    last: &'a mut Option<StepResult>,
}
impl GameHost<'_> {
    fn status(&self) -> PublicStatus {
        self.driver.session.with(|g| senses::status(g))
    }
}
impl Host for GameHost<'_> {
    type Step = StepResult;
    fn turn(&self) -> i32 {
        self.driver.session.with(|g| senses::turn(g))
    }
    fn waiting(&self) -> Request {
        self.driver.waiting()
    }
    fn live_inventory(&self) -> Vec<(char, char)> {
        self.driver.session.with(|g| senses::inventory_letters(g))
    }
    fn keep_returning(&self) -> bool {
        self.live_inventory().iter().any(|&(_, class)| class == ',')
    }
    fn perceived_pack(&self) -> Vec<(char, char)> {
        self.mind.current.as_ref().map_or_else(Vec::new, |w| {
            w.pack.iter().map(|i| (i.letter, i.cls)).collect()
        })
    }
    fn world(&self) -> GuardWorld<'_> {
        let w = self
            .mind
            .current
            .as_ref()
            .expect("guard requires a command observation");
        GuardWorld {
            keep_looking: w.amulet,
            known_exit: w.stairs.is_some(),
            turn: w.turn,
            depth: w.depth,
            max_depth: w.max_depth,
            level_turns: w.level_turns,
            kills: w.kills,
            pos: w.me.pos,
            hp: w.me.hp,
            gold: w.me.gold,
            pack_count: w.pack_count,
            pack: self.pack,
            walk: &w.map.walk,
        }
    }
    fn no_touch(&self) -> &HashSet<usize> {
        &self.brain.no_touch
    }
    fn update(&mut self, steps: Vec<StepResult>) -> Result<(), String> {
        let mut acc = Acc::default();
        for s in &steps {
            acc.append(s);
        }
        let waiting = self.driver.waiting();
        let view = self.driver.session.with(|g| senses::public(g, waiting));
        let w = self.mind.observe(&Observation {
            view,
            result: self.last.clone(),
            acc,
        });
        self.pack.clear();
        self.pack
            .extend(w.pack.iter().map(|it| (it.letter, it.count)));
        Ok(())
    }
    fn decide(&mut self, advice: Advice) -> Result<Decision, String> {
        let w = self.mind.current.as_ref().ok_or("missing decision world")?;
        Ok(self.brain.decide(w, &advice))
    }
    fn identify_pick(&mut self, filter: Option<&ItemFilter>) -> Option<char> {
        let w = self.mind.current.as_ref()?;
        let got = items::identify_pick(w, filter)?;
        self.live_inventory()
            .iter()
            .any(|(k, _)| *k == got)
            .then_some(got)
    }
    fn note_keys(&mut self, keys: &str, kind: &str) {
        self.mind.note_keys(keys, kind);
    }
    fn note_search(&mut self, p: Pos, n: i32) {
        self.mind.note_search(p, n);
    }
    fn note_trial(&mut self, info: &Value, letter: char) {
        if let Some(w) = self.mind.current.as_ref() {
            self.brain.items_record_trial_use(w, info, letter);
        }
    }
    fn keep(&mut self, result: &StepResult) {
        *self.last = Some(result.clone());
    }
    fn send(&mut self, keys: &str) -> Result<StepResult, String> {
        senses::step::send(self.driver, keys).map_err(|e| format!("{e:?}"))
    }
}
