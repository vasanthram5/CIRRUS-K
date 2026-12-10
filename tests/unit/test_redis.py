from app.queue.publisher import publish_event


def test_optional_redis_event_publication(monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "redis_url", "redis://example.invalid:6379/0")
    monkeypatch.setattr(
        "app.queue.publisher.RedisStreams",
        lambda url, stream: type(
            "FakeRedis",
            (),
            {"publish": lambda self, event_type, fields: f"{event_type}:{fields['task_id']}"},
        )(),
    )
    assert publish_event("task.succeeded", {"task_id": "task-1"}) == "task.succeeded:task-1"
