from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

if __package__:
    from .http_client import NetworkError, load_env
    from .context_manager import AnythingLLMClient, ask_in_conversation, ask_in_copy
else:
    from http_client import NetworkError, load_env
    from context_manager import AnythingLLMClient, ask_in_conversation, ask_in_copy


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Zapytaj AnythingLLM w konwersacji IAQ.")
    parser.add_argument("--conversation", type=Path, required=True, help="Plik stanu z inicjalizacji.")
    parser.add_argument("--mode", choices=("main", "branch"), required=True,
                        help="main: dopisz do głównej historii; branch: zapytaj w jej osobnej kopii.")
    question = parser.add_mutually_exclusive_group(required=True)
    question.add_argument("--message", help="Treść zapytania.")
    question.add_argument("--message-file", type=Path, help="Plik UTF-8 z zapytaniem.")
    parser.add_argument("--timeout", type=float, default=180)
    args = parser.parse_args(argv)
    load_env()
    try:
        client = AnythingLLMClient(os.environ.get("ANYTHINGLLM_BASE_URL", "http://localhost:3001"),
                                   os.environ.get("ANYTHINGLLM_API_KEY", ""), timeout=args.timeout)
        message = args.message_file.read_text(encoding="utf-8-sig") if args.message_file else args.message
        ask = ask_in_conversation if args.mode == "main" else ask_in_copy
        result = ask(client, args.conversation, message)
        print(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2))
    except (OSError, ValueError, NetworkError) as error:
        print(f"Zapytanie nie zostało poprawnie zakończone: {error}", file=sys.stderr)
        print("Nie ponawiaj go automatycznie: po błędzie transmisji odpowiedź mogła zostać zapisana w AnythingLLM.",
              file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
