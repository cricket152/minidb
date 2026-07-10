"""Day 3-5 smoke tests.

These tests pin the contract for the rest of the project. They MUST stay
green at every future commit. If any of them turns unexpectedly red, that
means a regression — investigate before going further.

The Day 3-5 contract being pinned:
    1. real sqlite3 is usable and is the ground truth
    2. minidb.execute returns correct results for W1-implemented SQL
       (SELECT 1 → [(1,)], CREATE TABLE → [])
    3. oracle.compare returns True for W1-implemented paths
       (the judge never crashes and never makes things up)
    4. tokenizer produces correct tokens for a small stress snippet
"""
import sqlite3

import pytest


def test_real_sqlite_works():
    """Sanity: real sqlite3 is our ground truth, not a fragile assumption."""
    conn = sqlite3.connect(":memory:")
    try:
        conn.execute("CREATE TABLE t(a TEXT)")
        conn.execute("INSERT INTO t VALUES ('hello')")
        rows = conn.execute("SELECT * FROM t").fetchall()
        assert rows == [("hello",)]
    finally:
        conn.close()


def test_minidb_select_literal():
    """Day 3-5 invariant: execute('SELECT 1') returns [(1,)]."""
    from minidb.engine import execute

    assert execute("SELECT 1") == [(1,)]


def test_oracle_returns_true_for_implemented():
    """oracle.compare returns True for W1-implemented paths."""
    from tests.oracle import compare

    assert compare("SELECT 1") is True
    assert compare("CREATE TABLE t(a TEXT)") is True


def test_tokenizer_basic():
    """Tokenizer produces correct type + value for a small mixed snippet."""
    from minidb.parser.tokenizer import tokenize

    toks = tokenize("SELECT a FROM t WHERE a = 'x' AND b <> 1")

    # Types of the first 11 tokens (excluding EOF).
    expected_types = [
        "KEYWORD", "IDENT", "KEYWORD", "IDENT", "KEYWORD",
        "IDENT", "OP", "STR", "KEYWORD", "IDENT", "OP", "NUM",
    ]
    actual_types = [t.type for t in toks if t.type != "EOF"]
    assert actual_types[:len(expected_types)] == expected_types

    # KEYWORD token values are uppercase regardless of source case.
    assert toks[0].value == "SELECT"

    # IDENT token values preserve original source case.
    ident_a = toks[1]
    assert ident_a.type == "IDENT"
    assert ident_a.value == "a"

    # String literal value has no surrounding quotes.
    str_tok = next(t for t in toks if t.type == "STR")
    assert str_tok.value == "x"

    # Multi-char operators are emitted as one token.
    neq = next(t for t in toks if t.type == "OP" and t.value == "<>")
    assert neq is not None


def test_tokenizer_handles_comments_and_quoted_ids():
    from minidb.parser.tokenizer import tokenize

    src = (
        "-- this is a line comment\n"
        'SELECT "My Col" /* block */ FROM `weird-name`\n'
    )
    toks = tokenize(src)
    idents = [t.value for t in toks if t.type == "IDENT"]
    assert "My Col" in idents
    assert "weird-name" in idents
    # comment tokens must not survive
    assert not any("comment" in t.value.lower() for t in toks)
    assert not any("block" in t.value.lower() for t in toks)