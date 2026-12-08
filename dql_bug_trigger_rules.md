# ValScope++: Mutation Rule Statistics and Bug Triggering Analysis
This document provides a detailed analysis of the mutation rules associated with 103 confirmed or fixed DQL bugs reported by ValScope and ValScope++ across seven DBMSs.

Specifically, it includes:
(1) the full list of 26 mutation rules categorized by semantic type;
(2) the mapping between each confirmed bug and its corresponding triggering rule;
(3) aggregated statistics on how frequently each rule contributes to bug discovery.

This analysis complements the evaluation in the paper by offering a fine-grained view of the effectiveness and coverage of different mutation rules.

## Mutation Rule Index (rule1 ~ rule26)

Total number of operators: 26
Transforming C1 into C2 achieves the over-approximation; the inverse achieves the under-approximation.

| Rule ID | Category | C1 | C2 |
| ------ | -------- | -- | -- |
| rule1 | Set-Semantic / Relation | SELECT DISTINCT a FROM r | SELECT a FROM r |
| rule2 | Set-Semantic / Relation | r1 UNION r2 | r1 UNION ALL r2 |
| rule3 | Set-Semantic / Relation | A EXCEPT B | A |
| rule4 | Set-Semantic / Relation | A INTERSECT B | A UNION B |
| rule5 | Set-Semantic / Predicate | WHERE cond | WHERE TRUE |
| rule6 | Set-Semantic / Predicate | WHERE FALSE | WHERE cond |
| rule7 | Set-Semantic / Predicate | col LIKE '_abc%' | col LIKE '%abc%' |
| rule8 | Set-Semantic / Predicate | a < b | a <= b |
| rule9 | Set-Semantic / Predicate | a = b | a >= b |
| rule10 | Set-Semantic / Predicate | a > b | a >= b |
| rule11 | Set-Semantic / Predicate | a AND b AND c | a AND b |
| rule12 | Set-Semantic / Predicate | ON cond | ON TRUE |
| rule13 | Set-Semantic / Predicate | ON 1=0 | ON cond |
| rule14 | Set-Semantic / Predicate | REGEXP '^abc+$' | REGEXP 'abc*' |
| rule15 | Set-Semantic / Predicate | HAVING cond | HAVING 1=1 |
| rule16 | Set-Semantic / Predicate | HAVING 1=0 | HAVING cond |
| rule17 | Set-Semantic / Predicate | INNER JOIN | LEFT JOIN |
| rule18 | Value-Semantic / Aggregation | COUNT(DISTINCT c) | COUNT(c) |
| rule19 | Value-Semantic / Aggregation | AVG(c) | MAX(c) |
| rule20 | Value-Semantic / Aggregation | MIN(c) | MAX(c) |
| rule21 | Value-Semantic / Aggregation | VAR_SAMP(c) | STDDEV_SAMP(c) (c<1) |
| rule22 | Value-Semantic / Aggregation | STDDEV_SAMP(c) | VAR_SAMP(c) (c>1) |
| rule23 | Value-Semantic / Aggregation | SUM(c) | SUM(c*k) (k has the same sign as c) |
| rule24 | Value-Semantic / Expression | expr | expr + k (k>0) |
| rule25 | Value-Semantic / Expression | expr | expr * k (k has same sign as expr) |
| rule26 | Value-Semantic / Expression | FUNC(c) (FUNC is monotonic) | FUNC(c*k) (k > 0) |



## Bug Triggering Rules

### MySQL

