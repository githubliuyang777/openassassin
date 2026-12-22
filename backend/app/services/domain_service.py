from __future__ import annotations

import json
import ssl
import socket
from datetime import datetime, timezone

from cryptography import x509
from cryptography.hazmat.backends import default_backend
from sqlalchemy.orm import Session

from app.models.domain import Domain
from app.services import batch_service, cert_provider_service

from app.schemas.validators import clean_domain


def _parse_domain_entry(entry: str) -> tuple[str, int] | None:
    """Parse a domain entry like 'example.com' or 'example.com:8443'."""
    if not isinstance(entry, str):
        return None
    entry = entry.strip()
    if not entry:
        return None
    port = 443
    if ":" in entry:
        parts = entry.rsplit(":", 1)
        domain = parts[0].strip()
        port_part = parts[1].strip()
        if not port_part.isdigit():
            return None
        port = int(port_part)
        if not 1 <= port <= 65535:
            return None
    else:
        domain = entry
    try:
        return clean_domain(domain, label="域名", max_length=256), port
    except ValueError:
        return None


_TLS_TIMEOUT = 10
_MAX_CHAIN_CERTS = 10
# Python 3.13+ exposes the raw server-sent chain; older versions only give the leaf
_HAS_CHAIN_API = hasattr(ssl.SSLSocket, "get_unverified_chain")

# OpenSSL X509_V_ERR codes (not exposed as constants in Python's ssl module)
_VERIFY_CERT_NOT_YET_VALID = 9
_VERIFY_CERT_EXPIRED = 10
_VERIFY_SELF_SIGNED = {18, 19}
_VERIFY_ISSUER = {2, 20, 21}
_VERIFY_UNTRUSTED = {27, 28}
_VERIFY_HOSTNAME = {62, 64}


def _short(value, limit: int = 512) -> str:
    return str(value or "").strip()[:limit]


def _tls_context(strict: bool) -> ssl.SSLContext:
    if strict:
        ctx = ssl.create_default_context()
        # 保持系统 CA 信任链 + 主机名校验，关闭 Python 3.13 默认的 RFC5280 额外严格扩展检查，避免旧证书误报
        strict_flag = getattr(ssl, "VERIFY_X509_STRICT", 0)
        if strict_flag:
            ctx.verify_flags &= ~strict_flag
        return ctx
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


def _fetch_chain(domain: str, port: int, strict: bool) -> tuple[list[bytes], bytes]:
    ctx = _tls_context(strict)
    with socket.create_connection((domain, port), timeout=_TLS_TIMEOUT) as sock:
        sock.settimeout(_TLS_TIMEOUT)
        with ctx.wrap_socket(sock, server_hostname=domain) as ssock:
            leaf = ssock.getpeercert(binary_form=True) or b""
            get_chain = getattr(ssock, "get_unverified_chain", None)
            chain = [bytes(cert) for cert in (get_chain() or [])] if get_chain else []
            if not chain and leaf:
                chain = [leaf]
            return chain, leaf


def _cert_summary(der: bytes) -> dict | None:
    try:
        cert = x509.load_der_x509_certificate(der, default_backend())
        return {
            "subject": cert.subject.rfc4514_string()[:256],
            "issuer": cert.issuer.rfc4514_string()[:256],
        }
    except Exception:
        return None


def _chain_info(chain: list[bytes]) -> list[dict]:
    return [info for der in chain[:_MAX_CHAIN_CERTS] if (info := _cert_summary(der))]


def _parse_leaf(leaf_der: bytes):
    if not leaf_der:
        return None
    try:
        cert = x509.load_der_x509_certificate(leaf_der, default_backend())
    except Exception:
        return None
    try:
        not_before = cert.not_valid_before_utc
    except AttributeError:
        not_before = cert.not_valid_before.replace(tzinfo=timezone.utc)
    try:
        not_after = cert.not_valid_after_utc
    except AttributeError:
        not_after = cert.not_valid_after.replace(tzinfo=timezone.utc)
    return cert, not_before, not_after


