# valscope_extension

当前提供 YAML 驱动的 Schema、测试数据和 SQL 查询生成、统一单候选变异、基于语义 node group 的传递分析，以及通过方言 connector 执行数据库查询和比较结果。

## 并列 DMLScope 项目

`DMLScope/` 引入了原 DMLScope 当前工作区的完整项目快照，保留独立的生成、变异、执行和比较流程。入口为 `DMLScope/main.py`，安装与运行说明见 [DMLScope 集成说明](DMLScope/INTEGRATION.md)，原项目文档见 [DMLScope README](DMLScope/README.md)。两个系统分别运行，各自管理依赖和运行参数，数据库连接共用根目录配置。

## 核心代码

| 功能 | 位置 |
| --- | --- |
| YAML 语法配置 | `grammars/` |
| SQL、Schema 和数据生成 | `sql_generation/configurable_sql/` |
| 生成器封装 | `sql_generation/configurable_sql/generator.py` |
| 单轮/定时多轮调度与生成数量汇总 | `pipeline/runner.py` |
| set/value 统一变异算子、类型与方向记录 | `mutator/` |
| 逐候选交给后续流程处理 | `pipeline/mutation_stage.py` |
| 语义 group、set/value 双方向传递与前提证明 | `propagation/` |
| 初始化轮次数据库、逐候选执行、保存结果 | `pipeline/execution_stage.py` |
| 保留重复行的集合/数值联合比较 | `comparison/` |
| SQL AST 与数据模型 | `ast_nodes/`、`data_structures/` |
| 数据库方言解析、渲染与连接 | `sql_generation/dialects/` |
| 已有数据库表的元数据读取 | `database_metadata_fetcher.py` |
| 数据库容器恢复支持 | `pipeline/container_recovery.py` |
| 生成器、解析器和流程测试 | `tests/` |

`main.py` 中的 `RUN_CONFIG` 配置模式和公共数据库连接，`DQL_CONFIG`、`DML_CONFIG` 分别配置两条流程的运行参数。

设置 `RUN_CONFIG["sql_type"] = "dql"`（默认）运行当前 SELECT 流程，设为 `"dml"` 则直接调用 `DMLScope.main.run()`；均执行 `python main.py`。`DML_CONFIG` 和统一的 `RUN_CONFIG["dialect"]`、`RUN_CONFIG["db_config"]` 直接作为 Python 参数传入 DMLScope，无需修改其默认连接配置。

`DQL_CONFIG` 包含 `output_dir`、`overwrite_rounds`、`num_queries`、`grammar_path`、`run_hours`、`execute` 和 `numeric_tolerance`。`DML_CONFIG` 包含 `output_dir`、`run_hours`、`start_round`、`resume` 和 `preprocess_join_types`，每轮固定生成 1000 条并执行完整流程。DML 默认输出到 `generated_sql/dml/`，运行状态为输出目录中的 `run_state.json`；`resume=False` 清理后重新开始，`True` 继续原运行。

DML 使用启动根目录入口的同一个 Python 环境，根目录 `requirements.txt` 已包含其运行依赖，也可通过 `pip install '.[dml]'` 安装。DMLScope 在每轮运行中使用统一连接配置，并显式将配置传给比较工作进程；运行结束或失败后恢复原配置。`db_config` 中的 `container_name`、`wsl_distro`、`container_recovery_enabled`、`container_recovery_timeout`、`container_ready_timeout` 同时用于 DML 的容器恢复。两条流程仍按自身规则创建轮次数据库，`database` 不强制覆盖各轮数据库名。原 `DMLScope/main.py` 命令行入口也保留。

## 模块边界与扩展位置

```text
contracts/                   跨阶段数据契约，不加载 AST 或数据库实现
  mutation.py                Mutation、MutationOperator、类型与局部方向
  candidate.py               CandidateRecord，组合变异与分析结果
  comparison.py              ComparisonContract、ComparisonResult
  execution.py               QueryResult
mutator/
  engine.py                  惰性生成单个独立变异
  registry.py                统一算子注册表及稳定顺序
  operators/                 投影、谓词、JOIN、集合操作、聚合算子
propagation/
  analyzer.py                公共分析入口
  engine.py                  自底向上遍历、CTE 引用组合、规则分派
  context.py                 每个候选独立的分析上下文
  rules/                     按语义拆分的传递规则
  semantic/                  node group、列绑定、CTE、输出列依赖
  proof/                     Schema、类型、值域和表达式不变证明
  models.py                  内部传递状态、轨迹及拒绝原因
  contract_builder.py        将最终状态转换为结果比较契约
comparison/
  comparator.py              公共比较入口
  validation.py              输出形状、列位置与契约校验
  multiset.py                保留重复行的集合包含与等价比较
  alignment.py               分组键对齐与单射行匹配
  values.py                  值归一化、NULL、数值/时间/二进制/字符串方向检查
pipeline/
  mutation_stage.py          逐个候选串行调度
  execution_stage.py         轮次初始化、connector 执行与结果归档
  artifacts.py               数据库结果的 JSON 编码
```

