from __future__ import annotations

from dataclasses import dataclass

from .tokens import Token


@dataclass(frozen=True)
class Integer:
    value: int
    token: Token


Target = Integer | None


@dataclass(frozen=True)
class SetColor:
    target: Target
    color: bytes


@dataclass(frozen=True)
class SetBrightness:
    target: Target
    brightness: Integer


@dataclass(frozen=True)
class Switch:
    target: Target
    enabled: bool


@dataclass(frozen=True)
class Wait:
    duration: Integer
    unit: str

    @property
    def milliseconds(self) -> int:
        return self.duration.value * 1000 if self.unit == "s" else self.duration.value


@dataclass(frozen=True)
class Repeat:
    count: int
    statements: list[Statement]


Statement = SetColor | SetBrightness | Switch | Wait | Repeat


@dataclass(frozen=True)
class Program:
    led_count: Integer
    statements: list[Statement]
