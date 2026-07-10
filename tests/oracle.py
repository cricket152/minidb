"""The honest judge.

`compare(sql)` returns True iff minidb's output exactly matches real sqlite3's
output for the same SQL. It returns False (NEVER crashes) when minidb raises
NotImplementedError or any other exception — that is a deliberate design
choice: in this project the LLM is not allowed to be the judge, and the
spec-vs-implementation gap is the learning material, not an error to paper over.

The judge never explains WHY two outputs differ. If minidb returns
``[(1,), (2,)]`` and sqlite3 returns ``[(2,), (1,)]`` the answer is False, full
stop. Explaining the gap is YOUR job — see `mismatch_log.md` discipline in
`minidb-learning-plan.md`.
"""
import sqlite3

from minidb.engine import execute as minidb_execute


def _split_statements(sql: str) -> list:
    r"""Split SQL on top-level ; respecting literals and comments.

    Handles:
    - '...' strings with '' escape
    - "..." quoted identifiers with "" escape
    - `...` backtick identifiers
    - -- line comments (to end of line)
    - /* */ block comments

    The splitter is deliberately self-contained (does NOT reuse minidb's
    tokenizer) so that an oracle bug never masks a minidb bug.
    """
    statements = []
    buf = []
    i, n = 0, len(sql)

    while i < n:
        ch = sql[i]

        # -- line comment
        if ch == "-" and i + 1 < n and sql[i + 1] == "-":
            while i < n and sql[i] != "\n":
                buf.append(sql[i])
                i += 1
            continue

        # /* block comment */
        if ch == "/" and i + 1 < n and sql[i + 1] == "*":
            buf.append(ch)
            buf.append(sql[i + 1])
            i += 2
            while i < n and not (sql[i] == "*" and i + 1 < n and sql[i + 1] == "/"):
                buf.append(sql[i])
                i += 1
            if i < n:
                buf.append(sql[i])
                buf.append(sql[i + 1])
                i += 2
            continue

        # '...' string literal with '' escape
        if ch == "'":
            buf.append(ch)
            i += 1
            while i < n:
                buf.append(sql[i])
                if sql[i] == "'":
                    if i + 1 < n and sql[i + 1] == "'":
                        buf.append(sql[i + 1])
                        i += 2
                        continue
                    i += 1
                    break
                i += 1
            continue

        # "..." quoted identifier with "" escape
        if ch == '"':
            buf.append(ch)
            i += 1
            while i < n:
                buf.append(sql[i])
                if sql[i] == '"':
                    if i + 1 < n and sql[i + 1] == '"':
                        buf.append(sql[i + 1])
                        i += 2
                        continue
                    i += 1
                    break
                i += 1
            continue

        # `...` backtick identifier
        if ch == "`":
            buf.append(ch)
            i += 1
            while i < n:
                buf.append(sql[i])
                if sql[i] == "`":
                    i += 1
                    break
                i += 1
            continue

        # ; statement separator
        if ch == ";":
            stmt = "".join(buf).strip()
            if stmt:
                statements.append(stmt)
            buf = []
            i += 1
            continue

        buf.append(ch)
        i += 1

    stmt = "".join(buf).strip()
    if stmt:
        statements.append(stmt)
    return statements


def real_sqlite(sql: str):
    """Run sql on real sqlite3 and return fetched rows (list of tuples).

    For DDL/DML (no description) returns []. For SELECT returns fetchall().
    All statements run in a fresh in-memory database — multiple-statement
    strings (separated by ;) share this in-memory connection.

    Returns the *last* statement's result: if the final statement is a SELECT,
    its rows are returned; otherwise [].
    """
    conn = sqlite3.connect(":memory:")
    try:
        stmts = _split_statements(sql)
        if not stmts:
            return []
        cur = None
        for stmt in stmts:
            cur = conn.execute(stmt)
        if cur is not None and cur.description is not None:
            return cur.fetchall()
        return []
    finally:
        conn.close()


def compare(sql: str) -> bool:
    """True iff minidb output exactly matches sqlite3 output. Never raises."""
    try:
        mine = minidb_execute(sql)
    except (NotImplementedError, Exception):
        # Not implemented yet, OR a real bug. Both are honest "False" — the
        # project treats an unimplemented path the same as a failing path,
        # because both mean "minidb does not yet have correct behavior here".
        return False

    truth = real_sqlite(sql)
    return mine == truth


def compare_many(sqls) -> dict:
    """Run compare() over a list of SQL strings. Prints per-FAIL line + summary."""
    passed, failed = [], []
    for s in sqls:
        if compare(s):
            passed.append(s)
        else:
            failed.append(s)
            print(f"FAIL: {s}")
    print(f"pass={len(passed)} fail={len(failed)}")
    return {"pass": passed, "fail": failed}