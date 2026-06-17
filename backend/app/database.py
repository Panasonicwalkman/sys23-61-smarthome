"""
SQLite-Datenbank-Verwaltung für SYS23-61.
- WAL-Mode für bessere Performance bei parallelen Reads/Writes
- Automatische Tabellen-Erstellung beim Start
"""
import sqlite3
from pathlib import Path
from contextlib import contextmanager
from datetime import datetime

DB_PATH = Path(__file__).parent.parent / "data" / "sys23-61.db"
DB_PATH.parent.mkdir(parents=True, exist_ok=True)


def init_database():
    """Initialisiert die Datenbank mit WAL-Mode und allen Tabellen."""
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA foreign_keys=ON")
        
        conn.execute("""
            CREATE TABLE IF NOT EXISTS sensor_readings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                node_id TEXT NOT NULL,
                sensor_type TEXT NOT NULL,
                lux REAL,
                co2 REAL,
                temperature REAL,
                humidity REAL,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_readings_node_time 
            ON sensor_readings(node_id, timestamp DESC)
        """)
        
        conn.execute("""
            CREATE TABLE IF NOT EXISTS sensor_nodes (
                node_id TEXT PRIMARY KEY,
                sensor_type TEXT NOT NULL,
                location TEXT,
                first_seen DATETIME DEFAULT CURRENT_TIMESTAMP,
                last_seen DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        conn.commit()


@contextmanager
def get_db():
    """Context Manager für DB-Verbindungen mit automatischem Cleanup."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()
