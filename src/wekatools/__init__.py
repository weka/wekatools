"""One CLI for the WEKA field tools: each installed tool library is a subcommand."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("wekatools")
except PackageNotFoundError:
    __version__ = "0.0.0"
