"""CREATE TABLE executor.

Week 1: create the table in the in-memory Database.  Column constraints
(PRIMARY KEY, NOT NULL, UNIQUE, DEFAULT) are *stored* on the ColumnDef but
not yet *enforced* — enforcement is a W2 wall (the oracle will surface the
gap when we fuzz constraint violations).

This mirrors sqlite3's W1-relevant behavior:
  * ``CREATE TABLE t(a TEXT)`` → creates the table, returns no rows.
  * ``CREATE TABLE t(...)`` when ``t`` already exists → OperationalError.
"""
from __future__ import annotations

from ..parser.ast import CreateTable
from ..storage import Database


def execute_create_table(stmt: CreateTable, database: Database) -> list:
    """Execute a CREATE TABLE statement.

    Returns an empty list (DDL produces no result set).
    Raises ``sqlite3.OperationalError`` if the table already exists —
    ``Database.create_table`` handles this for us.
    """
    database.create_table(stmt.table_name, stmt.columns)
    return []
