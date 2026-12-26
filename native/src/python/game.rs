//! The game as a Python object, with the same views and events as `core.Game`.

use pyo3::exceptions::{PyNotImplementedError, PyRuntimeError};
use pyo3::prelude::*;
use pyo3::types::{PyDict, PyList, PyTuple};

use super::views::{Snapshots, ViewInput};
use crate::commands::Driver;
use crate::ending::Ending;
use crate::inventory::NameOptions;
use crate::world::{Options, Stop, World};

fn stopped(stop: Stop) -> PyErr {
    match stop {
        Stop::RuleError(message) => PyRuntimeError::new_err(message),
        Stop::RecursionError(message) => pyo3::exceptions::PyRecursionError::new_err(message),
        Stop::Unsupported(rule) => {
            PyNotImplementedError::new_err(format!("native rule not implemented: {rule}"))
        }
        end => PyRuntimeError::new_err(format!(
            "unexpected termination during initialization: {end:?}"
        )),
    }
}

fn read_options(obj: &Bound<'_, PyAny>) -> PyResult<Options> {
    macro_rules! read_options {
        ($($field:ident),+ $(,)?) => { Ok(Options { $($field: obj.getattr(stringify!($field))?.extract()?),+ }) };
    }
    read_options!(
        terse,
        jump,
        see_floor,
        passgo,
        fruit,
        name,
        inv_describe,
        inven,
        flush,
        tombstone,
        file,
        unicode_input,
        fix_player_isrun,
        fix_wraith_drain,
        fix_passage12,
        fix_treasure_overlap,
        fix_kamikaze,
        fix_mfind,
        fix_seeinvis,
        fix_regen,
        fix_flytrap,
        fix_magic_missile,
        fix_relocate_dest
    )
}

#[pyclass(module = "rogue_native", unsendable)]
pub struct Game {
    pub(crate) driver: Driver,
    pub(crate) snapshots: Snapshots,
    starting_options: Py<PyAny>,
    recording_keys: Py<PyList>,
}

impl Game {
    fn ending<'py>(&self, py: Python<'py>, e: &Ending) -> PyResult<Bound<'py, PyDict>> {
        let d = PyDict::new(py);
        d.set_item("reason", e.reason)?;
        d.set_item("monst", e.monster)?;
        d.set_item("score", e.score)?;
        d.set_item("flags", e.flags)?;
        d.set_item("reason_text", &e.reason_text)?;
        d.set_item("level", e.level)?;
        d.set_item("killer", &e.killer)?;
        d.set_item("name", &e.name)?;
        d.set_item("gold", e.gold)?;
        if let Some(sales) = &e.items {
            let mut items = Vec::with_capacity(sales.len());
            for s in sales {
                let item = PyDict::new(py);
                item.set_item("letter", s.letter)?;
                item.set_item("worth", s.worth)?;
                item.set_item("name", &s.name)?;
                item.set_item("name_record", self.snapshots.record(py, &s.name_record)?)?;
                items.push(item);
            }
            d.set_item("items", PyTuple::new(py, items)?)?;
        }
        if let Some(banner) = &e.banner {
            d.set_item("banner", PyTuple::new(py, banner)?)?;
        }
        if let Some(records) = &e.banner_records {
            let records = records
                .iter()
                .map(|r| self.snapshots.record(py, r))
                .collect::<PyResult<Vec<_>>>()?;
            d.set_item("banner_records", PyTuple::new(py, records)?)?;
        }
        d.set_item("screen", PyTuple::new(py, &e.screen)?)?;
        let records = e
            .screen_records
            .iter()
            .map(|r| r.as_ref().map(|v| self.snapshots.record(py, v)).transpose())
            .collect::<PyResult<Vec<_>>>()?;
        d.set_item("screen_records", PyTuple::new(py, records)?)?;
        if let Some(r) = &e.killer_record {
            d.set_item("killer_record", self.snapshots.record(py, r)?)?;
        }
        Ok(d)
    }
}

#[pymethods]
impl Game {
    #[new]
    fn new(py: Python<'_>, seed: i32, options: &Bound<'_, PyAny>) -> PyResult<Self> {
        let world = World::new(seed, read_options(options)?).map_err(stopped)?;
        let driver = Driver::new(world).map_err(stopped)?;
        Ok(Self {
            driver,
            starting_options: options.clone().unbind(),
            snapshots: Snapshots::new(py)?,
            recording_keys: PyList::empty(py).unbind(),
        })
    }

    #[getter]
    fn turn(&self) -> i32 {
        self.driver.session.with(|w| w.runtime.turn)
    }

    #[getter]
    fn over(&self) -> bool {
        self.driver.ended.is_some()
    }

    #[getter]
    fn waiting<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyAny>> {
        self.snapshots.request(py, &self.driver.waiting())
    }

