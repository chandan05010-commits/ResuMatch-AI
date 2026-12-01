from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import field_validator
from pydantic_settings import BaseSettings
from typing import List, Optional


class Settings(BaseSettings):
    # Database
    database_url: str = "sqlite+aiosqlite:///./resumatch.db"

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_database_url(cls, value):
        """Force PostgreSQL URLs onto the asyncpg driver.

        Render (and most managed PostgreSQL providers) expose the connection
        string as ``postgres://`` or ``postgresql://``.  SQLAlchemy interprets
        those schemes as the synchronous psycopg2 dialect, which is not
        installed.  Rewriting the scheme to ``postgresql+asyncpg://`` keeps the
        whole application on the async driver used by ``create_async_engine``.
        """
        if not isinstance(value, str):
            return value

        url = value.strip()

        if url.startswith("postgres://"):
            url = "postgresql+asyncpg://" + url[len("postgres://") :]
        elif url.startswith("postgresql://"):
            url = "postgresql+asyncpg://" + url[len("postgresql://") :]

        # asyncpg does not accept a ``sslmode`` keyword argument, but it does
        # accept ``ssl`` (e.g. ``ssl=require``).  Providers sometimes append
        # ``?sslmode=require`` to external connection strings.
        if url.startswith("postgresql+asyncpg://") and "sslmode=" in url:
            parts = urlsplit(url)
            query = dict(parse_qsl(parts.query, keep_blank_values=True))
            sslmode = query.pop("sslmode", None)
            if sslmode and "ssl" not in query:
                query["ssl"] = sslmode
            url = urlunsplit(
                (parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment)
            )

        return url

    # JWT
    jwt_secret: str = "dev-secret-key-change-in-production-min-32-characters-long"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 15
    jwt_refresh_token_expire_days: int = 7

    # URLs
    frontend_url: str = "http://localhost:5173"
    backend_url: str = "http://localhost:8000"
    api_url: str = "http://localhost:8001"

    # File Upload
    max_upload_size_mb: int = 10
    upload_dir: str = "./uploads"

    # Cloudflare R2 (S3-compatible) Storage
    r2_account_id: str = ""
    r2_access_key_id: str = ""
    r2_secret_access_key: str = ""
    r2_bucket_name: str = ""
    r2_public_url: str = ""

    # CORS
    allowed_origins: str = "http://localhost:5173,http://localhost:3000"

    # Rate Limiting
    rate_limit_login: int = 5
    rate_limit_register: int = 3
    rate_limit_upload: int = 10
    rate_limit_analyze: int = 20

    # Password Reset / Email OTP
    password_reset_otp_expire_minutes: int = 4
    password_reset_otp_length: int = 6
    password_reset_max_attempts: int = 5
    password_reset_rate_limit_minutes: int = 1

    # SMTP / Email
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from_email: str = ""
    smtp_from_name: str = "ResuMatch AI"
    smtp_use_tls: bool = True

    # Logging
    log_level: str = "INFO"

    # AI
    gemini_api_key: str = ""
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.1:8b"

    @property
    def allowed_origins_list(self) -> List[str]:
        return [
            origin.strip()
            for origin in self.allowed_origins.split(",")
            if origin.strip()
        ]

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def is_postgresql(self) -> bool:
        return self.database_url.startswith("postgresql")

    @property
    def r2_enabled(self) -> bool:
        return bool(
            self.r2_account_id
            and self.r2_access_key_id
            and self.r2_secret_access_key
            and self.r2_bucket_name
        )

    @property
    def r2_endpoint_url(self) -> str:
        if self.r2_account_id:
            return f"https://{self.r2_account_id}.r2.cloudflarestorage.com"
        return ""

    class Config:
        env_file = ".env"
        case_sensitive = False


settings = Settings()