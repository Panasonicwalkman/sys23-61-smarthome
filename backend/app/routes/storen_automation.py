"""
SYS23-61 Storen-Automation (M-AUT-02)
Autor: Florin - Diplomarbeit HFSH 2026

Automatische Rollladensteuerung mit drei Modi:
- "manuell": Automation greift nicht (nur Handbedienung ueber PWA/HMI)
- "zeit":    feste Uhrzeiten fuer Hoch-/Runterfahren (optional Sonnenzeiten)
- "lux":     helligkeitsbasiert mit Hysterese, analog zur Lichtsteuerung
             (dunkel -> Storen runter, hell -> Storen hoch)

Aufbau bewusst identisch zur Lichtautomation (automation.py):
Hintergrund-Thread, Flankenerkennung, Hysterese, reboot-fester JSON-Zustand,
manueller Vorrang. Geschaltet werden die Storen ueber dieselbe STOREN_MAP
wie die manuelle Steuerung (routes/storen.py).
"""
import json
import logging
import os
import threading
import time
from datetime import datetime, time as dtime
from pathlib import Path

import requests
from dotenv import load_dotenv
from fastapi import APIRouter, HTTPException

from app import ha_client
from app.database import get_db
from app.routes.storen import STOREN_MAP, AKTION_SERVICE

# HA-Zugriff fuer Sonnenzeiten (autark, identisch zu ha_client.py)
load_dotenv(Path(__file__).parent.parent / ".env")
_HA_URL = os.getenv("HA_URL", "http://192.168.1.33:8123")
_HA_TOKEN = os.getenv("HA_TOKEN")

logger = logging.getLogger("sys23-61")

router = APIRouter(prefix="/api/storen-automation", tags=["Storen-Automation"])

# ============================================================
# Konfiguration
# ============================================================
HYSTERESE = 40           # Abstand AN-/AUS-Grenze (lx) - analog Licht
CHECK_INTERVAL_S = 30    # Pruefintervall (Storen seltener als Licht)
SCHWELLE_MIN = 10
SCHWELLE_MAX = 1000

# Welche Storen die Automation steuert (Nummern aus STOREN_MAP).
# Standard: nur der reale Storen 1. Erweiterbar auf [1, 2, 3].
GESTEUERTE_STOREN = [1]

STATE_FILE = Path(__file__).parent.parent / "storen_automation_state.json"

# ============================================================
# Zustand (reboot-fest)
# ============================================================
_state = {
    "modus": "manuell",        # "manuell" | "zeit" | "lux"
    "schwelle": 60,            # lx (AN-Grenze fuer Lux-Modus)
    "zeit_hoch": "07:30",      # HH:MM - Storen hoch
    "zeit_runter": "21:00",    # HH:MM - Storen runter
    "sonnenzeiten": False,     # True = Sonnenauf-/untergang statt fixe Zeit
}

# interner Lauf-Zustand
_helligkeit = None        # "hell" | "dunkel" | None (fuer Lux-Flanke)
_letzter_lux = None
_letzte_zeit_aktion = None  # "hoch"/"runter" - verhindert Mehrfachausloesung pro Tag
_sonnen_cache = {"datum": None, "auf": None, "unter": None}


def _load_state():
    global _state
    try:
        if STATE_FILE.exists():
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                for k in _state:
                    if k in data:
                        _state[k] = data[k]
                _state["schwelle"] = int(_state["schwelle"])
                logger.info(f"Storen-Automation: Zustand geladen ({_state})")
    except Exception as e:
        logger.warning(f"Storen-Automation: Zustand laden fehlgeschlagen: {e}")


def _save_state():
    try:
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(_state, f)
    except Exception as e:
        logger.warning(f"Storen-Automation: Zustand speichern fehlgeschlagen: {e}")


