# Mismatch Log

Append one line per fuzz mismatch discovered. Suggested format:

```
YYYY-MM-DD  SQL: <fragment>
  SQLite says : <rows>
  minidb says : <rows>
  Root cause  : <one line>
  Fix         : <commit / file / "pending">
```

This file is the project's true asset. At Week 4 Day 4, the entries below get
classified and rolled up into `LLM_blind_spots.md`. Don't polish entries here —
just log them raw as you hit walls.

## 2026-07-09

(empty — project just started)