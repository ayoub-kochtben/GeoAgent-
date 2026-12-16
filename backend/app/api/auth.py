from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, status

from app.core.config import get_settings
from app.core.security import (
    CurrentUser,
    DbSession,
    audit,
    client_ip,
    create_access_token,
    hash_password,
    login_limiter,
    verify_password,
)
from app.models import User
from app.schemas.api import LoginIn, RegisterIn, TokenOut, UserOut

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=TokenOut, status_code=201)
def register(body: RegisterIn, request: Request, db: DbSession) -> TokenOut:
    login_limiter.check(f"register:{client_ip(request)}", get_settings().login_rate_limit_per_minute)
    email = body.email.lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "Un compte existe déjà avec cet e-mail.")
    user = User(email=email, full_name=body.full_name.strip(), password_hash=hash_password(body.password))
    db.add(user)
    db.flush()
    audit(db, user, "auth.register", "user", user.id)
    db.commit()
    token, exp = create_access_token(user)
    return TokenOut(access_token=token, expires_in=exp, user=UserOut.model_validate(user))


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, request: Request, db: DbSession) -> TokenOut:
    login_limiter.check(f"login:{client_ip(request)}", get_settings().login_rate_limit_per_minute)
    user = db.query(User).filter(User.email == body.email.lower()).first()
    if user is None or not verify_password(body.password, user.password_hash):
        audit(db, None, "auth.login_failed", "user", "", ip=client_ip(request))
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "E-mail ou mot de passe incorrect.")
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Compte désactivé.")
    audit(db, user, "auth.login", "user", user.id)
    db.commit()
    token, exp = create_access_token(user)
    return TokenOut(access_token=token, expires_in=exp, user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)


@router.post("/refresh", response_model=TokenOut)
def refresh(user: CurrentUser) -> TokenOut:
    """Renouvellement : un jeton encore valide est échangé contre un nouveau (voir docs/architecture.md)."""
    token, exp = create_access_token(user)
    return TokenOut(access_token=token, expires_in=exp, user=UserOut.model_validate(user))
