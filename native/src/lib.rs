//! Rogue 5.4.4 in Rust: the rules of the game and the computer player.
//!
//! The rules are a second implementation of `core/`, written for speed. For the same seed and the
//! same keys both give the same game, down to the last random number. The player is in `ai`.

mod ai;
mod battle;
mod chase;
mod combat;
mod command_text;
mod commands;
mod daemons;
mod dungeon;
mod ending;
mod input;
mod interactive;
mod inventory;
mod item_commands;
mod item_tables;
mod items;
mod level;
mod messages;
mod movement;
mod perception;
mod python;
mod rng;
mod screen;
mod state;
mod turns;
mod world;
