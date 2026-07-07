from reports.repositories.cache_repository import CacheRepository, build_key


def test_build_key_joins_parts_with_prefix():
    assert build_key("module", "leads") == "zoho:module:leads"


def test_get_or_set_calls_fn_only_once_when_cached():
    repo = CacheRepository()
    key = build_key("test", "counter")
    call_count = {"n": 0}

    def _fn():
        call_count["n"] += 1
        return ["value"]

    first_value, first_cached = repo.get_or_set(key, ttl=60, fn=_fn)
    second_value, second_cached = repo.get_or_set(key, ttl=60, fn=_fn)

    assert first_cached is False
    assert second_cached is True
    assert first_value == second_value == ["value"]
    assert call_count["n"] == 1


def test_delete_removes_cached_value():
    repo = CacheRepository()
    key = build_key("test", "deletable")
    repo.set(key, "some-value", ttl=60)

    assert repo.get(key) == "some-value"

    repo.delete(key)

    assert repo.get(key) is None
