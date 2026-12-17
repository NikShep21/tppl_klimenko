from collections.abc import Callable, Iterator
from contextlib import contextmanager
import os
from select import select
from time import monotonic, sleep

from .interpreter import BLACK, Led


DEFAULT_DEVICE_LEDS = 8
SERIAL_TIMEOUT = 1.0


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
        yield SerialPort(fd).send
    finally:
        os.close(fd)


class SerialPort:
    def __init__(self, fd: int):
        self._fd = fd

    def send(self, frame: bytes) -> None:
        remaining_frame = memoryview(frame)
        deadline = monotonic() + SERIAL_TIMEOUT
        while remaining_frame:
            timeout = deadline - monotonic()
            if timeout <= 0 or not select([], [self._fd], [], timeout)[1]:
                raise DeviceError("timeout while writing a frame")
            written = os.write(self._fd, remaining_frame)
            remaining_frame = remaining_frame[written:]
        self._expect_acknowledgement()

    def _expect_acknowledgement(self) -> None:
        deadline = monotonic() + SERIAL_TIMEOUT
        reply = bytearray()
        while True:
            timeout = deadline - monotonic()
            if timeout <= 0 or not select([self._fd], [], [], timeout)[0]:
                raise DeviceError("timeout waiting for a device response")
            char = os.read(self._fd, 1)
            if not char:
                raise DeviceError("device disconnected")
            if char != b"\n":
                reply.extend(char)
                if len(reply) > len(b"READY\r"):
                    raise DeviceError("invalid device response")
                continue

            response = reply.removesuffix(b"\r")
            reply.clear()
            if response == b"OK":
                return
            if response == b"ERR":
                raise DeviceError("device rejected the frame")
            if response != b"READY":
                raise DeviceError(f"unexpected device response {bytes(response)!r}")
