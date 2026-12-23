from __future__ import annotations

import argparse
import json
import math
import re
import sys
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

if __package__:
    from .api_client import DEVICE_ID, PARAMETERS, SITE_ID, WINDOW, iso, reject_non_json_number
else:
    from api_client import DEVICE_ID, PARAMETERS, SITE_ID, WINDOW, iso, reject_non_json_number

UTC = timezone.utc
TIMESTAMP = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?\Z")
UNITS = {
    "co2": {"ppm"}, "co": {"ppm"},
    "pm_2_5": {"ug/m3", "mg/m3"}, "pm_10": {"ug/m3", "mg/m3"},
    "temp": {"f", "degf", "fahrenheit", "c", "degc", "celsius"},
    "humidity": {"%", "%rh", "rh%", "percent"},
}


def _timestamp(value, *, naive_utc: bool = False) -> datetime:
    if not isinstance(value, str) or not TIMESTAMP.fullmatch(value):
        raise ValueError("Oczekiwano znacznika ISO 8601 z datą, godziną, minutą i sekundą.")
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        if not naive_utc:
            raise ValueError("Znacznik musi zawierać strefę czasową.")
        stamp = stamp.replace(tzinfo=UTC)
    return stamp.astimezone(UTC)


def _unit(value) -> str:
    if not isinstance(value, str):
        return ""
    unit = (value.strip().casefold().replace("μ", "u").replace("µ", "u")
            .replace("³", "3").replace("^", "").replace("°", "").replace(" ", ""))
    return {"degf": "f", "fahrenheit": "f", "degc": "c", "celsius": "c",
            "%rh": "%", "rh%": "%", "percent": "%"}.get(unit, unit)


