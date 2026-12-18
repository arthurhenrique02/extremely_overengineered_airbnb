import pytest

from src.domain.exceptions import PkceError
from src.domain.services.pkce import verify_pkce

# RFC 7636 Appendix B worked example (independent source of truth).
RFC_VERIFIER = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
RFC_CHALLENGE = "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"


def test_s256_matching_verifier_passes():
    verify_pkce(RFC_VERIFIER, RFC_CHALLENGE, "S256")  # must not raise


def test_s256_wrong_verifier_raises():
    with pytest.raises(PkceError):
        verify_pkce("not-the-verifier", RFC_CHALLENGE, "S256")


def test_plain_method_rejected():
    # Even if verifier == challenge, `plain` is not allowed (ADR/plan: S256 only).
    with pytest.raises(PkceError):
        verify_pkce(RFC_CHALLENGE, RFC_CHALLENGE, "plain")


def test_unknown_method_rejected():
    with pytest.raises(PkceError):
        verify_pkce(RFC_VERIFIER, RFC_CHALLENGE, "MD5")
