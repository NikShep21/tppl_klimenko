import operator

from .nodes import Block, Expression, Number, Print, Unary, Variable
from .tokens import RuntimeError


BINARY_OPERATIONS = {"+": operator.add, "-": operator.sub, "*": operator.mul, "/": operator.truediv, "%": operator.mod}
UNARY_OPERATIONS = {"+": operator.pos, "-": operator.neg}


class Interpreter:
    def __init__(self):
        self._scopes: list[dict[str, int | float]] = []

    def run(self, program: Block) -> dict[str, int | float]:
        return self._execute_block(program)

    def _find_scope(self, name: str) -> dict[str, int | float] | None:
        for scope in reversed(self._scopes):
            if name in scope:
                return scope
        return None

    def _execute_block(self, block: Block) -> dict[str, int | float]:
        scope = {}
        self._scopes.append(scope)
        try:
            for statement in block.statements:
                if isinstance(statement, Block):
                    self._execute_block(statement)
                elif isinstance(statement, Print):
                    print(self._evaluate(statement.expression))
                else:
                    value = self._evaluate(statement.expression)
                    target = self._find_scope(statement.name.value)
                    if target is None:
                        target = scope
                    target[statement.name.value] = value
            return scope
        finally:
            self._scopes.pop()

    def _evaluate(self, node: Expression) -> int | float:
        if isinstance(node, Number):
            return node.value
        
        if isinstance(node, Variable):
            scope = self._find_scope(node.token.value)
            if scope is None:
                raise RuntimeError(f"undefined variable {node.token.value!r}", node.token)
            return scope[node.token.value]
        if isinstance(node, Unary):
            return UNARY_OPERATIONS[node.operator.value](self._evaluate(node.operand))
        left = self._evaluate(node.left)
        right = self._evaluate(node.right)
        if node.operator.value in {"/", "%"} and right == 0:
            raise RuntimeError("division by zero", node.operator)
        return BINARY_OPERATIONS[node.operator.value](left, right)
