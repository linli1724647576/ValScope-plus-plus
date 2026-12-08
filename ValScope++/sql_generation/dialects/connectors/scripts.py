"""Split generated SQL scripts without splitting quoted strings or comments.

Uses the same lexer policy as the dialect parser. This is a statement-file
reader, not a SQL parser; generated DDL need not be supported by parse_one.
"""

def split_script(sql, *, identifier_quotes=('"', '`'), query_blocks=False):
    # Deferred import: AST literal initialization imports dialect connectors.
    from ..parsing.lexer import Lexer
    from ..parsing.token import TokenKind

    tokens = Lexer(sql, identifier_quotes=identifier_quotes).tokenize()
    start = None
    depth = 0
    previous = None
    for token in tokens:
        if token.kind == TokenKind.EOF:
            if start is not None:
                yield sql[start:token.start].strip()
            return
        # Older generated queries are one query per blank-line block without
        # semicolons. Recognize only unquoted top-level query starts; never
        # split inside strings, subqueries or ordinary multiline SELECTs.
        if (query_blocks and start is not None and depth == 0 and previous is not None
                and "\n\n" in sql[previous.end:token.start].replace("\r", "")
                and token.value.upper() in {"SELECT", "WITH", "VALUES", "("}
                and token.kind in {TokenKind.WORD, TokenKind.PUNCTUATION}
                and previous.value.upper() not in {"UNION", "ALL", "INTERSECT", "EXCEPT"}):
            yield sql[start:previous.end].strip()
            start = None
        if token.kind == TokenKind.PUNCTUATION and token.value == ";":
            if start is not None:
                yield sql[start:token.start].strip()
                start = None
        elif start is None:
            start = token.start
        if token.kind == TokenKind.PUNCTUATION:
            if token.value == "(":
                depth += 1
            elif token.value == ")":
                depth -= 1
        previous = token


def is_query(statement):
    # Script splitting already removed leading comments. Parenthesized set
    # expressions, SELECT, WITH, VALUES are the generator's query forms.
    import re
    return re.match(r"^[\s(]*(?:SELECT|WITH|VALUES)\b", statement, re.IGNORECASE) is not None
