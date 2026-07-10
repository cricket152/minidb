"""AST node definitions for minidb.

Dataclasses only — no behavior, no interpretation. Built to mirror the small SQL
subset in `minidb-learning-plan.md`:

    CREATE TABLE t (col TYPE [PRIMARY KEY] [NOT NULL]);
    INSERT INTO t [(c1, c2)] VALUES (v1, v2), ...;
    SELECT cols FROM t [WHERE expr];

Extensions reserved in field slots but unused until Week 2-4:
ORDER BY / LIMIT / simple JOIN / GROUP BY + HAVING / COUNT/SUM/AVG.
"""
from dataclasses import dataclass, field
from typing import Any, List, Optional, Union


# ----- Statements -----

@dataclass
class ColumnDef:
    name: str
    type: str                       # one of INTEGER / TEXT / REAL / BLOB / NUMERIC
    primary_key: bool = False
    not_null: bool = False
    unique: bool = False
    default: Optional["Expr"] = None


@dataclass
class CreateTable:
    table_name: str
    columns: List[ColumnDef] = field(default_factory=list)


@dataclass
class Insert:
    table_name: str
    columns: Optional[List[str]]    # None = all declared columns, in declared order
    values: List[List["Expr"]] = field(default_factory=list)


@dataclass
class Select:
    # Each element is either:
    #   - the string "*"  (SELECT * FROM t)
    #   - a bare column name as str  (SELECT a, b FROM t — preserved for W1 simplicity)
    #   - an Expr node  (SELECT 1, SELECT 'hello', SELECT a || b — no-FROM literals
    #     and expression projections; required so compare("SELECT 1") can pass)
    columns: List[Union[str, "Expr"]]
    from_table: Optional[str] = None
    where: Optional["Expr"] = None
    order_by: Optional[List["OrderTerm"]] = None
    limit: Optional["Expr"] = None          # integer expr; W2+ executor gate
    offset: Optional["Expr"] = None         # integer expr; W2+ executor gate
    joins: Optional[List["Join"]] = None    # None = no joins; W3+ executor gate
    group_by: Optional[List["Expr"]] = None # W3+ executor gate
    having: Optional["Expr"] = None         # W3+ executor gate


@dataclass
class OrderTerm:
    column: Union[str, "Expr"]      # usually a ColumnRef; can be an expr
    ascending: bool = True
    nulls_first: Optional[bool] = None


@dataclass
class Join:
    table: str
    on: "Expr"
    kind: str = "INNER"


# ----- Expressions -----

@dataclass
class Value:
    """Literal value. value is one of: int, float, str, None (for NULL)."""
    value: Any


@dataclass
class ColumnRef:
    """A column reference. Optional table qualifier for JOIN disambiguation."""
    name: str
    table: Optional[str] = None


@dataclass
class BinaryOp:
    op: str              # one of: = <> < > <= >= AND OR || + - * / %
    left: "Expr"
    right: "Expr"


@dataclass
class UnaryOp:
    op: str              # one of: NOT -
    operand: "Expr"


@dataclass
class FunctionCall:
    """Aggregate / scalar function. Reserved for Week 3 — COUNT/SUM/AVG/MIN/MAX."""
    name: str
    arg: Optional["Expr"] = None   # None = COUNT(*)


Expr = Union[Value, ColumnRef, BinaryOp, UnaryOp, FunctionCall]
Statement = Union[CreateTable, Insert, Select]