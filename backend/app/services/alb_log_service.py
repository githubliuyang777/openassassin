"""AWS ALB access log querying, aggregation and CSV export from S3."""
from __future__ import annotations

import csv
import gzip
import io
import logging
import re
import shlex
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Callable, Iterator

from sqlalchemy.orm import Session

from app import tracing
from app.models.alb_log_source import AlbLogSource
from app.models.credential import Credential
from app.schemas.alb_log import _utc_iso
from app.schemas.validators import clean_ip_address, clean_time_range
from app.services.aws_service import AwsError, get_boto3_session, get_s3_client, to_aws_error
from app.services.ip_location_service import resolve_locations

logger = logging.getLogger(__name__)

# shortcut: 同步顺序扫描 S3 日志（≤7 天、对象/字节/行数上限），日志量增大后升级为异步任务/Athena。
MAX_RANGE_DAYS = 7
MAX_LISTED_KEYS = 10_000
MAX_OBJECTS = 2000
MAX_COMPRESSED_BYTES = 128 * 1024 * 1024
MAX_DECOMPRESSED_BYTES = 512 * 1024 * 1024
MAX_LINE_LENGTH = 16 * 1024
MAX_LINES_SCANNED = 2_000_000
EXPORT_MAX_ROWS = 50_000
MAX_URI_GROUPS = 200_000
_CACHE_TTL_SECONDS = 300
_CACHE_MAX_ENTRIES = 8
_MAX_FIELD_LENGTH = 2048
_MAX_USER_AGENT_LENGTH = 1024

_DATE_PATH_RE = re.compile(r"(?:^|/)(\d{4})/(\d{2})/(\d{2})/")
_KEY_TS_RE = re.compile(r"_(\d{8}T\d{4}(?:\d{2})?[Zz])_")
_ALB_REGION_PREFIX_RE = re.compile(r"(?:^|/)elasticloadbalancing/[A-Za-z0-9-]+$")
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f-\x9f]")
_KEY_TS_BUFFER = timedelta(minutes=15)

_LIMIT_LABELS = {
    "listed_keys": "列举对象数量超过限制",
    "objects": "日志对象数量超过限制",
    "compressed_bytes": "日志文件总大小超过限制",
    "decompressed_bytes": "日志解压后总大小超过限制",
    "lines": "扫描日志行数超过限制",
    "matched_rows": "匹配的请求数量超过限制",
    "result_limit": "聚合结果数量超过限制",
    "decompress_error": "部分日志文件解压失败",
}


class AlbLogSourceNotFoundError(ValueError):
    pass


class _ScanAbort(Exception):
    def __init__(self, reason: str):
        self.reason = reason
        super().__init__(reason)


@dataclass(slots=True)
class AlbLogEntry:
    timestamp: datetime
    client_ip: str
    method: str
    uri: str
    path: str
    query: str
    protocol: str
    elb_status_code: int | None
    target_status_code: int | None
    received_bytes: int
    sent_bytes: int
    request_processing_time: float
    target_processing_time: float
    response_processing_time: float
    user_agent: str


class _ScanSummary:
    def __init__(self, source_id: int, start_dt: datetime, end_dt: datetime):
        self.source_id = source_id
        self.start_dt = start_dt
        self.end_dt = end_dt
        self.scanned_objects = 0
        self.scanned_lines = 0
        self.matched_requests = 0
        self.skipped_lines = 0
        self.truncated = False
        self.truncation_reasons: list[str] = []
        self.compressed_bytes = 0
        self.decompressed_bytes = 0

    def mark(self, reason: str) -> None:
        self.truncated = True
        if reason not in self.truncation_reasons:
            self.truncation_reasons.append(reason)

    def as_dict(self) -> dict:
        return {
            "source_id": self.source_id,
            "start": _utc_iso(self.start_dt),
            "end": _utc_iso(self.end_dt),
            "scanned_objects": self.scanned_objects,
            "scanned_lines": self.scanned_lines,
            "matched_requests": self.matched_requests,
            "skipped_lines": self.skipped_lines,
            "truncated": self.truncated,
            "truncation_reasons": self.truncation_reasons,
        }


