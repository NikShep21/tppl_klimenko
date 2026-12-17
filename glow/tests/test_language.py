import runpy
import sys
from pathlib import Path

import pytest

from glow.main import main
from glow.src.interpreter import Interpreter, TraceOutput
from glow.src.lexer import Lexer
from glow.src.parser import Parser
from glow.src.tokens import LexicalError, ParseError, Token
from glow.src.validation import validate


GLOW_DIR = Path(__file__).resolve().parents[1]


def parse(source):
    return Parser(Lexer(source).scan()).parse()


def test_tokens_and_positions():
    source = "leds 2; // skip\r\n\tset all color #aB019f;\rwait 500ms;\n// end"
    assert Lexer(source).scan() == [
        Token("leds", "leds", 1, 1),
        Token("INT", "2", 1, 6),
        Token("SEMI", ";", 1, 7),
        Token("set", "set", 2, 2),
        Token("all", "all", 2, 6),
        Token("color", "color", 2, 10),
        Token("COLOR", "#aB019f", 2, 16),
        Token("SEMI", ";", 2, 23),
        Token("wait", "wait", 3, 1),
        Token("INT", "500", 3, 6),
        Token("ms", "ms", 3, 9),
        Token("SEMI", ";", 3, 11),
        Token("EOF", "", 4, 7),
    ]


@pytest.mark.parametrize(
    "command, column, message",
    [
        ("on @;", 4, "unexpected character '@'"),
        ("wait -1ms;", 6, "unexpected character '-'"),
        ("wait ١ms;", 6, "unexpected character"),
        ("ON all;", 1, "unknown keyword 'ON'"),
        ("set 0 color #12345;", 13, "expected six hexadecimal digits"),
        ("set 0 color #1234567;", 13, "expected six hexadecimal digits"),
        ("set 0 color #1G2345;", 13, "expected six hexadecimal digits"),
    ],
)
def test_invalid_lexeme(command, column, message):
    with pytest.raises(LexicalError, match=message) as error:
        parse("leds 1;\n" + command)
    assert (error.value.token.line, error.value.token.column) == (2, column)


@pytest.mark.parametrize(
    "source, position, message",
    [
        ("", (1, 1), "expected 'leds'"),
        ("leds 2\non 0;", (2, 1), "expected ';'"),
        ("leds 2;\nrepeat 2 {\n  on 0;\n", (4, 1), "expected '}'"),
        ("leds 2;\nrepeat 2 {};", (2, 12), "expected a command"),
        ("leds 2;\nset 0 on;", (2, 7), "expected 'color' or 'brightness'"),
        ("leds 2;\nwait 10;", (2, 8), "expected 'ms' or 's'"),
    ],
)
def test_syntax_error_position(source, position, message):
    with pytest.raises(ParseError) as error:
        parse(source)
    assert str(error.value) == message
    assert (error.value.token.line, error.value.token.column) == position


def test_invalid_body_is_checked_even_when_repeat_count_is_zero():
    source = "leds 3;\nrepeat 0 {\n  repeat 5 {\n    set 5 brightness 150%;\n  }\n}"
    errors = validate(parse(source))
    assert [error.diagnostic("input.glow") for error in errors] == [
        "input.glow:4:9: semantic: LED index 5 is outside the range 0..2",
        "input.glow:4:22: semantic: brightness 150% is outside the range 0..100%",
    ]


def test_zero_leds_and_out_of_bounds_index():
    errors = validate(parse("leds 0; on 0;"))
    assert [str(error) for error in errors] == [
        "LED count must be positive", "LED index 0 is outside the range empty",
    ]


@pytest.mark.parametrize("duration", ["0ms", "60000ms", "60 s"])
def test_wait_limit_includes_boundary(duration):
    assert validate(parse(f"leds 1; wait {duration};")) == []


@pytest.mark.parametrize("duration", ["60001ms", "61 s"])
def test_wait_above_limit(duration):
    errors = validate(parse(f"leds 1;\nwait {duration};"))
    assert [error.diagnostic("input.glow") for error in errors] == [
        "input.glow:2:6: semantic: wait duration exceeds 60000 ms",
    ]


