from datetime import datetime

from pydantic import BaseModel, field_validator

from app.schemas.validators import clean_multiline, clean_name

_MAX_NOTEPAD_CONTENT = 256 * 1024


class NotepadCreate(BaseModel):
    title: str
    content: str = ""

    @field_validator("title")
    @classmethod
    def _title(cls, value: str) -> str:
        return clean_name(value, label="标题", max_length=256)

    @field_validator("content")
    @classmethod
    def _content(cls, value: str) -> str:
        return clean_multiline(value, label="内容", max_length=_MAX_NOTEPAD_CONTENT)


class NotepadUpdate(BaseModel):
    title: str | None = None
    content: str | None = None

    @field_validator("title")
    @classmethod
    def _title(cls, value: str | None) -> str | None:
        return None if value is None else clean_name(value, label="标题", max_length=256)

    @field_validator("content")
    @classmethod
    def _content(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return clean_multiline(value, label="内容", max_length=_MAX_NOTEPAD_CONTENT)


class NotepadResponse(BaseModel):
    id: int
    title: str
    content: str
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = {"from_attributes": True}
