"""Compatibility groups for set projections, separate from expression types."""


NUMERIC_BINARY = "numeric_binary"
_BIT_BLOB_TYPES = {
    "BIT", "BIT VARYING", "VARBIT", "BLOB", "TINYBLOB", "MEDIUMBLOB", "LONGBLOB",
    "BYTEA", "BINARY", "VARBINARY",
}


def numeric_binary_member(category, data_type):
    base = str(data_type or "").split("(", 1)[0].strip().upper()
    return category == "numeric" or base in _BIT_BLOB_TYPES
