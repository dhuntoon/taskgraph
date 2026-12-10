import pytest

from taskgraph import GraphError, Task, TaskGraph


class Noop(Task):
    def do(self, ctx):
        return None

    def undo(self, ctx, data):
        pass


def test_order_respects_prerequisites_and_insertion_order():
    g = TaskGraph()
    # Added out of order on purpose: d is added before its prerequisites.
    g.add(Noop("d", requires=["b", "c"]))
    g.add(Noop("a"))
    g.add(Noop("b", requires=["a"]))
    g.add(Noop("c", requires=["a"]))
    assert [t.name for t in g.order()] == ["a", "b", "c", "d"]


def test_requires_accepts_task_objects():
    g = TaskGraph()
    a = g.add(Noop("a"))
    b = g.add(Noop("b", requires=[a]))
    assert b.requires == ("a",)


def test_duplicate_name():
    g = TaskGraph()
    g.add(Noop("a"))
    with pytest.raises(GraphError, match="duplicate"):
        g.add(Noop("a"))


def test_unknown_prerequisite():
    g = TaskGraph()
    g.add(Noop("a", requires=["nope"]))
    with pytest.raises(GraphError, match="unknown task 'nope'"):
        g.validate()


def test_self_dependency():
    g = TaskGraph()
    g.add(Noop("a", requires=["a"]))
    with pytest.raises(GraphError, match="itself"):
        g.validate()


def test_cycle_is_reported():
    g = TaskGraph()
    g.add(Noop("a", requires=["c"]))
    g.add(Noop("b", requires=["a"]))
    g.add(Noop("c", requires=["b"]))
    with pytest.raises(GraphError, match="cycle"):
        g.validate()


def test_dependents_are_transitive():
    g = TaskGraph()
    g.add(Noop("a"))
    g.add(Noop("b", requires=["a"]))
    g.add(Noop("c", requires=["b"]))
    g.add(Noop("x"))
    assert g.dependents("a") == {"b", "c"}
    assert g.dependents("c") == set()


def test_ready():
    g = TaskGraph()
    g.add(Noop("a"))
    g.add(Noop("b"))
    g.add(Noop("c", requires=["a", "b"]))
    assert [t.name for t in g.ready([])] == ["a", "b"]
    assert [t.name for t in g.ready(["a"])] == ["b"]
    assert [t.name for t in g.ready(["a", "b"])] == ["c"]


def test_to_dot():
    g = TaskGraph()
    g.add(Noop("a"))
    g.add(Noop("b", requires=["a"]))
    assert '"a" -> "b";' in g.to_dot()
