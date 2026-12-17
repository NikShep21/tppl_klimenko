from contextlib import contextmanager
import os
from pathlib import Path
from select import select
import subprocess
import sys
from time import monotonic
from types import SimpleNamespace

import pytest

from glow.main import main
from glow.src import device


@pytest.fixture
def serial(monkeypatch):
    class Serial:
        def __init__(self):
            self.replies = bytearray()
            self.written = bytearray()
            self.connected = True
            self.writable = True

        def select(self, read, write, exceptional, timeout):
            readable = self.replies or not self.connected
            return (read if readable else [], write if self.writable else [], [])

        def read(self, fd, size):
            data = self.replies[:size]
            del self.replies[:size]
            return bytes(data)

        def write(self, fd, data):
            chunk = data[:10]
            self.written.extend(chunk)
            return len(chunk)

    serial = Serial()
    monkeypatch.setattr(device, "select", serial.select)
    monkeypatch.setattr(device, "os", SimpleNamespace(read=serial.read, write=serial.write))
    return serial


@pytest.mark.parametrize(
    "reply, connected, writable, message",
    [
        (b"ERR\n", True, True, "device rejected the frame"),
        (b"WHAT\n", True, True, "unexpected device response"),
        (b"READY\nTOOLONG\n", True, True, "invalid device response"),
        (b"", False, True, "device disconnected"),
        (b"", True, True, "timeout waiting for a device response"),
        (b"", True, False, "timeout while writing a frame"),
    ],
)
def test_serial_failures(serial, reply, connected, writable, message):
    serial.replies.extend(reply)
    serial.connected = connected
    serial.writable = writable
    with pytest.raises(device.DeviceError, match=message):
        device.SerialPort(1).send(b"F000000\n")


def test_timeout_when_ready_arrives_without_acknowledgement(serial, monkeypatch):
    serial.replies.extend(b"READY\n")
    ticks = iter([0, 0, 0, 0, 0, 0, 0, 0, 0, 2])
    monkeypatch.setattr(device, "monotonic", lambda: next(ticks))
    with pytest.raises(device.DeviceError, match="timeout waiting for a device response"):
        device.SerialPort(1).send(b"F000000\n")


def test_write_timeout_after_partial_progress(serial, monkeypatch):
    ticks = iter([0, 0, 2])
    monkeypatch.setattr(device, "monotonic", lambda: next(ticks))
    with pytest.raises(device.DeviceError, match="timeout while writing a frame"):
        device.SerialPort(1).send(b"F" + b"000000" * 8 + b"\n")
    assert serial.written == b"F000000000"


def test_device_output_and_real_wait_requests(serial, monkeypatch, tmp_path, capsys):
    source = tmp_path / "input.glow"
    source.write_text(
        "leds 2; set all color #010283; set 0 brightness 10%; "
        "on all; wait 250ms; off 0; wait 1 s; on 0;",
        encoding="utf-8",
    )
    serial.replies.extend(b"READY\r\n" + b"OK\n" * 6)
    delays = []

    @contextmanager
    def open_test_port(path):
        assert path == "/dev/test"
        yield device.SerialPort(1).send

    monkeypatch.setattr("glow.main.open_port", open_test_port)
    monkeypatch.setattr(device, "sleep", delays.append)
    assert main([str(source), "--port", "/dev/test"]) == 0
    assert bytes(serial.written).splitlines(keepends=True) == [
        b"F" + b"000000" * 8 + b"\n",
        b"F" + b"000000" * 8 + b"\n",
        b"F" + b"000000" * 8 + b"\n",
        b"F01010E010283" + b"000000" * 6 + b"\n",
        b"F000000010283" + b"000000" * 6 + b"\n",
        b"F01010E010283" + b"000000" * 6 + b"\n",
    ]
    assert delays == [0.25, 1.0]
    assert capsys.readouterr() == ("", "")


def test_device_capacity_is_separate_from_glow_size(tmp_path, capsys):
    source = tmp_path / "input.glow"
    source.write_text("leds 9;", encoding="utf-8")
    assert main([str(source), "--port", "unavailable-port"]) == 1
    assert capsys.readouterr().err == f"{source}:1:6: device: 8 positions for 9 LEDs\n"


