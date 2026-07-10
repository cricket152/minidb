"""Expression evaluator for miniDB.

Turns AST expression nodes (``Value``, ``ColumnRef``, ``BinaryOp``, ``UnaryOp``)
into Python values.  Used by both the INSERT executor (literal values, no row
context) and the SELECT executor (per-row evaluation with column context).

W1 scope: arithmetic (``+ - * / %``), string concat (``||``), comparison
(``= <> != < > <= >=`` → 0/1 like sqlite3), logical (``AND OR`` → 0/1),
unary minus, and ``IS NULL`` / ``IS NOT NULL``.

FunctionCall (COUNT/SUM/...) is a W3 feature and raises NotImplementedError —
the executor never lies about what it can do.
"""
from __future__ import annotations

from typing import Any, List, Optional, Tuple

from ..parser import ast as A


def eval_expr(
    expr: A.Expr,
    row: Optional[Tuple] = None,
    columns: Optional[List[str]] = None,
) -> Any:
    """Evaluate ``expr`` to a Python value.

    Parameters
    ----------
    row
        The current row as a positional tuple, or ``None`` when evaluating
        outside a table context (e.g. ``SELECT 1`` or INSERT VALUES).
    columns
        Column names aligned with ``row`` positions, or ``None``.

    Raises
    ------
    NotImplementedError
        For FunctionCall nodes (W3 feature).
    sqlite3.OperationalError
        For ColumnRef nodes when no row context is available, or when the
        column name is not found.
    """
    if isinstance(expr, A.Value):
        return expr.value

    if isinstance(expr, A.ColumnRef):
        if row is None or columns is None:
            raise _sqlite_err(f"no such column: {expr.name}")
        # find by name — first match wins (W1: no qualified names in practice)
        for i, cname in enumerate(columns):
            if cname == expr.name:
                return row[i]
        raise _sqlite_err(f"no such column: {expr.name}")

    if isinstance(expr, A.BinaryOp):
        left = eval_expr(expr.left, row, columns)
        right = eval_expr(expr.right, row, columns)
        return _apply_binop(expr.op, left, right)

    if isinstance(expr, A.UnaryOp):
        if expr.op == "-":
            return -eval_expr(expr.operand, row, columns)
        if expr.op == "IS NULL":
            return 1 if eval_expr(expr.operand, row, columns) is None else 0
        if expr.op == "IS NOT NULL":
            return 1 if eval_expr(expr.operand, row, columns) is not None else 0
        raise NotImplementedError(f"unary op {expr.op!r} not implemented")

    if isinstance(expr, A.FunctionCall):
        raise NotImplementedError(
            f"function {expr.name!r} is a Week 3 feature"
        )

    raise NotImplementedError(f"cannot evaluate {type(expr).__name__}")


# ---------------------------------------------------------------------------
# Binary operator dispatch
# ---------------------------------------------------------------------------

def _apply_binop(op: str, left: Any, right: Any) -> Any:
    if op == "+":
        return left + right
    if op == "-":
        return left - right
    if op == "*":
        return left * right
    if op == "/":
        # sqlite does integer division for two integers, float otherwise
        if isinstance(left, int) and isinstance(right, int):
            return left // right
        return left / right
    if op == "%":
        return left % right
    if op == "||":
        # string concatenation; sqlite converts numbers to text.
        # NULL propagation: 'a' || NULL → NULL (sqlite semantics).
        if left is None or right is None:
            return None
        return _to_text(left) + _to_text(right)
    # comparisons → 0/1 (sqlite boolean convention)
    if op == "=":
        return 1 if left == right else 0
    if op in ("<>", "!="):
        return 1 if left != right else 0
    if op == "<":
        return 1 if left < right else 0
    if op == ">":
        return 1 if left > right else 0
    if op == "<=":
        return 1 if left <= right else 0
    if op == ">=":
        return 1 if left >= right else 0
    if op == "AND":
        return 1 if _truthy(left) and _truthy(right) else 0
    if op == "OR":
        return 1 if _truthy(left) or _truthy(right) else 0
    raise NotImplementedError(f"binary op {op!r} not implemented")


def _truthy(v: Any) -> bool:
    """sqlite3 truthiness: 0 / NULL → false, everything else → true."""
    if v is None:
        return False
    if isinstance(v, (int, float)) and v == 0:
        return False
    return True


def _to_text(v: Any) -> str:
    """Convert a value to text the way sqlite3's ``||`` operator does."""
    if isinstance(v, bool):
        return "1" if v else "0"
    if isinstance(v, float):
        # sqlite uses a specific float-to-text format; W1 approximation
        if v == int(v):
            return str(int(v)) + ".0"
        return repr(v)
    return str(v)


def _sqlite_err(msg: str) -> Exception:
    import sqlite3
    return sqlite3.OperationalError(msg)
