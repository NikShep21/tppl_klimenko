from .nodes import Assignment, Binary, Block, Expression, Number, Print, Unary, Variable
from .tokens import SyntaxError, Token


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
            raise SyntaxError(f"expected {expected}", token)
        self._index += 1
        return token

    def parse(self) -> Block:
        block = self._read_block()
        self._expect("DOT", "'.'")
        self._expect("EOF", "end of file")
        return block

    def _read_block(self) -> Block:
        self._expect("BEGIN", "BEGIN")
        statements = []
        while self._current.kind not in {"END", "EOF"}:
            statement = self._read_statement()
            if statement is not None:
                statements.append(statement)
            if self._current.kind == "SEMI":
                self._expect("SEMI", "';'")
            elif self._current.kind not in {"END", "EOF"}:
                raise SyntaxError("expected ';'", self._current)
        self._expect("END", "END")
        return Block(statements)

    def _read_statement(self) -> Assignment | Block | None | Print:
        if self._current.kind == "PRINT":
            self._expect("PRINT", "PRINT")
            return Print(self._read_expression())
            
        if self._current.kind == "BEGIN":
            return self._read_block()
        if self._current.kind == "ID":
            name = self._expect("ID", "variable")
            self._expect("ASSIGN", "':='")
            return Assignment(name, self._read_expression())
        if self._current.kind == "SEMI":
            return None
        raise SyntaxError("expected assignment or BEGIN", self._current)

    def _read_expression(self) -> Expression:
        node = self._read_term()
        while self._current.kind == "OPERATOR" and self._current.value in {"+", "-"}:
            operator = self._expect("OPERATOR", "operator")
            node = Binary(node, operator, self._read_term())
        return node

    def _read_term(self) -> Expression:
        node = self._read_unary()
        while self._current.kind == "OPERATOR" and self._current.value in {"*", "/", "%"}:
            operator = self._expect("OPERATOR", "operator")
            node = Binary(node, operator, self._read_unary())
        return node

    def _read_unary(self) -> Expression:
        token = self._current
        if token.kind == "OPERATOR" and token.value in {"+", "-"}:
            operator = self._expect("OPERATOR", "unary operator")
            return Unary(operator, self._read_unary())
        return self._read_factor()

    def _read_factor(self) -> Expression:
        token = self._current
        if token.kind == "NUMBER":
            self._expect("NUMBER", "number")
            value = float(token.value) if "." in token.value else int(token.value)
            return Number(token, value)
        if token.kind == "LPAREN":
            self._expect("LPAREN", "'('")
            expression = self._read_expression()
            self._expect("RPAREN", "')'")
            return expression
        if token.kind == "ID":
            return Variable(self._expect("ID", "variable"))
        raise SyntaxError("expected number, variable, unary operator or '('", token)
