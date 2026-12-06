PERSONAS = {
    "sam": {
        "name": "Sam",
        "role": "复试考官",
        "tagline": "按评分标准追问，结束后给分项反馈",
        "color": "#e4572e",
        "opening": "Good afternoon. Please take a seat. Could you briefly introduce yourself and your research interest?",
        "stages": [
            "Why did you choose this field?",
            "What was the biggest challenge in your project, and how did you handle it?",
            "If you had one more year, what would you research next?",
        ],
        "closing": "Thank you. Overall your answers were clear. Work on linking ideas with 'because' and 'which means', and slow down when you explain data.",
    },
    "alex": {
        "name": "Alex",
        "role": "同事",
        "tagline": "会议里会打断、会追问的同事",
        "color": "#2f6f4e",
        "opening": "Hey, before we start the meeting — can you give me a quick update on the launch?",
        "stages": [
            "What's blocking us right now?",
            "If we move the deadline to Friday, what would you cut?",
            "Who needs to sign off, and by when?",
        ],
        "closing": "Got it. Next time, lead with the headline first, then the details. That will make your updates much sharper.",
    },
    "mia": {
        "name": "Mia",
        "role": "旅伴",
        "tagline": "在机场、酒店、餐厅陪你练",
        "color": "#3b5bdb",
        "opening": "We just landed. Could you ask the staff where the connecting gate is?",
        "stages": [
            "Now ask if we can check in early at the hotel.",
            "The room is noisy. Ask for another room.",
            "Let's order dinner — ask what's good and mention you can't eat nuts.",
        ],
        "closing": "Nice work. You handled the basics. Practice saying the key question in one breath, without translating in your head.",
    },
}

TIPS = [
    ("i am agree", "Quick tip: say 'I agree', not 'I am agree'."),
    ("discuss about", "Quick tip: 'discuss' takes no 'about' — 'discuss the plan'."),
    ("very much like", "Quick tip: 'I really like...' sounds more natural than 'very much like'."),
    ("how to say", "Quick tip: ask 'How do you say ... in English?'"),
    ("i very", "Quick tip: 'I'm very...' or 'I really...' — don't drop the verb."),
]


def _tip_for(text: str) -> str | None:
    lowered = text.lower()
    for pattern, tip in TIPS:
        if pattern in lowered:
            return tip
    return None


def start(persona: str) -> dict:
    data = PERSONAS.get(persona, PERSONAS["sam"])
    return {
        "persona": persona if persona in PERSONAS else "sam",
        "name": data["name"],
        "role": data["role"],
        "tagline": data["tagline"],
        "color": data["color"],
        "reply": data["opening"],
        "stage": 0,
        "total_stages": len(data["stages"]),
        "done": False,
        "tip": None,
    }


def turn(persona: str, stage: int, text: str) -> dict:
    data = PERSONAS.get(persona, PERSONAS["sam"])
    stages = data["stages"]
    tip = _tip_for(text)
    if stage >= len(stages):
        return {
            "reply": data["closing"],
            "stage": stage,
            "done": True,
            "tip": tip,
        }
    reply = stages[stage]
    next_stage = stage + 1
    done = next_stage >= len(stages)
    if done:
        reply = f"{reply}\n\n(After you answer, I'll give you feedback.)"
    return {
        "reply": reply,
        "stage": next_stage,
        "done": done,
        "tip": tip,
    }
