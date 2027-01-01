"""python -m ai: let the computer play, one game or many, or watch the first game it won."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time

from frontend.paths import user_dir
from . import batch, run

# What the finished players did with one seed: number of inputs, SHA-256 of the inputs, how it ended, on which level.
CHECK_SEED = 2010328847
EXPECTED = {
    "first-win": (19783, "31486885575e1fdd", "won", 26),
    "second-win": (12996, "5a660bf8e477c551", "killed", 25),
    "final": (12535, "66dc70b61b27e198", "killed", 25),
}


def keys_hash(chunks) -> str:
    return hashlib.sha256(json.dumps(list(chunks)).encode()).hexdigest()


def describe(result: dict, turns: int) -> str:
    how = {"won": "WON: out of the dungeon with the amulet",
           "killed": "killed by %s on level %s" % (result.get("killer"), result.get("level")),
           "quit": "gave up on level %s" % result.get("level")}.get(result.get("reason"), "stopped")
    return "%s, %s points, %d turns" % (how, result.get("score", 0), turns)


def show(path: str, lang: str | None) -> int:
    try:
        import pygame  # noqa: F401
    except ImportError:
        print("The pixel version needs pygame-ce and a screen (see the README). Without them use play --no-watch.",
              file=sys.stderr)
        return 2
    from frontend.app import main
    return main(["--watch", path] + (["--lang", lang] if lang else []))


def play(a) -> int:
    job = run.Job(a.recipe, a.seed, a.best_of, a.log_dir)
    start = time.perf_counter()
    while not job.work(0.5):
        print("\rgame %d of %d   level %d   turn %d      " % (job.number, job.tries, job.game.level, job.game.turn),
              end="", flush=True)
    g = job.game
    print("\rseed %d: %s" % (g.seed, describe(g.result, g.turn)))
    print("%d inputs, %.1f s. Log: %s" % (g.player.steps, time.perf_counter() - start, job.path))
    return 0 if a.no_watch else show(job.path, a.lang)


def replay(a) -> int:
    return show(run.FIRST_WIN_LOG, a.lang)


def check(a) -> int:
    ok = True
    for recipe, want in EXPECTED.items():
        start = time.perf_counter()
        g = run.AiGame(recipe, CHECK_SEED).play()
        chunks = g.game.chunks()
        got = (len(chunks), keys_hash(chunks)[:16], g.result.get("reason"), g.result.get("level"))
        same = got == want
        ok = ok and same
        print("%-10s %s  %d inputs, sha256 %s..., %s (%.1f s)" % (
            recipe, "ok " if same else "NOT THE SAME", got[0], got[1], describe(g.result, g.turn),
            time.perf_counter() - start))
    print("This build plays exactly like the finished players." if ok else "This build plays differently.")
    return 0 if ok else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m ai", description="The computer player of the Rogue remake")
    sub = ap.add_subparsers(dest="command", required=True)
    p = sub.add_parser("play", help="play a new game, then show it in the pixel version")
    p.add_argument("--recipe", choices=run.RECIPES, default="final",
                   help="final: the newest player (default); first-win, second-win: the ones that won")
    p.add_argument("--seed", type=int, help="the number that decides the dungeon (default: a random one)")
    p.add_argument("--best-of", type=int, default=1, metavar="N", help="play N games and show the one that got deepest")
    p.add_argument("--no-watch", action="store_true", help="only write the log")
    p.add_argument("--log-dir", metavar="DIR", help="where the log goes (default: userdata/ai-games)")
    p.add_argument("--lang", choices=("en", "zh"), help="language of the pixel version")
    p.set_defaults(run=play)
    p = sub.add_parser("replay", help="show the first game the computer won")
    p.add_argument("--lang", choices=("en", "zh"), help="language of the pixel version")
    p.set_defaults(run=replay)
    p = sub.add_parser("batch", help="play new games in several processes until one is won (needs no screen)")
    p.add_argument("--first", type=int, required=True, metavar="SEED", help="the first seed, the others follow it")
    p.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) // 2), metavar="N",
                   help="how many processes (default: half of the processors)")
    p.add_argument("--games", type=int, default=0, metavar="N", help="stop after N games (default: only after a win)")
    p.add_argument("--recipe", choices=run.RECIPES, default="final")
    p.add_argument("--out", metavar="DIR", default=os.path.join(user_dir(), "ai-batch"),
                   help="where the results go (default: userdata/ai-batch). The same command goes on where it stopped")
    p.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)     # one of the processes it starts
    p.set_defaults(run=batch.main)
    p = sub.add_parser("check", help="does this build play exactly like the finished players?")
    p.set_defaults(run=check)
    a = ap.parse_args(argv)
    if a.command == "play" and a.best_of < 1:
        ap.error("--best-of needs at least one game")
    if a.command == "batch" and (not 0 < a.first < 2 ** 31 or a.workers < 1 or a.games < 0):
        ap.error("--first is a seed from 1 to 2147483647, --workers at least 1, --games at least 0")
    if a.command == "play" and a.seed is not None and a.best_of > 1:
        ap.error("--seed is one game: it cannot be combined with --best-of")
    try:
        return a.run(a)
    except run.NotBuilt as e:
        print(e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
