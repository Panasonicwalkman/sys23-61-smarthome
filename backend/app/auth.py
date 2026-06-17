"""
API-Key-Authentifizierung für POST-Endpoints.
"""
import os
from pathlib import Path
from fastapi import Header, HTTPException, status
from dotenv import load_dotenv


ENV_PATH = Path(__file__).parent.parent / ".env"
load_dotenv(ENV_PATH)

API_KEY = os.getenv("SYS23_API_KEY")

if not API_KEY:
    raise RuntimeError(f".env-Datei nicht gefunden oder SYS23_API_KEY fehlt: {ENV_PATH}")


async def verify_api_key(x_api_key: str = Header(..., description="API-Key der Sensorknoten")):
    """Prüft den X-API-Key Header."""
    if x_api_key != API_KEY:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Ungültiger API-Key",
        )
    return True
