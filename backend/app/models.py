"""
Pydantic-Modelle für die SYS23-61 API.
Definieren die Struktur der eingehenden und ausgehenden Daten.
"""
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field


class SensorReadingIn(BaseModel):
    """Eingabe-Modell: Was ein Arduino-Sensorknoten POST'et."""
    node_id: str = Field(..., description="Eindeutige ID des Sensorknotens, z.B. 'sensor-01'")
    sensor_type: str = Field(..., description="Art des Sensors: 'bh1750', 'scd30'")
    
    # Optionale Mess-Felder (je nach Sensor unterschiedlich gefüllt)
    lux: Optional[float] = Field(None, description="Lichtstärke in Lux (BH1750)")
    co2: Optional[float] = Field(None, description="CO2 in ppm (SCD30)")
    temperature: Optional[float] = Field(None, description="Temperatur in °C (SCD30)")
    humidity: Optional[float] = Field(None, description="Luftfeuchtigkeit in %RH (SCD30)")
    
    class Config:
        json_schema_extra = {
            "example": {
                "node_id": "sensor-01",
                "sensor_type": "bh1750",
                "lux": 423.5
            }
        }


class SensorReadingOut(BaseModel):
    """Ausgabe-Modell: Was die API zurückgibt."""
    id: int
    node_id: str
    sensor_type: str
    lux: Optional[float] = None
    co2: Optional[float] = None
    temperature: Optional[float] = None
    humidity: Optional[float] = None
    timestamp: datetime


class APIStatus(BaseModel):
    """Status-Modell für den Root-Endpoint."""
    system: str
    status: str
    timestamp: datetime
    version: str
