"""
SYS23-61 Storen-Steuerung (Rollladen)
Autor: Florin - Diplomarbeit HFSH 2026

Steuert die (Dummy-)Cover-Entitaeten in Home Assistant.
Bis der Shelly 2PM physisch verdrahtet ist, sind storen_1..3 virtuelle
Template-Cover in HA (Simulation). Die Steuerkette PWA/HMI -> API -> HA
ist vollstaendig und identisch zur spaeteren echten Hardware.
"""
import logging
from fastapi import APIRouter, HTTPException

from app import ha_client

logger = logging.getLogger("sys23-61")

router = APIRouter(prefix="/api/storen", tags=["Storen"])

# Nummer -> HA-Cover-Entitaet
STOREN_MAP = {
    1: "cover.shellyplus2pm_c049ef8a9cfc",
    2: "cover.storen_2",
    3: "cover.storen_3",
}

# Aktion -> HA-Service
AKTION_SERVICE = {
    "hoch": "open_cover",
    "runter": "close_cover",
    "stop": "stop_cover",
}


@router.post("/{nummer}/{aktion}")
def storen_steuern(nummer: int, aktion: str):
    entity = STOREN_MAP.get(nummer)
    if entity is None:
        raise HTTPException(404, "Unbekannte Storennummer")
    service = AKTION_SERVICE.get(aktion)
    if service is None:
        raise HTTPException(400, "aktion muss 'hoch', 'runter' oder 'stop' sein")
    try:
        ha_client.set_cover(entity, service)
    except Exception as e:
        raise HTTPException(502, f"HA-Fehler: {e}")
    logger.info(f"Storen {nummer} ({entity}): {aktion}")
    return {"storen": nummer, "entity_id": entity, "aktion": aktion}