每个候选依次经历 `Mutation → PropagationResult → ComparisonContract → ComparisonResult`。
`CandidateRecord` 在流程层持有变异和分析结果，比较器只接收两份 `QueryResult` 与最终契约，
无需读取 AST、算子或传递轨迹。被拒绝的候选没有比较契约，也不会执行 SQL。
当前候选的执行、比较和归档完成后，才生成下一个候选。

新增算子放在 `mutator/operators/` 并注册到 `registry.py`；新增传递规则放在
`propagation/rules/`，静态前提证明放在 `proof/`；结果对齐和数值比较分别在
`comparison/alignment.py`、`values.py` 扩展。数据库行为仍通过方言 connector 实现。

新流程接口示例：

```python
from mutator import Mutator
from pipeline import process_candidates

def downstream(candidate):
    mutation = candidate.mutation
    print(mutation.sql, candidate.contract)
    # 同步执行 original/mutated，再将两份 QueryResult 和契约交给 compare_results。
    return candidate.to_dict()

for record in process_candidates("SELECT AVG(x) FROM t", downstream,
                                 mutator=Mutator("DUCKDB")):
    print(record)
```

项目使用上述模块作为唯一实现，旧的转发文件及 `process_mutations` 包装入口已移除。
共享记录从 `contracts` 导入，算子注册表位于 `mutator.registry`；传递辅助类按职责从
`propagation/semantic/` 或 `propagation/proof/` 导入。流程统一使用 `process_candidates`，
通过 `CandidateRecord` 访问分析结果。已有结果文件字段、拒绝规则、重复行匹配、NULL 和数值容差行为保持一致。

## 使用

在项目根目录安装依赖并启动：

```powershell
python -m pip install -r requirements.txt
python main.py
```

在 `main.py` 的 `RUN_CONFIG` 设置模式与连接，`DQL_CONFIG` 设置查询生成参数：默认使用 PolarDB、`logic_pushdown.yaml`，
每轮生成 1000 条查询并执行完整流程，持续 24 小时。
`grammar_path` 指定 YAML 文件，`num_queries` 指定每轮查询数量。
`DQL_CONFIG` 默认设置 `overwrite_rounds=True`，每次启动先移除输出根目录中的旧 `roundN`
文件和目录，直接从 `generated_sql/round1/` 开始，随后为 `round2`、`round3`。
数据库名也从 `round1` 开始，不再创建带时间或唯一后缀的目录。
根目录下的 `invalid_mutation/` 日志继续追加保留。
所有文件直接放在本轮目录中：

```text
generated_sql/
├── round1/
│   ├── schema.sql
│   ├── queries.sql
│   ├── indexes.sql
│   └── query_generation_errors.log
└── round2/
    └── ...
```

`schema.sql` 包含建表及测试数据 SQL；`indexes.sql` 在配置生成索引时输出。
`output_dir` 可指定其他输出根目录，所有本轮产物均写入相应的轮次目录。
生成 SQL 中的数据库名与实际轮次目录一致，例如 `round1/` 对应数据库
`round1`，`round12/` 对应 `round12`。
支持建库、切库语句的方言会在各 SQL 文件中统一使用该名称。
生成规则保证每个包含 `LIMIT` 的查询块都有自己的 `ORDER BY`，包括嵌套查询。

`execute=True` 执行建库、Schema、数据、变异分析和结果比较；设为 `False` 时只生成文件。
`run_hours=0` 执行一轮；大于零则重复运行，并在每轮结束后检查时限。
直接调用 `pipeline.run` 时可传入 `overwrite_rounds=True` 使用相同方式；默认值 `False`
及直接调用 `run_once` 仍在指定目录中从已有最大轮次继续编号。

代码调用：

```python
from pipeline import run, run_once

result = run_once(
    dialect="DUCKDB",
    num_queries=10,
    grammar_path="grammars/logic_pushdown.yaml",
)
print(result.round_dir, result.query_paths, result.generated_queries)
```

切换 YAML 文件只需修改配置中的路径，例如：

```python
DQL_CONFIG["grammar_path"] = PROJECT_DIR / "grammars" / "perf_pushdown_rich.yaml"
```

## 统一变异与串行处理

`Mutator` 共用一套算子注册表，不需要指定 set/value 模式。候选按 AST 节点顺序遍历，
每次仅对一个候选应用一个算子；同一节点适用多个算子时，也分别产生独立变异。
每个 mutated 都从 original 复制，前一次变异和后续处理中的 AST 修改不会累积到下一次。

```python
from mutator import Mutator
from pipeline import process_candidates

mutator = Mutator("DUCKDB")

def downstream(candidate):
    print(candidate.mutation.sql)
    print(candidate.to_dict())
    print(candidate.propagation.state)
    # 传递分析已通过；在这里接入数据库执行和结果比较，并等待完成。
    return candidate.mutation.name

for result in process_candidates("SELECT AVG(x) FROM t WHERE x > 3", downstream,
                                mutator=mutator):
    print(result)
```

