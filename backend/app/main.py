"""
SYS23-61 Backend API
Autor: Florin
Diplomarbeit HFSH 2026
"""
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from datetime import datetime

from app.models import APIStatus
from app.database import init_database, DB_PATH
from app.routes import sensors, aktoren, automation, storen, storen_automation
from app.alarm_monitor import start_alarm_monitor


# ============================================================
# Logging-Konfiguration
# ============================================================
LOG_DIR = Path(__file__).parent.parent / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)
LOG_FILE = LOG_DIR / "api.log"

# Rotating File Handler: 10 MB pro Datei, max 5 alte Files
file_handler = RotatingFileHandler(
    LOG_FILE,
    maxBytes=10_000_000,
    backupCount=5,
    encoding='utf-8'
)
file_handler.setFormatter(logging.Formatter(
    '%(asctime)s [%(levelname)s] %(name)s: %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
))

# Root-Logger konfigurieren
logging.basicConfig(
    level=logging.INFO,
    handlers=[file_handler, logging.StreamHandler()],
    format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)

logger = logging.getLogger("sys23-61")


# ============================================================
# Lifecycle: Startup & Shutdown
# ============================================================
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Wird beim Start und Stop der App ausgeführt."""
    init_database()
    logger.info(f"Datenbank initialisiert: {DB_PATH}")
    logger.info(f"Logging in Datei: {LOG_FILE}")
    automation.start_automation()
    storen_automation.start_storen_automation()
    start_alarm_monitor()
    yield
    logger.info("API wird beendet")


# ============================================================
# FastAPI-App
# ============================================================
app = FastAPI(
    title="SYS23-61 Smart-Home API",
    description="Lokales Backend für modulares Smart-Home-System",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS-Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Router einbinden
app.include_router(sensors.router)
app.include_router(aktoren.router)
app.include_router(automation.router)
app.include_router(storen_automation.router)
app.include_router(storen.router)

# PWA-Mount: Static-Files unter /app
from pathlib import Path as _Path
_WEBAPP_DIR = _Path(__file__).parent.parent / "webapp"
if _WEBAPP_DIR.exists():
    app.mount("/app", StaticFiles(directory=str(_WEBAPP_DIR), html=True), name="webapp")
    logger.info(f"PWA gemountet unter /app -> {_WEBAPP_DIR}")


# ============================================================
# Endpoints
# ============================================================
@app.get("/", response_model=APIStatus, tags=["System"])
async def root():
    """Wurzel-Endpoint mit Statusinformationen."""
    return APIStatus(
        system="SYS23-61",
        status="running",
        timestamp=datetime.now(),
        version="0.1.0",
    )


@app.get("/health", tags=["System"])
async def health():
    """Health-Check für Monitoring."""
    return {"status": "healthy", "database": str(DB_PATH)}
