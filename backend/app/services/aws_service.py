"""Shared AWS credential/session helpers.

AWS credentials are stored as AES-256-GCM encrypted JSON in the credentials
table (type="aws"): access_key_id, secret_access_key, optional session_token
and region. This module decrypts them and builds boto3 clients without ever
returning or logging the secret values.
"""
import json

import boto3
from botocore.config import Config
from botocore.exceptions import (
    BotoCoreError,
    ClientError,
    ConnectTimeoutError,
    EndpointConnectionError,
    NoCredentialsError,
    ReadTimeoutError,
)
from sqlalchemy.orm import Session

from app.config import settings
from app.models.credential import Credential
from app.services import credential_service


class AwsError(Exception):
    """Raised when an AWS operation cannot proceed."""


def _decrypt_aws_data(db: Session, credential_id: int) -> dict:
    cred = db.query(Credential).filter(Credential.id == credential_id).first()
    if not cred:
        raise AwsError("AWS 凭证不存在")
    if cred.type != "aws":
        raise AwsError("所选凭证不是 AWS 类型")
    try:
        data = json.loads(credential_service.decrypt(cred.encrypted_value))
    except (json.JSONDecodeError, ValueError, TypeError) as exc:
        raise AwsError("AWS 凭证格式不正确或无法解密") from exc
    if not isinstance(data, dict):
        raise AwsError("AWS 凭证格式不正确")
    for key in ("access_key_id", "secret_access_key"):
        value = data.get(key)
        if not isinstance(value, str) or not value.strip():
            raise AwsError(f"AWS 凭证缺少 {key}")
    return data


def get_boto3_session(db: Session, credential_id: int) -> boto3.Session:
    data = _decrypt_aws_data(db, credential_id)
    region = data.get("region") or settings.aws_default_region
    token = data.get("session_token")
    try:
        return boto3.Session(
            aws_access_key_id=data["access_key_id"].strip(),
            aws_secret_access_key=data["secret_access_key"].strip(),
            aws_session_token=token.strip() if isinstance(token, str) and token.strip() else None,
            region_name=region,
        )
    except Exception as exc:
        raise AwsError("创建 AWS 会话失败，请检查凭证和区域配置") from exc


def list_aws_regions() -> list[str]:
    regions: list[str] = []
    for item in settings.aws_regions.split(","):
        region = item.strip()
        if region and region not in regions:
            regions.append(region)
    if not regions and settings.aws_default_region:
        regions.append(settings.aws_default_region.strip())
    return regions


def get_s3_client(session: boto3.Session, region: str):
    try:
        return session.client(
            "s3",
            region_name=region,
            config=Config(
                connect_timeout=5,
                read_timeout=30,
                retries={"max_attempts": 2},
            ),
        )
    except Exception as exc:
        raise AwsError("初始化 S3 客户端失败，请检查区域配置") from exc


def to_aws_error(exc: Exception) -> AwsError:
    """Map botocore errors to user-facing Chinese errors without secret details."""
    if isinstance(exc, AwsError):
        return exc
    if isinstance(exc, ClientError):
        error = exc.response.get("Error", {}) or {}
        code = str(error.get("Code", ""))
        status = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
        if code == "NoSuchBucket" or (status == 404 and code not in ("NoSuchKey",)):
            return AwsError("S3 桶不存在，请检查桶名和区域配置")
        if code == "NoSuchKey":
            return AwsError("S3 日志对象不存在")
        if code in ("InvalidAccessKeyId", "SignatureDoesNotMatch"):
            return AwsError("AWS 凭证无效或签名校验失败")
        if code in ("AccessDenied", "AllAccessDisabled") or status == 403:
            return AwsError("无权访问该 S3 桶（需要 s3:ListBucket 和 s3:GetObject 权限）")
        if code in ("PermanentRedirect", "AuthorizationHeaderMalformed"):
            return AwsError("S3 桶区域与配置不一致，请检查区域")
        if code in ("SlowDown", "Throttling"):
            return AwsError("AWS S3 请求过于频繁，请稍后重试")
        return AwsError(f"S3 请求失败（{code or status or '未知错误'}）")
    if isinstance(exc, NoCredentialsError):
        return AwsError("AWS 凭证缺失或无效")
    if isinstance(exc, (EndpointConnectionError, ConnectTimeoutError, ReadTimeoutError)):
        return AwsError("无法连接 AWS S3，请检查网络或区域配置")
    if isinstance(exc, BotoCoreError):
        return AwsError("AWS 请求失败，请检查凭证和区域配置")
    return AwsError("AWS S3 操作失败")
