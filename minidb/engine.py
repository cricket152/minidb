"""minidb top-level engine.

Single entry point: ``execute(sql)`` returns the result set (list of tuples)
for the *last* SELECT in a multi-statement SQL string, or ``[]`` for
DDL/DML-only strings.

Pipeline: ``tokenize → parse → fresh Database → execute each statement →
return last result``.

A fresh ``Database()`` is created per ``execute()`` call — no persistence
across calls.  This mirrors ``tests/oracle.py``'s ``real_sqlite()`` which
opens a fresh ``:memory:`` connection each time.  Multi-statement support
(``;``-separated) allows test strings like
``"CREATE TABLE t(a TEXT); INSERT INTO t VALUES('x'); SELECT * FROM t"``.
"""
from __future__ import annotations

from .parser import parse, ParseError
from .parser.ast import Statement
from .storage import Database
from .executor import execute_statement


def execute(sql: str) -> list:
    """Run SQL and return the last statement's result set.

    Returns
    -------
    list[tuple]
        Rows from the last SELECT, or ``[]`` if the last statement was
        DDL/DML.

    Raises
    ------
    sqlite3.OperationalError
        For parse errors, table-not-found, duplicate-table, etc. — mirroring
        what sqlite3 would raise so ``oracle.compare()`` sees the same
        exception class on both sides.
    NotImplementedError
        For W2+ features (WHERE, ORDER BY, JOIN, ...).  The oracle converts
        this to ``False`` (not an exception crash) via its try/except.
    """
    stmts = parse(sql)
    if not stmts:
        return []

    db = Database()
    result: list = []
    for stmt in stmts:
        result = execute_statement(stmt, db)
    return result
