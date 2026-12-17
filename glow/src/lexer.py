from string import ascii_letters, digits, hexdigits

from .tokens import LexicalError, Token


KEYWORDS = {"leds", "set", "all", "color", "brightness", "on", "off", "wait", "repeat", "ms", "s"}
SYMBOLS = {";": "SEMI", "{": "LBRACE", "}": "RBRACE", "%": "PERCENT"}
WORD_CHARACTERS = ascii_letters + digits + "_"


class Lexer:
    def __init__(self, source: str):
        self._source = source
        self._length = len(source)
        self._index = 0
        self._line = 1
        self._line_start = 0

    def scan(self) -> list[Token]:
        tokens = []
        while True:
            self._skip_ignored()
            if self._index == self._length:
                tokens.append(Token("EOF", "", self._line, self._column()))
                return tokens
            tokens.append(self._read_token())

    def _column(self) -> int:
        return self._index - self._line_start + 1

    def _skip_ignored(self) -> None:
        while self._index < self._length:
            char = self._source[self._index]
            if char in " \t":
                self._index += 1
            elif char in "\r\n":
                self._index += 2 if self._source.startswith("\r\n", self._index) else 1
                self._line += 1
                self._line_start = self._index
            elif self._source.startswith("//", self._index):
                while self._index < self._length and self._source[self._index] not in "\r\n":
                    self._index += 1
            else:
                break

    def _read_token(self) -> Token:
        start = self._index
        column = self._column()
        char = self._source[start]

        if char in digits:
            self._consume(digits)
            kind = "INT"
        elif char in WORD_CHARACTERS:
            self._consume(WORD_CHARACTERS)
            word = self._source[start:self._index]
            if word not in KEYWORDS:
                raise LexicalError(f"unknown keyword {word!r}", Token("INVALID", word, self._line, column))
            kind = word
        elif char == "#":
            self._index += 1
            self._consume(WORD_CHARACTERS)
            color = self._source[start + 1:self._index]
            if len(color) != 6 or any(char not in hexdigits for char in color):
                token = Token("INVALID", "#" + color, self._line, column)
                raise LexicalError("expected six hexadecimal digits after '#'", token)
            kind = "COLOR"
        elif char in SYMBOLS:
            self._index += 1
            kind = SYMBOLS[char]
        else:
            token = Token("INVALID", char, self._line, column)
            raise LexicalError(f"unexpected character {char!r}", token)

        return Token(kind, self._source[start:self._index], self._line, column)

    def _consume(self, characters: str) -> None:
        while self._index < self._length and self._source[self._index] in characters:
            self._index += 1
