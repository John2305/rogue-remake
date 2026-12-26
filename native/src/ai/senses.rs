//! What the player may know about the game: the screen, the status line, the pack list, the
//! discoveries list, the turn counter and the messages. Two short files copy it out of the engine:
//! `project` (what the interface shows) and `step` (what one input brought). A human player gets to
//! see all of it as well.
use crate::input::Request;

mod project;
mod public_data;
mod records;
pub(crate) mod step;
pub(crate) use project::{inventory_letters, public, status, turn};
pub use public_data::*;