def _verify_error_message(
    leaf_der: bytes,
    leaf_cert,
    chain: list[bytes],
    verify_code: int | None,
    verify_message: str,
    duplicate: bool,
    chain_known: bool = True,
) -> str:
    leaf_subject = leaf_cert.subject.rfc4514_string()
    leaf_issuer = leaf_cert.issuer.rfc4514_string()
    raw = _short(verify_message or "unknown error", 256)

    if leaf_subject == leaf_issuer or verify_code in _VERIFY_SELF_SIGNED:
        message = "证书链不可信：自签名证书"
    elif verify_code in _VERIFY_HOSTNAME:
        message = "证书域名不匹配"
    elif verify_code == _VERIFY_CERT_EXPIRED:
        message = "证书已过期"
    elif verify_code == _VERIFY_CERT_NOT_YET_VALID:
        message = "证书尚未生效"
    elif verify_code in _VERIFY_ISSUER or verify_code in _VERIFY_UNTRUSTED:
        intermediate_subjects = {
            info["subject"]
            for der in chain
            if der != leaf_der and (info := _cert_summary(der))
        }
        if verify_code in _VERIFY_ISSUER and leaf_issuer not in intermediate_subjects:
            if chain_known:
                message = f"证书链不完整：缺少中间证书或根证书不受信任（服务端下发 {len(chain)} 张证书）"
            else:
                message = "证书链不完整：缺少中间证书或根证书不受信任"
        else:
            message = "证书链不可信：根证书或中间证书不受系统信任"
    else:
        message = f"证书链校验失败：{raw}"

    if duplicate and chain_known:
        message = f"服务端重复下发叶子证书（共 {len(chain)} 张证书）；{message}"
    return _short(message, 512)


def _classify_verify_only(verify_code: int | None, verify_message: str) -> str:
    raw = _short(verify_message or "unknown error", 256)
    if verify_code in _VERIFY_SELF_SIGNED:
        return "证书链不可信：自签名证书"
    if verify_code in _VERIFY_HOSTNAME:
        return "证书域名不匹配"
    if verify_code == _VERIFY_CERT_EXPIRED:
        return "证书已过期"
    if verify_code == _VERIFY_CERT_NOT_YET_VALID:
        return "证书尚未生效"
    if verify_code in _VERIFY_ISSUER:
        return "证书链不完整或证书链不可信"
    if verify_code in _VERIFY_UNTRUSTED:
        return "证书链不可信：根证书或中间证书不受系统信任"
    return _short(f"证书链校验失败：{raw}", 512)


def _probe_error(exc: Exception) -> str:
    if isinstance(exc, socket.gaierror):
        return "域名解析失败"
    if isinstance(exc, (socket.timeout, TimeoutError)):
        return "连接超时"
    if isinstance(exc, ConnectionRefusedError):
        return "连接被拒绝"
    if isinstance(exc, ssl.SSLError):
        reason = getattr(exc, "reason", None) or str(exc)
        return _short(f"TLS 握手失败: {reason}", 512)
    if isinstance(exc, OSError):
        return _short(f"连接失败: {exc}", 512)
    return _short(f"探测失败: {type(exc).__name__}", 512)


def _probe_failed(checked_at: datetime, error: str) -> dict:
    return {
        "ok": False,
        "ssl_probe_ok": False,
        "ssl_probe_error": _short(error, 512),
        "ssl_subject": None,
        "ssl_issuer": None,
        "ssl_not_before": None,
        "ssl_not_after": None,
        "ssl_expired": False,
        "ssl_chain_valid": None,
        "ssl_chain_error": "",
        "ssl_chain_certs": 0,
        "ssl_chain_info": [],
        "last_checked_at": checked_at,
    }


def probe_domain_cert(domain: str, port: int = 443) -> dict:
    """Perform a strict TLS probe and inspect the server-sent certificate chain."""
    checked_at = datetime.now(timezone.utc).replace(tzinfo=None)
    verify_exc: ssl.SSLCertVerificationError | None = None
    try:
        chain, leaf_der = _fetch_chain(domain, port, strict=True)
    except ssl.SSLCertVerificationError as exc:
        verify_exc = exc
        chain, leaf_der = [], b""
    except Exception as exc:
        return _probe_failed(checked_at, _probe_error(exc))

    if verify_exc is not None:
        try:
            chain, leaf_der = _fetch_chain(domain, port, strict=False)
        except Exception as exc:
            code = getattr(verify_exc, "verify_code", None)
            raw = getattr(verify_exc, "verify_message", "") or str(verify_exc)
            message = _short(
                f"{_classify_verify_only(code, raw)}；{_probe_error(exc)}",
                512,
            )
            return _probe_failed(checked_at, message)

    parsed = _parse_leaf(leaf_der)
    if parsed is None:
        return _probe_failed(checked_at, "证书解析失败")
    leaf_cert, not_before, not_after = parsed
    now = datetime.now(timezone.utc)
    expired = now > not_after
    duplicate = sum(1 for der in chain if der == leaf_der) > 1

    chain_valid = True
    chain_error = ""
    if verify_exc is not None:
        chain_valid = False
        code = getattr(verify_exc, "verify_code", None)
        raw = getattr(verify_exc, "verify_message", "") or str(verify_exc)
        chain_error = _verify_error_message(
            leaf_der, leaf_cert, chain, code, raw, duplicate, chain_known=_HAS_CHAIN_API,
        )
    elif duplicate:
        chain_valid = False
        chain_error = _short(f"服务端重复下发叶子证书（共 {len(chain)} 张证书）", 512)

    return {
        "ok": True,
        "ssl_probe_ok": True,
        "ssl_probe_error": "",
        "ssl_subject": _short(leaf_cert.subject.rfc4514_string(), 512),
        "ssl_issuer": _short(leaf_cert.issuer.rfc4514_string(), 512),
        "ssl_not_before": not_before.replace(tzinfo=None),
        "ssl_not_after": not_after.replace(tzinfo=None),
        "ssl_expired": expired,
        "ssl_chain_valid": chain_valid,
        "ssl_chain_error": chain_error,
        "ssl_chain_certs": len(chain),
        "ssl_chain_info": _chain_info(chain),
        "last_checked_at": checked_at,
    }


