# rogue_native

The rules of the game and the computer player in Rust, as a Python extension module.

- `src/*.rs`: the rules, a second implementation of `core/`. The same seed and the same keys give the same
  game as in Python, down to the last random number (`tests/test_ai.py` compares the two after every input).
- `src/ai/`: the computer player. [docs/ai.md](../docs/ai.md) explains how it works.
- `src/python/`: what Python sees, `Game` and `Player`.
- `build.rs`, `policy_boundary.rs`: compile the player alone, without the game. The build stops if it needs
  anything the screen does not show.

Compile and install it from the repository root, with the Python of the virtual environment (needs
[Rust](https://rustup.rs/) and, on Windows, the Visual Studio C++ build tools):

```powershell
.venv\Scripts\python.exe -m pip install ./native
```

Run the unit tests from this folder. Python must be on the PATH; the tests use its Unicode tables:

```powershell
cargo test
```

Use it from Python, again from the repository root, because the module shares its data types with `core/`:

```python
import rogue_native
from core import GameOptions
from frontend.gamelog import thought_text

game = rogue_native.Game(2010328847, GameOptions(name="AI"))
player = rogue_native.Player("first-win")               # or "second-win", "final"
while not game.over:
    for number, keys, turn, level, hp, max_hp, thought, messages, records in player.advance(game, 100):
        if thought != "\N{DITTO MARK}":                  # the same reason as on the step before
            print(turn, "level", level, "%d/%d" % (hp, max_hp), repr(keys), thought_text(thought, "en"))
print(game.result["reason"], game.result["score"])
```
