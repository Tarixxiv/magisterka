from __future__ import annotations

import json
import os
import time
import uuid
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parent


def load_env(path: Path | None = None) -> None:
    path = path or (ROOT / ".env" if (ROOT / ".env").exists() else ROOT.parent / ".env")
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        os.environ.setdefault(key.strip(), value)


class NetworkError(RuntimeError):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


class Http:

    def __init__(self, base: str, key: str = "", timeout: int = 90, *,
                 headers: dict[str, str] | None = None, error_details: bool = False):
        self.base = base.rstrip("/")
        self.key = key
        self.timeout = timeout
        self.headers = dict(headers or {})
        self.error_details = error_details

    def _error_detail(self, error):
        if not self.error_details:
            return ""
        try:
            data = json.loads(error.read(8192).decode("utf-8-sig"))
            detail = data.get("error") if isinstance(data, dict) else None
            if isinstance(detail, dict):
                detail = detail.get("message")
            if not isinstance(detail, str):
                return ""
            secrets = [self.key] + [value for name, value in self.headers.items()
                                    if name.lower() in ("authorization", "x-api-key")]
            for secret in secrets:
                if secret:
                    detail = detail.replace(secret, "[redacted]")
            return ": " + detail[:2500]
        except (ValueError, UnicodeError, OSError):
            return ""

    def request(self, method: str, route: str, payload=None, *, upload: Path | None = None):
        headers = {"Accept": "application/json", "User-Agent": "bps-iaq-research/0.1"}
        headers.update(self.headers)
        if self.key:
            headers["Authorization"] = f"Bearer {self.key}"
        body = None
        if upload is not None:
            boundary = "iaq-" + uuid.uuid4().hex
            filename = upload.name.replace('"', "").replace("\r", "").replace("\n", "")
            prefix = (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
                "Content-Type: text/plain\r\n\r\n"
            ).encode()
            body = prefix + upload.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
            headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
        elif payload is not None:
            body = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode()
            headers["Content-Type"] = "application/json"
        attempts = 3 if method == "GET" else 1
        for attempt in range(attempts):
            try:
                with urlopen(Request(self.base + route, data=body, headers=headers, method=method),
                             timeout=self.timeout) as response:
                    raw = response.read()
                    return json.loads(raw.decode("utf-8-sig")) if raw else {}
            except HTTPError as exc:
                if method == "GET" and exc.code in (429, 500, 502, 503, 504) and attempt + 1 < attempts:
                    time.sleep(2 ** attempt)
                    continue
                detail = self._error_detail(exc)
                raise NetworkError(f"{method} {route}: HTTP {exc.code}{detail}", exc.code) from None
            except (URLError, TimeoutError, OSError) as exc:
                if method == "GET" and attempt + 1 < attempts:
                    time.sleep(2 ** attempt)
                    continue
                raise NetworkError(f"{method} {route}: network unavailable ({type(exc).__name__})") from None
            except (ValueError, UnicodeError):
                raise NetworkError(f"{method} {route}: response was not valid JSON") from None
