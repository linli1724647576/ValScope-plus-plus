"""Small dialect-aware SQL lexer with no third-party parser dependency."""

from __future__ import annotations

from .errors import SQLParseError
from .token import Token, TokenKind


class Lexer:
    MULTI_OPERATORS = ("->>", "::", "!~*", "~*", "!~", "<=", ">=", "<>", "!=", "||", "&&", "->", ":=")

    def __init__(self, sql: str, *, identifier_quotes: tuple[str, ...] = ('"', '`')):
        self.sql = sql
        self.identifier_quotes = identifier_quotes
        self.index = 0
        self.line = 1
        self.column = 1

    def tokenize(self) -> list[Token]:
        result: list[Token] = []
        while self.index < len(self.sql):
            char = self.sql[self.index]
            if char.isspace():
                self._advance()
                continue
            if self.sql.startswith("--", self.index) or char == "#":
                self._skip_line_comment()
                continue
            if self.sql.startswith("/*", self.index):
                self._skip_block_comment()
                continue
            if char == "'":
                result.append(self._quoted(TokenKind.STRING, char))
                continue
            if char in self.identifier_quotes:
                result.append(self._quoted(TokenKind.QUOTED_IDENTIFIER, char))
                continue
            if char.isdigit():
                result.append(self._number())
                continue
            if char.isalpha() or char in "_$":
                if char == "$" and self._peek(1).isdigit():
                    result.append(self._parameter())
                else:
                    result.append(self._word())
                continue
            if char in "?:" and (char == "?" or self._peek(1).isalpha()):
                result.append(self._parameter())
                continue
            operator = next((op for op in self.MULTI_OPERATORS if self.sql.startswith(op, self.index)), None)
            if operator:
                result.append(self._simple(TokenKind.OPERATOR, operator))
            elif char in "+-*/%=<>!~|&^":
                result.append(self._simple(TokenKind.OPERATOR, char))
            elif char in "(),.;[]":
                result.append(self._simple(TokenKind.PUNCTUATION, char))
            else:
                raise SQLParseError("Unexpected character", line=self.line, column=self.column, token=char)
        result.append(Token(TokenKind.EOF, "", self.index, self.index, self.line, self.column))
        return result

    def _advance(self, count: int = 1) -> None:
        for _ in range(count):
            if self.index >= len(self.sql):
                return
            if self.sql[self.index] == "\n":
                self.line += 1
                self.column = 1
            else:
                self.column += 1
            self.index += 1

    def _peek(self, offset: int) -> str:
        target = self.index + offset
        return self.sql[target] if target < len(self.sql) else ""

    def _simple(self, kind: TokenKind, value: str) -> Token:
        token = Token(kind, value, self.index, self.index + len(value), self.line, self.column)
        self._advance(len(value))
        return token

    def _word(self) -> Token:
        start, line, column = self.index, self.line, self.column
        while self.index < len(self.sql) and (self.sql[self.index].isalnum() or self.sql[self.index] in "_$"):
            self._advance()
        return Token(TokenKind.WORD, self.sql[start:self.index], start, self.index, line, column)

    def _number(self) -> Token:
        start, line, column = self.index, self.line, self.column
        if self.sql.startswith(("0x", "0X"), start):
            self._advance(2)
            while self.index < len(self.sql) and self.sql[self.index].lower() in "0123456789abcdef":
                self._advance()
        else:
            while self.index < len(self.sql) and self.sql[self.index].isdigit():
                self._advance()
            if self.index < len(self.sql) and self.sql[self.index] == "." and self._peek(1).isdigit():
                self._advance()
                while self.index < len(self.sql) and self.sql[self.index].isdigit():
                    self._advance()
        return Token(TokenKind.NUMBER, self.sql[start:self.index], start, self.index, line, column)

    def _parameter(self) -> Token:
        start, line, column = self.index, self.line, self.column
        self._advance()
        while self.index < len(self.sql) and (self.sql[self.index].isalnum() or self.sql[self.index] == "_"):
            self._advance()
        return Token(TokenKind.PARAMETER, self.sql[start:self.index], start, self.index, line, column)

    def _quoted(self, kind: TokenKind, quote: str) -> Token:
        start, line, column = self.index, self.line, self.column
        self._advance()
        value: list[str] = []
        while self.index < len(self.sql):
            char = self.sql[self.index]
            if char == quote:
                if self._peek(1) == quote:
                    value.append(quote)
                    self._advance(2)
                    continue
                self._advance()
                return Token(kind, "".join(value), start, self.index, line, column, quote)
            if char == "\\" and quote == "'" and self._peek(1):
                value.extend((char, self._peek(1)))
                self._advance(2)
                continue
            value.append(char)
            self._advance()
        raise SQLParseError("Unterminated quoted value", line=line, column=column, token=quote)

    def _skip_line_comment(self) -> None:
        while self.index < len(self.sql) and self.sql[self.index] != "\n":
            self._advance()

    def _skip_block_comment(self) -> None:
        line, column = self.line, self.column
        self._advance(2)
        while self.index < len(self.sql) and not self.sql.startswith("*/", self.index):
            self._advance()
        if self.index >= len(self.sql):
            raise SQLParseError("Unterminated block comment", line=line, column=column, token="/*")
        self._advance(2)
