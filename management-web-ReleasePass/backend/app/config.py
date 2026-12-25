from functools import cached_property
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]
LOCAL_DB = "postgresql+psycopg://releasepass:releasepass_local@127.0.0.1:5432"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", env_ignore_empty=True)

    database_url: str = f"{LOCAL_DB}/releasepass"
    test_database_url: str = f"{LOCAL_DB}/releasepass_test"
    app_env: Literal["dev", "lab", "test", "prod"] = "dev"
    audit_key: SecretStr | None = None
    audit_key_file: Path | None = None
    oracle_enabled: bool = False
    oracle_authority_key_file: Path | None = None
    token_ttl_seconds: int = Field(default=28800, gt=0)
    browser_session_origins: list[str] = Field(default_factory=list)
    approval_ttl_seconds: int = Field(default=86400, gt=0)
    apk_storage_dir: Path = Path("storage/apk")
    dev_seed_password: SecretStr | None = None
    deployment_timeout_seconds: int = Field(default=900, gt=0)
    max_apk_bytes: int = Field(default=104857600, gt=0)
    # How often GitHub Actions builds are pulled; 0 turns polling off (tests always off).
    ci_poll_seconds: int = Field(default=60, ge=0)
    diagnostics_enabled: bool = True
    diagnostics_model: str = Field(default="cx/gpt-6.1-sol", min_length=1, max_length=128)
    diagnostics_base_url: str = "http://127.0.0.1:20128/v1"
    openai_api_key: SecretStr | None = None
    diagnostics_api_key_file: Path | None = None
    diagnostics_deadline_seconds: int = Field(default=180, ge=30, le=600)
    diagnostics_max_rounds: int = Field(default=5, ge=1, le=8)
    diagnostics_max_tool_calls: int = Field(default=16, ge=1, le=24)
    diagnostics_max_tokens: int = Field(default=80000, ge=1000, le=100000)
    diagnostics_pdf_font: Path | None = None

    @field_validator("diagnostics_base_url")
    @classmethod
    def diagnostic_endpoint(cls, value: str) -> str:
        from urllib.parse import urlsplit

        parsed = urlsplit(value)
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
            or (
                parsed.scheme == "http" and parsed.hostname not in {"localhost", "127.0.0.1", "::1"}
            )
        ):
            raise ValueError(
                "Use a local 9Router endpoint or an HTTPS gateway without credentials."
            )
        return value.rstrip("/")

    def diagnostic_key(self) -> str | None:
        if self.openai_api_key:
            return self.openai_api_key.get_secret_value()
        if self.diagnostics_api_key_file:
            try:
                value = self.diagnostics_api_key_file.read_text(encoding="utf-8").strip()
                return value if value and len(value) < 512 else None
            except OSError:
                return None
        return None

    @field_validator("apk_storage_dir")
    @classmethod
    def absolute_storage_dir(cls, path: Path) -> Path:
        return BACKEND_DIR / path

    @field_validator("audit_key")
    @classmethod
    def validate_audit_key(cls, key: SecretStr | None) -> SecretStr | None:
        if key is not None:
            value = key.get_secret_value()
            if len(value) != 64 or any(c not in "0123456789abcdefABCDEF" for c in value):
                raise ValueError("AUDIT_KEY must be a 32-byte hex key")
        return key

    @cached_property
    def audit_key_bytes(self) -> bytes:
        if self.audit_key_file is not None and self.audit_key is None:
            from app.security.local_secrets import load_local_secret

            value = load_local_secret(self.audit_key_file)
            if len(value) != 32:
                raise RuntimeError("Invalid persistence key")
            return value
        if self.audit_key is None:
            raise RuntimeError("AUDIT_KEY is required for encrypted persistence")
        return bytes.fromhex(self.audit_key.get_secret_value())
