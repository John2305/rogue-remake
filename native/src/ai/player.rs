//! One decision per command prompt. Prompts in the middle of a command (which item? which
//! direction? --More--) are answered from the plan made at the command prompt.
use super::act::{self, Decision, Intent, Pending, PromptState, Response, Thought};
use super::guard::{Advice, Guard, GuardWorld, Limits};
use super::nav::Pos;
use super::value::Value;
use crate::input::{ItemFilter, Request};
use std::collections::HashSet;

/// Keys for the next input and the thought behind them. `None`: the player stops here.
pub type Plan = Option<(String, Option<Thought>)>;

/// What the player needs from whoever runs the game. The implementation owns the game; the
/// player only gets the answers below, all of them taken from the player's view.
pub trait Host {
    type Step;
    fn turn(&self) -> i32;
    fn waiting(&self) -> Request;
    fn live_inventory(&self) -> Vec<(char, char)>;
    /// The hero carries the amulet: never give the game up.
    fn keep_returning(&self) -> bool {
        false
    }
    fn perceived_pack(&self) -> Vec<(char, char)>;
    fn world(&self) -> GuardWorld<'_>;
    fn no_touch(&self) -> &HashSet<usize>;
    fn update(&mut self, accumulated: Vec<Self::Step>) -> Result<(), String>;
    fn decide(&mut self, advice: Advice) -> Result<Decision, String>;
    fn identify_pick(&mut self, filter: Option<&ItemFilter>) -> Option<char>;
    fn note_keys(&mut self, keys: &str, input_kind: &str);
    fn note_search(&mut self, pos: Pos, n: i32);
    fn note_trial(&mut self, info: &Value, letter: char);
    fn keep(&mut self, result: &Self::Step);
    fn send(&mut self, keys: &str) -> Result<Self::Step, String>;
}

#[derive(Clone, Debug)]
pub struct Player<S> {
    guard: Guard,
    prompt: PromptState,
    pending: Pending,
    pub steps: i32,
    world_step: i32,
    first: bool,
    last_thought: Option<Thought>,
    pub stop_reason: String,
    pub error_text: String,
    aborting: Option<Thought>,
    abort_sends: i32,
    accumulated: Vec<S>,
    selected_trial: Option<(Value, char)>,
}

impl<S> Player<S> {
    pub fn new(limits: Limits) -> Self {
        Self {
            guard: Guard::new(limits),
            prompt: PromptState::default(),
            pending: Pending::default(),
            steps: 0,
            world_step: -1,
            first: true,
            last_thought: None,
            stop_reason: String::new(),
            error_text: String::new(),
            aborting: None,
            abort_sends: 0,
            accumulated: Vec::new(),
            selected_trial: None,
        }
    }

    fn decide<H: Host<Step = S>>(
        &mut self,
        host: &mut H,
    ) -> Result<(String, Option<Thought>), String> {
        self.prompt.reset();
        host.update(std::mem::take(&mut self.accumulated))?;
        self.world_step = self.steps;
        self.guard.note(&host.world(), self.steps);
        let mut d = host.decide(self.guard.advice())?;
        if std::mem::replace(&mut self.first, false) {
            d.thought = Thought::new("game.start")
        }
        d = self.guard.filter(&host.world(), d, host.no_touch());
        let (keys, pending) = act::keys_for(&d.intent);
        self.pending = pending;
        if d.info.as_ref().and_then(|i| i.get("trial_use")).is_some() {
            self.pending.trial_use = d.info.clone();
        }
        if let Intent::Quit(reason) = &d.intent {
            self.stop_reason = reason.clone();
            self.aborting = Some(d.thought.clone());
            self.abort_sends = 1;
        }
        let w = host.world();
        let pos = w.pos;
        self.guard.remember(&w, &d, &keys);
        if let Intent::Search(n) | Intent::Rest(n) = d.intent {
            host.note_search(pos, n.max(1))
        }
        self.last_thought = Some(d.thought.clone());
        Ok((keys, Some(d.thought)))
    }

