from __future__ import annotations

import argparse
import calendar
import json
import logging
import math
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

BASE_URL = "https://bostonschoolsiaq.terrabase.com"
SITE_ID = 9638
DEVICE_ID = 10748
PARAMETERS = ("co2", "co", "pm_2_5", "pm_10", "temp", "humidity")
INTERVAL_SECONDS = 300
WINDOW = timedelta(seconds=INTERVAL_SECONDS)
UTC = timezone.utc
LOGGER = logging.getLogger(__name__)


class APIError(RuntimeError):
    pass


def utc_now() -> datetime:
    return datetime.now(UTC)


def iso(value: datetime) -> str:
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def parse_timestamp(value: str) -> datetime:
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return stamp.replace(tzinfo=UTC) if stamp.tzinfo is None else stamp.astimezone(UTC)


def boston_offset(at: datetime) -> int:
    at = at.astimezone(UTC)
    if at.year < 2007:
        raise ValueError("Obsługiwane są daty od 2007 roku.")
    sundays = lambda month: [day for day in range(1, calendar.monthrange(at.year, month)[1] + 1)
                             if datetime(at.year, month, day).weekday() == 6]
    start = datetime(at.year, 3, sundays(3)[1], 7, tzinfo=UTC)
    end = datetime(at.year, 11, sundays(11)[0], 6, tzinfo=UTC)
    return 4 if start <= at < end else 5


def reject_non_json_number(value: str):
    raise ValueError(f"Niedozwolona liczba JSON: {value}")


class IAQAPIClient:
    def __init__(self, *, site_id: int = SITE_ID, device_id: int = DEVICE_ID,
                 base_url: str = BASE_URL, timeout: float = 15):
        if any(type(value) is not int or value <= 0 for value in (site_id, device_id)):
            raise ValueError("Identyfikatory szkoły i czujnika muszą być dodatnimi liczbami całkowitymi.")
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("Timeout musi być dodatni i skończony.")
        self.site_id, self.device_id = site_id, device_id
        self.base_url, self.timeout = base_url.rstrip("/"), timeout

    def _get(self, route: str) -> list:
        request = Request(self.base_url + route, headers={
            "Accept": "application/json", "User-Agent": "iaq-system-presentation/0.1",
        })
        try:
            with urlopen(request, timeout=self.timeout) as response:
                data = json.loads(response.read().decode("utf-8-sig"),
                                  parse_constant=reject_non_json_number)
        except HTTPError as error:
            raise APIError(f"GET {route}: HTTP {error.code}") from None
        except (URLError, TimeoutError, OSError) as error:
            raise APIError(f"GET {route}: brak połączenia ({type(error).__name__})") from None
        except (ValueError, UnicodeError):
            raise APIError(f"GET {route}: niepoprawny JSON") from None
        if not isinstance(data, list):
            raise APIError(f"GET {route}: oczekiwano listy JSON")
        return data

    def _metadata(self, at: datetime) -> dict:
        route = f"/api/v1/Site/Latest/{self.site_id}/{boston_offset(at)}"
        records = [row for row in self._get(route) if isinstance(row, dict)
                   and str(row.get("id")) == str(self.device_id)]
        if not records or any(str(row.get("sid")) != str(self.site_id)
                              or row.get("type") != "indoor" for row in records):
            raise APIError("Nie znaleziono wskazanego czujnika wewnętrznego w wybranej szkole.")
        first = records[0]
        return {
            "site_id": self.site_id, "device_id": self.device_id,
            "sensor_name": first.get("sn"), "room": first.get("rm"), "floor": first.get("fl"),
            "source_route": route,
            "scope": "Bieżące metadane; historyczne jednostki i stan konserwacji nie są potwierdzone.",
            "parameters": {
                row["param"]: {"unit": row.get("unit"), "maintenance": row.get("m"),
                               "timestamp": row.get("ts")}
                for row in records if row.get("param") in PARAMETERS
            },
        }

    def fetch_window(self, end: datetime | None = None) -> dict:
        end = end if end is not None else utc_now()
        if end.tzinfo is None or end.utcoffset() is None:
            raise ValueError("Koniec okna musi mieć określoną strefę czasową.")
        end = end.astimezone(UTC)
        start = end - WINDOW
        requested_at = utc_now()
        metadata = self._metadata(end)
        parameters, errors = {}, {}
        for parameter in PARAMETERS:
            route = f"/api/v1/Device/History/{self.device_id}/{parameter}/1/2/1"
            entry = {"source_route": route, "readings": [], "unparseable_timestamp_rows": []}
            parameters[parameter] = entry
            try:
                rows = self._get(route)
            except APIError as error:
                errors[parameter] = str(error)
                continue
            selected = []
            for row in rows:
                try:
                    stamp = parse_timestamp(row["ts"])
                except (KeyError, TypeError, AttributeError, ValueError, OverflowError):
                    entry["unparseable_timestamp_rows"].append(row)
                    continue
                if start <= stamp < end:
                    selected.append((stamp, row))
            entry["readings"] = [row for _, row in sorted(selected, key=lambda pair: pair[0])]
        return {
            "base_url": self.base_url,
            "window_start": iso(start), "window_end": iso(end),
            "window_boundary": "start inclusive, end exclusive",
            "requested_at": iso(requested_at), "retrieved_at": iso(utc_now()),
            "source_range": "24-hour history, filtered locally to the requested 5-minute window",
            "naive_timestamp_zone": "UTC (convention observed in the previous client)",
            "request_status": "partial" if errors else "ok",
            "metadata": metadata, "parameters": parameters, "errors": errors,
        }


