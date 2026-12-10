"""Ready-made tasks. Add your own by subclassing taskgraph.Task."""

from .files import AppendText, MakeDir, WriteFile
from .shell import ShellCommand

__all__ = ["AppendText", "MakeDir", "ShellCommand", "WriteFile"]
