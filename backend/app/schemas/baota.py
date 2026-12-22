from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.schemas.validators import clean_name, clean_token, clean_url


def _validate_panel_url(value: str) -> str:
    value = clean_url(
        value,
        label="面板地址",
        schemes=("http", "https"),
        max_length=512,
        allow_userinfo=False,
        allow_query=False,
        allow_fragment=False,
    )
    return value.rstrip("/")


class BaotaPanelCreate(BaseModel):
    name: str
    panel_url: str
    api_key: str
    verify_tls: bool = True
    enabled: bool = True

    @field_validator("name")
    @classmethod
    def _name(cls, value: str) -> str:
        return clean_name(value, label="面板名称", max_length=128)

    @field_validator("api_key")
    @classmethod
    def _api_key(cls, value: str) -> str:
        return clean_token(value, label="API 密钥", max_length=256)

    @field_validator("panel_url")
    @classmethod
    def _url(cls, value: str) -> str:
        return _validate_panel_url(value)


class BaotaPanelUpdate(BaseModel):
    name: str | None = None
    panel_url: str | None = None
    api_key: str | None = None
    verify_tls: bool | None = None
    enabled: bool | None = None

    @field_validator("name")
    @classmethod
    def _name(cls, value: str | None) -> str | None:
        return None if value is None else clean_name(value, label="面板名称", max_length=128)

    @field_validator("panel_url")
    @classmethod
    def _url(cls, value: str | None) -> str | None:
        return None if value is None else _validate_panel_url(value)

    @field_validator("api_key")
    @classmethod
    def _api_key(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not value.strip():
            return None  # blank means keep existing key
        return clean_token(value, label="API 密钥", max_length=256)


class BaotaPanelResponse(BaseModel):
    id: int
    name: str
    panel_url: str
    verify_tls: bool = True
    enabled: bool = True
    api_key_configured: bool = False
    created_at: datetime | None = None
    updated_at: datetime | None = None


class BaotaSite(BaseModel):
    id: int
    name: str


class BaotaDockerSite(BaseModel):
    id: int
    name: str
    type: str = ""
    project_name: str = ""


class BaotaOrder(BaseModel):
    index: str
    domains: list[str] = Field(default_factory=list)
    status: str = ""
    cert_timeout: int = 0
    auth_type: str = ""


class BaotaTestLog(BaseModel):
    step: str
    ok: bool
    message: str
    duration_ms: int


class BaotaTestResponse(BaseModel):
    ok: bool = True
    message: str = ""
    sites: list[BaotaSite] = Field(default_factory=list)
    orders: list[BaotaOrder] = Field(default_factory=list)
    logs: list[BaotaTestLog] = Field(default_factory=list)


class CertProviderItem(BaseModel):
    key: str
    name: str
    enabled: bool = True