这是惰性迭代：当前 `downstream` 返回后，调用方继续迭代，才生成下一个候选。
也可直接 `for mutation in mutator.mutate(sql)`，在循环体中完成后续步骤。
处理函数为同步接口；异常直接向调用方抛出并停止，不会自动跳过或提前生成后续候选。
`process_candidates` 默认先执行传递分析，只将通过的候选交给 `downstream`；
拒绝的候选通过可选的 `on_rejected(candidate)` 回调记录，随后继续下一候选。
直接调用 `mutator.mutate` 仍可查看所有原始候选。
设置 `execute=True` 会通过 `execute_round` 完成数据库执行和结果比较。

每个变异记录算子名、`mutation_type`（`set` / `value`）、`direction`、
原始节点的索引、ID 和结构路径，并提供独立的 original/mutated AST 快照。
`to_dict()` 可直接写入 JSON。
方向描述当前节点的局部关系，允许相等：`increase` 为集合/多重集合扩大或数值增加，
`decrease` 为缩小或减少。它不是整条查询的最终方向，需经过后续传递分析。
`SUM DISTINCT` 切换使用 `conditional`，并在 `direction_condition` 记录成立条件。
不提供方差与标准差互换算子。`COUNT(*)` 不生成非法的 `COUNT(DISTINCT *)`。
正则模式暂只变异不含元字符的字母数字串；含转义的模式不做模式放宽。

扩展算子时添加 `MutationOperator`，显式指定类型、局部方向、匹配函数和单节点修改函数，
通过 `Mutator(operators=...)` 传入。匹配函数只读，修改函数仅修改收到的节点，
或返回替换该节点的新节点。

## 基于 node group 的变异传递

`propagation/` 在 AST 上建立只读语义视图，不改写或合并原 AST。
表达式和谓词 group 包含整棵表达式；查询块 group 联合处理 WHERE、分组、聚合、HAVING、
投影、DISTINCT 和分页；JOIN、集合运算、子查询各有 group 和输入位置。
单个节点发生变异后，先在所属 group 中推导，再逐个传递到上层 group。

核心状态为 `(set_direction, value_direction)`，每项只取 `+1`、`-1`、`None`。
没有逐列方向时，`None` 表示已证明不变；无法处理单独返回 `accepted=False`，不把未知标成不变。
不同输出列可通过 `column_directions=((列位置, 方向), ...)` 分别记录增减方向；此时统一 `value_direction` 为 `None`，
`has_value_changes` 仍为真。仅在集合、统一值方向与逐列方向均无变化时切换到等价判定。
仍沿作用域处理 CTE 各引用、排除列及其语义依赖，并检查函数可重复性；排除列参与 LIMIT 等选择时保留原有检查。
随后执行 original、mutated，按多重集相等比较剩余输出列，保留行数和重复次数；轨迹以 `equivalence` 标记。
派生值分析遇到嵌套子查询时，按查询作用域检查列绑定及相关引用，递归追踪实际引用的 CTE 定义；
不依赖变化列或变异定义且结果可重复时，记录 `fixed_nested_expression` 证明，将该表达式视为不变并继续传递。
可重复性证明检查函数、窗口及 LIMIT/OFFSET；截断查询要求所有非常量输出均为排序键，或满足无 FROM 标量 SELECT/单列全局聚合的冗余 LIMIT 证明。
无法证明列归属、窗口结果可重复性或任意选行稳定性时继续拒绝，不根据样本结果相等放行。
单列、无 GROUP BY/HAVING 的本地全局聚合子查询可将固定一行的关系契约转换成标量契约，
用于 SELECT、算术及 `<`、`<=`、`>`、`>=`，保留值方向及配对 NULL 语义；EXISTS、IN、ANY/ALL 继续使用各自规则。
UNION/INTERSECT/EXCEPT（包括 ALL 形式）允许值变化及 set/value 联合变化：原始和变异两版各分支的受影响位置都必须证明为数值输出，
避免转成字符串等破坏顺序；清除子分支单行/分组键对齐，改用保留重复行的 `injective_rows`。
connector Schema 快照同时记录声明类型 `data_type`，供该证明沿列、派生表和 CTE 追踪；类型未知继续拒绝。
除 UNION ALL 外，这属于探索性放行：完整行去重/匹配可能因值变化改变结果存在性，不能保证最终关系单调。
轨迹记录 `exploratory_value_set_operation`，状态为 `assumed`；比较器仍检查行数、重复次数和值方向，
失败需复核，不能直接认定为数据库 bug。EXCEPT 右分支仅反转集合方向，不反转值方向。
常量输出 LIMIT 子查询直接被 IN/NOT IN、EXISTS/NOT EXISTS 消费时，支持集合方向继续传递：
两版投影须为相同字面量或 CAST 常量，LIMIT/OFFSET 须为相同的非负整数字面量。
常量重复行数经过截断仍保持原集合方向，NOT IN/NOT EXISTS 反转方向；NULL 常量按既有 SQL 三值逻辑处理。
该规则保留 HAVING、窗口及可重复性检查，不扩展标量消费、ANY/ALL 或派生表消费，也不改写 SQL 和结果比较器。
两个方向可以同时变化或相反；set 表示对应行/分组的存在性与重复次数，value 表示
存续对应行中的值变化，不能把完整行值变化误当成完整结果的包含关系。
状态还记录 `value_columns`、`key_columns`、`alignment` 和 `excluded_columns`，
供后续比较器建立对应并排除窗口输出列；列下标均从 0 开始。

