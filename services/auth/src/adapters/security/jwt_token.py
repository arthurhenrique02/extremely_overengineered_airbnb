import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519, rsa
from jwt.algorithms import OKPAlgorithm, RSAAlgorithm

from src.domain.exceptions import InvalidTokenError
from src.domain.ports.token_ports import TokenPort


class JwtTokenAdapter(TokenPort):
    """Asymmetric JWT signing/verification with a published JWKS (ADR-0003).

    EdDSA (Ed25519) by default, RS256 as fallback. If no PEM keys are supplied
    an ephemeral keypair is generated — fine for local/dev; prod mounts keys
    from Vault/k8s secrets.
    """

    def __init__(
        self,
        algorithm: str = "EdDSA",
        issuer: str = "auth-service",
        audience: str = "airbnb-clients",
        kid: str = "dev-key-1",
        private_key_pem: str = "",
        public_key_pem: str = "",
        oidc_issuer: str = "",
    ):
        self.algorithm = algorithm
        self.issuer = issuer
        self.audience = audience
        self.kid = kid
        # OIDC id_token `iss` must equal the public discovery issuer URL, which
        # differs from `issuer` (the internal access/refresh audience). Fall back
        # to `issuer` only if unset.
        self.oidc_issuer = oidc_issuer or issuer

        if private_key_pem:
            self._private_key = serialization.load_pem_private_key(
                private_key_pem.encode(), password=None
            )
            self._public_key = (
                serialization.load_pem_public_key(public_key_pem.encode())
                if public_key_pem
                else self._private_key.public_key()
            )
        else:
            self._private_key, self._public_key = self._generate_keypair(algorithm)

    @staticmethod
    def _generate_keypair(algorithm: str):
        if algorithm == "EdDSA":
            priv = ed25519.Ed25519PrivateKey.generate()
        elif algorithm == "RS256":
            priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        else:
            raise ValueError(f"unsupported algorithm: {algorithm}")
        return priv, priv.public_key()

    def _base_claims(self, subject: str, expires_in: int) -> dict[str, Any]:
        now = datetime.now(UTC)
        return {
            "sub": subject,
            "iss": self.issuer,
            "aud": self.audience,
            "iat": now,
            "exp": now + timedelta(seconds=expires_in),
        }

    def issue_access_token(
        self, subject: str, expires_in: int, extra_claims: dict | None = None
    ) -> str:
        claims = self._base_claims(subject, expires_in)
        claims.update({"typ": "access", "jti": str(uuid.uuid4())})
        if extra_claims:
            claims.update(extra_claims)
        return jwt.encode(
            claims, self._private_key, algorithm=self.algorithm,
            headers={"kid": self.kid},
        )

    def issue_refresh_token(
        self, subject: str, jti: str, family_id: str, expires_in: int
    ) -> str:
        claims = self._base_claims(subject, expires_in)
        claims.update({"typ": "refresh", "jti": jti, "fid": family_id})
        return jwt.encode(
            claims, self._private_key, algorithm=self.algorithm,
            headers={"kid": self.kid},
        )

    def issue_id_token(
        self,
        subject: str,
        audience: str,
        nonce: str | None,
        auth_time: int,
        expires_in: int,
    ) -> str:
        now = datetime.now(UTC)
        claims: dict[str, Any] = {
            "sub": subject,
            "iss": self.oidc_issuer,  # must match OIDC discovery issuer, not jwt_issuer
            "aud": audience,  # the client_id, not the API audience (ADR-0009)
            "iat": now,
            "exp": now + timedelta(seconds=expires_in),
            "auth_time": auth_time,
        }
        if nonce is not None:
            claims["nonce"] = nonce
        return jwt.encode(
            claims, self._private_key, algorithm=self.algorithm,
            headers={"kid": self.kid},
        )

    def decode(self, token: str, expected_type: str | None = None) -> dict[str, Any]:
        try:
            claims = jwt.decode(
                token,
                self._public_key,
                algorithms=[self.algorithm],
                audience=self.audience,
                issuer=self.issuer,
            )
        except jwt.PyJWTError as exc:
            raise InvalidTokenError(str(exc)) from exc

        if expected_type is not None and claims.get("typ") != expected_type:
            raise InvalidTokenError(
                f"expected token type '{expected_type}', got '{claims.get('typ')}'"
            )
        return claims

    def get_jwks(self) -> dict[str, Any]:
        if self.algorithm == "EdDSA":
            jwk = OKPAlgorithm.to_jwk(self._public_key, as_dict=True)
        else:
            jwk = RSAAlgorithm.to_jwk(self._public_key, as_dict=True)
        jwk.update({"kid": self.kid, "use": "sig", "alg": self.algorithm})
        return {"keys": [jwk]}
