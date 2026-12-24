"""Public IP geolocation lookup with local/private classification and in-process cache."""
from __future__ import annotations

import ipaddress
import json
import logging
import threading
import time
from collections import OrderedDict
from typing import Iterable
from urllib.request import Request, urlopen

from app.config import settings

logger = logging.getLogger(__name__)

_CACHE_TTL_SECONDS = 24 * 3600
_FAILURE_TTL_SECONDS = 60
_MAX_CACHE_ENTRIES = 20_000
_BATCH_SIZE = 100
_FAILURE_COOLDOWN_SECONDS = 60

_cache_lock = threading.RLock()
_cache: OrderedDict[str, tuple[str, float]] = OrderedDict()
_cooldown_until = 0.0


def clear_cache() -> None:
    global _cooldown_until
    with _cache_lock:
        _cache.clear()
        _cooldown_until = 0.0


def _cache_get(ip: str) -> str | None:
    now = time.monotonic()
    with _cache_lock:
        entry = _cache.get(ip)
        if entry is None:
            return None
        location, expires_at = entry
        if now >= expires_at:
            _cache.pop(ip, None)
            return None
        _cache.move_to_end(ip)
        return location


def _cache_set(ip: str, location: str, ttl: float) -> None:
    with _cache_lock:
        _cache[ip] = (location, time.monotonic() + ttl)
        _cache.move_to_end(ip)
        while len(_cache) > _MAX_CACHE_ENTRIES:
            _cache.popitem(last=False)


def _classify(ip: str) -> str | None:
    """Return a local label, '未知' for invalid input, or None for public IPs."""
    try:
        parsed = ipaddress.ip_address(ip)
    except ValueError:
        return "未知"
    if parsed.is_loopback:
        return "本机"
    if parsed.is_link_local or parsed.is_private:
        return "内网"
    if parsed.is_multicast or parsed.is_reserved or parsed.is_unspecified or not parsed.is_global:
        return "保留地址"
    return None


def _compose_location(item: dict) -> str:
    if item.get("status") != "success":
        return "未知"
    parts = [
        str(item.get(key)).strip()
        for key in ("country", "regionName", "city")
        if isinstance(item.get(key), str) and str(item.get(key)).strip()
    ]
    return " ".join(dict.fromkeys(parts)) or "未知"


def _lookup_batch(ips: list[str]) -> dict[str, str]:
    global _cooldown_until
    if not settings.ip_geolocation_enabled:
        return {ip: "未启用" for ip in ips}
    now = time.monotonic()
    with _cache_lock:
        if now < _cooldown_until:
            return {ip: "未知" for ip in ips}
    payload = json.dumps(ips).encode("utf-8")
    req = Request(
        settings.ip_geolocation_api_url,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "User-Agent": "ops-platform/1.0",
        },
        method="POST",
    )
    try:
        with urlopen(req, timeout=settings.ip_geolocation_timeout_seconds) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        if not isinstance(body, list):
            raise ValueError("unexpected geolocation response")
        result: dict[str, str] = {}
        for item in body:
            if not isinstance(item, dict):
                continue
            ip = item.get("query")
            if isinstance(ip, str):
                result[ip] = _compose_location(item)
        for ip in ips:
            result.setdefault(ip, "未知")
        return result
    except Exception as exc:
        logger.warning("IP geolocation lookup failed: %s", type(exc).__name__)
        with _cache_lock:
            _cooldown_until = time.monotonic() + _FAILURE_COOLDOWN_SECONDS
        return {ip: "未知" for ip in ips}


def resolve_locations(ips: Iterable[str]) -> dict[str, str]:
    unique = list(dict.fromkeys(ip for ip in ips if ip))
    results: dict[str, str] = {}
    missing: list[str] = []
    for ip in unique:
        local = _classify(ip)
        if local is not None:
            results[ip] = local
            continue
        cached = _cache_get(ip)
        if cached is not None:
            results[ip] = cached
            continue
        missing.append(ip)
    for index in range(0, len(missing), _BATCH_SIZE):
        chunk = missing[index:index + _BATCH_SIZE]
        looked_up = _lookup_batch(chunk)
        for ip in chunk:
            location = looked_up.get(ip, "未知")
            ttl = _FAILURE_TTL_SECONDS if location in ("未知", "未启用") else _CACHE_TTL_SECONDS
            _cache_set(ip, location, ttl)
            results[ip] = location
    return results
