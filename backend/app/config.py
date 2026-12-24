from pydantic import Field, field_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    app_version: str = Field(
        default="dev",
        min_length=1,
        max_length=64,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._+-]*$",
    )
    enable_api_docs: bool = False
    database_url: str = "sqlite:///./data/ops.db"
    jwt_secret: str = "change-me-in-production"
    jwt_algorithm: str = "HS256"
    jwt_expire_hours: int = 24
    master_key: str = "change-me-master-key-32-bytes!!"
    admin_default_password: str = "admin"
    cors_origins: str = "http://localhost:5173,http://localhost:8080"
    admin_email: str = ""
    sandbox_enabled: bool = True
    sandbox_image_shell: str = "alpine:3.20"
    sandbox_image_python: str = "python:3.12-alpine"
    sandbox_memory_limit: str = "256m"
    sandbox_cpu_limit: float = 0.5
    sandbox_default_timeout: int = 300
    sandbox_max_timeout: int = 3600
    sandbox_tmp_dir: str = "/tmp/openassassin-sandbox"
    sandbox_image_awscli: str = "amazon/aws-cli:2.x"
    aws_default_region: str = "ap-southeast-1"
    aws_regions: str = "ap-southeast-1,us-east-1,eu-west-1"
    log_dir: str = "./data/logs"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_use_tls: bool = True
    smtp_timeout_seconds: int = 15
    smtp_fallback_host: str = ""
    smtp_fallback_port: int = 587
    smtp_fallback_username: str = ""
    smtp_fallback_password: str = ""
    smtp_fallback_from: str = ""
    smtp_fallback_use_tls: bool = True
    smtp_alert_timeout_seconds: int = 10
    smtp_alert_total_budget_seconds: int = 25
    smtp_alert_circuit_failures: int = 3
    smtp_alert_circuit_open_seconds: int = 300
    alert_email: str = ""
    alert_before_days: int = 7
    alert_check_interval_minutes: int = 60
    ssh_connect_timeout: int = 10
    ssh_terminal_idle_timeout: int = 3600
    audit_enabled: bool = True
    audit_ip_source: str = "forwarded"
    audit_log_retention_days: int = 180
    audit_ip_geolocation: bool = False
    ip_geolocation_enabled: bool = True
    ip_geolocation_api_url: str = "http://ip-api.com/batch?lang=zh-CN&fields=status,message,country,regionName,city,query"
    ip_geolocation_timeout_seconds: float = 3.0
    tracing_enabled: bool = False
    tracing_ui_url: str = ""
    login_failed_limit: int = 5
    login_ip_limit: int = 30
    login_window_seconds: int = 300
    reset_code_limit: int = 5
    reset_code_window_seconds: int = 900
    mfa_recovery_limit: int = 5
    mfa_recovery_window_seconds: int = 600
    totp_issuer: str = "openAssassin"
    totp_mfa_token_minutes: int = 2
    totp_setup_token_minutes: int = 5
    host_agent_offline_minutes: int = 5
    host_agent_metrics_retention_days: int = 7
    host_agent_alert_cpu_percent: float = 90.0
    host_agent_alert_mem_percent: float = 90.0
    host_agent_alert_disk_percent: float = 85.0
    host_agent_alert_consecutive: int = 3
    osv_api_base: str = "https://api.osv.dev"
    nvd_api_base: str = "https://services.nvd.nist.gov"
    nvd_api_key: str = ""

    @field_validator("app_version", mode="before")
    @classmethod
    def _strip_app_version(cls, value):
        return value.strip() if isinstance(value, str) else value

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    model_config = {"env_file": ".env", "extra": "ignore"}


settings = Settings()
