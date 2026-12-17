from .nodes import Integer, Program, Repeat, SetBrightness, SetColor, Statement, Switch, Target, Wait
from .tokens import LexicalError, ParseError, Token


class Parser:
    def __init__(self, tokens: list[Token]):
        self._tokens = tokens
        self._index = 0

    @property
    def _current(self) -> Token:
        return self._tokens[self._index]

    def _expect(self, kind: str, expected: str) -> Token:
        token = self._current
        if token.kind != kind:
            raise ParseError(f"expected {expected}", token)
        self._index += 1
        return token

    def parse(self) -> Program:
        self._expect("leds", "'leds'")
        led_count = self._read_integer()
        self._expect("SEMI", "';'")
        statements = self._read_statements("EOF")
        return Program(led_count, statements)

    def _read_statements(self, end: str) -> list[Statement]:
        statements = []
        while self._current.kind not in {end, "EOF"}:
            statements.append(self._read_statement())
        return statements

    def _read_integer(self) -> Integer:
        token = self._expect("INT", "an integer")
        try:
            value = int(token.value.lstrip("0") or "0")
        except ValueError:
            raise LexicalError("integer literal is too large", token) from None
        return Integer(value, token)

    def _read_target(self) -> Target:
        if self._current.kind == "all":
            self._index += 1
            return None
        return self._read_integer()

    def _read_statement(self) -> Statement:
        command = self._current
        self._index += 1

        if command.kind == "set":
            statement = self._read_set()
        elif command.kind in {"on", "off"}:
            statement = Switch(self._read_target(), command.kind == "on")
        elif command.kind == "wait":
            statement = self._read_wait()
        elif command.kind == "repeat":
            return self._read_repeat()
        else:
            raise ParseError("expected a command", command)

        self._expect("SEMI", "';'")
        return statement

    def _read_set(self) -> SetColor | SetBrightness:
        target = self._read_target()
        property_token = self._current
        self._index += 1
        if property_token.kind == "color":
            color = self._expect("COLOR", "a color literal")
            return SetColor(target, bytes.fromhex(color.value[1:]))
        if property_token.kind == "brightness":
            brightness = self._read_integer()
            self._expect("PERCENT", "'%'")
            return SetBrightness(target, brightness)
        raise ParseError("expected 'color' or 'brightness'", property_token)

    def _read_wait(self) -> Wait:
        duration = self._read_integer()
        unit = self._current
        if unit.kind not in {"ms", "s"}:
            raise ParseError("expected 'ms' or 's'", unit)
        self._index += 1
        return Wait(duration, unit.kind)

    def _read_repeat(self) -> Repeat:
        count = self._read_integer()
        self._expect("LBRACE", "'{'")
        statements = self._read_statements("RBRACE")
        self._expect("RBRACE", "'}'")
        return Repeat(count.value, statements)
