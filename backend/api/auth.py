"""Authentication endpoints."""
import pyotp
import secrets
from datetime import timedelta, datetime
from fastapi import APIRouter, Depends, HTTPException, status, Request
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional

from backend.limiter import limiter

from backend.database import get_db
from backend.models import User, RefreshToken
from backend.auth.security import (
    verify_password,
    get_password_hash,
    create_access_token,
    get_current_user
)
from backend.config import settings

router = APIRouter(prefix="/auth", tags=["auth"])


class UserCreate(BaseModel):
    user_id: str
    password: str
    role: str = "user"


class UserResponse(BaseModel):
    user_id: str
    role: str
    is_active: bool
    mfa_enabled: bool


class Token(BaseModel):
    access_token: str
    token_type: str
    refresh_token: Optional[str] = None
    mfa_required: Optional[bool] = False


class MFAVerifyRequest(BaseModel):
    mfa_token: str
    code: str


class MFASetupRequest(BaseModel):
    code: str


class RefreshRequest(BaseModel):
    refresh_token: str


@router.post("/register", response_model=UserResponse)
@limiter.limit("5/minute")
def register_user(request: Request, user_in: UserCreate, db: Session = Depends(get_db)):
    """Register a new user."""
    user = db.query(User).filter(User.user_id == user_in.user_id).first()
    if user:
        raise HTTPException(
            status_code=400,
            detail="The user with this user_id already exists in the system",
        )
    
    user = User(
        user_id=user_in.user_id,
        hashed_password=get_password_hash(user_in.password),
        role=user_in.role,
        mfa_enabled=False
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    
    return UserResponse(
        user_id=user.user_id,
        role=user.role,
        is_active=user.is_active,
        mfa_enabled=user.mfa_enabled
    )


def _create_tokens(user: User, db: Session):
    access_token_expires = timedelta(minutes=settings.access_token_expire_minutes)
    access_token = create_access_token(
        data={"sub": user.user_id, "role": user.role},
        expires_delta=access_token_expires,
        token_type="access"
    )
    
    # Generate refresh token
    refresh_token_str = secrets.token_urlsafe(32)
    refresh_token_expires = datetime.utcnow() + timedelta(days=7)
    db_refresh_token = RefreshToken(
        user_id=user.user_id,
        token=refresh_token_str,
        expires_at=refresh_token_expires
    )
    db.add(db_refresh_token)
    db.commit()
    
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "refresh_token": refresh_token_str
    }


@router.post("/token", response_model=Token)
@limiter.limit("5/minute")
def login_access_token(
    request: Request,
    db: Session = Depends(get_db),
    form_data: OAuth2PasswordRequestForm = Depends()
):
    """OAuth2 compatible token login, get an access token for future requests."""
    user = db.query(User).filter(User.user_id == form_data.username).first()
    if not user or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    elif not user.is_active:
        raise HTTPException(status_code=400, detail="Inactive user")
        
    if user.mfa_enabled:
        mfa_token_expires = timedelta(minutes=5)
        mfa_token = create_access_token(
            data={"sub": user.user_id, "role": user.role},
            expires_delta=mfa_token_expires,
            token_type="mfa"
        )
        return {
            "access_token": mfa_token,
            "token_type": "bearer",
            "mfa_required": True
        }
        
    return _create_tokens(user, db)


@router.post("/mfa/setup")
@limiter.limit("5/minute")
def setup_mfa(request: Request, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Generate MFA secret and provisioning URI."""
    if current_user.mfa_enabled:
        raise HTTPException(status_code=400, detail="MFA is already enabled")
        
    secret = pyotp.random_base32()
    current_user.mfa_secret = secret
    db.commit()
    
    uri = pyotp.totp.TOTP(secret).provisioning_uri(
        name=current_user.user_id,
        issuer_name="SentinelCore"
    )
    
    return {"secret": secret, "uri": uri}


@router.post("/mfa/enable")
@limiter.limit("5/minute")
def enable_mfa(request: Request, payload: MFASetupRequest, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Verify code and enable MFA."""
    if current_user.mfa_enabled:
        raise HTTPException(status_code=400, detail="MFA is already enabled")
    if not current_user.mfa_secret:
        raise HTTPException(status_code=400, detail="MFA setup not initiated")
        
    totp = pyotp.TOTP(current_user.mfa_secret)
    if not totp.verify(payload.code):
        raise HTTPException(status_code=400, detail="Invalid MFA code")
        
    current_user.mfa_enabled = True
    db.commit()
    
    return {"status": "MFA enabled successfully"}


@router.post("/mfa/verify", response_model=Token)
@limiter.limit("5/minute")
def verify_mfa(request: Request, payload: MFAVerifyRequest, db: Session = Depends(get_db)):
    """Verify intermediate MFA token and code to get full access tokens."""
    from jose import jwt, JWTError
    
    try:
        token_payload = jwt.decode(payload.mfa_token, settings.secret_key, algorithms=[settings.jwt_algorithm])
        user_id: str = token_payload.get("sub")
        token_type: str = token_payload.get("type")
        if user_id is None or token_type != "mfa":
            raise HTTPException(status_code=401, detail="Invalid MFA token")
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid MFA token")
        
    user = db.query(User).filter(User.user_id == user_id).first()
    if not user or not user.is_active or not user.mfa_enabled:
        raise HTTPException(status_code=401, detail="Invalid user state")
        
    totp = pyotp.TOTP(user.mfa_secret)
    if not totp.verify(payload.code):
        raise HTTPException(status_code=400, detail="Invalid MFA code")
        
    return _create_tokens(user, db)


@router.post("/refresh", response_model=Token)
@limiter.limit("10/minute")
def refresh_token(request: Request, payload: RefreshRequest, db: Session = Depends(get_db)):
    """Refresh access token using valid refresh token."""
    db_token = db.query(RefreshToken).filter(
        RefreshToken.token == payload.refresh_token,
        RefreshToken.revoked == False
    ).first()
    
    if not db_token or db_token.expires_at < datetime.utcnow():
        raise HTTPException(status_code=401, detail="Invalid or expired refresh token")
        
    user = db.query(User).filter(User.user_id == db_token.user_id).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="Invalid user state")
        
    # Rotate refresh token
    db_token.revoked = True
    db.commit()
    
    return _create_tokens(user, db)


@router.post("/revoke")
@limiter.limit("10/minute")
def revoke_token(request: Request, payload: RefreshRequest, db: Session = Depends(get_db)):
    """Revoke a refresh token."""
    db_token = db.query(RefreshToken).filter(RefreshToken.token == payload.refresh_token).first()
    if db_token:
        db_token.revoked = True
        db.commit()
    return {"status": "Token revoked"}


@router.get("/me", response_model=UserResponse)
@limiter.limit("60/minute")
def read_current_user(request: Request, current_user: User = Depends(get_current_user)):
    """Get current logged in user."""
    return UserResponse(
        user_id=current_user.user_id,
        role=current_user.role,
        is_active=current_user.is_active,
        mfa_enabled=current_user.mfa_enabled
    )
