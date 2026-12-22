from datetime import datetime
from typing import Optional

from pydantic import BaseModel, field_validator

from app.schemas.validators import (
    clean_env_key,
    clean_name,
    clean_secret,
    clean_text,
    clean_token,
)

CREDENTIAL_TYPES = (
    "generic",
    "kubeconfig",
    "tls_cert",
    "api_token",
    "aws",
    "ssh_password",
    "ssh_key",
)


def _clean_credential_type(value: str) -> str:
    value = clean_token(value, label="密钥类型", max_length=32).lower()
    if value not in CREDENTIAL_TYPES:
        raise ValueError(f"密钥类型只能是 {' / '.join(CREDENTIAL_TYPES)}")
    return value


class CredentialCreate(BaseModel):
    name: str
    key: str
    value: str
    description: str = ""
    type: str = "generic"
    expires_at: Optional[datetime] = None
    alert_enabled: bool = True
    notification_group_id: Optional[int] = None

    @field_validator("name")
    @classmethod
    def _name(cls, value: str) -> str:
        return clean_name(value, label="名称", max_length=128)

    @field_validator("key")
    @classmethod
    def _key(cls, value: str) -> str:
        return clean_env_key(value, label="环境变量名", max_length=128)

    @field_validator("value")
    @classmethod
    def _value(cls, value: str) -> str:
        return clean_secret(value, label="密钥值", max_length=65536)

    @field_validator("description")
    @classmethod
    def _description(cls, value: str) -> str:
        return clean_text(value, label="描述", max_length=512)

    @field_validator("type")
    @classmethod
    def _type(cls, value: str) -> str:
        return _clean_credential_type(value)


class CredentialUpdate(BaseModel):
    description: Optional[str] = None
    type: Optional[str] = None
    expires_at: Optional[datetime] = None
    alert_enabled: Optional[bool] = None
    notification_group_id: Optional[int] = None

    @field_validator("description")
    @classmethod
    def _description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return clean_text(value, label="描述", max_length=512)

    @field_validator("type")
    @classmethod
    def _type(cls, value: str | None) -> str | None:
        return None if value is None else _clean_credential_type(value)


class CredentialResponse(BaseModel):
    id: int
    name: str
    key: str
    description: str
    type: str
    expires_at: Optional[datetime] = None
    alert_enabled: bool = True
    notification_group_id: Optional[int] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class CredentialRevealResponse(BaseModel):
    id: int
    name: str
    key: str
    value: str
    description: str
    type: str
    expires_at: Optional[datetime] = None
    alert_enabled: bool = True
    notification_group_id: Optional[int] = None
