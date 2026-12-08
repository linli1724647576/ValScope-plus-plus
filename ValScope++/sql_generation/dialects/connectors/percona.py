"""Independent Percona Server connector."""

import re

from .base import DialectConnector
from .mysql_protocol import connect_mysql_protocol


class PerconaConnector(DialectConnector):
    name = "PERCONA"

    def text_comparator(self, conn, original_sql, mutated_sql, original, mutated):
        """Order text with the output expression's Percona charset/collation.

        Resolve both sides lazily on this session, caching metadata per output
        column. Connection defaults and Python string ordering cannot replace
        expression collations (including PAD/NO PAD and accent handling).
        """
        metadata = {}

        def output_ordering(sql, result, column):
            if len(set(result.columns)) != len(result.columns):
                raise ValueError("Duplicate output labels prevent Percona collation resolution")
            label = result.columns[column].replace("`", "``")
            expression = f"`valscope_text`.`{label}`"
            statement = sql.rstrip("; \r\n\t")
            rows = self.execute(conn, f"SELECT COLLATION({expression}), CHARSET({expression}) "
                                f"FROM ({statement}) AS `valscope_text` LIMIT 1").rows
            if not rows or len(rows[0]) != 2 or any(value is None for value in rows[0]):
                raise ValueError("Cannot resolve Percona output collation and character set")
            ordering = rows[0]
            if not all(isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9_]+", name)
                       for name in ordering):
                raise ValueError("Invalid Percona collation metadata")
            return ordering

        def compare(column, left, right):
            if column not in metadata:
                ordering = output_ordering(original_sql, original, column)
                if ordering != output_ordering(mutated_sql, mutated, column):
                    raise ValueError("Original and mutated text collations or character sets differ")
                metadata[column] = ordering
            collation, charset = metadata[column]
            expression = f"CAST(%s AS CHAR CHARACTER SET {charset}) COLLATE {collation}"
            with self.query_cursor(conn) as cursor:
                cursor.execute(f"SELECT STRCMP({expression}, {expression})", (left, right))
                row = cursor.fetchone()
            if not row or type(row[0]) is not int or row[0] not in (-1, 0, 1):
                raise ValueError("Percona did not return a text ordering")
            return row[0]

        return compare

    def connect_once(self, db_config, *, connect_database, autocommit, purpose):
        return connect_mysql_protocol(
            db_config,
            connect_database=connect_database,
            autocommit=autocommit,
            purpose=purpose,
            default_port=23306,
            default_user="root",
            default_password="123456",
        )
