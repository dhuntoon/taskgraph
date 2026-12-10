"""TaskGraph: holds tasks and their prerequisites, and works out the order."""

from __future__ import annotations

from typing import Callable, Iterable, Iterator

from .errors import GraphError
from .task import Context, FunctionTask, Task, UndoData


class TaskGraph:
    """A directed acyclic graph of tasks.

    Tasks may be added in any order; prerequisites are checked by validate(),
    which the Runner calls before doing anything. When several tasks are ready
    at once, they are taken in the order they were added, so runs are repeatable.
    """

    def __init__(self) -> None:
        self._tasks: dict[str, Task] = {}

    # ----- building -----------------------------------------------------------

    def add(self, task: Task) -> Task:
        """Add a task and return it, so it can be used in another task's requires."""
        if task.name in self._tasks:
            raise GraphError(f"duplicate task name {task.name!r}")
        self._tasks[task.name] = task
        return task

    def task(
        self, name: str | None = None, requires: Iterable[Task | str] = ()
    ) -> Callable[[Callable[[Context], UndoData]], FunctionTask]:
        """Decorator that turns a function into a task; attach its undo with .set_undo.

            @graph.task(requires=["make_dir"])
            def write_config(ctx):
                ...
                return {"path": path}

            @write_config.set_undo
            def _(ctx, data):
                os.remove(data["path"])
        """

        def decorator(fn: Callable[[Context], UndoData]) -> FunctionTask:
            t = FunctionTask(name or fn.__name__, fn, requires=requires)
            self.add(t)
            return t

        return decorator

    # ----- querying -----------------------------------------------------------

    def __contains__(self, name: object) -> bool:
        return name in self._tasks

    def __getitem__(self, name: str) -> Task:
        try:
            return self._tasks[name]
        except KeyError:
            raise GraphError(f"no task named {name!r}") from None

    def __iter__(self) -> Iterator[Task]:
        return iter(self._tasks.values())

    def __len__(self) -> int:
        return len(self._tasks)

    @property
    def names(self) -> list[str]:
        return list(self._tasks)

    def validate(self) -> None:
        """Raise GraphError for unknown prerequisites or cycles."""
        for t in self._tasks.values():
            for r in t.requires:
                if r not in self._tasks:
                    raise GraphError(f"task {t.name!r} requires unknown task {r!r}")
                if r == t.name:
                    raise GraphError(f"task {t.name!r} requires itself")
        self._check_cycles()

    def _check_cycles(self) -> None:
        WHITE, GREY, BLACK = 0, 1, 2
        color = dict.fromkeys(self._tasks, WHITE)
        path: list[str] = []

        def visit(name: str) -> None:
            color[name] = GREY
            path.append(name)
            for r in self._tasks[name].requires:
                if color[r] == GREY:
                    cycle = path[path.index(r):] + [r]
                    raise GraphError("cycle: " + " -> ".join(reversed(cycle)))
                if color[r] == WHITE:
                    visit(r)
            path.pop()
            color[name] = BLACK

        for name in self._tasks:
            if color[name] == WHITE:
                visit(name)

    def ready(self, done: Iterable[str]) -> list[Task]:
        """Tasks not yet done whose prerequisites are all done, in insertion order.

        This is the scheduling primitive: a parallel runner could start all of
        them at once; the default Runner takes the first.
        """
        done = set(done)
        return [
            t for t in self._tasks.values()
            if t.name not in done and all(r in done for r in t.requires)
        ]

    def order(self) -> list[Task]:
        """All tasks in the order the Runner will run them."""
        self.validate()
        done: list[str] = []
        while len(done) < len(self._tasks):
            nxt = self.ready(done)[0]  # cannot be empty: graph is acyclic
            done.append(nxt.name)
        return [self._tasks[n] for n in done]

    def dependents(self, name: str) -> set[str]:
        """Every task that depends on `name`, directly or indirectly."""
        self[name]  # raises if unknown
        children: dict[str, list[str]] = {n: [] for n in self._tasks}
        for t in self._tasks.values():
            for r in t.requires:
                children.setdefault(r, []).append(t.name)
        found: set[str] = set()
        stack = [name]
        while stack:
            for c in children.get(stack.pop(), []):
                if c not in found:
                    found.add(c)
                    stack.append(c)
        return found

    def to_dot(self) -> str:
        """The graph in Graphviz DOT format (edges point from prerequisite to task)."""
        lines = ["digraph taskgraph {", "  rankdir=TB;"]
        for t in self._tasks.values():
            lines.append(f'  "{t.name}";')
            for r in t.requires:
                lines.append(f'  "{r}" -> "{t.name}";')
        lines.append("}")
        return "\n".join(lines)
