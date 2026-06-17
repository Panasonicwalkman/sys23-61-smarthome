"""
Sensor-Endpoints: POST von Arduinos (auth), GET für HMI/PWA (offen).
"""
import logging
from fastapi import APIRouter, HTTPException, Depends
from typing import List

from app.models import SensorReadingIn, SensorReadingOut
from app.database import get_db
from app.auth import verify_api_key

logger = logging.getLogger("sys23-61")

router = APIRouter(prefix="/api/sensors", tags=["Sensoren"])


@router.post(
    "/readings",
    response_model=SensorReadingOut,
    status_code=201,
    dependencies=[Depends(verify_api_key)],
)
async def create_reading(reading: SensorReadingIn):
    """Neuen Sensor-Messwert speichern (API-Key erforderlich)."""
    with get_db() as conn:
        cursor = conn.execute(
            """
            INSERT INTO sensor_readings
            (node_id, sensor_type, lux, co2, temperature, humidity)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (reading.node_id, reading.sensor_type, reading.lux,
             reading.co2, reading.temperature, reading.humidity),
        )
        reading_id = cursor.lastrowid

        conn.execute(
            """
            INSERT INTO sensor_nodes (node_id, sensor_type, last_seen)
            VALUES (?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(node_id) DO UPDATE SET
                last_seen = CURRENT_TIMESTAMP,
                sensor_type = excluded.sensor_type
            """,
            (reading.node_id, reading.sensor_type),
        )
        conn.commit()

        row = conn.execute(
            "SELECT * FROM sensor_readings WHERE id = ?", (reading_id,)
        ).fetchone()

        logger.info(f"Reading saved: node={reading.node_id}, type={reading.sensor_type}, id={reading_id}")
        return dict(row)


@router.get("/readings/latest", response_model=List[SensorReadingOut])
async def latest_readings(limit: int = 10):
    """Die neuesten Messwerte zurückgeben."""
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM sensor_readings ORDER BY timestamp DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(row) for row in rows]


@router.get("/verlauf")
async def verlauf(sensor_type: str, stunden: int = 24, max_punkte: int = 500):
    """
    Zeitreihe einer Messgroesse ueber die letzten N Stunden (W-API-05).
    sensor_type: "lux" | "co2" | "temperature" | "humidity"
    stunden: Zeitfenster rueckwaerts (1..720 = bis 30 Tage)
    max_punkte: Begrenzung der zurueckgegebenen Datenpunkte (Downsampling)
    """
    FELDER = {"lux", "co2", "temperature", "humidity"}
    if sensor_type not in FELDER:
        raise HTTPException(400, f"sensor_type muss eines sein von {sorted(FELDER)}")
    if stunden < 1 or stunden > 720:
        raise HTTPException(400, "stunden muss zwischen 1 und 720 liegen")

    with get_db() as conn:
        rows = conn.execute(
            f"""
            SELECT timestamp, {sensor_type} AS wert
            FROM sensor_readings
            WHERE {sensor_type} IS NOT NULL
              AND timestamp >= datetime('now', ?)
            ORDER BY timestamp ASC
            """,
            (f"-{stunden} hours",),
        ).fetchall()

    daten = [{"timestamp": r["timestamp"], "wert": r["wert"]} for r in rows]

    n = len(daten)
    if n > max_punkte and max_punkte > 0:
        schritt = n / max_punkte
        daten = [daten[int(i * schritt)] for i in range(max_punkte)]

    return {
        "sensor_type": sensor_type,
        "stunden": stunden,
        "anzahl": len(daten),
        "daten": daten,
    }


@router.get("/readings/{node_id}", response_model=List[SensorReadingOut])
async def readings_by_node(node_id: str, limit: int = 100):
    """Messwerte eines bestimmten Sensorknotens."""
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM sensor_readings WHERE node_id = ? ORDER BY timestamp DESC LIMIT ?",
            (node_id, limit),
        ).fetchall()
        if not rows:
            raise HTTPException(status_code=404, detail=f"Keine Daten für Node '{node_id}'")
        return [dict(row) for row in rows]


@router.get("/nodes")
async def list_nodes():
    """Liste aller registrierten Sensorknoten."""
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM sensor_nodes ORDER BY last_seen DESC"
        ).fetchall()
        return [dict(row) for row in rows]