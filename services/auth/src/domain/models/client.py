from pydantic import BaseModel, ConfigDict


class Client(BaseModel):
    """An OAuth2 client registered with the IdP (Slice B, ADR-0008).

    Clients are seeded, not self-registered. A confidential client (the BFF)
    carries a hashed secret and must authenticate at ``/token`` in addition to
    PKCE; a public client authenticates with PKCE alone.
    """

    model_config = ConfigDict(from_attributes=True)

    client_id: str
    is_confidential: bool
    redirect_uris: list[str]
    allowed_scopes: list[str]
    # Hashed secret for confidential clients; None for public clients.
    client_secret_hash: str | None = None

    def allows_redirect_uri(self, redirect_uri: str) -> bool:
        """Exact match against a registered URI (no prefix/substring match)."""
        return redirect_uri in self.redirect_uris
