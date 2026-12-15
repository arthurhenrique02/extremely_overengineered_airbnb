import uuid

import pytest
from auth_service.src.domain.exceptions import InvalidTokenError, TokenReuseError

from tests.conftest import VALID_USER


async def test_refresh_rotates_token(service):
    await service.register_user(**VALID_USER)
    pair = await service.login(VALID_USER["email"], VALID_USER["password"])

    rotated = await service.refresh(pair.refresh_token)

    assert rotated.refresh_token != pair.refresh_token
    assert rotated.access_token  # new access token issued


async def test_replay_of_rotated_token_detected_and_revokes_family(service):
    await service.register_user(**VALID_USER)
    pair = await service.login(VALID_USER["email"], VALID_USER["password"])
    rotated = await service.refresh(pair.refresh_token)  # pair now "used"

    # replaying the old (already-rotated) token is reuse -> error
    with pytest.raises(TokenReuseError):
        await service.refresh(pair.refresh_token)

    # and the whole family is revoked: the rotated token no longer works either
    with pytest.raises(TokenReuseError):
        await service.refresh(rotated.refresh_token)


async def test_unknown_refresh_token_rejected(service):
    # a validly-signed refresh token whose jti was never stored
    forged = service.tokens.issue_refresh_token(
        str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4()), expires_in=60
    )
    with pytest.raises(InvalidTokenError):
        await service.refresh(forged)
