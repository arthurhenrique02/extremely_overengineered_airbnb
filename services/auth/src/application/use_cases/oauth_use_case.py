"""OAuth2 Authorization-Code + PKCE use cases (Slice B).

`authorize` mints a single-use code after the user has authenticated (the route
authenticates first, then calls this). `exchange_code` validates the code + PKCE
+ client, then issues the token pair. Token-pair issuance mirrors the refresh
flow in UserService (see ADR-0004); shared issuance is a code-review cleanup.
"""

import secrets
from datetime import timedelta
from uuid import uuid4

from pydantic import UUID4

from src.domain.exceptions import (
    InvalidAuthorizationRequestError,
    InvalidClientError,
    InvalidGrantError,
)
from src.domain.models.authorization_code import AuthorizationCode
from src.domain.models.refresh_token import RefreshToken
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
        client = await self.clients.get_by_client_id(client_id)
        if client is None:
            raise InvalidAuthorizationRequestError(f"unknown client '{client_id}'")
        if not client.allows_redirect_uri(redirect_uri):
            raise InvalidAuthorizationRequestError("redirect_uri not registered")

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

        pair = await self._issue_pair(record.user_id)
        now = self.clock.now()
        id_token = self.tokens.issue_id_token(
            subject=str(record.user_id),
            audience=client_id,  # id_token audience is the client (ADR-0009)
            nonce=record.nonce,
            auth_time=int(now.timestamp()),
            expires_in=self.access_ttl,
        )
        return pair.model_copy(update={"id_token": id_token})

    async def _issue_pair(self, user_id: UUID4) -> TokenPair:
        family_id = uuid4()
        jti = uuid4()
        now = self.clock.now()
        await self.refresh_tokens.add(
            RefreshToken(
                jti=jti,
                user_id=user_id,
                family_id=family_id,
                expires_at=now + timedelta(seconds=self.refresh_ttl),
                created_at=now,
            )
        )
        access = self.tokens.issue_access_token(str(user_id), self.access_ttl)
        refresh = self.tokens.issue_refresh_token(
            str(user_id), str(jti), str(family_id), self.refresh_ttl
        )
        return TokenPair(
            access_token=access, refresh_token=refresh, expires_in=self.access_ttl
        )
