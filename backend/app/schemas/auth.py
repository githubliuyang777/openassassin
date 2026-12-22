from pydantic import BaseModel, Field, field_validator

from app.schemas.validators import (
    clean_digits6,
    clean_email,
    clean_password,
    clean_recovery_code,
    clean_text,
)


def _clean_raw_password(value: str, label: str = "密码") -> str:
    if len(value) > 128:
        raise ValueError(f"{label}长度不能超过128个字符")
    return value


class LoginRequest(BaseModel):
    username: str
    password: str

    @field_validator("username")
    @classmethod
    def _username(cls, value: str) -> str:
        return clean_text(value, label="用户名", max_length=64, required=True)

    @field_validator("password")
    @classmethod
    def _password(cls, value: str) -> str:
        return _clean_raw_password(value, "密码")


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserInfo(BaseModel):
    id: int
    username: str
    role: str
    email: str = ""

    model_config = {"from_attributes": True}


class ChangePasswordRequest(BaseModel):
    old_password: str
    new_password: str

    @field_validator("old_password")
    @classmethod
    def _old_password(cls, value: str) -> str:
        return _clean_raw_password(value, "旧密码")

    @field_validator("new_password")
    @classmethod
    def _new_password(cls, value: str) -> str:
        return clean_password(value, label="新密码", min_length=6, max_bytes=72)


class ForgotPasswordRequest(BaseModel):
    email: str
    verification_token: str

    @field_validator("email")
    @classmethod
    def _email(cls, value: str) -> str:
        return clean_email(value, label="邮箱地址", max_length=128)


class CaptchaGenerateResponse(BaseModel):
    captcha_token: str


class CaptchaVerifyRequest(BaseModel):
    captcha_token: str
    user_x: int = Field(ge=0, le=300)


class CaptchaVerifyResponse(BaseModel):
    success: bool
    verification_token: str | None = None
    message: str = ""


class ResetPasswordRequest(BaseModel):
    email: str
    code: str
    new_password: str

    @field_validator("email")
    @classmethod
    def _email(cls, value: str) -> str:
        return clean_email(value, label="邮箱地址", max_length=128)

    @field_validator("code")
    @classmethod
    def _code(cls, value: str) -> str:
        return clean_digits6(value, label="验证码")

    @field_validator("new_password")
    @classmethod
    def _new_password(cls, value: str) -> str:
        return clean_password(value, label="新密码", min_length=6, max_bytes=72)


class UpdateEmailRequest(BaseModel):
    email: str

    @field_validator("email")
    @classmethod
    def _email(cls, value: str) -> str:
        return clean_email(value, label="邮箱地址", max_length=128)


# ── MFA / TOTP ──

class MfaRequiredResponse(BaseModel):
    mfa_required: bool = True
    mfa_token: str


class MfaVerifyRequest(BaseModel):
    totp_code: str

    @field_validator("totp_code")
    @classmethod
    def _totp_code(cls, value: str) -> str:
        return clean_digits6(value, label="动态验证码")


class MfaRecoveryRequest(BaseModel):
    recovery_code: str

    @field_validator("recovery_code")
    @classmethod
    def _recovery_code(cls, value: str) -> str:
        return clean_recovery_code(value)


class MfaStatusResponse(BaseModel):
    totp_enabled: bool
    backup_codes_remaining: int


class MfaSetupVerifyEmailRequest(BaseModel):
    email_code: str

    @field_validator("email_code")
    @classmethod
    def _email_code(cls, value: str) -> str:
        return clean_digits6(value, label="邮箱验证码")


class MfaSetupVerifyEmailResponse(BaseModel):
    provisioning_uri: str
    setup_token: str


class MfaSetupConfirmRequest(BaseModel):
    totp_code: str

    @field_validator("totp_code")
    @classmethod
    def _totp_code(cls, value: str) -> str:
        return clean_digits6(value, label="动态验证码")


class MfaSetupConfirmResponse(BaseModel):
    backup_codes: list[str]
    message: str = "TOTP已启用"


class MfaDisableRequest(BaseModel):
    password: str

    @field_validator("password")
    @classmethod
    def _password(cls, value: str) -> str:
        return _clean_raw_password(value, "密码")
