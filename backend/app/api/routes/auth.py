from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session, select

from app.api.deps import get_current_user, get_db
from app.core.security import create_access_token, hash_password, verify_password
from app.models import User, Workspace
from app.schemas import LoginRequest, RegisterRequest, TokenResponse, UserRead, WorkspaceRead


router = APIRouter(prefix="/auth", tags=["auth"])


def slugify(value: str) -> str:
    return "-".join(value.lower().split())


@router.post("/register", response_model=TokenResponse)
def register(payload: RegisterRequest, session: Session = Depends(get_db)) -> TokenResponse:
    existing = session.exec(select(User).where(User.email == payload.email)).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email already registered")
    slug = slugify(payload.workspace_name)
    existing_workspace = session.exec(select(Workspace).where(Workspace.slug == slug)).first()
    if existing_workspace:
        slug = f"{slug}-{payload.email.split('@')[0]}"
    workspace = Workspace(name=payload.workspace_name, slug=slug)
    user = User(
        workspace_id=workspace.id,
        email=payload.email,
        full_name=payload.full_name,
        hashed_password=hash_password(payload.password),
    )
    session.add(workspace)
    session.flush()
    session.add(user)
    session.commit()
    session.refresh(workspace)
    session.refresh(user)
    token = create_access_token(user.id, workspace.id)
    return TokenResponse(access_token=token, user=UserRead.model_validate(user), workspace=WorkspaceRead.model_validate(workspace))


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, session: Session = Depends(get_db)) -> TokenResponse:
    user = session.exec(select(User).where(User.email == payload.email)).first()
    if not user or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    workspace = session.get(Workspace, user.workspace_id)
    if not workspace:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")
    token = create_access_token(user.id, workspace.id)
    return TokenResponse(access_token=token, user=UserRead.model_validate(user), workspace=WorkspaceRead.model_validate(workspace))


@router.get("/me", response_model=UserRead)
def me(user: User = Depends(get_current_user)) -> UserRead:
    return UserRead.model_validate(user)

