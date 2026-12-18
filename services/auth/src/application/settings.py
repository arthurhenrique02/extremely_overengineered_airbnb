from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration, sourced from environment variables.

    Everything that used to be hardcoded (DB URL, secrets, hashing/token params)
    lives here so nothing sensitive is baked into the image. See ADR-0005/0006.
    """

    model_config = SettingsConfigDict(
        env_prefix="AUTH_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: Literal["development", "staging", "production"] = "development"
    log_level: str = "INFO"

    # --- Database -----------------------------------------------------------
    # asyncpg connects plaintext by default (local Cockroach runs --insecure).
    # Do NOT add a libpq-style `?sslmode=` param — asyncpg rejects it; TLS for
    # prod is configured via SQLAlchemy connect_args later.
    database_url: str = "cockroachdb+asyncpg://root@localhost:26257/auth_db"
    db_echo: bool = False
    db_pool_size: int = 20
    db_max_overflow: int = 0

    # --- CORS ---------------------------------------------------------------
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:8000"])

    # --- Argon2id (OWASP-aligned defaults, see ADR-0006) --------------------
    argon2_time_cost: int = 2
    argon2_memory_cost: int = 65536  # KiB (64 MiB)
    argon2_parallelism: int = 1

    # --- JWT / tokens (see ADR-0003) ----------------------------------------
    jwt_algorithm: Literal["EdDSA", "RS256"] = "EdDSA"
    jwt_issuer: str = "auth-service"
    jwt_audience: str = "airbnb-clients"
    jwt_kid: str = "dev-key-1"
    # PEM-encoded keys. Empty in dev -> an ephemeral keypair is generated at
    # startup. In prod these are mounted from Vault/k8s secrets.
    jwt_private_key: str = ""
    jwt_public_key: str = ""
    access_token_ttl_seconds: int = 900  # 15 min
    refresh_token_ttl_seconds: int = 1209600  # 14 days

    # --- OAuth2 / OIDC (Slice B) --------------------------------------------
    # Public issuer URL; used for OIDC discovery + id_token `iss` (tickets 03/04).
    oidc_issuer: str = "http://localhost:8000"
    # Authorization codes are short-lived + single-use (stored in Cockroach).
    oauth_code_ttl_seconds: int = 60

    # Seeded confidential BFF client (ADR-0008). In prod the secret is mounted
    # from Vault; empty secret here means "don't seed" (dev convenience).
    bff_client_id: str = "bff"
    bff_redirect_uris: list[str] = Field(
        default_factory=lambda: ["http://localhost:3000/auth/callback"]
    )
    bff_client_secret: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
