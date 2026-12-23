from sqlalchemy import Column, DateTime, ForeignKey, Integer, String

from app.database import Base, china_now


class AlbLogSource(Base):
    __tablename__ = "alb_log_sources"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(128), nullable=False)
    credential_id = Column(Integer, ForeignKey("credentials.id"), nullable=False, index=True)
    region = Column(String(32), nullable=False)
    bucket = Column(String(63), nullable=False)
    prefix = Column(String(256), default="")
    created_at = Column(DateTime, default=china_now)
    updated_at = Column(DateTime, default=china_now, onupdate=china_now)
