# taskgraph

A small Python library for running a graph of **reversible tasks**.

- Each task can list prerequisite tasks. A task runs once all of its prerequisites are done.
- Each task can be **undone**. Undo goes backwards through the tasks in reverse order of completion, back to the start or just far enough to remove one task and everything that depends on it.
- Progress and the information each task needs to undo itself are saved to a JSON state file after every step. You can resume a run or undo it later, even after a crash.
- If a task fails, the tasks completed during that run are undone automatically. With `on_failure="stop"`, they are kept instead.
- Uses only the standard library and needs Python 3.10 or later.

## Install

```bash
python -m venv .venv
.venv/bin/pip install -e '.[dev]'
.venv/bin/pytest
```

## Quick start

```python
from taskgraph import TaskGraph, Runner
from taskgraph.tasks import AppendText

g = TaskGraph()
a = g.add(AppendText("a", "out.txt", "hello\n"))
b = g.add(AppendText("b", "out.txt", "world\n", requires=[a]))

runner = Runner(g, state_file="state.json")
runner.run()        # a, then b
runner.undo("a")    # undoes b, then a (b depends on a)
runner.run()        # does them again
runner.undo()       # everything, back to the start
```

## Writing a task

Subclass `Task` and implement two methods:

```python
from taskgraph import Task

class AppendText(Task):
    def __init__(self, name, path, text, requires=()):
        super().__init__(name, requires)
        self.path, self.text = path, text

    def do(self, ctx):
        # Do the work. Return what undo() will need; it must be JSON-serializable.
        size = os.path.getsize(self.path) if os.path.exists(self.path) else 0
        with open(self.path, "a") as f:
            f.write(self.text)
        return {"original_size": size}

    def undo(self, ctx, data):
        # Reverse the work, using what do() returned. Must be safe to run twice.
        with open(self.path, "r+") as f:
            f.truncate(data["original_size"])

    def describe(self):  # optional: shown in logs, dry runs and `taskgraph graph`
        return f"append to {self.path}"
```

The contract:

| | |
|---|---|
| `do(ctx)` | Performs the work and returns the undo data. If it raises, it should leave nothing behind: the task is marked failed and its `undo` is not called. |
| `undo(ctx, data)` | Reverses the work. An interrupted undo is retried, so it should be safe to call more than once. |
| `ctx.results` | The undo data of every task that is done, by name. Use it to read what an upstream task produced. |
| `ctx.log` | A logger named `taskgraph.task.<name>`. |

For a one-off task, write two functions instead of a class:

```python
@g.task(requires=["make_dir"])
def write_config(ctx):
    """write the config file"""
    Path("out/config.ini").write_text("...")
    return {"path": "out/config.ini"}

@write_config.set_undo
def _(ctx, data):
    Path(data["path"]).unlink(missing_ok=True)
```

## Built-in tasks

In `taskgraph.tasks`:

| Task | Does | Undo |
|---|---|---|
| `AppendText(name, path, text)` | Appends to a file, creating it if needed | Truncates the file to its original size, or deletes it if the task created it |
| `WriteFile(name, path, text)` | Writes a file, replacing its content | Restores the old content, or deletes the file if it was new |
| `MakeDir(name, path, force=False)` | Creates a directory and any missing parents | Removes only the directories it created. These must be empty unless `force=True` |
| `ShellCommand(name, command, undo_command)` | Runs a shell command | Runs `undo_command` |

## Runner

```python
Runner(graph, state_file=None, on_failure="rollback")
```

- `state_file=None` keeps state in memory only.
- `run(dry_run=False)` runs every task that is not done yet, in dependency order. When several tasks are ready at once, they run in the order they were added to the graph. The method returns the names of the tasks it ran. If a task fails, it raises `TaskFailed`, and `TaskFailed.rolled_back` lists what was undone.
- `undo(target=None, dry_run=False)` undoes everything. With `target`, it undoes that task and every done task that depends on it. Tasks are undone in reverse order of completion. If an undo fails, it raises `UndoFailed`. The failing task stays marked as done, so you can fix the problem and call `undo()` again.
- `status()` returns each task's status: `done`, `ready`, `blocked` or `failed`.

Rollback on failure undoes only the tasks completed **during the failing run**. Work from earlier runs is left alone. Use `undo()` to remove that too.

## Command line

Define the graph in a Python file with a `build_graph()` function, or a module-level `graph` variable, that returns a `TaskGraph`:

```bash
taskgraph -g examples/append_demo.py graph          # list tasks and prerequisites (--dot for Graphviz)
taskgraph -g examples/append_demo.py -v run         # -v shows progress, -vv shows debug output
taskgraph -g examples/append_demo.py run --dry-run
taskgraph -g examples/append_demo.py run --on-failure stop
taskgraph -g examples/append_demo.py status
taskgraph -g examples/append_demo.py undo append_b  # append_b and what depends on it
taskgraph -g examples/append_demo.py undo           # everything
```

`-g` also accepts an importable module, such as `mypkg.pipeline` or `mypkg.pipeline:make_graph`. The state file defaults to `.taskgraph-state.json` in the current directory. Set it with `--state`.

## Layout

```
src/taskgraph/
  task.py      Task base class, FunctionTask, Context
  graph.py     TaskGraph: adding tasks, checking for cycles, ordering, dependents
  runner.py    Runner: run, undo, rollback, status
  state.py     JSON state file, written atomically after every step
  errors.py    GraphError, StateError, TaskFailed, UndoFailed
  cli.py       the `taskgraph` command
  tasks/       built-in tasks
examples/append_demo.py
tests/
```

## Limitations and next steps

- Tasks run one at a time. `TaskGraph.ready(done)` returns every runnable task, so a parallel runner can be built on it.
- Tasks are identified by name. If you rename or remove a task that is recorded as done, `undo` refuses to continue until the graph matches the state file again.
- Two runs on the same state file at the same time are not protected against each other.
- Graphs are defined in Python only. A YAML or JSON loader could be added later on top of a registry of task types.
