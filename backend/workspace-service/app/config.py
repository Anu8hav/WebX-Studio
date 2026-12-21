from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Site Studio Workspace Service"
    app_description: str = "Workspace Service foundation. Health checks confirm liveness only."
    app_version: str = "0.1.0"
    environment: str = "development"
    log_level: str = "INFO"
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    runtime_database_dsn: str = ""
    auth_database_dsn: str = ""
    auth_failure_limit: int = Field(default=5, ge=1)
    auth_failure_window_seconds: int = Field(default=60, ge=1)
    session_secret: str = ""
    session_ttl_seconds: int = Field(default=3600, ge=60)
    internal_service_key: str = Field(default="", repr=False)
    internal_service_identity: str = "site-studio-agent"
    agent_service_url: str = ""
    delegation_private_key: str = Field(default="", repr=False)
    delegation_public_key: str = ""
    delegation_issuer: str = "site-studio-workspace"
    delegation_audience: str = "site-studio-workspace"
    delegation_authorized_services: str = "site-studio-agent"
    delegation_read_scope: str = "project.files.read"
    delegation_candidate_write_scope: str = "project.candidates.write"
    delegation_ttl_seconds: int = Field(default=300, ge=60, le=300)
    delegation_refresh_ttl_seconds: int = Field(default=3600, ge=300, le=86400)

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    @field_validator("cors_origins")
    @classmethod
    def validate_cors_origins(cls, value: str) -> str:
        origins = [origin.strip() for origin in value.split(",")]
        if any(not origin or origin == "*" for origin in origins):
            raise ValueError("CORS_ORIGINS must list explicit origins")
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",")]

    @property
    def delegation_allowed_scopes(self) -> set[str]:
        return {self.delegation_read_scope, self.delegation_candidate_write_scope}


@lru_cache
def get_settings() -> Settings:
    return Settings()
