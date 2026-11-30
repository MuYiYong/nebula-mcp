"""Dedicated stdio entry point used by the DSH bundle (read-only by default)."""

from __future__ import annotations

import argparse
from collections.abc import Sequence

from nebula_mcp import __version__
from nebula_mcp.server import create_server


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="nebula-mcp-dsh")
    parser.add_argument("--version", action="version", version=f"nebula-mcp-dsh {__version__}")
    parser.add_argument("--capabilities", action="version", version="nebula-mcp-dsh writes-v1")
    parser.add_argument("--allow-writes", action="store_true", help="Enable the DSH DML/DDL tool")
    args = parser.parse_args(argv)
    create_server(dsh_mode="read-write" if args.allow_writes else "read-only").run("stdio")


if __name__ == "__main__":
    main()