```python
from mutator import Mutator
from propagation import PropagationAnalyzer, ValueFacts

analyzer = PropagationAnalyzer(facts={
    "x": ValueFacts(lower=0, nonnull=True),  # 调用方保证成立的静态列约束
})
sql = "SELECT k, COUNT(*) n FROM t WHERE x > 1 GROUP BY k HAVING COUNT(*) >= 3"
for mutation in Mutator("DUCKDB").mutate(sql):
    result = analyzer.analyze(mutation)
    print(result.to_dict())  # 可用 json.dump 保存完整 group 轨迹和拒绝原因
```

该查询的 WHERE 放宽可以推导出 `(+1, +1)`：分组可以增加，已有分组的 COUNT 不减。
若 HAVING 改为 `COUNT(*) <= 3`，分组存在性可能同时增加和减少，分析返回
`conflicting_directions` 并舍弃候选。不同输出列方向相反时分别记录到 `column_directions`，
比较器按列检查；同一个表达式或同一列的部分效应方向冲突时仍拒绝，不做代数消去。

已支持普通筛选/投影、AND/OR/NOT、EXCEPT 左右分支、EXISTS/NOT EXISTS、IN/NOT IN、
ANY/ALL、INNER/SEMI/ANTI JOIN、COUNT 聚合、有限的 MIN/MAX/SUM 条件证明、
单调算术和函数，以及单输入派生表的列绑定和外层表达式/筛选组合。
NOT 按 SQL 三值逻辑处理；ANTI、EXCEPT 右输入只在对应语义边界反转一次。
查询块可以同时产生 set 和 value 变化，内部规则共同推导输出，不做互斥类型切换。

跨查询 scope 的列引用统一通过当前 scope 可见的“表名/表别名 + 列名”定位，
支持输出列别名、派生表列名列表（包括只重命名前几列）、外层列重排和多层嵌套。
未限定表名的列仅在来源唯一时解析；无关输出列未命名或重名不会阻止已命名列的传递。
同一列被外层多次引用时，组合各引用的影响，例如 `q.n + q.n` 保持同向；
方向冲突、受影响列重名或缺少可见名称时拒绝。窗口输出排除使用同一套名称定位。
输出列下标仅用于读取子查询契约、记录当前查询契约和最终结果比较。
名称定位仍遵守查询 scope 边界，不将嵌套查询内的同名引用视为外层引用；
多输入派生表、外层聚合等尚无传递规则的语义边界继续拒绝。

前提证明只使用字面量和调用方提供的静态 `ValueFacts`，不会用抽样结果冒充证明，
也不解析 `direction_condition` 的自然语言。SUM DISTINCT 的局部方向需要证明参数符号；
未知函数、LIMIT、非零 OFFSET、外连接 ON、
递归 CTE、未支持的标量子查询和多输入派生表绑定均拒绝。
外连接 ON 内任意深度的变异都会在 JOIN 边界停止，不仅限制 ON 根节点。

非递归 CTE 通过 `propagation/ctes.py` 建立名称作用域和定义到引用的边，
不改写原始 AST 或执行 SQL。支持 CTE 列名列表、别名、链式依赖、嵌套同名遮蔽，
以及窗口输出的跨 CTE 排除。变异到达定义的输出后跳转到引用位置，继续应用既有传递规则；
trace 中的 `bind_cte_reference` 记录引用 AST 路径。
外层筛选依赖变化值、导致行数同时变化时，对齐方式切换为 `injective_rows`，
避免将联合 set/value 契约误标为只允许行数不变的 `unchanged_rows`。
同一定义多次引用时，分别推导各引用的影响，再合并 set/value 方向；方向冲突或任一引用
遇到未支持的边界则拒绝。未使用的 CTE 变异记录为最终结果不变。
递归 CTE 返回 `unsupported_recursive_cte`；JOIN、集合运算、外层聚合等独立限制仍适用。

