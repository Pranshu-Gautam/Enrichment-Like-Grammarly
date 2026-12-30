from fastapi import APIRouter, Depends
from sqlmodel import Session

from app.api.deps import get_current_workspace, get_db
from app.core.settings import get_settings
from app.models import Workspace
from app.schemas import IntegrationStatusRead, WorkspaceSettingsRead, WorkspaceSettingsUpdate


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
    workspace: Workspace = Depends(get_current_workspace),
) -> WorkspaceSettingsRead:
    workspace.settings_json = payload.model_dump()
    session.add(workspace)
    session.commit()
    session.refresh(workspace)
    return WorkspaceSettingsRead(**workspace.settings_json)


@router.get("/integrations", response_model=IntegrationStatusRead)
def integration_status() -> IntegrationStatusRead:
    settings = get_settings()
    return IntegrationStatusRead(
        perplexity=bool(settings.perplexity_api_key),
        hubspot=bool(settings.hubspot_access_token),
        queue_mode=settings.queue_mode,
        research_mode=settings.research_mode,
        research_ready=settings.research_mode == "demo" or bool(settings.perplexity_api_key),
        hubspot_mode="demo" if settings.research_mode == "demo" else ("live" if settings.hubspot_access_token else "unavailable"),
    )
