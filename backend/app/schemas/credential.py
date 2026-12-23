from datetime import datetime
import json
from typing import Optional

from pydantic import BaseModel, field_validator, model_validator

from app.schemas.validators import (
    clean_aws_region,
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


def _validate_aws_value(value: str) -> None:
    try:
        data = json.loads(value)
    except (json.JSONDecodeError, TypeError) as exc:
        raise ValueError("AWS 凭证值必须为 JSON，包含 access_key_id 和 secret_access_key") from exc
    if not isinstance(data, dict):
        raise ValueError("AWS 凭证值必须为 JSON 对象")
    for key in ("access_key_id", "secret_access_key"):
        field = data.get(key)
        if not isinstance(field, str) or not field.strip():
            raise ValueError(f"AWS 凭证缺少 {key}")
        cleaned = clean_token(field, label=key, max_length=512)
        if cleaned != field:
            raise ValueError(f"AWS 凭证 {key} 不能包含首尾空白")
    token = data.get("session_token")
    if token not in (None, ""):
        if not isinstance(token, str):
            raise ValueError("AWS 凭证 session_token 必须是字符串")
        cleaned = clean_token(token, label="session_token", max_length=4096)
        if cleaned != token:
            raise ValueError("AWS 凭证 session_token 不能包含首尾空白")
    region = data.get("region")
    if region not in (None, ""):
        if not isinstance(region, str):
            raise ValueError("AWS 凭证 region 必须是字符串")
        clean_aws_region(region)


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

    @model_validator(mode="after")
    def _validate_aws(self):
        if self.type == "aws":
            _validate_aws_value(self.value)
        return self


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
