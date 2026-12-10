import pytest

from taskgraph import Context
from taskgraph.tasks import AppendText, MakeDir, ShellCommand, WriteFile

ctx = Context()


def test_append_creates_and_undo_deletes(tmp_path):
    f = tmp_path / "new.txt"
    t = AppendText("t", f, "hi")
    data = t.do(ctx)
    assert f.read_text() == "hi"
    t.undo(ctx, data)
    assert not f.exists()
    t.undo(ctx, data)  # repeat is harmless


def test_append_undo_truncates_and_is_idempotent(tmp_path):
    f = tmp_path / "f.txt"
    f.write_text("abc")
    t = AppendText("t", f, "défg")  # multi-byte character
    data = t.do(ctx)
    t.undo(ctx, data)
    t.undo(ctx, data)
    assert f.read_text() == "abc"


def test_write_file_restores_previous(tmp_path):
    f = tmp_path / "f.txt"
    f.write_text("old")
    t = WriteFile("t", f, "new")
    data = t.do(ctx)
    assert f.read_text() == "new"
    t.undo(ctx, data)
    assert f.read_text() == "old"


def test_write_file_new_is_deleted(tmp_path):
    f = tmp_path / "f.txt"
    t = WriteFile("t", f, "new")
    t.undo(ctx, t.do(ctx))
    assert not f.exists()


def test_make_dir_removes_only_what_it_created(tmp_path):
    (tmp_path / "keep").mkdir()
    t = MakeDir("t", tmp_path / "keep" / "x" / "y")
    data = t.do(ctx)
    assert (tmp_path / "keep" / "x" / "y").is_dir()
    t.undo(ctx, data)
    assert (tmp_path / "keep").is_dir()
    assert not (tmp_path / "keep" / "x").exists()


def test_make_dir_refuses_non_empty_unless_forced(tmp_path):
    d = tmp_path / "d"
    t = MakeDir("t", d)
    data = t.do(ctx)
    (d / "file").write_text("x")
    with pytest.raises(OSError):
        t.undo(ctx, data)
    MakeDir("t", d, force=True).undo(ctx, data)
    assert not d.exists()


def test_shell_command(tmp_path):
    f = tmp_path / "marker"
    t = ShellCommand("t", f"touch '{f}'", f"rm '{f}'")
    t.do(ctx)
    assert f.exists()
    t.undo(ctx, None)
    assert not f.exists()


def test_shell_command_failure():
    with pytest.raises(RuntimeError, match="status 3"):
        ShellCommand("t", "exit 3", "true").do(ctx)
