import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.config import settings
from app.models.credential import Credential
from app.models.domain import Domain
from app.models.domain_whois import DomainWhois
from app.models.host import Host
from app.models.subscription import SubscriptionAlert, Subscription
from app.models.site_monitor import SiteMonitor
from app.models.vulnerability import VulnerabilityComponent, VulnerabilityFinding
from app.database import china_now

logger = logging.getLogger(__name__)

SEVERITY_DANGER = "danger"
SEVERITY_WARNING = "warning"
SEVERITY_INFO = "info"

SOURCE_CREDENTIAL = "credential"
SOURCE_DOMAIN_CERT = "domain_cert"
SOURCE_DOMAIN_WHOIS = "domain_whois"
SOURCE_SUBSCRIPTION = "subscription"
SOURCE_SITE_MONITOR = "site_monitor"
SOURCE_VULNERABILITY = "vulnerability"
SOURCE_HOST = "host"

SEVERITY_ORDER = {SEVERITY_DANGER: 0, SEVERITY_WARNING: 1, SEVERITY_INFO: 2}


def _collect_expiry_alerts(
    rows: list,
    id_prefix: str,
    source: str,
    expiry_attr: str,
    name_attr: str,
    message_template: callable,
    link: str,
    now,
    alerts: list,
) -> None:
    for row in rows:
        expiry = getattr(row, expiry_attr)
        name = getattr(row, name_attr)
        days_left = (expiry - now).days
        alerts.append({
            "id": f"{id_prefix}-{row.id}",
            "source": source,
            "message": message_template(name, days_left),
            "severity": SEVERITY_DANGER if days_left <= 0 else SEVERITY_WARNING,
            "link": link,
            "days_remaining": days_left,
        })


def _cred_message(name: str, days_left: int) -> str:
    return f"密钥 {name} 将于 {days_left} 天后过期" if days_left > 0 else f"密钥 {name} 已过期 {-days_left} 天"


def _cert_message(name: str, days_left: int) -> str:
    if days_left > 0:
        return f"域名 {name} SSL证书将于 {days_left} 天后过期"
    return f"域名 {name} SSL证书已过期 {max(1, -days_left)} 天"


