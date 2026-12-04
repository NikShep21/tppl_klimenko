from dataclasses import dataclass


@dataclass(frozen=True)
class Token:
    kind: str
    value: str
    line: int
    column: int


class PascalError(Exception):
    def __init__(self, category: str, message: str, token: Token):
        super().__init__(message)
        self.category = category
        self.line = token.line
        self.column = token.column


class LexicalError(PascalError):
    def __init__(self, message: str, token: Token):
        super().__init__("lexical", message, token)


class SyntaxError(PascalError):
    def __init__(self, message: str, token: Token):
        super().__init__("syntax", message, token)


class RuntimeError(PascalError):
    def __init__(self, message: str, token: Token):
        super().__init__("runtime", message, token)
