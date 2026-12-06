import time
from collections import defaultdict, deque

_hits: dict[str, deque] = defaultdict(deque)


def allow(key: str, limit: int = 5, window: int = 300) -> bool:
    now = time.monotonic()
    queue = _hits[key]
    while queue and now - queue[0] > window:
        queue.popleft()
    if len(queue) >= limit:
        return False
    queue.append(now)
    return True


def reset() -> None:
    _hits.clear()
