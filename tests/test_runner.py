import pytest

from taskgraph import Runner, StateError, Status, Task, TaskFailed, TaskGraph, UndoFailed
from taskgraph.tasks import AppendText


class Recorder(Task):
    """Appends its name to a shared log on do, and 'undo:<name>' on undo."""

    def __init__(self, name, log, requires=(), fail=False, fail_undo=False):
        super().__init__(name, requires)
        self.log = log
        self.fail = fail
        self.fail_undo = fail_undo

    def do(self, ctx):
        if self.fail:
            raise RuntimeError("boom")
        self.log.append(self.name)
        return {"n": len(self.log)}

    def undo(self, ctx, data):
        if self.fail_undo:
            raise RuntimeError("undo boom")
        self.log.append(f"undo:{self.name}")


def diamond(log, **overrides):
    g = TaskGraph()
    for name, req in [("a", []), ("b", ["a"]), ("c", ["a"]), ("d", ["b", "c"])]:
        g.add(Recorder(name, log, requires=req, **overrides.get(name, {})))
    return g


def test_run_then_full_undo():
    log = []
    r = Runner(diamond(log))
    assert r.run() == ["a", "b", "c", "d"]
    assert r.undo() == ["d", "c", "b", "a"]
    assert log == ["a", "b", "c", "d", "undo:d", "undo:c", "undo:b", "undo:a"]
    assert r.state.history == []


def test_run_is_idempotent():
    log = []
    r = Runner(diamond(log))
    r.run()
    assert r.run() == []
    assert log == ["a", "b", "c", "d"]


def test_partial_undo_takes_dependents_with_it():
    log = []
    r = Runner(diamond(log))
    r.run()
    assert r.undo("b") == ["d", "b"]
    assert r.state.history == ["a", "c"]
    st = r.status()
    assert st["b"] is Status.READY and st["d"] is Status.BLOCKED
    # Running again redoes only what was undone.
    assert r.run() == ["b", "d"]


def test_failure_rolls_back_by_default():
    log = []
    r = Runner(diamond(log, c={"fail": True}))
    with pytest.raises(TaskFailed) as exc:
        r.run()
    assert exc.value.name == "c"
    assert exc.value.rolled_back == ["b", "a"]
    assert isinstance(exc.value.__cause__, RuntimeError)
    assert log == ["a", "b", "undo:b", "undo:a"]
    assert r.state.history == []
    assert r.status()["c"] is Status.FAILED


def test_failure_stop_keeps_progress_and_resumes(tmp_path):
    log = []
    state = tmp_path / "state.json"
    g = diamond(log, c={"fail": True})
    with pytest.raises(TaskFailed):
        Runner(g, state, on_failure="stop").run()
    assert log == ["a", "b"]

    g["c"].fail = False  # "fix" the problem
    r = Runner(g, state, on_failure="stop")
    assert r.run() == ["c", "d"]
    assert r.state.failed == {}


def test_rollback_only_touches_tasks_from_this_run(tmp_path):
    log = []
    state = tmp_path / "state.json"
    g = diamond(log, d={"fail": True})
    g["b"].fail = True
    with pytest.raises(TaskFailed):
        Runner(g, state, on_failure="stop").run()  # a done, then b fails
    g["b"].fail = False
    with pytest.raises(TaskFailed) as exc:
        Runner(g, state).run()  # b, c done; d fails -> roll back c, b only
    assert exc.value.rolled_back == ["c", "b"]
    assert Runner(g, state).state.history == ["a"]


def test_state_survives_new_runner(tmp_path):
    log = []
    state = tmp_path / "state.json"
    Runner(diamond(log), state).run()
    log.clear()
    r = Runner(diamond(log), state)
    assert r.undo() == ["d", "c", "b", "a"]
    assert not Runner(diamond(log), state).state.history


def test_undo_failure_keeps_task_done_for_retry(tmp_path):
    log = []
    state = tmp_path / "state.json"
    g = diamond(log, b={"fail_undo": True})
    r = Runner(g, state)
    r.run()
    with pytest.raises(UndoFailed) as exc:
        r.undo()
    assert exc.value.name == "b"
    assert r.state.history == ["a", "b"]  # d and c undone; b and a remain
    g["b"].fail_undo = False
    assert Runner(g, state).undo() == ["b", "a"]


def test_dry_run_changes_nothing(tmp_path):
    log = []
    state = tmp_path / "state.json"
    r = Runner(diamond(log), state)
    assert r.run(dry_run=True) == ["a", "b", "c", "d"]
    assert log == [] and not state.exists()
    r.run()
    assert r.undo(dry_run=True) == ["d", "c", "b", "a"]
    assert r.state.history == ["a", "b", "c", "d"]


def test_context_results_expose_upstream_data():
    seen = {}
    g = TaskGraph()

    @g.task()
    def produce(ctx):
        return {"value": 42}

    produce.set_undo(lambda ctx, data: None)

    @g.task(requires=[produce])
    def consume(ctx):
        seen.update(ctx.results)
        return None

    consume.set_undo(lambda ctx, data: None)

    Runner(g).run()
    assert seen == {"produce": {"value": 42}}


def test_non_json_undo_data_is_rejected():
    g = TaskGraph()

    @g.task()
    def bad(ctx):
        return {"x": object()}

    with pytest.raises(StateError, match="JSON"):
        Runner(g).run()


def test_undo_of_task_removed_from_graph(tmp_path):
    log = []
    state = tmp_path / "state.json"
    Runner(diamond(log), state).run()
    g = TaskGraph()
    g.add(Recorder("a", log))
    with pytest.raises(StateError, match="no longer in the graph"):
        Runner(g, state).undo()


def test_append_text_end_to_end(tmp_path):
    f = tmp_path / "out.txt"
    f.write_text("start\n")
    g = TaskGraph()
    a = g.add(AppendText("a", f, "hello\n"))
    g.add(AppendText("b", f, "world\n", requires=[a]))
    r = Runner(g, tmp_path / "state.json")
    r.run()
    assert f.read_text() == "start\nhello\nworld\n"
    r.undo("b")
    assert f.read_text() == "start\nhello\n"
    r.undo()
    assert f.read_text() == "start\n"
