import json
import os
from pathlib import Path
import runpy
import subprocess
import sys

import pytest

from pascal import main
from pascal.src.interpreter import Interpreter
from pascal.src.lexer import Lexer
from pascal.src.nodes import Binary, Number
from pascal.src.parser import Parser
from pascal.src.tokens import PascalError, Token


def execute(source):
    return Interpreter().run(Parser(Lexer(source).scan()).parse())


@pytest.mark.parametrize(
    "source, expected",
    [
        ("BEGIN\nEND.", {}),
        (
            "BEGIN x := 2 + 3 * (2 + 3); "
            "y := 2 / 2 - 2 + 3 * ((1 + 1) + (1 + 1)); END.",
            {"x": 17, "y": 11.0},
        ),
        (
            "BEGIN y := 2; BEGIN a := 3; a := a; "
            "b := 10 + a + 10 * y / 4; c := a - b END; x := 11; END.",
            {"x": 11, "y": 2},
        ),
        ("BEGIN a := -7 / 2; b := +3 * -2; END.", {"a": -3.5, "b": -6}),
        (
            "BEGIN a := 1.5; b := a * 2; c := 1 / 4; d := a + 1; e := 4 / 2 END.",
            {"a": 1.5, "b": 3.0, "c": 0.25, "d": 2.5, "e": 2.0},
        ),
        ("BEGIN x := 1; BEGIN x := x + 1; y := 10 END; z := x END.", {"x": 2, "z": 2}),
    ],
)
def test_examples(source, expected):
    result = execute(source)
    assert result == expected
    assert {name: type(value) for name, value in result.items()} == {
        name: type(value) for name, value in expected.items()
    }


@pytest.mark.parametrize(
    "source, expected",
    [
        ("begin ; ; EnD.", {}),
        ("BEGIN BEGIN END; ; END.", {}),
        ("BEGIN ;x := 1;;; END.", {"x": 1}),
        ("bEgIn x := 1; X := 2; _a2 := x + X EnD.", {"x": 1, "X": 2, "_a2": 3}),
        ("BEGIN x := 20 - 5 - 3; y := 16 / 4 / 2 END.", {"x": 12, "y": 2.0}),
        ("BEGIN x := -+-2; y := -(2 + 3) * 4; z := +1.5 END.", {"x": 2, "y": -20, "z": 1.5}),
        ("BEGIN x := 0; BEGIN x := 2 END; y := x END.", {"x": 2, "y": 2}),
        ("BEGIN BEGIN y := 1 END; BEGIN y := 2 END END.", {}),
        (
            "BEGIN BEGIN a := 1; BEGIN a := 2 END; x := a END; z := 3 END.",
            {"z": 3},
        ),
    ],
)
def test_language_rules(source, expected):
    assert execute(source) == expected


@pytest.mark.parametrize("newline", ["\n", "\r\n", "\r"])
def test_lexer_positions_and_eof(newline):
    assert Lexer(f"Begin{newline}\tX_2 := 12.75; END.").scan() == [
        Token("BEGIN", "Begin", 1, 1),
        Token("ID", "X_2", 2, 2),
        Token("ASSIGN", ":=", 2, 6),
        Token("NUMBER", "12.75", 2, 9),
        Token("SEMI", ";", 2, 14),
        Token("END", "END", 2, 16),
        Token("DOT", ".", 2, 19),
        Token("EOF", "", 2, 20),
    ]


@pytest.mark.parametrize(
    "source, values",
    [(".5", [".", "5"]), ("5.", ["5", "."]),
     ("5.a", ["5", ".", "a"]), ("1e3", ["1", "e3"]),
     ("BEGINner end_", ["BEGINner", "end_"])],
)
def test_token_boundaries(source, values):
    assert [token.value for token in Lexer(source).scan()[:-1]] == values


@pytest.mark.parametrize(
    "source, category, line, column, message",
    [
        ("BEGIN @ END.", "lexical", 1, 7, "unexpected character '@'"),
        ("BEGIN x : = 1 END.", "lexical", 1, 9, "unexpected character ':'"),
        ("BEGIN # comment\nEND.", "lexical", 1, 7, "unexpected character '#'"),
        ("", "syntax", 1, 1, "expected BEGIN"),
        ("  ", "syntax", 1, 3, "expected BEGIN"),
        ("BEGIN", "syntax", 1, 6, "expected END"),
        ("BEGIN\n", "syntax", 2, 1, "expected END"),
        ("BEGIN END", "syntax", 1, 10, "expected '.'"),
        ("BEGIN END. x", "syntax", 1, 12, "expected end of file"),
        ("BEGIN x 1 END.", "syntax", 1, 9, "expected ':='"),
        ("BEGIN 1 END.", "syntax", 1, 7, "expected assignment or BEGIN"),
        ("BEGIN x := 1 y := 2 END.", "syntax", 1, 14, "expected ';'"),
        ("BEGIN x := (1 + 2 END.", "syntax", 1, 19, "expected ')'"),
        ("BEGIN x :=", "syntax", 1, 11, "expected number, variable, unary operator or '('"),
        ("BEGIN x := * 2 END.", "syntax", 1, 12, "expected number, variable, unary operator or '('"),
        ("BEGIN x := .5 END.", "syntax", 1, 12, "expected number, variable, unary operator or '('"),
        ("BEGIN x := 5. END.", "syntax", 1, 13, "expected ';'"),
        ("BEGIN\n  x := y + 1\nEND.", "runtime", 2, 8, "undefined variable 'y'"),
        ("BEGIN\n  x := 1 / 0\nEND.", "runtime", 2, 10, "division by zero"),
        ("BEGIN x := 1 / -0.0 END.", "runtime", 1, 14, "division by zero"),
        ("BEGIN BEGIN x := 2 END; y := x END.", "runtime", 1, 30, "undefined variable 'x'"),
        ("BEGIN x := x + 1 END.", "runtime", 1, 12, "undefined variable 'x'"),
    ],
)
def test_error_categories_and_positions(source, category, line, column, message):
    with pytest.raises(PascalError) as error:
        execute(source)
    assert error.value.category == category
    assert (error.value.line, error.value.column) == (line, column)
    assert str(error.value) == message