    #[getter]
    fn result<'py>(&self, py: Python<'py>) -> PyResult<Option<Bound<'py, PyDict>>> {
        if matches!(
            self.driver.ended,
            Some(Stop::Runaway | Stop::GeneratorEnded)
        ) {
            let detail = PyDict::new(py);
            detail.set_item("reason", "anomaly")?;
            detail.set_item("monst", '\0')?;
            detail.set_item(
                "why",
                if self.driver.ended == Some(Stop::Runaway) {
                    "runaway"
                } else {
                    "generator ended"
                },
            )?;
            return Ok(Some(detail));
        }
        self.driver.session.with(|w| {
            w.runtime
                .ending
                .as_ref()
                .map(|e| self.ending(py, e))
                .transpose()
        })
    }

    /// The complete state of the game as text, the same text as `core.Game` writes. For comparing the two.
    fn canonical(&self) -> String {
        self.driver
            .session
            .with(|w| crate::state::canonical(w, self.driver.ended.is_none()))
    }

    /// Every input so far, exactly as it was sent.
    fn chunks<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyTuple>> {
        // The log writer requests the full tuple after each input. Convert each
        // Rust string once, while returning a fresh immutable snapshot each time.
        let keys = self.recording_keys.bind(py);
        for chunk in &self.driver.chunks[keys.len()..] {
            keys.append(chunk)?;
        }
        Ok(keys.to_tuple())
    }

    fn send<'py>(&mut self, py: Python<'py>, keys: &str) -> PyResult<Bound<'py, PyAny>> {
        let previous_turn = self.turn();
        let was_over = self.over();
        self.driver.session.with(|w| w.runtime.events.clear());
        self.driver.send(keys).map_err(stopped)?;
        let types = py.import("core.views")?;
        let event = types.getattr("Event")?;
        self.driver.session.with(|w| {
            let runtime = &w.runtime;
            let io = &runtime.io;
            let mut events = Vec::new();
            for (kind, args) in &runtime.events {
                let data = PyDict::new(py);
                for (k, v) in args {
                    data.set_item(k, self.snapshots.value(py, v)?)?;
                }
                events.push(event.call1((kind, data))?);
            }
            if !was_over && let Some(e) = &runtime.ending {
                let kind = match e.reason {
                    "killed" => "player_died",
                    "won" => "game_won",
                    reason => reason,
                };
                events.push(event.call1((kind, self.ending(py, e)?))?);
            }
            if !was_over
                && matches!(
                    self.driver.ended,
                    Some(Stop::Runaway | Stop::GeneratorEnded)
                )
            {
                events.push(event.call1(("anomaly", self.result(py)?))?);
            }
            let records = io
                .records
                .iter()
                .map(|r| self.snapshots.message_record(py, r))
                .collect::<PyResult<Vec<_>>>()?;
            types.getattr("StepResult")?.call1((
                PyTuple::new(py, &io.text)?,
                PyTuple::new(py, events)?,
                self.waiting(py)?,
                runtime.turn - previous_turn,
                PyTuple::new(py, &io.more_points)?,
                PyTuple::new(py, &io.more_esc)?,
                PyTuple::new(py, records)?,
            ))
        })
    }

    fn view(&self, py: Python<'_>) -> PyResult<Py<PyAny>> {
        let waiting = self.waiting(py)?;
        self.driver.session.with(|w| {
            let r = &w.runtime;
            let o = &r.options;
            let settings = PyDict::new(py);
            settings.set_item("terse", o.terse)?;
            settings.set_item("flush", o.flush)?;
            settings.set_item("jump", w.sight.jump)?;
            settings.set_item("seefloor", w.sight.see_floor)?;
            settings.set_item("passgo", o.passgo)?;
            settings.set_item("tombstone", o.tombstone)?;
            settings.set_item("inven", &o.inven)?;
            settings.set_item("name", &o.name)?;
            settings.set_item("fruit", &o.fruit)?;
            settings.set_item("file", &o.file)?;
            let (hunger_left, hunger_unsure) = r.player.estimate.display(r.player.rings);
            self.snapshots.view(
                py,
                &w.level,
                &w.sight,
                &ViewInput {
                    status: r.status.shown,
                    messages: &r.io.text,
                    last_message: &r.io.last,
                    inventory: &r.inventory,
                    knowledge: &r.knowledge,
                    name_options: NameOptions {
                        fruit: &o.fruit,
                        terse: o.terse,
                        describe: o.inv_describe,
                    },
                    waiting: &waiting,
                    options: self.starting_options.bind(py),
                    records: &r.io.records,
                    row_zero: r.io.row_record(&w.sight.screen),
                    settings: &settings,
                    hunger_left,
                    hunger_unsure,
                },
            )
        })
    }
}
