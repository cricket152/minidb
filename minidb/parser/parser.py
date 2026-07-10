"""Recursive-descent parser for miniDB.

This module turns a token stream (from ``tokenizer.tokenize``) into a list of
:class:`~minidb.parser.ast.Statement` nodes.  The parser is **purely
syntactic** — it will happily accept ``SELECT * FROM t WHERE a = 1`` and build
a complete :class:`~Select` AST with the ``where`` slot filled.  The *executor*
is the one that refuses W2+ features (WHERE, ORDER BY, LIMIT, JOIN, ...).
Keeping the parser syntactic means we can reuse it in later weeks without
rewriting grammar rules — we only lift executor restrictions one at a time.

Grammar (W1 subset, but slots for W2-W4 features are parsed):

    top        := stmt (';' stmt)* ';'?
    stmt       := create_table | insert | select
    create     := CREATE TABLE ident '(' col_def (',' col_def)* ')'
    col_def    := ident type_name (PRIMARY KEY | NOT NULL | UNIQUE |
                   DEFAULT literal)*        -- constraints in any order
    type_name  := INTEGER | TEXT | REAL | BLOB | NUMERIC
    insert     := INSERT INTO ident ['(' ident (',' ident)* ')']
                   VALUES '(' expr (',' expr)* ')'
                   ['(' ... ')' '(' ... ')']  -- multi-row VALUES, W1 ok
    select     := SELECT proj (',' proj)* [FROM ident]
                   [WHERE expr] [ORDER BY order_term (',' order_term)*]
                   [LIMIT expr [OFFSET expr]]
    proj       := '*' | expr                 -- bare column name is an Expr
    order_term := expr [ASC | DESC]
    expr       := or_expr
    or_expr    := and_expr (OR and_expr)*
    and_expr   := cmp_expr (AND cmp_expr)*
    cmp_expr   := concat_expr [(= | <> | != | < | > | <= | >=) concat_expr]?
    concat     := add_expr ('||' add_expr)*
    add        := mul_expr (('+' | '-') mul_expr)*
    mul        := unary (('*' | '/' | '%') unary)*
    unary      := ['-'] primary
    primary    := NUM | STR | ident ['.']?  | ident '(' expr ')'  -- func call
                   | '(' expr ')'

Error reporting: a :class:`ParseError` (subclass of :class:`sqlite3.OperationalError`
via lazy import) is raised on any syntax error.  Mirroring sqlite3's exception
class keeps the oracle honest — both sides throw the *same* exception type so
``==`` comparison in ``compare()`` still works.
"""

from __future__ import annotations

from typing import List, Optional, Union

from .tokenizer import Token, tokenize
from . import ast as A

__all__ = ["parse", "ParseError"]


class ParseError(Exception):
    """Raised on any SQL syntax error.

    We deliberately do **not** subclass :class:`sqlite3.OperationalError` here
    because the *message text* would then differ from sqlite3's message and
    the oracle ``==`` comparison would spuriously fail.  Instead
    :func:`minidb.engine.execute` converts this into the right sqlite3
    exception at the boundary.  Keeping it a plain Exception inside the parser
    layer makes the parser testable without sqlite3.
    """


# ---------------------------------------------------------------------------
# Token cursor
# ---------------------------------------------------------------------------

