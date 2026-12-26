"""The computer player, seen from Python: play new games, keep their logs, show them in the pixel version.

The player itself is written in Rust (`native/src/ai`) and comes with the extension module `rogue_native`.
`python -m ai play` lets it play a new game, `python -m ai replay` shows the first game it won, and
`python -m ai check` plays one long game with each version and compares it with what the finished players did.
"""
