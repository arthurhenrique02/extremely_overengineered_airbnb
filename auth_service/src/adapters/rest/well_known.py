from typing import Annotated, Any

from auth_service.src.application.dependencies import get_token_adapter
from auth_service.src.domain.ports.token_ports import TokenPort
from fastapi import APIRouter, Depends

router = APIRouter(tags=["well-known"])


@router.get("/.well-known/jwks.json")
async def jwks(
    tokens: Annotated[TokenPort, Depends(get_token_adapter)],
) -> dict[str, Any]:
    """Public keys for verifying access tokens (ADR-0003)."""
    return tokens.get_jwks()
