import json
import os
import secrets
from datetime import datetime, timezone

import jwt

TOKEN_TTL_SECONDS = 10 * 60
API_TOKEN_TTL_SECONDS = 60 * 60


def config() -> tuple[str, str, str] | None:
    url = os.environ.get("LIVEKIT_URL", "").strip()
    key = os.environ.get("LIVEKIT_API_KEY", "").strip()
    secret = os.environ.get("LIVEKIT_API_SECRET", "").strip()
    if not (url and key and secret):
        return None
    return url, key, secret


def configured() -> bool:
    return config() is not None


def status() -> dict:
    cfg = config()
    return {
        "configured": cfg is not None,
        "url": cfg[0] if cfg else None,
        "token_ttl_seconds": TOKEN_TTL_SECONDS,
    }


def create_token(
    user: dict, now: datetime | None = None, *, api_token: str | None = None
) -> dict:
    cfg = config()
    if cfg is None:
        raise RuntimeError("livekit not configured")
    url, key, secret = cfg
    moment = now or datetime.now(timezone.utc)
    issued_at = int(moment.timestamp())
    expires_at = issued_at + TOKEN_TTL_SECONDS
    room = f'yiyayo-{user["id"]}-{secrets.token_hex(4)}'
    identity = f'user-{user["id"]}-{secrets.token_hex(3)}'
    metadata = {"user_id": user["id"], "room": room}
    if api_token:
        metadata["api_token"] = api_token
    payload = {
        "iss": key,
        "sub": identity,
        "nbf": issued_at,
        "exp": expires_at,
        "name": user.get("name") or identity,
        "metadata": json.dumps(metadata, ensure_ascii=False),
        "video": {
            "room": room,
            "roomJoin": True,
            "canPublish": True,
            "canSubscribe": True,
            "canPublishData": True,
        },
    }
    return {
        "url": url,
        "token": jwt.encode(payload, secret, algorithm="HS256"),
        "room": room,
        "identity": identity,
        "expires_at": datetime.fromtimestamp(expires_at, tz=timezone.utc).isoformat(),
    }
