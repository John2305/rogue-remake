//! The computer player.
//!
//! `runner` plays a game: it shows the player the screen (`senses`), the player updates its
//! picture of the game (`cognition`), picks an action (`strategy`), and `act` turns the action
//! into keys. `guard` notices when the player gets stuck, `thoughts` words its reasons.
pub(crate) mod act;
pub(crate) mod cognition;
pub(crate) mod config;
pub(crate) mod guard;
pub(crate) mod knowledge;
pub(crate) mod model;
pub(crate) mod nav;
pub(crate) mod player;
pub(crate) mod runner;
pub(crate) mod senses;
pub(crate) mod strategy;
pub(crate) mod thoughts;
pub(crate) mod value;
