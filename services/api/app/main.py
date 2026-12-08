import json
import logging
import os
import random
import re
import secrets
import time
import uuid
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from . import tutor_engine
from . import analytics, billing, mailer, observability, quota, ratelimit, realtime, reports, review, voice, voice_sessions
from . import plan as daily_plan
from .database import insert_returning_id
from .db import (
    award_bonuses,
    daily_tasks,
    db_info,
    get_db,
    init_db,
    now_iso,
    record_activity,
    today_str,
    touch_streak,
    week_key,
)
from .security import hash_password, verify_password

logger = logging.getLogger("yiyayo.api")

app = FastAPI(title="YiYaYo API", version="1.3.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(quota.QuotaExceeded)
async def quota_exceeded_handler(_request: Request, exc: quota.QuotaExceeded):
    return JSONResponse(status_code=402, content=exc.payload())


@app.exception_handler(billing.BillingError)
async def billing_error_handler(_request: Request, exc: billing.BillingError):
    return JSONResponse(status_code=exc.status_code, content=exc.payload())

PLANS = [
    {
        "id": "free",
        "name": "Free",
        "price_cn": "¥0",
        "price_global": "$0",
        "ai_minutes": 3,
        "features": ["每日 1 节课", "每日 3 分钟 AI 对话", "基础复习", "无广告"],
    },
    {
        "id": "plus",
        "name": "Plus",
        "price_cn": "¥25/月 · ¥198/年",
        "price_global": "$9.99/mo · $69.99/yr",
        "ai_minutes": 15,
        "features": ["无限课程", "每日 15 分钟 AI 对话", "离线下载", "学习报告", "无广告"],
    },
    {
        "id": "pro",
        "name": "Pro",
        "price_cn": "¥45/月 · ¥348/年",
        "price_global": "$19.99/mo · $149.99/yr",
        "ai_minutes": 60,
        "features": ["无限 AI 对话（公平使用）", "模考无限", "发音深度报告", "优先新功能"],
    },
]

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class RegisterIn(BaseModel):
    email: str
    password: str
    name: str = ""


class LoginIn(BaseModel):
    email: str
    password: str


class GuestIn(BaseModel):
    name: str = "学习者"
    goal: str = "kaoyan"
    cefr: str = "B1"


class UpgradeIn(BaseModel):
    email: str
    password: str
    name: str = ""


class PlacementIn(BaseModel):
    cefr: str
    goal: str | None = None


class AnswerIn(BaseModel):
    activity_index: int
    answer: Any


class CompleteIn(BaseModel):
    score: int


class ReviewIn(BaseModel):
    rating: str


class TutorStartIn(BaseModel):
    persona: str = "sam"


class TutorTurnIn(BaseModel):
    text: str
    persona: str = "sam"
    stage: int = 0
    duration_ms: int = 0


class VoiceIn(BaseModel):
    audio_base64: str
    mime: str = "audio/webm"
    language: str | None = None
    duration_ms: int = 0


class SpeechIn(BaseModel):
    text: str
    duration_ms: int = 0


class VoiceSessionIn(BaseModel):
    room: str
    started_at: datetime | None = None
    ended_at: datetime | None = None
    turns: int = 0
    asr_ms: int = 0
    llm_ms: int = 0
    tts_ms: int = 0
    total_ms: int = 0
    error: str | None = None
    transcript: str | None = None


class SubscribeIn(BaseModel):
    plan: str


class ExamCreateIn(BaseModel):
    track: str
    count: int = 8


class ExamSubmitIn(BaseModel):
    answers: list[Any]


def normalize(text: str) -> str:
    return re.sub(r"[^a-z0-9\u4e00-\u9fff ]", "", str(text).lower()).strip()


def public_user(row) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "email": row["email"],
        "is_guest": bool(row["is_guest"]),
        "region": row["region"],
        "cefr": row["cefr"],
        "goal": row["goal"],
        "plan": row["plan"],
        "role": row["role"],
        "email_verified": bool(row["email_verified"]),
        "xp": row["xp"],
        "streak": row["streak"],
        "freeze_cards": row["freeze_cards"],
        "last_study": row["last_study"],
    }


def get_token(authorization: str = Header(default="")) -> str:
    token = authorization.replace("Bearer ", "").strip()
    if not token:
        raise HTTPException(status_code=401, detail="missing token")
    return token


def get_user(request: Request, token: str = Depends(get_token)) -> dict:
    with get_db() as conn:
        row = conn.execute(
            "SELECT u.*, t.expires_at AS token_expires_at"
            " FROM tokens t JOIN users u ON u.id = t.user_id WHERE t.token = ?",
            (token,),
        ).fetchone()
        if row:
            row = billing.reconcile_user(conn, dict(row))
    if not row or row["token_expires_at"] < now_iso():
        raise HTTPException(status_code=401, detail="invalid token")
    request.state.user_id = row["id"]
    return dict(row)


def issue_token(conn, user_id: int, ttl: timedelta = timedelta(days=30)) -> str:
    token = secrets.token_urlsafe(24)
    now = datetime.now(timezone.utc)
    conn.execute(
        "INSERT INTO tokens (token, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
        (token, user_id, now.isoformat(), (now + ttl).isoformat()),
    )
    return token


def create_user(
    conn,
    *,
    name: str,
    email: str | None,
    password_hash: str | None,
    is_guest: bool,
    goal: str,
    cefr: str,
    role: str = "learner",
    email_verified: int = 0,
) -> int:
    return insert_returning_id(
        conn,
        "INSERT INTO users (name, email, password_hash, is_guest, region, cefr, goal, plan, role, email_verified, created_at)"
        " VALUES (?, ?, ?, ?, 'CN', ?, ?, 'free', ?, ?, ?)",
        (name, email, password_hash, 1 if is_guest else 0, cefr, goal, role, email_verified, now_iso()),
    )


def lesson_row(row) -> dict:
    return {
        "id": row["id"],
        "track": row["track"],
        "title": row["title"],
        "subtitle": row["subtitle"],
        "cefr": row["cefr"],
        "minutes": row["minutes"],
        "objectives": json.loads(row["objectives"]),
        "activity_count": len(json.loads(row["activities"])),
        "status": row["status"],
    }


@app.on_event("startup")
def startup() -> None:
    observability.setup_logging()
    init_db()
    seed_admin()


