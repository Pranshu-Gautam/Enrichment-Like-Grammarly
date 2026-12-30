from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlmodel import Session, select

from app.core.security import decode_access_token
from app.db import get_session
from app.models import User, Workspace


bearer_scheme = HTTPBearer(auto_error=False)


def get_db(session: Session = Depends(get_session)) -> Session:
    return session


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    session: Session = Depends(get_db),
) -> User:
    if not credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    try:
        payload = decode_access_token(credentials.credentials)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token") from exc
    user = session.get(User, payload.get("sub"))
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    return user


def get_current_workspace(user: User = Depends(get_current_user), session: Session = Depends(get_db)) -> Workspace:
    workspace = session.get(Workspace, user.workspace_id)
    if not workspace:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")
    return workspace


def get_workspace_admin(user: User = Depends(get_current_user), session: Session = Depends(get_db)) -> Workspace:
    owner = session.exec(select(User).where(User.workspace_id == user.workspace_id).order_by(User.created_at, User.id)).first()
    if not owner or owner.id != user.id:
        raise HTTPException(status_code=403, detail="Only the workspace owner can change settings or connections.")
    return session.get(Workspace, user.workspace_id)


def get_optional_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme), session: Session = Depends(get_db)) -> User | None:
    return get_current_user(credentials, session) if credentials else None

