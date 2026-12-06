import logging
import os

logger = logging.getLogger("yiyayo.mail")


def expose_tokens() -> bool:
    return os.environ.get("YIYAYO_EXPOSE_TOKENS", "0") == "1" or os.environ.get("YIYAYO_DEV", "0") == "1"


def send(to: str, subject: str, body: str) -> bool:
    logger.info("email to=%s subject=%s body=%s", to, subject, body)
    return True
