from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import settings
from app.models.auth import AuthSession
from app.routers.dependencies import purchasing_session
from app.services.auth import SESSION_DURATION, authenticate, create_session, find_session, revoke_session

router = APIRouter(prefix="/api/auth", tags=["Authentication"])
COOKIE_NAME = "kestrel_session"
Database = Annotated[Session, Depends(purchasing_session)]
CsrfHeader = Annotated[str | None, Header(alias="X-CSRF-Protection")]


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256, repr=False)


class SignedInUser(BaseModel):
    username: str


def _check_csrf(header: str | None) -> None:
    if header != "1":
        raise HTTPException(status_code=403, detail="Missing request protection header.")


def require_session(
    request: Request, session: Database, protection: CsrfHeader = None
) -> AuthSession:
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        _check_csrf(protection)
    record = find_session(session, request.cookies.get(COOKIE_NAME))
    if record is None:
        raise HTTPException(status_code=401, detail="Sign in to continue.")
    return record


@router.post("/login", response_model=SignedInUser)
def login(
    payload: LoginRequest, request: Request, response: Response, session: Database,
    protection: CsrfHeader = None,
) -> SignedInUser:
    _check_csrf(protection)
    user = authenticate(session, payload.username, payload.password)
    if user is None:
        raise HTTPException(status_code=401, detail="Username or password is incorrect.")
    username = user.username
    revoke_session(session, request.cookies.get(COOKIE_NAME))
    token = create_session(session, user)
    session.commit()
    response.set_cookie(
        COOKIE_NAME, token, max_age=int(SESSION_DURATION.total_seconds()),
        httponly=True, secure=settings.auth_cookie_secure, samesite="strict",
    )
    response.headers["Cache-Control"] = "no-store"
    return SignedInUser(username=username)


@router.get("/me", response_model=SignedInUser)
def current_user(
    response: Response, record: Annotated[AuthSession, Depends(require_session)]
) -> SignedInUser:
    response.headers["Cache-Control"] = "no-store"
    return SignedInUser(username=record.username)


@router.post("/logout", status_code=204)
def logout(request: Request, session: Database, protection: CsrfHeader = None) -> Response:
    _check_csrf(protection)
    revoke_session(session, request.cookies.get(COOKIE_NAME))
    session.commit()
    response = Response(status_code=204, headers={"Cache-Control": "no-store"})
    response.delete_cookie(
        COOKIE_NAME, httponly=True, secure=settings.auth_cookie_secure, samesite="strict"
    )
    return response

