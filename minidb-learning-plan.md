# `minidb` — 4 周学习计划：一个能跑、能 fuzz、能给 AI 当靶子的 mini SQL engine

## 背景与判断框架

### 为什么选这个项目
- **不选 React**：写组件这种工作，任务边界清晰、错了代价小、有大量训练样本，是 AI 最先吞噬的领域。
- **价值不在代码**：价值在于"谁的判断能决定一个系统的命运"。AI 能写代码，但写不出只属于你的私有判断数据。
- **AI 越强你越受益**：AI 越多产代码 → 跨系统 bug 越多 → 越需要人来判断、调试、定夺。

### 选项目的 3 个测试问题
1. **裁判是谁？** 裁判是 LLM → 必死。裁判是编译器/测试/网络/物理/数学证明 → AI 只能当工具当不了法官。
2. **正确解是否无限稀疏？** LeetCode 的"通过"稠密所以 AI 能征服；找答案稀疏的地方。
3. **做完后能否产生私有判断数据？** React JSX 留不下任何"只属于你"的东西；调过 50 次 SQLite pager 的人对"什么 query 会炸"的直觉是私有、新的、不会被训练数据覆盖的。

## Vibe coding 的边界：能干到哪、干不到哪

| 阶段 | Vibe coding 表现 |
|---|---|
| 项目结构 / 文件组织 / CLI / 测试 harness | 优秀 |
| 写 tokenizer / parser | 优秀（输入格式有 spec） |
| 调用真 SQLite 做差分 | 一行命令的事 |
| CREATE TABLE / INSERT / SELECT 基础 | 80% 能 vibe 出来 |
| WHERE 表达式评估 | 70-80% 能 vibe |
| **NULL 语义、隐式类型转换、LIKE 大小写、整数溢出、`'1' = 1`** | **LLM 系统性翻车** |
| GROUP BY 的 NULL 分组 / 聚合函数对 NULL 处理 | 大概率写错，错的还自信 |
| 查 fuzz 出的不匹配原因 | **大概率编出半真半假的解释** |

**关键转折**：当 `real_sqlite_output != your_output`，你不知道差在哪 —— 这就是"墙"。墙后面 LLM 和你一样瞎（它没看过你的 fuzz 输出）。这道墙就是学习的地方，逼你亲自读 SQLite 文档、亲自写 minimal repro。

### 4 周节奏设计原则
- **W1**：AI 全速 vibe 建骨架，AI 干 90%。
- **W2**：AI 继续实现细节，**第一次 hit 墙**。错处不让 AI 瞎改，记下"哪些 case LLM 自己修不好"。
- **W3**：你不再请 AI 实现，只请 AI 解释。你亲自修。
- **W4**：产出 (1) 能用的 mini SQL (2) "LLM 在 SQL 语义哪类问题上系统性认错" 的私人笔记 —— **第二份才是资产**。

---

## 项目规格

- **语言**：Python（语法简单，1-2 天可上手）
- **目标**：支持 `CREATE TABLE / INSERT / SELECT (WHERE, ORDER BY, LIMIT, 简单 JOIN, COUNT/SUM/AVG)`，**语义严格对齐真 SQLite**
- **裁判**：Python 标准库 `sqlite3` 模块
- **时间预期**：每周 10-15 小时有效投入

---

## Week 1 — Vibe sprint：项目骨架 + 差分裁判上线

**目标**：不追求功能，追求"差异可见"。哪怕只支持 `SELECT 1` 也行。

### Day 1-2
- 用 Cursor / Claude Code 起 skeleton：`parser/`, `executor/`, `tests/` 三个目录
- 让 AI 写 tokenizer + AST 节点定义
- 执行逻辑写成空 stub，每条语句返回 `NotImplementedError` —— **vibe 的纪律点，避免 AI 编出"看起来实现了"的代码**

### Day 3-5
- 实现 CREATE / INSERT / SELECT * 三件套（仅文本列）
- 100% vibe 可成的范围，AI 给你，你看一下，跑通就过

### Day 6-7 — 整个项目的灵魂步骤
写一个 `oracle.py`：
```python
import sqlite3

def compare(sql: str):
    mine = mydb.execute(sql)
    truth = sqlite3.connect(":memory:").execute(sql).fetchall()
    return mine == truth
```
- 写 50 个手写 SQL，调 `compare()` 全 pass
- **这个文件就是你的"诚实导师"** —— 它只回答 True/False，从不解释为什么。真导师是你的。

### Week 1 出口
`compare("SELECT * FROM t")` 与 sqlite 输出完全一致。50 个基础 SQL 通过。

---

## Week 2 — 让差异开始说话：WHERE / NULL / 类型

### Day 1-3 — 给 AI 全权，眼看第一道墙
- 实现 WHERE 表达式：支持 `=, <>, <, >, AND, OR`，列比较
- 生成 100 个随机 SQL 让 AI 写 fuzz generator
- 跑 fuzz 一夜，早上看 mismatch 列表 —— **第一次撞墙**

