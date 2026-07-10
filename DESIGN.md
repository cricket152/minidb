# minidb 代码设计说明

> Week 1 实现完成时的设计文档。55/55 测试通过，W1 退出条件达成。

---

## 整体架构：三段式流水线

```
SQL 文本 → [tokenizer] → Token 流 → [parser] → AST → [executor] → 结果
                                    ↑                        ↑
                              engine.execute() 协调      storage.Database 持有状态
```

`engine.execute(sql)` 是唯一入口，做三件事：

1. 调 `parse(sql)` 拿到 `List[Statement]`
2. 建一个空 `Database()`
3. 逐条语句执行，返回最后一条 SELECT 的结果

每调用一次 `execute` 都是全新数据库——这跟 oracle 里 `sqlite3.connect(':memory:')` 每次新建连接是对称的，两边都从零开始，`==` 比较才公平。

---

## 设计决策逐一拆解

### 1. Parser 纯语法，Executor 守墙

这是整个项目最重要的设计决策。

parser 把 `WHERE`、`ORDER BY`、`LIMIT`、`JOIN`、`GROUP BY`、`HAVING` **全部解析进 AST**，一个都不漏。但 executor 在 `select.py` 开头做门禁检查：

```python
if stmt.where is not None:
    raise NotImplementedError("WHERE is a Week 2 wall")
if stmt.order_by is not None:
    raise NotImplementedError("ORDER BY is a Week 2 wall")
# ... limit, offset, joins, group_by, having 同理
```

**为什么这么分？** 因为 parser 是**可复用资产**——W2 实现 WHERE 时，parser 一行都不用改，只需在 executor 里去掉那道门禁。如果 parser 只解析 W1 支持的语法，那 W2 第一件事就是重写 parser，之前写的测试全得改。

executor 的门禁就是学习计划里说的"墙"——**W2-W4 的功能不是不存在，而是明确挡住，逼你正面撞墙**。`NotImplementedError` 不是 bug，是教学信号。

### 2. NEVER-LIE 原则

整个代码库里，**任何未实现的路径都 raise，绝不静默返回错误结果**。

- `FunctionCall`（`COUNT`、`SUM` 等）在 `expr.py` 里 raise `NotImplementedError`
- `WHERE` 评估在 `select.py` 里 raise `NotImplementedError`
- 不支持的类型亲和（BLOB/REAL/NUMERIC）在 `insert.py` 里保持原值不转换（而不是瞎转）

**为什么这么严格？** 因为这个项目的核心验证手段是 `oracle.compare()`——它拿你的结果跟真 sqlite3 做 `==`。如果你静默返回一个"看起来差不多"的错误结果，compare 会返回 False，但你不**知道**是哪里错了。raise 的话，compare 也返回 False（因为 try/except 捕获异常→False），但你**知道自己撞了哪堵墙**。

### 3. Oracle 的独立性设计

`oracle.py` 里的 `_split_statements()` 是一个**独立的状态机**，完全不复用 minidb 的 tokenizer。

这是故意的。如果 oracle 用 minidb 的 tokenizer 来拆分语句，那 tokenizer 有 bug 的时候，oracle 和 minidb 会**犯一样的错**，compare 永远返回 True——你的 bug 就被掩盖了。oracle 必须用完全不同的实现，这样两边的 bug 才不会互相抵消。

`compare()` 的逻辑也很简单粗暴：

```python
def compare(sql):
    try:
        mine = minidb_execute(sql)
    except Exception:
        return False  # 任何异常 = 不通过
    truth = real_sqlite(sql)
    return mine == truth
```

**LLM 永远不是裁判**。`==` 是裁判。你跟 sqlite3 结果一样就 True，不一样就 False，没有"差不多对"的灰色地带。这就是为什么学习计划里说 mismatches 是项目真正的资产——每个 False 都是一个你跟 sqlite3 行为不同的具体证据。

### 4. AST 扩展：让 `SELECT 1` 能表达

原始 AST 里 `Select.columns: List[str]` 只能存列名。但 `SELECT 1`、`SELECT 'hello'`、`SELECT 1 + 2` 没有列名——它们是表达式。