| ID   | Issue ID | Status    | Rule (from mutation.md) |
| ---- | -------- | --------- | --------------------------- |
| 1 | [118846](https://bugs.mysql.com/bug.php?id=118846) | confirmed | rule5 |
| 2 | [119022](https://bugs.mysql.com/bug.php?id=119022) | confirmed | rule2 |
| 3 | [119348](https://bugs.mysql.com/bug.php?id=119348) | confirmed | rule15 |
| 4 | [119321](https://bugs.mysql.com/bug.php?id=119321) | confirmed | rule23 |
| 5 | [119322](https://bugs.mysql.com/bug.php?id=119322) | confirmed | rule23 |
| 6 | [119323](https://bugs.mysql.com/bug.php?id=119323) | confirmed | rule18 |
| 7 | [119329](https://bugs.mysql.com/bug.php?id=119329) | confirmed | rule18 |
| 8 | [119342](https://bugs.mysql.com/bug.php?id=119342) | confirmed | rule2 |
| 9 | [119344](https://bugs.mysql.com/bug.php?id=119344) | confirmed | rule2 |
| 10 | [119350](https://bugs.mysql.com/bug.php?id=119350) | confirmed | rule15 |
| 11 | [119446](https://bugs.mysql.com/bug.php?id=119446) | confirmed | rule18 |
| 12 | [119352](https://bugs.mysql.com/bug.php?id=119352) | confirmed | rule5 |
| 13 | [119353](https://bugs.mysql.com/bug.php?id=119353) | confirmed | rule1 |
| 14 | [119398](https://bugs.mysql.com/bug.php?id=119398) | confirmed | rule3 |
| 15 | [119399](https://bugs.mysql.com/bug.php?id=119399) | confirmed | rule1 |
| 16 | [119400](https://bugs.mysql.com/bug.php?id=119400) | confirmed | rule17 |
| 17 | [119402](https://bugs.mysql.com/bug.php?id=119402) | confirmed | rule3 |
| 18 | [119403](https://bugs.mysql.com/bug.php?id=119403) | confirmed | rule4 |
| 19 | [119693](https://bugs.mysql.com/bug.php?id=119693) | confirmed | rule17 |
| 20 | [119694](https://bugs.mysql.com/bug.php?id=119694) | confirmed | rule17 |
| 21 | [119695](https://bugs.mysql.com/bug.php?id=119695) | confirmed | rule12 |
| 22 | [119696](https://bugs.mysql.com/bug.php?id=119696) | confirmed | rule1 |
| 23 | [119698](https://bugs.mysql.com/bug.php?id=119698) | confirmed | rule12 |
| 24 | [121644](https://bugs.mysql.com/bug.php?id=121644) | confirmed | rule15 |
| 25 | [121645](https://bugs.mysql.com/bug.php?id=121645) | confirmed | rule15 |
| 26 | [121735](https://bugs.mysql.com/bug.php?id=121735) | confirmed | rule5 |

### MariaDB

| ID   | Issue ID | Status    | Rule (from mutation.md) |
| ---- | -------- | --------- | --------------------------- |
| 1 | [MDEV-33026](https://jira.mariadb.org/browse/MDEV-33026) | confirmed | rule1 |
| 2 | [MDEV-33027](https://jira.mariadb.org/browse/MDEV-33027) | confirmed | rule1 |
| 3 | [MDEV-37888](https://jira.mariadb.org/browse/MDEV-37888) | fixed | rule19 |
| 4 | [MDEV-37891](https://jira.mariadb.org/browse/MDEV-37891) | confirmed | rule18 |
| 5 | [MDEV-38032](https://jira.mariadb.org/browse/MDEV-38032) | confirmed | rule18 |
| 6 | [MDEV-38052](https://jira.mariadb.org/browse/MDEV-38052) | confirmed | rule18 |
| 7 | [MDEV-38063](https://jira.mariadb.org/browse/MDEV-38063) | confirmed | rule1 |
| 8 | [MDEV-38064](https://jira.mariadb.org/browse/MDEV-38064) | confirmed | rule1 |
| 9 | [MDEV-38102](https://jira.mariadb.org/browse/MDEV-38102) | confirmed | rule12 |
| 10 | [MDEV-38247](https://jira.mariadb.org/browse/MDEV-38247) | confirmed | rule18 |
| 11 | [MDEV-42157](https://jira.mariadb.org/browse/MDEV-42157) | confirmed | rule3 |
| 12 | [MDEV-42158](https://jira.mariadb.org/browse/MDEV-42158) | confirmed | rule4 |
| 13 | [MDEV-42160](https://jira.mariadb.org/browse/MDEV-42160) | confirmed | rule15 |
| 14 | [MDEV-42066](https://jira.mariadb.org/browse/MDEV-42066) | confirmed | rule4 |
| 15 | [MDEV-42147](https://jira.mariadb.org/browse/MDEV-42147) | confirmed | rule5 |
| 16 | [MDEV-42150](https://jira.mariadb.org/browse/MDEV-42150) | confirmed | rule1 |
| 17 | [MDEV-42153](https://jira.mariadb.org/browse/MDEV-42153) | confirmed | rule1 |

### OceanBase

| ID   | Issue ID | Status    | Rule (from mutation.md) |
| ---- | -------- | --------- | --------------------------- |
| 1 | [1752](https://github.com/oceanbase/oceanbase/issues/1752) | confirmed | rule5 |
| 2 | [1753](https://github.com/oceanbase/oceanbase/issues/1753) | confirmed | rule1 |
| 3 | [1755](https://github.com/oceanbase/oceanbase/issues/1755) | confirmed | rule1 |
| 4 | [2326](https://github.com/oceanbase/oceanbase/issues/2326) | confirmed | rule21 |
| 5 | [2339](https://github.com/oceanbase/oceanbase/issues/2339) | confirmed | rule3 |
| 6 | [2341](https://github.com/oceanbase/oceanbase/issues/2341) | confirmed | rule3 |
| 7 | [2340](https://github.com/oceanbase/oceanbase/issues/2340) | confirmed | rule3 |

### PERCONA

| ID   | Issue ID | Status    | Rule (from mutation.md) |
| ---- | -------- | --------- | --------------------------- |
| 1 | [PS-10277](https://perconadev.atlassian.net/browse/PS-10277) | confirmed | rule18 |
| 2 | [PS-10297](https://perconadev.atlassian.net/browse/PS-10297) | confirmed | rule1 |
| 3 | [PS-10298](https://perconadev.atlassian.net/browse/PS-10298) | confirmed | rule1 |
| 4 | [PS-10299](https://perconadev.atlassian.net/browse/PS-10299) | confirmed | rule12 |
| 5 | [PS-10301](https://perconadev.atlassian.net/browse/PS-10301) | confirmed | rule1 |
| 6 | [PS-10302](https://perconadev.atlassian.net/browse/PS-10302) | confirmed | rule1 |
| 7 | [PS-10303](https://perconadev.atlassian.net/browse/PS-10303) | confirmed | rule12 |
| 8 | [PS-10304](https://perconadev.atlassian.net/browse/PS-10304) | confirmed | rule17 |
| 9 | [PS-10305](https://perconadev.atlassian.net/browse/PS-10305) | confirmed | rule17 |
| 10 | [PS-10252](https://perconadev.atlassian.net/browse/PS-10252) | confirmed | rule20 |
| 11 | [PS-12009](https://perconadev.atlassian.net/browse/PS-12009) | confirmed | rule15 |
| 12 | [PS-12010](https://perconadev.atlassian.net/browse/PS-12010) | confirmed | rule1 |
| 13 | [PS-12011](https://perconadev.atlassian.net/browse/PS-12011) | confirmed | rule15 |
| 14 | [PS-12012](https://perconadev.atlassian.net/browse/PS-12012) | confirmed | rule5 |
| 15 | [PS-12013](https://perconadev.atlassian.net/browse/PS-12013) | confirmed | rule15 |
| 16 | [PS-12014](https://perconadev.atlassian.net/browse/PS-12014) | confirmed | rule15 |
| 17 | [PS-12015](https://perconadev.atlassian.net/browse/PS-12015) | confirmed | rule3 |
| 18 | [PS-12016](https://perconadev.atlassian.net/browse/PS-12016) | confirmed | rule5 |

### PolarDB

| ID   | Issue ID | Status    | Rule (from mutation.md) |
| ---- | -------- | --------- | --------------------------- |
| 1 | [243](https://github.com/polardb/polardbx-sql/issues/243) | confirmed | rule19 |
| 2 | [246](https://github.com/polardb/polardbx-sql/issues/246) | confirmed | rule5 |
| 3 | [247](https://github.com/polardb/polardbx-sql/issues/247) | confirmed | rule1 |
| 4 | [248](https://github.com/polardb/polardbx-sql/issues/248) | confirmed | rule1 |
| 5 | [249](https://github.com/polardb/polardbx-sql/issues/249) | confirmed | rule3 |
| 6 | [250](https://github.com/polardb/polardbx-sql/issues/250) | confirmed | rule3 |
| 7 | [251](https://github.com/polardb/polardbx-sql/issues/251) | confirmed | rule5 |
| 8 | [252](https://github.com/polardb/polardbx-sql/issues/252) | confirmed | rule3 |
| 9 | [253](https://github.com/polardb/polardbx-sql/issues/253) | confirmed | rule3 |
| 10 | [254](https://github.com/polardb/polardbx-sql/issues/254) | confirmed | rule24 |
| 11 | [255](https://github.com/polardb/polardbx-sql/issues/255) | confirmed | rule24 |
| 12 | [256](https://github.com/polardb/polardbx-sql/issues/256) | confirmed | rule4 |
| 13 | [298](https://github.com/polardb/polardbx-sql/issues/298) | confirmed | rule2 |
| 14 | [299](https://github.com/polardb/polardbx-sql/issues/299) | confirmed | rule2 |
| 15 | [300](https://github.com/polardb/polardbx-sql/issues/300) | confirmed | rule6 |
| 16 | [301](https://github.com/polardb/polardbx-sql/issues/301) | confirmed | rule1 |
| 17 | [302](https://github.com/polardb/polardbx-sql/issues/302) | confirmed | rule15 |
| 18 | [303](https://github.com/polardb/polardbx-sql/issues/303) | confirmed | rule2 |

### TIDB

| ID   | Issue ID | Status    | Rule (from mutation.md) |
| ---- | -------- | --------- | --------------------------- |
| 1 | [63643](https://github.com/pingcap/tidb/issues/63643) | confirmed | rule19 |
| 2 | [64445](https://github.com/pingcap/tidb/issues/64445) | confirmed | rule2 |
| 3 | [64451](https://github.com/pingcap/tidb/issues/64451) | confirmed | rule5 |
| 4 | [64453](https://github.com/pingcap/tidb/issues/64452) | confirmed | rule1 |
| 5 | [64454](https://github.com/pingcap/tidb/issues/64654) | confirmed | rule20 |
| 6 | [72925](https://github.com/pingcap/tidb/issues/72925) | fixed | rule2 |
| 7 | [72928](https://github.com/pingcap/tidb/issues/72928) | confirmed | rule2 |
| 8 | [72929](https://github.com/pingcap/tidb/issues/72929) | confirmed | rule24 |
| 9 | [72930](https://github.com/pingcap/tidb/issues/72930) | confirmed | rule2 |
| 10 | [72931](https://github.com/pingcap/tidb/issues/72931) | confirmed | rule2 |
| 11 | [72932](https://github.com/pingcap/tidb/issues/72932) | confirmed | rule4 |
| 12 | [72936](https://github.com/pingcap/tidb/issues/72936) | fixed | rule17 |
| 13 | [72937](https://github.com/pingcap/tidb/issues/72937) | fixed | rule17 |
| 14 | [72939](https://github.com/pingcap/tidb/issues/72939) | fixed | rule15 |

### DuckDB

| ID   | Issue ID | Status    | Rule (from mutation.md) |
| ---- | -------- | --------- | --------------------------- |
| 1 | [28338](https://github.com/duckdb/duckdb/issues/28338) | fixed | rule4 |
| 2 | [27474](https://github.com/duckdb/duckdb/issues/27474) | fixed | rule15 |
| 3 | [28372](https://github.com/duckdb/duckdb/issues/28372) | fixed | rule2 |
