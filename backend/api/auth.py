"""Authentication endpoints."""
from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
from pydantic import BaseModel, field_validator

from backend.database import get_db
from backend.models import User
from backend.auth.security import (
    verify_password,
    get_password_hash,
    create_access_token,
    get_current_user,
    _DUMMY_HASH,
)
from backend.auth import lockout
from backend.auth.rules import check_password, check_user_id
from backend.config import settings
from backend.limiter import limiter

router = APIRouter(prefix="/auth", tags=["auth"])


class UserCreate(BaseModel):
    """Self-service sign-up. Roles are never taken from the client:
    admins are created server-side with create_admin.py."""
    user_id: str
    password: str

    @field_validator("user_id")
    @classmethod
    def _user_id(cls, v: str) -> str:
        return check_user_id(v)

    @field_validator("password")
    @classmethod
    def _password(cls, v: str) -> str:
        return check_password(v)


class UserResponse(BaseModel):
    user_id: str
    role: str
    is_active: bool


class Token(BaseModel):
    access_token: str
    token_type: str


@router.post("/register", response_model=UserResponse)
@limiter.limit("10/minute")
def register_user(request: Request, user_in: UserCreate, db: Session = Depends(get_db)):
    """Register a new user."""
    # Check if user exists
    user = db.query(User).filter(User.user_id == user_in.user_id).first()
    if user:
        raise HTTPException(
            status_code=400,
            detail="The user with this user_id already exists in the system",
        )
    
    user = User(
        user_id=user_in.user_id,
        hashed_password=get_password_hash(user_in.password),
        role="user"
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    
    return UserResponse(
        user_id=user.user_id,
        role=user.role,
        is_active=user.is_active
    )


@router.post("/token", response_model=Token)
@limiter.limit("20/minute")
def login_access_token(
    request: Request,
    db: Session = Depends(get_db),
    form_data: OAuth2PasswordRequestForm = Depends()
):
    """OAuth2 compatible token login, get an access token for future requests.

    Limited per client address, and an account is locked for 15 minutes after
    5 failed attempts, whatever address they come from.
    """
    user_id = form_data.username
    if lockout.is_locked(user_id):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed logins for this account. Try again later.",
        )

    user = db.query(User).filter(User.user_id == user_id).first()
    valid = verify_password(form_data.password, user.hashed_password if user else _DUMMY_HASH)
    if not user or not valid:
        lockout.record_failure(user_id)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    lockout.record_success(user_id)
    if not user.is_active:
        raise HTTPException(status_code=400, detail="Inactive user")

    access_token_expires = timedelta(minutes=settings.access_token_expire_minutes)
    access_token = create_access_token(
        data={"sub": user.user_id, "role": user.role},
        expires_delta=access_token_expires
    )
    
    return {
        "access_token": access_token,
        "token_type": "bearer"
    }


@router.get("/me", response_model=UserResponse)
def read_current_user(current_user: User = Depends(get_current_user)):
    """Get current logged in user."""
    return UserResponse(
        user_id=current_user.user_id,
        role=current_user.role,
        is_active=current_user.is_active
    )