改成 `List[Union[str, Expr]]`：

- `"*"` → 字符串（全选）
- `"column_name"` → 字符串（W1 简化，裸列名不包成 ColumnRef）
- `Value(1)` / `BinaryOp(...)` → Expr 节点（字面量和表达式）

这个设计让 `SELECT 1`（无 FROM）和 `SELECT a FROM t`（有 FROM）用同一套执行逻辑：遍历 columns，对每个元素求值。无 FROM 时没有行上下文，有 FROM 时逐行求值。

### 5. 行用 Tuple，不用 Dict

`Table.rows` 是 `List[Tuple]`，不是 `List[Dict]`。

因为 `sqlite3` 的 `cursor.fetchall()` 返回的就是 tuple 列表。oracle 做 `mine == truth` 时，`[(1, 'hello')] == [(1, 'hello')]` 直接成立。如果用 dict，`{'a': 1, 'b': 'hello'}` 跟 `(1, 'hello')` 比较就是 False——你得写转换逻辑，转换逻辑本身又可能出 bug。

用 tuple 的代价是 executor 里要靠 `column_index(name)` 来按位置取值，但这正是 sqlite3 的做法——列在表里是有序的，位置就是语义。

### 6. 类型亲和的简化

sqlite3 的[类型亲和规则](https://www.sqlite.org/datatype3.html#type_affinity)很复杂（NUMERIC 的行为尤其诡异）。W1 只实现了两条最简单的：

- **TEXT 列**：插入 int/float 时转成 str。`INSERT INTO t VALUES(42)` 存进去是 `'42'`，跟 sqlite3 一致。
- **INTEGER 列**：插入 str 时尝试 `int()`，成功就存 int，失败存 str。`INSERT INTO t VALUES('42')` 存进去是 `42`（int）。
- **NULL**：保持 None，不转换。

BLOB/REAL/NUMERIC 的亲和行为故意不实现——那是 W2 撞墙时会发现的 mismatch，留给你去修。

### 7. 多语句支持

`parse(sql)` 返回 `List[Statement]`，不是单个 Statement。`engine.execute()` 逐条执行，返回最后一条的结果。

这跟 oracle 的 `real_sqlite()` 对称——它也把 SQL 按 `;` 拆分，在同一个 `:memory:` 连接上逐条执行，返回最后一条的 fetchall。

这样测试就能写 `compare("CREATE TABLE t(a TEXT); INSERT INTO t VALUES('x'); SELECT * FROM t")`，一条链验证三件套。每条 compare 都是一次完整的"建表→插数据→查询"闭环。

---

## 文件职责一览

| 文件 | 职责 | 行数 |
|---|---|---|
| `parser/tokenizer.py` | 词法分析：SQL → Token 流 | 186 |
| `parser/ast.py` | AST 数据类定义 | ~111 |
| `parser/parser.py` | 递归下降语法分析：Token → AST | ~560 |
| `storage.py` | 内存数据结构：Database + Table | ~76 |
| `executor/expr.py` | 表达式求值（算术/比较/逻辑/\|\|） | ~142 |
| `executor/create_table.py` | CREATE TABLE 执行 | ~25 |
| `executor/insert.py` | INSERT 执行（含类型亲和） | ~117 |
| `executor/select.py` | SELECT 执行（含 W2+ 门禁） | ~92 |
| `executor/__init__.py` | isinstance 分发 | ~34 |
| `engine.py` | 顶层入口：parse → 执行 → 返回 | ~50 |
| `tests/oracle.py` | 差异测试裁判 | ~120 |
| `tests/test_smoke.py` | 契约测试（5 条） | ~93 |
| `tests/test_week1.py` | W1 功能测试（50 条 compare） | ~90 |

Parser 占了最大比重（~560 行），因为它要解析全部 W1-W3 语法——这是"parser 纯语法"决策的代价，但收益是 W2-W4 不用再动 parser。

---

## 数据流走查：一条 SQL 从头到尾

以 `compare("CREATE TABLE t(a TEXT); INSERT INTO t VALUES('x'); SELECT * FROM t")` 为例：

### minidb 侧

```
engine.execute(sql)
  └→ parse(sql)
       └→ tokenize(sql) → [CREATE, TABLE, t, (, a, TEXT, ), ;, INSERT, ...]
       └→ _parse_stmt() × 3 → [CreateTable(t, [ColumnDef(a,TEXT)]),
                                 Insert(t, None, [[Value('x')]]),
                                 Select(['*'], 't', ...)]
  └→ Database()  # 空数据库
  └→ execute_statement(CreateTable, db)
       └→ create_table.execute_create_table → db.create_table('t', [...]) → []
  └→ execute_statement(Insert, db)
       └→ insert.execute_insert → eval_expr(Value('x')) → 'x'
                                → _apply_affinity(TEXT, 'x') → 'x'
                                → table.rows.append(('x',)) → []
  └→ execute_statement(Select, db)
       └→ select.execute_select → 检查门禁（全 None，通过）
                                → columns == ['*'] → return list(table.rows)
                                → [('x',)]
  └→ return [('x',)]  # 最后一条 SELECT 的结果
```

### oracle 侧

```
real_sqlite(sql)
  └→ _split_statements(sql) → ['CREATE TABLE t(a TEXT)',
                                 'INSERT INTO t VALUES(\'x\')',
                                 'SELECT * FROM t']
  └→ conn = sqlite3.connect(':memory:')
  └→ conn.execute('CREATE TABLE t(a TEXT)') → cur.description is None → []
  └→ conn.execute('INSERT INTO t VALUES(\'x\')') → cur.description is None → []
  └→ conn.execute('SELECT * FROM t') → cur.fetchall() → [('x',)]
  └→ return [('x',)]

compare(sql) → mine == truth → [('x',)] == [('x',)] → True
```

---

## Week 2 撞墙预告

W1 结束时，这些功能在 parser 里已解析、在 executor 里被门禁挡住：

| 功能 | 门禁位置 | 撞墙时要做的 |
|---|---|---|
| **WHERE** | `select.py` 第一道 | 去掉门禁 + 实现 `eval_expr(where, row, columns)` 过滤 truthy 行 |
| **ORDER BY** | `select.py` | 排序 + NULL 排序语义（sqlite3 的 NULL 默认排最前） |
| **LIMIT/OFFSET** | `select.py` | 看似简单，但 `LIMIT -1` 语义是"返回所有行"——edge case |
| **JOIN** | `select.py` | 多表行组合 + ON 条件过滤 |
| **GROUP BY/HAVING** | `select.py` | 分组聚合 + FunctionCall 实现 |
| **类型亲和** | `insert.py` | REAL/NUMERIC/BLOB 行为。NUMERIC 尤其诡异：`INSERT INTO t VALUES('3.0')` 到 NUMERIC 列变成 `3`（int），不是 `3.0` |
| **约束** | `insert.py` | NOT NULL / UNIQUE / PRIMARY KEY 检查（目前完全不校验） |

每个 mismatch 都写进 `mismatch_log.md`，那才是真正学到东西的地方。

---

## 核心设计原则速查

| 原则 | 一句话 | 体现在哪里 |
|---|---|---|
| Parser 纯语法 | 解析所有语法，不管能不能执行 | `parser.py` 解析 WHERE/ORDER BY 等 |
| Executor 守墙 | 未到周次的功能 raise NotImplementedError | `select.py` 门禁检查 |
| NEVER-LIE | 未实现就 raise，绝不返回错误结果 | 全部 executor 模块 |
| Oracle 独立 | 裁判不参赛，oracle 不复用 minidb 代码 | `_split_statements` 独立实现 |
| LLM 非裁判 | `==` 是唯一裁判，LLM 不判断对错 | `compare()` 的 `mine == truth` |
| 行用 Tuple | 跟 sqlite3 fetchall 结构一致 | `Table.rows: List[Tuple]` |
| 每次 fresh | execute 每次新建 Database | `engine.execute` 里的 `Database()` |
| 留墙不拆 | W2+ 功能挡住不实现，逼自己撞 | `select.py` 的 6 道门禁 |