def test_device_requires_positive_capacity(capsys):
    with pytest.raises(SystemExit) as error:
        main(["input.glow", "--port", "/dev/test", "--device-leds", "0"])
    assert error.value.code == 2
    assert "--device-leds must be positive" in capsys.readouterr().err


def test_reports_when_platform_has_no_serial_support(monkeypatch, tmp_path, capsys):
    monkeypatch.setitem(sys.modules, "termios", None)
    source = tmp_path / "input.glow"
    source.write_text("leds 1;", encoding="utf-8")
    assert main([str(source), "--port", "unavailable-port"]) == 1
    output = capsys.readouterr()
    assert output.out == ""
    assert output.err == "unavailable-port: device: serial device mode requires a Linux terminal\n"


@pytest.mark.parametrize("configure_fails", [False, True])
def test_port_configuration_and_cleanup(monkeypatch, configure_fails):
    class TerminalError(Exception):
        pass

    calls = []

    def open_fd(path, flags):
        calls.append(("open", path, flags))
        return 42

    def close_fd(fd):
        calls.append(("close", fd))

    def set_raw(fd, when):
        calls.append(("raw", fd, when))
        if configure_fails:
            raise TerminalError("configuration failed")

    terminal = SimpleNamespace(
        TCSANOW=1, CS8=2, CLOCAL=4, CREAD=8, B115200=115200, error=TerminalError,
        tcgetattr=lambda fd: [0] * 7,
        tcsetattr=lambda fd, when, attrs: calls.append(("set", fd, when, attrs)),
    )
    monkeypatch.setitem(sys.modules, "termios", terminal)
    monkeypatch.setitem(sys.modules, "tty", SimpleNamespace(setraw=set_raw))
    monkeypatch.setattr(device, "os", SimpleNamespace(
        open=open_fd, close=close_fd, O_RDWR=1, O_NOCTTY=2, O_NONBLOCK=4,
    ))

    if configure_fails:
        with pytest.raises(device.DeviceError, match="cannot configure serial port"):
            with device.open_port("/dev/test"):
                pytest.fail("unconfigured serial port was opened")
        assert calls == [("open", "/dev/test", 7), ("raw", 42, 1), ("close", 42)]
    else:
        with device.open_port("/dev/test") as send:
            assert callable(send)
            assert calls == [
                ("open", "/dev/test", 7), ("raw", 42, 1),
                ("set", 42, 1, [0, 0, 14, 0, 115200, 115200, 0]),
            ]
        assert calls[-1] == ("close", 42)


def test_reports_nonterminal_port(tmp_path, capsys):
    pytest.importorskip("termios")
    source = tmp_path / "input.glow"
    source.write_text("leds 1;", encoding="utf-8")
    assert main([str(source), "--port", str(source)]) == 1
    assert "cannot configure serial port" in capsys.readouterr().err


def test_cli_over_a_pseudo_terminal(tmp_path):
    pty = pytest.importorskip("pty")
    source = tmp_path / "input.glow"
    source.write_text("leds 1; set 0 color #FF0000; on all; wait 60ms; off all;", encoding="utf-8")
    main_script = Path(__file__).resolve().parents[1] / "main.py"
    master, slave = pty.openpty()

    def read_frame():
        frame = bytearray()
        while not frame.endswith(b"\n"):
            assert select([master], [], [], 5)[0], "no frame received"
            frame.extend(os.read(master, 100))
        return bytes(frame)

    try:
        with subprocess.Popen(
            [sys.executable, str(main_script), str(source), "--port", os.ttyname(slave), "--device-leds", "3"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        ) as process:
            black_frame = b"F" + b"000000" * 3 + b"\n"
            assert read_frame() == black_frame
            os.write(master, b"READY\nOK\n")
            assert read_frame() == black_frame
            os.write(master, b"OK\n")
            assert read_frame() == b"FFF0000" + b"000000" * 2 + b"\n"
            before_wait = monotonic()
            os.write(master, b"OK\n")
            assert read_frame() == black_frame
            assert monotonic() - before_wait >= 0.055
            os.write(master, b"OK\n")
            stdout, stderr = process.communicate(timeout=5)
            assert process.returncode == 0, stderr
            assert (stdout, stderr) == (b"", b"")
    finally:
        os.close(slave)
        os.close(master)
