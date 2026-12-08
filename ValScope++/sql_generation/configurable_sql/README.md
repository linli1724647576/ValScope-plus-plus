# Configurable SQL Generator

This package generates SQL from YAML grammar files. It supports configurable SELECT, JOIN, subquery, aggregation, window function, set operation, and Boolean expression structures.

## Quick start

Use the default grammar:

```text
grammars/logic_pushdown.yaml
```

Generate SQL through the public API:

```python
from sql_generation.configurable_sql import Generate

Generate(
    subquery_depth=2,
    num_queries=100,
    output_dir="generated_sql",
    database_name="test",
    generator_mode="configurable",
    grammar_path="grammars/logic_pushdown.yaml",
)
```

The generator supports configurable expression probabilities, source kinds, JOIN types, WHERE and HAVING predicates, subquery depth, CTEs, aggregation, window functions, arithmetic expressions, and set operations. Grammar profiles can be selected by weight or fixed explicitly in YAML.

`ScopeResolver` registers visible columns from SELECT outputs, CTEs, derived tables, and JOIN sources. `ColumnDependencyResolver` selects columns that satisfy the requested type and scope.

For corresponding set-operation projections, all dialects group numeric types,
BIT and BLOB types together. This includes BYTEA, BINARY, VARBINARY, VARBIT and
BIT VARYING aliases. Later branches can choose any visible column in this group;
literal fallbacks use numeric values. Expressions retain their actual types and
categories for function arguments and semantic analysis. Other projection
categories keep their existing matching rules. Group membership permits
generation; the target database may still reject a mixed-type set operation
(for example, PostgreSQL does not implicitly unify INTEGER and BYTEA).

MySQL, Percona and AliSQL enable INTERSECT and EXCEPT generation for engines
compatible with MySQL 8.0.31 or later. TiDB 8.5 and MariaDB 10.3+ also enable
these operators. These are static dialect capabilities, not runtime server
version detection; older engines require a compatible capability configuration.
The default grammar includes both operators alongside UNION and UNION ALL.

JOIN USING and NATURAL JOIN are enabled for MySQL, Percona, AliSQL, TiDB,
PostgreSQL and SQLite. CrateDB and Virtuoso enable JOIN USING. PostgreSQL and
CrateDB also support VALUES sources and OFFSET/FETCH; CrateDB supports GROUP BY
ALL. Parser flags and generation capabilities are enabled together. Grammar
weights still control how often eligible syntax appears.

DuckDB permits SHA1 and SQLite permits JSON_SET/INSERT/REPLACE/REMOVE in the
random function catalog. PostgreSQL preserves REGEXP_INSTR calls (15+); it is
not yet in the shared random function catalog. MonetDB permits basic foreign
keys. TiDB, CrateDB and PolarDB-X filter subqueries out of generated JOIN ON
conditions.

The generator automatically adds GROUP BY dependencies for aggregate projections and avoids unsupported forms such as LIMIT inside MySQL IN, ANY, ALL, or SOME subqueries by default.

Every generated LIMIT requires a nonempty ORDER BY in the same query block,
even when that block's ORDER BY probability is zero. This applies to top-level
SELECTs, CTEs, derived tables, set-operation branches, and predicate/scalar
subqueries. If ordering cannot be generated, optional LIMIT is omitted;
scalar subqueries requiring LIMIT 1 fall back to another expression instead.
ORDER BY can still appear without LIMIT.

Window frames support `ROWS` and `RANGE`, including single bounds and
`BETWEEN ... AND ...` with `UNBOUNDED PRECEDING`, `CURRENT ROW`,
`UNBOUNDED FOLLOWING`, and expression offsets followed by `PRECEDING` or
`FOLLOWING`. Parsed frames and offsets are structural AST nodes, so copying
and mutation preserve the frame. `GROUPS`, `EXCLUDE`, named windows, and
interval-specific frame offsets are not implemented. The default grammar
enables a selection of ROWS/RANGE frames.

CTEs may contain ordered or limited SELECT branches of a set operation.
The renderer encloses the complete CTE query and each branch that needs
parentheses, keeping branch ORDER BY/LIMIT scoped to that branch. The default
grammar enables CTE ordering with probability 0.16. It disables optional LIMIT
for SELECTs (including derived tables and set-operation branches), CTEs and
predicate subqueries. Scalar subqueries retain their required LIMIT 1.

