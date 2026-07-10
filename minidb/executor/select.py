"""SELECT executor.

Week 1 scope:
  * ``SELECT 1``, ``SELECT 'hello'``, ``SELECT 1 + 1`` — no FROM, literal
    expressions.  Returns a single row.
  * ``SELECT * FROM t`` — all columns, all rows.
  * ``SELECT a, b FROM t`` — named columns (projection).
  * ``SELECT a || b FROM t`` — expression projection per row.

W2-W4 walls (executor raises NotImplementedError, even though the parser
accepts them syntactically):
  * WHERE clause
  * ORDER BY
  * LIMIT / OFFSET
  * JOIN
  * GROUP BY / HAVING
  * Aggregates (COUNT, SUM, ...)

The NotImplementedError keeps the oracle honest: any SQL using a W2+ feature
will produce ``False`` from ``compare()``, which is the correct answer since
minidb doesn't implement it yet.
"""
from __future__ import annotations

from typing import Any, List, Tuple, Union

from ..parser import ast as A
from ..storage import Database, Table
from .expr import eval_expr


def execute_select(stmt: A.Select, database: Database) -> List[Tuple]:
    """Execute a SELECT statement and return rows as a list of tuples."""

    # --- W2-W4 feature gates ----------------------------------------------
    if stmt.where is not None:
        raise NotImplementedError("WHERE clause is a Week 2 feature")
    if stmt.order_by is not None:
        raise NotImplementedError("ORDER BY is a Week 2 feature")
    if stmt.limit is not None:
        raise NotImplementedError("LIMIT is a Week 2 feature")
    if stmt.offset is not None:
        raise NotImplementedError("OFFSET is a Week 2 feature")
    if stmt.joins:
        raise NotImplementedError("JOIN is a Week 3 feature")
    if stmt.group_by is not None:
        raise NotImplementedError("GROUP BY is a Week 3 feature")
    if stmt.having is not None:
        raise NotImplementedError("HAVING is a Week 3 feature")

    # --- No FROM: evaluate literal expressions ----------------------------
    if stmt.from_table is None:
        row = tuple(eval_expr(proj) for proj in stmt.columns)
        return [row]

    # --- With FROM: iterate table rows ------------------------------------
    table = database.get_table(stmt.from_table)
    col_names = table.column_names

    # Fast path: SELECT * FROM t — return all rows as-is
    if stmt.columns == ["*"]:
        return list(table.rows)

    results: List[Tuple] = []
    for row in table.rows:
        results.append(tuple(
            _eval_projection(proj, row, col_names) for proj in stmt.columns
        ))
    return results


def _eval_projection(
    proj: Union[str, A.Expr], row: Tuple, col_names: List[str]
) -> Any:
    """Evaluate one projection item against a row."""
    if isinstance(proj, str):
        if proj == "*":
            # This should not be reached — "*" is expanded by the caller.
            # But if it is, we cannot return multiple values from one item.
            raise NotImplementedError("'*' in projection list is handled separately")
        # Bare column name — look it up in the row
        for i, cname in enumerate(col_names):
            if cname == proj:
                return row[i]
        raise _sqlite_err(f"no such column: {proj}")
    # Expr node — delegate to the expression evaluator
    return eval_expr(proj, row=row, columns=col_names)


def _sqlite_err(msg: str) -> Exception:
    import sqlite3
    return sqlite3.OperationalError(msg)
