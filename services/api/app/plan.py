from datetime import datetime, timedelta, timezone

CEFR_ORDER = {"A1": 0, "A2": 1, "B1": 2, "B2": 3, "C1": 4, "C2": 5}
GOAL_TRACK = {"kaoyan": "kaoyan", "workplace": "workplace", "travel": "travel", "daily": "daily"}
GOAL_LABEL = {"kaoyan": "考研", "workplace": "职场", "travel": "旅行", "daily": "日常"}
PERSONAS = {
    "kaoyan": ("sam", "Sam", "复试口语"),
    "workplace": ("alex", "Alex", "会议表达"),
    "travel": ("mia", "Mia", "旅行场景"),
    "daily": ("alex", "Alex", "日常闲聊"),
}


def _level(value: str | None) -> int:
    return CEFR_ORDER.get((value or "B1").upper(), 2)


def _recent_attempts(attempts: list[dict], now: datetime) -> list[dict]:
    cutoff = (now - timedelta(days=14)).isoformat()
    return [item for item in attempts if str(item.get("completed_at") or "") >= cutoff]


def _accuracy(attempts: list[dict]) -> int | None:
    scores = [float(item["score"]) for item in attempts if item.get("score") is not None]
    if not scores:
        return None
    return int(round(sum(scores) / len(scores)))


def _latest_scores(attempts: list[dict]) -> dict[str, float]:
    latest: dict[str, float] = {}
    for item in sorted(attempts, key=lambda row: str(row.get("completed_at") or "")):
        if item.get("lesson_id") and item.get("score") is not None:
            latest[item["lesson_id"]] = float(item["score"])
    return latest


def _lesson_task(
    goal: str,
    cefr: str,
    lessons: list[dict],
    attempts: list[dict],
    accuracy: int | None,
) -> dict:
    track = GOAL_TRACK.get(goal, "daily")
    label = GOAL_LABEL.get(goal, "日常")
    pool = [item for item in lessons if item.get("track") == track] or list(lessons)
    if not pool:
        return {
            "id": "lesson",
            "kind": "lesson",
            "title": "浏览课程目录",
            "reason": "课程数据还没准备好，先浏览课程目录选一节。",
            "href": "/learn",
            "lesson_id": None,
        }

    completed = {item["lesson_id"] for item in attempts if item.get("lesson_id")}
    level = _level(cefr)
    candidates = [item for item in pool if item.get("id") not in completed]
    if candidates:
        candidates.sort(
            key=lambda item: (abs(_level(item.get("cefr")) - level), item.get("sort") or 0, item["id"])
        )
        lesson = candidates[0]
        if not attempts:
            reason = f"还没有学习记录，从{label}轨道的第一节课开始。"
        elif accuracy is not None:
            reason = (
                f"你的目标是{label}，最近 14 天平均 {accuracy} 分；"
                f"这节 {lesson.get('cefr', 'B1')} 课还没完成，难度贴近当前水平。"
            )
        else:
            reason = f"最近 14 天没有新记录，从这节 {lesson.get('cefr', 'B1')} 课继续。"
        return {
            "id": "lesson",
            "kind": "lesson",
            "title": f"学习「{lesson['title']}」",
            "reason": reason,
            "href": f"/learn/{lesson['id']}",
            "lesson_id": lesson["id"],
        }

    scores = _latest_scores(attempts)
    scored = [item for item in pool if item["id"] in scores]
    if scored:
        lesson = min(scored, key=lambda item: (scores[item["id"]], -(item.get("sort") or 0)))
        return {
            "id": "lesson",
            "kind": "lesson",
            "title": f"复习「{lesson['title']}」",
            "reason": (
                f"目标轨道已学完，这节 {lesson.get('cefr', 'B1')} 课最近得分 "
                f"{int(scores[lesson['id']])}，再练一次巩固。"
            ),
            "href": f"/learn/{lesson['id']}",
            "lesson_id": lesson["id"],
        }

    lesson = pool[0]
    return {
        "id": "lesson",
        "kind": "lesson",
        "title": f"学习「{lesson['title']}」",
        "reason": f"从{label}轨道的第一节课开始。",
        "href": f"/learn/{lesson['id']}",
        "lesson_id": lesson["id"],
    }


def _tutor_task(goal: str, accuracy: int | None, streak: int) -> dict:
    persona, name, scene = PERSONAS.get(goal, PERSONAS["daily"])
    streak_text = f"已连续学习 {streak} 天" if streak > 0 else "今天开始也不晚"
    accuracy_text = (
        f"最近 14 天平均 {accuracy} 分" if accuracy is not None else "还没有最近 14 天的学习记录"
    )
    return {
        "id": "tutor",
        "kind": "tutor",
        "title": f"和 {name} 练 5 分钟{scene}",
        "reason": f"{streak_text}，{accuracy_text}；用{scene}把今天的内容说出来。",
        "href": f"/tutor?persona={persona}",
        "persona": persona,
    }


def build_plan(
    *,
    goal: str,
    cefr: str,
    lessons: list[dict],
    attempts: list[dict],
    due_reviews: int,
    streak: int,
    now: datetime | None = None,
) -> dict:
    moment = now or datetime.now(timezone.utc)
    recent = _recent_attempts(attempts, moment)
    accuracy = _accuracy(recent)
    tasks: list[dict] = []
    if due_reviews > 0:
        tasks.append(
            {
                "id": "review",
                "kind": "review",
                "title": f"复习 {due_reviews} 道到期错题",
                "reason": f"今天有 {due_reviews} 道错题到期，先巩固再学新内容。",
                "href": "/review",
                "count": due_reviews,
            }
        )
    tasks.append(_lesson_task(goal, cefr, lessons, attempts, accuracy))
    tasks.append(_tutor_task(goal, accuracy, streak))
    return {"tasks": tasks, "source": "rules", "goal": goal, "cefr": cefr}
