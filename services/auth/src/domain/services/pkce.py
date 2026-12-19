"""PKCE verification (RFC 7636). Pure domain rule, no I/O.

Only the ``S256`` challenge method is supported (``plain`` is rejected — see the
Slice B plan): the client sends ``code_challenge = BASE64URL(SHA256(verifier))``
at authorize time and the matching ``code_verifier`` at token time.
"""

import base64
import hashlib

from src.domain.exceptions import PkceError

S256 = "S256"


def _s256_challenge(code_verifier: str) -> str:
    digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def verify_pkce(code_verifier: str, code_challenge: str, method: str) -> None:
    """Raise ``PkceError`` unless ``code_verifier`` proves ``code_challenge``.

    Raises:
        PkceError: unsupported method, or the verifier does not match.
    """
    if method != S256:
        raise PkceError(f"unsupported code_challenge_method: {method!r}")
    if _s256_challenge(code_verifier) != code_challenge:
        raise PkceError("code_verifier does not match code_challenge")