def scheduled_windows(*, now=utc_now, clock=time.monotonic, sleep=time.sleep):
    end, deadline = now().astimezone(UTC), clock()
    while True:
        yield end
        end += WINDOW
        deadline += INTERVAL_SECONDS
        skipped = max(0, int((clock() - deadline) // INTERVAL_SECONDS))
        if skipped:
            LOGGER.warning("Pominięto %s okien po opóźnieniu procesu.", skipped)
            end += skipped * WINDOW
            deadline += skipped * INTERVAL_SECONDS
        while (remaining := deadline - clock()) > 0:
            sleep(min(remaining, 30))


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description='Pobieranie pomiar?w IAQ z API w oknach pi?ciominutowych.')
    parser.add_argument("--once", action="store_true", help="Pobierz jeden wsad i zakończ.")
    parser.add_argument("--site-id", type=int, default=SITE_ID)
    parser.add_argument("--device-id", type=int, default=DEVICE_ID)
    parser.add_argument("--timeout", type=float, default=15, help="Timeout pojedynczego żądania w sekundach.")
    parser.add_argument("--output-dir", type=Path, help="Opcjonalny zapis każdego wsadu do osobnego pliku JSON.")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        client = IAQAPIClient(site_id=args.site_id, device_id=args.device_id, timeout=args.timeout)
    except ValueError as error:
        parser.error(str(error))
    try:
        for end in scheduled_windows():
            try:
                batch = client.fetch_window(end)
            except APIError as error:
                LOGGER.error("Okno %s: %s", iso(end), error)
                if args.once:
                    return 1
                continue
            text = json.dumps(batch, ensure_ascii=False, allow_nan=False)
            if args.output_dir is not None:
                args.output_dir.mkdir(parents=True, exist_ok=True)
                path = args.output_dir / f"batch_{end.strftime('%Y%m%dT%H%M%S%fZ')}.json"
                with path.open("x", encoding="utf-8") as output:
                    output.write(text + "\n")
                LOGGER.info("Zapisano %s", path)
            print(text, flush=True)
            LOGGER.info("Okno %s — %s: %s rekordów, status żądań: %s", batch["window_start"],
                        batch["window_end"], sum(len(item["readings"]) for item in batch["parameters"].values()),
                        batch["request_status"])
            if args.once:
                return 1 if batch["errors"] else 0
    except KeyboardInterrupt:
        LOGGER.info("Zakończono pobieranie.")
    except OSError as error:
        LOGGER.error("Nie można zapisać lub przekazać wsadu: %s", error)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
