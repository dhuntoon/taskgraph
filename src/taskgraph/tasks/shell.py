"""Running shell commands as tasks."""

from __future__ import annotations

import subprocess

from ..task import Context, Task


class ShellCommand(Task):
    """Run a command forward and another to reverse it.

    Both are run with the shell, and a non-zero exit status is a failure.
    Output is logged at debug level.
    """

    def __init__(self, name: str, command: str, undo_command: str, requires=(), cwd=None):
        super().__init__(name, requires)
        self.command = command
        self.undo_command = undo_command
        self.cwd = cwd

    def do(self, ctx: Context):
        self._run(ctx, self.command)
        return None

    def undo(self, ctx: Context, data) -> None:
        self._run(ctx, self.undo_command)

    def _run(self, ctx: Context, command: str) -> None:
        proc = subprocess.run(command, shell=True, cwd=self.cwd, capture_output=True, text=True)
        if proc.stdout:
            ctx.log.debug("stdout: %s", proc.stdout.rstrip())
        if proc.stderr:
            ctx.log.debug("stderr: %s", proc.stderr.rstrip())
        if proc.returncode != 0:
            raise RuntimeError(
                f"command exited with status {proc.returncode}: {command}\n{proc.stderr.strip()}"
            )

    def describe(self) -> str:
        return f"$ {self.command}"