@app.middleware("http")
async def log_requests(request: Request, call_next):
    started = time.perf_counter()
    request_id = observability.request_id_from_header(request.headers.get(observability.REQUEST_ID_HEADER))
    context_token = observability.request_id_ctx.set(request_id)
    try:
        response = await call_next(request)
    except Exception:
        try:
            observability.log_request(
                request_id=request_id,
                method=request.method,
                path=request.url.path,
                status=500,
                latency_ms=(time.perf_counter() - started) * 1000,
                user_id=getattr(request.state, "user_id", None),
            )
        except Exception:
            pass
        raise
    finally:
        observability.request_id_ctx.reset(context_token)

    try:
        observability.log_request(
            request_id=request_id,
            method=request.method,
            path=request.url.path,
            status=response.status_code,
            latency_ms=(time.perf_counter() - started) * 1000,
            user_id=getattr(request.state, "user_id", None),
        )
    except Exception:
        pass
    response.headers[observability.REQUEST_ID_HEADER] = request_id
    return response


@app.get("/api/health")
def health() -> dict:
    try:
        with get_db() as conn:
            conn.execute("SELECT 1").fetchone()
        db = db_info()["dialect"]
    except Exception:
        db = "down"
    return {
        "ok": db != "down",
        "service": "yiyayo-api",
        "version": "1.3.0",
        "db": db,
        "time": datetime.now(timezone.utc).isoformat(),
    }


@app.post("/api/auth/register")
def register(body: RegisterIn) -> dict:
    email = body.email.strip().lower()
    if not EMAIL_RE.match(email):
        raise HTTPException(status_code=400, detail="invalid email")
    if len(body.password) < 8:
        raise HTTPException(status_code=400, detail="password must be at least 8 characters")
    name = body.name.strip() or email.split("@")[0]
    with get_db() as conn:
        if conn.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone():
            raise HTTPException(status_code=409, detail="email already registered")
        user_id = create_user(
            conn, name=name, email=email, password_hash=hash_password(body.password), is_guest=False, goal="kaoyan", cefr="B1"
        )
        token = issue_token(conn, user_id)
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return {"token": token, "user": public_user(row)}


@app.post("/api/auth/login")
def login(body: LoginIn) -> dict:
    email = body.email.strip().lower()
    with get_db() as conn:
        row = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if not row or not verify_password(body.password, row["password_hash"]):
            raise HTTPException(status_code=401, detail="invalid email or password")
        token = issue_token(conn, row["id"])
    return {"token": token, "user": public_user(row)}


@app.post("/api/auth/guest")
def guest(body: GuestIn) -> dict:
    with get_db() as conn:
        user_id = create_user(
            conn,
            name=body.name.strip() or "学习者",
            email=None,
            password_hash=None,
            is_guest=True,
            goal=body.goal,
            cefr=body.cefr,
        )
        token = issue_token(conn, user_id)
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return {"token": token, "user": public_user(row)}


@app.post("/api/auth/demo")
def demo(body: GuestIn) -> dict:
    return guest(body)


@app.post("/api/auth/upgrade")
def upgrade(body: UpgradeIn, user=Depends(get_user)) -> dict:
    if not user["is_guest"]:
        raise HTTPException(status_code=400, detail="account already registered")
    email = body.email.strip().lower()
    if not EMAIL_RE.match(email):
        raise HTTPException(status_code=400, detail="invalid email")
    if len(body.password) < 8:
        raise HTTPException(status_code=400, detail="password must be at least 8 characters")
    with get_db() as conn:
        if conn.execute("SELECT 1 FROM users WHERE email = ? AND id != ?", (email, user["id"])).fetchone():
            raise HTTPException(status_code=409, detail="email already registered")
        name = body.name.strip() or user["name"]
        conn.execute(
            "UPDATE users SET email = ?, password_hash = ?, is_guest = 0, name = ? WHERE id = ?",
            (email, hash_password(body.password), name, user["id"]),
        )
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()
    return {"user": public_user(row)}


@app.post("/api/placement")
def save_placement(body: PlacementIn, user=Depends(get_user)) -> dict:
    cefr = body.cefr.strip().upper()
    if cefr not in {"A1", "A2", "B1", "B2", "C1", "C2"}:
        raise HTTPException(status_code=400, detail="unknown cefr level")
    goal = (body.goal or user["goal"]).strip()
    if goal not in TRACK_IDS:
        raise HTTPException(status_code=400, detail="unknown track")
    with get_db() as conn:
        conn.execute(
            "UPDATE users SET cefr = ?, goal = ?, placement_completed_at = ? WHERE id = ?",
            (cefr, goal, now_iso(), user["id"]),
        )
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()
    return {"user": public_user(row)}


@app.post("/api/auth/logout")
def logout(token: str = Depends(get_token)) -> dict:
    with get_db() as conn:
        conn.execute("DELETE FROM tokens WHERE token = ?", (token,))
    return {"ok": True}


@app.get("/api/me")
def me(user=Depends(get_user)) -> dict:
    with get_db() as conn:
        attempts = conn.execute(
            "SELECT lesson_id, score, completed_at FROM attempts WHERE user_id = ? ORDER BY id DESC",
            (user["id"],),
        ).fetchall()
        total_lessons = conn.execute("SELECT COUNT(*) AS c FROM lessons").fetchone()["c"]
        activity = record_activity(conn, user["id"])
    return {
        "user": public_user(user),
        "attempts": [dict(a) for a in attempts],
        "completed_lessons": len({a["lesson_id"] for a in attempts}),
        "total_lessons": total_lessons,
        "today": {
            "tasks": daily_tasks(activity),
            "lessons": activity["lessons"],
            "answers": activity["answers"],
            "tutor_turns": activity["tutor_turns"],
            "xp": activity["xp"],
        },
    }


@app.get("/api/catalog/tracks")
def tracks() -> dict:
    with get_db() as conn:
        rows = conn.execute(
            "SELECT track, COUNT(*) AS lessons FROM lessons WHERE status = 'published'"
            " GROUP BY track ORDER BY MIN(sort)"
        ).fetchall()
    meta = {
        "kaoyan": {"name": "考研英语二", "desc": "长难句、熟词僻义、复试口语", "color": "#e4572e"},
        "workplace": {"name": "职场英语", "desc": "会议、邮件、面试", "color": "#2f6f4e"},
        "travel": {"name": "旅游英语", "desc": "机场、酒店、餐厅", "color": "#3b5bdb"},
        "daily": {"name": "日常口语", "desc": "社交、兴趣、生活", "color": "#8a5a2b"},
    }
    return {
        "tracks": [
            {
                "id": r["track"],
                "lessons": r["lessons"],
                **meta.get(r["track"], {"name": r["track"], "desc": "", "color": "#666"}),
            }
            for r in rows
        ]
    }