    fn answer<H: Host<Step = S>>(
        &mut self,
        host: &mut H,
        waiting: &Request,
    ) -> Result<(String, Option<Thought>), String> {
        let inventory = host.live_inventory();
        let live: HashSet<_> = inventory.iter().map(|v| v.0).collect();
        let pack: Vec<_> = host
            .perceived_pack()
            .into_iter()
            .filter(|(letter, _)| live.contains(letter))
            .collect();
        let (keys, why) = self.prompt.answer(waiting, &mut self.pending, &pack, |ty| {
            host.identify_pick(ty)
        });
        if matches!(why, Response::CtrlC | Response::GiveUp) && host.keep_returning() {
            self.prompt.reset();
            self.pending = Pending::default();
            let cancel = match waiting.kind {
                "more" => " ",
                "yesno" => "n",
                "line" => "\r",
                _ => "\x1b",
            };
            return Ok((cancel.into(), Some(Thought::new("sys.prompt"))));
        }
        if waiting.kind == "item"
            && let Some(info) = self.pending.trial_use.take()
        {
            let expected = match info.get("item_use").and_then(Value::as_str) {
                Some("read") => '?',
                Some("quaff") => '!',
                Some("zap") => '/',
                other => return Err(format!("Unknown trial item_use: {other:?}")),
            };
            if why == Response::Planned
                && let Some(&(letter, _)) = inventory
                    .iter()
                    .find(|&&(k, cls)| k.to_string() == keys && cls == expected)
            {
                self.selected_trial = Some((info, letter));
            }
        }
        let thought = if why == Response::GiveUp {
            self.stop_reason = "stuck.prompt".into();
            self.aborting = Some(Thought::new("stuck.prompt"));
            self.abort_sends = 1;
            self.aborting.clone()
        } else if why == Response::Planned && self.world_step >= 0 {
            self.last_thought.clone()
        } else {
            Some(Thought::new("sys.prompt"))
        };
        Ok((keys, thought))
    }

    fn next<H: Host<Step = S>>(&mut self, host: &mut H) -> Result<Plan, String> {
        let waiting = host.waiting();
        let plan = if self.aborting.is_some() {
            if self.abort_sends >= 8 {
                self.stop_reason = "abort_failed".into();
                return Ok(None);
            }
            self.abort_sends += 1;
            let key = if waiting.kind == "yesno" {
                "y"
            } else {
                act::CTRL_C
            };
            (key.into(), self.aborting.clone())
        } else if let Some((name, n)) = self.guard.check_limits(host.turn(), self.steps) {
            self.stop_reason = name.into();
            if host.keep_returning() {
                // Stop playing without quitting the game: the hero still carries the amulet.
                return Ok(None);
            }
            self.aborting = Some(Thought::new(name).with("n", n));
            self.abort_sends = 1;
            (act::CTRL_C.into(), self.aborting.clone())
        } else if waiting.kind == "command" {
            self.decide(host)?
        } else {
            self.answer(host, &waiting)?
        };
        host.note_keys(&plan.0, waiting.kind);
        Ok(Some(plan))
    }

    pub fn plan<H: Host<Step = S>>(&mut self, host: &mut H) -> Plan {
        self.selected_trial = None;
        match self.next(host) {
            Ok(plan) => plan,
            Err(error) => {
                self.selected_trial = None;
                self.error_text = error;
                self.stop_reason = "error".into();
                if host.keep_returning() {
                    return None;
                }
                self.aborting = Some(Thought::new("sys.error"));
                self.abort_sends = 1;
                Some((act::CTRL_C.into(), self.aborting.clone()))
            }
        }
    }

    pub fn after<H: Host<Step = S>>(&mut self, host: &mut H, result: S) {
        self.steps += 1;
        if let Some((info, letter)) = self.selected_trial.take() {
            host.note_trial(&info, letter)
        }
        host.keep(&result);
        self.accumulated.push(result);
    }
}
