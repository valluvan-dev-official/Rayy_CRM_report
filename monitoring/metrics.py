from django.core.cache import cache

_METRICS_TTL_SECONDS = 24 * 60 * 60  # rolling 24h counters


def _incr(key: str, amount: int = 1) -> None:
    try:
        cache.incr(key, amount)
    except ValueError:
        cache.set(key, amount, timeout=_METRICS_TTL_SECONDS)


def record_cache_result(hit: bool) -> None:
    _incr("metrics:cache:hits" if hit else "metrics:cache:misses")


def record_api_latency(endpoint: str, latency_ms: float) -> None:
    cache.set(f"metrics:latency:{endpoint}", latency_ms, timeout=_METRICS_TTL_SECONDS)
    _incr(f"metrics:latency_count:{endpoint}")


def record_token_refresh_latency(latency_ms: float) -> None:
    cache.set("metrics:oauth:last_refresh_latency_ms", latency_ms, timeout=_METRICS_TTL_SECONDS)
    _incr("metrics:oauth:refresh_count")


def get_snapshot() -> dict:
    hits = cache.get("metrics:cache:hits", 0) or 0
    misses = cache.get("metrics:cache:misses", 0) or 0
    total = hits + misses
    hit_ratio = round(hits / total, 4) if total else None

    return {
        "cache_hit_ratio": hit_ratio,
        "cache_hits": hits,
        "cache_misses": misses,
        "oauth_refresh_count": cache.get("metrics:oauth:refresh_count", 0) or 0,
        "oauth_last_refresh_latency_ms": cache.get("metrics:oauth:last_refresh_latency_ms"),
    }
