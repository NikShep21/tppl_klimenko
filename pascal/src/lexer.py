from .tokens import LexicalError, Token


KEYWORDS = {"BEGIN", "END", "PRINT"}
SYMBOLS = {":=": "ASSIGN", ";": "SEMI", "(": "LPAREN", ")": "RPAREN", ".": "DOT"}
OPERATORS = {"+", "-", "*", "/", "%"}
DIGITS = "0123456789"


class Lexer:
    def __init__(self, source: str):
        self._source = source
        self._length = len(source)
        self._index = 0
        self._line = 1
        self._line_start = 0
        self._operators = sorted(OPERATORS, key=len, reverse=True)
        self._symbols = sorted(SYMBOLS, key=len, reverse=True)

    def scan(self) -> list[Token]:
        tokens = []
        while True:
            self._skip_ignored()
            if self._index == self._length:
                tokens.append(Token("EOF", "", self._line, self._column()))
                return tokens
            tokens.append(self._read_token())

    def _skip_ignored(self) -> None:
        while self._index < self._length:
            char = self._source[self._index]
            if char in " \t":
                self._index += 1
            elif char in "\r\n":
                self._index += 2 if self._source.startswith("\r\n", self._index) else 1
                self._line += 1
                self._line_start = self._index
            else:
                break

    def _column(self) -> int:
        return self._index - self._line_start + 1

    def _read_token(self) -> Token:
        start = self._index
        line = self._line
        column = self._column()
        char = self._source[start]

        if char.isalpha() or char == "_":
            kind = self._read_identifier()
        elif char in DIGITS:
            kind = self._read_number()
        else:
            kind = self._read_symbol()
        return Token(kind, self._source[start:self._index], line, column)

    def _read_identifier(self) -> str:
        start = self._index
        self._index += 1
        while self._index < self._length:
            char = self._source[self._index]
            if not (char.isalpha() or char in DIGITS or char == "_"):
                break
            self._index += 1
        word = self._source[start:self._index]
        
        return word.upper() if word.upper() in KEYWORDS else "ID"

    def _skip_digits(self) -> None:
        while self._index < self._length and self._source[self._index] in DIGITS:
            self._index += 1

    def _read_number(self) -> str:
        self._skip_digits()
        if (
            self._index + 1 < self._length
            and self._source[self._index] == "."
            and self._source[self._index + 1] in DIGITS
        ):
            self._index += 1
            self._skip_digits()
        return "NUMBER"

    def _read_symbol(self) -> str:
        for operator in self._operators:
            if self._source.startswith(operator, self._index):
                self._index += len(operator)
                return "OPERATOR"
        for symbol in self._symbols:
            if self._source.startswith(symbol, self._index):
                self._index += len(symbol)
                return SYMBOLS[symbol]
        char = self._source[self._index]
        token = Token("INVALID", char, self._line, self._column())
        raise LexicalError(f"unexpected character {char!r}", token)
