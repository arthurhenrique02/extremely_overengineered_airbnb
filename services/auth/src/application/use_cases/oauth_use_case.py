"""OAuth2 Authorization-Code + PKCE use cases (Slice B).

`authorize` mints a single-use code after the user has authenticated (the route
authenticates first, then calls this). `exchange_code` validates the code + PKCE
+ client, then issues the token pair (shared with the refresh flow via
`issue_token_pair`) plus the OIDC id_token.
"""

import secrets
from datetime import timedelta

from pydantic import UUID4

from src.application.use_cases._issuance import issue_token_pair
from src.domain.exceptions import (
    InvalidAuthorizationRequestError,
    InvalidClientError,
    InvalidGrantError,
)
from src.domain.models.authorization_code import AuthorizationCode
from src.domain.models.token import TokenPair
from src.domain.ports.clock_port import ClockPort
from src.domain.ports.oauth_ports import (
    AuthorizationCodeRepositoryPort,
    ClientRepositoryPort,
)
from src.domain.ports.password_ports import PasswordHashingPort
from src.domain.ports.token_ports import RefreshTokenRepositoryPort, TokenPort
from src.domain.services.authorization_code import validate_code_for_exchange


class OAuthService:
    def __init__(
        self,
        clients: ClientRepositoryPort,
        codes: AuthorizationCodeRepositoryPort,
        hasher: PasswordHashingPort,
        tokens: TokenPort,
        refresh_tokens: RefreshTokenRepositoryPort,
        clock: ClockPort,
        access_ttl_seconds: int,
        refresh_ttl_seconds: int,
        code_ttl_seconds: int,
    ):
        self.clients = clients
        self.codes = codes
        self.hasher = hasher
        self.tokens = tokens
        self.refresh_tokens = refresh_tokens
        self.clock = clock
        self.access_ttl = access_ttl_seconds
        self.refresh_ttl = refresh_ttl_seconds
        self.code_ttl = code_ttl_seconds

    async def validate_authorization_request(
        self,
        client_id: str,
        redirect_uri: str,
        code_challenge: str,
        code_challenge_method: str,
    ) -> None:
        """Validate an /authorize request before any login page is shown.

        Rejecting here (not redirecting) is deliberate: an unregistered client or
        redirect_uri must never reach the login form (open-redirect / phishing).

        Raises:
            InvalidAuthorizationRequestError: unknown client, unregistered
                redirect_uri, missing challenge, or non-S256 method.
        """
        client = await self.clients.get_by_client_id(client_id)
        if client is None:
            raise InvalidAuthorizationRequestError(f"unknown client '{client_id}'")
        if not client.allows_redirect_uri(redirect_uri):
            raise InvalidAuthorizationRequestError("redirect_uri not registered")
        if not code_challenge:
            raise InvalidAuthorizationRequestError("code_challenge is required (PKCE)")
        if code_challenge_method != "S256":
            raise InvalidAuthorizationRequestError(
                "unsupported code_challenge_method (S256 only)"
            )

    async def authorize(
        self,
        user_id: UUID4,
        client_id: str,
        redirect_uri: str,
        scope: str,
        code_challenge: str,
        code_challenge_method: str,
        nonce: str | None,
    ) -> str:
        """Mint a single-use authorization code for an authenticated user."""
        await self.validate_authorization_request(
            client_id, redirect_uri, code_challenge, code_challenge_method
        )
        now = self.clock.now()
        code = secrets.token_urlsafe(32)
        await self.codes.add(
            AuthorizationCode(
                code=code,
                client_id=client_id,
                user_id=user_id,
                redirect_uri=redirect_uri,
                code_challenge=code_challenge,
                code_challenge_method=code_challenge_method,
                scope=scope,
                nonce=nonce,
                expires_at=now + timedelta(seconds=self.code_ttl),
                created_at=now,
            )
        )
        return code

    async def exchange_code(
        self,
        client_id: str,
        client_secret: str | None,
        code: str,
        redirect_uri: str,
        code_verifier: str,
    ) -> TokenPair:
        """Exchange a valid code (+ PKCE + client auth) for a token pair."""
        client = await self.clients.get_by_client_id(client_id)
        if client is None:
            raise InvalidClientError(f"unknown client '{client_id}'")
        if client.is_confidential:
            secret_ok = (
                client_secret is not None
                and client.client_secret_hash is not None
                and self.hasher.verify_password(
                    client_secret, client.client_secret_hash
                )
            )
            if not secret_ok:
                raise InvalidClientError("client authentication failed")

        record = await self.codes.get_by_code(code)
        if record is None:
            raise InvalidGrantError("unknown authorization code")

        validate_code_for_exchange(
            record,
            client_id=client_id,
            redirect_uri=redirect_uri,
            code_verifier=code_verifier,
            now=self.clock.now(),
        )

        await self.codes.mark_used(code)

        pair = await issue_token_pair(
            self.tokens,
            self.refresh_tokens,
            self.clock,
            record.user_id,
            self.access_ttl,
            self.refresh_ttl,
        )
        now = self.clock.now()
        id_token = self.tokens.issue_id_token(
            subject=str(record.user_id),
            audience=client_id,  # id_token audience is the client (ADR-0009)
            nonce=record.nonce,
            auth_time=int(now.timestamp()),
            expires_in=self.access_ttl,
        )
        return pair.model_copy(update={"id_token": id_token})
