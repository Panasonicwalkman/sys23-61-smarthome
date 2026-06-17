"""
Alarm-Ueberwachung fuer SYS23-61 (W-ALA-02).
Prueft zyklisch:
- sensor-01 offline (kein Signal > OFFLINE_S)
- sensor-02 offline (kein Signal > OFFLINE_S)
- CO2 ueber Grenzwert
Bei Eintreten -> Telegram-Nachricht (entprellt, kein Spam).
Bei Normalisierung -> optionale Entwarnung.

NEU: Alarm-Status wird persistent in einer Datei gespeichert, damit nach
einem Neustart des Dienstes/Pi kein erneutes Senden (Spam) erfolgt.
"""
import asyncio
import json
import logging
from datetime import datetime
from pathlib import Path

from app.database import get_db
from app.telegram_client import sende_telegram, telegram_aktiv

logger = logging.getLogger("sys23-61")

# Konfiguration
CHECK_INTERVAL_S = 60          # alle 60s pruefen
OFFLINE_S = 300                # Sensor offline nach 5 Min
CO2_GRENZE = 1200             # ppm, ab hier Warnung
SENSOREN = ["sensor-01", "sensor-02"]

# Persistente Statusdatei (neben der Automation-Statusdatei in app/)
STATUS_PATH = Path(__file__).parent / "alarm_state.json"

# Alarm-Zustaende (fuer Entprellung): True = aktuell im Alarm, schon gemeldet
_alarm_status = {
    "sensor-01": False,
    "sensor-02": False,
    "co2": False,
}


def _status_laden():
    """Persistenten Alarm-Status beim Start laden (verhindert Spam nach Neustart)."""
    global _alarm_status
    try:
        if STATUS_PATH.exists():
            with open(STATUS_PATH, "r", encoding="utf-8") as f:
                gespeichert = json.load(f)
            for key in _alarm_status:
                if key in gespeichert:
                    _alarm_status[key] = bool(gespeichert[key])
            logger.info(f"Alarm-Status geladen: {_alarm_status}")
    except Exception as e:
        logger.error(f"Alarm-Status laden fehlgeschlagen: {e}")


def _status_speichern():
    """Aktuellen Alarm-Status persistent ablegen."""
    try:
        with open(STATUS_PATH, "w", encoding="utf-8") as f:
            json.dump(_alarm_status, f)
    except Exception as e:
        logger.error(f"Alarm-Status speichern fehlgeschlagen: {e}")


def _letzter_co2():
    """Neuester CO2-Wert aus der DB (oder None)."""
    with get_db() as conn:
        row = conn.execute(
            """
            SELECT co2 FROM sensor_readings
            WHERE co2 IS NOT NULL
            ORDER BY timestamp DESC LIMIT 1
            """
        ).fetchone()
    return row["co2"] if row else None


def _sensor_alter_s(node_id):
    """Alter der letzten Messung eines Sensors in Sekunden (oder None)."""
    with get_db() as conn:
        row = conn.execute(
            """
            SELECT timestamp FROM sensor_readings
            WHERE node_id = ?
            ORDER BY timestamp DESC LIMIT 1
            """,
            (node_id,),
        ).fetchone()
    if not row:
        return None
    ts = datetime.fromisoformat(row["timestamp"])
    return (datetime.utcnow() - ts).total_seconds()


def _pruefe_einmal():
    """Ein Pruefdurchlauf: Alarme erkennen und ggf. melden."""
    geaendert = False

    # --- Sensoren offline ---
    for node in SENSOREN:
        alter = _sensor_alter_s(node)
        offline = (alter is not None and alter > OFFLINE_S)
        if offline and not _alarm_status[node]:
            sende_telegram(f"\u26A0 SYS23-61: {node} offline (kein Signal seit > 5 Min)")
            _alarm_status[node] = True
            geaendert = True
        elif not offline and _alarm_status[node]:
            sende_telegram(f"\u2705 SYS23-61: {node} wieder online")
            _alarm_status[node] = False
            geaendert = True

    # --- CO2 zu hoch ---
    co2 = _letzter_co2()
    if co2 is not None:
        hoch = (co2 > CO2_GRENZE)
        if hoch and not _alarm_status["co2"]:
            sende_telegram(f"\u26A0 SYS23-61: CO2 zu hoch ({int(co2)} ppm)")
            _alarm_status["co2"] = True
            geaendert = True
        elif not hoch and _alarm_status["co2"]:
            sende_telegram(f"\u2705 SYS23-61: CO2 wieder normal ({int(co2)} ppm)")
            _alarm_status["co2"] = False
            geaendert = True

    # Nur bei Statuswechsel speichern (schont die SD-Karte)
    if geaendert:
        _status_speichern()


async def _alarm_loop():
    logger.info("Alarm-Monitor (Telegram) gestartet")
    while True:
        try:
            _pruefe_einmal()
        except Exception as e:
            logger.error(f"Alarm-Monitor Fehler: {e}")
        await asyncio.sleep(CHECK_INTERVAL_S)


def start_alarm_monitor():
    """Startet die Alarm-Ueberwachung als Hintergrund-Task (im lifespan aufrufen)."""
    if not telegram_aktiv():
        logger.warning("Alarm-Monitor: Telegram nicht konfiguriert - Monitor startet nicht")
        return
    _status_laden()
    asyncio.create_task(_alarm_loop())