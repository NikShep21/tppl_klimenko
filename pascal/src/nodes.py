from __future__ import annotations

from dataclasses import dataclass

from .tokens import Token


@dataclass(frozen=True)
class Number:
    token: Token
    value: int | float

@dataclass(frozen=True)
class Print:
    expression: Expression

@dataclass(frozen=True)
class Variable:
    token: Token


@dataclass(frozen=True)
class Unary:
    operator: Token
    operand: Expression


@dataclass(frozen=True)
class Binary:
    left: Expression
    operator: Token
    right: Expression


Expression = Number | Variable | Unary | Binary


@dataclass(frozen=True)
class Assignment:
    name: Token
    expression: Expression


@dataclass(frozen=True)
class Block:
    statements: list[Assignment | Block | Print]
