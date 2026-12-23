"""Shared input validation/normalization helpers.

All helpers raise ValueError with a user-facing Chinese message; Pydantic turns
that into a 422 response. Secrets/content are never rewritten, only validated.
"""
from __future__ import annotations

import ipaddress
import re
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import parse_qs, urlparse

# C0/C1 controls + DEL, and invisible/bidi formatting characters.
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f-\x9f]")
# Multiline/secret fields may keep tab, LF and CR.
_CONTROL_MULTI_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")
_INVISIBLE_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff]")
_WHITESPACE_RE = re.compile(r"\s")

_HOST_LABEL = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
_HOSTNAME_RE = re.compile(rf"^(?:{_HOST_LABEL})(?:\.(?:{_HOST_LABEL}))*$")
DOMAIN_RE = re.compile(
    r"^(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)+[a-zA-Z]{2,}$"
)
ENV_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
EMAIL_RE = re.compile(
    r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@"
    r"(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,}$"
)
MOBILE_RE = re.compile(r"^1[3-9]\d{9}$")
GITHUB_REPO_RE = re.compile(
    r"^https://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$"
)
REPO_PART_RE = re.compile(r"^[A-Za-z0-9_.-]+$")
AWS_INSTANCE_RE = re.compile(r"^i-[0-9a-f]{8,17}$")
AWS_REGION_RE = re.compile(r"^[a-z]{2}(?:-[a-z]+)+-\d+$")
DINGTALK_SECRET_RE = re.compile(r"^SEC[0-9a-fA-F]{64}$")
RECOVERY_CODE_RE = re.compile(r"^[A-Z0-9]{4}-[A-Z0-9]{4}-[A-Z0-9]{2}$")
DIGITS6_RE = re.compile(r"^\d{6}$")
S3_BUCKET_LABEL_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]*[a-z0-9])?$")
S3_BUCKET_IPV4_RE = re.compile(r"^\d+\.\d+\.\d+\.\d+$")
S3_PREFIX_RE = re.compile(r"^[A-Za-z0-9._/-]+$")


