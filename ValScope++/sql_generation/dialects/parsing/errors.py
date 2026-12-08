"""Errors raised by the native SQL frontend."""


class SQLParseError(ValueError):
    def __init__(self, message: str, *, line: int, column: int, token: str = ""):
        suffix = f" at line {line}, column {column}"
        if token:
            suffix += f" near {token!r}"
        super().__init__(message + suffix)
        self.line = line
        self.column = column
        self.token = token
