//! The computer player as a Python object. It gets a recipe name and nothing else: no seed, no
//! access to the game beyond the `Game` object it is asked to play.
use super::game::Game;
use crate::ai::{config::Recipe, runner::Run};
use pyo3::exceptions::{PyRuntimeError, PyValueError};
use pyo3::prelude::*;
use pyo3::types::PyList;

#[pyclass(module = "rogue_native", unsendable)]
pub struct Player {
    run: Run,
}

#[pymethods]
impl Player {
    #[new]
    #[pyo3(signature = (recipe = "final"))]
    fn new(recipe: &str) -> PyResult<Self> {
        let Some(recipe) = Recipe::parse(recipe) else {
            let known: Vec<_> = Recipe::ALL.iter().map(|r| r.name()).collect();
            return Err(PyValueError::new_err(format!(
                "unknown recipe {recipe:?}, known: {}",
                known.join(", ")
            )));
        };
        Ok(Self {
            run: Run::new(recipe),
        })
    }
    #[staticmethod]
    fn recipes() -> Vec<&'static str> {
        Recipe::ALL.iter().map(|r| r.name()).collect()
    }
    #[getter]
    fn recipe(&self) -> &'static str {
        self.run.recipe().name()
    }
    /// Inputs sent so far.
    #[getter]
    fn steps(&self) -> i32 {
        self.run.steps()
    }
    /// None while playing; "limit" or "error" if the player stopped before the game was over.
    #[getter]
    fn outcome(&self) -> Option<&'static str> {
        self.run.outcome()
    }
    /// Why the player gave up or stopped ("" if it did not), and the text of an internal error.
    #[getter]
    fn stop_reason(&self) -> (&str, &str) {
        (self.run.stop_reason(), self.run.error_text())
    }
    /// Play up to `count` inputs of `game` without a log. Returns the level now and the deepest
    /// level on the way.
    fn play(&mut self, mut game: PyRefMut<'_, Game>, count: usize) -> PyResult<(i32, i32)> {
        self.run
            .play(&mut game.driver, count)
            .map_err(PyRuntimeError::new_err)
    }
    /// Play up to `count` inputs of `game`. Returns one tuple per input: number, keys, turn,
    /// level, hit points, maximum, thought, messages, message records.
    fn advance(
        &mut self,
        py: Python<'_>,
        mut game: PyRefMut<'_, Game>,
        count: usize,
    ) -> PyResult<Py<PyList>> {
        let steps = self
            .run
            .advance(&mut game.driver, count)
            .map_err(PyRuntimeError::new_err)?;
        let out = PyList::empty(py);
        for s in steps {
            let records = PyList::empty(py);
            for record in &s.records {
                records.append(game.snapshots.message_record(py, record)?)?;
            }
            out.append((
                s.number, s.keys, s.turn, s.level, s.hp, s.max_hp, s.thought, s.messages, records,
            ))?;
        }
        Ok(out.unbind())
    }
}
