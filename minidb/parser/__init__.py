"""Parser subpackage. Public entry points: ``tokenize(src)`` and ``parse(src)``.

``tokenize`` turns raw SQL text into a list of :class:`Token`.
``parse`` turns that token list into a list of :class:`Statement` AST nodes
(see :mod:`minidb.parser.parser` for the recursive-descent implementation).
The parser is purely syntactic — it builds a complete AST (including WHERE,
ORDER BY, LIMIT, JOIN slots) even for W2+ features; the *executor* is what
refuses features that are not yet implemented.
"""
from .tokenizer import tokenize, Token
from .parser import parse, ParseError
from .ast import (
    # statements
    Statement, CreateTable, Insert, Select,
    # column definition
    ColumnDef,
    # expressions
    Expr, Value, ColumnRef, BinaryOp, UnaryOp, FunctionCall,
    # select aux
    OrderTerm, Join,
)

__all__ = [
    "tokenize", "Token",
    "parse", "ParseError",
    "Statement", "CreateTable", "Insert", "Select",
    "ColumnDef",
    "Expr", "Value", "ColumnRef", "BinaryOp", "UnaryOp", "FunctionCall",
    "OrderTerm", "Join",
]