def _ssl_now() -> datetime:
    """Certificate times are stored as naive UTC."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _china_time_str(value) -> str:
    return (value + timedelta(hours=8)).strftime('%Y-%m-%d %H:%M') if value else "-"


def _domain_cert_issue(domain: Domain, now, threshold) -> dict | None:
    """Return the highest-priority certificate issue for a domain."""
    if not domain.alert_enabled:
        return None
    if domain.ssl_probe_ok is False:
        return {
            "kind": "probe",
            "severity": SEVERITY_DANGER,
            "message": f"域名 {domain.domain} 证书探测失败: {domain.ssl_probe_error or '无法连接或握手失败'}",
            "days_remaining": 0,
        }
    if domain.ssl_expired or (domain.ssl_not_after and domain.ssl_not_after <= now):
        if domain.ssl_not_after:
            days_left = (domain.ssl_not_after - now).days
            return {
                "kind": "expired",
                "severity": SEVERITY_DANGER,
                "message": _cert_message(domain.domain, days_left),
                "days_remaining": days_left,
            }
        return {
            "kind": "expired",
            "severity": SEVERITY_DANGER,
            "message": f"域名 {domain.domain} SSL证书已过期",
            "days_remaining": 0,
        }
    if domain.ssl_chain_valid is False:
        return {
            "kind": "chain",
            "severity": SEVERITY_DANGER,
            "message": f"域名 {domain.domain} 证书链异常: {domain.ssl_chain_error or '证书链校验失败'}",
            "days_remaining": 0,
        }
    if domain.ssl_not_after and domain.ssl_not_after <= threshold:
        days_left = max(1, (domain.ssl_not_after - now).days)
        return {
            "kind": "expiring",
            "severity": SEVERITY_WARNING,
            "message": _cert_message(domain.domain, days_left),
            "days_remaining": days_left,
        }
    return None


def _domain_alert_notification(domain: Domain, issue: dict) -> tuple[str, str]:
    titles = {
        "probe": "域名证书探测失败",
        "expired": "域名证书已过期",
        "chain": "域名证书链异常",
        "expiring": "域名证书即将过期",
    }
    title = titles.get(issue["kind"], "域名证书异常")
    lines = [
        issue["message"],
        "",
        f"域名: {domain.domain}",
        f"端口: {domain.port}",
        f"最近校验: {_china_time_str(domain.last_checked_at)}",
    ]
    if domain.ssl_probe_error:
        lines.append(f"探测错误: {domain.ssl_probe_error}")
    if domain.ssl_chain_error:
        lines.append(f"证书链错误: {domain.ssl_chain_error}")
    if domain.ssl_chain_certs:
        lines.append(f"服务端下发证书数: {domain.ssl_chain_certs}")
    if domain.ssl_not_after:
        lines.append(f"证书到期时间: {_china_time_str(domain.ssl_not_after)} (北京时间)")
        if issue["kind"] != "expired":
            lines.append(f"剩余天数: {max(0, (domain.ssl_not_after - _ssl_now()).days)} 天")
    elif issue["kind"] in ("expired", "expiring"):
        lines.append(f"剩余天数: {issue['days_remaining']} 天")
    return f"[openAssassin] {title}: {domain.domain}", "\n".join(lines)


def _whois_message(name: str, days_left: int) -> str:
    return f"域名 {name} 将于 {days_left} 天后过期" if days_left > 0 else f"域名 {name} 已过期 {-days_left} 天"


def get_all_alerts(db: Session) -> list[dict]:
    now = china_now()
    threshold = now + timedelta(days=settings.alert_before_days)
    ssl_now = _ssl_now()
    ssl_threshold = ssl_now + timedelta(days=settings.alert_before_days)
    alerts: list[dict] = []

    # 1. Credential expiry
    creds = (
        db.query(Credential)
        .filter(
            Credential.expires_at.isnot(None),
            Credential.expires_at <= threshold,
            Credential.alert_enabled.is_(True),
        )
        .all()
    )
    _collect_expiry_alerts(creds, "cred", SOURCE_CREDENTIAL,
                           "expires_at", "name", _cred_message,
                           "/credentials", now, alerts)

    # 2. Domain SSL certificate expiry, chain trust and probe failures
    domains = (
        db.query(Domain)
        .filter(Domain.alert_enabled.is_(True))
        .all()
    )
    for dom in domains:
        issue = _domain_cert_issue(dom, ssl_now, ssl_threshold)
        if issue:
            alerts.append({
                "id": f"cert-{dom.id}",
                "source": SOURCE_DOMAIN_CERT,
                "message": issue["message"],
                "severity": issue["severity"],
                "link": "/monitor/domains",
                "days_remaining": issue["days_remaining"],
            })

    # 3. Domain WHOIS expiry
    whois_entries = (
        db.query(DomainWhois)
        .filter(
            DomainWhois.whois_expiry_date.isnot(None),
            DomainWhois.whois_expiry_date <= threshold,
            DomainWhois.alert_enabled.is_(True),
        )
        .all()
    )
    _collect_expiry_alerts(whois_entries, "whois", SOURCE_DOMAIN_WHOIS,
                           "whois_expiry_date", "domain", _whois_message,
                           "/monitor/domains-whois", now, alerts)

    # 4. Unread subscription alerts — grouped by subscription
    sub_alerts = (
        db.query(SubscriptionAlert, Subscription.name, Subscription.id)
        .join(Subscription, SubscriptionAlert.subscription_id == Subscription.id)
        .filter(SubscriptionAlert.is_read.is_(False))
        .all()
    )
    sub_counts: dict[tuple[int, str], int] = {}
    for _sa, sub_name, sub_id in sub_alerts:
        key = (sub_id, sub_name)
        sub_counts[key] = sub_counts.get(key, 0) + 1

    for (sub_id, sub_name), count in sub_counts.items():
        alerts.append({
            "id": f"sub-{sub_id}",
            "source": SOURCE_SUBSCRIPTION,
            "message": f"{sub_name} 有 {count} 条新动态",
            "severity": SEVERITY_INFO,
            "link": "/subscriptions",
            "days_remaining": 999,
        })

    # 5. Site monitors that are down
    down_monitors = (
        db.query(SiteMonitor)
        .filter(SiteMonitor.is_up.is_(False), SiteMonitor.alert_enabled.is_(True))
        .all()
    )
    for dm in down_monitors:
        alerts.append({
            "id": f"site-{dm.id}",
            "source": SOURCE_SITE_MONITOR,
            "message": f"站点 {dm.name} 不可达: {dm.target}",
            "severity": SEVERITY_DANGER,
            "link": "/monitor/site-monitor",
            "days_remaining": 0,
        })

    # 6. Vulnerability findings — one aggregated alert
    vuln_rows = (
        db.query(VulnerabilityComponent.id, VulnerabilityFinding.severity)
        .join(VulnerabilityFinding, VulnerabilityFinding.component_id == VulnerabilityComponent.id)
        .filter(
            VulnerabilityFinding.status == "open",
            VulnerabilityComponent.alert_enabled.is_(True),
        )
        .all()
    )
    if vuln_rows:
        component_ids = {row[0] for row in vuln_rows}
        has_high = any(row[1] in ("critical", "high") for row in vuln_rows)
        alerts.append({
            "id": "vuln-summary",
            "source": SOURCE_VULNERABILITY,
            "message": f"{len(component_ids)} 个组件存在已知漏洞，需要升级",
            "severity": SEVERITY_DANGER if has_high else SEVERITY_WARNING,
            "link": "/vulnerabilities",
            "days_remaining": 0,
        })

    # 7. Host resource alerts (state is cleared only by a below-threshold report)
    host_rows = (
        db.query(
            Host.id, Host.name, Host.is_online,
            Host.cpu_usage, Host.mem_usage, Host.disk_usage,
        )
        .filter(Host.alert_active.is_(True), Host.alert_enabled.is_(True))
        .all()
    )
    for host_id, host_name, is_online, cpu, mem, disk in host_rows:
        message = (
            f"主机 {host_name} 资源使用率持续超阈值"
            f"（CPU {int(cpu or 0)}% / 内存 {int(mem or 0)}% / 磁盘 {int(disk or 0)}%）"
        )
        if not is_online:
            message += "（离线，最后上报状态）"
        alerts.append({
            "id": f"host-{host_id}",
            "source": SOURCE_HOST,
            "message": message,
            "severity": SEVERITY_DANGER,
            "link": f"/hosts/{host_id}",
            "days_remaining": 0,
        })

    # Sort: danger first, then warning by days_remaining ASC, then info
    def _sort_key(a: dict) -> tuple[int, int]:
        return (SEVERITY_ORDER[a["severity"]], a["days_remaining"])

    alerts.sort(key=_sort_key)
    return alerts


def check_and_alert(db: Session) -> int:
    """Check expiring credentials and domain certificate issues; send notifications."""
    from app.services.notification_service import send_group_notification

    now = china_now()
    threshold = now + timedelta(days=settings.alert_before_days)
    ssl_now = _ssl_now()
    ssl_threshold = ssl_now + timedelta(days=settings.alert_before_days)
    expiring = (
        db.query(Credential)
        .filter(
            Credential.expires_at.isnot(None),
            Credential.expires_at <= threshold,
            Credential.alert_enabled.is_(True),
        )
        .all()
    )

    sent = 0
    for cred in expiring:
        if cred.last_alerted_at and cred.last_alerted_at > now - timedelta(days=1):
            continue  # already alerted within 24h
        try:
            days_left = (cred.expires_at - now).days
            subject = f"[openAssassin] 密钥即将过期: {cred.name}"
            body = f"""密钥 "{cred.name}" 即将过期。

