"""Shared access+refresh token-pair issuance.

Both the refresh flow (UserService) and the authorization-code exchange
(OAuthService) mint a pair the same way (ADR-0004); this is the single home for
that logic so the two don't drift. Coordinates ports only — stays in the
application layer (dependencies point inward, ADR-0001).
"""

from datetime import timedelta
from uuid import UUID, uuid4

from pydantic import UUID4

from src.domain.models.refresh_token import RefreshToken
from src.domain.models.token import TokenPair
from src.domain.ports.clock_port import ClockPort
from src.domain.ports.token_ports import RefreshTokenRepositoryPort, TokenPort


async def issue_token_pair(
    tokens: TokenPort,
    refresh_tokens: RefreshTokenRepositoryPort,
    clock: ClockPort,
    user_id: UUID4,
    access_ttl_seconds: int,
    refresh_ttl_seconds: int,
    family_id: UUID | None = None,
) -> TokenPair:
    """Store a new refresh token and return the signed access+refresh pair.

    ``family_id`` continues an existing rotation family (refresh); omit it to
    open a new one (fresh login / code exchange).
    """
    family_id = family_id or uuid4()
    jti = uuid4()
    now = clock.now()
    await refresh_tokens.add(
        RefreshToken(
            jti=jti,
            user_id=user_id,
            family_id=family_id,
            expires_at=now + timedelta(seconds=refresh_ttl_seconds),
            created_at=now,
        )
    )
    access = tokens.issue_access_token(str(user_id), access_ttl_seconds)
    refresh = tokens.issue_refresh_token(
        str(user_id), str(jti), str(family_id), refresh_ttl_seconds
    )
    return TokenPair(
        access_token=access, refresh_token=refresh, expires_in=access_ttl_seconds
    )
