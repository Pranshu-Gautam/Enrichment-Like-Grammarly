"""Create a local demo configuration without overwriting an existing .env."""
from pathlib import Path
import secrets
from cryptography.fernet import Fernet

ROOT = Path(__file__).resolve().parents[1]


def configure() -> bool:
    destination = ROOT / ".env"
    if destination.exists():
        return False
    contents = (ROOT / ".env.example").read_text()
    contents = contents.replace("JWT_SECRET=<change-me>", f"JWT_SECRET={secrets.token_urlsafe(48)}")
    contents = contents.replace("INTEGRATION_ENCRYPTION_KEY=", f"INTEGRATION_ENCRYPTION_KEY={Fernet.generate_key().decode()}")
    contents = contents.replace("POSTGRES_PASSWORD=<change-me>", f"POSTGRES_PASSWORD={secrets.token_urlsafe(32)}")
    with destination.open("x") as output:
        output.write(contents)
    destination.chmod(0o600)
    return True


if __name__ == "__main__":
    print("Created local demo configuration." if configure() else "Kept existing .env configuration.")
