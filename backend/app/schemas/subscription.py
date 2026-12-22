from datetime import datetime
from pydantic import BaseModel, Field, field_validator

from app.schemas.validators import (
    clean_name,
    clean_repo_part,
    clean_repo_url,
    clean_token,
)


def _clean_platform(value: str | None) -> str | None:
    if value is None:
        return None
    value = clean_token(value, label="仓库平台", max_length=32).lower()
    if value != "github":
        raise ValueError("仓库平台仅支持 github")
    return value


def _clean_optional_repo_part(value: str | None, label: str) -> str | None:
    if value is None:
        return None
    if not value.strip():
        return ""
    return clean_repo_part(value, label)


class SubscriptionCreate(BaseModel):
    name: str
    repo_url: str
    repo_platform: str = "github"
    repo_owner: str = ""
    repo_name: str = ""
    alert_enabled: bool = True
    notification_group_id: int | None = None

    @field_validator("name")
    @classmethod
    def _name(cls, value: str) -> str:
        return clean_name(value, label="名称", max_length=128)

    @field_validator("repo_url")
    @classmethod
    def _repo_url(cls, value: str) -> str:
        return clean_repo_url(value, label="仓库地址")

    @field_validator("repo_platform")
    @classmethod
    def _platform(cls, value: str) -> str:
        return _clean_platform(value) or "github"

    @field_validator("repo_owner")
    @classmethod
    def _owner(cls, value: str) -> str:
        return _clean_optional_repo_part(value, "仓库所有者") or ""

    @field_validator("repo_name")
    @classmethod
    def _repo_name(cls, value: str) -> str:
        return _clean_optional_repo_part(value, "仓库名称") or ""


class SubscriptionUpdate(BaseModel):
    name: str | None = None
    repo_url: str | None = None
    repo_platform: str | None = None
    repo_owner: str | None = None
    repo_name: str | None = None
    alert_enabled: bool | None = None
    notification_group_id: int | None = None

    @field_validator("name")
    @classmethod
    def _name(cls, value: str | None) -> str | None:
        return None if value is None else clean_name(value, label="名称", max_length=128)

    @field_validator("repo_url")
    @classmethod
    def _repo_url(cls, value: str | None) -> str | None:
        return None if value is None else clean_repo_url(value, label="仓库地址")

    @field_validator("repo_platform")
    @classmethod
    def _platform(cls, value: str | None) -> str | None:
        return _clean_platform(value)

    @field_validator("repo_owner")
    @classmethod
    def _owner(cls, value: str | None) -> str | None:
        return _clean_optional_repo_part(value, "仓库所有者")

    @field_validator("repo_name")
    @classmethod
    def _repo_name(cls, value: str | None) -> str | None:
        return _clean_optional_repo_part(value, "仓库名称")


class SubscriptionResponse(BaseModel):
    id: int
    name: str
    repo_url: str
    repo_platform: str
    repo_owner: str
    repo_name: str
    last_version: str
    last_checked_at: datetime | None = None
    alert_count: int = 0
    alert_enabled: bool = True
    notification_group_id: int | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = {"from_attributes": True}


class SubscriptionAlertResponse(BaseModel):
    id: int
    subscription_id: int
    alert_type: str
    title: str
    summary: str
    url: str
    occurred_at: datetime | None = None
    is_read: bool = False
    created_at: datetime | None = None

    model_config = {"from_attributes": True}


class RepoLookupRequest(BaseModel):
    repo_url: str

    @field_validator("repo_url")
    @classmethod
    def _repo_url(cls, value: str) -> str:
        return clean_repo_url(value, label="仓库地址")


class RepoLookupResponse(BaseModel):
    repo_owner: str
    repo_name: str
    repo_platform: str
    description: str = ""
    latest_version: str = ""
