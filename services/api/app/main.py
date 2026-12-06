import json
import random
import re
import secrets
import uuid
from datetime import datetime, timedelta
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from . import tutor_engine
from .db import (
    award_bonuses,
    daily_tasks,
    get_db,
    init_db,
    record_activity,
    today_str,
    touch_streak,
    week_key,
)
from .security import hash_password, verify_password

app = FastAPI(title="YiYaYo API", version="0.2.0")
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


def get_user(token: str = Depends(get_token)) -> dict:
    with get_db() as conn:
        row = conn.execute(
            "SELECT u.* FROM tokens t JOIN users u ON u.id = t.user_id WHERE t.token = ?", (token,)
        ).fetchone()
    if not row:
        raise HTTPException(status_code=401, detail="invalid token")
    return dict(row)


def issue_token(conn, user_id: int) -> str:
    token = secrets.token_urlsafe(24)
    now = datetime.utcnow()
    conn.execute(
        "INSERT INTO tokens (token, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
        (token, user_id, now.isoformat(), (now + timedelta(days=30)).isoformat()),
    )
    return token


def create_user(conn, *, name: str, email: str | None, password_hash: str | None, is_guest: bool, goal: str, cefr: str) -> int:
    cur = conn.execute(
        "INSERT INTO users (name, email, password_hash, is_guest, region, cefr, goal, plan, created_at)"
        " VALUES (?, ?, ?, ?, 'CN', ?, ?, 'free', ?)",
        (name, email, password_hash, 1 if is_guest else 0, cefr, goal, datetime.utcnow().isoformat()),
    )
    return cur.lastrowid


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
    return {"ok": True, "service": "yiyayo-api", "version": "0.2.0", "time": datetime.utcnow().isoformat()}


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
        score = max(0, min(100, body.score))
        xp = 20 + score // 5
        streak = touch_streak(conn, user["id"])
        conn.execute(
            "INSERT INTO attempts (user_id, lesson_id, score, xp, completed_at) VALUES (?, ?, ?, ?, ?)",
            (user["id"], lesson_id, score, xp, datetime.utcnow().isoformat()),
        )
        conn.execute("UPDATE users SET xp = xp + ? WHERE id = ?", (xp, user["id"]))
        record_activity(conn, user["id"], lessons=1, xp=xp)
        activity = award_bonuses(conn, user["id"])
        updated = conn.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()
    return {
        "xp_earned": xp,
        "score": score,
        "streak": streak,
        "user": public_user(updated),
        "today": {"tasks": daily_tasks(activity), "xp": activity["xp"]},
    }


@app.post("/api/tutor/sessions")
def tutor_start(body: TutorStartIn, user=Depends(get_user)) -> dict:
    return tutor_engine.start(body.persona)


@app.post("/api/tutor/turn")
def tutor_turn(body: TutorTurnIn, user=Depends(get_user)) -> dict:
    with get_db() as conn:
        record_activity(conn, user["id"], tutor_turns=1)
        activity = award_bonuses(conn, user["id"])
    result = tutor_engine.turn(body.persona, body.stage, body.text)
    result["today"] = {"tasks": daily_tasks(activity), "xp": activity["xp"]}
    return result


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


def week_start() -> str:
    from datetime import date

    return (date.today() - timedelta(days=date.today().weekday())).isoformat()


@app.get("/api/growth/today")
def growth_today(user=Depends(get_user)) -> dict:
    with get_db() as conn:
        row = record_activity(conn, user["id"])
        week_xp = conn.execute(
            "SELECT COALESCE(SUM(xp), 0) AS xp FROM daily_activity WHERE user_id = ? AND day >= ?",
            (user["id"], week_start()),
        ).fetchone()["xp"]
    return {
        "date": today_str(),
        "tasks": daily_tasks(row),
        "lessons": row["lessons"],
        "answers": row["answers"],
        "tutor_turns": row["tutor_turns"],
        "xp": row["xp"],
        "week_xp": week_xp,
        "streak": user["streak"],
        "freeze_cards": user["freeze_cards"],
    }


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
                datetime.utcnow().isoformat(),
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
            (json.dumps(detail, ensure_ascii=False), correct, score, datetime.utcnow().isoformat(), exam_id),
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
    }
