from datetime import datetime
from typing import Optional

from pydantic import BaseModel, field_validator

from app.schemas.validators import clean_dingtalk_secret, clean_dingtalk_webhook


class DingTalkConfigUpdate(BaseModel):
    webhook_url: Optional[str] = None
    secret: Optional[str] = None
    is_enabled: Optional[bool] = None

    @field_validator("webhook_url")
    @classmethod
    def _webhook_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return clean_dingtalk_webhook(value)

    @field_validator("secret")
    @classmethod
    def _secret(cls, value: str | None) -> str | None:
        return clean_dingtalk_secret(value)


class DingTalkConfigResponse(BaseModel):
    id: int
    webhook_url: str = ""
    is_enabled: bool = False
    secret_configured: bool = False
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class DingTalkStatusResponse(BaseModel):
    configured: bool
    enabled: bool
    webhook_masked: Optional[str] = None
