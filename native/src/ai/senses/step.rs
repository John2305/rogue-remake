//! Send one input to the game and copy what the player learns from it: messages and turns.
use super::StepResult;
use crate::commands::Driver;
use crate::world::Stop;

pub(crate) fn send(driver: &mut Driver, keys: &str) -> Result<StepResult, Stop> {
    let before = driver.session.with(|w| w.runtime.turn);
    driver.send(keys)?;
    driver.session.with(|w| {
        let io = &w.runtime.io;
        Ok(StepResult {
            messages: io.text.clone(),
            turns: w.runtime.turn - before,
            message_records: io.records.clone(),
        })
    })
}
