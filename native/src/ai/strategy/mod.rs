//! The rules that pick the next action. They see the `World` estimate and the guard's advice, nothing else.
pub(crate) mod commitment;
pub(crate) mod deadend;
pub(crate) mod deep;
pub(crate) mod explore;
pub(crate) mod ice;
pub(crate) mod items;
pub(crate) mod kit;
pub(crate) mod outs;
pub(crate) mod pack_room;
pub(crate) mod press_on;
pub(crate) mod restspot;
pub(crate) mod stair;
pub(crate) mod still;
pub(crate) mod support;
pub(crate) mod tether;
pub(crate) mod turn;
pub(crate) mod unseen;
