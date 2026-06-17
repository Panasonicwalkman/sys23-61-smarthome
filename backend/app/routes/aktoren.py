from fastapi import APIRouter, HTTPException
from app import ha_client
router = APIRouter(prefix="/api/aktoren", tags=["Aktorik"])
LICHT_MAP = {1: "switch.shelly_1", 2: "switch.shelly_2"}
STECKDOSE_MAP = {1: "switch.steckdose_1"}
@router.post("/licht/{nummer}/{zustand}")
def licht_schalten(nummer: int, zustand: str):
    entity = LICHT_MAP.get(nummer)
    if entity is None:
        raise HTTPException(404, "Unbekannte Lampennummer")
    if zustand not in ("on", "off"):
        raise HTTPException(400, "zustand muss 'on' oder 'off' sein")
    try:
        ha_client.set_switch(entity, on=(zustand == "on"))
    except Exception as e:
        raise HTTPException(502, f"HA-Fehler: {e}")
    return {"lampe": nummer, "entity_id": entity, "zustand": zustand}
@router.post("/steckdose/{nummer}/{zustand}")
def steckdose_schalten(nummer: int, zustand: str):
    entity = STECKDOSE_MAP.get(nummer)
    if entity is None:
        raise HTTPException(404, "Unbekannte Steckdosennummer")
    if zustand not in ("on", "off"):
        raise HTTPException(400, "zustand muss 'on' oder 'off' sein")
    try:
        ha_client.set_switch(entity, on=(zustand == "on"))
    except Exception as e:
        raise HTTPException(502, f"HA-Fehler: {e}")
    return {"steckdose": nummer, "entity_id": entity, "zustand": zustand}