import argparse
from concurrent.futures import ThreadPoolExecutor, wait
from contextlib import ExitStack
import csv
import math
from pathlib import Path
import sys
from threading import Event, Lock
from time import monotonic
from typing import TextIO


if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from reliable_program.sensor import HOSTS, SENSORS, Sensor, decode_packet, poll


CONNECTIONS_PER_SENSOR = 4
PROGRESS_INTERVAL = 5.0


class CsvResults:
    def __init__(self, sensor: Sensor, file: TextIO):
        self.sensor = sensor
        self.received = 0
        self.valid = 0
        self.saved = 0
        self._file = file
        self._writer = csv.writer(file)
        self._writer.writerow(sensor.columns)
        file.flush()
        self._seen: set[tuple[int | float | str, ...]] = set()
        self._lock = Lock()

    def record(self, packet: bytes) -> None:
        measurement = decode_packet(packet, self.sensor)
        with self._lock:
            self.received += 1
            if measurement is None:
                return
            self.valid += 1
            key = tuple("nan" if isinstance(value, float) and math.isnan(value) else value
                        for value in measurement)
            if key in self._seen:
                return
            self._writer.writerow(measurement)
            self._file.flush()
            self._seen.add(key)
            self.saved += 1

    def summary(self) -> str:
        with self._lock:
            percent = 100 * self.valid / self.received if self.received else 0
            return (f"{self.sensor.name}: received={self.received}, "
                    f"valid={self.valid} ({percent:.1f}%), saved={self.saved}")


def collect(
    duration: float, sensors: tuple[Sensor, ...] = SENSORS, hosts: tuple[str, ...] = HOSTS,
) -> list[CsvResults]:
    stop = Event()
    with ExitStack() as stack:
        results = []
        for sensor in sensors:
            file = stack.enter_context(open(sensor.filename, "w", encoding="utf-8", newline=""))
            results.append(CsvResults(sensor, file))

        with ThreadPoolExecutor(max_workers=len(results) * CONNECTIONS_PER_SENSOR) as pool:
            deadline = monotonic() + duration
            workers = [
                pool.submit(poll, result.sensor, hosts, deadline, stop, result.record)
                for result in results
                for _ in range(CONNECTIONS_PER_SENSOR)
            ]
            try:
                pending = set(workers)
                while pending:
                    completed, pending = wait(pending, timeout=PROGRESS_INTERVAL)
                    for worker in completed:
                        worker.result()
                    if pending:
                        for result in results:
                            print(result.summary(), flush=True)
            except KeyboardInterrupt:
                print("Остановка сбора...", flush=True)
            finally:
                stop.set()
            for worker in workers:
                worker.result()
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Сбор показаний двух сетевых датчиков.")
    parser.add_argument("--duration", type=float, default=60, help="время сбора в секундах")
    args = parser.parse_args(argv)
    if not math.isfinite(args.duration) or args.duration <= 0:
        parser.error("--duration должна быть положительным конечным числом")

    print(f"Сбор запущен на {args.duration:g} с", flush=True)
    try:
        results = collect(args.duration)
    except OSError as error:
        print(f"Ошибка записи CSV: {error}", file=sys.stderr)
        return 1
    print("Сбор завершён.", flush=True)
    for result in results:
        print(result.summary(), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
