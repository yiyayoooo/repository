import json
import re
import secrets
from datetime import datetime, timedelta
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from .db import get_db, init_db, touch_streak
from . import tutor_engine

app = FastAPI(title="YiYaYo API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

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


class DemoLogin(BaseModel):
    name: str = "学习者"
    goal: str = "kaoyan"
    cefr: str = "B1"


class AnswerIn(BaseModel):
    activity_index: int
    answer: Any


class CompleteIn(BaseModel):
    score: int


class TutorStartIn(BaseModel):
    persona: str = "sam"


class TutorTurnIn(BaseModel):
    text: str
    persona: str = "sam"
    stage: int = 0


class SubscribeIn(BaseModel):
    plan: str


def normalize(text: str) -> str:
    return re.sub(r"[^a-z0-9\u4e00-\u9fff ]", "", str(text).lower()).strip()


def public_user(row) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "region": row["region"],
        "cefr": row["cefr"],
        "goal": row["goal"],
        "plan": row["plan"],
        "xp": row["xp"],
        "streak": row["streak"],
        "last_study": row["last_study"],
    }


def get_user(authorization: str = Header(default="")) -> dict:
    token = authorization.replace("Bearer ", "").strip()
    if not token:
        raise HTTPException(status_code=401, detail="missing token")
    with get_db() as conn:
        row = conn.execute(
            "SELECT u.* FROM tokens t JOIN users u ON u.id = t.user_id WHERE t.token = ?", (token,)
        ).fetchone()
    if not row:
        raise HTTPException(status_code=401, detail="invalid token")
    return dict(row)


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
    }


@app.on_event("startup")
def startup() -> None:
    init_db()


@app.get("/api/health")
def health() -> dict:
    return {"ok": True, "service": "yiyayo-api", "time": datetime.utcnow().isoformat()}


@app.post("/api/auth/demo")
def demo_login(body: DemoLogin) -> dict:
    now = datetime.utcnow().isoformat()
    token = secrets.token_urlsafe(24)
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO users (name, region, cefr, goal, plan, created_at) VALUES (?, 'CN', ?, ?, 'free', ?)",
            (body.name.strip() or "学习者", body.cefr, body.goal, now),
        )
        user_id = cur.lastrowid
        conn.execute("INSERT INTO tokens (token, user_id, created_at) VALUES (?, ?, ?)", (token, user_id, now))
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return {"token": token, "user": public_user(row)}


@app.get("/api/me")
def me(user=Depends(get_user)) -> dict:
    with get_db() as conn:
        attempts = conn.execute(
            "SELECT lesson_id, score, completed_at FROM attempts WHERE user_id = ? ORDER BY id DESC",
            (user["id"],),
        ).fetchall()
        total_lessons = conn.execute("SELECT COUNT(*) AS c FROM lessons").fetchone()["c"]
    return {
        "user": public_user(user),
        "attempts": [dict(a) for a in attempts],
        "completed_lessons": len({a["lesson_id"] for a in attempts}),
        "total_lessons": total_lessons,
    }


@app.get("/api/catalog/tracks")
def tracks() -> dict:
    with get_db() as conn:
        rows = conn.execute(
            "SELECT track, COUNT(*) AS lessons FROM lessons GROUP BY track ORDER BY MIN(sort)"
        ).fetchall()
    meta = {
        "kaoyan": {"name": "考研英语二", "desc": "长难句、熟词僻义、复试口语", "color": "#e4572e"},
        "workplace": {"name": "职场英语", "desc": "会议、邮件、面试", "color": "#2f6f4e"},
        "travel": {"name": "旅游英语", "desc": "机场、酒店、餐厅", "color": "#3b5bdb"},
        "daily": {"name": "日常口语", "desc": "社交、兴趣、生活", "color": "#8a5a2b"},
    }
    return {
        "tracks": [
            {"id": r["track"], "lessons": r["lessons"], **meta.get(r["track"], {"name": r["track"], "desc": "", "color": "#666"})}
            for r in rows
        ]
    }


