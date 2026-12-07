# ValScope++

ValScope++ is a DBMS testing framework built on ValScope's unified SQL query approximation model, combining set-semantic and value-semantic reasoning. It integrates YAML-driven SQL generation, single-candidate mutation, propagation analysis, and database result comparison. DQL testing and the integrated DMLScope workflow share a configurable entry point.

## DQL Bug Reports

ValScope++ has reported **36 additional DQL bugs**: **21 confirmed**, **7 fixed**, and **8 pending**. These reports are marked **ValScope++** in the `Found by` column.

The tables also retain the historical reports from the original ValScope README, marked ValScope.

### DuckDB

| ID | Issue ID | Status | Found by |
| --- | --- | --- | --- |
| 1 | [28338](https://github.com/duckdb/duckdb/issues/28338) | fixed | **ValScope++** |
| 2 | [27474](https://github.com/duckdb/duckdb/issues/27474) | fixed | **ValScope++** |
| 3 | [28372](https://github.com/duckdb/duckdb/issues/28372) | fixed | **ValScope++** |

### MySQL

| ID | Issue ID | Status | Found by |
| --- | --- | --- | --- |
| 1 | [118846](https://bugs.mysql.com/bug.php?id=118846) | confirmed | ValScope |
| 2 | [119022](https://bugs.mysql.com/bug.php?id=119022) | confirmed | ValScope |
| 3 | [119348](https://bugs.mysql.com/bug.php?id=119348) | confirmed | ValScope |
| 4 | [119321](https://bugs.mysql.com/bug.php?id=119321) | confirmed | ValScope |
| 5 | [119322](https://bugs.mysql.com/bug.php?id=119322) | confirmed | ValScope |
| 6 | [119323](https://bugs.mysql.com/bug.php?id=119323) | confirmed | ValScope |
| 7 | [119329](https://bugs.mysql.com/bug.php?id=119329) | confirmed | ValScope |
| 8 | [119342](https://bugs.mysql.com/bug.php?id=119342) | confirmed | ValScope |
| 9 | [119344](https://bugs.mysql.com/bug.php?id=119344) | confirmed | ValScope |
| 10 | [119350](https://bugs.mysql.com/bug.php?id=119350) | confirmed | ValScope |
| 11 | [119446](https://bugs.mysql.com/bug.php?id=119446) | confirmed | ValScope |
| 12 | [119352](https://bugs.mysql.com/bug.php?id=119352) | confirmed | ValScope |
| 13 | [119353](https://bugs.mysql.com/bug.php?id=119353) | confirmed | ValScope |
| 14 | [119398](https://bugs.mysql.com/bug.php?id=119398) | confirmed | ValScope |
| 15 | [119399](https://bugs.mysql.com/bug.php?id=119399) | confirmed | ValScope |
| 16 | [119400](https://bugs.mysql.com/bug.php?id=119400) | confirmed | ValScope |
| 17 | [119402](https://bugs.mysql.com/bug.php?id=119402) | confirmed | ValScope |
| 18 | [119403](https://bugs.mysql.com/bug.php?id=119403) | confirmed | ValScope |
| 19 | [119693](https://bugs.mysql.com/bug.php?id=119693) | confirmed | ValScope |
| 20 | [119694](https://bugs.mysql.com/bug.php?id=119694) | confirmed | ValScope |
| 21 | [119695](https://bugs.mysql.com/bug.php?id=119695) | confirmed | ValScope |
| 22 | [119696](https://bugs.mysql.com/bug.php?id=119696) | confirmed | ValScope |
| 23 | [119698](https://bugs.mysql.com/bug.php?id=119698) | confirmed | ValScope |
| 24 | [121644](https://bugs.mysql.com/bug.php?id=121644) | confirmed | **ValScope++** |
| 25 | [121645](https://bugs.mysql.com/bug.php?id=121645) | confirmed | **ValScope++** |
| 26 | [121735](https://bugs.mysql.com/bug.php?id=121735) | confirmed | **ValScope++** |

### MariaDB

| ID | Issue ID | Status | Found by |
| --- | --- | --- | --- |
| 1 | [33026](https://jira.mariadb.org/browse/MDEV-33026) | confirmed | ValScope |
| 2 | [33027](https://jira.mariadb.org/browse/MDEV-33027) | confirmed | ValScope |
| 3 | [37888](https://jira.mariadb.org/browse/MDEV-37888) | fixed | ValScope |
| 4 | [37891](https://jira.mariadb.org/browse/MDEV-37891) | confirmed | ValScope |
| 5 | [38032](https://jira.mariadb.org/browse/MDEV-38032) | confirmed | ValScope |
| 6 | [38052](https://jira.mariadb.org/browse/MDEV-38052) | confirmed | ValScope |
| 7 | [38063](https://jira.mariadb.org/browse/MDEV-38063) | confirmed | ValScope |
| 8 | [38064](https://jira.mariadb.org/browse/MDEV-38064) | confirmed | ValScope |
| 9 | [38102](https://jira.mariadb.org/browse/MDEV-38102) | confirmed | ValScope |
| 10 | [38247](https://jira.mariadb.org/browse/MDEV-38247) | confirmed | ValScope |
| 11 | [MDEV-42157](https://jira.mariadb.org/browse/MDEV-42157) | confirmed | **ValScope++** |
| 12 | [MDEV-42158](https://jira.mariadb.org/browse/MDEV-42158) | confirmed | **ValScope++** |
| 13 | [MDEV-42160](https://jira.mariadb.org/browse/MDEV-42160) | confirmed | **ValScope++** |
| 14 | [MDEV-42066](https://jira.mariadb.org/browse/MDEV-42066) | confirmed | **ValScope++** |
| 15 | [MDEV-42147](https://jira.mariadb.org/browse/MDEV-42147) | confirmed | **ValScope++** |
| 16 | [MDEV-42150](https://jira.mariadb.org/browse/MDEV-42150) | confirmed | **ValScope++** |
| 17 | [MDEV-42153](https://jira.mariadb.org/browse/MDEV-42153) | confirmed | **ValScope++** |

### OceanBase

| ID | Issue ID | Status | Found by |
| --- | --- | --- | --- |
| 1 | [1752](https://github.com/oceanbase/oceanbase/issues/1752) | confirmed | ValScope |
| 2 | [1753](https://github.com/oceanbase/oceanbase/issues/1753) | confirmed | ValScope |
| 3 | [1755](https://github.com/oceanbase/oceanbase/issues/1755) | confirmed | ValScope |
| 4 | [2326](https://github.com/oceanbase/oceanbase/issues/2326) | confirmed | ValScope |
| 5 | [2339](https://github.com/oceanbase/oceanbase/issues/2339) | confirmed | ValScope |
| 6 | [2341](https://github.com/oceanbase/oceanbase/issues/2341) | confirmed | ValScope |
| 7 | [2340](https://github.com/oceanbase/oceanbase/issues/2340) | confirmed | ValScope |

### PERCONA

| ID | Issue ID | Status | Found by |
| --- | --- | --- | --- |
| 1 | [10277](https://perconadev.atlassian.net/browse/PS-10277) | confirmed | ValScope |
| 2 | [10297](https://perconadev.atlassian.net/browse/PS-10297) | confirmed | ValScope |
| 3 | [10298](https://perconadev.atlassian.net/browse/PS-10298) | confirmed | ValScope |
| 4 | [10299](https://perconadev.atlassian.net/browse/PS-10299) | confirmed | ValScope |
| 5 | [10301](https://perconadev.atlassian.net/browse/PS-10301) | confirmed | ValScope |
| 6 | [10302](https://perconadev.atlassian.net/browse/PS-10302) | confirmed | ValScope |
| 7 | [10303](https://perconadev.atlassian.net/browse/PS-10303) | confirmed | ValScope |
| 8 | [10304](https://perconadev.atlassian.net/browse/PS-10304) | confirmed | ValScope |
| 9 | [10305](https://perconadev.atlassian.net/browse/PS-10305) | confirmed | ValScope |
| 10 | [10252](https://perconadev.atlassian.net/browse/PS-10252) | confirmed | ValScope |
| 11 | [PS-12009](https://perconadev.atlassian.net/browse/PS-12009) | pending | **ValScope++** |
| 12 | [PS-12010](https://perconadev.atlassian.net/browse/PS-12010) | pending | **ValScope++** |
| 13 | [PS-12011](https://perconadev.atlassian.net/browse/PS-12011) | pending | **ValScope++** |
| 14 | [PS-12012](https://perconadev.atlassian.net/browse/PS-12012) | pending | **ValScope++** |
| 15 | [PS-12013](https://perconadev.atlassian.net/browse/PS-12013) | pending | **ValScope++** |
| 16 | [PS-12014](https://perconadev.atlassian.net/browse/PS-12014) | pending | **ValScope++** |
| 17 | [PS-12015](https://perconadev.atlassian.net/browse/PS-12015) | pending | **ValScope++** |
| 18 | [PS-12016](https://perconadev.atlassian.net/browse/PS-12016) | pending | **ValScope++** |

### PolarDB

| ID | Issue ID | Status | Found by |
| --- | --- | --- | --- |
| 1 | [243](https://github.com/polardb/polardbx-sql/issues/243) | confirmed | ValScope |
| 2 | [246](https://github.com/polardb/polardbx-sql/issues/246) | confirmed | ValScope |
| 3 | [247](https://github.com/polardb/polardbx-sql/issues/247) | confirmed | ValScope |
| 4 | [248](https://github.com/polardb/polardbx-sql/issues/248) | confirmed | ValScope |
| 5 | [249](https://github.com/polardb/polardbx-sql/issues/249) | confirmed | ValScope |
| 6 | [250](https://github.com/polardb/polardbx-sql/issues/250) | confirmed | ValScope |
| 7 | [251](https://github.com/polardb/polardbx-sql/issues/251) | confirmed | ValScope |
| 8 | [252](https://github.com/polardb/polardbx-sql/issues/252) | confirmed | ValScope |
| 9 | [253](https://github.com/polardb/polardbx-sql/issues/253) | confirmed | ValScope |
| 10 | [254](https://github.com/polardb/polardbx-sql/issues/254) | confirmed | ValScope |
| 11 | [255](https://github.com/polardb/polardbx-sql/issues/255) | confirmed | ValScope |
| 12 | [256](https://github.com/polardb/polardbx-sql/issues/256) | confirmed | ValScope |
| 13 | [298](https://github.com/polardb/polardbx-sql/issues/298) | confirmed | **ValScope++** |
| 14 | [299](https://github.com/polardb/polardbx-sql/issues/299) | confirmed | **ValScope++** |
| 15 | [300](https://github.com/polardb/polardbx-sql/issues/300) | confirmed | **ValScope++** |
| 16 | [301](https://github.com/polardb/polardbx-sql/issues/301) | confirmed | **ValScope++** |
| 17 | [302](https://github.com/polardb/polardbx-sql/issues/302) | confirmed | **ValScope++** |
| 18 | [303](https://github.com/polardb/polardbx-sql/issues/303) | confirmed | **ValScope++** |

### TIDB

| ID | Issue ID | Status | Found by |
| --- | --- | --- | --- |
| 1 | [63643](https://github.com/pingcap/tidb/issues/63643) | confirmed | ValScope |
| 2 | [64445](https://github.com/pingcap/tidb/issues/64445) | confirmed | ValScope |
| 3 | [64451](https://github.com/pingcap/tidb/issues/64451) | confirmed | ValScope |
| 4 | [64453](https://github.com/pingcap/tidb/issues/64452) | confirmed | ValScope |
| 5 | [64454](https://github.com/pingcap/tidb/issues/64654) | confirmed | ValScope |
| 6 | [72925](https://github.com/pingcap/tidb/issues/72925) | fixed | **ValScope++** |
| 7 | [72928](https://github.com/pingcap/tidb/issues/72928) | confirmed | **ValScope++** |
| 8 | [72929](https://github.com/pingcap/tidb/issues/72929) | confirmed | **ValScope++** |
| 9 | [72930](https://github.com/pingcap/tidb/issues/72930) | confirmed | **ValScope++** |
| 10 | [72931](https://github.com/pingcap/tidb/issues/72931) | confirmed | **ValScope++** |
| 11 | [72932](https://github.com/pingcap/tidb/issues/72932) | confirmed | **ValScope++** |
| 12 | [72936](https://github.com/pingcap/tidb/issues/72936) | fixed | **ValScope++** |
| 13 | [72937](https://github.com/pingcap/tidb/issues/72937) | fixed | **ValScope++** |
| 14 | [72939](https://github.com/pingcap/tidb/issues/72939) | fixed | **ValScope++** |

## DML Bug Reports

### DuckDB

| ID | Issue ID | Status | Found by |
| --- | --- | --- | --- |
| 1 | [21609](https://github.com/duckdb/duckdb/issues/21609) | fixed | **ValScope++** |

### MySQL

| ID | Issue ID | Status | Found by |
| --- | --- | --- | --- |
| 1 | [120047](https://bugs.mysql.com/bug.php?id=120047) | confirmed | **ValScope++** |
| 2 | [120056](https://bugs.mysql.com/bug.php?id=120056) | confirmed | **ValScope++** |
| 3 | [120057](https://bugs.mysql.com/bug.php?id=120057) | confirmed | **ValScope++** |
| 4 | [120058](https://bugs.mysql.com/bug.php?id=120058) | confirmed | **ValScope++** |
| 5 | [120203](https://bugs.mysql.com/bug.php?id=120203) | confirmed | **ValScope++** |

### MariaDB

| ID | Issue ID | Status | Found by |
| --- | --- | --- | --- |
| 1 | [MDEV-39065](https://jira.mariadb.org/browse/MDEV-39065) | confirmed | **ValScope++** |
| 2 | [MDEV-39097](https://jira.mariadb.org/browse/MDEV-39097) | confirmed | **ValScope++** |
| 3 | [MDEV-39144](https://jira.mariadb.org/browse/MDEV-39144) | confirmed | **ValScope++** |

### MonetDB

| ID | Issue ID | Status | Found by |
| --- | --- | --- | --- |
| 1 | [7891](https://github.com/MonetDB/MonetDB/issues/7891) | fixed | **ValScope++** |
| 2 | [7888](https://github.com/MonetDB/MonetDB/issues/7888) | confirmed | **ValScope++** |
| 3 | [7889](https://github.com/MonetDB/MonetDB/issues/7889) | fixed | **ValScope++** |
| 4 | [7890](https://github.com/MonetDB/MonetDB/issues/7890) | fixed | **ValScope++** |
| 5 | [7897](https://github.com/MonetDB/MonetDB/issues/7897) | fixed | **ValScope++** |
| 6 | [7912](https://github.com/MonetDB/MonetDB/issues/7912) | fixed | **ValScope++** |
| 7 | [7913](https://github.com/MonetDB/MonetDB/issues/7913) | fixed | **ValScope++** |
| 8 | [7914](https://github.com/MonetDB/MonetDB/issues/7914) | fixed | **ValScope++** |
| 9 | [7915](https://github.com/MonetDB/MonetDB/issues/7915) | fixed | **ValScope++** |

### Percona

| ID | Issue ID | Status | Found by |
| --- | --- | --- | --- |
| 1 | [PS-10877](https://perconadev.atlassian.net/browse/PS-10877) | confirmed | **ValScope++** |
| 2 | [PS-10878](https://perconadev.atlassian.net/browse/PS-10878) | confirmed | **ValScope++** |
| 3 | [PS-10879](https://perconadev.atlassian.net/browse/PS-10879) | confirmed | **ValScope++** |
| 4 | [PS-10906](https://perconadev.atlassian.net/browse/PS-10906) | confirmed | **ValScope++** |
| 5 | [PS-11008](https://perconadev.atlassian.net/browse/PS-11008) | confirmed | **ValScope++** |

### PolarDB

| ID | Issue ID | Status | Found by |
| --- | --- | --- | --- |
| 1 | [304](https://github.com/polardb/polardbx-sql/issues/304) | confirmed | **ValScope++** |

### TiDB

| ID | Issue ID | Status | Found by |
| --- | --- | --- | --- |
| 1 | [67018](https://github.com/pingcap/tidb/issues/67018) | confirmed | **ValScope++** |
| 2 | [67019](https://github.com/pingcap/tidb/issues/67019) | confirmed | **ValScope++** |

## How to Run
