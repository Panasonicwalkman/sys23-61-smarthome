"""
SYS23-61 Automationslogik (M-AUT-01, M-AKT-03)
Autor: Florin - Diplomarbeit HFSH 2026

Lux-basierte Lichtsteuerung mit:
- Flankenerkennung (schaltet nur beim Hell/Dunkel-Uebergang, nicht dauerhaft)
- Hysterese (AN-Grenze = schwelle, AUS-Grenze = schwelle + HYSTERESE)
- Auto/Manuell-Modus (im Manuell-Modus greift die Automation nicht)
- Reboot-fester Zustand (schwelle + modus in JSON-Datei)

Im Auto-Modus schaltet die Automation bei einer Flanke einmalig alle realen
Lampen. Dazwischen bleibt manuelles Schalten (PWA/HMI) erhalten, bis die
naechste Flanke auftritt.
"""
import json
import logging
import threading
import time
from pathlib import Path

from fastapi import APIRouter, HTTPException

from app import ha_client
from app.database import get_db

logger = logging.getLogger("sys23-61")

router = APIRouter(prefix="/api/automation", tags=["Automation"])

# ============================================================
# Konfiguration
# ============================================================
HYSTERESE = 40          # Abstand zwischen AN- und AUS-Grenze (lx)
CHECK_INTERVAL_S = 10   # wie oft der Lux-Wert geprueft wird
SCHWELLE_MIN = 10
SCHWELLE_MAX = 1000

# Reale Lampen, die die Automation schaltet (Gang + Kueche)
LICHT_MAP = {1: "switch.shelly_1", 2: "switch.shelly_2"}

STATE_FILE = Path(__file__).parent.parent / "automation_state.json"

# ============================================================
# Zustand (reboot-fest)
# ============================================================
_state = {
    "modus": "auto",        # "auto" oder "manuell"
    "schwelle": 80,         # AN-Grenze in lx
}

# Interner Helligkeits-Zustand fuer die Flankenerkennung ("hell"/"dunkel"/None)
_helligkeit = None
_letzter_lux = None


def _load_state():
    global _state
    try:
        if STATE_FILE.exists():
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                _state["modus"] = data.get("modus", "auto")
                _state["schwelle"] = int(data.get("schwelle", 80))
                logger.info(f"Automation: Zustand geladen ({_state})")
    except Exception as e:
        logger.warning(f"Automation: Zustand laden fehlgeschlagen: {e}")


def _save_state():
    try:
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(_state, f)
    except Exception as e:
        logger.warning(f"Automation: Zustand speichern fehlgeschlagen: {e}")


def _get_latest_lux():
    """Neuesten Lux-Wert direkt aus der DB lesen."""
    try:
        with get_db() as conn:
            row = conn.execute(
                "SELECT lux FROM sensor_readings "
                "WHERE lux IS NOT NULL ORDER BY timestamp DESC LIMIT 1"
            ).fetchone()
        if row and row["lux"] is not None:
            return float(row["lux"])
    except Exception as e:
        logger.warning(f"Automation: Lux-Abfrage fehlgeschlagen: {e}")
    return None


def _schalte_alle(on: bool):
    """Alle realen Lampen schalten."""
    for entity in LICHT_MAP.values():
        try:
            ha_client.set_switch(entity, on=on)
        except Exception as e:
            logger.warning(f"Automation: Schalten {entity} fehlgeschlagen: {e}")


def _automation_loop():
    """Hintergrund-Task: prueft Lux, erkennt Flanken, schaltet bei Uebergang."""
    global _helligkeit, _letzter_lux
    logger.info("Automation: Hintergrund-Task gestartet")
    while True:
        try:
            lux = _get_latest_lux()
            _letzter_lux = lux

            if lux is not None:
                an_grenze = _state["schwelle"]
                aus_grenze = _state["schwelle"] + HYSTERESE

                # Neuen Helligkeits-Zustand mit Hysterese bestimmen
                neuer_zustand = _helligkeit
                if lux < an_grenze:
                    neuer_zustand = "dunkel"
                elif lux > aus_grenze:
                    neuer_zustand = "hell"
                # dazwischen: Zustand bleibt unveraendert

                # Flanke erkennen (nur wenn sich der Zustand aendert)
                if neuer_zustand != _helligkeit:
                    flanke = _helligkeit is not None  # erste Messung = keine Flanke
                    alt = _helligkeit
                    _helligkeit = neuer_zustand

                    if flanke and _state["modus"] == "auto":
                        if neuer_zustand == "dunkel":
                            logger.info(f"Automation: Flanke hell->dunkel (lux={lux}) -> Licht AN")
                            _schalte_alle(True)
                        elif neuer_zustand == "hell":
                            logger.info(f"Automation: Flanke dunkel->hell (lux={lux}) -> Licht AUS")
                            _schalte_alle(False)
                    elif not flanke:
                        logger.info(f"Automation: Start-Zustand = {neuer_zustand} (lux={lux})")
        except Exception as e:
            logger.warning(f"Automation: Loop-Fehler: {e}")

        time.sleep(CHECK_INTERVAL_S)


def start_automation():
    """Wird beim App-Start aufgerufen (aus main.py lifespan)."""
    _load_state()
    t = threading.Thread(target=_automation_loop, daemon=True)
    t.start()


# ============================================================
# Endpunkte
# ============================================================
@router.get("/status")
def status():
    """Aktueller Automations-Status."""
    return {
        "modus": _state["modus"],
        "schwelle": _state["schwelle"],
        "hysterese": HYSTERESE,
        "an_grenze": _state["schwelle"],
        "aus_grenze": _state["schwelle"] + HYSTERESE,
        "aktueller_lux": _letzter_lux,
        "zustand": _helligkeit,
    }


@router.post("/modus/{modus}")
def set_modus(modus: str):
    """Modus auf 'auto' oder 'manuell' setzen."""
    if modus not in ("auto", "manuell"):
        raise HTTPException(400, "modus muss 'auto' oder 'manuell' sein")
    _state["modus"] = modus
    _save_state()
    logger.info(f"Automation: Modus = {modus}")
    return {"modus": modus}


@router.post("/schwelle/{wert}")
def set_schwelle(wert: int):
    """Lux-Schwelle setzen (AN-Grenze; AUS-Grenze = wert + Hysterese)."""
    if wert < SCHWELLE_MIN or wert > SCHWELLE_MAX:
        raise HTTPException(400, f"schwelle muss zwischen {SCHWELLE_MIN} und {SCHWELLE_MAX} liegen")
    _state["schwelle"] = wert
    _save_state()
    logger.info(f"Automation: Schwelle = {wert}")
    return {"schwelle": wert, "an_grenze": wert, "aus_grenze": wert + HYSTERESE}