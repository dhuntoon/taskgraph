"""Command-line interface.

    taskgraph -g GRAPH [--state FILE] [-v] {run,undo,status,graph} ...

GRAPH names where the graph is defined: a Python file or an importable module,
optionally followed by :name. That name may be a TaskGraph or a function that
returns one; it defaults to `build_graph`, then `graph`.

    taskgraph -g examples/append_demo.py run
    taskgraph -g mypackage.pipeline:make run --dry-run
"""

from __future__ import annotations

import argparse
import importlib
import importlib.util
import logging
import sys
from pathlib import Path

from .errors import TaskGraphError
from .graph import TaskGraph
from .runner import Runner

DEFAULT_STATE = ".taskgraph-state.json"


def load_graph(spec: str) -> TaskGraph:
    target, _, attr = spec.partition(":")
    if target.endswith(".py") or Path(target).is_file():
        path = Path(target).resolve()
        if not path.is_file():
            raise TaskGraphError(f"graph file not found: {target}")
        mod_spec = importlib.util.spec_from_file_location(f"_taskgraph_user_{path.stem}", path)
        assert mod_spec and mod_spec.loader
        module = importlib.util.module_from_spec(mod_spec)
        sys.modules[mod_spec.name] = module
        mod_spec.loader.exec_module(module)
    else:
        module = importlib.import_module(target)

    names = [attr] if attr else ["build_graph", "graph"]
    for n in names:
        obj = getattr(module, n, None)
        if obj is None:
            continue
        if callable(obj) and not isinstance(obj, TaskGraph):
            obj = obj()
        if not isinstance(obj, TaskGraph):
            raise TaskGraphError(f"{spec}: {n} is not a TaskGraph")
        return obj
    raise TaskGraphError(f"{spec}: defines none of {', '.join(names)}")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="taskgraph", description="Run and undo a graph of reversible tasks.")
    p.add_argument("-g", "--graph", required=True, help="graph file or module, optionally :name")
    p.add_argument("-s", "--state", default=DEFAULT_STATE, help=f"state file (default {DEFAULT_STATE})")
    p.add_argument("-v", "--verbose", action="count", default=0, help="more output (-vv for debug)")
    sub = p.add_subparsers(dest="command", required=True)

    r = sub.add_parser("run", help="run every task not yet done, in dependency order")
    r.add_argument("-n", "--dry-run", action="store_true", help="show what would run")
    r.add_argument("--on-failure", choices=["rollback", "stop"], default="rollback",
                   help="on a failure, undo this run's tasks (default) or stop and keep them")

    u = sub.add_parser("undo", help="undo done tasks in reverse order")
    u.add_argument("task", nargs="?", help="undo only this task and the tasks that depend on it")
    u.add_argument("-n", "--dry-run", action="store_true", help="show what would be undone")

    sub.add_parser("status", help="show each task's status")

    g = sub.add_parser("graph", help="show the tasks and their prerequisites")
    g.add_argument("--dot", action="store_true", help="print Graphviz DOT")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    level = [logging.WARNING, logging.INFO, logging.DEBUG][min(args.verbose, 2)]
    logging.basicConfig(level=level, format="%(levelname)-7s %(name)s: %(message)s")

    try:
        graph = load_graph(args.graph)
        if args.command == "graph":
            if args.dot:
                print(graph.to_dot())
            else:
                for t in graph.order():
                    req = f"  <- {', '.join(t.requires)}" if t.requires else ""
                    print(f"{t.name}: {t.describe()}{req}")
            return 0

        runner = Runner(graph, state_file=args.state,
                        on_failure=getattr(args, "on_failure", "rollback"))
        if args.command == "run":
            names = runner.run(dry_run=args.dry_run)
            verb = "would run" if args.dry_run else "ran"
            print(f"{verb}: {', '.join(names) or '(nothing)'}")
        elif args.command == "undo":
            names = runner.undo(args.task, dry_run=args.dry_run)
            verb = "would undo" if args.dry_run else "undid"
            print(f"{verb}: {', '.join(names) or '(nothing)'}")
        elif args.command == "status":
            width = max((len(n) for n in graph.names), default=0)
            for name, st in runner.status().items():
                extra = f"  ({runner.state.failed[name]})" if name in runner.state.failed else ""
                print(f"{name:<{width}}  {st}{extra}")
        return 0
    except TaskGraphError as e:
        msg = str(e)
        if e.__cause__ is not None:
            msg += f": {type(e.__cause__).__name__}: {e.__cause__}"
        print(f"error: {msg}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