函数可重复执行的检查由方言 `FunctionMapper.is_repeatable` 提供，公共规则位于
`sql_generation/dialects/functions/repeatability.py`。`NULLIF`、`CAST`、`COALESCE`、
常见字符串/数值/日期提取函数以及位聚合可通过该检查；`DATABASE`、`SCHEMA`、`VERSION`
以 original/mutated 共用同一连接且 session 配置不变为前提。
PostgreSQL 对 `GENERATE_SERIES`（2–4 个参数）、`TO_CHAR`（2 个参数）和
`DAYOFWEEK_ZERO_BASED`（1 个参数，表示 `DATE_PART('dow', …)`）提供独立规则：
参数相同且会话的时区、区域设置不变时，函数结果可重复；嵌套参数仍逐一检查，
包含 `RANDOM`、时钟函数或未知函数的输入继续拒绝。
通过可重复执行检查不代表函数单调：变化的值穿过函数时仍调用独立的传递规则。
随机/时钟函数、未知函数、未建模的顺序相关聚合继续返回 `unproved_determinism`，
trace 中的 `repeatable_function` 前提记录具体函数名。SQLite 动态日期参数（如 `now`）
和不能证明固定的日期输入继续拒绝，DuckDB 的显式双参数 `STRFTIME` 使用本方言规则。

传递结果包含 `accepted`、最终 `state`、每个 group 的输入/输出 `trace` 和 `rejection`。
通过串行入口处理时，该结果存放在 `candidate.propagation`，并包含在 `candidate.to_dict()` 中。
`alignment` 为 `identical_values` 时可按完整行多重集合比较；`group_keys` 按分组键；
`single_row` 为固定单行；`single_group` 允许 HAVING 过滤唯一分组；`unchanged_rows`
需要保持行对应并比较指定列。执行阶段将这些约束交给 `comparison.compare_results`。

分组键不要求完整、直接且唯一地出现在输出中。完整键直接输出时使用 `group_keys`，
重复输出同一键时取其中一列；缺少完整输出键、键经过表达式包装或外层丢弃键时，
使用 `injective_rows`。比较器按未变列相等、变化列满足方向建立一对一匹配，保留重复行。
集合扩大时覆盖全部 original 行，缩小时覆盖全部 mutated 行；集合不变时要求完全匹配。
这种比较不依赖输出顺序，但无法观察隐藏键，可能漏掉不同分组之间互相抵消的错误。
移除此限制不解除标准差、非空前提等独立的传递规则。

## 数据库执行与结果比较

使用 DuckDB 可直接执行完整流程（需安装 `duckdb`）：

```powershell
python -m pip install duckdb
```

在 `main.py` 的 `RUN_CONFIG` 中设置 `dialect="DUCKDB"`、`db_config={}`、
`sql_type="dql"`，在 `DQL_CONFIG` 中设置 `run_hours=0`、`num_queries=10`、`execute=True`，然后运行 `python main.py`。

服务器数据库在 `RUN_CONFIG["db_config"]` 中配置连接，例如：

```json
{
  "host": "127.0.0.1",
  "port": 13306,
  "user": "root",
  "password": "your-password"
}
```

设置 `dialect="MYSQL"` 后，运行 `python main.py` 即使用上述连接配置。

数据库名始终从轮次目录指定为 `roundN`。DuckDB、SQLite 默认分别创建本轮目录下的
`roundN.duckdb`、`roundN.sqlite`；可通过 connector 配置指定 `path` 或 `database_path`。
已有嵌入式数据库或执行产物不会被覆盖。服务器数据库按本轮 `schema.sql` 中的
DROP/CREATE 初始化，PostgreSQL 自动在维护库完成管理语句，再连接本轮数据库。
Schema 包含索引，只执行一次，不会重复执行 `indexes.sql`。

每个候选按以下顺序完整处理，再继续下一个：

```text
单节点变异 → group 传递分析 → 执行 original → 执行 mutated → 联合关系比较 → 保存
```

分析拒绝的候选不执行查询。每对查询使用相同连接、会话设置和本轮数据；
original 每对重新执行。轮次测试期间不要向本轮数据库并发写入数据。
原始或变异查询执行失败记录为 `execution_error`，继续处理后续候选；
Schema/连接/会话初始化失败则终止本轮。解析或传递异常记录为 `analysis_error`，继续下一条查询。

MySQL 查询途中断连（含 `2013`、`2006` 或失效连接的 `InterfaceError(0, '')`）时，
当前候选仍记录为 `execution_error`；connector 关闭旧连接、重新连接本轮数据库，
恢复 Schema 和查询文件中已经生效的 SET/USE 会话设置，再处理下一候选。
失败记录中的 `connection_recovery` 保存恢复状态。恢复不会重新执行建表、插入数据，
也不重试失败候选或仅重试 mutated，以免配对跨会话结果。
连接恢复失败或存在无法安全重建的临时对象、用户变量等状态时，记录 `recovery_error`
并结束本轮，保留汇总；长时间运行可继续下一轮，避免对失效连接重复执行大量查询。

新增产物全部存入本轮目录：

| 文件 | 内容 |
| --- | --- |
| `mutations.sql` | 通过分析的 original/mutated SQL 对及候选编号 |
| `results.jsonl` | 每个候选的算子、传递轨迹、拒绝原因或原始/变异结果及比较结论 |
| `execution_summary.json` | 候选数、拒绝数、通过数、失败数和错误数 |