def _require_str(value: Any, label: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{label}必须是字符串")
    return value


def _reject_control(value: str, label: str) -> None:
    if _CONTROL_RE.search(value) or _INVISIBLE_RE.search(value):
        raise ValueError(f"{label}包含非法控制字符或不可见字符")


def clean_name(
    value: str, label: str = "名称", max_length: int = 128, required: bool = True
) -> str:
    value = _require_str(value, label).strip()
    if not value:
        if required:
            raise ValueError(f"{label}不能为空")
        return ""
    if len(value) > max_length:
        raise ValueError(f"{label}长度不能超过{max_length}个字符")
    _reject_control(value, label)
    return value


def clean_text(
    value: str,
    label: str = "文本",
    max_length: int = 512,
    required: bool = False,
) -> str:
    value = _require_str(value, label).strip()
    if not value:
        if required:
            raise ValueError(f"{label}不能为空")
        return ""
    if len(value) > max_length:
        raise ValueError(f"{label}长度不能超过{max_length}个字符")
    _reject_control(value, label)
    return value


def clean_multiline(
    value: str,
    label: str = "内容",
    max_length: int = 262144,
    required: bool = False,
    strip_outer: bool = False,
) -> str:
    value = _require_str(value, label)
    if strip_outer:
        value = value.strip()
    if required and not value.strip():
        raise ValueError(f"{label}不能为空")
    if len(value) > max_length:
        raise ValueError(f"{label}长度不能超过{max_length}个字符")
    if _CONTROL_MULTI_RE.search(value) or _INVISIBLE_RE.search(value):
        raise ValueError(f"{label}包含非法控制字符或不可见字符")
    return value


def clean_secret(
    value: str,
    label: str = "密钥",
    max_length: int = 65536,
    required: bool = True,
) -> str:
    value = _require_str(value, label)
    if required and not value.strip():
        raise ValueError(f"{label}不能为空")
    if len(value) > max_length:
        raise ValueError(f"{label}长度不能超过{max_length}个字符")
    if _CONTROL_MULTI_RE.search(value) or _INVISIBLE_RE.search(value):
        raise ValueError(f"{label}包含非法控制字符或不可见字符")
    return value


def clean_token(
    value: str,
    label: str = "标识",
    max_length: int = 128,
    required: bool = True,
    pattern: re.Pattern[str] | None = None,
    pattern_message: str | None = None,
) -> str:
    value = _require_str(value, label).strip()
    if not value:
        if required:
            raise ValueError(f"{label}不能为空")
        return ""
    if len(value) > max_length:
        raise ValueError(f"{label}长度不能超过{max_length}个字符")
    if _WHITESPACE_RE.search(value):
        raise ValueError(f"{label}不能包含空格、换行或制表符")
    _reject_control(value, label)
    if pattern is not None and not pattern.fullmatch(value):
        raise ValueError(pattern_message or f"{label}格式不正确")
    return value


def clean_host(value: str, label: str = "主机地址") -> str:
    value = clean_token(value, label=label, max_length=253)
    if any(ch in value for ch in "/@?#"):
        raise ValueError(f"{label}格式不正确，不能包含协议、路径或参数")
    try:
        return str(ipaddress.ip_address(value))
    except ValueError:
        pass
    if "%" in value or re.fullmatch(r"[0-9.]+", value):
        raise ValueError(f"{label}格式不正确，请输入有效的 IP 或域名")
    if not _HOSTNAME_RE.fullmatch(value):
        raise ValueError(f"{label}格式不正确，请输入有效的 IP 或域名")
    return value.lower()


def clean_domain(value: str, label: str = "域名", max_length: int = 256) -> str:
    value = _require_str(value, label).strip().lower()
    if not value:
        raise ValueError(f"{label}不能为空")
    if len(value) > max_length:
        raise ValueError(f"{label}长度不能超过{max_length}个字符")
    if _WHITESPACE_RE.search(value) or _CONTROL_RE.search(value) or _INVISIBLE_RE.search(value):
        raise ValueError(f"{label}不能包含空格、换行或非法字符")
    if not DOMAIN_RE.fullmatch(value):
        raise ValueError(f"{label}格式不正确，示例：example.com")
    return value


def parse_host_port(
    value: str, *, default_port: int | None = None, label: str = "目标地址"
) -> tuple[str, int]:
    """Parse host[:port], [IPv6]:port or bare IPv6/host. Returns (host, port)."""
    value = _require_str(value, label).strip()
    if not value:
        raise ValueError(f"{label}不能为空")
    if _WHITESPACE_RE.search(value) or _CONTROL_RE.search(value) or _INVISIBLE_RE.search(value):
        raise ValueError(f"{label}不能包含空格、换行或不可见字符")
    if any(ch in value for ch in "/?#@"):
        raise ValueError(f"{label}格式不正确，不能包含协议、路径或参数")

    def _port(port_str: str) -> int:
        if not port_str.isdigit():
            raise ValueError(f"{label}端口必须是数字")
        port = int(port_str)
        if not 1 <= port <= 65535:
            raise ValueError(f"{label}端口必须在 1-65535 之间")
        return port

    if value.startswith("["):
        match = re.fullmatch(r"\[([^\]]+)\](?::([^:]*))?", value)
        if not match:
            raise ValueError(f"{label}格式不正确，IPv6 端口格式为 [地址]:端口")
        try:
            host = str(ipaddress.IPv6Address(match.group(1)))
        except ValueError as exc:
            raise ValueError(f"{label}中的 IPv6 地址格式不正确") from exc
        port_str = match.group(2)
        if port_str is None:
            if default_port is None:
                raise ValueError(f"{label}缺少端口，格式为 [IPv6]:端口")
            return host, default_port
        return host, _port(port_str)

    if value.count(":") >= 2:
        try:
            host = str(ipaddress.IPv6Address(value))
        except ValueError as exc:
            raise ValueError(f"{label}格式不正确，IPv6 带端口请写成 [地址]:端口") from exc
        if default_port is None:
            raise ValueError(f"{label}缺少端口，格式为 host:port")
        return host, default_port

    if ":" in value:
        host_part, port_part = value.split(":", 1)
        if not host_part:
            raise ValueError(f"{label}格式不正确，缺少主机地址")
        return clean_host(host_part, label=label), _port(port_part)

    host = clean_host(value, label=label)
    if default_port is None:
        raise ValueError(f"{label}缺少端口，格式为 host:port")
    return host, default_port


def clean_url(
    value: str,
    label: str = "URL",
    *,
    schemes: tuple[str, ...] = ("http", "https"),
    max_length: int = 2048,
    required: bool = True,
    allow_userinfo: bool = False,
    allow_query: bool = True,
    allow_fragment: bool = True,
    allowed_hosts: tuple[str, ...] | None = None,
) -> str:
    value = _require_str(value, label).strip()
    if not value:
        if required:
            raise ValueError(f"{label}不能为空")
        return ""
    if len(value) > max_length:
        raise ValueError(f"{label}长度不能超过{max_length}个字符")
    if (
        _WHITESPACE_RE.search(value)
        or _CONTROL_RE.search(value)
        or _INVISIBLE_RE.search(value)
    ):
        raise ValueError(f"{label}不能包含空格、换行或非法字符")
    try:
        parsed = urlparse(value)
        hostname = parsed.hostname
    except ValueError as exc:
        raise ValueError(f"{label}格式不正确") from exc
    scheme = (parsed.scheme or "").lower()
    if scheme not in schemes:
        prefix = "/".join(f"{s}://" for s in schemes)
        raise ValueError(f"{label}必须以 {prefix} 开头")
    if not parsed.netloc or not hostname:
        raise ValueError(f"{label}格式不正确，缺少主机地址")
    if not allow_userinfo and (parsed.username is not None or parsed.password is not None):
        raise ValueError(f"{label}不能包含用户名或密码")
    try:
        port = parsed.port
    except ValueError as exc:
        raise ValueError(f"{label}端口格式不正确") from exc
    if port is not None and not 1 <= port <= 65535:
        raise ValueError(f"{label}端口必须在 1-65535 之间")
    clean_host(hostname, label=label)
    if not allow_query and parsed.query:
        raise ValueError(f"{label}不能包含查询参数")
    if not allow_fragment and parsed.fragment:
        raise ValueError(f"{label}不能包含 URL 片段")
    if allowed_hosts is not None and hostname.lower() not in allowed_hosts:
        raise ValueError(f"{label}域名必须是 {' / '.join(allowed_hosts)}")
    return value


def clean_monitor_target(value: str, monitor_type: str, label: str = "目标地址") -> str:
    value = _require_str(value, label).strip()
    if not value:
        raise ValueError(f"{label}不能为空")
    if len(value) > 512:
        raise ValueError(f"{label}长度不能超过512个字符")
    if monitor_type == "http":
        return clean_url(
            value,
            label=label,
            schemes=("http", "https"),
            max_length=512,
            allow_userinfo=False,
        )
    if monitor_type == "tcp":
        parse_host_port(value, default_port=80, label=label)
        return value
    raise ValueError("监控类型只能是 http 或 tcp")


def clean_status_codes(value: str, label: str = "期望状态码", max_length: int = 64) -> str:
    value = _require_str(value, label).strip()
    if not value:
        raise ValueError(f"{label}不能为空")
    if len(value) > max_length:
        raise ValueError(f"{label}长度不能超过{max_length}个字符")
    if _CONTROL_RE.search(value) or _INVISIBLE_RE.search(value):
        raise ValueError(f"{label}包含非法控制字符或不可见字符")
    codes: list[int] = []
    for raw in value.split(","):
        part = raw.strip()
        if not re.fullmatch(r"\d{3}", part):
            raise ValueError(f"{label}格式不正确，应为逗号分隔的 100-599，如 200,301")
        code = int(part)
        if not 100 <= code <= 599:
            raise ValueError(f"{label}中的状态码 {code} 必须在 100-599 之间")
        if code not in codes:
            codes.append(code)
    if not codes:
        raise ValueError(f"{label}不能为空")
    return ",".join(str(c) for c in codes)


def clean_email(value: str, label: str = "邮箱", max_length: int = 254) -> str:
    value = _require_str(value, label).strip()
    if not value:
        raise ValueError(f"{label}不能为空")
    if len(value) > max_length:
        raise ValueError(f"{label}长度不能超过{max_length}个字符")
    if (
        _WHITESPACE_RE.search(value)
        or _CONTROL_RE.search(value)
        or _INVISIBLE_RE.search(value)
    ):
        raise ValueError(f"{label}不能包含空格、换行或非法字符")
    if not EMAIL_RE.fullmatch(value):
        raise ValueError(f"{label}格式不正确")
    local = value.split("@", 1)[0]
    if local.startswith(".") or local.endswith(".") or ".." in local:
        raise ValueError(f"{label}格式不正确")
    return value


def clean_env_key(value: str, label: str = "环境变量名", max_length: int = 128) -> str:
    return clean_token(
        value,
        label=label,
        max_length=max_length,
        pattern=ENV_KEY_RE,
        pattern_message=f"{label}只能包含字母、数字和下划线，且不能以数字开头",
    )


def clean_env_vars(
    value: Any,
    label: str = "环境变量",
    *,
    max_entries: int = 100,
    max_value_length: int = 4096,
) -> dict[str, str]:
    if not isinstance(value, dict):
        raise ValueError(f"{label}格式不正确，必须是键值对象")
    if len(value) > max_entries:
        raise ValueError(f"{label}数量不能超过{max_entries}个")
    cleaned: dict[str, str] = {}
    for raw_key, raw_value in value.items():
        if not isinstance(raw_key, str):
            raise ValueError(f"{label}名称必须是字符串")
        key = clean_env_key(raw_key, label=f"{label}名")
        if key in cleaned:
            raise ValueError(f"{label}名重复：{key}")
        if not isinstance(raw_value, str):
            raise ValueError(f"{label} {key} 的值必须是字符串")
        if len(raw_value) > max_value_length:
            raise ValueError(f"{label} {key} 的值长度不能超过{max_value_length}个字符")
        if _CONTROL_MULTI_RE.search(raw_value) or _INVISIBLE_RE.search(raw_value):
            raise ValueError(f"{label} {key} 的值包含非法控制字符")
        cleaned[key] = raw_value
    return cleaned


def parse_repo_url(value: str, label: str = "仓库地址") -> tuple[str, str, str]:
    value = _require_str(value, label).strip()
    if not value:
        raise ValueError(f"{label}不能为空")
    if len(value) > 512:
        raise ValueError(f"{label}长度不能超过512个字符")
    if (
        _WHITESPACE_RE.search(value)
        or _CONTROL_RE.search(value)
        or _INVISIBLE_RE.search(value)
    ):
        raise ValueError(f"{label}不能包含空格、换行或非法字符")
    match = GITHUB_REPO_RE.fullmatch(value)
    if not match:
        raise ValueError(f"{label}格式不正确，示例：https://github.com/owner/repo")
    owner, repo = match.group(1), match.group(2)
    for part, part_label in ((owner, "仓库所有者"), (repo, "仓库名称")):
        if part in (".", "..") or not REPO_PART_RE.fullmatch(part) or len(part) > 128:
            raise ValueError(f"{label}格式不正确，{part_label}包含非法字符")
    return f"https://github.com/{owner}/{repo}", owner, repo


def clean_repo_url(value: str, label: str = "仓库地址") -> str:
    return parse_repo_url(value, label)[0]


def clean_repo_part(value: str, label: str) -> str:
    return clean_token(
        value,
        label=label,
        max_length=128,
        pattern=REPO_PART_RE,
        pattern_message=f"{label}只能包含字母、数字、点、下划线和短横线",
    )


def clean_mobile(value: str, label: str = "手机号") -> str:
    value = _require_str(value, label).strip()
    if not MOBILE_RE.fullmatch(value):
        raise ValueError(f"{label}格式不正确，请输入 11 位手机号")
    return value


def validate_recipient_address(channel_type: str, address: str) -> str:
    if channel_type == "email":
        return clean_email(address, label="邮箱地址", max_length=128)
    if channel_type == "dingtalk":
        return clean_mobile(address, label="钉钉手机号")
    raise ValueError("渠道类型只能是 email 或 dingtalk")


def clean_dingtalk_webhook(value: str, label: str = "钉钉 Webhook 地址") -> str:
    value = clean_url(
        value,
        label=label,
        schemes=("https",),
        max_length=512,
        allow_userinfo=False,
        allow_query=True,
        allow_fragment=False,
        allowed_hosts=("oapi.dingtalk.com",),
    )
    parsed = urlparse(value)
    if parsed.path != "/robot/send":
        raise ValueError(f"{label}路径必须为 /robot/send")
    token = parse_qs(parsed.query).get("access_token", [""])[0].strip()
    if not token:
        raise ValueError(f"{label}缺少 access_token 参数")
    return value


def clean_dingtalk_secret(value: str | None, label: str = "加签密钥") -> str | None:
    if value is None:
        return None
    value = _require_str(value, label).strip()
    if not value:
        return ""
    if not DINGTALK_SECRET_RE.fullmatch(value):
        raise ValueError(f"{label}格式不正确，应为 SEC 开头的 64 位十六进制字符串")
    return value


def clean_aws_instance_id(value: str, label: str = "AWS 实例 ID") -> str:
    value = clean_token(value, label=label, max_length=32).lower()
    if not AWS_INSTANCE_RE.fullmatch(value):
        raise ValueError(f"{label}格式不正确，示例：i-0123456789abcdef0")
    return value


def clean_aws_region(value: str, label: str = "AWS 区域") -> str:
    value = clean_token(value, label=label, max_length=32).lower()
    if not AWS_REGION_RE.fullmatch(value):
        raise ValueError(f"{label}格式不正确，示例：us-east-1")
    return value


def clean_password(value: str, label: str = "新密码", min_length: int = 6, max_bytes: int = 72) -> str:
    value = _require_str(value, label)
    if not value.strip():
        raise ValueError(f"{label}不能全为空白")
    if len(value) < min_length:
        raise ValueError(f"{label}至少{min_length}位")
    if len(value.encode("utf-8")) > max_bytes:
        raise ValueError(f"{label}长度不能超过{max_bytes}字节")
    return value


def clean_digits6(value: str, label: str = "验证码") -> str:
    value = _require_str(value, label).strip()
    if not DIGITS6_RE.fullmatch(value):
        raise ValueError(f"{label}必须是6位数字")
    return value


def clean_recovery_code(value: str, label: str = "恢复码") -> str:
    value = _require_str(value, label).strip().upper()
    if not RECOVERY_CODE_RE.fullmatch(value):
        raise ValueError(f"{label}格式不正确，示例：ABCD-EFGH-IJ")
    return value

def clean_s3_bucket(value: str, label: str = "S3 桶名") -> str:
    value = _require_str(value, label).strip()
    if not value:
        raise ValueError(f"{label}不能为空")
    if len(value) < 3 or len(value) > 63:
        raise ValueError(f"{label}长度必须在 3-63 个字符之间")
    if (
        _WHITESPACE_RE.search(value)
        or _CONTROL_RE.search(value)
        or _INVISIBLE_RE.search(value)
        or not re.fullmatch(r"[a-z0-9.-]+", value)
    ):
        raise ValueError(f"{label}只能包含小写字母、数字、点和短横线")
    if value.startswith((".", "-")) or value.endswith((".", "-")) or ".." in value:
        raise ValueError(f"{label}不能以点或短横线开头/结尾，也不能包含连续的点")
    labels = value.split(".")
    if any(not S3_BUCKET_LABEL_RE.fullmatch(part) for part in labels):
        raise ValueError(f"{label}格式不正确，每段必须以字母或数字开头和结尾")
    if S3_BUCKET_IPV4_RE.fullmatch(value):
        raise ValueError(f"{label}不能是 IP 地址格式")
    return value


def clean_s3_prefix(value: str, label: str = "S3 前缀", max_length: int = 256) -> str:
    value = _require_str(value, label).strip().strip("/")
    if not value:
        return ""
    if len(value) > max_length:
        raise ValueError(f"{label}长度不能超过{max_length}个字符")
    if (
        _WHITESPACE_RE.search(value)
        or _CONTROL_RE.search(value)
        or _INVISIBLE_RE.search(value)
        or not S3_PREFIX_RE.fullmatch(value)
    ):
        raise ValueError(f"{label}只能包含字母、数字和 / _ . -")
    if ".." in value or "//" in value or "\\" in value:
        raise ValueError(f"{label}不能包含 ..、// 或反斜杠")
    return value


def clean_ip_address(value: str, label: str = "IP 地址") -> str:
    value = _require_str(value, label).strip()
    if not value:
        raise ValueError(f"{label}不能为空")
    if _WHITESPACE_RE.search(value) or _CONTROL_RE.search(value) or _INVISIBLE_RE.search(value):
        raise ValueError(f"{label}格式不正确，请输入单个 IPv4/IPv6 地址")
    try:
        return str(ipaddress.ip_address(value))
    except ValueError as exc:
        raise ValueError(f"{label}格式不正确，请输入单个 IPv4/IPv6 地址") from exc


def parse_iso_datetime(value: str, label: str = "时间") -> datetime:
    value = _require_str(value, label).strip()
    if not value:
        raise ValueError(f"{label}不能为空")
    if _WHITESPACE_RE.search(value) or _CONTROL_RE.search(value) or _INVISIBLE_RE.search(value):
        raise ValueError(f"{label}格式不正确，需为 ISO 8601 时间")
    normalized = value[:-1] + "+00:00" if value.endswith(("Z", "z")) else value
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise ValueError(f"{label}格式不正确，需为 ISO 8601 时间") from exc
    if parsed.tzinfo is None:
        raise ValueError(f"{label}必须包含时区（Z 或 ±HH:MM）")
    return parsed.astimezone(timezone.utc)


def clean_time_range(
    start: str, end: str, max_days: int = 7
) -> tuple[datetime, datetime]:
    start_dt = parse_iso_datetime(start, label="开始时间")
    end_dt = parse_iso_datetime(end, label="结束时间")
    if end_dt <= start_dt:
        raise ValueError("结束时间必须晚于开始时间")
    if end_dt - start_dt > timedelta(days=max_days):
        raise ValueError(f"查询时间范围不能超过{max_days}天")
    return start_dt, end_dt