# ── Query cache (in-process, single replica) ─────────────────────────────────
# shortcut: 查询结果仅缓存在当前进程内存（TTL 5 分钟、LRU 8 条），多副本部署需改为共享缓存。
_cache_lock = threading.RLock()
_cache: OrderedDict[tuple, dict] = OrderedDict()


def clear_cache() -> None:
    with _cache_lock:
        _cache.clear()


def _cache_key(
    source: AlbLogSource,
    start_dt: datetime,
    end_dt: datetime,
    ip_filter: str | None,
) -> tuple:
    return (
        source.id,
        source.region,
        source.bucket,
        source.prefix or "",
        source.credential_id,
        _utc_iso(start_dt),
        _utc_iso(end_dt),
        ip_filter,
    )


def _cache_get(key: tuple) -> dict | None:
    now = time.monotonic()
    with _cache_lock:
        entry = _cache.get(key)
        if entry is None:
            return None
        if now - entry["created"] > _CACHE_TTL_SECONDS:
            _cache.pop(key, None)
            return None
        _cache.move_to_end(key)
        return entry


def _cache_set(
    key: tuple,
    summary: dict,
    ip_items: list[dict],
    uri_groups: dict[str, dict[tuple[str, str], dict]],
) -> dict:
    entry = {
        "created": time.monotonic(),
        "summary": summary,
        "ips": ip_items,
        "ip_lookup": {item["ip"]: item for item in ip_items},
        "uri_groups": uri_groups,
        "uri_items": {},
    }
    with _cache_lock:
        _cache[key] = entry
        _cache.move_to_end(key)
        while len(_cache) > _CACHE_MAX_ENTRIES:
            _cache.popitem(last=False)
    return entry


def _invalidate_source_cache(source_id: int) -> None:
    with _cache_lock:
        for key in [k for k in _cache if k[0] == source_id]:
            _cache.pop(key, None)


# ── Source CRUD ───────────────────────────────────────────────────────────────

def _source_dict(source: AlbLogSource, credential_name: str = "") -> dict:
    return {
        "id": source.id,
        "name": source.name,
        "credential_id": source.credential_id,
        "credential_name": credential_name,
        "region": source.region,
        "bucket": source.bucket,
        "prefix": source.prefix or "",
        "created_at": source.created_at,
        "updated_at": source.updated_at,
    }


def _ensure_aws_credential(db: Session, credential_id: int) -> Credential:
    cred = db.query(Credential).filter(Credential.id == credential_id).first()
    if not cred:
        raise ValueError("所选 AWS 凭证不存在")
    if cred.type != "aws":
        raise ValueError("所选凭证不是 AWS 类型")
    return cred


def list_sources(db: Session) -> list[dict]:
    rows = (
        db.query(AlbLogSource, Credential.name)
        .outerjoin(Credential, Credential.id == AlbLogSource.credential_id)
        .order_by(AlbLogSource.id.asc())
        .all()
    )
    return [_source_dict(source, name or "") for source, name in rows]


def get_source(db: Session, source_id: int) -> AlbLogSource | None:
    return db.query(AlbLogSource).filter(AlbLogSource.id == source_id).first()


def create_source(db: Session, data) -> dict:
    _ensure_aws_credential(db, data.credential_id)
    source = AlbLogSource(**data.model_dump())
    db.add(source)
    db.commit()
    db.refresh(source)
    cred = db.query(Credential).filter(Credential.id == source.credential_id).first()
    return _source_dict(source, cred.name if cred else "")


def update_source(db: Session, source_id: int, data) -> dict:
    source = get_source(db, source_id)
    if not source:
        raise AlbLogSourceNotFoundError("ALB 日志源不存在")
    values = data.model_dump(exclude_unset=True)
    if "credential_id" in values:
        _ensure_aws_credential(db, values["credential_id"])
    for field, value in values.items():
        if value is not None:
            setattr(source, field, value)
    db.commit()
    db.refresh(source)
    _invalidate_source_cache(source_id)
    cred = db.query(Credential).filter(Credential.id == source.credential_id).first()
    return _source_dict(source, cred.name if cred else "")


