import logging
from typing import Any

from app.core.config import get_settings
from app.queue.redis_streams import RedisStreams

logger = logging.getLogger("cirrus.events")


def publish_event(event_type: str, fields: dict[str, Any]) -> str | None:
    settings = get_settings()
    if not settings.redis_url:
        return None
    try:
        redis = RedisStreams(settings.redis_url, settings.redis_stream)
        return redis.publish(event_type, fields)
    except Exception as exc:
        logger.warning(
            "Redis event publication failed",
            extra={"event_type": event_type, "error": str(exc)[:500]},
        )
        return None