@app.get("/api/catalog/lessons")
def lessons(track: str | None = None) -> dict:
    with get_db() as conn:
        if track:
            rows = conn.execute("SELECT * FROM lessons WHERE track = ? ORDER BY sort", (track,)).fetchall()
        else:
            rows = conn.execute("SELECT * FROM lessons ORDER BY track, sort").fetchall()
    return {"lessons": [lesson_row(r) for r in rows]}


@app.get("/api/lessons/{lesson_id}")
def lesson(lesson_id: str) -> dict:
    with get_db() as conn:
        row = conn.execute("SELECT * FROM lessons WHERE id = ?", (lesson_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="lesson not found")
    data = lesson_row(row)
    data["activities"] = json.loads(row["activities"])
    return data


def grade(activity: dict, answer: Any) -> dict:
    kind = activity["type"]
    if kind == "choice":
        correct = int(answer) == int(activity["answer"]) if str(answer).isdigit() else False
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
    else:
        correct = False
        score = 0
        expected = ""
    return {
        "correct": correct,
        "score": score,
        "expected": expected,
        "explain": activity.get("explain", ""),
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
    result["activity_index"] = body.activity_index
    return result


@app.post("/api/lessons/{lesson_id}/complete")
def complete(lesson_id: str, body: CompleteIn, user=Depends(get_user)) -> dict:
    with get_db() as conn:
        row = conn.execute("SELECT * FROM lessons WHERE id = ?", (lesson_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="lesson not found")
        score = max(0, min(100, body.score))
        xp = 20 + score // 5
        streak = touch_streak(conn, user["id"])
        conn.execute(
            "INSERT INTO attempts (user_id, lesson_id, score, xp, completed_at) VALUES (?, ?, ?, ?, ?)",
            (user["id"], lesson_id, score, xp, datetime.utcnow().isoformat()),
        )
        conn.execute("UPDATE users SET xp = xp + ? WHERE id = ?", (xp, user["id"]))
        updated = conn.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()
    return {"xp_earned": xp, "score": score, "streak": streak, "user": public_user(updated)}


@app.post("/api/tutor/sessions")
def tutor_start(body: TutorStartIn, user=Depends(get_user)) -> dict:
    return tutor_engine.start(body.persona)


@app.post("/api/tutor/turn")
def tutor_turn(body: TutorTurnIn, user=Depends(get_user)) -> dict:
    return tutor_engine.turn(body.persona, body.stage, body.text)


@app.get("/api/plans")
def plans() -> dict:
    return {"plans": PLANS}


@app.post("/api/subscribe")
def subscribe(body: SubscribeIn, user=Depends(get_user)) -> dict:
    if body.plan not in {"free", "plus", "pro"}:
        raise HTTPException(status_code=400, detail="unknown plan")
    now = datetime.utcnow()
    with get_db() as conn:
        conn.execute("UPDATE users SET plan = ? WHERE id = ?", (body.plan, user["id"]))
        if body.plan != "free":
            conn.execute(
                "INSERT INTO subscriptions (user_id, plan, status, started_at, expires_at) VALUES (?, ?, 'active', ?, ?)",
                (user["id"], body.plan, now.isoformat(), (now + timedelta(days=30)).isoformat()),
            )
        updated = conn.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()
    return {"user": public_user(updated), "plan": body.plan}


@app.get("/api/admin/stats")
def admin_stats() -> dict:
    with get_db() as conn:
        users = conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
        attempts = conn.execute("SELECT COUNT(*) AS c, AVG(score) AS avg FROM attempts").fetchone()
        plans = conn.execute("SELECT plan, COUNT(*) AS c FROM users GROUP BY plan").fetchall()
        lessons = conn.execute("SELECT track, COUNT(*) AS c FROM lessons GROUP BY track").fetchall()
        recent = conn.execute(
            "SELECT u.name, a.lesson_id, a.score, a.completed_at FROM attempts a JOIN users u ON u.id = a.user_id ORDER BY a.id DESC LIMIT 10"
        ).fetchall()
    return {
        "users": users,
        "attempts": attempts["c"],
        "avg_score": round(attempts["avg"] or 0, 1),
        "plans": {r["plan"]: r["c"] for r in plans},
        "lessons_by_track": {r["track"]: r["c"] for r in lessons},
        "recent": [dict(r) for r in recent],
    }
