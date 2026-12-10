"""Exception types raised by taskgraph."""


class TaskGraphError(Exception):
    """Base class for all taskgraph errors."""


class GraphError(TaskGraphError):
    """The graph is invalid: duplicate names, unknown prerequisites or a cycle."""


class StateError(TaskGraphError):
    """The saved state does not match the graph, or cannot be read."""


class TaskFailed(TaskGraphError):
    """A task's do() raised. The original exception is chained as __cause__."""

    def __init__(self, name: str, rolled_back: list[str] | None = None):
        self.name = name
        self.rolled_back = rolled_back or []
        msg = f"task {name!r} failed"
        if self.rolled_back:
            msg += f"; rolled back: {', '.join(self.rolled_back)}"
        super().__init__(msg)


class UndoFailed(TaskGraphError):
    """A task's undo() raised. The task stays marked as done so undo can be retried."""

    def __init__(self, name: str):
        self.name = name
        super().__init__(f"undo of task {name!r} failed")
