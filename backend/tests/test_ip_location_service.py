"""Tests for public IP geolocation lookup and local classification."""
import json

import pytest

from app.config import settings
from app.services import ip_location_service


class FakeResponse:
    def __init__(self, payload):
        self._data = json.dumps(payload).encode("utf-8")

    def read(self):
        return self._data

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


@pytest.fixture(autouse=True)
def _clear_ip_location_cache():
    ip_location_service.clear_cache()
    yield
    ip_location_service.clear_cache()


def test_resolve_locations_classifies_local_and_batches_public(monkeypatch):
    calls = []

    def fake_urlopen(req, timeout=0):
        calls.append((req.full_url, json.loads(req.data.decode()), timeout))
        return FakeResponse([
            {"status": "success", "query": "8.8.8.8", "country": "美国", "regionName": "加利福尼亚州", "city": "山景城"},
            {"status": "success", "query": "1.1.1.1", "country": "澳大利亚", "regionName": "", "city": ""},
        ])

    monkeypatch.setattr(ip_location_service, "urlopen", fake_urlopen)
    result = ip_location_service.resolve_locations([
        "127.0.0.1", "10.0.0.8", "8.8.8.8", "1.1.1.1", "8.8.8.8", "bad-ip",
    ])
    assert result["127.0.0.1"] == "本机"
    assert result["10.0.0.8"] == "内网"
    assert result["8.8.8.8"] == "美国 加利福尼亚州 山景城"
    assert result["1.1.1.1"] == "澳大利亚"
    assert result["bad-ip"] == "未知"
    assert len(calls) == 1
    assert calls[0][0] == settings.ip_geolocation_api_url
    assert calls[0][1] == ["8.8.8.8", "1.1.1.1"]
    assert calls[0][2] == settings.ip_geolocation_timeout_seconds

    # Cached public results should not trigger another outbound request.
    assert ip_location_service.resolve_locations(["8.8.8.8"]) == {"8.8.8.8": "美国 加利福尼亚州 山景城"}
    assert len(calls) == 1


def test_resolve_locations_splits_large_batches(monkeypatch):
    calls = []

    def fake_urlopen(req, timeout=0):
        ips = json.loads(req.data.decode())
        calls.append(ips)
        return FakeResponse([
            {"status": "success", "query": ip, "country": "美国", "regionName": "", "city": ""}
            for ip in ips
        ])

    monkeypatch.setattr(ip_location_service, "urlopen", fake_urlopen)
    ips = [f"8.8.8.{index}" for index in range(1, 102)]
    result = ip_location_service.resolve_locations(ips)
    assert len(result) == 101
    assert all(value == "美国" for value in result.values())
    assert [len(chunk) for chunk in calls] == [100, 1]


def test_resolve_locations_failure_cooldown_and_cache_reset(monkeypatch):
    calls = []

    def failing_urlopen(req, timeout=0):
        calls.append(json.loads(req.data.decode()))
        raise OSError("network unavailable")

    monkeypatch.setattr(ip_location_service, "urlopen", failing_urlopen)
    assert ip_location_service.resolve_locations(["8.8.8.8"]) == {"8.8.8.8": "未知"}
    assert len(calls) == 1
    # During cooldown new public IPs return immediately without outbound attempts.
    assert ip_location_service.resolve_locations(["1.1.1.1"]) == {"1.1.1.1": "未知"}
    assert len(calls) == 1
    ip_location_service.clear_cache()
    assert ip_location_service.resolve_locations(["1.1.1.1"]) == {"1.1.1.1": "未知"}
    assert len(calls) == 2


def test_resolve_locations_disabled_and_unexpected_response(monkeypatch):
    calls = []
    monkeypatch.setattr(settings, "ip_geolocation_enabled", False)
    monkeypatch.setattr(ip_location_service, "urlopen", lambda *a, **k: calls.append(1))
    result = ip_location_service.resolve_locations(["8.8.8.8", "127.0.0.1"])
    assert result == {"8.8.8.8": "未启用", "127.0.0.1": "本机"}
    assert not calls

    monkeypatch.setattr(settings, "ip_geolocation_enabled", True)
    monkeypatch.setattr(
        ip_location_service,
        "urlopen",
        lambda req, timeout=0: FakeResponse([
            {"status": "fail", "query": "8.8.8.8", "message": "reserved range"},
            {"status": "success", "country": "中国"},
        ]),
    )
    assert ip_location_service.resolve_locations(["9.9.9.9", "1.1.1.1"]) == {
        "9.9.9.9": "未知",
        "1.1.1.1": "未知",
    }
