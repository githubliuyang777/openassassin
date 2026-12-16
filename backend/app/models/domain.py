from sqlalchemy import JSON, Column, Integer, String, Boolean, DateTime, ForeignKey, Text
from app.database import Base, china_now


class Domain(Base):
    __tablename__ = "domains"

    id = Column(Integer, primary_key=True, index=True)
    domain = Column(String(256), unique=True, nullable=False)
    port = Column(Integer, default=443)
    ssl_subject = Column(String(512), nullable=True)
    ssl_issuer = Column(String(512), nullable=True)
    ssl_not_before = Column(DateTime, nullable=True)
    ssl_not_after = Column(DateTime, nullable=True)
    ssl_expired = Column(Boolean, default=False)
    ssl_probe_ok = Column(Boolean, default=True)
    ssl_probe_error = Column(String(512), default="")
    ssl_chain_valid = Column(Boolean, nullable=True, default=None)
    ssl_chain_error = Column(String(512), default="")
    ssl_chain_certs = Column(Integer, default=0)
    ssl_chain_info = Column(Text, default="[]")
    last_alerted_at = Column(DateTime, nullable=True, default=None)
    last_alerted_kind = Column(String(16), default="")
    alert_enabled = Column(Boolean, default=True)
    notification_group_id = Column(Integer, ForeignKey("notification_groups.id"), nullable=True)
    last_checked_at = Column(DateTime, nullable=True)
    cert_provider = Column(String(32), default="none")
    cert_provider_config = Column(JSON, default=dict)
    cert_auto_renew = Column(Boolean, default=False)
    last_renew_attempt_at = Column(DateTime, nullable=True)
    last_renew_status = Column(String(32), default="")
    last_renew_error = Column(String(512), default="")
    created_at = Column(DateTime, default=china_now)