class _Cursor:
    """Simple forward-only cursor over a token list.

    The cursor never backtracks — the grammar above is LL(1) so one-token
    lookahead is enough.  ``peek`` returns the current token without
    consuming it; ``advance`` consumes and returns it.
    """

    __slots__ = ("_tokens", "_i")

    def __init__(self, tokens: List[Token]) -> None:
        self._tokens = tokens
        self._i = 0

    # -- peeking ------------------------------------------------------------
    def peek(self) -> Token:
        return self._tokens[self._i]

    def at(self, type_: str, value: Optional[str] = None) -> bool:
        """True if the current token matches ``type_`` (and optionally ``value``).

        For KEYWORD/OP the ``value`` comparison is case-insensitive for
        KEYWORD (tokenizer already uppercased keyword values, but we
        upper-case the probe too for safety).
        """
        t = self.peek()
        if t.type != type_:
            return False
        if value is None:
            return True
        if type_ == "KEYWORD":
            return t.value.upper() == value.upper()
        return t.value == value

    def at_keyword(self, kw: str) -> bool:
        return self.at("KEYWORD", kw)

    def at_op(self, op: str) -> bool:
        return self.at("OP", op)

    # -- consuming ----------------------------------------------------------
    def advance(self) -> Token:
        t = self._tokens[self._i]
        if t.type != "EOF":
            self._i += 1
        return t

    def expect_op(self, op: str) -> Token:
        if not self.at_op(op):
            self._fail(f"expected '{op}'")
        return self.advance()

    def expect_keyword(self, kw: str) -> Token:
        if not self.at_keyword(kw):
            self._fail(f"expected keyword {kw}")
        return self.advance()

    def expect_ident(self) -> Token:
        t = self.peek()
        if t.type == "IDENT":
            return self.advance()
        # sqlite allows some keywords as column names when unambiguous, but
        # for W1 simplicity we require true IDENT.
        self._fail(f"expected identifier, got {t.type} {t.value!r}")

    def _fail(self, msg: str) -> None:
        t = self.peek()
        raise ParseError(
            f"Parse error at line {t.line} col {t.col}: {msg} "
            f"(found {t.type} {t.value!r})"
        )

    @property
    def eof(self) -> bool:
        return self.peek().type == "EOF"


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def parse(sql: str) -> List[A.Statement]:
    """Parse ``sql`` into a list of statements.

    Multiple statements separated by ``;`` are supported (trailing ``;``
    optional).  An empty input (only whitespace/comments) returns ``[]``.

    Raises :class:`ParseError` on the first syntax error encountered.
    """
    tokens = tokenize(sql)
    cur = _Cursor(tokens)
    stmts: List[A.Statement] = []
    while not cur.eof:
        stmts.append(_parse_stmt(cur))
        # consume optional ';'
        if cur.at_op(";"):
            cur.advance()
        else:
            # must be EOF or another statement boundary; if not, error
            if not cur.eof:
                cur._fail("expected ';' between statements")
    return stmts


# ---------------------------------------------------------------------------
# Statement dispatch
# ---------------------------------------------------------------------------

def _parse_stmt(cur: _Cursor) -> A.Statement:
    if cur.at_keyword("CREATE"):
        return _parse_create_table(cur)
    if cur.at_keyword("INSERT"):
        return _parse_insert(cur)
    if cur.at_keyword("SELECT"):
        return _parse_select(cur)
    cur._fail("expected CREATE / INSERT / SELECT")


# ---------------------------------------------------------------------------
# CREATE TABLE
# ---------------------------------------------------------------------------

# column-constraint keywords recognised inside col_def
_COL_TYPE_KEYWORDS = {"INTEGER", "TEXT", "REAL", "BLOB", "NUMERIC"}
_COL_CONSTRAINT_KW = {"PRIMARY", "NOT", "UNIQUE", "DEFAULT"}


def _parse_create_table(cur: _Cursor) -> A.CreateTable:
    cur.expect_keyword("CREATE")
    cur.expect_keyword("TABLE")
    table_name = cur.expect_ident().value

    cur.expect_op("(")
    columns: List[A.ColumnDef] = []
    while True:
        columns.append(_parse_col_def(cur))
        if cur.at_op(","):
            cur.advance()
            continue
        break
    cur.expect_op(")")

    return A.CreateTable(table_name=table_name, columns=columns)


def _parse_col_def(cur: _Cursor) -> A.ColumnDef:
    name = cur.expect_ident().value

    # type name (required for W1 — sqlite allows no type but we keep it simple)
    if not cur.at("KEYWORD") or cur.peek().value not in _COL_TYPE_KEYWORDS:
        cur._fail("expected column type (INTEGER/TEXT/REAL/BLOB/NUMERIC)")
    col_type = cur.advance().value  # already uppercase from tokenizer

    primary_key = False
    not_null = False
    unique = False
    default: Optional[A.Value] = None

    # constraints in any order, zero or more
    while cur.at("KEYWORD") and cur.peek().value in _COL_CONSTRAINT_KW:
        kw = cur.peek().value
        if kw == "PRIMARY":
            cur.advance()
            cur.expect_keyword("KEY")
            primary_key = True
        elif kw == "NOT":
            cur.advance()
            cur.expect_keyword("NULL")
            not_null = True
        elif kw == "UNIQUE":
            cur.advance()
            unique = True
        elif kw == "DEFAULT":
            cur.advance()
            # W1: default must be a literal (NUM or STR)
            t = cur.peek()
            if t.type == "NUM":
                default = A.Value(int(t.value))
            elif t.type == "STR":
                default = A.Value(t.value)
            else:
                cur._fail("DEFAULT expects a literal")
            cur.advance()
        else:
            break  # pragma: no cover — guarded by the while condition

    return A.ColumnDef(
        name=name,
        type=col_type,
        primary_key=primary_key,
        not_null=not_null,
        unique=unique,
        default=default,
    )