比较失败专用日志统一追加到项目根目录的
`invalid_mutation/<方言>/Mutator_<方言>_invalid_mutations.log`，跨轮次共用该日志。
每条记录均包含 `Round: roundN`、数字形式的 `Round number` 和完整轮次目录，便于追溯。

比较返回 `failed` 时，沿用原 ValScope 的专用日志方式，记录时间、轮次与查询/候选编号、
算子与类型、局部方向、最终 set/value 方向与列对齐契约、原始/变异 SQL、列名、行数、完整结果、
失败原因和传递轨迹。原查询的 EXPLAIN（含数据库提供的索引信息）和变异查询的 EXPLAIN
均通过 connector 在同一连接、会话和本轮数据库中获取，不使用 EXPLAIN ANALYZE。
日志在每次失败时立即追加保存，无需等整轮结束；`results.jsonl` 同时保存日志绝对路径、round 编号和执行计划。
EXPLAIN 失败记录为 `plan_capture_error`，不改变比较结论；专用日志写入失败时，
`results.jsonl` 仍保留完整失败案例，并记录 `failure_report_error`。后续候选继续处理。
`passed`、`incomparable`、传递拒绝和普通 SQL 执行错误不写入该比较失败日志。

比较返回 `passed`、`failed` 或 `incomparable`。`failed` 表示实际结果违反传递契约，
需结合 SQL、传递模型和数据库进一步定位；`incomparable` 表示值类型或对应关系无法比较。
完整行关系按多重集合计算，保留重复次数；联合变化按分组键、唯一分组或一对一行匹配；
值变化按未变列建立签名并做一对一最大匹配，避免贪心匹配导致误判。
列按位置对应，允许 AVG 改为 MAX 后列标签变化；不做字符串大小写折叠或数字字符串转换。
NULL 只和 NULL 对应；NaN、受影响列中的非有限数值等返回不可比较。
变化列支持数值、DATE、DATETIME、TIME、时间间隔以及二进制值的方向比较；
类型不兼容（例如 DATE 与 DATETIME 混用或有/无时区混用）返回不可比较。
MySQL 的字符串 MIN/MAX 按输出列的实际 `COLLATION()` 比较：connector 在同一会话中
解析两版输出排序规则，并用参数化 `STRCMP` 判断顺序，支持大小写、重音和尾随空格规则。
PostgreSQL 的字符串 MIN/MAX 通过 `pg_collation_for()` 和 `pg_typeof()` 读取输出列排序规则与类型，
在同一连接中使用参数化比较运算符判断顺序，支持 text、varchar、char(n) 及其尾随空格语义。
元数据探测使用位置别名，支持重复输出标签；通过 LIMIT 0 避免执行源查询的数据行。
不使用 Python 字符串顺序替代数据库排序；排序规则不同、类型不支持或探测失败时继续返回
`incomparable`。MySQL 仍拒绝重复输出标签；未提供排序接口的其他方言仍返回 `incomparable`。
未变化列仍按原来的精确相等规则匹配。
默认精确比较，当前 `main.py` 设置 `numeric_tolerance=1e-4`，按绝对差值判断浮点容差。
容差用于集合比较、未变异列和分组键的浮点相等比较，以及受影响数值列的方向比较；
集合和行匹配仍保留重复行计数。整数与 Decimal 之间的相等比较保持精确，
日期、时间、字符串、二进制值和嵌套容器不应用浮点容差。设置为 `0` 可恢复精确比较。
JSON 结果中的 Decimal、时间和二进制值带类型记录，不截断结果行。

执行已有、尚未执行过的轮次：

```python
from pipeline import execute_round

summary = execute_round("generated_sql/round1", dialect="DUCKDB")
print(summary)
```

MySQL 断连后，当前候选记为执行错误并保存 SQL、容器状态及服务器日志；恢复连接后继续下一个候选，
不自动重试触发断连的 SQL。如果断连发生在原始 SQL，跳过该查询的全部剩余候选，恢复后直接处理下一条查询；
如果发生在变异 SQL，仅跳过当前候选。跳过的查询记录为 `query_skipped`，计入 `skipped_queries`，
不当作比较通过；续跑也保留这个决定。`main.py` 的 `db_config` 已配置 WSL `Ubuntu-22.04` 中的 `mysqltest`
容器和 60 秒恢复等待。容器退出时启动，正在自动重启时等待；数据库连接及 `SELECT 1` 成功后才继续。
新轮次的缓冲区设置使用 `SET SESSION`，旧脚本中两项缓冲区的常量 `SET GLOBAL` 可转换为会话设置恢复。
恢复过程不重放建库、建表或插入数据；临时对象、动态变量及其他不支持的会话状态仍明确报错。

