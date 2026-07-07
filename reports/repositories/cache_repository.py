from typing import Callable

from django.core.cache import cache

from monitoring.metrics import record_cache_result

CACHE_KEY_PREFIX = "zoho"


def build_key(*parts: str) -> str:
    return ":".join([CACHE_KEY_PREFIX, *parts])


class CacheRepository:
    """
    Thin wrapper around Django's Redis cache backend. Centralizes the
    get-or-set pattern used by every report service so cache key naming and
    TTL handling stay consistent across modules.
    """

    def get(self, key: str):
        return cache.get(key)

    def set(self, key: str, value, ttl: int) -> None:
        cache.set(key, value, timeout=ttl)

    def delete(self, key: str) -> None:
        cache.delete(key)

    def get_or_set(self, key: str, ttl: int, fn: Callable[[], object]) -> tuple[object, bool]:
        """Returns (value, was_cached)."""
        cached_value = self.get(key)
        if cached_value is not None:
            record_cache_result(hit=True)
            return cached_value, True

        fresh_value = fn()
        self.set(key, fresh_value, ttl)
        record_cache_result(hit=False)
        return fresh_value, False

    def clear_prefix(self, prefix: str) -> None:
        """
        Best-effort deletion of all keys under a prefix. Used by the periodic
        clean_expired_cache Celery task; relies on django-redis's delete_pattern.
        """
        try:
            cache.delete_pattern(f"{build_key(prefix)}*")
        except AttributeError:
            # Cache backend doesn't support pattern deletion (e.g. in tests
            # with LocMemCache) — safe to skip, TTLs will expire naturally.
            pass