@app.get("/api/catalog/lessons")
def lessons(track: str | None = None) -> dict:
    with get_db() as conn:
        if track:
            rows = conn.execute(
                "SELECT * FROM lessons WHERE track = ? AND status = 'published' ORDER BY sort", (track,)
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM lessons WHERE status = 'published' ORDER BY track, sort"
            ).fetchall()
    return {"lessons": [lesson_row(r) for r in rows]}


@app.get("/api/lessons/{lesson_id}")
def lesson(lesson_id: str) -> dict:
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM lessons WHERE id = ? AND status = 'published'", (lesson_id,)
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="lesson not found")
    data = lesson_row(row)
    data["activities"] = json.loads(row["activities"])
    return data


def grade(activity: dict, answer: Any) -> dict:
    kind = activity["type"]
    if kind == "choice":
        correct = str(answer).isdigit() and int(answer) == int(activity["answer"])
        score = 100 if correct else 0
        expected = activity["options"][activity["answer"]]
    elif kind == "fill":
        given = normalize(answer)
        accepted = [normalize(a) for a in activity["answer"]]
        correct = given in accepted
        score = 100 if correct else 0
        expected = " / ".join(activity["answer"])
    elif kind == "order":
        given = [str(x).strip() for x in answer] if isinstance(answer, list) else []
        correct = given == activity["answer"]
        score = 100 if correct else 0
        expected = " → ".join(activity["answer"])
    elif kind == "retell":
        text = normalize(answer)
        keywords = [normalize(k) for k in activity.get("keywords", [])]
        hits = sum(1 for k in keywords if k and k in text)
        ratio = hits / max(1, len(keywords))
        score = min(100, round(ratio * 130))
        correct = hits >= activity.get("min_hits", max(1, len(keywords) // 2))
        expected = activity.get("explain", "")
    elif kind == "listen":
        question = activity.get("question") or {}
        if question.get("type") not in {"choice", "fill"}:
            correct = False
            score = 0
            expected = activity.get("audio", "")
        else:
            result = grade(question, answer)
            correct = result["correct"]
            score = result["score"]
            expected = result["expected"]
    elif kind == "shadow":
        text = normalize(answer) if isinstance(answer, str) else ""
        prompt = normalize(activity.get("prompt", ""))
        keywords = [normalize(k) for k in activity.get("keywords", [])]
        hits = sum(1 for k in keywords if k and k in text)
        ratio = hits / max(1, len(keywords))
        similarity = SequenceMatcher(None, text, prompt).ratio() if text and prompt else 0.0
        score = min(100, round(ratio * 70 + similarity * 30))
        correct = bool(text) and hits >= activity.get("min_hits", max(1, len(keywords) // 2))
        expected = activity.get("prompt", "") or activity.get("explain", "")
    else:
        correct = False
        score = 0
        expected = ""
    explain = activity.get("explain", "")
    if kind == "listen" and not explain:
        explain = (activity.get("question") or {}).get("explain", "")
    return {
        "correct": correct,
        "score": score,
        "expected": expected,
        "explain": explain,
    }


@app.post("/api/lessons/{lesson_id}/answer")
def answer(lesson_id: str, body: AnswerIn, user=Depends(get_user)) -> dict:
    with get_db() as conn:
        row = conn.execute("SELECT * FROM lessons WHERE id = ?", (lesson_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="lesson not found")
        activities = json.loads(row["activities"])
        if body.activity_index < 0 or body.activity_index >= len(activities):
            raise HTTPException(status_code=400, detail="invalid activity index")
        result = grade(activities[body.activity_index], body.answer)
        if not result["correct"]:
            review.enqueue(
                conn,
                user["id"],
                lesson_id,
                body.activity_index,
                activities[body.activity_index],
                body.answer,
                result["expected"],
            )
        record_activity(conn, user["id"], answers=1)
        activity = award_bonuses(conn, user["id"])
    result["activity_index"] = body.activity_index
    result["today"] = {"tasks": daily_tasks(activity), "xp": activity["xp"]}
    return result


@app.post("/api/lessons/{lesson_id}/complete")
def complete(lesson_id: str, body: CompleteIn, user=Depends(get_user)) -> dict:
    with get_db() as conn:
        row = conn.execute("SELECT * FROM lessons WHERE id = ?", (lesson_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="lesson not found")
        quota.consume_lesson(conn, user)
        score = max(0, min(100, body.score))
        xp = 20 + score // 5
        streak = touch_streak(conn, user["id"])
        conn.execute(
            "INSERT INTO attempts (user_id, lesson_id, score, xp, completed_at) VALUES (?, ?, ?, ?, ?)",
            (user["id"], lesson_id, score, xp, now_iso()),
        )
        conn.execute("UPDATE users SET xp = xp + ? WHERE id = ?", (xp, user["id"]))
        record_activity(conn, user["id"], xp=xp)
        activity = award_bonuses(conn, user["id"])
        updated = conn.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()
    return {
        "xp_earned": xp,
        "score": score,
        "streak": streak,
        "user": public_user(updated),
        "today": {"tasks": daily_tasks(activity), "xp": activity["xp"]},
    }


@app.get("/api/review/queue")
def review_queue(user=Depends(get_user)) -> dict:
    with get_db() as conn:
        items = review.queue(conn, user["id"], limit=20)
    return {"items": items, "count": len(items)}


@app.post("/api/review/{item_id}")
def review_rate(item_id: int, body: ReviewIn, user=Depends(get_user)) -> dict:
    if body.rating not in review.RATINGS:
        raise HTTPException(status_code=400, detail="invalid rating")
    with get_db() as conn:
        item = review.rate(conn, user["id"], item_id, body.rating)
    if not item:
        raise HTTPException(status_code=404, detail="review item not found")
    return {"item": item}


@app.post("/api/tutor/sessions")
def tutor_start(body: TutorStartIn, user=Depends(get_user)) -> dict:
    return tutor_engine.start(body.persona)


@app.post("/api/tutor/turn")
def tutor_turn(body: TutorTurnIn, user=Depends(get_user)) -> dict:
    with get_db() as conn:
        quota.consume_ai_seconds(conn, user, body.duration_ms)
        record_activity(conn, user["id"], tutor_turns=1)
        activity = award_bonuses(conn, user["id"])
    result = None
    from . import llm

    llm_on = llm.configured()
    started = time.perf_counter()
    try:
        llm_result = llm.tutor_reply(body.persona, body.stage, body.text, [])
        if llm_on:
            observability.record_provider(
                "llm", (time.perf_counter() - started) * 1000, bool(llm_result)
            )
        if llm_result:
            result = {**tutor_engine.turn(body.persona, body.stage, body.text), **llm_result, "source": "llm"}
    except Exception:
        if llm_on:
            observability.record_provider(
                "llm", (time.perf_counter() - started) * 1000, False
            )
        logger.warning("llm tutor failed, falling back to script", exc_info=True)
    if result is None:
        result = tutor_engine.turn(body.persona, body.stage, body.text)
        result["source"] = "script"
    result["today"] = {"tasks": daily_tasks(activity), "xp": activity["xp"]}
    return result


@app.get("/api/voice/status")
def voice_status(user=Depends(get_user)) -> dict:
    return voice.status()


@app.post("/api/voice/transcribe")
def voice_transcribe(body: VoiceIn, user=Depends(get_user)) -> dict:
    if voice.asr_config() is None:
        raise HTTPException(status_code=503, detail="asr not configured")
    try:
        audio = voice.decode_audio(body.audio_base64)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    with get_db() as conn:
        quota.consume_ai_seconds(conn, user, body.duration_ms)
    started = time.perf_counter()
    try:
        result = voice.transcribe(audio, body.mime, body.language)
    except voice.AsrError as exc:
        observability.record_provider("asr", (time.perf_counter() - started) * 1000, False)
        raise HTTPException(status_code=exc.status, detail=exc.detail) from exc
    if result is None:
        observability.record_provider("asr", (time.perf_counter() - started) * 1000, False)
        raise HTTPException(status_code=502, detail="asr provider failed")
    observability.record_provider("asr", (time.perf_counter() - started) * 1000, True)
    result["latency_ms"] = int((time.perf_counter() - started) * 1000)
    result["source"] = "provider"
    return result


@app.post("/api/voice/tts")
def voice_tts(body: SpeechIn, user=Depends(get_user)) -> dict:
    text = body.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="text required")
    if len(text) > voice.MAX_TEXT_CHARS:
        raise HTTPException(status_code=400, detail="text too long")
    if voice.tts_config() is None:
        raise HTTPException(status_code=503, detail="tts not configured")
    with get_db() as conn:
        quota.consume_ai_seconds(conn, user, body.duration_ms)
    started = time.perf_counter()
    try:
        result = voice.speak(text)
    except Exception:
        observability.record_provider("tts", (time.perf_counter() - started) * 1000, False)
        raise
    if result is None:
        observability.record_provider("tts", (time.perf_counter() - started) * 1000, False)
        raise HTTPException(status_code=502, detail="tts provider failed")
    observability.record_provider("tts", (time.perf_counter() - started) * 1000, True)
    return {
        "audio_base64": voice.encode_audio(result["audio"]),
        "mime": result["mime"],
        "latency_ms": int((time.perf_counter() - started) * 1000),
        "source": "provider",
    }


@app.post("/api/voice/sessions")
def voice_session_create(body: VoiceSessionIn, user=Depends(get_user)) -> dict:
    with get_db() as conn:
        session = voice_sessions.create_session(
            conn,
            user["id"],
            room=body.room,
            started_at=body.started_at,
            ended_at=body.ended_at,
            turns=body.turns,
            asr_ms=body.asr_ms,
            llm_ms=body.llm_ms,
            tts_ms=body.tts_ms,
            total_ms=body.total_ms,
            error=body.error,
            transcript=body.transcript,
        )
    return {"session": session}


@app.get("/api/voice/sessions")
def voice_session_list(limit: int = 20, user=Depends(get_user)) -> dict:
    with get_db() as conn:
        sessions = voice_sessions.list_sessions(conn, user["id"], limit)
    return {"sessions": sessions}


@app.get("/api/realtime/status")
def realtime_status(user=Depends(get_user)) -> dict:
    return realtime.status()


@app.post("/api/realtime/token")
def realtime_token(user=Depends(get_user)) -> dict:
    if not realtime.configured():
        raise HTTPException(status_code=503, detail="livekit not configured")
    now = datetime.now(timezone.utc)
    with get_db() as conn:
        api_token = issue_token(
            conn, user["id"], timedelta(seconds=realtime.API_TOKEN_TTL_SECONDS)
        )
    result = realtime.create_token(user, api_token=api_token)
    result["api_token"] = api_token
    result["api_token_expires_at"] = (
        now + timedelta(seconds=realtime.API_TOKEN_TTL_SECONDS)
    ).isoformat()
    return result


@app.get("/api/plans")
def plans() -> dict:
    return {"plans": PLANS}


@app.post("/api/subscribe")
def subscribe(body: SubscribeIn, user=Depends(get_user)) -> dict:
    with get_db() as conn:
        result = billing.create_checkout(conn, user, body.plan)
        updated = conn.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()
    return {**result, "user": public_user(updated)}


@app.get("/api/billing/subscription")
def billing_subscription(user=Depends(get_user)) -> dict:
    with get_db() as conn:
        subscription = billing.subscription_for(conn, user["id"])
    return {"subscription": subscription, **subscription}


@app.get("/api/billing/checkout/{checkout_id}")
def billing_checkout(checkout_id: str, user=Depends(get_user)) -> dict:
    with get_db() as conn:
        checkout = billing.checkout_info(conn, user["id"], checkout_id)
    return {"checkout": checkout, **checkout}


@app.post("/api/billing/checkout/{checkout_id}/confirm")
def billing_confirm(checkout_id: str, user=Depends(get_user)) -> dict:
    with get_db() as conn:
        result = billing.confirm_checkout(conn, user["id"], checkout_id)
        updated = conn.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()
    return {**result, "user": public_user(updated)}


@app.post("/api/billing/cancel")
def billing_cancel(user=Depends(get_user)) -> dict:
    with get_db() as conn:
        subscription = billing.cancel(conn, user["id"])
    return {"subscription": subscription, **subscription}


@app.post("/api/billing/resume")
def billing_resume(user=Depends(get_user)) -> dict:
    with get_db() as conn:
        subscription = billing.resume(conn, user["id"])
    return {"subscription": subscription, **subscription}


@app.post("/api/billing/webhook")
async def billing_webhook(request: Request) -> dict:
    payload = await request.body()
    signature = (
        request.headers.get("X-Billing-Signature")
        or request.headers.get("X-Webhook-Signature")
        or request.headers.get("X-Hub-Signature-256")
        or request.headers.get("X-Signature")
    )
    event_id = (
        request.headers.get("X-Billing-Event-Id")
        or request.headers.get("X-Webhook-Id")
        or request.headers.get("X-Event-Id")
    )
    with get_db() as conn:
        return billing.handle_webhook(conn, payload, signature, event_id)


def week_start() -> str:
    from datetime import date

    return (date.today() - timedelta(days=date.today().weekday())).isoformat()


@app.get("/api/growth/today")
def growth_today(user=Depends(get_user)) -> dict:
    now = datetime.now(timezone.utc)
    with get_db() as conn:
        row = record_activity(conn, user["id"])
        week_xp = conn.execute(
            "SELECT COALESCE(SUM(xp), 0) AS xp FROM daily_activity WHERE user_id = ? AND day >= ?",
            (user["id"], week_start()),
        ).fetchone()["xp"]
        lessons = [
            dict(item)
            for item in conn.execute(
                "SELECT id, track, title, cefr, sort FROM lessons WHERE status = 'published'"
                " ORDER BY track, sort"
            ).fetchall()
        ]
        attempts = [
            dict(item)
            for item in conn.execute(
                "SELECT lesson_id, score, completed_at FROM attempts WHERE user_id = ?"
                " ORDER BY completed_at ASC, id ASC",
                (user["id"],),
            ).fetchall()
        ]
        try:
            due_reviews = conn.execute(
                "SELECT COUNT(*) AS c FROM review_items WHERE user_id = ? AND due_at <= ?",
                (user["id"], now.isoformat()),
            ).fetchone()["c"]
        except Exception:
            due_reviews = 0
    plan = daily_plan.build_plan(
        goal=user["goal"],
        cefr=user["cefr"],
        lessons=lessons,
        attempts=attempts,
        due_reviews=due_reviews,
        streak=user["streak"],
        now=now,
    )
    return {
        "date": today_str(),
        "tasks": daily_tasks(row),
        "plan": plan,
        "lessons": row["lessons"],
        "answers": row["answers"],
        "tutor_turns": row["tutor_turns"],
        "xp": row["xp"],
        "week_xp": week_xp,
        "streak": user["streak"],
        "freeze_cards": user["freeze_cards"],
    }


@app.get("/api/growth/weekly")
def growth_weekly(user=Depends(get_user)) -> dict:
    with get_db() as conn:
        return reports.build_report(conn, user["id"], streak=user["streak"])


@app.get("/api/quota")
def quota_status(user=Depends(get_user)) -> dict:
    with get_db() as conn:
        return quota.status(conn, user)


@app.get("/api/growth/leaderboard")
def leaderboard(user=Depends(get_user)) -> dict:
    start = week_start()
    with get_db() as conn:
        rows = conn.execute(
            "SELECT u.id, u.name, COALESCE(SUM(d.xp), 0) AS week_xp FROM users u"
            " LEFT JOIN daily_activity d ON d.user_id = u.id AND d.day >= ?"
            " WHERE u.region = ? GROUP BY u.id"
            " HAVING COALESCE(SUM(d.xp), 0) > 0 ORDER BY week_xp DESC, u.id ASC LIMIT 20",
            (start, user["region"]),
        ).fetchall()
        mine = conn.execute(
            "SELECT COALESCE(SUM(xp), 0) AS xp FROM daily_activity WHERE user_id = ? AND day >= ?",
            (user["id"], start),
        ).fetchone()["xp"]
        ahead = conn.execute(
            "SELECT COUNT(*) AS c FROM (SELECT u.id, COALESCE(SUM(d.xp), 0) AS week_xp FROM users u"
            " LEFT JOIN daily_activity d ON d.user_id = u.id AND d.day >= ?"
            " WHERE u.region = ? GROUP BY u.id HAVING COALESCE(SUM(d.xp), 0) > ?)",
            (start, user["region"], mine),
        ).fetchone()["c"]
    entries = [dict(r) for r in rows]
    if not any(e["id"] == user["id"] for e in entries) and mine > 0:
        entries.append({"id": user["id"], "name": user["name"], "week_xp": mine})
    return {
        "week_start": start,
        "entries": [{"id": e["id"], "name": e["name"], "xp": e["week_xp"]} for e in entries[:20]],
        "me": {"id": user["id"], "name": user["name"], "xp": mine, "rank": ahead + 1},
    }


def sanitize_question(item: dict, index: int) -> dict:
    return {
        "id": index,
        "type": item["type"],
        "prompt": item["prompt"],
        "options": item.get("options"),
        "items": item.get("items"),
        "lesson_title": item["lesson_title"],
    }


@app.post("/api/exams")
def create_exam(body: ExamCreateIn, user=Depends(get_user)) -> dict:
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM lessons WHERE track = ? ORDER BY sort", (body.track,)).fetchall()
        pool = []
        for row in rows:
            for idx, activity in enumerate(json.loads(row["activities"])):
                if activity["type"] in {"choice", "fill", "order"}:
                    pool.append(
                        {
                            "lesson_id": row["id"],
                            "lesson_title": row["title"],
                            "activity_index": idx,
                            **activity,
                        }
                    )
        if not pool:
            raise HTTPException(status_code=400, detail="no exam questions for this track")
        count = max(1, min(body.count, len(pool)))
        questions = random.sample(pool, count)
        exam_id = uuid.uuid4().hex
        conn.execute(
            "INSERT INTO exams (id, user_id, track, questions, total, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (
                exam_id,
                user["id"],
                body.track,
                json.dumps(questions, ensure_ascii=False),
                count,
                now_iso(),
            ),
        )
    return {
        "id": exam_id,
        "track": body.track,
        "total": count,
        "seconds": 900,
        "questions": [sanitize_question(q, i) for i, q in enumerate(questions)],
    }


@app.get("/api/exams/{exam_id}")
def get_exam(exam_id: str, user=Depends(get_user)) -> dict:
    with get_db() as conn:
        row = conn.execute("SELECT * FROM exams WHERE id = ? AND user_id = ?", (exam_id, user["id"])).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="exam not found")
    questions = json.loads(row["questions"])
    if not row["submitted_at"]:
        return {
            "id": row["id"],
            "track": row["track"],
            "total": row["total"],
            "seconds": 900,
            "questions": [sanitize_question(q, i) for i, q in enumerate(questions)],
        }
    return {
        "id": row["id"],
        "track": row["track"],
        "total": row["total"],
        "score": row["score"],
        "correct": row["correct"],
        "detail": json.loads(row["answers"]),
    }


@app.post("/api/exams/{exam_id}/submit")
def submit_exam(exam_id: str, body: ExamSubmitIn, user=Depends(get_user)) -> dict:
    with get_db() as conn:
        row = conn.execute("SELECT * FROM exams WHERE id = ? AND user_id = ?", (exam_id, user["id"])).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="exam not found")
        if row["submitted_at"]:
            raise HTTPException(status_code=409, detail="exam already submitted")
        questions = json.loads(row["questions"])
        if len(body.answers) != len(questions):
            raise HTTPException(status_code=400, detail="answer count mismatch")
        detail = []
        correct = 0
        for i, (question, given) in enumerate(zip(questions, body.answers)):
            result = grade(question, given)
            correct += 1 if result["correct"] else 0
            shown = given
            if question["type"] == "choice" and isinstance(given, int) and 0 <= given < len(question.get("options", [])):
                shown = question["options"][given]
            elif question["type"] == "order" and isinstance(given, list):
                shown = " → ".join(str(item) for item in given)
            detail.append(
                {
                    "id": i,
                    "prompt": question["prompt"],
                    "your_answer": shown,
                    "correct_answer": result["expected"],
                    "correct": result["correct"],
                    "explain": result["explain"],
                }
            )
        score = round(correct / len(questions) * 100)
        xp = 15 + correct * 3
        conn.execute(
            "UPDATE exams SET answers = ?, correct = ?, score = ?, submitted_at = ? WHERE id = ?",
            (json.dumps(detail, ensure_ascii=False), correct, score, now_iso(), exam_id),
        )
        conn.execute("UPDATE users SET xp = xp + ? WHERE id = ?", (xp, user["id"]))
        streak = touch_streak(conn, user["id"])
        record_activity(conn, user["id"], xp=xp)
        activity = award_bonuses(conn, user["id"])
    return {
        "id": exam_id,
        "score": score,
        "correct": correct,
        "total": len(questions),
        "xp_earned": xp,
        "streak": streak,
        "detail": detail,
        "today": {"tasks": daily_tasks(activity), "xp": activity["xp"]},
    }


def seed_admin() -> None:
    if os.environ.get("YIYAYO_SEED_ADMIN") != "1":
        return
    email = os.environ.get("ADMIN_EMAIL", "admin@yiyayo.app").strip().lower()
    password = os.environ.get("ADMIN_PASSWORD", "admin12345")
    with get_db() as conn:
        row = conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
        if row:
            conn.execute("UPDATE users SET role = 'admin', email_verified = 1 WHERE id = ?", (row["id"],))
            return
        create_user(
            conn,
            name="管理员",
            email=email,
            password_hash=hash_password(password),
            is_guest=False,
            goal="kaoyan",
            cefr="C1",
            role="admin",
            email_verified=1,
        )
    logger.info("seeded admin account %s", email)


@app.get("/api/admin/stats")
def admin_stats() -> dict:
    with get_db() as conn:
        users = conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
        registered = conn.execute("SELECT COUNT(*) AS c FROM users WHERE is_guest = 0").fetchone()["c"]
        attempts = conn.execute("SELECT COUNT(*) AS c, AVG(score) AS avg FROM attempts").fetchone()
        exams = conn.execute("SELECT COUNT(*) AS c FROM exams WHERE submitted_at IS NOT NULL").fetchone()["c"]
        plans = conn.execute("SELECT plan, COUNT(*) AS c FROM users GROUP BY plan").fetchall()
        lessons = conn.execute("SELECT track, COUNT(*) AS c FROM lessons GROUP BY track").fetchall()
        active_today = conn.execute(
            "SELECT COUNT(*) AS c FROM daily_activity WHERE day = ? AND (lessons > 0 OR answers > 0 OR tutor_turns > 0)",
            (today_str(),),
        ).fetchone()["c"]
        recent = conn.execute(
            "SELECT u.name, a.lesson_id, a.score, a.completed_at FROM attempts a JOIN users u ON u.id = a.user_id"
            " ORDER BY a.id DESC LIMIT 10"
        ).fetchall()
        voice = voice_sessions.aggregate(conn)
    return {
        "users": users,
        "registered": registered,
        "guests": users - registered,
        "active_today": active_today,
        "attempts": attempts["c"],
        "exams": exams,
        "avg_score": round(attempts["avg"] or 0, 1),
        "plans": {r["plan"]: r["c"] for r in plans},
        "lessons_by_track": {r["track"]: r["c"] for r in lessons},
        "recent": [dict(r) for r in recent],
        "voice_sessions": voice["sessions"],
        "voice": voice,
    }


class VerifyIn(BaseModel):
    token: str


class ForgotIn(BaseModel):
    email: str


class ResetIn(BaseModel):
    token: str
    password: str


class ChangePasswordIn(BaseModel):
    current_password: str
    new_password: str


class PublishIn(BaseModel):
    published: bool


class LessonIn(BaseModel):
    id: str
    track: str
    title: str
    subtitle: str = ""
    cefr: str = "B1"
    minutes: int = 10
    sort: int = 1
    objectives: list[str] = []
    activities: list[dict]


TRACK_IDS = {"kaoyan", "workplace", "travel", "daily"}
ACTIVITY_TYPES = {"choice", "fill", "order", "retell", "listen", "shadow"}


def client_key(request: Request, scope: str) -> str:
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    host = forwarded or (request.client.host if request.client else "unknown")
    return f"{scope}:{host}"


def enforce_rate(request: Request, scope: str, limit: int = 5) -> None:
    if not ratelimit.allow(client_key(request, scope), limit=limit, window=300):
        raise HTTPException(status_code=429, detail="too many attempts, try again later")


def create_auth_token(conn, user_id: int, kind: str, minutes: int) -> str:
    token = secrets.token_urlsafe(32)
    expires = (datetime.now(timezone.utc) + timedelta(minutes=minutes)).isoformat()
    conn.execute(
        "INSERT INTO auth_tokens (token, user_id, kind, expires_at, created_at) VALUES (?, ?, ?, ?, ?)",
        (token, user_id, kind, expires, now_iso()),
    )
    return token


def consume_auth_token(conn, token: str, kind: str):
    row = conn.execute(
        "SELECT * FROM auth_tokens WHERE token = ? AND kind = ? AND used_at IS NULL", (token, kind)
    ).fetchone()
    if not row or row["expires_at"] < now_iso():
        return None
    conn.execute("UPDATE auth_tokens SET used_at = ? WHERE token = ?", (now_iso(), token))
    return row


def mail_token(email: str, token: str, kind: str) -> None:
    link = f"/reset?token={token}&mode={'verify' if kind == 'verify' else 'reset'}"
    subject = "验证你的 YiYaYo 邮箱" if kind == "verify" else "重置 YiYaYo 密码"
    mailer.send(email, subject, f"打开链接继续：{link}")


@app.post("/api/auth/verify/request")
def verify_request(request: Request, user=Depends(get_user)) -> dict:
    enforce_rate(request, "verify", limit=3)
    if not user["email"]:
        raise HTTPException(status_code=400, detail="guest account has no email")
    with get_db() as conn:
        token = create_auth_token(conn, user["id"], "verify", 24 * 60)
    mail_token(user["email"], token, "verify")
    response = {"sent": True}
    if mailer.expose_tokens():
        response["dev_token"] = token
    return response


@app.post("/api/auth/verify")
def verify_email(body: VerifyIn) -> dict:
    with get_db() as conn:
        row = consume_auth_token(conn, body.token.strip(), "verify")
        if not row:
            raise HTTPException(status_code=400, detail="invalid or expired token")
        conn.execute("UPDATE users SET email_verified = 1 WHERE id = ?", (row["user_id"],))
        user = conn.execute("SELECT * FROM users WHERE id = ?", (row["user_id"],)).fetchone()
    return {"user": public_user(user)}


@app.post("/api/auth/forgot")
def forgot(request: Request, body: ForgotIn) -> dict:
    enforce_rate(request, "forgot", limit=3)
    email = body.email.strip().lower()
    with get_db() as conn:
        user = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        token = create_auth_token(conn, user["id"], "reset", 60) if user else None
    if user and token:
        mail_token(email, token, "reset")
    response = {"sent": True}
    if token and mailer.expose_tokens():
        response["dev_token"] = token
    return response


@app.post("/api/auth/reset")
def reset_password(request: Request, body: ResetIn) -> dict:
    enforce_rate(request, "reset", limit=5)
    if len(body.password) < 8:
        raise HTTPException(status_code=400, detail="password must be at least 8 characters")
    with get_db() as conn:
        row = consume_auth_token(conn, body.token.strip(), "reset")
        if not row:
            raise HTTPException(status_code=400, detail="invalid or expired token")
        conn.execute(
            "UPDATE users SET password_hash = ?, password_changed_at = ? WHERE id = ?",
            (hash_password(body.password), now_iso(), row["user_id"]),
        )
        conn.execute("DELETE FROM tokens WHERE user_id = ?", (row["user_id"],))
    return {"ok": True}


@app.get("/api/auth/sessions")
def list_sessions(token: str = Depends(get_token), user=Depends(get_user)) -> dict:
    with get_db() as conn:
        rows = conn.execute(
            "SELECT token, created_at, expires_at FROM tokens WHERE user_id = ? ORDER BY created_at DESC",
            (user["id"],),
        ).fetchall()
    return {
        "sessions": [
            {"created_at": row["created_at"], "expires_at": row["expires_at"], "current": row["token"] == token}
            for row in rows
        ]
    }


@app.delete("/api/auth/sessions")
def revoke_sessions(keep_current: bool = True, token: str = Depends(get_token), user=Depends(get_user)) -> dict:
    with get_db() as conn:
        if keep_current:
            cursor = conn.execute("DELETE FROM tokens WHERE user_id = ? AND token != ?", (user["id"], token))
        else:
            cursor = conn.execute("DELETE FROM tokens WHERE user_id = ?", (user["id"],))
    return {"revoked": cursor.rowcount}


@app.post("/api/auth/change-password")
def change_password(body: ChangePasswordIn, token: str = Depends(get_token), user=Depends(get_user)) -> dict:
    if len(body.new_password) < 8:
        raise HTTPException(status_code=400, detail="password must be at least 8 characters")
    if not verify_password(body.current_password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="current password is incorrect")
    with get_db() as conn:
        conn.execute(
            "UPDATE users SET password_hash = ?, password_changed_at = ? WHERE id = ?",
            (hash_password(body.new_password), now_iso(), user["id"]),
        )
        conn.execute("DELETE FROM tokens WHERE user_id = ? AND token != ?", (user["id"], token))
    return {"ok": True}


def require_admin(user=Depends(get_user)) -> dict:
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="admin only")
    return user


@app.get("/api/admin/metrics")
def admin_metrics(admin=Depends(require_admin)) -> dict:
    return observability.metrics_snapshot()


@app.get("/api/admin/funnel")
def admin_funnel(days: int = 30, admin=Depends(require_admin)) -> dict:
    with get_db() as conn:
        return analytics.funnel(conn, days)


@app.get("/api/admin/retention")
def admin_retention(days: int = 56, admin=Depends(require_admin)) -> dict:
    with get_db() as conn:
        return analytics.retention(conn, days)


def validate_lesson(body: LessonIn) -> None:
    if body.track not in TRACK_IDS:
        raise HTTPException(status_code=400, detail="unknown track")
    if not re.match(r"^[a-z0-9][a-z0-9-]{1,63}$", body.id):
        raise HTTPException(status_code=400, detail="invalid lesson id")
    if not body.activities:
        raise HTTPException(status_code=400, detail="lesson needs at least one activity")
    for index, activity in enumerate(body.activities):
        kind = activity.get("type")
        if kind not in ACTIVITY_TYPES:
            raise HTTPException(status_code=400, detail=f"activity {index}: unknown type")
        if not str(activity.get("prompt", "")).strip():
            raise HTTPException(status_code=400, detail=f"activity {index}: prompt required")
        if kind == "choice":
            options = activity.get("options") or []
            answer = activity.get("answer")
            if not options or not isinstance(answer, int) or not 0 <= answer < len(options):
                raise HTTPException(status_code=400, detail=f"activity {index}: invalid choice answer")
        if kind == "fill":
            answers = activity.get("answer")
            if not isinstance(answers, list) or not answers:
                raise HTTPException(status_code=400, detail=f"activity {index}: fill answer must be a list")
        if kind == "order":
            items = activity.get("items") or []
            answer = activity.get("answer")
            if not items or not isinstance(answer, list) or sorted(answer) != sorted(items):
                raise HTTPException(status_code=400, detail=f"activity {index}: order answer must match items")
        if kind == "retell" and not isinstance(activity.get("keywords"), list):
            raise HTTPException(status_code=400, detail=f"activity {index}: retell keywords required")
        if kind == "listen":
            if not str(activity.get("audio", "")).strip():
                raise HTTPException(status_code=400, detail=f"activity {index}: listen audio required")
            question = activity.get("question") or {}
            question_type = question.get("type")
            if question_type not in {"choice", "fill"}:
                raise HTTPException(status_code=400, detail=f"activity {index}: listen question type required")
            if question_type == "choice":
                options = question.get("options") or []
                answer = question.get("answer")
                if not options or not isinstance(answer, int) or not 0 <= answer < len(options):
                    raise HTTPException(status_code=400, detail=f"activity {index}: invalid listen choice answer")
            if question_type == "fill":
                answers = question.get("answer")
                if not isinstance(answers, list) or not answers:
                    raise HTTPException(status_code=400, detail=f"activity {index}: listen fill answer must be a list")
        if kind == "shadow":
            keywords = activity.get("keywords")
            if not isinstance(keywords, list) or not keywords:
                raise HTTPException(status_code=400, detail=f"activity {index}: shadow keywords required")


def admin_lesson(row) -> dict:
    return {
        "id": row["id"],
        "track": row["track"],
        "title": row["title"],
        "subtitle": row["subtitle"],
        "cefr": row["cefr"],
        "minutes": row["minutes"],
        "sort": row["sort"],
        "status": row["status"],
        "objectives": json.loads(row["objectives"]),
        "activities": json.loads(row["activities"]),
        "updated_at": row["updated_at"],
    }


@app.get("/api/admin/lessons")
def admin_lessons(admin=Depends(require_admin)) -> dict:
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM lessons ORDER BY track, sort").fetchall()
    return {"lessons": [admin_lesson(row) for row in rows]}


@app.post("/api/admin/lessons")
def admin_create_lesson(body: LessonIn, admin=Depends(require_admin)) -> dict:
    validate_lesson(body)
    with get_db() as conn:
        if conn.execute("SELECT 1 FROM lessons WHERE id = ?", (body.id,)).fetchone():
            raise HTTPException(status_code=409, detail="lesson id already exists")
        conn.execute(
            "INSERT INTO lessons (id, track, title, subtitle, cefr, minutes, sort, status, objectives, activities, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, 'draft', ?, ?, ?)",
            (
                body.id,
                body.track,
                body.title,
                body.subtitle,
                body.cefr,
                body.minutes,
                body.sort,
                json.dumps(body.objectives, ensure_ascii=False),
                json.dumps(body.activities, ensure_ascii=False),
                now_iso(),
            ),
        )
        row = conn.execute("SELECT * FROM lessons WHERE id = ?", (body.id,)).fetchone()
    return {"lesson": admin_lesson(row)}


@app.put("/api/admin/lessons/{lesson_id}")
def admin_update_lesson(lesson_id: str, body: LessonIn, admin=Depends(require_admin)) -> dict:
    if body.id != lesson_id:
        raise HTTPException(status_code=400, detail="id mismatch")
    validate_lesson(body)
    with get_db() as conn:
        if not conn.execute("SELECT 1 FROM lessons WHERE id = ?", (lesson_id,)).fetchone():
            raise HTTPException(status_code=404, detail="lesson not found")
        conn.execute(
            "UPDATE lessons SET track = ?, title = ?, subtitle = ?, cefr = ?, minutes = ?, sort = ?,"
            " objectives = ?, activities = ?, updated_at = ? WHERE id = ?",
            (
                body.track,
                body.title,
                body.subtitle,
                body.cefr,
                body.minutes,
                body.sort,
                json.dumps(body.objectives, ensure_ascii=False),
                json.dumps(body.activities, ensure_ascii=False),
                now_iso(),
                lesson_id,
            ),
        )
        row = conn.execute("SELECT * FROM lessons WHERE id = ?", (lesson_id,)).fetchone()
    return {"lesson": admin_lesson(row)}


@app.post("/api/admin/lessons/{lesson_id}/publish")
def admin_publish_lesson(lesson_id: str, body: PublishIn, admin=Depends(require_admin)) -> dict:
    with get_db() as conn:
        row = conn.execute("SELECT * FROM lessons WHERE id = ?", (lesson_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="lesson not found")
        if body.published and not json.loads(row["activities"]):
            raise HTTPException(status_code=400, detail="cannot publish an empty lesson")
        conn.execute(
            "UPDATE lessons SET status = ?, updated_at = ? WHERE id = ?",
            ("published" if body.published else "draft", now_iso(), lesson_id),
        )
        row = conn.execute("SELECT * FROM lessons WHERE id = ?", (lesson_id,)).fetchone()
    return {"lesson": admin_lesson(row)}


@app.delete("/api/admin/lessons/{lesson_id}")
def admin_delete_lesson(lesson_id: str, admin=Depends(require_admin)) -> dict:
    with get_db() as conn:
        row = conn.execute("SELECT status FROM lessons WHERE id = ?", (lesson_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="lesson not found")
        if row["status"] == "published":
            raise HTTPException(status_code=409, detail="unpublish before deleting")
        conn.execute("DELETE FROM lessons WHERE id = ?", (lesson_id,))
    return {"ok": True}
