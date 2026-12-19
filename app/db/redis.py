from redis import Redis

from app.core.config import REDIS_URL

redis = Redis.from_url(
    REDIS_URL, decode_responses=True, socket_connect_timeout=1, socket_timeout=1
)
TRENDING = "events:trending"


def detail_key(event_id: int) -> str:
    return f"event:detail:{event_id}"
