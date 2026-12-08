"""Token definitions for native SQL parsing."""

from dataclasses import dataclass
from enum import Enum


class TokenKind(str, Enum):
    WORD = "WORD"
    QUOTED_IDENTIFIER = "QUOTED_IDENTIFIER"
    STRING = "STRING"
    NUMBER = "NUMBER"
    PARAMETER = "PARAMETER"
    OPERATOR = "OPERATOR"
    PUNCTUATION = "PUNCTUATION"
    EOF = "EOF"


@dataclass(frozen=True)
class Token:
    kind: TokenKind
    value: str
    start: int
    end: int
    line: int
    column: int
    quote: str | None = None

    @property
    def upper(self) -> str:
        return self.value.upper()