def delete_source(db: Session, source_id: int) -> None:
    source = get_source(db, source_id)
    if not source:
        raise AlbLogSourceNotFoundError("ALB 日志源不存在")
    db.delete(source)
    db.commit()
    _invalidate_source_cache(source_id)


# ── ALB parser ────────────────────────────────────────────────────────────────

def _sanitize_text(value: str, limit: int) -> str:
    return _CONTROL_CHARS_RE.sub(" ", value).strip()[:limit]


def _parse_time(value: str) -> datetime | None:
    raw = value.strip()
    if not raw or raw == "-":
        return None
    normalized = raw[:-1] + "+00:00" if raw.endswith(("Z", "z")) else raw
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _parse_client_ip(value: str) -> str | None:
    raw = value.strip()
    if not raw or raw == "-":
        return None
    if raw.startswith("["):
        end = raw.find("]")
        if end <= 1:
            return None
        candidate = raw[1:end]
        rest = raw[end + 1:]
        if rest and not (rest.startswith(":") and rest[1:].isdigit()):
            return None
        try:
            return str(clean_ip_address(candidate, label="客户端 IP"))
        except ValueError:
            return None
    if raw.count(":") == 1:
        host, port = raw.rsplit(":", 1)
        if port.isdigit():
            try:
                return str(clean_ip_address(host, label="客户端 IP"))
            except ValueError:
                return None
    try:
        return str(clean_ip_address(raw, label="客户端 IP"))
    except ValueError:
        pass
    if raw.count(":") >= 2:
        host, port = raw.rsplit(":", 1)
        if port.isdigit():
            try:
                return str(clean_ip_address(host, label="客户端 IP"))
            except ValueError:
                return None
    return None


def _parse_int(value: str) -> int:
    if value == "-":
        return 0
    try:
        parsed = int(value)
        return max(parsed, 0)
    except ValueError:
        return 0


def _parse_float(value: str) -> float:
    if value == "-":
        return 0.0
    try:
        return float(value)
    except ValueError:
        return 0.0


def _parse_status(value: str) -> int | None:
    if value == "-":
        return None
    try:
        return int(value)
    except ValueError:
        return None


def _parse_request(raw_request: str) -> tuple[str, str, str, str, str]:
    """Return (method, path, query, uri, protocol)."""
    if not raw_request or raw_request == "-":
        return "", "-", "", "-", ""
    parts = raw_request.split()
    method = parts[0] if parts else ""
    target = parts[1] if len(parts) > 1 else ""
    protocol = parts[2] if len(parts) > 2 else ""
    if method == "-":
        method = ""
    if not target or target == "-":
        return method, "-", "", "-", protocol
    if "://" in target:
        from urllib.parse import urlsplit

        try:
            parsed = urlsplit(target)
            path = parsed.path or "/"
            query = parsed.query
        except ValueError:
            path = target
            query = ""
    else:
        path, _, query = target.partition("?")
        path = path or "/"
    path = _sanitize_text(path, _MAX_FIELD_LENGTH) or "/"
    query = _sanitize_text(query, _MAX_FIELD_LENGTH)
    uri = f"{path}?{query}" if query else path
    return _sanitize_text(method, 32), path, query, uri, _sanitize_text(protocol, 32)


def parse_alb_line(line: str) -> AlbLogEntry | None:
    line = line.strip()
    if not line or len(line) > MAX_LINE_LENGTH:
        return None
    try:
        fields = shlex.split(line)
    except ValueError:
        return None
    if len(fields) < 13:
        return None
    timestamp = _parse_time(fields[1])
    client_ip = _parse_client_ip(fields[3])
    if timestamp is None or client_ip is None:
        return None
    method, path, query, uri, protocol = _parse_request(fields[12])
    user_agent = _sanitize_text(fields[13], _MAX_USER_AGENT_LENGTH) if len(fields) > 13 else ""
    return AlbLogEntry(
        timestamp=timestamp,
        client_ip=client_ip,
        method=method,
        uri=uri,
        path=path,
        query=query,
        protocol=protocol,
        elb_status_code=_parse_status(fields[8]),
        target_status_code=_parse_status(fields[9]),
        received_bytes=_parse_int(fields[10]),
        sent_bytes=_parse_int(fields[11]),
        request_processing_time=_parse_float(fields[5]),
        target_processing_time=_parse_float(fields[6]),
        response_processing_time=_parse_float(fields[7]),
        user_agent=user_agent,
    )


