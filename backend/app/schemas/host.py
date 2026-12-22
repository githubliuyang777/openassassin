from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.schemas.validators import (
    clean_aws_instance_id,
    clean_aws_region,
    clean_host,
    clean_name,
    clean_text,
    clean_token,
)


def _clean_username(value: str) -> str:
    return clean_token(value, label="用户名", max_length=64)


def _clean_optional_username(value: str | None) -> str | None:
    if value is None:
        return None
    return _clean_username(value)


def _clean_optional_aws_instance(value: str | None) -> str | None:
    if value is None or not value.strip():
        return None
    return clean_aws_instance_id(value)


def _clean_optional_aws_region(value: str | None) -> str | None:
    if value is None or not value.strip():
        return None
    return clean_aws_region(value)


class HostCreate(BaseModel):
    name: str
    hostname: str
    port: int = Field(default=22, ge=1, le=65535)
    username: str
    credential_id: int | None = None
    aws_instance_id: str | None = None
    aws_region: str | None = None
    aws_credential_id: int | None = None
    description: str = ""

    @field_validator("name")
    @classmethod
    def _name(cls, value: str) -> str:
        return clean_name(value, label="名称", max_length=128)

    @field_validator("hostname")
    @classmethod
    def _hostname(cls, value: str) -> str:
        return clean_host(value, label="主机地址")

    @field_validator("username")
    @classmethod
    def _username(cls, value: str) -> str:
        return _clean_username(value)

    @field_validator("description")
    @classmethod
    def _description(cls, value: str) -> str:
        return clean_text(value, label="描述", max_length=512)

    @field_validator("aws_instance_id")
    @classmethod
    def _aws_instance_id(cls, value: str | None) -> str | None:
        return _clean_optional_aws_instance(value)

    @field_validator("aws_region")
    @classmethod
    def _aws_region(cls, value: str | None) -> str | None:
        return _clean_optional_aws_region(value)


class HostImportRequest(BaseModel):
    aws_credential_id: int = Field(gt=0)
    aws_region: str
    aws_instance_id: str
    name: str | None = None
    username: str | None = None
    port: int = Field(default=22, ge=1, le=65535)
    credential_id: int | None = None
    description: str | None = None

    @field_validator("aws_region")
    @classmethod
    def _aws_region(cls, value: str) -> str:
        return clean_aws_region(value)

    @field_validator("aws_instance_id")
    @classmethod
    def _aws_instance_id(cls, value: str) -> str:
        return clean_aws_instance_id(value)

    @field_validator("name")
    @classmethod
    def _name(cls, value: str | None) -> str | None:
        return None if value is None else clean_name(value, label="名称", max_length=128)

    @field_validator("username")
    @classmethod
    def _username(cls, value: str | None) -> str | None:
        return _clean_optional_username(value)

    @field_validator("description")
    @classmethod
    def _description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return clean_text(value, label="描述", max_length=512)


class HostUpdate(BaseModel):
    name: str | None = None
    hostname: str | None = None
    port: int | None = Field(default=None, ge=1, le=65535)
    username: str | None = None
    credential_id: int | None = None
    aws_instance_id: str | None = None
    aws_region: str | None = None
    aws_credential_id: int | None = None
    description: str | None = None
    alert_enabled: bool | None = None
    notification_group_id: int | None = None

    @field_validator("name")
    @classmethod
    def _name(cls, value: str | None) -> str | None:
        return None if value is None else clean_name(value, label="名称", max_length=128)

    @field_validator("hostname")
    @classmethod
    def _hostname(cls, value: str | None) -> str | None:
        return None if value is None else clean_host(value, label="主机地址")

    @field_validator("username")
    @classmethod
    def _username(cls, value: str | None) -> str | None:
        return _clean_optional_username(value)

    @field_validator("description")
    @classmethod
    def _description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return clean_text(value, label="描述", max_length=512)

    @field_validator("aws_instance_id")
    @classmethod
    def _aws_instance_id(cls, value: str | None) -> str | None:
        return _clean_optional_aws_instance(value)

    @field_validator("aws_region")
    @classmethod
    def _aws_region(cls, value: str | None) -> str | None:
        return _clean_optional_aws_region(value)


class HostResponse(BaseModel):
    id: int
    name: str
    hostname: str
    port: int
    username: str
    credential_id: int | None = None
    aws_instance_id: str | None = None
    aws_region: str | None = None
    aws_credential_id: int | None = None
    description: str
    agent_version: str = ""
    last_seen_at: datetime | None = None
    is_online: bool = False
    cpu_usage: float = 0.0
    cpu_count: int = 0
    mem_usage: float = 0.0
    disk_usage: float = 0.0
    alert_enabled: bool = True
    notification_group_id: int | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = {"from_attributes": True}
