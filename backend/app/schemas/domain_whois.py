from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.schemas.validators import clean_domain


class DomainWhoisCreate(BaseModel):
    domain: str

    @field_validator("domain")
    @classmethod
    def _domain(cls, value: str) -> str:
        return clean_domain(value, label="域名", max_length=256)


class DomainWhoisBatchImport(BaseModel):
    domains: list[str] = Field(min_length=1, max_length=500)


class DomainWhoisResponse(BaseModel):
    id: int
    domain: str
    whois_expiry_date: datetime | None = None
    whois_creation_date: datetime | None = None
    whois_registrar: str | None = None
    whois_statuses: str | None = None
    whois_nameservers: str | None = None
    alert_enabled: bool = True
    days_remaining: int | None = None
    last_checked_at: datetime | None = None
    created_at: datetime | None = None

    model_config = {"from_attributes": True}
