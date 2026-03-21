from fastapi import APIRouter, Depends
from sqlmodel import Session

from app.api.deps import get_current_workspace, get_db
from app.core.settings import get_settings
from app.models import Workspace
from app.schemas import IntegrationStatusRead, WorkspaceSettingsRead, WorkspaceSettingsUpdate


router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("/workspace", response_model=WorkspaceSettingsRead)
def get_workspace_settings(workspace: Workspace = Depends(get_current_workspace)) -> WorkspaceSettingsRead:
    return WorkspaceSettingsRead(**workspace.settings_json)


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
        tavily=bool(settings.tavily_api_key),
        firecrawl=bool(settings.firecrawl_api_key),
        peopledatalabs=bool(settings.peopledatalabs_api_key),
        hunter=bool(settings.hunter_api_key),
        hubspot=bool(settings.hubspot_access_token),
        queue_mode=settings.queue_mode,
    )
