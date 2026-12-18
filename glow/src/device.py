from collections.abc import Callable, Iterator
from contextlib import contextmanager
import os
from select import select
from time import monotonic, sleep

from .interpreter import BLACK, Led


DEFAULT_DEVICE_LEDS = 8
SERIAL_TIMEOUT = 1.0
STARTUP_TIMEOUT = 2.5


class DeviceError(Exception):
    pass


class DeviceOutput:
    def __init__(self, send: Callable[[bytes], None], capacity: int):
        self._send = send
        self._capacity = capacity

    def show(self, time_ms: int, leds: list[Led], indices: range) -> None:
        colors = b"".join(led.effective_color() for led in leds)
        colors += BLACK * (self._capacity - len(leds))
        self._send(b"F" + colors.hex().upper().encode("ascii") + b"\n")

    def wait(self, milliseconds: int) -> None:
        sleep(milliseconds / 1000)


@contextmanager
def open_port(path: str) -> Iterator[Callable[[bytes], None]]:
    try:
        import termios
        import tty
    except ImportError:
        raise DeviceError("serial device mode requires a Linux terminal") from None

    fd = os.open(path, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    try:
        try:
            tty.setraw(fd, termios.TCSANOW)
            attrs = termios.tcgetattr(fd)
            attrs[2] = termios.CS8 | termios.CLOCAL | termios.CREAD
            attrs[4] = attrs[5] = termios.B115200
            termios.tcsetattr(fd, termios.TCSANOW, attrs)
        except termios.error as error:
            raise DeviceError(f"cannot configure serial port: {error}") from None
        yield SerialPort(fd, wait_for_ready=True).send
    finally:
        os.close(fd)


class SerialPort:
    def __init__(self, fd: int, wait_for_ready: bool = False):
        self._fd = fd
        self._wait_for_ready = wait_for_ready

    def send(self, frame: bytes) -> None:
        if self._wait_for_ready:
            response = self._read_response(monotonic() + STARTUP_TIMEOUT)
            if response not in (None, b"", b"READY"):
                raise DeviceError(f"unexpected device response {response!r}")
            self._wait_for_ready = False

        remaining_frame = memoryview(frame)
        deadline = monotonic() + SERIAL_TIMEOUT
        while remaining_frame:
            timeout = deadline - monotonic()
            if timeout <= 0 or not select([], [self._fd], [], timeout)[1]:
                raise DeviceError("timeout while writing a frame")
            written = os.write(self._fd, remaining_frame)
            remaining_frame = remaining_frame[written:]
        self._expect_acknowledgement()

    def _read_response(self, deadline: float) -> bytes | None:
        reply = bytearray()
        while True:
            timeout = deadline - monotonic()
            if timeout <= 0 or not select([self._fd], [], [], timeout)[0]:
                if reply:
                    raise DeviceError("timeout waiting for a device response")
                return None
            char = os.read(self._fd, 1)
            if not char:
                raise DeviceError("device disconnected")
            if char == b"\n":
                return bytes(reply.removesuffix(b"\r"))
            reply.extend(char)
            if len(reply) > len(b"READY\r"):
                raise DeviceError("invalid device response")

    def _expect_acknowledgement(self) -> None:
        deadline = monotonic() + SERIAL_TIMEOUT
        while True:
            response = self._read_response(deadline)
            if response is None:
                raise DeviceError("timeout waiting for a device response")
            if response == b"OK":
                return
            if response == b"ERR":
                raise DeviceError("device rejected the frame")
            if response != b"READY":
                raise DeviceError(f"unexpected device response {response!r}")
