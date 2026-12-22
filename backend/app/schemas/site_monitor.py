from datetime import datetime

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.batch import BatchIdsRequest
from app.schemas.validators import (
    clean_monitor_target,
    clean_name,
    clean_status_codes,
    clean_token,
)


def _clean_monitor_type(value: str | None) -> str | None:
    if value is None:
        return None
    value = clean_token(value, label="监控类型", max_length=8).lower()
    if value not in ("http", "tcp"):
        raise ValueError("监控类型只能是 http 或 tcp")
    return value


def _clean_http_method(value: str | None) -> str | None:
    if value is None:
        return None
    value = clean_token(value, label="HTTP 方法", max_length=8).upper()
    if value not in ("GET", "HEAD"):
        raise ValueError("HTTP 方法只能是 GET 或 HEAD")
    return value


class SiteMonitorBatchSetGroupRequest(BatchIdsRequest):
    group_id: int | None = None


class SiteMonitorCreate(BaseModel):
    name: str
    target: str
    monitor_type: str = "http"
    http_method: str = "GET"
    expected_status_codes: str = "200"
    timeout: int = Field(default=10, ge=1, le=60)
    retries: int = Field(default=2, ge=0, le=10)
    check_interval: int = Field(default=300, ge=30, le=86400)
    alert_enabled: bool = True
    group_name: str = ""
    notification_group_id: int | None = None

    @field_validator("name")
    @classmethod
    def _name(cls, value: str) -> str:
        return clean_name(value, label="名称", max_length=128)

    @field_validator("monitor_type")
    @classmethod
    def _monitor_type(cls, value: str) -> str:
        return _clean_monitor_type(value) or "http"

    @field_validator("http_method")
    @classmethod
    def _http_method(cls, value: str) -> str:
        return _clean_http_method(value) or "GET"

    @field_validator("expected_status_codes")
    @classmethod
    def _status_codes(cls, value: str) -> str:
        return clean_status_codes(value)

    @field_validator("group_name")
    @classmethod
    def _group_name(cls, value: str) -> str:
        return clean_name(value, label="分组", max_length=64, required=False)

    @model_validator(mode="after")
    def _target_for_type(self):
        self.target = clean_monitor_target(self.target, self.monitor_type, label="目标地址")
        return self


class SiteMonitorUpdate(BaseModel):
    name: str | None = None
    target: str | None = None
    monitor_type: str | None = None
    http_method: str | None = None
    expected_status_codes: str | None = None
    timeout: int | None = Field(default=None, ge=1, le=60)
    retries: int | None = Field(default=None, ge=0, le=10)
    check_interval: int | None = Field(default=None, ge=30, le=86400)
    alert_enabled: bool | None = None
    group_name: str | None = None
    notification_group_id: int | None = None

    @field_validator("name")
    @classmethod
    def _name(cls, value: str | None) -> str | None:
        return None if value is None else clean_name(value, label="名称", max_length=128)

    @field_validator("monitor_type")
    @classmethod
    def _monitor_type(cls, value: str | None) -> str | None:
        return _clean_monitor_type(value)

    @field_validator("http_method")
    @classmethod
    def _http_method(cls, value: str | None) -> str | None:
        return _clean_http_method(value)

    @field_validator("expected_status_codes")
    @classmethod
    def _status_codes(cls, value: str | None) -> str | None:
        return None if value is None else clean_status_codes(value)

    @field_validator("group_name")
    @classmethod
    def _group_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return clean_name(value, label="分组", max_length=64, required=False)


class SiteMonitorResponse(BaseModel):
    id: int
    name: str
    target: str
    monitor_type: str
    http_method: str
    expected_status_codes: str
    timeout: int
    retries: int
    check_interval: int
    alert_enabled: bool
    group_name: str
    notification_group_id: int | None = None
    is_up: bool
    last_checked_at: datetime | None = None
    last_response_ms: float | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = {"from_attributes": True}


class SiteCheckResultResponse(BaseModel):
    id: int
    monitor_id: int
    is_up: bool
    status_code: int | None = None
    response_ms: float | None = None
    error: str | None = None
    checked_at: datetime | None = None

    model_config = {"from_attributes": True}
