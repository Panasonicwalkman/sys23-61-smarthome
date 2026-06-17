# SYS23-61 – Lokales modulares Smart-Home-System

Diplomarbeit HF Systemtechnik (Automation), Phase II.
Ein lokal betriebenes, modulares Smart-Home-System auf Basis eines Raspberry Pi 5,
zweier Arduino-Sensorknoten und eines unabhängigen ESP32-S3-Watchdogs – ohne
Abhängigkeit von Cloud-Diensten für den Kernbetrieb.

## Überblick

Das System erfasst Umgebungsdaten (Helligkeit, CO₂, Temperatur, Luftfeuchte),
speichert sie lokal, steuert Aktoren (Licht, Storen) und benachrichtigt bei
Störungen per Telegram. Bedient wird es über ein lokales Touch-HMI sowie eine
Progressive Web App.

## Architektur

| Komponente | Hardware | Funktion |
|---|---|---|
| Server | Raspberry Pi 5 (16 GB) | FastAPI-Backend, SQLite, Home Assistant (Docker) |
| Sensorknoten 1 | Arduino UNO R4 WiFi + BH1750 | Helligkeitsmessung (Lux) |
| Sensorknoten 2 | Arduino UNO R4 WiFi + SCD30 | CO₂, Temperatur, Luftfeuchte |
| HMI | Raspberry Pi Zero 2 W + 7″-Touch | lokale Bedienoberfläche (Tkinter) |
| Watchdog | ESP32-S3 | unabhängige Überwachung der Server-Erreichbarkeit |

## Verzeichnisstruktur

```
backend/      FastAPI-Backend (Python): API, Datenbank, Alarmierung, HA-Anbindung
firmware/     Mikrocontroller-Code
  sensor-01-licht/    Arduino-Firmware BH1750 (Helligkeit)
  sensor-02-luft/     Arduino-Firmware SCD30 (CO₂/Temp/Feuchte)
  watchdog-esp32s3/   ESP32-S3-Watchdog
frontend/     Progressive Web App (HTML/CSS/JS)
```

## Technologie-Stack

- **Backend:** Python, FastAPI, SQLite (WAL-Modus), Uvicorn (systemd-Dienst)
- **Sensorik:** Arduino (C++), I²C, HTTP-POST mit API-Key-Authentifizierung
- **Smart-Home:** Home Assistant (Docker), Shelly-Aktoren
- **Benachrichtigung:** Telegram-Bot-API
- **Fernzugriff:** Tailscale (optional)
- **Überwachung:** Netdata, eigener ESP32-S3-Watchdog

## Konfiguration / Secrets

Geheime Werte (WLAN-Zugang, API-Schlüssel, Telegram-Token) sind **nicht** im
Repository enthalten. Pro Komponente existiert eine Vorlage:

- `backend/.env.example` → kopieren nach `backend/.env`
- `firmware/*/arduino_secrets.h.example` bzw. `secrets.h.example` → kopieren und ausfüllen

Die echten Dateien (`.env`, `secrets.h`, `arduino_secrets.h`) sind über `.gitignore`
vom Versionsmanagement ausgeschlossen.

## Backend starten

```bash
cd backend
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # und echte Werte eintragen
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Die interaktive API-Dokumentation ist anschliessend unter `/docs` erreichbar.

---

Autor: Florin Passafaro · HF Systemtechnik · 2026
