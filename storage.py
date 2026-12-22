from __future__ import annotations

import argparse
import json
import os
import re
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parent / "data" / "storage"
DOCUMENT_ID = re.compile(r"[0-9a-f]{32}\Z")


def _timestamp(value: str) -> datetime:
    if not isinstance(value, str):
        raise ValueError("Oczekiwano znacznika czasu z określoną strefą.")
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.tzinfo is None or stamp.utcoffset() is None:
        raise ValueError("Znacznik czasu musi zawierać strefę.")
    return stamp.astimezone(timezone.utc)


def _iso(stamp: datetime) -> str:
    return stamp.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


class DocumentStore:

    def __init__(self, directory: Path | str):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)

    def save(self, data: dict) -> str:
        if not isinstance(data, dict):
            raise ValueError("Dokument musi być obiektem JSON.")
        if "id" in data or "created_at" in data:
            raise ValueError("Pola id i created_at są nadawane przez magazyn.")
        document_id = uuid.uuid4().hex
        document = {"id": document_id, "created_at": _iso(datetime.now(timezone.utc)), **data}
        text = json.dumps(document, ensure_ascii=False, allow_nan=False, indent=2) + "\n"
        target = self.directory / f"{document_id}.json"
        temporary = self.directory / f"{document_id}.tmp"
        if target.exists():
            raise FileExistsError(f"Dokument {document_id} już istnieje.")
        with temporary.open("x", encoding="utf-8") as output:
            try:
                output.write(text)
                output.flush()
                os.fsync(output.fileno())
            except BaseException:
                output.close()
                temporary.unlink(missing_ok=True)
                raise
        try:
            if target.exists():
                raise FileExistsError(f"Dokument {document_id} już istnieje.")
            os.replace(temporary, target)
        finally:
            temporary.unlink(missing_ok=True)
        return document_id

    def get(self, document_id: str) -> dict:
        if not isinstance(document_id, str) or not DOCUMENT_ID.fullmatch(document_id):
            raise ValueError("Niepoprawny identyfikator dokumentu.")
        path = self.directory / f"{document_id}.json"
        document = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(document, dict) or document.get("id") != document_id:
            raise ValueError(f"Niespójny dokument w pliku {path.name}.")
        _timestamp(document.get("created_at"))
        json.dumps(document, allow_nan=False)
        return document

    def list(self, **filters) -> list[dict]:
        documents = [self.get(path.stem) for path in self.directory.glob("*.json")]
        matching = [doc for doc in documents if all(doc.get(key) == value for key, value in filters.items())]
        return sorted(matching, key=lambda doc: (_timestamp(doc["created_at"]), doc["id"]))


class DataStorage:
    def __init__(self, root: Path | str = DEFAULT_ROOT):
        root = Path(root)
        self.measurements = DocumentStore(root / "measurements")
        self.results = DocumentStore(root / "results")

    def save_measurements(self, batch: dict, *, analysis_input: dict | None = None) -> str:
        if not isinstance(batch, dict):
            raise ValueError("Wsad pomiarów musi być obiektem JSON.")
        if analysis_input is not None and not isinstance(analysis_input, dict):
            raise ValueError("Dane do analizy muszą być obiektem JSON.")
        document = {"batch": batch}
        if analysis_input is not None:
            document["analysis_input"] = analysis_input
        return self.measurements.save(document)

    def _save_result(self, kind: str, measurement_id: str, response: str | dict,
                     model: str | None, **details) -> str:
        if not isinstance(response, (str, dict)) or (isinstance(response, str) and not response.strip()):
            raise ValueError("Odpowiedź musi być niepustym tekstem lub obiektem JSON.")
        if model is not None and (not isinstance(model, str) or not model.strip()):
            raise ValueError("Nazwa modelu musi być niepustym tekstem albo None.")
        measurement = self.measurements.get(measurement_id)
        if not isinstance(measurement.get("batch"), dict):
            raise ValueError("Wskazany dokument nie zawiera wsadu pomiarów.")
        return self.results.save({"kind": kind, "measurement_id": measurement_id,
                                  "model": model, "response": response, **details})

    def save_analysis(self, measurement_id: str, response: str | dict,
                      *, model: str | None = None) -> str:
        return self._save_result("analysis", measurement_id, response, model)

    def save_forecast(self, measurement_id: str, response: str | dict,
                      *, target_start: str, target_end: str, model: str | None = None) -> str:
        start, end = _timestamp(target_start), _timestamp(target_end)
        if start >= end:
            raise ValueError("Koniec okresu prognozy musi być późniejszy niż początek.")
        return self._save_result("forecast", measurement_id, response, model,
                                 target_window={"start": _iso(start), "end": _iso(end)})


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Odczyt plikowych magazynów dokumentów IAQ.")
    parser.add_argument("collection", choices=("measurements", "results"))
    parser.add_argument("--id", dest="document_id", help="Odczytaj jeden dokument zamiast listy.")
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--kind", choices=("analysis", "forecast"), help="Filtr listy wyników.")
    parser.add_argument("--measurement-id", help="Filtr wyników dla konkretnego wsadu.")
    args = parser.parse_args(argv)
    if args.collection == "measurements" and (args.kind or args.measurement_id):
        parser.error("Filtry kind i measurement-id dotyczą magazynu results.")
    if args.document_id and (args.kind or args.measurement_id):
        parser.error("Wybierz odczyt po id albo filtrowanie listy.")
    try:
        store = getattr(DataStorage(args.root), args.collection)
        filters = {name: value for name, value in (("kind", args.kind), ("measurement_id", args.measurement_id))
                   if value is not None}
        data = store.get(args.document_id) if args.document_id else store.list(**filters)
        print(json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2))
    except (OSError, ValueError, TypeError) as error:
        print(f"Nie można odczytać magazynu: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
