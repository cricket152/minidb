# minidb

A mini SQL engine for learning, differential-tested against real **sqlite3**.

The honest judge rules this project. `tests/oracle.py` compares minidb's output
to real sqlite3 and returns `True` or `False` — never explanations, never
guesses. The judge is the only truth; the LLM is a tool, not an oracle.

## Status — Week 1 complete

- `minidb/parser/tokenizer.py` — lexer (keywords, string/id literals, quoted
  identifiers, integer literals, `--` / `/* */` comments, multi-char ops).
- `minidb/parser/ast.py` — AST node dataclasses (CreateTable / Insert / Select
  + Expr nodes; W2-W4 slots reserved as Optional fields).
- `minidb/parser/parser.py` — recursive-descent parser. Handles CREATE /
  INSERT / SELECT fully (parses WHERE / ORDER BY / LIMIT / JOIN / GROUP BY
  syntactically; executor refuses them).
- `minidb/storage.py` — in-memory `Database` + `Table` (rows as positional
  tuples, mirroring sqlite3 fetchall).
- `minidb/executor/` — `create_table.py`, `insert.py`, `select.py`, `expr.py`
  (expression evaluator). WHERE / ORDER BY / LIMIT / JOIN / GROUP BY /
  HAVING / aggregates raise `NotImplementedError` (W2-W4 walls preserved).
- `minidb/engine.py` — `execute(sql)`: tokenize → parse → fresh Database →
  iterate statements → return last SELECT rows or `[]`.
- `tests/oracle.py` — the judge. Multi-statement support (splits on top-level
  `;` respecting literals/comments). `compare()` returns `True` iff minidb
  output == sqlite3 output.
- `tests/test_smoke.py` — 5 contract tests (tokenizer + engine + oracle).
- `tests/test_week1.py` — 50 hand-written SQL tests via `compare()`, all
  passing.

**55/55 tests passing.** W1 exit criterion met: `compare("SELECT * FROM t")`
matches sqlite3; 50 basic SQL pass.

Week 2 onwards: implement WHERE / ORDER BY / LIMIT, start fuzz testing,
collect mismatches in `mismatch_log.md`. See `minidb-learning-plan.md` for
the full 4-week schedule.

## Quick start

```powershell
# Run the full test suite (55 tests: smoke + Week 1 acceptance)
B:\Python\python.exe -m pytest tests/ -v
```

## Project structure

```
minidb/                          # project root
├── minidb/                      # the engine package
│   ├── parser/
│   │   ├── __init__.py          # exposes tokenize() / parse() / ParseError
│   │   ├── tokenizer.py         # lexer
│   │   ├── parser.py            # recursive-descent parser
│   │   └── ast.py               # AST node dataclasses
│   ├── executor/
│   │   ├── __init__.py          # statement dispatch (isinstance)
│   │   ├── create_table.py      # CREATE TABLE executor
│   │   ├── insert.py            # INSERT executor (affinity, DEFAULT, NULL)
│   │   ├── select.py            # SELECT executor (W1: *, cols, expr; W2+ → NotImplementedError)
│   │   └── expr.py              # expression evaluator (arith, concat, cmp, AND/OR)
│   ├── storage.py               # in-memory Database + Table
│   └── engine.py                # top-level execute() entry
├── tests/
│   ├── oracle.py                # differential judge: sqlite3 ↔ minidb
│   ├── test_smoke.py            # contract invariants (5 tests)
│   └── test_week1.py            # Week 1 acceptance (50 compare() tests)
├── minidb-learning-plan.md      # the 4-week plan — read first
├── mismatch_log.md              # your ongoing private dataset (Wk 2+)
├── conftest.py                  # pytest rootdir anchor
├── requirements.txt
└── README.md                    # this file
```

## Why this project exists

The plan answers this in full; the short version: AI will be writing most of
the easy code. The thing AI cannot replace is the judgment that decides a
system's fate when no spec covers the case. The judge here is `sqlite3`, which
spares no hallucination. Every mismatch logged in `mismatch_log.md` is
private judgment data — yours, not the model's. See
`minidb-learning-plan.md` §"Why this project".