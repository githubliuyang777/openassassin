from datetime import datetime, timezone

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.validators import (
    clean_aws_region,
    clean_ip_address,
    clean_name,
    clean_s3_bucket,
    clean_s3_prefix,
    clean_time_range,
)


def _utc_iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def normalize_alb_query(
    start: str, end: str, ip: str | None = None
) -> tuple[str, str, str | None]:
    start_dt, end_dt = clean_time_range(start, end, max_days=7)
    normalized_ip = None
    if ip is not None and ip.strip():
        normalized_ip = clean_ip_address(ip, label="IP 地址")
    return _utc_iso(start_dt), _utc_iso(end_dt), normalized_ip


class AlbLogSourceCreate(BaseModel):
    name: str
    credential_id: int = Field(gt=0)
    region: str
    bucket: str
    prefix: str = ""

    @field_validator("name")
    @classmethod
    def _name(cls, value: str) -> str:
        return clean_name(value, label="日志源名称", max_length=128)

    @field_validator("region")
    @classmethod
    def _region(cls, value: str) -> str:
        return clean_aws_region(value, label="S3 区域")

    @field_validator("bucket")
    @classmethod
    def _bucket(cls, value: str) -> str:
        return clean_s3_bucket(value, label="S3 桶名")

    @field_validator("prefix")
    @classmethod
    def _prefix(cls, value: str) -> str:
        return clean_s3_prefix(value, label="S3 前缀")


class AlbLogSourceUpdate(BaseModel):
    name: str | None = None
    credential_id: int | None = Field(default=None, gt=0)
    region: str | None = None
    bucket: str | None = None
    prefix: str | None = None

    @field_validator("name")
    @classmethod
    def _name(cls, value: str | None) -> str | None:
        return None if value is None else clean_name(value, label="日志源名称", max_length=128)

    @field_validator("region")
    @classmethod
    def _region(cls, value: str | None) -> str | None:
        return None if value is None else clean_aws_region(value, label="S3 区域")

    @field_validator("bucket")
    @classmethod
    def _bucket(cls, value: str | None) -> str | None:
        return None if value is None else clean_s3_bucket(value, label="S3 桶名")

    @field_validator("prefix")
    @classmethod
    def _prefix(cls, value: str | None) -> str | None:
        return None if value is None else clean_s3_prefix(value, label="S3 前缀")


class AlbLogSourceResponse(BaseModel):
    id: int
    name: str
    credential_id: int
    credential_name: str = ""
    region: str
    bucket: str
    prefix: str
    created_at: datetime | None = None
    updated_at: datetime | None = None


class AlbLogTestResponse(BaseModel):
    ok: bool = True
    message: str = ""


class AlbLogSummary(BaseModel):
    source_id: int
    start: str
    end: str
    scanned_objects: int = 0
    scanned_lines: int = 0
    matched_requests: int = 0
    skipped_lines: int = 0
    truncated: bool = False
    truncation_reasons: list[str] = Field(default_factory=list)


class AlbLogIpItem(BaseModel):
    ip: str
    ip_location: str = ""
    requests: int
    distinct_uris: int
    status_2xx: int = 0
    status_3xx: int = 0
    status_4xx: int = 0
    status_5xx: int = 0
    status_other: int = 0
    bytes_sent: int = 0
    first_seen: str | None = None
    last_seen: str | None = None


class AlbLogIpListResponse(BaseModel):
    summary: AlbLogSummary
    total: int
    page: int
    page_size: int
    items: list[AlbLogIpItem] = Field(default_factory=list)


class AlbLogUriItem(BaseModel):
    method: str = ""
    uri: str
    requests: int
    status_2xx: int = 0
    status_3xx: int = 0
    status_4xx: int = 0
    status_5xx: int = 0
    status_other: int = 0
    bytes_sent: int = 0
    first_seen: str | None = None
    last_seen: str | None = None


class AlbLogUriListResponse(BaseModel):
    summary: AlbLogSummary
    ip: str
    total: int
    page: int
    page_size: int
    items: list[AlbLogUriItem] = Field(default_factory=list)


class AlbLogExportRequest(BaseModel):
    source_id: int = Field(gt=0)
    start: str
    end: str
    ip: str | None = None

    @model_validator(mode="after")
    def _range(self):
        start, end, ip = normalize_alb_query(self.start, self.end, self.ip)
        self.start = start
        self.end = end
        self.ip = ip
        return self
