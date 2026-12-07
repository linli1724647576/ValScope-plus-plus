"""MariaDB AST rewriter."""

from .base import DialectRewriter


class MariaDBRewriter(DialectRewriter):
    name = "MARIADB"
