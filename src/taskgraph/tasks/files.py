"""File-system tasks."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from ..task import Context, Task


class AppendText(Task):
    """Append text to a file (creating it if needed).

    Undo cuts the file back to its size before the append, or deletes it if the
    append created it. This is safer than searching for the text and removing
    it, and it is safe to repeat.
    """

    def __init__(self, name: str, path: str | os.PathLike, text: str, requires=(), encoding="utf-8"):
        super().__init__(name, requires)
        self.path = Path(path)
        self.text = text
        self.encoding = encoding

    def do(self, ctx: Context):
        existed = self.path.exists()
        size = self.path.stat().st_size if existed else 0
        with open(self.path, "ab") as f:
            f.write(self.text.encode(self.encoding))
        return {"existed": existed, "original_size": size}

    def undo(self, ctx: Context, data) -> None:
        if not self.path.exists():
            return
        if not data["existed"]:
            self.path.unlink()
            return
        if self.path.stat().st_size > data["original_size"]:
            with open(self.path, "r+b") as f:
                f.truncate(data["original_size"])

    def describe(self) -> str:
        return f"append {len(self.text)} chars to {self.path}"


class WriteFile(Task):
    """Write a text file, replacing any existing content.

    Undo restores the previous content, or deletes the file if it was new.
    The previous content is kept in the state file, so this suits text files
    of modest size.
    """

    def __init__(self, name: str, path: str | os.PathLike, text: str, requires=(), encoding="utf-8"):
        super().__init__(name, requires)
        self.path = Path(path)
        self.text = text
        self.encoding = encoding

    def do(self, ctx: Context):
        previous = self.path.read_text(self.encoding) if self.path.exists() else None
        self.path.write_text(self.text, self.encoding)
        return {"previous": previous}

    def undo(self, ctx: Context, data) -> None:
        if data["previous"] is None:
            self.path.unlink(missing_ok=True)
        else:
            self.path.write_text(data["previous"], self.encoding)

    def describe(self) -> str:
        return f"write {self.path}"


class MakeDir(Task):
    """Create a directory (and missing parents).

    Undo removes only the directories this task created. By default it refuses
    to remove one that is not empty; pass force=True to remove its contents too.
    """

    def __init__(self, name: str, path: str | os.PathLike, requires=(), force: bool = False):
        super().__init__(name, requires)
        self.path = Path(path)
        self.force = force

    def do(self, ctx: Context):
        created: list[str] = []
        p = self.path.absolute()
        while not p.exists():
            created.append(str(p))
            p = p.parent
        self.path.mkdir(parents=True, exist_ok=True)
        return {"created": created}  # deepest first

    def undo(self, ctx: Context, data) -> None:
        for d in data["created"]:
            p = Path(d)
            if not p.exists():
                continue
            if self.force:
                shutil.rmtree(p)
            else:
                p.rmdir()  # raises OSError if not empty

    def describe(self) -> str:
        return f"make directory {self.path}"
