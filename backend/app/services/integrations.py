from cryptography.fernet import Fernet, InvalidToken
from sqlmodel import Session

from app.core.settings import get_settings
from app.models import WorkspaceIntegration
from app.services.trust import ResearchModeError


def cipher() -> Fernet:
    key = get_settings().integration_encryption_key
    if not key:
        raise ResearchModeError("Set INTEGRATION_ENCRYPTION_KEY before saving a CRM connection.", 503)
    try:
        return Fernet(key.encode())
    except ValueError:
        raise ResearchModeError("CRM encryption configuration is invalid.", 503) from None


def workspace_token(session: Session, workspace_id: str) -> str:
    record = session.get(WorkspaceIntegration, workspace_id)
    if not record:
        raise ResearchModeError("Connect HubSpot in workspace Settings before live sync. No data was sent.", 503)
    try:
        return cipher().decrypt(record.token_ciphertext.encode()).decode()
    except InvalidToken:
        raise ResearchModeError("CRM connection cannot be decrypted. Reconnect HubSpot in Settings.", 503) from None