`execution_summary.json` 和控制台分别显示 `total_queries`、已开始的 `queries`（控制台为
`started_queries`）、`completed_queries`、`candidates`、`round_status` 和 `abort_reason`。
恢复失败时本轮标记为 `aborted`，不计入正常完成轮数。新运行还会保存 `execution_checkpoint.json`；
进度 JSON 使用独立临时文件原子替换；Windows 短暂占用（错误 5/32/33）会进行有限次数重试，
不截断上一份有效 JSON。持续无法写入时单独记录 `artifact_error` / `artifact_write_failed`，
不计入 SQL 分析或数据库初始化错误，并明确停止运行。
在原数据库仍存在、输入 SQL、比较容差和结果文件未改变时，可显式续跑：

```python
from main import RUN_CONFIG
from pipeline import execute_round

summary = execute_round(
    "generated_sql/round7", dialect="MYSQL",
    db_config=RUN_CONFIG["db_config"], numeric_tolerance=1e-4, resume=True,
)
```

续跑追加已有结果，从中断查询的下一个未记录候选继续，不重复初始化数据或执行已记录候选。
仅支持具有新检查点文件的轮次；修改代码中的变异算子或传递规则后，应重新生成轮次。
不要通过当前配置的 `main.py` 续跑已有 DQL 轮次，因为 `DQL_CONFIG["overwrite_rounds"]=True` 会清理旧轮次。

布尔谓词变异传递到 SELECT 投影时，排除该输出位置的值，要求其余输出列及行的重复次数保持一致。
WHERE/输入集合变化进入聚合查询时，同样排除布尔输出列，其余列继续检查各自的集合和值方向。
聚合输出中的标量子查询若仅依赖固定表或外层分组键，可按对应组内值不变处理；
未限定列名、依赖变化的 CTE、归属外层的子查询聚合等无法证明固定时保留拒绝。
子查询 ORDER BY 中的独立输出名称可绑定到当前 SELECT 唯一对应的投影表达式，
并继续检查该表达式的依赖；重名、未知名称及其他位置的未限定引用仍保守处理。

执行每轮 Schema 后，connector 从数据库目录读取列的实际非空约束，并保存为
`roundN/schema_facts.json`，自动提供给传递证明。查询脚本执行 DDL/会话语句后刷新快照。
列事实按真实表名、查询别名及派生表/CTE 输出血缘绑定；外连接的补 NULL 一侧不能沿用
基础表的 NOT NULL。分组 MIN/MAX/AVG 可继承非空输入事实，全局聚合仍考虑空输入。
分组 SUM（包括 DISTINCT）也可继承非空参数事实；乘法只有两参数均已证明非空时才非空。
同一查询表达式中同一列与自身相乘可证明非 NULL 值非负，支持括号包装及派生表/CTE 血缘。
该符号事实不单独证明非空，不将两次同名函数调用视为同一个值，也不跳过 SQL 溢出或非有限结果检查。
该接入不使用当前数据样本推测约束，也不自动推导 CHECK 范围或 WHERE 条件。
独立调用可使用 `PropagationAnalyzer(schema=SchemaFacts(columns))`，其中 `columns`
来自 connector 的公开 `schema_columns(conn)` 接口；原有 `facts=` 显式事实接口保留。

