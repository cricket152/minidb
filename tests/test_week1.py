"""Week 1 acceptance tests -- 50 hand-written SQL strings.

Each test asserts that ``oracle.compare(sql)`` returns True, i.e. minidb's
output exactly matches real sqlite3's output.  The judge never explains
why a comparison fails -- see ``mismatch_log.md`` for the discipline.

Scope (Week 1, Day 3-7):
  - Literal SELECT expressions (no FROM)
  - CREATE TABLE (TEXT / INTEGER columns + simple constraints)
  - INSERT (single/multi-row, NULL, named-column)
  - SELECT * / SELECT col / SELECT expr FROM table
  - Case-insensitivity, whitespace tolerance, comments

Out of scope (W2-W4 walls -- must return False, not crash):
  - WHERE, ORDER BY, LIMIT, OFFSET, JOIN, GROUP BY, HAVING, aggregates
"""
import pytest

from tests.oracle import compare

# Each entry is (test_id, sql).  test_id is used for readable parametrized names.
W1_SQL = [
    # ── Literal SELECT (no FROM) — 10 ──
    ("lit_int_1",        "SELECT 1"),
    ("lit_int_zero",     "SELECT 0"),
    ("lit_int_big",      "SELECT 42"),
    ("lit_null",         "SELECT NULL"),
    ("lit_str",          "SELECT 'hello'"),
    ("lit_str_concat",   "SELECT 'a' || 'b'"),
    ("lit_add",          "SELECT 1 + 1"),
    ("lit_sub",          "SELECT 10 - 3"),
    ("lit_mul",          "SELECT 4 * 5"),
    ("lit_mod",          "SELECT 20 % 3"),

    # ── CREATE TABLE — 5 ──
    ("create_text",      "CREATE TABLE t(a TEXT)"),
    ("create_two_col",   "CREATE TABLE t(a TEXT, b TEXT)"),
    ("create_int",       "CREATE TABLE t(a INTEGER)"),
    ("create_mixed",     "CREATE TABLE t(a TEXT, b INTEGER, c TEXT)"),
    ("create_not_null",  "CREATE TABLE t(a TEXT NOT NULL)"),

    # ── INSERT + SELECT * — 10 ──
    ("insert_select",    "CREATE TABLE t(a TEXT); INSERT INTO t VALUES('x'); SELECT * FROM t"),
    ("insert_int",       "CREATE TABLE t(a INTEGER); INSERT INTO t VALUES(42); SELECT * FROM t"),
    ("insert_multi_row", "CREATE TABLE t(a TEXT); INSERT INTO t VALUES('a'),('b'),('c'); SELECT * FROM t"),
    ("insert_multi_col", "CREATE TABLE t(a TEXT, b TEXT); INSERT INTO t VALUES('x','y'); SELECT * FROM t"),
    ("insert_null",      "CREATE TABLE t(a TEXT); INSERT INTO t VALUES(NULL); SELECT * FROM t"),
    ("select_empty",     "CREATE TABLE t(a TEXT); SELECT * FROM t"),
    ("insert_named",     "CREATE TABLE t(a TEXT, b TEXT); INSERT INTO t(a) VALUES('x'); SELECT * FROM t"),
    ("insert_three_col", "CREATE TABLE t(a TEXT, b TEXT, c TEXT); INSERT INTO t VALUES('x','y','z'); SELECT * FROM t"),
    ("insert_two_stmt",  "CREATE TABLE t(a TEXT); INSERT INTO t VALUES('first'); INSERT INTO t VALUES('second'); SELECT * FROM t"),
    ("insert_affinity",  "CREATE TABLE t(a TEXT); INSERT INTO t VALUES(123); SELECT * FROM t"),

    # ── SELECT specific columns — 5 ──
    ("select_one_col",   "CREATE TABLE t(a TEXT, b TEXT); INSERT INTO t VALUES('x','y'); SELECT a FROM t"),
    ("select_two_col",   "CREATE TABLE t(a TEXT, b TEXT); INSERT INTO t VALUES('x','y'); SELECT a, b FROM t"),
    ("select_reverse",   "CREATE TABLE t(a TEXT, b TEXT); INSERT INTO t VALUES('x','y'); SELECT b, a FROM t"),
    ("select_int_col",   "CREATE TABLE t(a INTEGER); INSERT INTO t VALUES(42); SELECT a FROM t"),
    ("select_multi_row", "CREATE TABLE t(a TEXT); INSERT INTO t VALUES('a'),('b'); SELECT a FROM t"),

    # ── Expressions with FROM — 5 ──
    ("expr_concat",      "CREATE TABLE t(a TEXT, b TEXT); INSERT INTO t VALUES('x','y'); SELECT a || b FROM t"),
    ("expr_add",         "CREATE TABLE t(a INTEGER); INSERT INTO t VALUES(10); SELECT a + 5 FROM t"),
    ("expr_prefix",      "CREATE TABLE t(a TEXT); INSERT INTO t VALUES('x'); SELECT 'pfx_' || a FROM t"),
    ("expr_cmp",         "CREATE TABLE t(a INTEGER); INSERT INTO t VALUES(5); SELECT a > 3 FROM t"),
    ("expr_multi",       "CREATE TABLE t(a INTEGER, b INTEGER); INSERT INTO t VALUES(3,4); SELECT a + b, a * b FROM t"),

    # ── Case / whitespace / comments — 5 ──
    ("lowercase",        "select 1"),
    ("mixed_case",       "SeLeCt 'mixed'"),
    ("extra_ws",         "SELECT    1     +     2"),
    ("line_comment",     "SELECT 1 -- this is a comment\n"),
    ("block_comment",    "SELECT /* inline */ 1"),

    # ── Edge cases — 10 ──
    ("empty_str",        "SELECT ''"),
    ("escaped_quote",    "SELECT 'it''s'"),
    ("negative",         "SELECT -5"),
    ("str_with_semi",    "SELECT 'a;b'"),
    ("two_selects",      "SELECT 1; SELECT 2"),
    ("str_special",      "SELECT 'hello world!'"),
    ("concat_null",      "SELECT 'a' || NULL"),
    ("empty_two_col",    "CREATE TABLE t(a TEXT, b INTEGER); SELECT * FROM t"),
    ("str_to_int",       "CREATE TABLE t(a INTEGER); INSERT INTO t VALUES('99'); SELECT * FROM t"),
    ("nested_expr",      "SELECT ((1 + 2) * 3)"),
]


@pytest.mark.parametrize("test_id,sql", W1_SQL, ids=[t[0] for t in W1_SQL])
def test_w1_compare(test_id, sql):
    """Each W1 SQL must match sqlite3 exactly."""
    assert compare(sql) is True, (
        f"\n  SQL: {sql}\n"
        f"  minidb output != sqlite3 output -- see mismatch_log.md"
    )
