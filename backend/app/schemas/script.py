from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, field_validator

from app.schemas.validators import (
    clean_env_vars,
    clean_multiline,
    clean_name,
    clean_text,
    clean_token,
)

_MAX_SCRIPT_CONTENT = 256 * 1024


def _clean_script_type(value: str) -> str:
    value = clean_token(value, label="脚本类型", max_length=16).lower()
    if value not in ("shell", "python"):
        raise ValueError("脚本类型只能是 shell 或 python")
    return value


class ScriptCreate(BaseModel):
    name: str
    description: str = ""
    type: str  # shell | python
    content: str
    timeout: int = Field(default=300, ge=1, le=3600)
    env_vars: dict = Field(default_factory=dict)

    @field_validator("name")
    @classmethod
    def _name(cls, value: str) -> str:
        return clean_name(value, label="脚本名称", max_length=128)

    @field_validator("description")
    @classmethod
    def _description(cls, value: str) -> str:
        return clean_text(value, label="描述", max_length=512)

    @field_validator("type")
    @classmethod
    def _type(cls, value: str) -> str:
        return _clean_script_type(value)

    @field_validator("content")
    @classmethod
    def _content(cls, value: str) -> str:
        return clean_multiline(
            value,
            label="脚本内容",
            max_length=_MAX_SCRIPT_CONTENT,
            required=True,
        )

    @field_validator("env_vars")
    @classmethod
    def _env_vars(cls, value: dict) -> dict:
        return clean_env_vars(value)


class ScriptUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    type: Optional[str] = None
    content: Optional[str] = None
    timeout: Optional[int] = Field(default=None, ge=1, le=3600)
    env_vars: Optional[dict] = None

    @field_validator("name")
    @classmethod
    def _name(cls, value: str | None) -> str | None:
        return None if value is None else clean_name(value, label="脚本名称", max_length=128)

    @field_validator("description")
    @classmethod
    def _description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return clean_text(value, label="描述", max_length=512)

    @field_validator("type")
    @classmethod
    def _type(cls, value: str | None) -> str | None:
        return None if value is None else _clean_script_type(value)

    @field_validator("content")
    @classmethod
    def _content(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return clean_multiline(
            value,
            label="脚本内容",
            max_length=_MAX_SCRIPT_CONTENT,
            required=True,
        )

    @field_validator("env_vars")
    @classmethod
    def _env_vars(cls, value: dict | None) -> dict | None:
        return None if value is None else clean_env_vars(value)


class ScriptResponse(BaseModel):
    id: int
    name: str
    description: str
    type: str
    content: str
    timeout: int
    env_vars: dict
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ScriptExecuteRequest(BaseModel):
    credential_ids: list[int] = Field(default_factory=list, max_length=100)

    @field_validator("credential_ids")
    @classmethod
    def _credential_ids(cls, value: list[int]) -> list[int]:
        if any(item <= 0 for item in value):
            raise ValueError("凭证 ID 必须是正整数")
        return list(dict.fromkeys(value))