### Day 4 — 这一天学习量 > 之前全部
fuzz 会暴露这类不匹配：
- `WHERE col = '1'` vs `WHERE col = 1`（文本 vs 整数比较的 SQLite 类型亲和规则）
- `WHERE NOT NULL`
- `WHERE col = NULL`（SQLite 里**永远 false**）
- `WHERE NULL = NULL`（同上）

**让 AI 给解释，记下它说的；自己用真 SQLite 跑 case 验证 AI 解释的真假。** 你会第一次发现 AI 在某件事上自信地错着 —— 这就叫私有判断数据采集。

### Day 5-7
- 实现修复（**你本人写**，AI 当解释员不当主写）
- 实现 LIKE（大小写 / `% _`）、`IS NULL / IS NOT NULL`、隐式转换
- 每个修复前先记 `mismatch_log.md` 一行：
  > "SQLite says A, my code says B, root cause is _"

### Week 2 出口
100+ 通过的 fuzz，1 份 `mismatch_log.md`，每条记录都是一次"我和 LLM 一起错、然后我学到正确"的时刻。

---

## Week 3 — 进入真正硬骨头：聚合 + JOIN

这部分 vibe coding 失败率 60%+，是计划的真正硬点。

### Day 1-3
- 实现 `COUNT / SUM / AVG / GROUP BY / HAVING`
- 重点赌 NULL 处理、空表聚合（`COUNT(*)` 空表返回 0 不是 NULL）
- Fuzz，看 mismatch 反馈 —— **几乎一定有一堆不匹配**
- 修。这些地方不是炼丹，是 SQLite 文档清楚定义的，但 AI 训练数据互相冲突

### Day 4-7
- 实现简单 INNER JOIN（两表）
- JOIN 的列歧义解析、`JOIN ... ON` 表达式、`SELECT *` 结果列名
- Fuzz 对照真 SQLite

### Week 3 出口
JOIN + GROUP BY 都能跑通内嵌 fuzz。你已经入门了计算机科班最重要的内核底座之一。

---

## Week 4 — 反思与资产化

这才是"不为 AI 取代"的回报兑现期。

### Day 1-3 — Hard 模式加题
挑一个加进项目（四选一）：
- (a) ORDER BY 多列 NULLS LAST
- (b) 子查询 in SELECT
- (c) UNION
- (d) 简单 transactions

走一遍 fuzz-修流程。

### Day 4 — 把整月不匹配日志分类
大致会发现几类：NULL 处理 / 类型转换 / 操作符优先级 / 标识符大小写 ...

写 `LLM_blind_spots.md`：

> 在 SQL 语义增量方面，将现行 LLM 拿来应用，症状是：在 X 类问题上（列出）表现出"自信地错"。这说明 LLM 的训练数据在这部分...

**这份笔记本身就是资产**：给面试官看难反驳，给自己未来判断 AI 输出可靠度做参考。

### Day 5-7
- 写 readme 上传 GitHub
- readme 最后一节诚实写：
  > "This project uses AI extensively for scaffolding. AI fails at ___. I had to learn ___."
- 这份 readme 比 99% 同学简历"精通 SQL"真

### Week 4 出口
一个有 600 星潜力的 repo，一份对自己有用、100% 私有的判断数据。

---

## 坦白说

- 不要求一开始就有强工程能力："会写测试 + 会读 sqlite 文档 + 会动 Python" 就够了
- 不要求写出"凭行为模仿"那种系统 —— SQLite 的行为已被 `sqlite3` 模块直接出口给你，不用逆向任何东西，只是**模仿一个有官方文档的 spec**，门槛低很多
- 第一周后代码能力会因天天练**不实际行动**自然增长：修补 fuzz 出来的语义边角 case 是最好的代码量教练

---

## 完成后的延伸路径

W4 结束若想继续，把同样格子（vibe 建骨架 → fuzz 当裁判 → 周四资产化笔记）复用到：

- Mini-Regex — 写一个能匹配基础正则的引擎，用 Python `re` 做差分
- Mini-Git — 实现到 `.git` 目录读写 + `add/commit/log/diff`
- Mini-Redis Protocol — 实现 RESP 协议解析 + 几个基础命令，和真 Redis 对拍

连续 3 个月你就有 3 个项目 + 3 个私有错误资源库，度度不一样但格子一样。

---

## 关键纪律（写在终端贴条上）

1. **fuzz 是裁判，LLM 不是裁判**。LLM 解释可以听，但 mismatch 的最终事实以 `oracle.py` 为准。
2. **不让 LLM 瞎改墙后面的代码**。撞墙就在 `mismatch_log.md` 记一行，下一阶段才处理。
3. **每周最后一件事：整理这一周的 `mismatch_log` 成分类**。这是资产化的唯一动作，别跳过。
4. **不抄 SQLite 源码**。只看官方文档 + 行为黑盒，否则私有判断就被污染了。
5. **AI 给的解释用真 SQLite 验一遍再信**。LLM 解释在 NULL 和类型语义上有稳定的半真半假倾向，验证它本身就值。