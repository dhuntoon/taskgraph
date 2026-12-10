from pathlib import Path

from taskgraph.cli import main

EXAMPLE = str(Path(__file__).resolve().parent.parent / "examples" / "append_demo.py")


def test_demo_round_trip(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    report = tmp_path / "demo_out" / "report.txt"

    assert main(["-g", EXAMPLE, "run"]) == 0
    assert report.read_text() == "=== Report ===\nSection A\nSection B\n=== End ===\n"
    assert (tmp_path / "demo_out" / "manifest.json").exists()

    assert main(["-g", EXAMPLE, "undo", "append_b"]) == 0
    assert "undid: manifest, footer, append_b" in capsys.readouterr().out
    assert report.read_text() == "=== Report ===\nSection A\n"

    assert main(["-g", EXAMPLE, "status"]) == 0
    out = capsys.readouterr().out
    assert "append_b  ready" in out and "footer    blocked" in out

    assert main(["-g", EXAMPLE, "undo"]) == 0
    assert not (tmp_path / "demo_out").exists()


def test_graph_command(capsys):
    assert main(["-g", EXAMPLE, "graph"]) == 0
    assert "footer: append 12 chars" in capsys.readouterr().out


def test_bad_graph_spec(capsys):
    assert main(["-g", "no_such_file.py", "status"]) == 1
    assert "error:" in capsys.readouterr().err