# ---------------------------------------------------------------------------
# INSERT
# ---------------------------------------------------------------------------

def _parse_insert(cur: _Cursor) -> A.Insert:
    cur.expect_keyword("INSERT")
    cur.expect_keyword("INTO")
    table_name = cur.expect_ident().value

    columns: Optional[List[str]] = None
    if cur.at_op("("):
        cur.advance()
        cols: List[str] = []
        while True:
            cols.append(cur.expect_ident().value)
            if cur.at_op(","):
                cur.advance()
                continue
            break
        cur.expect_op(")")
        columns = cols

    cur.expect_keyword("VALUES")

    rows: List[List[A.Expr]] = []
    while True:
        cur.expect_op("(")
        vals: List[A.Expr] = []
        while True:
            vals.append(_parse_expr(cur))
            if cur.at_op(","):
                cur.advance()
                continue
            break
        cur.expect_op(")")
        rows.append(vals)
        if cur.at_op(","):
            cur.advance()
            continue
        break

    return A.Insert(table_name=table_name, columns=columns, values=rows)


# ---------------------------------------------------------------------------
# SELECT
# ---------------------------------------------------------------------------

def _parse_select(cur: _Cursor) -> A.Select:
    cur.expect_keyword("SELECT")

    # projection list
    projections: List[Union[str, A.Expr]] = []
    while True:
        if cur.at_op("*"):
            cur.advance()
            projections.append("*")
        else:
            projections.append(_parse_expr(cur))
        if cur.at_op(","):
            cur.advance()
            continue
        break

    from_table: Optional[str] = None
    where: Optional[A.Expr] = None
    order_by: Optional[List[A.OrderTerm]] = None
    limit: Optional[A.Expr] = None
    offset: Optional[A.Expr] = None
    joins: Optional[List[A.Join]] = None
    group_by: Optional[List[A.Expr]] = None
    having: Optional[A.Expr] = None

    if cur.at_keyword("FROM"):
        cur.advance()
        from_table = cur.expect_ident().value

    # WHERE — parsed syntactically, executor may refuse later
    if cur.at_keyword("WHERE"):
        cur.advance()
        where = _parse_expr(cur)

    # GROUP BY / HAVING — parsed for completeness, executor refuses in W1
    if cur.at_keyword("GROUP"):
        cur.advance()
        cur.expect_keyword("BY")
        group_by = []
        while True:
            group_by.append(_parse_expr(cur))
            if cur.at_op(","):
                cur.advance()
                continue
            break
    if cur.at_keyword("HAVING"):
        cur.advance()
        having = _parse_expr(cur)

    # ORDER BY — parsed syntactically, executor refuses in W1
    if cur.at_keyword("ORDER"):
        cur.advance()
        cur.expect_keyword("BY")
        order_by = []
        while True:
            term_expr = _parse_expr(cur)
            ascending = True
            if cur.at_keyword("ASC"):
                cur.advance()
            elif cur.at_keyword("DESC"):
                cur.advance()
                ascending = False
            order_by.append(A.OrderTerm(column=term_expr, ascending=ascending,
                                         nulls_first=False))
            if cur.at_op(","):
                cur.advance()
                continue
            break

    # LIMIT / OFFSET — parsed syntactically, executor refuses in W1
    if cur.at_keyword("LIMIT"):
        cur.advance()
        limit = _parse_expr(cur)
    if cur.at_keyword("OFFSET"):
        cur.advance()
        offset = _parse_expr(cur)

    # JOIN — parsed syntactically, executor refuses in W1
    # (We look for INNER JOIN here; other join kinds can be added later.)
    while cur.at_keyword("INNER") or cur.at_keyword("JOIN"):
        kind = "INNER"
        if cur.at_keyword("INNER"):
            cur.advance()
            cur.expect_keyword("JOIN")
        else:
            cur.advance()  # JOIN alone → INNER
        join_table = cur.expect_ident().value
        cur.expect_keyword("ON")
        on_expr = _parse_expr(cur)
        if joins is None:
            joins = []
        joins.append(A.Join(table=join_table, on=on_expr, kind=kind))

    return A.Select(
        columns=projections,
        from_table=from_table,
        where=where,
        order_by=order_by,
        limit=limit,
        offset=offset,
        joins=joins,
        group_by=group_by,
        having=having,
    )


