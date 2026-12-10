r"""A small demo graph. From the project root:

    taskgraph -g examples/append_demo.py graph
    taskgraph -g examples/append_demo.py -v run
    cat demo_out/report.txt
    taskgraph -g examples/append_demo.py undo append_b   # undoes manifest, footer, append_b
    taskgraph -g examples/append_demo.py status
    taskgraph -g examples/append_demo.py run             # redoes them
    taskgraph -g examples/append_demo.py undo            # all the way back

The shape is a diamond:

    make_dir -> header -> append_a --> footer -> manifest
                      \-> append_b -/
"""

import json
from pathlib import Path

from taskgraph import TaskGraph
from taskgraph.tasks import AppendText, MakeDir, WriteFile

OUT = Path("demo_out")
REPORT = OUT / "report.txt"


def build_graph() -> TaskGraph:
    g = TaskGraph()

    make_dir = g.add(MakeDir("make_dir", OUT))
    header = g.add(WriteFile("header", REPORT, "=== Report ===\n", requires=[make_dir]))
    a = g.add(AppendText("append_a", REPORT, "Section A\n", requires=[header]))
    b = g.add(AppendText("append_b", REPORT, "Section B\n", requires=[header]))
    footer = g.add(AppendText("footer", REPORT, "=== End ===\n", requires=[a, b]))

    # A one-off task written as two functions instead of a class.
    @g.task(requires=[footer])
    def manifest(ctx):
        """write a manifest of what was done"""
        path = OUT / "manifest.json"
        path.write_text(json.dumps(sorted(ctx.results), indent=2))
        return {"path": str(path)}

    @manifest.set_undo
    def _(ctx, data):
        Path(data["path"]).unlink(missing_ok=True)

    return g
