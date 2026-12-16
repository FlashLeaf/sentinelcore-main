"""Server-side admin provisioning. The HTTP API never grants the admin role."""
from sqlalchemy.orm import Session

from backend.auth.rules import check_password, check_user_id
from backend.auth.security import get_password_hash
from backend.models import User


def create_admin(db: Session, user_id: str, password: str) -> User:
    """Create an admin, or promote an existing user and reset their password.

    Raises ValueError if the user ID or password breaks the sign-up rules.
    """
    check_user_id(user_id)
    check_password(password)
    user = db.query(User).filter(User.user_id == user_id).first()
    if user is None:
        user = User(user_id=user_id, hashed_password=get_password_hash(password))
        db.add(user)
    else:
        user.hashed_password = get_password_hash(password)
    user.role = "admin"
    db.commit()
    db.refresh(user)
    return user
