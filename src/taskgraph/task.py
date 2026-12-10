"""The Task base class and the context passed to every task."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Mapping

# Whatever do() returns is saved to the state file and handed back to undo().
# It must therefore be JSON-serializable (dicts, lists, str, int, float, bool, None).
UndoData = Any


@dataclass
class Context:
    """Passed to every do() and undo() call.

    results: the undo data returned by every task that is currently done, keyed by
        task name. A task can read what its prerequisites produced from here.
    log: a logger for the task to report what it is doing.
    """

    results: Mapping[str, UndoData] = field(default_factory=dict)
    log: logging.Logger = field(default_factory=lambda: logging.getLogger("taskgraph"))


class Task:
    """A reversible unit of work.

    Subclass it and implement do() and undo():

    - do(ctx) performs the work and returns the data undo() will need (JSON-
      serializable). If do() raises, it should leave nothing behind: the task is
      marked failed and its undo() is not called.
    - undo(ctx, data) reverses the work, given what do() returned. It should be
      safe to call more than once, because an interrupted undo is retried.

    requires lists the prerequisite tasks, as Task objects or names.
    """

    def __init__(self, name: str, requires: Iterable[Task | str] = ()):
        if not name:
            raise ValueError("a task needs a non-empty name")
        self.name = name
        self.requires: tuple[str, ...] = tuple(
            r.name if isinstance(r, Task) else r for r in requires
        )

    def do(self, ctx: Context) -> UndoData:
        raise NotImplementedError

    def undo(self, ctx: Context, data: UndoData) -> None:
        raise NotImplementedError

    def describe(self) -> str:
        """A one-line description, used by dry runs and the `graph` command."""
        return type(self).__name__

    def __repr__(self) -> str:
        return f"<{type(self).__name__} {self.name!r} requires={list(self.requires)}>"


class FunctionTask(Task):
    """A task built from two plain functions. See TaskGraph.task()."""

    def __init__(
        self,
        name: str,
        do: Callable[[Context], UndoData],
        undo: Callable[[Context, UndoData], None] | None = None,
        requires: Iterable[Task | str] = (),
    ):
        super().__init__(name, requires)
        self._do = do
        self._undo = undo

    def do(self, ctx: Context) -> UndoData:
        return self._do(ctx)

    def undo(self, ctx: Context, data: UndoData) -> None:
        if self._undo is None:
            raise NotImplementedError(f"task {self.name!r} has no undo function")
        self._undo(ctx, data)

    def set_undo(self, fn: Callable[[Context, UndoData], None]):
        """Decorator form: @mytask.set_undo"""
        self._undo = fn
        return fn

    def describe(self) -> str:
        return (self._do.__doc__ or self._do.__name__).strip().splitlines()[0]
