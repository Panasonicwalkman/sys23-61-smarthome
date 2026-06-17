"""
Telegram-Benachrichtigung fuer SYS23-61 (W-ALA-02).
Sendet Alarm-/Entwarnungs-Nachrichten an einen Telegram-Chat.
Token + Chat-ID kommen aus der .env (nicht im Code).
"""
import os
from pathlib import Path
import logging
import requests
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent.parent / ".env")

logger = logging.getLogger("sys23-61")

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")


def telegram_aktiv() -> bool:
    """True, wenn Token und Chat-ID gesetzt sind."""
    return bool(TELEGRAM_TOKEN and TELEGRAM_CHAT_ID)


def sende_telegram(text: str, timeout: float = 10.0) -> bool:
    """
    Sendet eine Nachricht an den konfigurierten Telegram-Chat.
    Gibt True bei Erfolg zurueck, False bei Fehler/fehlender Konfig.
    """
    if not telegram_aktiv():
        logger.warning("Telegram nicht konfiguriert (Token/Chat-ID fehlt)")
        return False
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    try:
        resp = requests.post(
            url,
            data={"chat_id": TELEGRAM_CHAT_ID, "text": text},
            timeout=timeout,
        )
        resp.raise_for_status()
        logger.info(f"Telegram gesendet: {text}")
        return True
    except Exception as e:
        logger.error(f"Telegram-Fehler: {e}")
        return False