def test_oversized_integer_reports_its_position():
    if not hasattr(sys, "get_int_max_str_digits"):
        pytest.skip("Python has no decimal integer conversion limit")
    previous_limit = sys.get_int_max_str_digits()
    sys.set_int_max_str_digits(640)
    try:
        with pytest.raises(LexicalError, match="integer literal is too large") as error:
            parse("leds " + "9" * 641 + ";")
        assert error.value.token.column == 6
    finally:
        sys.set_int_max_str_digits(previous_limit)


def test_simulation_tracks_time_and_preserves_settings(capsys):
    program = parse(
        "leds 2; set all color #aB0001; set 0 brightness 10%; "
        "repeat 2 { repeat 2 { wait 250ms; } on all; off 0; } "
        "repeat 0 { wait 1s; off all; } repeat 1000000000 {} "
        "wait 500 ms; on 0; wait 1s;"
    )
    assert validate(program) == []
    assert Interpreter(TraceOutput()).run(program) == 2500
    assert capsys.readouterr().out.splitlines() == [
        "0ms: LED 0 off, color #000000, brightness 100%",
        "0ms: LED 1 off, color #000000, brightness 100%",
        "0ms: LED 0 off, color #AB0001, brightness 100%",
        "0ms: LED 1 off, color #AB0001, brightness 100%",
        "0ms: LED 0 off, color #AB0001, brightness 10%",
        "500ms: LED 0 on, color #AB0001, brightness 10%",
        "500ms: LED 1 on, color #AB0001, brightness 100%",
        "500ms: LED 0 off, color #AB0001, brightness 10%",
        "1000ms: LED 0 on, color #AB0001, brightness 10%",
        "1000ms: LED 1 on, color #AB0001, brightness 100%",
        "1000ms: LED 0 off, color #AB0001, brightness 10%",
        "1500ms: LED 0 on, color #AB0001, brightness 10%",
    ]


def test_simulation_accepts_more_than_eight_leds(tmp_path, capsys):
    source = tmp_path / "input.glow"
    source.write_text("leds 9; on 8;", encoding="utf-8")
    assert main([str(source)]) == 0
    output = capsys.readouterr()
    assert len(output.out.splitlines()) == 10
    assert output.out.endswith("0ms: LED 8 on, color #000000, brightness 100%\n")
    assert output.err == ""


def test_main_script_matches_the_example(monkeypatch, capsys):
    monkeypatch.setattr(sys, "path", sys.path.copy())
    monkeypatch.setattr(sys, "argv", ["main.py", str(GLOW_DIR / "example.glow")])
    with pytest.raises(SystemExit) as exit_status:
        runpy.run_path(str(GLOW_DIR / "main.py"), run_name="__main__")
    assert exit_status.value.code == 0
    output = capsys.readouterr()
    assert output.out.splitlines() == [
        "0ms: LED 0 off, color #000000, brightness 100%",
        "0ms: LED 0 off, color #FF0000, brightness 100%",
        "0ms: LED 0 on, color #FF0000, brightness 100%",
        "500ms: LED 0 off, color #FF0000, brightness 100%",
    ]
    assert output.err == ""


@pytest.mark.parametrize(
    "source, message",
    [
        (None, "cannot read source file"),
        (b"\xff", "cannot read source file"),
        (b"leds 1;\n@", ":2:1: lexical: unexpected character '@'"),
        (b"leds 1", ":1:7: syntax: expected ';'"),
        (b"leds 3;\nset 5 brightness 150%;", ":2:5: semantic: LED index 5"),
    ],
)
def test_cli_errors_go_to_stderr_before_execution(source, message, tmp_path, capsys):
    path = tmp_path / "input.glow"
    if source is not None:
        path.write_bytes(source)
    assert main([str(path), "--port", "unavailable-port"]) == 1
    output = capsys.readouterr()
    assert output.out == ""
    assert output.err.startswith(str(path) + ":")
    assert message in output.err
    if b"150%" in (source or b""):
        assert ":2:18: semantic: brightness 150%" in output.err
