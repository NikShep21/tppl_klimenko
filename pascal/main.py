import argparse
import json
from pathlib import Path
import sys


if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pascal.src.interpreter import Interpreter
from pascal.src.lexer import Lexer
from pascal.src.parser import Parser
from pascal.src.tokens import PascalError


def main() -> int:
    parser = argparse.ArgumentParser(description="Интерпретатор упрощённого Pascal.")
    parser.add_argument("file", help="путь к программе в UTF-8")
    try:
        args = parser.parse_args()
    except SystemExit as error:
        return 0 if error.code == 0 else 1
    try:
        source = Path(args.file).read_text(encoding="utf-8")
    except (OSError, UnicodeError) as error:
        print(f"{args.file}:1:1: lexical: cannot read source file: {error}", file=sys.stderr)
        return 1

    try:
        tokens = Lexer(source).scan()
        program = Parser(tokens).parse()
        variables = Interpreter().run(program)
    except PascalError as error:
        print(
            f"{args.file}:{error.line}:{error.column}: {error.category}: {error}",
            file=sys.stderr,
        )
        return 1
    print(json.dumps(variables, sort_keys=True, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

