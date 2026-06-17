import os
from pathlib import Path
import requests
from dotenv import load_dotenv
load_dotenv(Path(__file__).parent.parent / ".env")
HA_URL = os.getenv("HA_URL", "http://192.168.1.33:8123")
HA_TOKEN = os.getenv("HA_TOKEN")


def set_switch(entity_id: str, on: bool, timeout: float = 5.0):
    service = "turn_on" if on else "turn_off"
    url = f"{HA_URL}/api/services/switch/{service}"
    headers = {"Authorization": f"Bearer {HA_TOKEN}", "Content-Type": "application/json"}
    resp = requests.post(url, headers=headers, json={"entity_id": entity_id}, timeout=timeout)
    resp.raise_for_status()
    return resp.json()


def set_cover(entity_id: str, service: str, timeout: float = 5.0):
    """Cover-Dienst aufrufen: open_cover / close_cover / stop_cover."""
    url = f"{HA_URL}/api/services/cover/{service}"
    headers = {"Authorization": f"Bearer {HA_TOKEN}", "Content-Type": "application/json"}
    resp = requests.post(url, headers=headers, json={"entity_id": entity_id}, timeout=timeout)
    resp.raise_for_status()
    return resp.json()