相关子查询中的限定外层列引用按最近的词法查询作用域查找；同名内层别名遮蔽外层，
普通派生表和 CTE 定义保留独立作用域。列绑定记录所属 scope，避免不同层的同名列误匹配。
派生值继续进入外层 GROUP BY/SUM/MIN/MAX/AVG 时，若输入行集合、过滤后的行及分组键均不变，
可组合聚合值方向并检查 HAVING。COUNT 在参数非空时保持值不变；参数非空证明可来自 Schema 或 COUNT 血缘。
分组键变化、输入集合同时变化、DISTINCT 聚合及未证明的函数仍保留相应拒绝。
外连接保留侧支持纯集合传递：LEFT JOIN 左输入或 RIGHT JOIN 右输入仅增删行、
对应行值不变时，结果沿相同集合方向变化；后续连接链逐层检查，非保留侧、FULL JOIN
及外连接 ON 变异仍拒绝。共享 CTE 的其他引用继续独立证明，不能假设另一侧固定。
CROSS JOIN 和 INNER JOIN 可传递派生表/CTE 的值变化：其他输入及当前、后续 ON
必须不依赖变化列，依赖检查包含相关子查询和 CTE 定义；后续固定 LEFT JOIN 可保留匹配行袋。
多表输入通过源表别名和输出名称绑定变化列，投影后才映射为结果列位置；连接倍增后使用
保留重复次数的行匹配，不沿用子查询的单行或唯一分组键对齐。集合和值联合变化继续共同传递。
LATERAL 支持右侧局部值变异、仅引用左侧未变化列的输入，以及 INNER/CROSS/逗号连接中关联参数的单调传递。
关联参数可进入投影和 WHERE，并沿多级 LATERAL 组合值方向与行集合方向；关联过滤作用于固定本地输入时，
可复用 COUNT 等已有聚合传递规则。输出值方向可逐列记录，行集合方向冲突时拒绝。
LEFT JOIN LATERAL 支持固定单行的参数与局部值传递：无 FROM 且无 WHERE/GROUP BY/HAVING 的标量 SELECT，
或单列直接本地全局聚合（无 GROUP BY/HAVING），允许正整数 LIMIT 和缺省/零 OFFSET。
ON 必须不依赖变化列，确保匹配与补 NULL 状态不变；无法证明固定单行的变化参数路径仍拒绝。
USING/NATURAL、共享变异 CTE 作为其他输入、依赖变化列的 ON 或后续 RIGHT/FULL
等未证明路径保留拒绝；窗口、LIMIT、分组与外层表达式仍继续检查。
EXISTS/NOT EXISTS 仅消费子查询行存在性，忽略其输出值方向；NOT EXISTS 反转集合方向。
子查询内部 HAVING/过滤仍先完成传递检查，IN/NOT IN 不使用该输出值消除规则。
SQRT 在参数被证明非负时保持值方向，前提可来自 COUNT 派生表/CTE 血缘或显式可信事实；
参数定义域未知时记录 `unproved_nonnegative`，不依据当前数据样本放行。
单列直接本地全局聚合在无 GROUP BY/HAVING、LIMIT 为正整数且 OFFSET 缺省或为零时，允许将截断证明为冗余。
无 FROM 的标量 SELECT 至多输出一行，也支持上述冗余 LIMIT（带 WHERE 时仍至多一行），
继续后续传递；不修改输出 SQL。聚合参数中的列必须绑定到当前查询作用域，
不将窗口聚合、子查询中的聚合或仅引用外层列的聚合误判为本层的一行结果。
解除冗余 LIMIT 后仍检查函数可重复性、聚合方向、NULL 前提与外层谓词等规则。
排除位置通过表别名与列名传递到派生表和 CTE 的外层输出；输出全部被排除时仍检查行数。
若被排除的布尔值参与过滤、连接、分组、去重或集合匹配，则保留相应的依赖拒绝。

窗口检查按本次变异的依赖关系进行。纯值变异不改变窗口输入行，且 WHERE/HAVING、分组键、
窗口参数、PARTITION BY/ORDER BY 和帧边界均不依赖变化值时，可进一步证明窗口固定。
RANK/DENSE_RANK/PERCENT_RANK/CUME_DIST 支持固定并列组；受支持的窗口聚合支持默认/RANGE 帧或完整分区帧。
ROW_NUMBER、LAG/LEAD 等以及局部 ROWS 聚合帧还要求分组键被分区/排序键完整覆盖，证明窗口内行次序唯一。
不根据当前数据恰好无重复来证明唯一性；共享 CTE 多次引用暂不复用这类固定窗口证明。
固定窗口记录 `fixed_window`，其值可继续比较，也允许外层过滤、连接或分组消费。
窗口函数作为输出列不阻止传递分析。其余含窗口函数的整个输出表达式，以及派生表中引用
这些窗口输出的外层表达式，会标记在 `excluded_columns`，结果比较时排除其数值、未变列签名
和完整行匹配。原始结果仍完整保存，不删除列；行数与重复次数继续参与比较。
若输出全部是窗口列，仍检查剩余的行数关系。

窗口输出允许参与 DISTINCT，以及 UNION/INTERSECT/EXCEPT（包括 ALL 形式）等整行去重与匹配操作，
不会仅因窗口列参与这些操作而拒绝传播；窗口列仍记入 `excluded_columns`，行数与剩余列的重复次数继续比较。
该放行也适用于派生表和 CTE 的窗口输出，不会重写 SQL 或修改比较器。
窗口值不确定时，这些整行操作可能改变去重或匹配结果，因此比较失败仍需复现核查，不能直接视为数据库 bug。
未证明固定的窗口值若显式用于 WHERE/HAVING、JOIN 或 GROUP BY，仍记录 `unsupported_window_dependency`；
被排除的布尔投影参与 DISTINCT 或集合匹配时，仍保留原有投影依赖拒绝。
无法展开的星号输出记录 `unresolved_window_star`，已有 LIMIT 拒绝规则继续适用。
LATERAL 中只作输出的窗口列可排除，不再仅因存在窗口输出拒绝关联参数传递；其过滤、分组、
整行去重允许放行，截断和显式外层消费者仍检查。嵌套固定输入证明可以略过这些投影，但不会略过窗口选行条件。

默认复杂 YAML 可能产生大量被保守规则拒绝的候选，尤其是 LIMIT 和未支持的函数。
拒绝数会明确记录；它不代表查询已经执行或比较通过。当前已通过 DuckDB 和 SQLite
真实 connector 验证；服务器数据库使用现有 connector，仍需在对应运行环境验证。

## 测试

运行测试：

```powershell
python -m pip install pytest duckdb
python -m pytest -q
```
