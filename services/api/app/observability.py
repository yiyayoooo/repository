import json
import logging
import math
import re
import threading
import uuid
from collections import deque
from contextvars import ContextVar
from datetime import datetime, timezone

REQUEST_ID_HEADER = "X-Request-ID"
MAX_SAMPLES = 512
_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")

logger = logging.getLogger("yiyayo.api")
request_id_ctx: ContextVar[str | None] = ContextVar("request_id", default=None)

_lock = threading.Lock()
_providers: dict[str, dict] = {}


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for key in ("request_id", "user_id", "method", "path", "status", "latency_ms"):
            value = getattr(record, key, None)
            if value is None and key == "request_id":
                value = request_id_ctx.get()
            if value is not None:
                payload[key] = value
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False, default=str)


def setup_logging() -> None:
    if any(isinstance(handler.formatter, JsonFormatter) for handler in logger.handlers):
        return
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False


def request_id_from_header(value: str | None) -> str:
    if value and _REQUEST_ID_RE.match(value):
        return value
    return uuid.uuid4().hex


def log_request(
    *,
    request_id: str,
    method: str,
    path: str,
    status: int,
    latency_ms: float,
    user_id: int | None = None,
) -> None:
    logger.info(
        "request",
        extra={
            "request_id": request_id,
            "user_id": user_id,
            "method": method,
            "path": path,
            "status": status,
            "latency_ms": round(latency_ms, 1),
        },
    )


def record_provider(name: str, latency_ms: float, ok: bool) -> None:
    try:
        latency = max(0.0, float(latency_ms))
    except (TypeError, ValueError):
        latency = 0.0
    with _lock:
        item = _providers.setdefault(
            str(name),
            {"count": 0, "success": 0, "failure": 0, "total_ms": 0.0, "samples": deque(maxlen=MAX_SAMPLES)},
        )
        item["count"] += 1
        item["success" if ok else "failure"] += 1
        item["total_ms"] += latency
        item["samples"].append(latency)


def reset_metrics() -> None:
    with _lock:
        _providers.clear()


def metrics_snapshot() -> dict:
    with _lock:
        providers = {}
        for name, item in _providers.items():
            count = item["count"]
            samples = sorted(item["samples"])
            p95 = samples[min(len(samples) - 1, math.ceil(len(samples) * 0.95) - 1)] if samples else 0.0
            providers[name] = {
                "count": count,
                "success": item["success"],
                "failure": item["failure"],
                "avg_latency_ms": round(item["total_ms"] / count, 1) if count else 0.0,
                "p95_latency_ms": round(p95, 1),
            }
    return {"providers": providers, "request_id_header": REQUEST_ID_HEADER}
