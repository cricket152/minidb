"""INSERT executor.

Week 1: append rows to an existing table.  Supports:
  * ``INSERT INTO t VALUES (v1, v2)`` — all columns, declared order.
  * ``INSERT INTO t (a, b) VALUES (v1, v2)`` — named columns.
  * Multi-row VALUES: ``INSERT INTO t VALUES (1), (2), (3)``.

Type affinity (simplified sqlite3 rules):
  * TEXT column: int / float → ``str()``, str stays str.
  * INTEGER column: str → ``int()`` if it looks like an integer, else stays str.
  * REAL / BLOB / NUMERIC: stored as-is (W2 wall — proper affinity deferred).

Constraint enforcement (NOT NULL, UNIQUE, PRIMARY KEY) is a W2 wall — the
constraints are *stored* on ColumnDef but not *checked* here.  The oracle
will surface the gap when we fuzz constraint violations.
"""
from __future__ import annotations

from typing import Any, List, Tuple

from ..parser.ast import Insert, ColumnDef
from ..storage import Database, Table
from .expr import eval_expr


def execute_insert(stmt: Insert, database: Database) -> list:
    """Execute an INSERT statement.

    Returns an empty list (DML produces no result set).
    Raises ``sqlite3.OperationalError`` for table-not-found or column-count
    mismatch — mirroring sqlite3's behavior so ``compare()`` stays honest.
    """
    table = database.get_table(stmt.table_name)

    # Determine target column positions
    if stmt.columns is None:
        target_names = table.column_names
    else:
        target_names = stmt.columns
        # validate all named columns exist
        for cn in target_names:
            try:
                table.column_index(cn)
            except KeyError:
                raise _sqlite_err(f"no such column: {cn!r}")

    for value_row in stmt.values:
        if len(value_row) != len(target_names):
            raise _sqlite_err(
                f"table {stmt.table_name!r} has {len(table.columns)} columns"
                f" but {len(value_row)} values supplied"
            )
        # Evaluate each value expression (W1: literals only, but eval_expr
        # also handles simple arithmetic for forward-compatibility)
        raw_values = [eval_expr(e) for e in value_row]
        # Build full row tuple aligned with table.columns order
        full_row = _build_row(table, target_names, raw_values)
        table.rows.append(tuple(full_row))

    return []


def _build_row(
    table: Table, target_names: List[str], raw_values: List[Any]
) -> List[Any]:
    """Place ``raw_values`` into the correct column positions and apply affinity."""
    result: List[Any] = [None] * len(table.columns)
    # Fill DEFAULT values first (W1: only literal defaults are parsed)
    for i, col in enumerate(table.columns):
        if col.default is not None:
            result[i] = col.default.value

    for name, val in zip(target_names, raw_values):
        idx = table.column_index(name)
        col = table.columns[idx]
        result[idx] = _apply_affinity(col, val)

    return result


def _apply_affinity(col: ColumnDef, value: Any) -> Any:
    """Apply simplified sqlite3 type affinity."""
    if value is None:
        return None

    if col.type == "TEXT":
        if isinstance(value, str):
            return value
        return _to_text(value)

    if col.type == "INTEGER":
        if isinstance(value, int):
            return value
        if isinstance(value, str):
            try:
                return int(value)
            except ValueError:
                return value  # sqlite stores as text if not parseable
        return value

    # REAL / BLOB / NUMERIC — W2 wall; store as-is for now
    return value


def _to_text(v: Any) -> str:
    if isinstance(v, bool):
        return "1" if v else "0"
    if isinstance(v, float):
        if v == int(v):
            return str(int(v)) + ".0"
        return repr(v)
    return str(v)


def _sqlite_err(msg: str) -> Exception:
    import sqlite3
    return sqlite3.OperationalError(msg)