def check_domain_cert(domain: str, port: int = 443) -> dict | None:
    """Strict probe compatible with old callers: None only on probe failure."""
    result = probe_domain_cert(domain, port)
    return result if result["ssl_probe_ok"] else None


def apply_cert_probe(dom: Domain, info: dict) -> None:
    """Write probe result (or legacy cert info) to a Domain model."""
    probe_ok = info.get("ssl_probe_ok")
    if probe_ok is None:
        probe_ok = True
    dom.ssl_probe_ok = bool(probe_ok)
    dom.ssl_probe_error = _short(info.get("ssl_probe_error"), 512)
    dom.ssl_subject = info.get("ssl_subject")
    dom.ssl_issuer = info.get("ssl_issuer")
    dom.ssl_not_before = info.get("ssl_not_before")
    dom.ssl_not_after = info.get("ssl_not_after")
    dom.ssl_expired = bool(info.get("ssl_expired"))
    dom.ssl_chain_valid = info.get("ssl_chain_valid")
    dom.ssl_chain_error = _short(info.get("ssl_chain_error"), 512)
    dom.ssl_chain_certs = int(info.get("ssl_chain_certs") or 0)
    chain_info = info.get("ssl_chain_info") or []
    if isinstance(chain_info, str):
        dom.ssl_chain_info = chain_info
    else:
        dom.ssl_chain_info = json.dumps(chain_info, ensure_ascii=False)
    dom.last_checked_at = info.get("last_checked_at")


def add_domain(db: Session, domain: str, port: int = 443) -> Domain:
    """Add a single domain and immediately check its certificate."""
    dom = Domain(domain=domain.strip().lower(), port=port)
    db.add(dom)
    db.flush()
    _update_cert(db, dom)
    db.commit()
    db.refresh(dom)
    return dom


def batch_import(db: Session, entries: list[str]) -> dict:
    """Batch import domains. Returns {added, skipped, invalid} counts."""
    result = {"added": 0, "skipped": 0, "invalid": 0}
    for entry in entries:
        parsed = _parse_domain_entry(entry)
        if not parsed:
            result["invalid"] += 1
            continue
        domain, port = parsed
        domain_lower = domain.lower()
        existing = db.query(Domain).filter(Domain.domain == domain_lower).first()
        if existing:
            result["skipped"] += 1
            continue
        dom = Domain(domain=domain_lower, port=port)
        db.add(dom)
        db.flush()
        _update_cert(db, dom)
        result["added"] += 1
    db.commit()
    return result


def domain_dict(d: Domain) -> dict:
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    chain_info = []
    if d.ssl_chain_info:
        try:
            parsed = json.loads(d.ssl_chain_info)
            if isinstance(parsed, list):
                chain_info = parsed
        except (TypeError, ValueError):
            chain_info = []
    data = {
        "id": d.id,
        "domain": d.domain,
        "port": d.port,
        "ssl_subject": d.ssl_subject,
        "ssl_issuer": d.ssl_issuer,
        "ssl_not_before": d.ssl_not_before,
        "ssl_not_after": d.ssl_not_after,
        "ssl_expired": d.ssl_expired,
        "ssl_probe_ok": True if d.ssl_probe_ok is None else bool(d.ssl_probe_ok),
        "ssl_probe_error": d.ssl_probe_error or "",
        "ssl_chain_valid": d.ssl_chain_valid,
        "ssl_chain_error": d.ssl_chain_error or "",
        "ssl_chain_certs": d.ssl_chain_certs or 0,
        "ssl_chain_info": chain_info,
        "alert_enabled": d.alert_enabled,
        "notification_group_id": d.notification_group_id,
        "cert_provider": d.cert_provider or "none",
        "cert_provider_config": d.cert_provider_config or {},
        "cert_auto_renew": bool(d.cert_auto_renew),
        "last_renew_attempt_at": d.last_renew_attempt_at,
        "last_renew_status": d.last_renew_status or "",
        "last_renew_error": d.last_renew_error or "",
        "days_remaining": None,
        "last_checked_at": d.last_checked_at,
        "created_at": d.created_at,
    }
    if d.ssl_not_after:
        data["days_remaining"] = (d.ssl_not_after - now).days
    return data


