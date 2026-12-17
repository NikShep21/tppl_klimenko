from dataclasses import dataclass


@dataclass(frozen=True)
class Token:
    kind: str
    value: str
    line: int
    column: int


class GlowError(Exception):
    category: str

    def __init__(self, message: str, token: Token):
        super().__init__(message)
        self.token = token

    def diagnostic(self, filename: str) -> str:
        return f"{filename}:{self.token.line}:{self.token.column}: {self.category}: {self}"


class LexicalError(GlowError):
    category = "lexical"


class ParseError(GlowError):
    category = "syntax"


class SemanticError(GlowError):
    category = "semantic"
