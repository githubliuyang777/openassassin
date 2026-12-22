from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.schemas.validators import clean_domain, clean_token


class DomainCreate(BaseModel):
    domain: str
    port: int = Field(default=443, ge=1, le=65535)

    @field_validator("domain")
    @classmethod
    def _domain(cls, value: str) -> str:
        return clean_domain(value, label="域名", max_length=256)


class DomainBatchImport(BaseModel):
    domains: list[str] = Field(min_length=1, max_length=500)


class DomainUpdate(BaseModel):
    port: int | None = Field(default=None, ge=1, le=65535)
    alert_enabled: bool | None = None
    notification_group_id: int | None = None
    cert_provider: str | None = None
    cert_provider_config: dict | None = None
    cert_auto_renew: bool | None = None

    @field_validator("cert_provider")
    @classmethod
    def _cert_provider(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return clean_token(value, label="证书维护平台", max_length=32, required=False).lower()


class DomainResponse(BaseModel):
    id: int
    domain: str
    port: int
    ssl_subject: str | None = None
    ssl_issuer: str | None = None
    ssl_not_before: datetime | None = None
    ssl_not_after: datetime | None = None
    ssl_expired: bool = False
    ssl_probe_ok: bool = True
    ssl_probe_error: str = ""
    ssl_chain_valid: bool | None = None
    ssl_chain_error: str = ""
    ssl_chain_certs: int = 0
    ssl_chain_info: list[dict] = Field(default_factory=list)
    alert_enabled: bool = True
    notification_group_id: int | None = None
    cert_provider: str = "none"
    cert_provider_config: dict = Field(default_factory=dict)
    cert_auto_renew: bool = False
    last_renew_attempt_at: datetime | None = None
    last_renew_status: str = ""
    last_renew_error: str = ""
    days_remaining: int | None = None
    last_checked_at: datetime | None = None
    created_at: datetime | None = None

    model_config = {"from_attributes": True}
