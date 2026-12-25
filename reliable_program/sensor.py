import socket
from dataclasses import dataclass
from struct import Struct
from threading import Event
from time import monotonic
from collections.abc import Callable


HOSTS = ("95.163.237.76", "84.237.21.36")
ACCESS_KEY = b"isu_pt"
ACCESS_REPLY = b"granted"
REQUEST = b"get"
CONNECT_TIMEOUT = 1.5
IO_TIMEOUT = 3.0
RETRY_DELAY = 0.1


@dataclass(frozen=True)
class Sensor:
    name: str
    port: int
    payload: Struct
    filename: str
    columns: tuple[str, ...]


SENSORS = (
    Sensor("server1", 5123, Struct(">Qfh"), "temp_pressure.csv",
           ("timestamp_us", "temperature", "pressure")),
    Sensor("server2", 5124, Struct(">Qiii"), "accel.csv",
           ("timestamp_us", "x", "y", "z")),
)

Measurement = tuple[int | float, ...]


def decode_packet(packet: bytes, sensor: Sensor) -> Measurement | None:
    if len(packet) != sensor.payload.size + 1:
        return None
    if sum(packet[:-1]) % 256 != packet[-1]:
        return None
    return sensor.payload.unpack_from(packet)


def read_exact(connection: socket.socket, size: int, deadline: float) -> bytes:
    data = bytearray()
    while len(data) < size:
        remaining = deadline - monotonic()
        if remaining <= 0:
            break
        connection.settimeout(remaining)
        try:
            chunk = connection.recv(size - len(data))
        except OSError:
            break
        if not chunk:
            break
        data.extend(chunk)
    return bytes(data)


def exchange(connection: socket.socket, request: bytes, size: int, deadline: float) -> bytes:
    deadline = min(deadline, monotonic() + IO_TIMEOUT)
    remaining = deadline - monotonic()
    if remaining <= 0:
        return b""
    connection.settimeout(remaining)
    connection.sendall(request)
    return read_exact(connection, size, deadline)


def poll(
    sensor: Sensor, hosts: tuple[str, ...], deadline: float, stop: Event,
    handle_packet: Callable[[bytes], None],
) -> None:
    preferred = 0
    packet_size = sensor.payload.size + 1
    while not stop.is_set() and monotonic() < deadline:
        for offset in range(len(hosts)):
            index = (preferred + offset) % len(hosts)
            host = hosts[index]
            remaining = deadline - monotonic()
            if stop.is_set() or remaining <= 0:
                return
            try:
                connection = socket.create_connection((host, sensor.port), min(CONNECT_TIMEOUT, remaining))
            except OSError:
                continue
            with connection:
                try:
                    reply = exchange(connection, ACCESS_KEY, len(ACCESS_REPLY), deadline)
                except OSError:
                    continue
                if reply != ACCESS_REPLY:
                    continue
                preferred = index
                while not stop.is_set() and monotonic() < deadline:
                    try:
                        packet = exchange(connection, REQUEST, packet_size, deadline)
                    except OSError:
                        break
                    if packet:
                        handle_packet(packet)
                    if decode_packet(packet, sensor) is None:
                        break
            break
        stop.wait(max(0, min(RETRY_DELAY, deadline - monotonic())))