def list_domains(db: Session) -> list[dict]:
    """List all domains with computed days_remaining, sorted by expiry ASC (NULLs last)."""
    domains = db.query(Domain).order_by(
        Domain.ssl_not_after.is_(None),
        Domain.ssl_not_after.asc()
    ).all()
    return [domain_dict(d) for d in domains]


def update_domain(db: Session, dom: Domain, data) -> Domain:
    fields = data.model_fields_set
    if "port" in fields and data.port is not None:
        dom.port = data.port
    if "alert_enabled" in fields and data.alert_enabled is not None:
        dom.alert_enabled = data.alert_enabled
    if "notification_group_id" in fields:
        dom.notification_group_id = data.notification_group_id

    old_provider = dom.cert_provider or "none"
    provider = (
        data.cert_provider
        if "cert_provider" in fields and data.cert_provider is not None
        else old_provider
    )
    if provider in ("", None):
        provider = "none"
    config = (
        data.cert_provider_config
        if "cert_provider_config" in fields and data.cert_provider_config is not None
        else (dom.cert_provider_config or {})
    )
    if provider == "none":
        if data.cert_auto_renew is True:
            raise ValueError("未接入证书维护平台时不能开启自动续签")
        config = {}
    else:
        config = cert_provider_service.validate_domain_config(db, provider, config)

    if provider != old_provider:
        dom.last_renew_attempt_at = None
        dom.last_renew_status = ""
        dom.last_renew_error = ""

    dom.cert_provider = provider
    dom.cert_provider_config = config
    if "cert_auto_renew" in fields and data.cert_auto_renew is not None:
        dom.cert_auto_renew = data.cert_auto_renew
    if provider == "none":
        dom.cert_auto_renew = False

    db.commit()
    db.refresh(dom)
    return dom


def refresh_domain(db: Session, domain_id: int) -> Domain | None:
    """Refresh certificate info for a single domain."""
    dom = db.query(Domain).filter(Domain.id == domain_id).first()
    if not dom:
        return None
    _update_cert(db, dom)
    db.commit()
    db.refresh(dom)
    return dom


def refresh_all_domains(db: Session) -> int:
    """Refresh certificate info for all domains. Returns count of refreshed domains."""
    domains = db.query(Domain).all()
    for dom in domains:
        _update_cert(db, dom)
    db.commit()
    return len(domains)


def toggle_alert(db: Session, domain_id: int) -> Domain | None:
    dom = db.query(Domain).filter(Domain.id == domain_id).first()
    if not dom:
        return None
    dom.alert_enabled = not dom.alert_enabled
    db.commit()
    db.refresh(dom)
    return dom


def batch_toggle_alert(db: Session, ids: list[int], enabled: bool) -> int:
    count = (
        db.query(Domain)
        .filter(Domain.id.in_(ids))
        .update({Domain.alert_enabled: enabled}, synchronize_session=False)
    )
    db.commit()
    return count


def batch_set_notification_group(db: Session, ids, group_id):
    count = (
        db.query(Domain)
        .filter(Domain.id.in_(ids))
        .update({Domain.notification_group_id: group_id}, synchronize_session=False)
    )
    db.commit()
    return count


def delete_domains(db: Session, ids: list[int]) -> tuple[int, list[int]]:
    deleted, missing = batch_service.delete_rows(db, Domain, ids)
    db.commit()
    return deleted, missing


def delete_domain(db: Session, domain_id: int) -> bool:
    """Delete a domain. Returns True if deleted, False if not found."""
    dom = db.query(Domain).filter(Domain.id == domain_id).first()
    if not dom:
        return False
    db.delete(dom)
    db.commit()
    return True


def _update_cert(db: Session, dom: Domain) -> None:
    """Update cert info on a domain object (does not commit)."""
    apply_cert_probe(dom, probe_domain_cert(dom.domain, dom.port))
