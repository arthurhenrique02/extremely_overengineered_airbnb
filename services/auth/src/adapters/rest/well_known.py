from typing import Annotated, Any

from fastapi import APIRouter, Depends

from src.application.dependencies import get_token_adapter
from src.application.settings import Settings, get_settings
from src.domain.ports.token_ports import TokenPort

router = APIRouter(tags=["well-known"])


def build_discovery_document(issuer: str, id_token_alg: str) -> dict[str, Any]:
    """OIDC discovery doc, derived from the issuer + what's actually implemented."""
    issuer = issuer.rstrip("/")
    return {
        "issuer": issuer,
        "authorization_endpoint": f"{issuer}/oauth2/authorize",
        "token_endpoint": f"{issuer}/oauth2/token",
        "jwks_uri": f"{issuer}/.well-known/jwks.json",
        "response_types_supported": ["code"],
        "grant_types_supported": ["authorization_code", "refresh_token"],
        "code_challenge_methods_supported": ["S256"],
        "scopes_supported": ["openid"],
        "id_token_signing_alg_values_supported": [id_token_alg],
        "subject_types_supported": ["public"],
        "token_endpoint_auth_methods_supported": ["client_secret_post"],
    }


@router.get("/.well-known/jwks.json")
async def jwks(
    tokens: Annotated[TokenPort, Depends(get_token_adapter)],
) -> dict[str, Any]:
    """Public keys for verifying access tokens (ADR-0003)."""
    return tokens.get_jwks()


@router.get("/.well-known/openid-configuration")
async def openid_configuration(
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    """OIDC discovery (ticket 04)."""
    return build_discovery_document(settings.oidc_issuer, settings.jwt_algorithm)