# ── S3 scanning ───────────────────────────────────────────────────────────────

class _PrefixedReader:
    def __init__(self, stream, prefix: bytes):
        self.stream = stream
        self.prefix = prefix

    def read(self, size: int = -1) -> bytes:
        if not self.prefix:
            return self.stream.read(size)
        if size is None or size < 0:
            data = self.prefix + self.stream.read()
            self.prefix = b""
            return data
        if size <= len(self.prefix):
            data = self.prefix[:size]
            self.prefix = self.prefix[size:]
            return data
        data = self.prefix + self.stream.read(size - len(self.prefix))
        self.prefix = b""
        return data

    def readable(self) -> bool:
        return True

    def readinto(self, buffer) -> int:
        data = self.read(len(buffer))
        buffer[:len(data)] = data
        return len(data)


def _key_date(key: str) -> date | None:
    match = _DATE_PATH_RE.search(key)
    if not match:
        return None
    try:
        return date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    except ValueError:
        return None


def _key_timestamp(key: str) -> datetime | None:
    match = _KEY_TS_RE.search(key)
    if not match:
        return None
    raw = match.group(1).upper()
    for fmt in ("%Y%m%dT%H%MZ", "%Y%m%dT%H%M%SZ"):
        try:
            return datetime.strptime(raw, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def _is_alb_log_key(key: str) -> bool:
    lower = key.lower()
    return lower.endswith(".log") or lower.endswith(".log.gz")


def _list_prefixes(
    source: AlbLogSource, start_dt: datetime, end_dt: datetime
) -> list[str]:
    base = source.prefix or ""
    if base and _ALB_REGION_PREFIX_RE.search(base):
        # 标准 ALB 路径为 .../elasticloadbalancing/<region>/YYYY/MM/DD/，
        # 按日期列举避免扫描历史对象；日期前后各放宽 1 天兼容边界时区/延迟。
        prefixes: list[str] = []
        current = start_dt.date() - timedelta(days=1)
        last = end_dt.date() + timedelta(days=1)
        while current <= last:
            prefixes.append(f"{base}/{current:%Y/%m/%d}/")
            current += timedelta(days=1)
        return prefixes
    return [base]


def _list_objects(
    client,
    source: AlbLogSource,
    start_dt: datetime,
    end_dt: datetime,
    summary: _ScanSummary,
) -> list[tuple[str, int]]:
    window_start = start_dt - _KEY_TS_BUFFER
    window_end = end_dt + _KEY_TS_BUFFER
    start_date = start_dt.date()
    end_date = end_dt.date()
    candidates: list[tuple[str, int]] = []
    listed = 0
    for prefix in _list_prefixes(source, start_dt, end_dt):
        token: str | None = None
        while True:
            kwargs = {
                "Bucket": source.bucket,
                "Prefix": prefix,
                "MaxKeys": 1000,
            }
            if token:
                kwargs["ContinuationToken"] = token
            try:
                resp = client.list_objects_v2(**kwargs)
            except Exception as exc:
                raise to_aws_error(exc) from exc
            for obj in resp.get("Contents") or []:
                listed += 1
                if listed > MAX_LISTED_KEYS:
                    summary.mark("listed_keys")
                    return candidates
                key = str(obj.get("Key") or "")
                if not key or key.endswith("/") or not _is_alb_log_key(key):
                    continue
                size = obj.get("Size")
                try:
                    size = int(size or 0)
                except (TypeError, ValueError):
                    size = 0
                if size <= 0:
                    continue
                key_ts = _key_timestamp(key)
                if key_ts is not None:
                    if not (window_start <= key_ts <= window_end):
                        continue
                else:
                    key_date = _key_date(key)
                    if key_date is not None and not (start_date <= key_date <= end_date):
                        continue
                if len(candidates) >= MAX_OBJECTS:
                    summary.mark("objects")
                    return candidates
                candidates.append((key, size))
            if not resp.get("IsTruncated"):
                break
            token = resp.get("NextContinuationToken")
            if not token:
                break
    return candidates


def _iter_log_lines(body, key: str, summary: _ScanSummary) -> Iterator[str]:
    try:
        first = body.read(64 * 1024)
    except Exception:
        summary.mark("decompress_error")
        return
    is_gzip = first[:2] == b"\x1f\x8b" or key.lower().endswith(".gz")
    reader = _PrefixedReader(body, first)
    stream = gzip.GzipFile(fileobj=reader) if is_gzip else reader
    buffer = b""
    discarding = False
    try:
        while True:
            try:
                chunk = stream.read(64 * 1024)
            except (OSError, EOFError):
                summary.mark("decompress_error")
                break
            if not chunk:
                break
            if summary.decompressed_bytes + len(chunk) > MAX_DECOMPRESSED_BYTES:
                summary.mark("decompressed_bytes")
                return
            summary.decompressed_bytes += len(chunk)
            buffer += chunk
            while True:
                newline = buffer.find(b"\n")
                if newline < 0:
                    break
                raw = buffer[:newline]
                buffer = buffer[newline + 1:]
                if discarding:
                    discarding = False
                    continue
                if len(raw) > MAX_LINE_LENGTH:
                    summary.skipped_lines += 1
                    summary.scanned_lines += 1
                    if summary.scanned_lines >= MAX_LINES_SCANNED:
                        summary.mark("lines")
                        return
                    continue
                line = raw.decode("utf-8", errors="replace").rstrip("\r")
                if not line.strip():
                    continue
                yield line
            if discarding:
                buffer = b""
            if not discarding and len(buffer) > MAX_LINE_LENGTH:
                discarding = True
                summary.skipped_lines += 1
                summary.scanned_lines += 1
                if summary.scanned_lines >= MAX_LINES_SCANNED:
                    summary.mark("lines")
                    return
                buffer = b""
        if not discarding and buffer:
            if len(buffer) > MAX_LINE_LENGTH:
                summary.skipped_lines += 1
                summary.scanned_lines += 1
            else:
                line = buffer.decode("utf-8", errors="replace").rstrip("\r")
                if line.strip():
                    yield line
    finally:
        if is_gzip:
            try:
                stream.close()
            except Exception:
                pass


def _scan(
    source: AlbLogSource,
    start_dt: datetime,
    end_dt: datetime,
    ip_filter: str | None,
    client,
    on_entry: Callable[[AlbLogEntry], None],
    *,
    max_matched: int | None = None,
) -> _ScanSummary:
    summary = _ScanSummary(source.id, start_dt, end_dt)
    candidates = _list_objects(client, source, start_dt, end_dt, summary)
    for key, size in candidates:
        if summary.compressed_bytes + size > MAX_COMPRESSED_BYTES:
            summary.mark("compressed_bytes")
            break
        summary.compressed_bytes += size
        try:
            resp = client.get_object(Bucket=source.bucket, Key=key)
        except Exception as exc:
            raise to_aws_error(exc) from exc
        summary.scanned_objects += 1
        body = resp.get("Body")
        if body is None:
            continue
        try:
            for line in _iter_log_lines(body, key, summary):
                if summary.scanned_lines >= MAX_LINES_SCANNED:
                    summary.mark("lines")
                    return summary
                summary.scanned_lines += 1
                entry = parse_alb_line(line)
                if entry is None:
                    summary.skipped_lines += 1
                    continue
                if not (start_dt <= entry.timestamp <= end_dt):
                    continue
                if ip_filter and entry.client_ip != ip_filter:
                    continue
                if max_matched is not None and summary.matched_requests >= max_matched:
                    summary.mark("matched_rows")
                    return summary
                summary.matched_requests += 1
                try:
                    on_entry(entry)
                except _ScanAbort as exc:
                    summary.mark(exc.reason)
                    return summary
        finally:
            try:
                body.close()
            except Exception:
                pass
        if "decompressed_bytes" in summary.truncation_reasons or "lines" in summary.truncation_reasons:
            break
    return summary


def _build_s3_client(db: Session, source: AlbLogSource):
    session = get_boto3_session(db, source.credential_id)
    return get_s3_client(session, source.region)


def _status_bucket(code: int | None) -> str:
    if code is not None and 200 <= code < 300:
        return "status_2xx"
    if code is not None and 300 <= code < 400:
        return "status_3xx"
    if code is not None and 400 <= code < 500:
        return "status_4xx"
    if code is not None and 500 <= code < 600:
        return "status_5xx"
    return "status_other"


def _new_bucket() -> dict:
    return {
        "requests": 0,
        "status_2xx": 0,
        "status_3xx": 0,
        "status_4xx": 0,
        "status_5xx": 0,
        "status_other": 0,
        "bytes_sent": 0,
        "first_seen": None,
        "last_seen": None,
    }


def _bump(bucket: dict, entry: AlbLogEntry) -> None:
    bucket["requests"] += 1
    bucket[_status_bucket(entry.elb_status_code)] += 1
    bucket["bytes_sent"] += entry.sent_bytes
    if bucket["first_seen"] is None or entry.timestamp < bucket["first_seen"]:
        bucket["first_seen"] = entry.timestamp
    if bucket["last_seen"] is None or entry.timestamp > bucket["last_seen"]:
        bucket["last_seen"] = entry.timestamp


def _source_or_error(db: Session, source_id: int) -> AlbLogSource:
    source = get_source(db, source_id)
    if not source:
        raise AlbLogSourceNotFoundError("ALB 日志源不存在")
    return source


def _scan_inputs(
    start: str, end: str, ip: str | None
) -> tuple[datetime, datetime, str | None]:
    start_dt, end_dt = clean_time_range(start, end, max_days=MAX_RANGE_DAYS)
    normalized_ip = clean_ip_address(ip, label="IP 地址") if ip and ip.strip() else None
    return start_dt, end_dt, normalized_ip


def _ip_item(client_ip: str, bucket: dict, distinct_uris: int) -> dict:
    return {
        "ip": client_ip,
        "distinct_uris": distinct_uris,
        **{k: bucket[k] for k in (
            "requests", "status_2xx", "status_3xx", "status_4xx",
            "status_5xx", "status_other", "bytes_sent",
        )},
        "first_seen": _utc_iso(bucket["first_seen"]) if bucket["first_seen"] else None,
        "last_seen": _utc_iso(bucket["last_seen"]) if bucket["last_seen"] else None,
    }


def _uri_item(method: str, uri: str, bucket: dict) -> dict:
    return {
        "method": method,
        "uri": uri,
        **{k: bucket[k] for k in (
            "requests", "status_2xx", "status_3xx", "status_4xx",
            "status_5xx", "status_other", "bytes_sent",
        )},
        "first_seen": _utc_iso(bucket["first_seen"]) if bucket["first_seen"] else None,
        "last_seen": _utc_iso(bucket["last_seen"]) if bucket["last_seen"] else None,
    }


def _sorted_ip_items(stats: dict[str, dict], uri_groups: dict[str, dict]) -> list[dict]:
    items = [
        _ip_item(client_ip, bucket, len(uri_groups.get(client_ip, {})))
        for client_ip, bucket in stats.items()
    ]
    items.sort(key=lambda item: (-item["requests"], -item["bytes_sent"], item["ip"]))
    return items


def _uri_items_for(entry: dict, ip_filter: str) -> list[dict]:
    with _cache_lock:
        items = entry["uri_items"].get(ip_filter)
        if items is None:
            groups = entry["uri_groups"].get(ip_filter) or {}
            items = [_uri_item(method, uri, bucket) for (method, uri), bucket in groups.items()]
            items.sort(key=lambda item: (-item["requests"], -item["bytes_sent"], item["uri"]))
            entry["uri_items"][ip_filter] = items
        return items


def _paged_ips(summary: dict, items: list[dict], page: int, page_size: int) -> dict:
    total = len(items)
    start_idx = (page - 1) * page_size
    page_items = items[start_idx:start_idx + page_size]
    locations = resolve_locations(item["ip"] for item in page_items) if page_items else {}
    enriched = [
        {**item, "ip_location": locations.get(item["ip"], "")}
        for item in page_items
    ]
    return {
        "summary": summary,
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": enriched,
    }


def _paged_uris(
    summary: dict, ip_filter: str, items: list[dict], page: int, page_size: int
) -> dict:
    total = len(items)
    start_idx = (page - 1) * page_size
    return {
        "summary": summary,
        "ip": ip_filter,
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": items[start_idx:start_idx + page_size],
    }


def query_ips(
    db: Session,
    source_id: int,
    start: str,
    end: str,
    ip: str | None,
    page: int,
    page_size: int,
    *,
    s3_client=None,
) -> dict:
    source = _source_or_error(db, source_id)
    start_dt, end_dt, ip_filter = _scan_inputs(start, end, ip)
    cache_key = _cache_key(source, start_dt, end_dt, ip_filter)
    cached = _cache_get(cache_key)
    if cached is not None:
        return _paged_ips(cached["summary"], cached["ips"], page, page_size)
    if ip_filter is not None:
        unfiltered = _cache_get(_cache_key(source, start_dt, end_dt, None))
        if unfiltered is not None:
            item = unfiltered["ip_lookup"].get(ip_filter)
            items = [item] if item else []
            summary = dict(unfiltered["summary"])
            summary["matched_requests"] = item["requests"] if item else 0
            return _paged_ips(summary, items, page, page_size)

    stats: dict[str, dict] = {}
    uri_groups_by_ip: dict[str, dict[tuple[str, str], dict]] = {}
    total_uri_groups = 0

    def on_entry(entry: AlbLogEntry) -> None:
        nonlocal total_uri_groups
        bucket = stats.get(entry.client_ip)
        if bucket is None:
            if len(stats) >= MAX_URI_GROUPS:
                raise _ScanAbort("result_limit")
            bucket = _new_bucket()
            stats[entry.client_ip] = bucket
            uri_groups_by_ip[entry.client_ip] = {}
        groups = uri_groups_by_ip[entry.client_ip]
        uri_key = (entry.method, entry.uri)
        if uri_key not in groups:
            if total_uri_groups >= MAX_URI_GROUPS:
                raise _ScanAbort("result_limit")
            groups[uri_key] = _new_bucket()
            total_uri_groups += 1
        _bump(groups[uri_key], entry)
        _bump(bucket, entry)

    client = s3_client or _build_s3_client(db, source)
    with tracing.job_span("alb_logs.query", {"alb_logs.source_id": source_id, "alb_logs.kind": "ips"}):
        summary = _scan(source, start_dt, end_dt, ip_filter, client, on_entry)
    summary_dict = summary.as_dict()
    items = _sorted_ip_items(stats, uri_groups_by_ip)
    _cache_set(cache_key, summary_dict, items, uri_groups_by_ip)
    return _paged_ips(summary_dict, items, page, page_size)


def query_ip_uris(
    db: Session,
    source_id: int,
    start: str,
    end: str,
    ip: str,
    page: int,
    page_size: int,
    *,
    s3_client=None,
) -> dict:
    source = _source_or_error(db, source_id)
    if not ip or not ip.strip():
        raise ValueError("IP 地址不能为空")
    start_dt, end_dt, ip_filter = _scan_inputs(start, end, ip)
    cache_key = _cache_key(source, start_dt, end_dt, ip_filter)
    cached = _cache_get(cache_key)
    if cached is None:
        cached = _cache_get(_cache_key(source, start_dt, end_dt, None))
    if cached is not None:
        item = cached["ip_lookup"].get(ip_filter)
        summary = dict(cached["summary"])
        summary["matched_requests"] = item["requests"] if item else 0
        items = _uri_items_for(cached, ip_filter)
        return _paged_uris(summary, ip_filter, items, page, page_size)

    groups: dict[tuple[str, str], dict] = {}
    ip_bucket: dict | None = None

    def on_entry(entry: AlbLogEntry) -> None:
        nonlocal ip_bucket
        if ip_bucket is None:
            ip_bucket = _new_bucket()
        _bump(ip_bucket, entry)
        key = (entry.method, entry.uri)
        bucket = groups.get(key)
        if bucket is None:
            if len(groups) >= MAX_URI_GROUPS:
                raise _ScanAbort("result_limit")
            bucket = _new_bucket()
            groups[key] = bucket
        _bump(bucket, entry)

    client = s3_client or _build_s3_client(db, source)
    with tracing.job_span("alb_logs.query", {"alb_logs.source_id": source_id, "alb_logs.kind": "uris"}):
        summary = _scan(source, start_dt, end_dt, ip_filter, client, on_entry)
    summary_dict = summary.as_dict()
    ip_items = [_ip_item(ip_filter, ip_bucket, len(groups))] if ip_bucket else []
    uri_groups = {ip_filter: groups} if ip_bucket else {}
    entry = _cache_set(cache_key, summary_dict, ip_items, uri_groups)
    items = _uri_items_for(entry, ip_filter)
    return _paged_uris(summary_dict, ip_filter, items, page, page_size)


_CSV_HEADER = [
    "time", "client_ip", "method", "uri", "query", "protocol",
    "elb_status_code", "target_status_code", "received_bytes", "sent_bytes",
    "target_processing_time", "request_processing_time", "response_processing_time",
    "user_agent",
]


def _csv_safe(value) -> str:
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


def _limits_message(summary: _ScanSummary) -> str:
    labels = [_LIMIT_LABELS.get(reason, reason) for reason in summary.truncation_reasons]
    return "、".join(labels) or "数据量超过限制"


def export_csv(
    db: Session,
    source_id: int,
    start: str,
    end: str,
    ip: str | None,
    *,
    s3_client=None,
) -> tuple[str, str]:
    """Return (csv_content_with_bom, filename). Raises ValueError if truncated/too large."""
    source = _source_or_error(db, source_id)
    start_dt, end_dt, ip_filter = _scan_inputs(start, end, ip)
    rows: list[AlbLogEntry] = []

    def on_entry(entry: AlbLogEntry) -> None:
        rows.append(entry)

    client = s3_client or _build_s3_client(db, source)
    with tracing.job_span("alb_logs.export", {"alb_logs.source_id": source_id}):
        summary = _scan(
            source, start_dt, end_dt, ip_filter, client, on_entry,
            max_matched=EXPORT_MAX_ROWS,
        )
    if summary.truncated:
        raise ValueError(
            f"日志数据量超过导出限制（{_limits_message(summary)}），"
            "请缩小时间范围、细化 S3 前缀或按 IP 筛选"
        )
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(_CSV_HEADER)
    rows.sort(key=lambda row: row.timestamp)
    for entry in rows:
        writer.writerow([
            _utc_iso(entry.timestamp),
            _csv_safe(entry.client_ip),
            _csv_safe(entry.method),
            _csv_safe(entry.path),
            _csv_safe(entry.query),
            _csv_safe(entry.protocol),
            entry.elb_status_code if entry.elb_status_code is not None else "",
            entry.target_status_code if entry.target_status_code is not None else "",
            entry.received_bytes,
            entry.sent_bytes,
            entry.target_processing_time,
            entry.request_processing_time,
            entry.response_processing_time,
            _csv_safe(entry.user_agent),
        ])
    safe_ip = (ip_filter or "all").replace(":", "-")
    filename = (
        f"alb-logs-{safe_ip}-"
        f"{start_dt.strftime('%Y%m%d%H%M%S')}-{end_dt.strftime('%Y%m%d%H%M%S')}.csv"
    )
    return "\ufeff" + output.getvalue(), filename


def test_source(db: Session, source_id: int, *, s3_client=None) -> dict:
    source = _source_or_error(db, source_id)
    client = s3_client or _build_s3_client(db, source)
    try:
        resp = client.list_objects_v2(
            Bucket=source.bucket,
            Prefix=source.prefix or "",
            MaxKeys=1,
        )
    except Exception as exc:
        raise to_aws_error(exc) from exc
    if resp.get("Contents"):
        return {"ok": True, "message": "连接成功，prefix 下存在日志对象"}
    return {"ok": True, "message": "连接成功，prefix 下暂未发现日志对象"}