def prepare_batch(batch, *, site_id: int = SITE_ID, device_id: int = DEVICE_ID) -> dict:
    if any(type(value) is not int or value <= 0 for value in (site_id, device_id)):
        raise ValueError("Oczekiwane identyfikatory muszą być dodatnimi liczbami całkowitymi.")
    errors, warnings = [], []
    statistics = {param: {"received": 0, "prepared": 0, "duplicates_removed": 0}
                  for param in PARAMETERS}

    def issue(target, code, path, message):
        target.append({"code": code, "path": path, "message": message})

    def result(prepared=None):
        return {"valid": not errors, "errors": errors, "warnings": warnings,
                "statistics": statistics, "prepared_batch": prepared if not errors else None}

    if not isinstance(batch, dict):
        issue(errors, "invalid_batch", "$", "Wsad musi być obiektem JSON.")
        return result()

    try:
        source = urlsplit(batch.get("base_url"))
        if source.scheme != "https" or not source.hostname:
            raise ValueError
    except (TypeError, ValueError, AttributeError):
        issue(errors, "invalid_source_url", "base_url", "Oczekiwano adresu HTTPS źródła danych.")
    if not isinstance(batch.get("source_range"), str) or not batch["source_range"].strip():
        issue(errors, "missing_source_range", "source_range", "Brak informacji o zakresie historii źródłowej.")

    times = {}
    for name in ("window_start", "window_end", "requested_at", "retrieved_at"):
        try:
            times[name] = _timestamp(batch.get(name))
        except (ValueError, OverflowError) as error:
            issue(errors, "invalid_timestamp", name, str(error))
    start, end = times.get("window_start"), times.get("window_end")
    if start is not None and end is not None and end - start != WINDOW:
        issue(errors, "invalid_window", "window_end", "Wsad musi obejmować dokładnie 5 minut.")
    requested, retrieved = times.get("requested_at"), times.get("retrieved_at")
    if requested is not None and retrieved is not None and requested > retrieved:
        issue(errors, "invalid_retrieval_order", "retrieved_at", "Odbiór poprzedza rozpoczęcie pobierania.")
    if end is not None and retrieved is not None and end > retrieved:
        issue(errors, "future_window", "window_end", "Okno pomiarów kończy się po pobraniu danych.")
    if batch.get("window_boundary") != "start inclusive, end exclusive":
        issue(errors, "invalid_window_boundary", "window_boundary", "Oczekiwano okna [początek, koniec).")
    zone = batch.get("naive_timestamp_zone")
    naive_utc = isinstance(zone, str) and (zone == "UTC" or zone.startswith("UTC ("))
    if not naive_utc:
        issue(errors, "unknown_timestamp_zone", "naive_timestamp_zone",
              "Brak potwierdzenia konwencji UTC dla znaczników źródłowych bez strefy.")

    source_errors = batch.get("errors")
    if not isinstance(source_errors, dict):
        issue(errors, "invalid_source_errors", "errors", "Oczekiwano obiektu z błędami pobierania.")
    else:
        for parameter, message in source_errors.items():
            issue(errors, "source_fetch_failed", f"errors.{parameter}", str(message))
    status = batch.get("request_status")
    if status not in ("ok", "partial") or (status == "partial" and not source_errors):
        issue(errors, "invalid_request_status", "request_status", "Nieznany lub niespójny status pobrania.")
    elif status == "ok" and source_errors:
        issue(errors, "inconsistent_request_status", "request_status", "Status ok przy nieudanych żądaniach.")

    metadata = batch.get("metadata")
    if not isinstance(metadata, dict):
        issue(errors, "invalid_metadata", "metadata", "Brak metadanych czujnika.")
        metadata = {}
    for name, expected in (("site_id", site_id), ("device_id", device_id)):
        actual = metadata.get(name)
        if type(actual) is not int or actual != expected:
            issue(errors, "sensor_identity_mismatch", f"metadata.{name}", f"Oczekiwano identyfikatora {expected}.")
    for name in ("sensor_name", "room", "floor", "scope"):
        value = metadata.get(name)
        if not isinstance(value, str) or not value.strip():
            issue(errors, "missing_sensor_metadata", f"metadata.{name}", "Oczekiwano niepustego tekstu.")
    parameter_metadata = metadata.get("parameters")
    if not isinstance(parameter_metadata, dict):
        issue(errors, "invalid_parameter_metadata", "metadata.parameters", "Brak metadanych parametrów.")
        parameter_metadata = {}
    parameters = batch.get("parameters")
    if not isinstance(parameters, dict):
        issue(errors, "invalid_parameters", "parameters", "Brak obiektu z historią parametrów.")
        parameters = {}
    for name in parameters:
        if name not in PARAMETERS:
            issue(errors, "unexpected_parameter", f"parameters.{name}", "Nieobsługiwany parametr pomiarowy.")

    prepared_parameters = {}
    for parameter in PARAMETERS:
        path = f"parameters.{parameter}"
        meta = parameter_metadata.get(parameter)
        if not isinstance(meta, dict):
            issue(errors, "missing_parameter_metadata", f"metadata.parameters.{parameter}", "Brak metadanych parametru.")
            meta = {}
        unit = meta.get("unit")
        if _unit(unit) not in UNITS[parameter]:
            issue(errors, "invalid_unit", f"metadata.parameters.{parameter}.unit", "Brak lub nieobsługiwana jednostka.")
        if meta.get("maintenance") is True:
            issue(warnings, "current_maintenance", f"metadata.parameters.{parameter}.maintenance",
                  "Bieżąca flaga konserwacji; stan historyczny nie jest potwierdzony.")
        elif type(meta.get("maintenance")) is not bool:
            issue(warnings, "unknown_maintenance", f"metadata.parameters.{parameter}.maintenance",
                  "Brak jednoznacznej bieżącej flagi konserwacji.")
        try:
            _timestamp(meta.get("timestamp"), naive_utc=naive_utc)
        except (ValueError, OverflowError) as error:
            issue(errors, "invalid_metadata_timestamp", f"metadata.parameters.{parameter}.timestamp", str(error))

        entry = parameters.get(parameter)
        if not isinstance(entry, dict):
            issue(errors, "missing_parameter", path, "Brak historii wymaganego parametru.")
            continue
        route = f"/api/v1/Device/History/{device_id}/{parameter}/1/2/1"
        if entry.get("source_route") != route:
            issue(errors, "history_route_mismatch", path + ".source_route", "Trasa źródłowa nie odpowiada czujnikowi i parametrowi.")
        unreadable = entry.get("unparseable_timestamp_rows")
        if not isinstance(unreadable, list):
            issue(errors, "invalid_unparseable_rows", path + ".unparseable_timestamp_rows", "Oczekiwano listy.")
        elif unreadable:
            issue(errors, "unparseable_source_timestamps", path + ".unparseable_timestamp_rows",
                  f"Rekordy bez poprawnego czasu: {len(unreadable)}. Nie można ustalić, czy należą do okna.")
        rows = entry.get("readings")
        if not isinstance(rows, list):
            issue(errors, "invalid_readings", path + ".readings", "Oczekiwano listy pomiarów.")
            continue
        statistics[parameter]["received"] = len(rows)
        if not rows:
            issue(errors, "missing_readings", path + ".readings", "Brak pomiarów parametru w zadanym oknie.")
        by_time = {}
        for index, row in enumerate(rows):
            row_path = f"{path}.readings[{index}]"
            if not isinstance(row, dict):
                issue(errors, "invalid_reading", row_path, "Pomiar musi być obiektem JSON.")
                continue
            try:
                stamp = _timestamp(row.get("ts"), naive_utc=naive_utc)
            except (ValueError, OverflowError) as error:
                issue(errors, "invalid_reading_timestamp", row_path + ".ts", str(error))
                continue
            if start is None or end is None:
                continue
            if not start <= stamp < end:
                issue(errors, "reading_outside_window", row_path + ".ts", "Pomiar poza oknem [początek, koniec).")
                continue
            value = row.get("val")
            if type(value) not in (int, float) or (isinstance(value, float) and not math.isfinite(value)):
                issue(errors, "invalid_value", row_path + ".val", "Oczekiwano skończonej liczby JSON, bez konwersji tekstu lub bool.")
                continue
            mismatched = False
            for key, expected in (("id", device_id), ("sid", site_id), ("param", parameter)):
                if key in row and (type(row[key]) is not type(expected) or row[key] != expected):
                    issue(errors, "reading_metadata_mismatch", row_path + "." + key, "Pomiar nie zgadza się z metadanymi wsadu.")
                    mismatched = True
            if "unit" in row and _unit(row["unit"]) != _unit(unit):
                issue(errors, "reading_unit_mismatch", row_path + ".unit", "Jednostka pomiaru różni się od jednostki w metadanych.")
                mismatched = True
            if mismatched:
                continue
            comparable = {key: item for key, item in row.items() if key != "ts"}
            if stamp in by_time:
                if by_time[stamp]["comparable"] == comparable:
                    statistics[parameter]["duplicates_removed"] += 1
                    issue(warnings, "duplicate_reading", row_path, "Scalono powtórzony pomiar o tym samym czasie i treści.")
                else:
                    issue(errors, "conflicting_readings", row_path, "Różne rekordy dla tego samego parametru i czasu.")
                continue
            by_time[stamp] = {"comparable": comparable, "reading": {
                "timestamp": iso(stamp), "value": value, "raw": deepcopy(row),
            }}
        prepared = [item["reading"] for _, item in sorted(by_time.items())]
        statistics[parameter]["prepared"] = len(prepared)
        prepared_parameters[parameter] = {"unit": unit, "source_route": entry.get("source_route"),
                                          "readings": prepared}

    if errors:
        return result()
    try:
        json.dumps(batch, allow_nan=False)
    except (ValueError, TypeError, OverflowError):
        issue(errors, "invalid_json_content", "$", "Wsad zawiera dane niezgodne z formatem JSON, np. nieskończoną liczbę.")
        return result()
    return result({
        "window_start": iso(start), "window_end": iso(end),
        "window_boundary": batch["window_boundary"],
        "requested_at": iso(requested), "retrieved_at": iso(retrieved),
        "base_url": batch.get("base_url"), "source_range": batch.get("source_range"),
        "naive_timestamp_zone": batch["naive_timestamp_zone"],
        "metadata": deepcopy(metadata), "parameters": prepared_parameters,
    })


