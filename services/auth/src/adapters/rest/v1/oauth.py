from html import escape
from typing import Annotated

from fastapi import APIRouter, Depends, Form
from fastapi.responses import HTMLResponse, RedirectResponse

from src.application.dependencies import get_oauth_service, get_user_service
from src.application.use_cases.oauth_use_case import OAuthService
from src.application.use_cases.user_use_case import UserService

from .DTOs.user import TokenResponse

router = APIRouter(prefix="/oauth2", tags=["oauth2"])


def _hidden(name: str, value: str) -> str:
    return f'<input type="hidden" name="{escape(name)}" value="{escape(value)}">'


@router.get("/authorize", response_class=HTMLResponse)
async def authorize_page(
    client_id: str,
    redirect_uri: str,
    code_challenge: str,
    response_type: str = "code",
    scope: str = "openid",
    state: str = "",
    code_challenge_method: str = "S256",
    nonce: str = "",
) -> HTMLResponse:
    """Serve the login page (stub — ticket 05 replaces with the A2 bundle).

    The flow params are carried as hidden fields so the POST can mint a code.
    """
    carried = "".join(
        _hidden(k, v)
        for k, v in {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "scope": scope,
            "state": state,
            "code_challenge": code_challenge,
            "code_challenge_method": code_challenge_method,
            "nonce": nonce,
        }.items()
    )
    return HTMLResponse(
        f"""<!doctype html><html><body>
        <h1>Sign in</h1>
        <form method="post" action="/oauth2/authorize">
          <input name="email" type="email" placeholder="email" required>
          <input name="password" type="password" placeholder="password" required>
          {carried}
          <button type="submit">Log in</button>
        </form></body></html>"""
    )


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
