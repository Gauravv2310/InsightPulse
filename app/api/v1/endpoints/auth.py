"""Account registration, login, and current-user routes."""

import jwt
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_jwt_secret
from app.core.config import Settings
from app.core.security import create_access_token
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse, UserRead
from app.services.auth import authenticate_user, register_user

router = APIRouter(prefix="/auth", tags=["authentication"])


@router.post("/register", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def register(
    request: RegisterRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(require_jwt_secret),
) -> User:
    del settings  # Validate auth configuration before creating the account.
    try:
        return register_user(db, name=request.name, email=str(request.email), password=request.password)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/login", response_model=TokenResponse)
def login(
    request: LoginRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(require_jwt_secret),
) -> TokenResponse:
    user = authenticate_user(db, email=str(request.email), password=request.password)
    if user is None:
        raise HTTPException(
            status_code=401, detail="Email or password is incorrect",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token, lifetime = create_access_token(user.id, settings)
    return TokenResponse(access_token=token, expires_in=lifetime)


@router.get("/me", response_model=UserRead)
def me(user: User = Depends(get_current_user)) -> User:
    return user
