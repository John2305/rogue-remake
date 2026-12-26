//! The Python module `rogue_native`: the game (`Game`) and the computer player (`Player`).
use pyo3::prelude::*;

mod game;
mod player;
mod views;

#[pymodule]
fn rogue_native(module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add("__version__", env!("CARGO_PKG_VERSION"))?;
    module.add_class::<game::Game>()?;
    module.add_class::<player::Player>()?;
    Ok(())
}