# ---------------------------------------------------------------------------
# Expression parser (precedence climbing via recursive descent)
# ---------------------------------------------------------------------------
#
# Precedence (lowest → highest):
#   OR
#   AND
#   comparison  (=  <>  !=  <  >  <=  >=)    -- non-associative
#   concat      ||
#   additive     +  -
#   multiplicative  *  /  %
#   unary minus
#   primary

_CMP_OPS = {"=", "<>", "!=", "<", ">", "<=", ">="}


def _parse_expr(cur: _Cursor) -> A.Expr:
    return _parse_or(cur)


def _parse_or(cur: _Cursor) -> A.Expr:
    left = _parse_and(cur)
    while cur.at_keyword("OR"):
        cur.advance()
        right = _parse_and(cur)
        left = A.BinaryOp(op="OR", left=left, right=right)
    return left


def _parse_and(cur: _Cursor) -> A.Expr:
    left = _parse_cmp(cur)
    while cur.at_keyword("AND"):
        cur.advance()
        right = _parse_cmp(cur)
        left = A.BinaryOp(op="AND", left=left, right=right)
    return left


def _parse_cmp(cur: _Cursor) -> A.Expr:
    left = _parse_concat(cur)
    # comparison is non-associative: at most one operator
    t = cur.peek()
    if t.type == "OP" and t.value in _CMP_OPS:
        op = cur.advance().value
        right = _parse_concat(cur)
        return A.BinaryOp(op=op, left=left, right=right)
    # IS NULL / IS NOT NULL
    if cur.at_keyword("IS"):
        cur.advance()
        neg = False
        if cur.at_keyword("NOT"):
            cur.advance()
            neg = True
        cur.expect_keyword("NULL")
        op = "IS NOT NULL" if neg else "IS NULL"
        return A.UnaryOp(op=op, operand=left)
    return left


def _parse_concat(cur: _Cursor) -> A.Expr:
    left = _parse_add(cur)
    while cur.at_op("||"):
        cur.advance()
        right = _parse_add(cur)
        left = A.BinaryOp(op="||", left=left, right=right)
    return left


def _parse_add(cur: _Cursor) -> A.Expr:
    left = _parse_mul(cur)
    while cur.at_op("+") or cur.at_op("-"):
        op = cur.advance().value
        right = _parse_mul(cur)
        left = A.BinaryOp(op=op, left=left, right=right)
    return left


def _parse_mul(cur: _Cursor) -> A.Expr:
    left = _parse_unary(cur)
    while cur.at_op("*") or cur.at_op("/") or cur.at_op("%"):
        op = cur.advance().value
        right = _parse_unary(cur)
        left = A.BinaryOp(op=op, left=left, right=right)
    return left


def _parse_unary(cur: _Cursor) -> A.Expr:
    if cur.at_op("-"):
        cur.advance()
        operand = _parse_unary(cur)
        return A.UnaryOp(op="-", operand=operand)
    if cur.at_op("+"):
        cur.advance()
        return _parse_unary(cur)  # unary + is a no-op
    return _parse_primary(cur)


def _parse_primary(cur: _Cursor) -> A.Expr:
    t = cur.peek()

    # NULL literal
    if t.type == "KEYWORD" and t.value == "NULL":
        cur.advance()
        return A.Value(None)

    # numeric literal
    if t.type == "NUM":
        cur.advance()
        return A.Value(int(t.value))

    # string literal
    if t.type == "STR":
        cur.advance()
        return A.Value(t.value)

    # parenthesised expression
    if t.type == "OP" and t.value == "(":
        cur.advance()
        inner = _parse_expr(cur)
        cur.expect_op(")")
        return inner

    # identifier → column ref or function call
    if t.type == "IDENT":
        cur.advance()
        name = t.value
        # function call?
        if cur.at_op("("):
            cur.advance()
            arg: Optional[A.Expr] = None
            if not cur.at_op(")"):
                arg = _parse_expr(cur)
            cur.expect_op(")")
            return A.FunctionCall(name=name, arg=arg)
        # optional table.column
        if cur.at_op("."):
            cur.advance()
            col = cur.expect_ident().value
            return A.ColumnRef(name=col, table=name)
        return A.ColumnRef(name=name, table=None)

    cur._fail(f"unexpected token {t.type} {t.value!r} in expression")
