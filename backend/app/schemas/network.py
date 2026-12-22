from pydantic import BaseModel, Field, field_validator

from app.schemas.validators import clean_host


class NetworkTestRequest(BaseModel):
    host: str
    port: int = Field(default=80, ge=1, le=65535)
    timeout: float = Field(default=5.0, ge=0.5, le=30.0)

    @field_validator("host")
    @classmethod
    def _host(cls, value: str) -> str:
        return clean_host(value, label="主机地址")


class NetworkTestResponse(BaseModel):
    success: bool
    host: str
    port: int
    latency_ms: float | None = None
    error: str | None = None