def test_ast_preserves_precedence_and_operator_positions():
    ast = Parser(Lexer("BEGIN x := 2 + 3 * 4 END.").scan()).parse()
    expression = ast.statements[0].expression
    assert isinstance(expression, Binary)
    assert expression.operator == Token("OPERATOR", "+", 1, 14)
    assert isinstance(expression.left, Number)
    assert expression.right.operator.value == "*"


def test_interpreter_is_reusable_after_failure():
    interpreter = Interpreter()
    bad = Parser(Lexer("BEGIN x := 1; BEGIN y := 1 / 0 END END.").scan()).parse()
    with pytest.raises(PascalError):
        interpreter.run(bad)
    good = Parser(Lexer("BEGIN x := 2 END.").scan()).parse()
    assert interpreter.run(good) == {"x": 2}


def test_main_success(tmp_path, monkeypatch, capsys):
    source = tmp_path / "input.pas"
    source.write_text("BEGIN z := 2 / 2; a := 1 END.", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["main.py", str(source)])
    assert main.main() == 0
    output = capsys.readouterr()
    assert output.out == '{"a": 1, "z": 1.0}\n'
    assert output.err == ""


@pytest.mark.parametrize("arguments, code", [([], 1), (["--help"], 0), (["a", "b"], 1)])
def test_cli_arguments(monkeypatch, capsys, arguments, code):
    monkeypatch.setattr(sys, "argv", ["main.py", *arguments])
    assert main.main() == code
    output = capsys.readouterr()
    if code == 0:
        assert "--help" in output.out
        assert output.err == ""
    else:
        assert output.out == ""
        assert "usage:" in output.err


@pytest.mark.parametrize(
    "source, expected",
    [("BEGIN @ END.", "1:7: lexical: unexpected character '@'"),
     ("BEGIN END", "1:10: syntax: expected '.'"),
     ("BEGIN x := y END.", "1:12: runtime: undefined variable 'y'")],
)
def test_main_errors(tmp_path, monkeypatch, capsys, source, expected):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "input.pas").write_text(source, encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["main.py", "input.pas"])
    assert main.main() == 1
    output = capsys.readouterr()
    assert output.out == ""
    assert output.err == f"input.pas:{expected}\n"


@pytest.mark.parametrize("invalid_encoding", [False, True])
def test_main_file_errors(tmp_path, monkeypatch, capsys, invalid_encoding):
    source = tmp_path / "input.pas"
    if invalid_encoding:
        source.write_bytes(b"\xff")
    monkeypatch.setattr(sys, "argv", ["main.py", str(source)])
    assert main.main() == 1
    output = capsys.readouterr()
    assert output.out == ""
    assert output.err.startswith(f"{source}:1:1: lexical: cannot read source file:")


def test_script_entry_point(tmp_path, monkeypatch, capsys):
    source = tmp_path / "input.pas"
    source.write_text("BEGIN END.", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["main.py", str(source)])
    with pytest.raises(SystemExit) as error:
        runpy.run_path(main.__file__, run_name="__main__")
    assert error.value.code == 0
    assert capsys.readouterr().out == "{}\n"


@pytest.mark.parametrize("from_project_directory", [False, True])
def test_real_cli(tmp_path, from_project_directory):
    directory = Path(main.__file__).resolve().parent
    source = tmp_path / "program with spaces.pas"
    source.write_text("BEGIN y := 3; x := y / 2 END.", encoding="utf-8")
    command = "main.py" if from_project_directory else str(directory / "main.py")
    completed = subprocess.run(
        [sys.executable, command, str(source)],
        cwd=directory if from_project_directory else tmp_path,
        env=dict(os.environ, PYTHONIOENCODING="utf-8"),
        capture_output=True, text=True, encoding="utf-8", timeout=10,
    )
    assert completed.returncode == 0
    assert json.loads(completed.stdout) == {"x": 1.5, "y": 3}
    assert completed.stderr == ""
