import argparse
from pathlib import Path
import sys


if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from glow.src.device import DEFAULT_DEVICE_LEDS, DeviceError, DeviceOutput, open_port
from glow.src.interpreter import Interpreter, TraceOutput
from glow.src.lexer import Lexer
from glow.src.parser import Parser
from glow.src.tokens import GlowError
from glow.src.validation import validate


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Интерпретатор языка Glow.")
    parser.add_argument("file", help="путь к программе Glow")
    parser.add_argument("--port", help="последовательный порт для режима устройства")
    parser.add_argument(
        "--device-leds", type=int, default=DEFAULT_DEVICE_LEDS,
        help="количество позиций в кадре устройства (по умолчанию %(default)s)",
    )
    args = parser.parse_args(argv)
    if args.device_leds < 1:
        parser.error("--device-leds must be positive")

    try:
        source = Path(args.file).read_text(encoding="utf-8")
    except (OSError, UnicodeError) as error:
        print(f"{args.file}: cannot read source file: {error}", file=sys.stderr)
        return 1

    try:
        program = Parser(Lexer(source).scan()).parse()
    except GlowError as error:
        print(error.diagnostic(args.file), file=sys.stderr)
        return 1

    errors = validate(program)
    if errors:
        for error in errors:
            print(error.diagnostic(args.file), file=sys.stderr)
        return 1

    if args.port is None:
        Interpreter(TraceOutput()).run(program)
        return 0

    if program.led_count.value > args.device_leds:
        count = program.led_count.token
        print(
            f"{args.file}:{count.line}:{count.column}: device: "
            f"{args.device_leds} positions for {count.value} LEDs",
            file=sys.stderr,
        )
        return 1

    try:
        with open_port(args.port) as send:
            Interpreter(DeviceOutput(send, args.device_leds)).run(program)
    except (DeviceError, OSError) as error:
        print(f"{args.port}: device: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
