from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session

from app.api.deps import get_current_workspace, get_db, get_workspace_admin, get_optional_user
from app.core.settings import get_settings
from app.models import Workspace, WorkspaceIntegration, User, utcnow
from app.schemas import IntegrationStatusRead, WorkspaceSettingsRead, WorkspaceSettingsUpdate, HubSpotConnectionUpdate
from app.services.integrations import cipher
from app.services.trust import ResearchModeError


router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("/workspace", response_model=WorkspaceSettingsRead)
def get_workspace_settings(workspace: Workspace = Depends(get_current_workspace)) -> WorkspaceSettingsRead:
    settings = WorkspaceSettingsRead(**workspace.settings_json)
    settings.allowed_host_patterns = [rule for rule in settings.allowed_host_patterns if rule != "company websites"]
    return settings


@router.put("/workspace", response_model=WorkspaceSettingsRead)
def update_workspace_settings(
    payload: WorkspaceSettingsUpdate,
    session: Session = Depends(get_db),
    workspace: Workspace = Depends(get_workspace_admin),
) -> WorkspaceSettingsRead:
    workspace.settings_json = payload.model_dump()
    session.add(workspace)
    session.commit()
    session.refresh(workspace)
    return WorkspaceSettingsRead(**workspace.settings_json)


@router.get("/integrations", response_model=IntegrationStatusRead)
def integration_status(user: User | None = Depends(get_optional_user), session: Session = Depends(get_db)) -> IntegrationStatusRead:
    settings = get_settings()
    connected = bool(user and session.get(WorkspaceIntegration, user.workspace_id))
    return IntegrationStatusRead(
        perplexity=bool(settings.perplexity_api_key),
        hubspot=connected,
        queue_mode=settings.queue_mode,
        research_mode=settings.research_mode,
        research_ready=settings.research_mode == "demo" or bool(settings.perplexity_api_key),
        hubspot_mode="demo" if settings.research_mode == "demo" else ("live" if connected else "unavailable"),
    )


@router.put("/hubspot", status_code=204)
def connect_hubspot(payload: HubSpotConnectionUpdate, workspace: Workspace = Depends(get_workspace_admin), session: Session = Depends(get_db)):
    try:
        encrypted = cipher().encrypt(payload.access_token.get_secret_value().encode()).decode()
    except ResearchModeError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from None
    record = session.get(WorkspaceIntegration, workspace.id) or WorkspaceIntegration(workspace_id=workspace.id, token_ciphertext=encrypted)
    record.token_ciphertext = encrypted
    record.updated_at = utcnow()
    session.add(record)
    session.commit()


@router.delete("/hubspot", status_code=204)
def disconnect_hubspot(workspace: Workspace = Depends(get_workspace_admin), session: Session = Depends(get_db)):
    record = session.get(WorkspaceIntegration, workspace.id)
    if record:
        session.delete(record)
        session.commit()
