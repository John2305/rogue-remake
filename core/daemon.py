"""Daemons and fuses (daemon.c; docs/spec/03-time-and-turns.md §2).

d_func holds the function name as a string and is dispatched through DAEMON_FUNCS; each module registers its
daemon functions where they are defined.
"""

from __future__ import annotations

from typing import Callable

EMPTY = 0
DAEMON = -1

DAEMON_FUNCS: dict[str, Callable] = {}


def register(name: str):
    def deco(fn):
        DAEMON_FUNCS[name] = fn
        return fn
    return deco


def d_slot(g):
    for dev in g.d_list:
        if dev.d_type == EMPTY:
            return dev
    # The original returns NULL and crashes dereferencing it; normal games never fill the table. Log and drop it.
    g.add_log("daemon_overflow", None, "ran out of fuse slots")
    return None


def find_slot(g, func: str):
    for dev in g.d_list:
        if dev.d_type != EMPTY and dev.d_func == func:
            return dev
    return None


def start_daemon(g, func: str, arg: int, type_: int) -> None:
    dev = d_slot(g)
    if dev is None:
        return
    dev.d_type = type_
    dev.d_func = func
    dev.d_arg = arg
    dev.d_time = DAEMON


def kill_daemon(g, func: str) -> None:
    dev = find_slot(g, func)
    if dev is None:
        return
    dev.d_type = EMPTY


def fuse(g, func: str, arg: int, time: int, type_: int) -> None:
    wire = d_slot(g)
    if wire is None:
        return
    wire.d_type = type_
    wire.d_func = func
    wire.d_arg = arg
    wire.d_time = time


def lengthen(g, func: str, xtime: int) -> None:
    wire = find_slot(g, func)
    if wire is None:
        return
    wire.d_time += xtime


def extinguish(g, func: str) -> None:
    wire = find_slot(g, func)
    if wire is None:
        return
    wire.d_type = EMPTY


def do_daemons(g, flag: int) -> None:
    for dev in g.d_list:
        if dev.d_type == flag and dev.d_time == DAEMON:
            DAEMON_FUNCS[dev.d_func](g, dev.d_arg)


def do_fuses(g, flag: int) -> None:
    for wire in g.d_list:
        if flag == wire.d_type and wire.d_time > 0:
            wire.d_time -= 1
            if wire.d_time == 0:
                wire.d_type = EMPTY
                DAEMON_FUNCS[wire.d_func](g, wire.d_arg)
