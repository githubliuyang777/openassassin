"""Tests for AWS ALB access log S3 query, aggregation and export."""
import csv
import gzip
import io
import json
from datetime import datetime, timedelta, timezone

import pytest
from botocore.exceptions import ClientError

from app.models.user import User
from app.services import alb_log_service, ip_location_service
from app.services.auth_service import create_token, hash_password
from app.schemas import validators as v


def _ts(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


@pytest.fixture(autouse=True)
def _clear_alb_log_cache():
    alb_log_service.clear_cache()
    ip_location_service.clear_cache()
    yield
    alb_log_service.clear_cache()
    ip_location_service.clear_cache()


def _line(
    time_str: str,
    client: str,
    request: str,
    *,
    status: int | str = 200,
    target_status: int | str = 200,
    sent_bytes: int = 100,
    received_bytes: int = 10,
    user_agent: str = "curl/8.0",
) -> str:
    fields = [
        "https", time_str, "app/my-alb/123", client, "10.0.0.5:80",
        "0.001", "0.002", "0.000", str(status), str(target_status),
        str(received_bytes), str(sent_bytes), request, user_agent,
        "-", "arn:aws:elasticloadbalancing:ap-southeast-1:123:targetgroup/x/1",
        "Root=1-abc", "example.com", "-", "1", time_str, "forward", "-", "-",
        "10.0.0.5:80", str(target_status), "-", "-", "abc",
    ]
    out = []
    for index, value in enumerate(fields):
        if index in (12, 13, 15, 17, 18, 19, 20, 22, 23):
            escaped = value.replace("\\", "\\\\").replace('"', '\\"')
            out.append(f'"{escaped}"')
        else:
            out.append(value)
    return " ".join(out)


def _client_error(code: str, status: int) -> ClientError:
    return ClientError(
        {"Error": {"Code": code}, "ResponseMetadata": {"HTTPStatusCode": status}},
        "TestOperation",
    )


class FakeS3:
    def __init__(self, objects=None, *, list_error=None, get_error=None, page_size=1000):
        self.objects = objects or {}
        self.list_error = list_error
        self.get_error = get_error
        self.page_size = page_size
        self.list_calls = []
        self.get_calls = []

    def list_objects_v2(self, Bucket, Prefix="", MaxKeys=1000, ContinuationToken=None):
        self.list_calls.append({
            "Bucket": Bucket, "Prefix": Prefix, "MaxKeys": MaxKeys,
            "ContinuationToken": ContinuationToken,
        })
        if self.list_error:
            raise self.list_error
        keys = sorted(key for key in self.objects if key.startswith(Prefix or ""))
        start = int(ContinuationToken or 0)
        limit = min(int(MaxKeys or 1000), self.page_size)
        page = keys[start:start + limit]
        truncated = start + limit < len(keys)
        result = {
            "Contents": [
                {"Key": key, "Size": len(self.objects[key])}
                for key in page
            ],
            "IsTruncated": truncated,
        }
        if truncated:
            result["NextContinuationToken"] = str(start + limit)
        return result

    def get_object(self, Bucket, Key):
        self.get_calls.append((Bucket, Key))
        if self.get_error:
            raise self.get_error
        if Key not in self.objects:
            raise _client_error("NoSuchKey", 404)
        return {"Body": io.BytesIO(self.objects[Key])}


AWS_CREDENTIAL_VALUE = json.dumps({
    "access_key_id": "AKIAEXAMPLE123456789",
    "secret_access_key": "secret-example-key-value",
    "region": "ap-southeast-1",
})


def _create_aws_credential(client, auth_headers, name="AWS 生产", key="AWS_PROD"):
    resp = client.post(
        "/api/v1/credentials",
        json={"name": name, "key": key, "value": AWS_CREDENTIAL_VALUE, "type": "aws"},
        headers=auth_headers,
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


def _create_source(client, auth_headers, credential_id, **overrides):
    payload = {
        "name": "生产 ALB",
        "credential_id": credential_id,
        "region": "ap-southeast-1",
        "bucket": "my-alb-logs-bucket",
        "prefix": "/AWSLogs/123456789012/elasticloadbalancing/ap-southeast-1/",
    }
    payload.update(overrides)
    resp = client.post("/api/v1/alb-logs/sources", json=payload, headers=auth_headers)
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


class TestAlbValidators:
    def test_s3_bucket(self):
        assert v.clean_s3_bucket("  my-bucket.logs  ") == "my-bucket.logs"
        for bad in ("ab", "My-Bucket", "my_bucket", "-bad-bucket", "bad-", "a..b.com", "192.168.1.1", "bad bucket"):
            with pytest.raises(ValueError):
                v.clean_s3_bucket(bad)

    def test_s3_prefix(self):
        assert v.clean_s3_prefix("/AWSLogs/123/elasticloadbalancing/ap-southeast-1/") == (
            "AWSLogs/123/elasticloadbalancing/ap-southeast-1"
        )
        assert v.clean_s3_prefix("   ") == ""
        for bad in ("/a/../b", "a//b", "a b", "a\\b", "a?b"):
            with pytest.raises(ValueError):
                v.clean_s3_prefix(bad)

    def test_ip_and_time_range(self):
        assert v.clean_ip_address(" 203.0.113.10 ") == "203.0.113.10"
        assert v.clean_ip_address("2001:DB8::1") == "2001:db8::1"
        for bad in ("1.2.3.4/24", "1.2.3.4:80", "example.com", "", "1.2.3.4 5"):
            with pytest.raises(ValueError):
                v.clean_ip_address(bad)
        start, end = v.clean_time_range(
            "2026-01-01T08:00:00+08:00", "2026-01-01T02:00:00Z"
        )
        assert start == datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc)
        assert end == datetime(2026, 1, 1, 2, 0, tzinfo=timezone.utc)
        with pytest.raises(ValueError, match="不能超过7天"):
            v.clean_time_range("2026-01-01T00:00:00Z", "2026-01-09T00:00:00Z")
        with pytest.raises(ValueError, match="晚于"):
            v.clean_time_range("2026-01-01T02:00:00Z", "2026-01-01T02:00:00Z")
        with pytest.raises(ValueError, match="时区"):
            v.clean_time_range("2026-01-01T00:00:00", "2026-01-01T01:00:00Z")


class TestAlbParser:
    def test_parse_standard_line(self):
        line = _line(
            "2026-01-01T00:00:01.123456Z",
            "203.0.113.10:12345",
            "GET https://example.com:443/login?next=/x HTTP/2.0",
            sent_bytes=500,
            user_agent='Mozilla "X"',
        )
        entry = alb_log_service.parse_alb_line(line)
        assert entry is not None
        assert entry.timestamp == datetime(2026, 1, 1, 0, 0, 1, 123456, tzinfo=timezone.utc)
        assert entry.client_ip == "203.0.113.10"
        assert entry.method == "GET"
        assert entry.path == "/login"
        assert entry.query == "next=/x"
        assert entry.uri == "/login?next=/x"
        assert entry.protocol == "HTTP/2.0"
        assert entry.elb_status_code == 200
        assert entry.sent_bytes == 500
        assert entry.user_agent == 'Mozilla "X"'

    def test_parse_ipv6_and_missing_fields(self):
        line = _line(
            "2026-01-01T00:00:01Z",
            "[2001:DB8::1]:443",
            "GET /health HTTP/1.1",
            target_status="-",
            status="-",
        )
        entry = alb_log_service.parse_alb_line(line)
        assert entry is not None
        assert entry.client_ip == "2001:db8::1"
        assert entry.elb_status_code is None
        assert entry.target_status_code is None
        assert entry.uri == "/health"

    def test_parse_malformed_lines(self):
        assert alb_log_service.parse_alb_line("") is None
        assert alb_log_service.parse_alb_line("not a valid log line") is None
        assert alb_log_service.parse_alb_line(
            'https 2026-01-01T00:00:01Z app/alb 1.2.3.4:1 "unterminated'
        ) is None
        long_line = "x" * (alb_log_service.MAX_LINE_LENGTH + 1)
        assert alb_log_service.parse_alb_line(long_line) is None

    def test_key_timestamp_and_alb_key_helpers(self):
        assert alb_log_service._key_timestamp(
            "123_elasticloadbalancing_ap-southeast-1_app.lb_20260101T0010Z_1.2.3.4_abc.log.gz"
        ) == datetime(2026, 1, 1, 0, 10, tzinfo=timezone.utc)
        assert alb_log_service._key_timestamp("x_20260101T001030Z_y.log") == datetime(
            2026, 1, 1, 0, 10, 30, tzinfo=timezone.utc
        )
        assert alb_log_service._key_timestamp("no-timestamp.log") is None
        assert alb_log_service._is_alb_log_key("a/b.log")
        assert alb_log_service._is_alb_log_key("a/b.log.gz")
        assert not alb_log_service._is_alb_log_key("a/b.json")
        assert not alb_log_service._is_alb_log_key("ELBAccessLogTestFile")

    def test_region_prefix_lists_only_relevant_date_dirs(self):
        from types import SimpleNamespace
        source = SimpleNamespace(
            prefix="AWSLogs/123456789012/elasticloadbalancing/ap-southeast-1",
            bucket="my-logs",
        )
        prefixes = alb_log_service._list_prefixes(
            source, _ts("2026-01-01T00:00:00Z"), _ts("2026-01-01T01:00:00Z")
        )
        assert prefixes == [
            "AWSLogs/123456789012/elasticloadbalancing/ap-southeast-1/2025/12/31/",
            "AWSLogs/123456789012/elasticloadbalancing/ap-southeast-1/2026/01/01/",
            "AWSLogs/123456789012/elasticloadbalancing/ap-southeast-1/2026/01/02/",
        ]
        source.prefix = "AWSLogs/"
        assert alb_log_service._list_prefixes(
            source, _ts("2026-01-01T00:00:00Z"), _ts("2026-01-01T01:00:00Z")
        ) == ["AWSLogs/"]


class TestAlbSourceAPI:
    def test_regions_and_auth(self, client, auth_headers):
        assert client.get("/api/v1/alb-logs/sources").status_code == 401
        assert client.get("/api/v1/alb-logs/regions").status_code == 401
        regions = client.get("/api/v1/alb-logs/regions", headers=auth_headers)
        assert regions.status_code == 200
        assert "ap-southeast-1" in regions.json()["regions"]

    def test_source_crud_and_validation(self, client, auth_headers):
        cred_id = _create_aws_credential(client, auth_headers)
        generic = client.post(
            "/api/v1/credentials",
            json={"name": "普通", "key": "GENERIC_KEY", "value": "secret"},
            headers=auth_headers,
        ).json()["id"]

        bad_payloads = [
            {"name": "x", "credential_id": cred_id, "region": "ap-southeast-1", "bucket": "My_Bucket"},
            {"name": "x", "credential_id": cred_id, "region": "ap-southeast-1", "bucket": "192.168.1.1"},
            {"name": "x", "credential_id": cred_id, "region": "bad region", "bucket": "my-bucket"},
            {"name": "x", "credential_id": cred_id, "region": "ap-southeast-1", "bucket": "my-bucket", "prefix": "../etc"},
            {"name": " ", "credential_id": cred_id, "region": "ap-southeast-1", "bucket": "my-bucket"},
            {"name": "x", "credential_id": 99999, "region": "ap-southeast-1", "bucket": "my-bucket"},
            {"name": "x", "credential_id": generic, "region": "ap-southeast-1", "bucket": "my-bucket"},
        ]
        for payload in bad_payloads:
            assert client.post(
                "/api/v1/alb-logs/sources", json=payload, headers=auth_headers
            ).status_code == 422

        source = client.post(
            "/api/v1/alb-logs/sources",
            json={
                "name": " 生产 ALB ",
                "credential_id": cred_id,
                "region": "ap-southeast-1",
                "bucket": " my-alb-logs-bucket ",
                "prefix": "/AWSLogs/123/elasticloadbalancing/ap-southeast-1/",
            },
            headers=auth_headers,
        )
        assert source.status_code == 201
        data = source.json()
        assert data["name"] == "生产 ALB"
        assert data["bucket"] == "my-alb-logs-bucket"
        assert data["prefix"] == "AWSLogs/123/elasticloadbalancing/ap-southeast-1"
        assert data["credential_name"] == "AWS 生产"
        assert "AKIAEXAMPLE" not in source.text

        listed = client.get("/api/v1/alb-logs/sources", headers=auth_headers)
        assert listed.status_code == 200
        assert listed.json()[0]["bucket"] == "my-alb-logs-bucket"
        assert "secret-example" not in listed.text

        updated = client.put(
            f"/api/v1/alb-logs/sources/{data['id']}",
            json={"name": "新名称", "prefix": "AWSLogs/123/"},
            headers=auth_headers,
        )
        assert updated.status_code == 200
        assert updated.json()["name"] == "新名称"
        assert updated.json()["prefix"] == "AWSLogs/123"
        assert client.put(
            f"/api/v1/alb-logs/sources/{data['id']}", json={"bucket": "Bad Bucket"}, headers=auth_headers
        ).status_code == 422
        assert client.put(
            f"/api/v1/alb-logs/sources/{data['id']}", json={"credential_id": generic}, headers=auth_headers
        ).status_code == 422
        assert client.put(
            "/api/v1/alb-logs/sources/99999", json={"name": "x"}, headers=auth_headers
        ).status_code == 404

        deleted = client.delete(f"/api/v1/alb-logs/sources/{data['id']}", headers=auth_headers)
        assert deleted.status_code == 204
        assert client.delete(f"/api/v1/alb-logs/sources/{data['id']}", headers=auth_headers).status_code == 404

    def test_source_admin_only(self, client, auth_headers, db_session):
        user = User(username="viewer", password_hash=hash_password("viewer123"), role="user")
        db_session.add(user)
        db_session.commit()
        db_session.refresh(user)
        viewer_headers = {"Authorization": f"Bearer {create_token(user.id, user.username, user.role)}"}
        assert client.get("/api/v1/alb-logs/sources", headers=viewer_headers).status_code == 200
        assert client.post(
            "/api/v1/alb-logs/sources",
            json={
                "name": "x", "credential_id": 1, "region": "ap-southeast-1", "bucket": "my-bucket",
            },
            headers=viewer_headers,
        ).status_code == 403

    def test_test_source_and_error_mapping(self, client, auth_headers, monkeypatch):
        cred_id = _create_aws_credential(client, auth_headers)
        source_id = _create_source(client, auth_headers, cred_id, prefix="")

        fake = FakeS3({"logs/a.log": b"x"})
        monkeypatch.setattr(alb_log_service, "_build_s3_client", lambda db, source: fake)
        ok = client.post(f"/api/v1/alb-logs/sources/{source_id}/test", headers=auth_headers)
        assert ok.status_code == 200
        assert ok.json()["ok"] is True
        assert "存在日志对象" in ok.json()["message"]

        fake_empty = FakeS3({})
        monkeypatch.setattr(alb_log_service, "_build_s3_client", lambda db, source: fake_empty)
        empty = client.post(f"/api/v1/alb-logs/sources/{source_id}/test", headers=auth_headers)
        assert empty.status_code == 200
        assert "暂未发现" in empty.json()["message"]

        fake_denied = FakeS3(list_error=_client_error("AccessDenied", 403))
        monkeypatch.setattr(alb_log_service, "_build_s3_client", lambda db, source: fake_denied)
        denied = client.post(f"/api/v1/alb-logs/sources/{source_id}/test", headers=auth_headers)
        assert denied.status_code == 400
        assert "无权访问" in denied.json()["detail"]

        fake_missing = FakeS3(list_error=_client_error("NoSuchBucket", 404))
        monkeypatch.setattr(alb_log_service, "_build_s3_client", lambda db, source: fake_missing)
        missing = client.post(f"/api/v1/alb-logs/sources/{source_id}/test", headers=auth_headers)
        assert missing.status_code == 400
        assert "不存在" in missing.json()["detail"]

        assert client.post("/api/v1/alb-logs/sources/99999/test", headers=auth_headers).status_code == 404


class TestAwsCredentialValidationAndReferences:
    def test_aws_credential_json_validation(self, client, auth_headers):
        for bad_value in (
            "not-json",
            json.dumps([]),
            json.dumps({"access_key_id": "AKIA", "secret_access_key": ""}),
            json.dumps({"access_key_id": "AKIA", "secret_access_key": "leak-me\n"}),
            json.dumps({
                "access_key_id": "AKIA", "secret_access_key": "ok", "region": "bad region",
            }),
        ):
            resp = client.post(
                "/api/v1/credentials",
                json={"name": "bad", "key": "AWS_BAD", "value": bad_value, "type": "aws"},
                headers=auth_headers,
            )
            assert resp.status_code == 422
            assert "leak-me" not in resp.text

        created = client.post(
            "/api/v1/credentials",
            json={"name": "aws", "key": "AWS_KEY", "value": AWS_CREDENTIAL_VALUE, "type": "aws"},
            headers=auth_headers,
        )
        assert created.status_code == 201
        cid = created.json()["id"]
        revealed = client.get(f"/api/v1/credentials/{cid}", headers=auth_headers)
        assert revealed.json()["value"] == AWS_CREDENTIAL_VALUE
        assert "value" not in created.json()

    def test_reference_protection_and_type_change(self, client, auth_headers):
        cred_id = _create_aws_credential(client, auth_headers)
        source_id = _create_source(client, auth_headers, cred_id)

        single = client.delete(f"/api/v1/credentials/{cred_id}", headers=auth_headers)
        assert single.status_code == 409
        assert "ALB 日志源" in single.json()["detail"]
        batch = client.post(
            "/api/v1/credentials/batch-delete", json={"ids": [cred_id]}, headers=auth_headers
        )
        assert batch.status_code == 409
        assert "ALB 日志源" in batch.json()["detail"]
        changed = client.put(
            f"/api/v1/credentials/{cred_id}", json={"type": "generic"}, headers=auth_headers
        )
        assert changed.status_code == 409
        assert "ALB 日志源" in changed.json()["detail"]

        generic_id = client.post(
            "/api/v1/credentials",
            json={"name": "g", "key": "GENERIC_KEY", "value": "secret"},
            headers=auth_headers,
        ).json()["id"]
        assert client.put(
            f"/api/v1/credentials/{generic_id}", json={"type": "aws"}, headers=auth_headers
        ).status_code == 422

        assert client.delete(f"/api/v1/alb-logs/sources/{source_id}", headers=auth_headers).status_code == 204
        assert client.delete(f"/api/v1/credentials/{cred_id}", headers=auth_headers).status_code == 204


class TestAlbLogQueryAndExport:
    def _setup(self, client, auth_headers, monkeypatch, objects):
        cred_id = _create_aws_credential(client, auth_headers)
        source_id = _create_source(client, auth_headers, cred_id, prefix="logs/")
        fake = FakeS3(objects, page_size=2)
        monkeypatch.setattr(alb_log_service, "_build_s3_client", lambda db, source: fake)
        return source_id, fake

    def _params(self, source_id, **overrides):
        params = {
            "source_id": source_id,
            "start": "2026-01-01T00:00:00Z",
            "end": "2026-01-01T02:00:00Z",
        }
        params.update(overrides)
        return params

    def test_query_ips_and_uris(self, client, auth_headers, monkeypatch):
        t1 = "2026-01-01T00:10:00.000000Z"
        t2 = "2026-01-01T00:20:00.000000Z"
        t3 = "2026-01-01T00:30:00.000000Z"
        t4 = "2026-01-01T00:40:00.000000Z"
        lines = [
            _line(t1, "203.0.113.10:1000", "GET /login?x=1 HTTP/1.1", status=200, sent_bytes=100, user_agent="ua1"),
            _line(t2, "203.0.113.10:1001", "GET /login?x=1 HTTP/1.1", status=200, sent_bytes=100, user_agent="ua1"),
            _line(t3, "203.0.113.10:1002", "POST /admin HTTP/2.0", status=403, sent_bytes=50, user_agent="ua2"),
            _line(t4, "203.0.113.10:1003", "GET /down HTTP/1.1", status=502, sent_bytes=20, user_agent="ua1"),
            _line("2026-01-01T00:50:00Z", "198.51.100.7:2000", "GET /home HTTP/1.1", status=301, sent_bytes=30),
            _line("2026-01-01T03:00:00Z", "192.0.2.99:3000", "GET /late HTTP/1.1"),
            "broken line",
        ]
        content = "\n".join(lines).encode()
        objects = {
            "logs/2026/01/01/a.log.gz": gzip.compress(content),
            "logs/2025/12/29/old.log": _line("2026-01-01T00:15:00Z", "192.0.2.1:1", "GET /old HTTP/1.1").encode(),
        }
        source_id, fake = self._setup(client, auth_headers, monkeypatch, objects)

        resp = client.get("/api/v1/alb-logs/ips", params=self._params(source_id), headers=auth_headers)
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["total"] == 2
        first, second = data["items"]
        assert first["ip"] == "203.0.113.10"
        assert first["requests"] == 4
        assert first["distinct_uris"] == 3
        assert first["status_2xx"] == 2
        assert first["status_4xx"] == 1
        assert first["status_5xx"] == 1
        assert first["status_3xx"] == 0
        assert first["bytes_sent"] == 270
        assert first["first_seen"].startswith("2026-01-01T00:10:00")
        assert first["last_seen"].startswith("2026-01-01T00:40:00")
        assert second["ip"] == "198.51.100.7"
        assert second["status_3xx"] == 1
        assert data["summary"]["scanned_objects"] == 1
        assert data["summary"]["matched_requests"] == 5
        assert data["summary"]["skipped_lines"] == 1
        assert data["summary"]["truncated"] is False
        assert [call[1] for call in fake.get_calls] == ["logs/2026/01/01/a.log.gz"]

        filtered = client.get(
            "/api/v1/alb-logs/ips",
            params=self._params(source_id, ip="203.0.113.10"),
            headers=auth_headers,
        )
        assert filtered.status_code == 200
        assert filtered.json()["total"] == 1
        assert filtered.json()["items"][0]["ip"] == "203.0.113.10"

        paged = client.get(
            "/api/v1/alb-logs/ips",
            params=self._params(source_id, page=2, page_size=1),
            headers=auth_headers,
        )
        assert paged.json()["items"][0]["ip"] == "198.51.100.7"

        uris = client.get(
            "/api/v1/alb-logs/ip-uris",
            params=self._params(source_id, ip=" 203.0.113.10 "),
            headers=auth_headers,
        )
        assert uris.status_code == 200, uris.text
        uri_data = uris.json()
        assert uri_data["ip"] == "203.0.113.10"
        assert uri_data["total"] == 3
        assert uri_data["items"][0]["uri"] == "/login?x=1"
        assert uri_data["items"][0]["method"] == "GET"
        assert uri_data["items"][0]["requests"] == 2
        methods = {(item["method"], item["uri"]) for item in uri_data["items"]}
        assert ("POST", "/admin") in methods
        assert ("GET", "/down") in methods
        assert uri_data["summary"]["matched_requests"] == 4

    def test_query_validation_and_errors(self, client, auth_headers, monkeypatch):
        source_id, fake = self._setup(client, auth_headers, monkeypatch, {})
        for params in (
            self._params(source_id, ip="203.0.113.0/24"),
            self._params(source_id, start="2026-01-01T00:00:00"),
            self._params(source_id, start="2026-01-01T02:00:00Z", end="2026-01-01T00:00:00Z"),
            self._params(source_id, start="2025-12-20T00:00:00Z", end="2026-01-01T00:00:00Z"),
        ):
            assert client.get("/api/v1/alb-logs/ips", params=params, headers=auth_headers).status_code == 422
        assert client.get(
            "/api/v1/alb-logs/ips", params=self._params(99999), headers=auth_headers
        ).status_code == 404
        assert client.get(
            "/api/v1/alb-logs/ip-uris", params=self._params(source_id), headers=auth_headers
        ).status_code == 422
        assert client.get("/api/v1/alb-logs/ips", params=self._params(source_id)).status_code == 401

        denied_source, denied_fake = self._setup(client, auth_headers, monkeypatch, {})
        denied_fake.list_error = _client_error("AccessDenied", 403)
        denied = client.get(
            "/api/v1/alb-logs/ips", params=self._params(denied_source), headers=auth_headers
        )
        assert denied.status_code == 400
        assert "无权访问" in denied.json()["detail"]

    def test_query_truncation_and_limits(self, client, auth_headers, monkeypatch):
        lines = "\n".join([
            _line("2026-01-01T00:10:00Z", "203.0.113.10:1", "GET /a HTTP/1.1"),
            _line("2026-01-01T00:11:00Z", "203.0.113.10:2", "GET /b HTTP/1.1"),
        ]).encode()
        objects = {
            "logs/2026/01/01/a.log": lines,
            "logs/2026/01/01/b.log": lines,
        }
        source_id, fake = self._setup(client, auth_headers, monkeypatch, objects)

        monkeypatch.setattr(alb_log_service, "MAX_OBJECTS", 1)
        truncated = client.get(
            "/api/v1/alb-logs/ips", params=self._params(source_id), headers=auth_headers
        )
        assert truncated.status_code == 200
        summary = truncated.json()["summary"]
        assert summary["truncated"] is True
        assert "objects" in summary["truncation_reasons"]

        export = client.post(
            "/api/v1/alb-logs/export",
            json={
                "source_id": source_id,
                "start": "2026-01-01T00:00:00Z",
                "end": "2026-01-01T02:00:00Z",
            },
            headers=auth_headers,
        )
        assert export.status_code == 422
        assert "导出限制" in export.json()["detail"]

        monkeypatch.setattr(alb_log_service, "MAX_OBJECTS", 2000)
        monkeypatch.setattr(alb_log_service, "EXPORT_MAX_ROWS", 1)
        too_many = client.post(
            "/api/v1/alb-logs/export",
            json={
                "source_id": source_id,
                "start": "2026-01-01T00:00:00Z",
                "end": "2026-01-01T02:00:00Z",
            },
            headers=auth_headers,
        )
        assert too_many.status_code == 422
        assert "请求数量" in too_many.json()["detail"]

    def test_export_csv_and_formula_guard(self, client, auth_headers, monkeypatch):
        lines = "\n".join([
            _line(
                "2026-01-01T00:10:00Z", "203.0.113.10:1234",
                "GET /path?=1+1 HTTP/1.1", status=200, sent_bytes=321,
                user_agent="=HYPERLINK(\"http://evil\")",
            ),
            _line(
                "2026-01-01T00:20:00Z", "198.51.100.7:2222",
                "POST /other HTTP/2.0", status=403, target_status=403,
            ),
        ]).encode()
        source_id, _ = self._setup(
            client, auth_headers, monkeypatch, {"logs/2026/01/01/a.log.gz": gzip.compress(lines)}
        )
        resp = client.post(
            "/api/v1/alb-logs/export",
            json={
                "source_id": source_id,
                "start": "2026-01-01T00:00:00Z",
                "end": "2026-01-01T02:00:00Z",
                "ip": "203.0.113.10",
            },
            headers=auth_headers,
        )
        assert resp.status_code == 200, resp.text
        assert resp.text.startswith("\ufeff")
        assert "text/csv" in resp.headers["content-type"]
        assert "alb-logs-203.0.113.10-" in resp.headers["content-disposition"]
        rows = list(csv.reader(io.StringIO(resp.text.lstrip("\ufeff"))))
        assert rows[0] == alb_log_service._CSV_HEADER
        assert len(rows) == 2
        row = rows[1]
        assert row[0] == "2026-01-01T00:10:00Z"
        assert row[1] == "203.0.113.10"
        assert row[2] == "GET"
        assert row[3] == "/path"
        assert row[4] == "'=1+1"
        assert row[5] == "HTTP/1.1"
        assert row[6] == "200"
        assert row[9] == "321"
        assert row[13].startswith("'=HYPERLINK")
        assert "198.51.100.7" not in resp.text

        invalid = client.post(
            "/api/v1/alb-logs/export",
            json={"source_id": source_id, "start": "2026-01-01T00:00:00Z", "end": "bad"},
            headers=auth_headers,
        )
        assert invalid.status_code == 422
        assert client.post(
            "/api/v1/alb-logs/export",
            json={
                "source_id": 99999,
                "start": "2026-01-01T00:00:00Z",
                "end": "2026-01-01T01:00:00Z",
            },
            headers=auth_headers,
        ).status_code == 404

    def test_object_timestamp_filter_prevents_false_truncation(self, client, auth_headers, monkeypatch):
        monkeypatch.setattr(alb_log_service, "MAX_OBJECTS", 2)
        objects = {}
        for index in range(3):
            key = (
                "logs/2025/12/31/bulk-"
                f"{index}_elasticloadbalancing_ap-southeast-1_app.lb_"
                "20251231T2200Z_1.2.3.4_abc.log.gz"
            )
            objects[key] = gzip.compress(b"")
        old_hour_key = (
            "logs/2026/01/01/123_elasticloadbalancing_ap-southeast-1_app.lb_"
            "20260101T0500Z_1.2.3.4_abc.log.gz"
        )
        objects[old_hour_key] = gzip.compress(
            _line("2026-01-01T05:00:00Z", "198.51.100.9:1", "GET /late HTTP/1.1").encode()
        )
        valid_keys = [
            "logs/2026/01/01/123_elasticloadbalancing_ap-southeast-1_app.lb_20260101T0010Z_1.2.3.4_abc.log.gz",
            "logs/2026/01/01/123_elasticloadbalancing_ap-southeast-1_app.lb_20260101T0050Z_1.2.3.4_abc.log.gz",
        ]
        objects[valid_keys[0]] = gzip.compress(
            _line("2026-01-01T00:10:00Z", "203.0.113.10:1", "GET /a HTTP/1.1").encode()
        )
        objects[valid_keys[1]] = gzip.compress(
            _line("2026-01-01T00:50:00Z", "203.0.113.10:2", "GET /b HTTP/1.1").encode()
        )
        objects["logs/2026/01/01/not-a-log_20260101T0010Z.json"] = b"{}"
        source_id, fake = self._setup(client, auth_headers, monkeypatch, objects)

        resp = client.get("/api/v1/alb-logs/ips", params=self._params(source_id), headers=auth_headers)
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["summary"]["truncated"] is False
        assert data["summary"]["scanned_objects"] == 2
        assert data["summary"]["matched_requests"] == 2
        assert [call[1] for call in fake.get_calls] == valid_keys
        assert data["items"][0]["ip"] == "203.0.113.10"
        assert data["items"][0]["requests"] == 2

    def test_query_ips_includes_ip_location(self, client, auth_headers, monkeypatch):
        lines = "\n".join([
            _line("2026-01-01T00:10:00Z", "8.8.8.8:1234", "GET /public HTTP/1.1"),
            _line("2026-01-01T00:11:00Z", "10.0.0.5:2345", "GET /private HTTP/1.1"),
        ])
        source_id, _ = self._setup(
            client, auth_headers, monkeypatch,
            {"logs/2026/01/01/a.log": lines.encode()},
        )
        calls = []

        class FakeResponse:
            def __init__(self, payload):
                self._data = json.dumps(payload).encode("utf-8")

            def read(self):
                return self._data

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        def fake_urlopen(req, timeout=0):
            calls.append(json.loads(req.data.decode()))
            return FakeResponse([{
                "status": "success", "query": "8.8.8.8",
                "country": "美国", "regionName": "加利福尼亚州", "city": "山景城",
            }])

        monkeypatch.setattr(ip_location_service, "urlopen", fake_urlopen)
        resp = client.get(
            "/api/v1/alb-logs/ips", params=self._params(source_id), headers=auth_headers
        )
        assert resp.status_code == 200, resp.text
        items = {item["ip"]: item for item in resp.json()["items"]}
        assert items["8.8.8.8"]["ip_location"] == "美国 加利福尼亚州 山景城"
        assert items["10.0.0.5"]["ip_location"] == "内网"
        assert calls == [["8.8.8.8"]]

        cached = client.get(
            "/api/v1/alb-logs/ips", params=self._params(source_id), headers=auth_headers
        )
        assert cached.status_code == 200
        assert calls == [["8.8.8.8"]]

    def test_query_cache_reuses_scan_for_pagination_and_uris(self, client, auth_headers, monkeypatch):
        lines = []
        for index in range(3):
            lines.append(_line(
                f"2026-01-01T00:1{index}:00Z", f"203.0.113.10:{1000 + index}",
                f"GET /uri-{index}?x=1 HTTP/1.1", sent_bytes=10 * (index + 1),
            ))
        lines.append(_line("2026-01-01T00:20:00Z", "198.51.100.7:1", "GET /other HTTP/1.1"))
        objects = {
            "logs/2026/01/01/a.log.gz": gzip.compress("\n".join(lines).encode()),
        }
        source_id, fake = self._setup(client, auth_headers, monkeypatch, objects)

        first = client.get(
            "/api/v1/alb-logs/ips",
            params=self._params(source_id, page=1, page_size=1),
            headers=auth_headers,
        )
        assert first.status_code == 200
        assert first.json()["total"] == 2
        list_calls = len(fake.list_calls)
        get_calls = len(fake.get_calls)

        second = client.get(
            "/api/v1/alb-logs/ips",
            params=self._params(source_id, page=2, page_size=1),
            headers=auth_headers,
        )
        assert second.status_code == 200
        assert len(fake.list_calls) == list_calls
        assert len(fake.get_calls) == get_calls
        assert {first.json()["items"][0]["ip"], second.json()["items"][0]["ip"]} == {
            "203.0.113.10", "198.51.100.7",
        }

        uri_page1 = client.get(
            "/api/v1/alb-logs/ip-uris",
            params=self._params(source_id, ip="203.0.113.10", page=1, page_size=2),
            headers=auth_headers,
        )
        assert uri_page1.status_code == 200
        assert uri_page1.json()["total"] == 3
        assert len(uri_page1.json()["items"]) == 2
        assert uri_page1.json()["summary"]["matched_requests"] == 3
        assert len(fake.list_calls) == list_calls
        assert len(fake.get_calls) == get_calls

        uri_page2 = client.get(
            "/api/v1/alb-logs/ip-uris",
            params=self._params(source_id, ip="203.0.113.10", page=2, page_size=2),
            headers=auth_headers,
        )
        assert uri_page2.status_code == 200
        assert len(uri_page2.json()["items"]) == 1
        assert uri_page2.json()["items"][0]["uri"] == "/uri-0?x=1"
        assert len(fake.list_calls) == list_calls
        assert len(fake.get_calls) == get_calls

        filtered = client.get(
            "/api/v1/alb-logs/ips",
            params=self._params(source_id, ip="198.51.100.7"),
            headers=auth_headers,
        )
        assert filtered.status_code == 200
        assert filtered.json()["total"] == 1
        assert filtered.json()["summary"]["matched_requests"] == 1
        assert len(fake.list_calls) == list_calls

    def test_query_cache_expiry_and_source_invalidation(self, client, auth_headers, monkeypatch):
        objects = {
            "logs/2026/01/01/a.log": _line(
                "2026-01-01T00:10:00Z", "203.0.113.10:1", "GET /a HTTP/1.1"
            ).encode(),
        }
        source_id, fake = self._setup(client, auth_headers, monkeypatch, objects)

        def list_calls() -> int:
            return len(fake.list_calls)

        assert client.get("/api/v1/alb-logs/ips", params=self._params(source_id), headers=auth_headers).status_code == 200
        baseline = list_calls()
        assert client.get("/api/v1/alb-logs/ips", params=self._params(source_id), headers=auth_headers).status_code == 200
        assert list_calls() == baseline

        monkeypatch.setattr(alb_log_service, "_CACHE_TTL_SECONDS", -1)
        assert client.get("/api/v1/alb-logs/ips", params=self._params(source_id), headers=auth_headers).status_code == 200
        expired_calls = list_calls()
        assert expired_calls > baseline

        monkeypatch.setattr(alb_log_service, "_CACHE_TTL_SECONDS", 300)
        updated = client.put(
            f"/api/v1/alb-logs/sources/{source_id}",
            json={"name": "重命名日志源"},
            headers=auth_headers,
        )
        assert updated.status_code == 200
        assert client.get("/api/v1/alb-logs/ips", params=self._params(source_id), headers=auth_headers).status_code == 200
        assert list_calls() > expired_calls

    def test_plain_text_and_long_line_skipped(self, client, auth_headers, monkeypatch):
        valid = _line("2026-01-01T00:10:00Z", "203.0.113.10:1", "GET /ok HTTP/1.1")
        long_line = "x" * (alb_log_service.MAX_LINE_LENGTH + 100)
        content = f"{long_line}\n{valid}\n".encode()
        source_id, _ = self._setup(
            client, auth_headers, monkeypatch, {"logs/2026/01/01/plain.log": content}
        )
        resp = client.get("/api/v1/alb-logs/ips", params=self._params(source_id), headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["items"][0]["requests"] == 1
        assert resp.json()["summary"]["skipped_lines"] == 1
