//! Small constructors for the public policy and ordered report types.
use crate::ai::act::{Decision, Goal, GoalPart, Intent, Thought};

pub fn decision(
    intent: Intent,
    thought: Thought,
    goal: Goal,
    progress: bool,
    rule: &str,
) -> Decision {
    Decision {
        intent,
        thought,
        goal: Some(goal),
        progress,
        rule: rule.into(),
        info: None,
    }
}
pub fn letter_goal(kind: &str, letter: char) -> Goal {
    Goal(vec![
        GoalPart::Text(kind.into()),
        GoalPart::Text(letter.to_string()),
    ])
}
