"""Persistent run state: which tasks are done, in what order, and their undo data."""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .errors import StateError

FORMAT_VERSION = 1


class State:
    """What has been done so far.

    `history` is the list of done task names in the order they completed; undo
    walks it backwards. `records` maps each done task to its undo data. Failed
    tasks are kept in `failed` (name -> error message) for `status`.

    With a path, every change is written to disk at once (atomically), so a run
    that crashes can be resumed or undone later. Without a path, state lives in
    memory only.
    """

    def __init__(self, path: str | os.PathLike | None = None):
        self.path = Path(path) if path is not None else None
        self.history: list[str] = []
        self.records: dict[str, dict[str, Any]] = {}
        self.failed: dict[str, str] = {}
        if self.path is not None and self.path.exists():
            self._load()

    # ----- queries ------------------------------------------------------------

    def is_done(self, name: str) -> bool:
        return name in self.records

    def data(self, name: str) -> Any:
        return self.records[name]["data"]

    def results(self) -> dict[str, Any]:
        return {n: self.records[n]["data"] for n in self.history}

    # ----- changes ------------------------------------------------------------

    def mark_done(self, name: str, data: Any) -> None:
        try:
            json.dumps(data)
        except (TypeError, ValueError) as e:
            raise StateError(
                f"task {name!r} returned undo data that is not JSON-serializable: {e}"
            ) from e
        self.records[name] = {"data": data, "completed_at": _now()}
        self.history.append(name)
        self.failed.pop(name, None)
        self.save()

    def mark_undone(self, name: str) -> None:
        self.records.pop(name, None)
        if name in self.history:
            self.history.remove(name)
        self.save()

    def mark_failed(self, name: str, error: str) -> None:
        self.failed[name] = error
        self.save()

    def clear_failures(self) -> None:
        if self.failed:
            self.failed.clear()
            self.save()

    # ----- persistence --------------------------------------------------------

    def save(self) -> None:
        if self.path is None:
            return
        payload = {
            "version": FORMAT_VERSION,
            "history": self.history,
            "records": self.records,
            "failed": self.failed,
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=self.path.name, suffix=".tmp")
        try:
            with os.fdopen(fd, "w") as f:
                json.dump(payload, f, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.path)
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise

    def _load(self) -> None:
        assert self.path is not None
        try:
            payload = json.loads(self.path.read_text())
        except (OSError, json.JSONDecodeError) as e:
            raise StateError(f"cannot read state file {self.path}: {e}") from e
        if payload.get("version") != FORMAT_VERSION:
            raise StateError(
                f"state file {self.path} has version {payload.get('version')!r}, "
                f"expected {FORMAT_VERSION}"
            )
        self.history = list(payload.get("history", []))
        self.records = dict(payload.get("records", {}))
        self.failed = dict(payload.get("failed", {}))
        if set(self.history) != set(self.records):
            raise StateError(f"state file {self.path} is inconsistent")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