def _get_latest_lux():
    try:
        with get_db() as conn:
            row = conn.execute(
                "SELECT lux FROM sensor_readings "
                "WHERE lux IS NOT NULL ORDER BY timestamp DESC LIMIT 1"
            ).fetchone()
        if row and row["lux"] is not None:
            return float(row["lux"])
    except Exception as e:
        logger.warning(f"Storen-Automation: Lux-Abfrage fehlgeschlagen: {e}")
    return None


def _fahre_storen(aktion: str):
    """aktion = 'hoch' | 'runter' - alle gesteuerten Storen fahren."""
    service = AKTION_SERVICE.get(aktion)
    if service is None:
        return
    for nummer in GESTEUERTE_STOREN:
        entity = STOREN_MAP.get(nummer)
        if not entity:
            continue
        try:
            ha_client.set_cover(entity, service)
            logger.info(f"Storen-Automation: Storen {nummer} ({entity}) -> {aktion}")
        except Exception as e:
            logger.warning(f"Storen-Automation: {entity} {aktion} fehlgeschlagen: {e}")


def _parse_hhmm(s):
    try:
        h, m = s.split(":")
        return dtime(int(h), int(m))
    except Exception:
        return None


def _hole_sonnenzeiten():
    """Sonnenauf-/untergang fuer Schaffhausen aus der HA-Integration (sun)."""
    global _sonnen_cache
    heute = datetime.now().date().isoformat()
    if _sonnen_cache["datum"] == heute and _sonnen_cache["auf"]:
        return _sonnen_cache["auf"], _sonnen_cache["unter"]
    try:
        # Home Assistant hat eine eingebaute 'sun'-Entitaet mit den Zeiten.
        url = f"{_HA_URL}/api/states/sun.sun"
        headers = {"Authorization": f"Bearer {_HA_TOKEN}"}
        resp = requests.get(url, headers=headers, timeout=5)
        resp.raise_for_status()
        attrs = resp.json().get("attributes", {})
        auf_iso = attrs.get("next_rising")
        unter_iso = attrs.get("next_setting")
        auf = datetime.fromisoformat(auf_iso.replace("Z", "+00:00")).astimezone().time() if auf_iso else None
        unter = datetime.fromisoformat(unter_iso.replace("Z", "+00:00")).astimezone().time() if unter_iso else None
        if auf and unter:
            _sonnen_cache = {"datum": heute, "auf": auf, "unter": unter}
            return auf, unter
    except Exception as e:
        logger.warning(f"Storen-Automation: Sonnenzeiten nicht verfuegbar: {e}")
    return None, None


def _ist_zeit_erreicht(jetzt, ziel, fenster_min=2):
    """True, wenn 'jetzt' im Fenster [ziel, ziel+fenster_min) liegt."""
    jetzt_min = jetzt.hour * 60 + jetzt.minute
    ziel_min = ziel.hour * 60 + ziel.minute
    return ziel_min <= jetzt_min < ziel_min + fenster_min


