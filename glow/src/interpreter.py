from dataclasses import dataclass
from typing import Protocol

from .nodes import Program, Repeat, SetBrightness, SetColor, Statement, Switch, Wait


BLACK = bytes(3)


@dataclass
class Led:
    enabled: bool = False
    color: bytes = BLACK
    brightness: int = 100

    def effective_color(self) -> bytes:
        if not self.enabled:
            return BLACK
        return bytes((component * self.brightness + 99) // 100 for component in self.color)


class Output(Protocol):
    def show(self, time_ms: int, leds: list[Led], indices: range) -> None: ...

    def wait(self, milliseconds: int) -> None: ...


class TraceOutput:
    def show(self, time_ms: int, leds: list[Led], indices: range) -> None:
        for index in indices:
            led = leds[index]
            state = "on" if led.enabled else "off"
            color = led.color.hex().upper()
            print(f"{time_ms}ms: LED {index} {state}, color #{color}, brightness {led.brightness}%")

    def wait(self, milliseconds: int) -> None:
        pass


class Interpreter:
    def __init__(self, output: Output):
        self._output = output

    def run(self, program: Program) -> int:
        self._leds = [Led() for _ in range(program.led_count.value)]
        self._time_ms = 0
        self._output.show(self._time_ms, self._leds, range(len(self._leds)))
        self._execute(program.statements)
        return self._time_ms

    def _execute(self, statements: list[Statement]) -> None:
        for statement in statements:
            if isinstance(statement, Wait):
                duration = statement.milliseconds
                self._output.wait(duration)
                self._time_ms += duration
            elif isinstance(statement, Repeat):
                if statement.statements:
                    for _ in range(statement.count):
                        self._execute(statement.statements)
            else:
                self._update_leds(statement)

    def _update_leds(self, statement: SetColor | SetBrightness | Switch) -> None:
        if statement.target is None:
            indices = range(len(self._leds))
        else:
            index = statement.target.value
            indices = range(index, index + 1)

        for index in indices:
            led = self._leds[index]
            if isinstance(statement, SetColor):
                led.color = statement.color
            elif isinstance(statement, SetBrightness):
                led.brightness = statement.brightness.value
            else:
                led.enabled = statement.enabled

        self._output.show(self._time_ms, self._leds, indices)
