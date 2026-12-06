"""OpenAI-compatible chat completions client for the AI tutor."""

import http.client
import json
import os
import urllib.error
import urllib.request

TIMEOUT_SECONDS = 8
MAX_HISTORY_MESSAGES = 20
MAX_REPLY_TOKENS = 300

_PERSONAS = {
    "sam": (
        "You are Sam, a formal examiner in a Chinese postgraduate entrance "
        "exam mock interview (考研复试)."
    ),
    "alex": (
        "You are Alex, a friendly colleague chatting casually about work, "
        "meetings and deadlines."
    ),
    "mia": (
        "You are Mia, a travel companion practising airport, hotel and "
        "restaurant English."
    ),
}

_SYSTEM_PROMPT = (
    "You are an English tutor talking to an adult Chinese learner at CEFR "
    "level B1. {persona} This is stage {stage} of the conversation. "
    "Reply in English in at most 60 words. Include at most two gentle "
    "corrections. Always end with exactly one follow-up question. "
    "Answer in exactly two lines: the first line is your reply, the second "
    "line is 'TIP: <one short Chinese hint>'. Omit the TIP line when there "
    "is no useful hint."
)


def _config() -> tuple[str, str, str] | None:
    base_url = os.environ.get("LLM_BASE_URL", "").strip().rstrip("/")
    api_key = os.environ.get("LLM_API_KEY", "").strip()
    model = os.environ.get("LLM_MODEL", "").strip()
    if not (base_url and api_key and model):
        return None
    return base_url, api_key, model


def _build_messages(
    persona: str, stage: int, text: str, history: list[dict]
) -> list[dict]:
    system = _SYSTEM_PROMPT.format(
        persona=_PERSONAS.get(persona, _PERSONAS["alex"]), stage=stage
    )
    messages = [{"role": "system", "content": system}]
    for item in (history or [])[-MAX_HISTORY_MESSAGES:]:
        if not isinstance(item, dict):
            continue
        role = item.get("role")
        content = item.get("content")
        if role in ("user", "assistant") and isinstance(content, str) and content.strip():
            messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": text})
    return messages


def _parse(content: str) -> dict | None:
    reply_lines: list[str] = []
    tip: str | None = None
    for line in content.splitlines():
        stripped = line.strip()
        if stripped.upper().startswith("TIP:"):
            candidate = stripped[4:].strip()
            if candidate and tip is None:
                tip = candidate
            continue
        reply_lines.append(line)
    reply = "\n".join(reply_lines).strip()
    if not reply:
        return None
    return {"reply": reply, "tip": tip}


def _post(base_url: str, api_key: str, model: str, messages: list[dict]) -> dict | None:
    body = json.dumps(
        {
            "model": model,
            "messages": messages,
            "temperature": 0.7,
            "max_tokens": MAX_REPLY_TOKENS,
            "stream": False,
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        url=f"{base_url}/chat/completions",
        data=body,
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError):
        return None
    try:
        content = payload["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        return None
    if not isinstance(content, str):
        return None
    return _parse(content)


def configured() -> bool:
    return _config() is not None


def tutor_reply(
    persona: str, stage: int, text: str, history: list[dict]
) -> dict | None:
    config = _config()
    if config is None or not text.strip():
        return None
    base_url, api_key, model = config
    return _post(base_url, api_key, model, _build_messages(persona, stage, text, history))
