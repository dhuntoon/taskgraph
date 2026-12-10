"""taskgraph: a dependency graph of reversible tasks."""

from .errors import GraphError, StateError, TaskFailed, TaskGraphError, UndoFailed
from .graph import TaskGraph
from .runner import Runner, Status
from .state import State
from .task import Context, FunctionTask, Task

__all__ = [
    "Context",
    "FunctionTask",
    "GraphError",
    "Runner",
    "State",
    "StateError",
    "Status",
    "Task",
    "TaskFailed",
    "TaskGraph",
    "TaskGraphError",
    "UndoFailed",
]

__version__ = "0.1.0"
