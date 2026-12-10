from typing import Any, cast


class RedisStreams:
    """Optional Redis Streams transport for external event consumers."""

    def __init__(self, url: str, stream: str = "cirrus:events"):
        try:
            from redis import Redis
        except ImportError as exc:
            raise RuntimeError(
                "Install CIRRUS-K with the 'redis' extra to use Redis Streams"
            ) from exc
        self.client = Redis.from_url(url, decode_responses=True)
        self.stream = stream

    def publish(self, event_type: str, fields: dict[str, Any]) -> str:
        payload: dict[Any, Any] = {
            "type": event_type,
            **{key: str(value) for key, value in fields.items()},
        }
        return cast(str, self.client.xadd(self.stream, payload))

    def read_group(
        self, group: str, consumer: str, count: int = 10, block_ms: int = 1000
    ) -> list[tuple[str, list[tuple[str, dict[str, str]]]]]:
        try:
            self.client.xgroup_create(self.stream, group, id="0", mkstream=True)
        except Exception as exc:
            if "BUSYGROUP" not in str(exc):
                raise
        result = self.client.xreadgroup(
            group, consumer, {self.stream: ">"}, count=count, block=block_ms
        )
        return cast(
            list[tuple[str, list[tuple[str, dict[str, str]]]]],
            result,
        )