## Random schema indexes

Enable random nonunique indexes for each newly generated schema:

```yaml
schema:
  indexes:
    enabled: true
    primary_key_indexes: true
    auto_indexes: false
    random:
      enabled: true
      count: [1, 3]
      columns: [1, 3]
```

`count` is the number of additional indexes per table; `columns` is the number
of columns per index. Both accept an integer or an inclusive `[min, max]` range.
Column order is sampled, so `(c4, c6)` and `(c6, c4)` are different candidates.
Sampling excludes primary-key columns, JSON, spatial, binary and BLOB columns;
text columns use the existing prefix-index rendering. Explicit table indexes
are retained and excluded from the random sample. The count is capped by the
available distinct combinations. Random indexes use the round's random seed,
and `schema.sql` and `indexes.sql` contain the same sampled index definitions.
The default `logic_pushdown.yaml` enables this configuration instead of fixed
secondary indexes. Existing databases are not modified by changing the YAML.

## LATERAL and FROM table functions

MySQL (8.0.14+), Percona, AliSQL, TiDB 8.5, PostgreSQL and DuckDB enable
`supports_lateral_derived`.
PostgreSQL and DuckDB also enable the `GENERATE_SERIES` table-function capability;
The MySQL-compatible dialects keep that table function disabled. Other dialects leave both disabled;
the generic generator filters unsupported source kinds before choosing a source.
The new source kinds have zero weight by default. Enable them in a grammar with:

```yaml
select:
  from:
    source_kinds:
      table: 1.0
      join: 1.0
      lateral_subquery: 0.5
      table_function: 0.5
    join_source_kinds:
      table: 1.0
      lateral_subquery: 1.0
      table_function: 1.0
    join_types: [INNER, LEFT, CROSS]
    max_joins: 2
    table_function:
      functions: [GENERATE_SERIES]
```

`lateral_subquery` as a root source starts with a base table and adds LATERAL
right-hand sources. Its nested SELECT (or configured set operation) can reference
only already registered relations on its left. RIGHT/FULL joins are excluded for
these sources. Subquery depth limits still apply.
TiDB permits INNER/CROSS LATERAL joins; generation excludes LEFT LATERAL, and
the mutator does not turn an INNER LATERAL join into the unsupported LEFT form.

MySQL parses and renders explicit LATERAL derived tables in comma lists and
joins, including nested SELECT, CTE references, UNION, ordering and LIMIT.
Generated correlated right-hand sources use INNER/LEFT/CROSS joins and only
reference already registered sources to their left. Aggregate expressions are
generated in their own query scope, rather than taking aggregates from the
query owning the LATERAL FROM clause. Explicit LATERAL before a base table or
table function is rejected; JSON_TABLE generation is not implemented.
LATERAL propagation supports local right-side value mutations and left-side
changes whose lateral references use unchanged columns. INNER/CROSS/comma joins
also compose monotone outer parameters through SELECT expressions and WHERE,
including chains of lateral sources and supported aggregates over local rows
filtered by those parameters. Different output columns can carry independent
directions; conflicting partial effects on the same expression remain rejected.
LEFT JOIN LATERAL also propagates changing outer parameters when its right side
always returns exactly one row: a scalar SELECT without FROM/WHERE/GROUP BY/HAVING,
or a single direct local global aggregate without GROUP BY/HAVING. A positive
integer LIMIT and absent/zero OFFSET are allowed for these singleton sources.
ON must be independent of changing values to preserve matches and NULL extension.
For scalar SELECTs without FROM (including those with WHERE), positive LIMITs
with absent/zero OFFSET are also proved redundant because at most one row exists.
Changing matches, unproved column ownership, and unsupported nested dependencies
remain rejected. DISTINCT, windows and CTE dependency proofs continue to apply.

FROM table functions currently generate `generate_series(1, n) AS tfN(value)`
with a typed BIGINT output and a bound of 1–3. Right-hand functions may derive
that bound from a left-side integer column; both supported databases permit this
implicit lateral reference. Arbitrary table functions, WITH ORDINALITY, and
ROWS FROM generation are not implemented yet. Arguments remain structural AST
nodes during parse/render, rather than opaque SQL text.
