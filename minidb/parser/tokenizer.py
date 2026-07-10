"""SQL tokenizer.

Day 1-2 deliverable per `minidb-learning-plan.md`. Handles:
  - whitespace + newlines
  - line comments (`--`) and block comments (`/* ... */`)
  - single-quoted string literals with `''` escape
  - double-quoted and backtick-quoted identifiers
  - integer literals (floats deferred to Week 2)
  - case-insensitive keywords (vs. bare identifiers preserving original case)
  - multi-char operators: `<>`, `!=`, `<=`, `>=`, `||`
  - single-char operators: `= < > ( ) { } , * ; . + - / %`

Design note. This is the disciplined Day 1 piece: input format is precisely specified
(SQLite lexing rules are documented), so AI vibe-coding works well here. Anything
that depends on SQLite's runtime SEMANTICS (NULL, type affinity, etc.) goes in the
executor and is NOT vibe-coded — see mismatch_log.md discipline.
"""
from dataclasses import dataclass
from typing import List


# A deliberately tiny keyword set. We only recognize keywords we plan to support
# in Week 1-3. Unknown identifier-shaped tokens fall through to IDENT so that
# real column names like `select_id` aren't wrongly classified as keyword.
KEYWORDS = {
    "SELECT", "FROM", "WHERE", "INSERT", "INTO", "VALUES",
    "CREATE", "TABLE", "AND", "OR", "NOT", "NULL", "IS",
    "INTEGER", "TEXT", "REAL", "BLOB", "NUMERIC",
    "PRIMARY", "KEY", "UNIQUE", "DEFAULT",
    "ORDER", "BY", "ASC", "DESC", "LIMIT", "OFFSET",
    "GROUP",  "HAVING",
    "INNER", "JOIN", "ON",
    "COUNT",  "SUM", "AVG", "MIN", "MAX",
}


@dataclass
class Token:
    type: str   # one of: IDENT, KEYWORD, NUM, STR, OP, EOF
    value: str  # lexeme. For KEYWORD it is uppercase. For IDENT it preserves source case.
    line: int = 0
    col: int = 0


def tokenize(src: str) -> List[Token]:
    tokens: List[Token] = []
    i = 0
    n = len(src)
    line = 1
    col = 1

    while i < n:
        c = src[i]

        # whitespace
        if c in " \t\r":
            i += 1
            col += 1
            continue
        if c == "\n":
            i += 1
            line += 1
            col = 1
            continue

        # line comment: -- ... EOL
        if c == "-" and i + 1 < n and src[i + 1] == "-":
            j = src.find("\n", i)
            end = j if j != -1 else n
            i = end
            continue  # newline (if any) handled next iteration

        # block comment: /* ... */
        if c == "/" and i + 1 < n and src[i + 1] == "*":
            j = src.find("*/", i + 2)
            end = (j + 2) if j != -1 else n
            # advance line counter for newlines inside the comment
            for k in range(i, end):
                if src[k] == "\n":
                    line += 1
                    col = 1
            i = end
            continue

        # string literal: 'foo' with '' as escaped quote
        if c == "'":
            start_line, start_col = line, col
            buf: List[str] = []
            i += 1
            col += 1
            closed = False
            while i < n:
                ch = src[i]
                if ch == "'":
                    if i + 1 < n and src[i + 1] == "'":
                        buf.append("'")
                        i += 2
                        col += 2
                        continue
                    i += 1
                    col += 1
                    closed = True
                    break
                if ch == "\n":
                    line += 1
                    col = 1
                else:
                    col += 1
                buf.append(ch)
                i += 1
            if not closed:
                raise SyntaxError(f"unterminated string literal at line {start_line} col {start_col}")
            tokens.append(Token("STR", "".join(buf), start_line, start_col))
            continue

        # quoted identifier: "foo" OR `foo`
        if c == '"' or c == "`":
            quote = c
            start_line, start_col = line, col
            buf: List[str] = []
            i += 1
            col += 1
            closed = False
            while i < n:
                ch = src[i]
                if ch == quote:
                    i += 1
                    col += 1
                    closed = True
                    break
                if ch == "\n":
                    line += 1
                    col = 1
                else:
                    col += 1
                buf.append(ch)
                i += 1
            if not closed:
                raise SyntaxError(f"unterminated identifier at line {start_line} col {start_col}")
            tokens.append(Token("IDENT", "".join(buf), start_line, start_col))
            continue

        # integer literal (floats deferred to Week 2)
        if c.isdigit():
            start = i
            start_col = col
            while i < n and src[i].isdigit():
                i += 1
                col += 1
            tokens.append(Token("NUM", src[start:i], line, start_col))
            continue

        # identifier or keyword (letters, digits, _)
        if c.isalpha() or c == "_":
            start = i
            start_col = col
            while i < n and (src[i].isalnum() or src[i] == "_"):
                i += 1
                col += 1
            word = src[start:i]
            upper = word.upper()
            if upper in KEYWORDS:
                tokens.append(Token("KEYWORD", upper, line, start_col))
            else:
                tokens.append(Token("IDENT", word, line, start_col))
            continue

        # multi-char operators first
        two = src[i:i + 2]
        if two in ("<>", "!=", "<=", ">=", "||"):
            tokens.append(Token("OP", two, line, col))
            i += 2
            col += 2
            continue

        # single-char operators
        if c in "=<>(){},*;.+-%/":
            tokens.append(Token("OP", c, line, col))
            i += 1
            col += 1
            continue

        raise SyntaxError(f"unexpected char {c!r} at line {line} col {col}")

    tokens.append(Token("EOF", "", line, col))
    return tokens