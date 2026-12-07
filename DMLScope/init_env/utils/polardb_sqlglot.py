"""MySQL parsing with PolarDB-X-specific SQL rendering."""

from sqlglot import exp
from sqlglot.dialects.mysql import MySQL


class PolarDBMySQL(MySQL):
    class Generator(MySQL.Generator):
        def in_sql(self, expression: exp.In) -> str:
            query = expression.args.get("query")
            body = query
            while isinstance(body, (exp.Subquery, exp.Paren)):
                body = body.this
            if isinstance(body, exp.SetOperation):
                # PolarDB-X rejects IN ((SELECT ...) INTERSECT (SELECT ...)).
                # A derived SELECT accepts that same set expression, including
                # nested operations and branch-local ORDER BY/LIMIT clauses.
                # Keep its grouping rather than flattening set-op precedence.
                wrapped = exp.select("*").from_(body.copy().subquery("_polar_setop"))
                expression = expression.copy()
                expression.set("query", wrapped.subquery())
            return super().in_sql(expression)
