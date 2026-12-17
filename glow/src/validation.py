from .nodes import Program, Repeat, SetBrightness, Statement, Wait
from .tokens import SemanticError


MAX_WAIT_MS = 60_000


def validate(program: Program) -> list[SemanticError]:
    errors = []
    led_count = program.led_count
    if led_count.value == 0:
        errors.append(SemanticError("LED count must be positive", led_count.token))
    _check_statements(program.statements, led_count.value, errors)
    return errors


def _check_statements(
    statements: list[Statement], led_count: int, errors: list[SemanticError]
) -> None:
    for statement in statements:
        if isinstance(statement, Repeat):
            _check_statements(statement.statements, led_count, errors)
            continue
        if isinstance(statement, Wait):
            if statement.milliseconds > MAX_WAIT_MS:
                errors.append(SemanticError(
                    f"wait duration exceeds {MAX_WAIT_MS} ms", statement.duration.token
                ))
            continue

        target = statement.target
        if target is not None and target.value >= led_count:
            interval = f"0..{led_count - 1}" if led_count else "empty"
            errors.append(SemanticError(
                f"LED index {target.value} is outside the range {interval}", target.token
            ))

        if isinstance(statement, SetBrightness) and statement.brightness.value > 100:
            errors.append(SemanticError(
                f"brightness {statement.brightness.value}% is outside the range 0..100%",
                statement.brightness.token,
            ))