密钥类型: {cred.type}
环境变量: {cred.key}
剩余天数: {days_left} 天
过期时间: {cred.expires_at.strftime('%Y-%m-%d %H:%M')} (北京时间)

请及时更新密钥，以免影响服务运行。
"""
            result = send_group_notification(
                db, getattr(cred, 'notification_group_id', None),
                settings.alert_email, subject, body,
            )
            if result.delivered:
                cred.last_alerted_at = now
                db.commit()
                sent += 1
            else:
                logger.warning(
                    "Credential alert for %s was not delivered: %s",
                    cred.name,
                    "; ".join(result.errors),
                )
        except Exception as exc:
            logger.warning("Credential alert for %s failed: %s", cred.name, type(exc).__name__)

    domains = (
        db.query(Domain)
        .filter(Domain.alert_enabled.is_(True))
        .all()
    )
    for dom in domains:
        issue = _domain_cert_issue(dom, ssl_now, ssl_threshold)
        if not issue:
            continue
        if (
            dom.last_alerted_at
            and dom.last_alerted_at > now - timedelta(days=1)
            and (dom.last_alerted_kind or "") == issue["kind"]
        ):
            continue
        try:
            subject, body = _domain_alert_notification(dom, issue)
            result = send_group_notification(
                db, dom.notification_group_id,
                settings.alert_email, subject, body,
            )
            if result.delivered:
                dom.last_alerted_at = now
                dom.last_alerted_kind = issue["kind"]
                db.commit()
                sent += 1
            else:
                logger.warning(
                    "Domain cert alert for %s was not delivered: %s",
                    dom.domain,
                    "; ".join(result.errors),
                )
        except Exception as exc:
            logger.warning("Domain cert alert for %s failed: %s", dom.domain, type(exc).__name__)
    return sent
