"""Executor subpackage — dispatch parsed statements to their handlers.

Week 1 Day 3-5: dispatches CREATE TABLE / INSERT / SELECT to their
respective modules.  Every other statement kind (and W2+ features like
WHERE on a SELECT) raises NotImplementedError — the NEVER-LIE discipline.

The oracle (``tests/oracle.py``) converts any raised exception into a clean
``False`` verdict, so the differential judge remains usable throughout.
"""
from __future__ import annotations

from ..parser.ast import Statement, CreateTable, Insert, Select
from ..storage import Database

from . import create_table as _ct
from . import insert as _ins
from . import select as _sel


def execute_statement(stmt: Statement, database: Database) -> list:
    """Execute a single parsed Statement against ``database``.

    Returns a list of tuples (the result set).  DDL/DML return ``[]``.
    Raises ``NotImplementedError`` for unknown statement kinds.
    """
    if isinstance(stmt, CreateTable):
        return _ct.execute_create_table(stmt, database)
    if isinstance(stmt, Insert):
        return _ins.execute_insert(stmt, database)
    if isinstance(stmt, Select):
        return _sel.execute_select(stmt, database)
    raise NotImplementedError(
        f"execute_statement: unknown statement type {type(stmt).__name__}"
    )
