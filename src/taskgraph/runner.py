"""Runner: walks the graph forward (run) and backward (undo), recording state."""

from __future__ import annotations

import logging
import os
from enum import Enum
from typing import Literal

from .errors import StateError, TaskFailed, UndoFailed
from .graph import TaskGraph
from .state import State
from .task import Context, Task

log = logging.getLogger("taskgraph")

OnFailure = Literal["rollback", "stop"]


class Status(str, Enum):
    DONE = "done"
    READY = "ready"        # all prerequisites done; would run next
    BLOCKED = "blocked"    # waiting on a prerequisite
    FAILED = "failed"      # last attempt raised

    def __str__(self) -> str:
        return self.value


class Runner:
    """Runs a TaskGraph forward and backward.

    state_file: where progress and undo data are saved. Pass None to keep state
        in memory only (then undo works only within the same Runner).
    on_failure: "rollback" undoes the tasks completed during the failing run, in
        reverse order; "stop" leaves them done so you can fix the problem and
        call run() again to resume.
    """

    def __init__(
        self,
        graph: TaskGraph,
        state_file: str | os.PathLike | None = None,
        on_failure: OnFailure = "rollback",
    ):
        if on_failure not in ("rollback", "stop"):
            raise ValueError("on_failure must be 'rollback' or 'stop'")
        graph.validate()
        self.graph = graph
        self.state = State(state_file)
        self.on_failure = on_failure

    # ----- forward ------------------------------------------------------------

    def run(self, dry_run: bool = False) -> list[str]:
        """Run every task that is not yet done, each once its prerequisites are.

        Returns the names of the tasks run (or, with dry_run, that would run).
        Raises TaskFailed if a task's do() raises.
        """
        for name in self.state.history:
            if name not in self.graph:
                log.warning("state lists done task %r, which is not in the graph", name)

        done = list(self.state.history)
        if dry_run:
            planned: list[str] = []
            while ready := self.graph.ready(done):
                t = ready[0]
                log.info("[dry run] would run %s: %s", t.name, t.describe())
                planned.append(t.name)
                done.append(t.name)
            return planned

        self.state.clear_failures()
        ran: list[str] = []
        while ready := self.graph.ready(self.state.history):
            task = ready[0]
            log.info("run %s: %s", task.name, task.describe())
            try:
                data = task.do(self._context(task))
            except Exception as e:
                log.error("task %s failed: %s", task.name, e)
                self.state.mark_failed(task.name, f"{type(e).__name__}: {e}")
                rolled_back: list[str] = []
                if self.on_failure == "rollback" and ran:
                    log.info("rolling back %d task(s) completed in this run", len(ran))
                    rolled_back = self._undo_names(list(reversed(ran)))
                raise TaskFailed(task.name, rolled_back) from e
            self.state.mark_done(task.name, data)
            ran.append(task.name)
        log.info("ran %d task(s); %d of %d done", len(ran), len(self.state.history), len(self.graph))
        return ran

    # ----- backward -----------------------------------------------------------

    def undo(self, target: str | None = None, dry_run: bool = False) -> list[str]:
        """Undo done tasks in reverse order of completion.

        With no target, undo everything, back to the starting point. With a
        target, undo that task and every done task that depends on it, leaving
        the rest in place.

        Returns the names of the tasks undone (or, with dry_run, that would be).
        Raises UndoFailed if an undo() raises; tasks already undone stay undone
        and the failing one stays done, so undo can be called again.
        """
        if target is None:
            wanted = set(self.state.history)
        else:
            wanted = {target} | self.graph.dependents(target)
        names = [n for n in reversed(self.state.history) if n in wanted]

        missing = [n for n in names if n not in self.graph]
        if missing:
            raise StateError(
                f"cannot undo {', '.join(map(repr, missing))}: done in the state "
                "file but no longer in the graph"
            )
        if dry_run:
            for n in names:
                log.info("[dry run] would undo %s: %s", n, self.graph[n].describe())
            return names
        return self._undo_names(names)

    def _undo_names(self, names: list[str]) -> list[str]:
        undone: list[str] = []
        for name in names:
            task = self.graph[name]
            log.info("undo %s: %s", name, task.describe())
            try:
                task.undo(self._context(task), self.state.data(name))
            except Exception as e:
                log.error("undo of %s failed: %s", name, e)
                raise UndoFailed(name) from e
            self.state.mark_undone(name)
            undone.append(name)
        return undone

    # ----- inspection ---------------------------------------------------------

    def status(self) -> dict[str, Status]:
        """Each task's status, in run order."""
        done = set(self.state.history)
        out: dict[str, Status] = {}
        for t in self.graph.order():
            if t.name in done:
                out[t.name] = Status.DONE
            elif t.name in self.state.failed:
                out[t.name] = Status.FAILED
            elif all(r in done for r in t.requires):
                out[t.name] = Status.READY
            else:
                out[t.name] = Status.BLOCKED
        return out

    def _context(self, task: Task) -> Context:
        return Context(
            results=self.state.results(),
            log=logging.getLogger(f"taskgraph.task.{task.name}"),
        )
