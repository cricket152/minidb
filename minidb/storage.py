"""In-memory storage primitives: `Database` and `Table`.

Week 1 scope. This module holds the mutable state that the executor mutates
while running CREATE / INSERT / SELECT. It is deliberately tiny — no paging,
no B-trees, no durability — because Week 1's goal is "differential testing
against sqlite3 starts producing True", not production storage.

Design choices pinned here so the executor can stay dumb:

  * `Table.rows` is a `list[tuple]`. A row is a positional tuple aligned with
    `Table.columns` — no dict-per-row, no name-based lookup at storage time.
    This mirrors how Python's `sqlite3` returns rows (`fetchall()` yields
    tuples) and keeps `compare()` a plain `==`.

  * `Database` is a plain `dict[str, Table]`. SQLite is case-insensitive on
    table names but Week 1 keeps it case-sensitive to stay minimal; the
    oracle will surface that gap as a mismatch when we fuzz it in Week 2.

  * No schema mutation API (ALTER TABLE) and no DROP — out of Week 1 scope.

  * `column_index(name)` raises `KeyError` rather than returning -1. A
    missing column is always a caller bug, never a recoverable state, so we
    fail loudly — same NEVER-LIE discipline as the executor stubs.
"""
from dataclasses import dataclass, field
from typing import Dict, List, Tuple

from .parser.ast import ColumnDef


@dataclass
class Table:
    name: str
    columns: List[ColumnDef] = field(default_factory=list)
    rows: List[Tuple] = field(default_factory=list)

    @property
    def column_names(self) -> List[str]:
        return [c.name for c in self.columns]

    def column_index(self, name: str) -> int:
        for i, c in enumerate(self.columns):
            if c.name == name:
                return i
        raise KeyError(f"no such column: {name!r}")


@dataclass
class Database:
    tables: Dict[str, Table] = field(default_factory=dict)

    def create_table(self, name: str, columns: List[ColumnDef]) -> Table:
        if name in self.tables:
            # Mirror sqlite3's "table already exists" OperationalError so
            # oracle.compare() sees the same exception class on both sides.
            raise _sqlite_error(f"table {name!r} already exists")
        t = Table(name=name, columns=list(columns))
        self.tables[name] = t
        return t

    def get_table(self, name: str) -> Table:
        if name not in self.tables:
            raise _sqlite_error(f"no such table: {name!r}")
        return self.tables[name]


def _sqlite_error(msg: str) -> Exception:
    """Build an exception that mirrors `sqlite3`'s `OperationalError`.

    We import `sqlite3` lazily so this module stays import-clean even in
    environments where the stdlib module is unavailable (it never is, but
    the indirection keeps `storage.py` free of a top-level stdlib dependency
    that the executor would otherwise have to re-export).
    """
    import sqlite3
    return sqlite3.OperationalError(msg)
