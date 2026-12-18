"""Authorization-code exchange rules. Pure domain logic, no I/O.

Given a stored code record and the token-request parameters, decide whether the
exchange is allowed. Raising here guarantees nothing is issued for a bad code —
the caller (the token use case, Slice B ticket 02) aborts before minting tokens.
"""

from datetime import datetime

from src.domain.exceptions import InvalidGrantError
from src.domain.models.authorization_code import AuthorizationCode
from src.domain.services.pkce import verify_pkce


def validate_code_for_exchange(
    record: AuthorizationCode,
    *,
    client_id: str,
    redirect_uri: str,
    code_verifier: str,
    now: datetime,
) -> None:
    """Raise unless ``record`` may be exchanged by this client/request.

    Raises:
        InvalidGrantError: code already used, expired, or bound to a different
            client / redirect_uri.
        PkceError: the ``code_verifier`` does not satisfy the stored challenge.
    """
    if record.used:
        raise InvalidGrantError("authorization code already used")
    if record.client_id != client_id:
        raise InvalidGrantError("authorization code was issued to another client")
    if record.redirect_uri != redirect_uri:
        raise InvalidGrantError("redirect_uri does not match the authorization code")
    if record.is_expired(now):
        raise InvalidGrantError("authorization code expired")

    verify_pkce(code_verifier, record.code_challenge, record.code_challenge_method)