def _automation_loop():
    global _helligkeit, _letzter_lux, _letzte_zeit_aktion
    logger.info("Storen-Automation: Hintergrund-Task gestartet")
    while True:
        try:
            modus = _state["modus"]

            if modus == "lux":
                lux = _get_latest_lux()
                _letzter_lux = lux
                if lux is not None:
                    an_grenze = _state["schwelle"]
                    aus_grenze = _state["schwelle"] + HYSTERESE
                    neuer = _helligkeit
                    if lux < an_grenze:
                        neuer = "dunkel"
                    elif lux > aus_grenze:
                        neuer = "hell"
                    if neuer != _helligkeit:
                        flanke = _helligkeit is not None
                        _helligkeit = neuer
                        if flanke:
                            if neuer == "dunkel":
                                logger.info(f"Storen-Automation: Flanke hell->dunkel (lux={lux}) -> RUNTER")
                                _fahre_storen("runter")
                            elif neuer == "hell":
                                logger.info(f"Storen-Automation: Flanke dunkel->hell (lux={lux}) -> HOCH")
                                _fahre_storen("hoch")
                        else:
                            logger.info(f"Storen-Automation: Start-Zustand = {neuer} (lux={lux})")

            elif modus == "zeit":
                jetzt = datetime.now().time()
                heute = datetime.now().date().isoformat()
                # Gefahren wird IMMER nach den selbst eingestellten Zeiten.
                # Die Sonnenzeiten dienen nur der Anzeige (siehe /status).
                t_hoch = _parse_hhmm(_state["zeit_hoch"])
                t_runter = _parse_hhmm(_state["zeit_runter"])

                if t_hoch and t_runter:
                    marker = f"{heute}"
                    if getattr(_automation_loop, "_tag", None) != marker:
                        _automation_loop._tag = marker
                        _letzte_zeit_aktion = None

                    if _ist_zeit_erreicht(jetzt, t_hoch) and _letzte_zeit_aktion != "hoch":
                        logger.info(f"Storen-Automation: Zeit {t_hoch} -> HOCH")
                        _fahre_storen("hoch")
                        _letzte_zeit_aktion = "hoch"
                    elif _ist_zeit_erreicht(jetzt, t_runter) and _letzte_zeit_aktion != "runter":
                        logger.info(f"Storen-Automation: Zeit {t_runter} -> RUNTER")
                        _fahre_storen("runter")
                        _letzte_zeit_aktion = "runter"

            # modus == "manuell": nichts tun
        except Exception as e:
            logger.warning(f"Storen-Automation: Loop-Fehler: {e}")

        time.sleep(CHECK_INTERVAL_S)


def start_storen_automation():
    """Aus main.py lifespan aufrufen."""
    _load_state()
    t = threading.Thread(target=_automation_loop, daemon=True)
    t.start()


# ============================================================
# Endpunkte
# ============================================================
@router.get("/status")
def status():
    a, u = _hole_sonnenzeiten()
    sonnen_auf = a.strftime("%H:%M") if a else None
    sonnen_unter = u.strftime("%H:%M") if u else None
    return {
        "modus": _state["modus"],
        "schwelle": _state["schwelle"],
        "zeit_hoch": _state["zeit_hoch"],
        "zeit_runter": _state["zeit_runter"],
        "sonnenzeiten": _state["sonnenzeiten"],
        "sonnenaufgang": sonnen_auf,
        "sonnenuntergang": sonnen_unter,
        "aktueller_lux": _letzter_lux,
        "gesteuerte_storen": GESTEUERTE_STOREN,
    }


@router.post("/modus/{modus}")
def set_modus(modus: str):
    if modus not in ("manuell", "zeit", "lux"):
        raise HTTPException(400, "modus muss 'manuell', 'zeit' oder 'lux' sein")
    _state["modus"] = modus
    _save_state()
    logger.info(f"Storen-Automation: Modus = {modus}")
    return {"modus": modus}


@router.post("/schwelle/{wert}")
def set_schwelle(wert: int):
    if wert < SCHWELLE_MIN or wert > SCHWELLE_MAX:
        raise HTTPException(400, f"schwelle muss zwischen {SCHWELLE_MIN} und {SCHWELLE_MAX} liegen")
    _state["schwelle"] = wert
    _save_state()
    return {"schwelle": wert}


@router.post("/zeiten")
def set_zeiten(hoch: str, runter: str):
    """Feste Zeiten setzen, Format HH:MM."""
    if not _parse_hhmm(hoch) or not _parse_hhmm(runter):
        raise HTTPException(400, "Zeiten im Format HH:MM angeben")
    _state["zeit_hoch"] = hoch
    _state["zeit_runter"] = runter
    _save_state()
    return {"zeit_hoch": hoch, "zeit_runter": runter}


@router.post("/sonnenzeiten/{aktiv}")
def set_sonnenzeiten(aktiv: bool):
    """Sonnenauf-/untergang statt fixe Zeiten verwenden."""
    _state["sonnenzeiten"] = bool(aktiv)
    _save_state()
    return {"sonnenzeiten": _state["sonnenzeiten"]}