def _invalid_json(message: str) -> dict:
    return {"valid": False, "errors": [{"code": "invalid_json", "path": "$", "message": message}],
            "warnings": [], "statistics": {}, "prepared_batch": None}


def format_for_analysis(validation: dict) -> dict:
    if validation.get("valid") is not True or not isinstance(validation.get("prepared_batch"), dict):
        raise ValueError("Do formatowania wymagany jest poprawny wsad.")
    batch = validation["prepared_batch"]
    metadata = batch["metadata"]
    return {
        "window_start": batch["window_start"], "window_end": batch["window_end"],
        "window_boundary": batch["window_boundary"],
        "metadata": {name: deepcopy(metadata[name]) for name in
                     ("site_id", "device_id", "sensor_name", "room", "floor", "scope")},
        "parameters": {
            parameter: {"unit": entry["unit"], "readings": [
                {"timestamp": row["timestamp"], "value": row["value"]} for row in entry["readings"]
            ]} for parameter, entry in batch["parameters"].items()
        },
    }


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8-sig")
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, help="Pojedynczy plik JSON; domyślnie strumień JSONL ze stdin.")
    parser.add_argument("--site-id", type=int, default=SITE_ID)
    parser.add_argument("--device-id", type=int, default=DEVICE_ID)
    args = parser.parse_args(argv)
    if any(value <= 0 for value in (args.site_id, args.device_id)):
        parser.error("Identyfikatory muszą być dodatnie.")

    def process(text):
        try:
            data = json.loads(text, parse_constant=reject_non_json_number)
        except (ValueError, UnicodeError) as error:
            report = _invalid_json(str(error))
        else:
            report = prepare_batch(data, site_id=args.site_id, device_id=args.device_id)
        print(json.dumps(report, ensure_ascii=False, allow_nan=False), flush=True)
        return report["valid"]

    try:
        if args.input is not None:
            return 0 if process(args.input.read_text(encoding="utf-8-sig")) else 1
        valid, received = True, False
        for line in sys.stdin:
            if line.strip():
                received = True
                valid = process(line) and valid
        if not received:
            report = _invalid_json("Nie otrzymano żadnego wsadu.")
            report["errors"][0]["code"] = "empty_input"
            print(json.dumps(report, ensure_ascii=False), flush=True)
            return 1
        return 0 if valid else 1
    except (OSError, UnicodeError) as error:
        print(f"Nie można odczytać lub przekazać danych: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
