from datetime import datetime
from typing import Optional, List

from pydantic import BaseModel, model_validator

from app.schemas.validators import (
    clean_name,
    clean_text,
    clean_token,
    validate_recipient_address,
)


def _clean_channel(value: str | None) -> str | None:
    if value is None:
        return None
    value = clean_token(value, label="渠道类型", max_length=16).lower()
    if value not in ("email", "dingtalk"):
        raise ValueError("渠道类型只能是 email 或 dingtalk")
    return value


# ── Recipient ─────────────────────────────────────────────────────────────────

class NotificationRecipientCreate(BaseModel):
    name: str
    channel_type: str = "email"
    address: str
    group_id: int

    @model_validator(mode="after")
    def _validate_fields(self):
        self.name = clean_name(self.name, label="名称", max_length=64)
        self.channel_type = _clean_channel(self.channel_type) or "email"
        self.address = validate_recipient_address(self.channel_type, self.address)
        return self


class NotificationRecipientUpdate(BaseModel):
    name: Optional[str] = None
    channel_type: Optional[str] = None
    address: Optional[str] = None
    group_id: Optional[int] = None

    @model_validator(mode="after")
    def _clean_fields(self):
        if self.name is not None:
            self.name = clean_name(self.name, label="名称", max_length=64)
        if self.channel_type is not None:
            self.channel_type = _clean_channel(self.channel_type) or "email"
        if self.address is not None:
            self.address = clean_text(self.address, label="地址", max_length=128, required=True)
        return self


class NotificationRecipientResponse(BaseModel):
    id: int
    name: str
    channel_type: str
    address: str
    group_id: int
    created_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


# ── Group ─────────────────────────────────────────────────────────────────────

class NotificationGroupCreate(BaseModel):
    name: str

    @model_validator(mode="after")
    def _name(self):
        self.name = clean_name(self.name, label="通知组名称", max_length=64)
        return self


class NotificationGroupUpdate(BaseModel):
    name: Optional[str] = None

    @model_validator(mode="after")
    def _name(self):
        if self.name is not None:
            self.name = clean_name(self.name, label="通知组名称", max_length=64)
        return self


class NotificationGroupResponse(BaseModel):
    id: int
    name: str
    recipients: List[NotificationRecipientResponse] = []
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}
