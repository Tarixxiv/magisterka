from __future__ import annotations

import json
import logging
import os
import sys
from datetime import datetime
from pathlib import Path

if __package__:
    from .http_client import NetworkError, load_env
    from .api_client import APIError, UTC, WINDOW, IAQAPIClient, scheduled_windows, utc_now
    from .context_manager import (
        AnythingLLMClient, add_analysis_question, ask_in_conversation,
        ask_in_copy, initialize_conversation, prepare_analysis_context, prepare_forecast_request,
    )
    from .data_preparation import format_for_analysis, prepare_batch
    from .storage import DataStorage
else:
    from http_client import NetworkError, load_env
    from api_client import APIError, UTC, WINDOW, IAQAPIClient, scheduled_windows, utc_now
    from context_manager import (
        AnythingLLMClient, add_analysis_question, ask_in_conversation,
        ask_in_copy, initialize_conversation, prepare_analysis_context, prepare_forecast_request,
    )
    from data_preparation import format_for_analysis, prepare_batch
    from storage import DataStorage

LOGGER = logging.getLogger(__name__)


class InferenceError(RuntimeError):
    pass


def run_cycle(client: IAQAPIClient, storage: DataStorage, end: datetime | None = None, *,
              llm_client: AnythingLLMClient, conversation_file: Path) -> dict:
    if llm_client is None or conversation_file is None:
        raise ValueError("Klient LLM i plik konwersacji są wymagane.")

    # 1. Przygotuj żądanie o dane pomiarowe w oknie t.
    end = end if end is not None else utc_now()
    if end.tzinfo is None or end.utcoffset() is None:
        raise ValueError("Koniec okna musi mieć określoną strefę czasową.")
    end = end.astimezone(UTC)
    request = {"window_start": end - WINDOW, "window_end": end}

    # 2. Wyślij żądanie pobrania pomiarów.
    # 3. Odbierz wsad danych IAQ wraz z metadanymi.
    batch = client.fetch_window(request["window_end"])

    # 4. Sprawdź kompletność i spójność wsadu.
    validation = prepare_batch(batch, site_id=client.site_id, device_id=client.device_id)
    report = {name: validation[name] for name in ("valid", "errors", "warnings", "statistics")}
    log = LOGGER.info if validation["valid"] else LOGGER.warning
    log("Raport walidacji: %s", json.dumps(report, ensure_ascii=False, allow_nan=False))
    analysis_input = format_for_analysis(validation) if validation["valid"] else None

    # 5. Zapisz pomiary wraz z metadanymi w historii pomiarów.
    measurement_id = storage.save_measurements(batch, analysis_input=analysis_input)
    if not validation["valid"]:
        LOGGER.warning("Odrzucono wsad %s: %s błędów walidacji.", measurement_id, len(validation["errors"]))
        return {"status": "rejected", "measurement_id": measurement_id, "analysis_sent": False}

    analysis_id = None
    stage = "przekazanie pomiarów do analizy"
    try:
        # 6. Prześlij pomiary IAQ i metadane dla okna t do analizy.
        context = prepare_analysis_context(measurement_id, analysis_input)

        # 7. Dodaj zapytanie z pomiarami okna t do kontekstu.
        stage = "dodanie zapytania do kontekstu"
        context = add_analysis_question(context)

        # 8. Wyślij żądanie analizy anomalii.
        # 9. Odbierz analizę anomalii dla okna t.
        # 10. Dodaj analizę anomalii do kontekstu (automatycznie w AnythingLLM).
        stage = "zapytanie o analizę"
        analysis = ask_in_conversation(llm_client, conversation_file, context["messages"][-1]["content"])

        # 11. Zapisz analizę w bazie wyników.
        stage = "zapis analizy"
        analysis_id = storage.save_analysis(measurement_id, {
            **analysis["response"], "workspace_slug": analysis["workspace_slug"],
            "thread_slug": analysis["thread_slug"],
        })
        LOGGER.info("Wsad %s: zapisano analizę %s.", measurement_id, analysis_id)

        # 12. Przygotuj zapytanie o prognozę dla okna t+1 na bazie kontekstu.
        stage = "przygotowanie zapytania o prognozę"
        forecast_request = prepare_forecast_request(context)

        # 13. Wyślij żądanie prognozy anomalii.
        # 14. Odbierz prognozę anomalii dla okna t+1.
        stage = "zapytanie o prognozę"
        forecast = ask_in_copy(llm_client, conversation_file, forecast_request["question"])

        # 15. Zapisz prognozę w bazie wyników.
        stage = "zapis prognozy"
        target = forecast_request["target_window"]
        forecast_id = storage.save_forecast(measurement_id, {
            **forecast["response"], "workspace_slug": forecast["workspace_slug"],
            "thread_slug": forecast["thread_slug"], "source_thread_slug": forecast["source_thread_slug"],
        }, target_start=target["start"], target_end=target["end"])
        LOGGER.info("Wsad %s: zapisano prognozę %s dla [%s, %s).",
                    measurement_id, forecast_id, target["start"], target["end"])
    except (NetworkError, OSError, ValueError, TypeError) as error:
        raise InferenceError(
            f"Wsad {measurement_id}; etap: {stage}; zapisana analiza: {analysis_id}. "
            f"{error}. Przebieg zatrzymano bez automatycznego ponawiania zapytania."
        ) from None
    return {"status": "completed", "measurement_id": measurement_id, "analysis_sent": True,
            "analysis_id": analysis_id, "forecast_id": forecast_id, "target_window": target}


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        client = IAQAPIClient()
        storage = DataStorage()
        # 0. Utwórz kontekst konwersacji i dołącz do niego dokumenty referencyjne.
        load_env()
        llm_client = AnythingLLMClient(os.environ.get("ANYTHINGLLM_BASE_URL", "http://localhost:3001"),
                                       os.environ.get("ANYTHINGLLM_API_KEY", ""), timeout=180)
        initialized = initialize_conversation(llm_client)
        conversation_file = Path(initialized["state_file"])
        LOGGER.info("Konwersacja dla całego przebiegu: %s", conversation_file)
        for end in scheduled_windows():
            try:
                outcome = run_cycle(client, storage, end, llm_client=llm_client, conversation_file=conversation_file)
            except APIError as error:
                LOGGER.error("Pobieranie danych nie powiodło się: %s", error)
                continue
            print(json.dumps(outcome, ensure_ascii=False, allow_nan=False), flush=True)
    except KeyboardInterrupt:
        LOGGER.info("Zakończono workflow.")
    except (OSError, ValueError, TypeError, NetworkError, InferenceError, KeyError) as error:
        LOGGER.error("Nie udało się przetworzyć lub zapisać wsadu: %s", error)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
