from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, Form
from fastapi.responses import FileResponse, RedirectResponse

from src.application.dependencies import get_oauth_service, get_user_service
from src.application.use_cases.oauth_use_case import OAuthService
from src.application.use_cases.user_use_case import UserService

from .DTOs.user import TokenResponse

router = APIRouter(prefix="/oauth2", tags=["oauth2"])

# Static login bundle (A2, ADR-0010) served from the auth service's own origin.
# services/auth/src/adapters/rest/v1/oauth.py -> parents[4] == services/auth.
_LOGIN_UI = Path(__file__).resolve().parents[4] / "login-ui" / "index.html"


@router.get("/authorize", response_class=FileResponse)
async def authorize_page(
    oauth: Annotated[OAuthService, Depends(get_oauth_service)],
    client_id: str,
    redirect_uri: str,
    code_challenge: str,
    code_challenge_method: str = "S256",
) -> FileResponse:
    """Validate the request, then serve the auth-hosted static login page (A2).

    Validation happens *before* the page is shown so an unknown client or
    unregistered redirect_uri never reaches the login form. The remaining flow
    params stay in the query string; the page's script carries them into the
    POST. Credentials are entered on auth's origin only.
    """
    await oauth.validate_authorization_request(
        client_id, redirect_uri, code_challenge, code_challenge_method
    )
    return FileResponse(_LOGIN_UI, media_type="text/html")


@router.post("/authorize")
async def authorize_submit(
    oauth: Annotated[OAuthService, Depends(get_oauth_service)],
    users: Annotated[UserService, Depends(get_user_service)],
    email: Annotated[str, Form()],
    password: Annotated[str, Form()],
    client_id: Annotated[str, Form()],
    redirect_uri: Annotated[str, Form()],
    code_challenge: Annotated[str, Form()],
    scope: Annotated[str, Form()] = "openid",
    state: Annotated[str, Form()] = "",
    code_challenge_method: Annotated[str, Form()] = "S256",
    nonce: Annotated[str, Form()] = "",
) -> RedirectResponse:
    """Authenticate the user, mint a code, and redirect back to the client."""
    user = await users.authenticate_user(email, password)
    code = await oauth.authorize(
        user_id=user.id,
        client_id=client_id,
        redirect_uri=redirect_uri,
        scope=scope,
        code_challenge=code_challenge,
        code_challenge_method=code_challenge_method,
        nonce=nonce or None,
    )
    sep = "&" if "?" in redirect_uri else "?"
    location = f"{redirect_uri}{sep}code={code}"
    if state:
        location += f"&state={state}"
    # 303: turn the POST into a GET on the client's callback.
    return RedirectResponse(location, status_code=303)


@router.post("/token", response_model=TokenResponse)
async def token(
    oauth: Annotated[OAuthService, Depends(get_oauth_service)],
    grant_type: Annotated[str, Form()],
    code: Annotated[str, Form()],
    redirect_uri: Annotated[str, Form()],
    client_id: Annotated[str, Form()],
    code_verifier: Annotated[str, Form()],
    client_secret: Annotated[str | None, Form()] = None,
) -> TokenResponse:
    pair = await oauth.exchange_code(
        client_id=client_id,
        client_secret=client_secret,
        code=code,
        redirect_uri=redirect_uri,
        code_verifier=code_verifier,
    )
    return TokenResponse(**pair.model_dump())
