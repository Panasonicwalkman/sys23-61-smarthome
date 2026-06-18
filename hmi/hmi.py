#!/usr/bin/env python3
"""
SYS23-61 HMI-App - Multi-Screen Smart-Home Interface
Autor: Florin - Diplomarbeit HFSH 2026

Screens:
- Daten:    Live-Sensor-Werte (CO2, Temp, Hum, Lux) + Aussenwetter/Sonne
- Storen:   Rollladen-Steuerung (Wohnzimmer, Terrasse Klein, Terrasse Gross)
- Licht 1:  Gang, Kueche (gross) + Herd, Stehlampe, Esstisch, Sofa (klein)
- Licht 2:  Schlafzimmer, Buero (gross) + Badezimmer, Reduit, Terrasse (klein)
- Zitat:    Taegliches Zitat (ZenQuotes API)
- Auto:     Licht-Automatik (Modus, Schwelle, Status)
- Verlauf:  Zeitreihen-Diagramm (CO2/Temp/Feuchte/Licht; 6h/24h/7 Tage)

Alarm: roter Warnbalken oben bei Sensorausfall (kein Signal > 5 Min) oder
       API-Ausfall. Stabil/entprellt - kein Flackern.
"""

import tkinter as tk
import tkinter.font as tkfont
import requests
from datetime import datetime
import threading
import sys

# ============================================================
# KONFIGURATION
# ============================================================

API_BASE_URL = "http://192.168.1.33:8000"
STOREN_AUTO_STATUS_URL = API_BASE_URL + "/api/storen-automation/status"
STOREN_AUTO_MODUS_URL = API_BASE_URL + "/api/storen-automation/modus/"
STOREN_AUTO_SCHWELLE_URL = API_BASE_URL + "/api/storen-automation/schwelle/"
UPDATE_INTERVAL_MS = 5000
ALARM_OFFLINE_S = 300  # Sensor gilt als offline (Alarm) nach 5 Minuten

# Wetter (Open-Meteo, kein API-Key noetig)
WEATHER_LAT = 47.70
WEATHER_LON = 8.63
WEATHER_URL = ("https://api.open-meteo.com/v1/forecast"
               "?latitude=%s&longitude=%s"
               "&current=temperature_2m,weather_code"
               "&daily=sunrise,sunset&timezone=auto") % (WEATHER_LAT, WEATHER_LON)
WEATHER_INTERVAL_MS = 900000  # 15 Minuten

# Zitat (ZenQuotes, kein API-Key noetig)
QUOTE_URL = "https://zenquotes.io/api/quotes"
QUOTE_ROTATE_MS = 30000  # alle 30s naechstes Zitat aus lokaler Liste

# Automation (Backend-Endpunkte)
AUTO_STATUS_URL = API_BASE_URL + "/api/automation/status"
AUTO_MODUS_URL = API_BASE_URL + "/api/automation/modus/"
AUTO_SCHWELLE_URL = API_BASE_URL + "/api/automation/schwelle/"
AUTO_POLL_MS = 3000  # Status alle 3s abfragen
SCHWELLE_STEP = 10   # +/- Schrittweite

# Storen (Backend-Endpunkt) - Mapping HMI-Key -> Storennummer
STOREN_URL = API_BASE_URL + "/api/storen/"
STOREN_NUMMER = {"wz": 1, "ter_kl": 2, "ter_gr": 3}
STOREN_AKTION = {"up": "hoch", "stop": "stop", "down": "runter"}

# Verlauf (Backend-Endpunkt) - Zeitreihen-Diagramm
VERLAUF_URL = API_BASE_URL + "/api/sensors/verlauf"
VERLAUF_POLL_MS = 30000  # alle 30s aktualisieren
# Messgroessen: key -> (Anzeigename, Einheit, Farbe)
VERLAUF_MESS = [
    ("co2",         "CO2",   "ppm", "#58a6ff"),
    ("temperature", "Temp",  "C",   "#ff7b72"),
    ("humidity",    "Feuchte", "%",  "#79c0ff"),
    ("lux",         "Licht", "lx",  "#f0883e"),
]
# Zeitfenster: (Label, Stunden)
VERLAUF_FENSTER = [("6h", 6), ("24h", 24), ("7 Tage", 168)]

# WMO-Wettercode -> Text
WMO_TEXT = {
    0: "Klar", 1: "Heiter", 2: "Bewoelkt", 3: "Bedeckt",
    45: "Nebel", 48: "Nebel",
    51: "Niesel", 53: "Niesel", 55: "Niesel",
    56: "Niesel", 57: "Niesel",
    61: "Regen", 63: "Regen", 65: "Regen stark",
    66: "Regen", 67: "Regen",
    71: "Schnee", 73: "Schnee", 75: "Schnee stark",
    77: "Schnee",
    80: "Schauer", 81: "Schauer", 82: "Schauer stark",
    85: "Schnee", 86: "Schnee",
    95: "Gewitter", 96: "Gewitter", 99: "Gewitter",
}

# Farben - dunkles Theme
COLOR_BG = "#0f1419"
COLOR_CARD = "#1a2332"
COLOR_CARD_ACTIVE = "#243044"
COLOR_TEXT = "#e6edf3"
COLOR_LABEL = "#7d8590"
COLOR_OK = "#3fb950"
COLOR_WARN = "#d29922"
COLOR_ERR = "#f85149"
COLOR_ACCENT = "#16c79a"
COLOR_NAV_BG = "#0a0e13"
COLOR_NAV_ACTIVE = "#16c79a"
COLOR_NAV_INACTIVE = "#7d8590"

# Licht-spezifische Farben
COLOR_LIGHT_OFF_BG = "#1a2332"
COLOR_LIGHT_OFF_FG = "#7d8590"
COLOR_LIGHT_ON_BG = "#f0b429"   # Licht-an-Gelb
COLOR_LIGHT_ON_FG = "#1a1a1a"

# Sensor-spezifische Farben
COLOR_CO2 = "#58a6ff"
COLOR_TEMP = "#ff7b72"
COLOR_HUM = "#79c0ff"
COLOR_LUX = "#f0883e"
COLOR_SUN = "#f0b429"
COLOR_AUTO = "#16c79a"
COLOR_ALARM_BG = "#8b1a1a"
COLOR_ALARM_FG = "#ffffff"

# Unicode-Zeichen
ARROW_UP = "\u25B2"
ARROW_DOWN = "\u25BC"
SQUARE = "\u25A0"
BULB = "\U0001F4A1"


# ============================================================
# BASIS-SCREEN-KLASSE
# ============================================================

class BaseScreen(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=COLOR_BG)
        self.app = app

    def on_show(self):
        pass

    def on_hide(self):
        pass

    def update_data(self, data):
        pass


# ============================================================
# OVERVIEW-SCREEN
# ============================================================

class OverviewScreen(BaseScreen):
    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.build_ui()

    def build_ui(self):
        for i in range(3):
            self.rowconfigure(i, weight=1)
        for i in range(2):
            self.columnconfigure(i, weight=1)

        self.co2_value, _ = self.app.create_card(self, "CO2", "ppm", COLOR_CO2, 0, 0)
        self.temp_value, _ = self.app.create_card(self, "Temperatur", "C", COLOR_TEMP, 0, 1)
        self.hum_value, _ = self.app.create_card(self, "Luftfeuchtigkeit", "%", COLOR_HUM, 1, 0)
        self.lux_value, _ = self.app.create_card(self, "Helligkeit", "lx", COLOR_LUX, 1, 1)
        # Aussenwetter + Sonne (aus dem Internet)
        self.aussen_value, _ = self.app.create_card(self, "Aussen", "C", COLOR_TEMP, 2, 0)
        self.sonne_value, _ = self.app.create_card(self, "Sonne auf/unter", "", COLOR_SUN, 2, 1)

    def update_data(self, data):
        if data:
            if data.get("scd30"):
                scd = data["scd30"]
                self.co2_value.configure(text=str(int(scd["co2"])) if scd["co2"] else "--")
                self.temp_value.configure(text=("%.1f" % scd["temperature"]) if scd["temperature"] else "--")
                self.hum_value.configure(text=("%.0f" % scd["humidity"]) if scd["humidity"] else "--")

                if scd["co2"]:
                    if scd["co2"] > 1200:
                        color = COLOR_ERR
                    elif scd["co2"] > 800:
                        color = COLOR_WARN
                    else:
                        color = COLOR_OK
                    self.co2_value.configure(fg=color)

            if data.get("bh1750"):
                bh = data["bh1750"]
                self.lux_value.configure(text=("%.0f" % bh["lux"]) if bh["lux"] is not None else "--")

        # Wetter (unabhaengig von Sensordaten)
        self.update_weather_cards()

    def update_weather_cards(self):
        w = self.app.weather
        if not w:
            return
        temp = w.get("temp")
        code = w.get("code")
        if temp is not None:
            txt = WMO_TEXT.get(code, "")
            self.aussen_value.configure(text=("%.1f" % temp))
        sr = w.get("sunrise", "--")
        ss = w.get("sunset", "--")
        # kleinerer Font, da zwei Zeiten reinpassen muessen
        self.sonne_value.configure(text=sr + " / " + ss, font=self.app.font_unit)


# ============================================================
# SHUTTER-SCREEN (Rollladen)
# ============================================================

class ShutterScreen(BaseScreen):
    SHUTTERS = [
        ("Wohnzimmer",     "wz",     True,  False),
        ("Terrasse Klein", "ter_kl", True,  False),
        ("Terrasse Gross", "ter_gr", True,  False),
        ("Alle",           "alle",   False, True),
    ]

    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.positions = {k: 50 for _, k, _, _ in self.SHUTTERS}
        self.directions = {k: "stop" for _, k, _, _ in self.SHUTTERS}
        self.build_ui()

    def build_ui(self):
        for i in range(2):
            self.rowconfigure(i, weight=1)
            self.columnconfigure(i, weight=1)

        self.cards = {}
        for idx, (label, key, is_real, is_group) in enumerate(self.SHUTTERS):
            row, col = idx // 2, idx % 2
            self.cards[key] = self.create_shutter_card(label, key, is_real, is_group, row, col)

    def create_shutter_card(self, label, key, is_real, is_group, row, col):
        card = tk.Frame(self, bg=COLOR_CARD, padx=10, pady=8)
        card.grid(row=row, column=col, padx=5, pady=5, sticky="nsew")

        header = tk.Frame(card, bg=COLOR_CARD)
        header.pack(fill="x", pady=(0, 4))

        tk.Label(
            header, text=label.upper(),
            font=self.app.font_label, fg=COLOR_ACCENT, bg=COLOR_CARD
        ).pack(side="left")

        if not is_real:
            tk.Label(
                header, text=" DEMO ",
                font=("DejaVu Sans", 9, "bold"),
                fg=COLOR_BG, bg=COLOR_WARN, padx=4
            ).pack(side="right")

        btn_frame = tk.Frame(card, bg=COLOR_CARD)
        btn_frame.pack(fill="both", expand=True)

        for i in range(3):
            btn_frame.columnconfigure(i, weight=1)
        btn_frame.rowconfigure(0, weight=1)

        btn_up = tk.Button(
            btn_frame,
            text=ARROW_UP + "\nHOCH",
            font=("DejaVu Sans", 11, "bold"),
            bg=COLOR_OK if is_real else COLOR_CARD_ACTIVE,
            fg=COLOR_TEXT,
            activebackground="#2ea043",
            relief="flat", bd=0,
            command=lambda k=key: self.action(k, "up")
        )
        btn_up.grid(row=0, column=0, padx=2, pady=2, sticky="nsew")

        btn_stop = tk.Button(
            btn_frame,
            text=SQUARE + "\nSTOP",
            font=("DejaVu Sans", 11, "bold"),
            bg=COLOR_WARN if is_real else COLOR_CARD_ACTIVE,
            fg=COLOR_BG if is_real else COLOR_TEXT,
            activebackground="#bf8700",
            relief="flat", bd=0,
            command=lambda k=key: self.action(k, "stop")
        )
        btn_stop.grid(row=0, column=1, padx=2, pady=2, sticky="nsew")

        btn_down = tk.Button(
            btn_frame,
            text=ARROW_DOWN + "\nRUNTER",
            font=("DejaVu Sans", 11, "bold"),
            bg=COLOR_ERR if is_real else COLOR_CARD_ACTIVE,
            fg=COLOR_TEXT,
            activebackground="#da3633",
            relief="flat", bd=0,
            command=lambda k=key: self.action(k, "down")
        )
        btn_down.grid(row=0, column=2, padx=2, pady=2, sticky="nsew")

        status_lbl = tk.Label(
            card, text="Position: 50% | Stop",
            font=("DejaVu Sans", 9),
            fg=COLOR_LABEL, bg=COLOR_CARD, anchor="w"
        )
        status_lbl.pack(fill="x", pady=(4, 0))

        return {
            "card": card,
            "buttons": {"up": btn_up, "stop": btn_stop, "down": btn_down},
            "status": status_lbl,
            "is_real": is_real,
            "is_group": is_group,
            "label": label,
        }

    def set_storen_api(self, nummer, direction):
        aktion = STOREN_AKTION.get(direction, "stop")
        url = STOREN_URL + str(nummer) + "/" + aktion
        def _call():
            try:
                requests.post(url, timeout=5)
            except Exception as e:
                print("Storen-API Fehler:", e)
        threading.Thread(target=_call, daemon=True).start()

    def action(self, key, direction):
        card = self.cards[key]
        is_real = card["is_real"]
        is_group = card["is_group"]

        self.directions[key] = direction

        if is_group:
            for other_key, other_card in self.cards.items():
                if other_card["is_real"] and not other_card["is_group"]:
                    self.directions[other_key] = direction
                    self.update_status_label(other_key)
                    nummer = STOREN_NUMMER.get(other_key)
                    if nummer:
                        self.set_storen_api(nummer, direction)
            self.update_status_label(key)
            print("[GRUPPE] Alle Storen: " + direction)
        else:
            self.update_status_label(key)
            nummer = STOREN_NUMMER.get(key)
            if is_real and nummer:
                self.set_storen_api(nummer, direction)
                print("[REAL] " + card["label"] + ": " + direction)
            else:
                print("[DEMO] " + card["label"] + ": " + direction)

    def update_status_label(self, key):
        card = self.cards[key]
        direction = self.directions[key]
        pos = self.positions[key]

        direction_text = {"up": "Faehrt hoch", "down": "Faehrt runter", "stop": "Stop"}[direction]
        direction_color = {"up": COLOR_OK, "down": COLOR_ERR, "stop": COLOR_LABEL}[direction]

        card["status"].configure(
            text="Position: " + str(pos) + "% | " + direction_text,
            fg=direction_color
        )


# ============================================================
# LIGHT-SCREEN (Basis fuer Licht 1 und Licht 2)
# ============================================================

class LightScreen(BaseScreen):
    """
    Generischer Licht-Screen. Konfiguriert ueber LIGHTS-Liste.
    Format: (label, key, is_big)
    """
    LIGHTS = []
    LIGHT_ENTITY = {"gang": 1, "kueche": 2}

    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.states = {key: False for _, key, _ in self.LIGHTS}
        self.cards = {}
        self.build_ui()

    def build_ui(self):
        self.rowconfigure(0, weight=3)
        self.rowconfigure(1, weight=2)
        self.columnconfigure(0, weight=1)

        big_lights = [l for l in self.LIGHTS if l[2]]
        small_lights = [l for l in self.LIGHTS if not l[2]]

        big_frame = tk.Frame(self, bg=COLOR_BG)
        big_frame.grid(row=0, column=0, sticky="nsew", padx=5, pady=(5, 3))

        if big_lights:
            for i in range(len(big_lights)):
                big_frame.columnconfigure(i, weight=1)
            big_frame.rowconfigure(0, weight=1)
            for idx, (label, key, _) in enumerate(big_lights):
                self.cards[key] = self.create_light_card(big_frame, label, key, big=True, row=0, col=idx)

        small_frame = tk.Frame(self, bg=COLOR_BG)
        small_frame.grid(row=1, column=0, sticky="nsew", padx=5, pady=(3, 5))

        if small_lights:
            for i in range(len(small_lights)):
                small_frame.columnconfigure(i, weight=1)
            small_frame.rowconfigure(0, weight=1)
            for idx, (label, key, _) in enumerate(small_lights):
                self.cards[key] = self.create_light_card(small_frame, label, key, big=False, row=0, col=idx)

    def create_light_card(self, parent, label, key, big, row, col):
        if big:
            font_label = ("DejaVu Sans", 16, "bold")
        else:
            font_label = ("DejaVu Sans", 12, "bold")

        btn = tk.Button(
            parent,
            text=label.upper() + "\n" + BULB + "  AUS",
            font=font_label,
            bg=COLOR_LIGHT_OFF_BG,
            fg=COLOR_LIGHT_OFF_FG,
            activebackground=COLOR_LIGHT_ON_BG,
            activeforeground=COLOR_LIGHT_ON_FG,
            relief="flat", bd=0,
            command=lambda k=key: self.toggle(k)
        )
        btn.grid(row=row, column=col, padx=4, pady=4, sticky="nsew")

        return {
            "button": btn,
            "label": label,
            "big": big,
        }

    def set_light_api(self, nummer, on):
        zustand = "on" if on else "off"
        url = API_BASE_URL + "/api/aktoren/licht/" + str(nummer) + "/" + zustand
        def _call():
            try:
                requests.post(url, timeout=5)
            except Exception as e:
                print("Licht-API Fehler:", e)
        threading.Thread(target=_call, daemon=True).start()

    def toggle(self, key):
        self.states[key] = not self.states[key]
        self.update_card(key)

        card = self.cards[key]
        new_state = "AN" if self.states[key] else "AUS"
        nummer = self.LIGHT_ENTITY.get(key)
        if nummer:
            self.set_light_api(nummer, self.states[key])
            print("[REAL] " + card["label"] + ": " + new_state)
        else:
            print("[DEMO] " + card["label"] + ": " + new_state)

    def update_card(self, key):
        card = self.cards[key]
        is_on = self.states[key]
        label = card["label"]

        if is_on:
            card["button"].configure(
                text=label.upper() + "\n" + BULB + "  AN",
                bg=COLOR_LIGHT_ON_BG,
                fg=COLOR_LIGHT_ON_FG,
            )
        else:
            card["button"].configure(
                text=label.upper() + "\n" + BULB + "  AUS",
                bg=COLOR_LIGHT_OFF_BG,
                fg=COLOR_LIGHT_OFF_FG,
            )


class Light1Screen(LightScreen):
    LIGHTS = [
        ("Gang",      "gang",      True),
        ("Kueche",    "kueche",    True),
        ("Herd",      "herd",      False),
        ("Stehlampe", "stehlampe", False),
        ("Esstisch",  "esstisch",  False),
        ("Sofa",      "sofa",      False),
    ]


class Light2Screen(LightScreen):
    LIGHTS = [
        ("Schlafzimmer", "schlafzimmer", True),
        ("Buero",        "buero",        True),
        ("Badezimmer",   "badezimmer",   False),
        ("Reduit",       "reduit",       False),
        ("Terrasse",     "terrasse",     False),
    ]


# ============================================================
# ZITAT-SCREEN (ZenQuotes)
# ============================================================

class QuoteScreen(BaseScreen):
    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.build_ui()

    def build_ui(self):
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)

        card = tk.Frame(self, bg=COLOR_CARD, padx=30, pady=30)
        card.grid(row=0, column=0, sticky="nsew", padx=20, pady=20)

        tk.Label(
            card, text="ZITAT DES TAGES",
            font=self.app.font_label, fg=COLOR_ACCENT, bg=COLOR_CARD
        ).pack(anchor="w")

        inner = tk.Frame(card, bg=COLOR_CARD)
        inner.pack(expand=True, fill="both")

        self.quote_label = tk.Label(
            inner, text="...",
            font=tkfont.Font(family="DejaVu Sans", size=20, slant="italic"),
            fg=COLOR_TEXT, bg=COLOR_CARD,
            wraplength=680, justify="center"
        )
        self.quote_label.pack(expand=True)

        self.author_label = tk.Label(
            inner, text="",
            font=tkfont.Font(family="DejaVu Sans", size=14, weight="bold"),
            fg=COLOR_LABEL, bg=COLOR_CARD
        )
        self.author_label.pack(side="bottom", pady=(10, 0))

    def on_show(self):
        self.refresh()

    def refresh(self):
        q = self.app.current_quote
        if q:
            self.quote_label.configure(text="\u201C" + q.get("q", "") + "\u201D")
            self.author_label.configure(text="\u2014 " + q.get("a", ""))
        else:
            self.quote_label.configure(text="(Zitat wird geladen ...)")
            self.author_label.configure(text="")


# ============================================================
# AUTO-SCREEN (Automationssteuerung)
# ============================================================

class AutoScreen(BaseScreen):
    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.build_ui()

    def build_ui(self):
        self.rowconfigure(0, weight=0)
        self.rowconfigure(1, weight=1)
        self.rowconfigure(2, weight=1)
        self.columnconfigure(0, weight=1)
        self.columnconfigure(1, weight=1)

        # Titelzeile
        title = tk.Label(
            self, text="LICHT-AUTOMATIK (Helligkeit)",
            font=self.app.font_label, fg=COLOR_AUTO, bg=COLOR_BG
        )
        title.grid(row=0, column=0, columnspan=2, sticky="w", padx=12, pady=(8, 4))

        # Modus-Umschalter (links, ueber 2 Zeilen)
        modus_card = tk.Frame(self, bg=COLOR_CARD, padx=15, pady=12)
        modus_card.grid(row=1, column=0, rowspan=2, padx=6, pady=6, sticky="nsew")

        tk.Label(
            modus_card, text="MODUS",
            font=self.app.font_label, fg=COLOR_LABEL, bg=COLOR_CARD
        ).pack(anchor="w")

        self.modus_btn = tk.Button(
            modus_card, text="--",
            font=("DejaVu Sans", 22, "bold"),
            bg=COLOR_CARD_ACTIVE, fg=COLOR_TEXT,
            activebackground=COLOR_AUTO, activeforeground=COLOR_BG,
            relief="flat", bd=0,
            command=self.toggle_modus
        )
        self.modus_btn.pack(expand=True, fill="both", pady=(8, 0))

        # Schwelle (rechts oben)
        schwelle_card = tk.Frame(self, bg=COLOR_CARD, padx=15, pady=12)
        schwelle_card.grid(row=1, column=1, padx=6, pady=6, sticky="nsew")

        tk.Label(
            schwelle_card, text="SCHWELLE (lx)",
            font=self.app.font_label, fg=COLOR_LABEL, bg=COLOR_CARD
        ).pack(anchor="w")

        sch_row = tk.Frame(schwelle_card, bg=COLOR_CARD)
        sch_row.pack(expand=True, fill="both")

        self.minus_btn = tk.Button(
            sch_row, text="\u2212",
            font=("DejaVu Sans", 24, "bold"),
            bg=COLOR_CARD_ACTIVE, fg=COLOR_TEXT,
            activebackground=COLOR_ERR, activeforeground=COLOR_TEXT,
            relief="flat", bd=0, width=3,
            command=lambda: self.change_schwelle(-SCHWELLE_STEP)
        )
        self.minus_btn.pack(side="left", fill="y", padx=(0, 8))

        self.schwelle_label = tk.Label(
            sch_row, text="--",
            font=("DejaVu Sans", 30, "bold"),
            fg=COLOR_TEXT, bg=COLOR_CARD
        )
        self.schwelle_label.pack(side="left", expand=True)

        self.plus_btn = tk.Button(
            sch_row, text="+",
            font=("DejaVu Sans", 24, "bold"),
            bg=COLOR_CARD_ACTIVE, fg=COLOR_TEXT,
            activebackground=COLOR_OK, activeforeground=COLOR_TEXT,
            relief="flat", bd=0, width=3,
            command=lambda: self.change_schwelle(SCHWELLE_STEP)
        )
        self.plus_btn.pack(side="left", fill="y", padx=(8, 0))

        # Status (rechts unten)
        status_card = tk.Frame(self, bg=COLOR_CARD, padx=15, pady=12)
        status_card.grid(row=2, column=1, padx=6, pady=6, sticky="nsew")

        tk.Label(
            status_card, text="STATUS",
            font=self.app.font_label, fg=COLOR_LABEL, bg=COLOR_CARD
        ).pack(anchor="w")

        self.status_lux = tk.Label(
            status_card, text="Lux: --",
            font=("DejaVu Sans", 16), fg=COLOR_TEXT, bg=COLOR_CARD, anchor="w"
        )
        self.status_lux.pack(fill="x", pady=(6, 0))

        self.status_zustand = tk.Label(
            status_card, text="Zustand: --",
            font=("DejaVu Sans", 16), fg=COLOR_TEXT, bg=COLOR_CARD, anchor="w"
        )
        self.status_zustand.pack(fill="x")

        self.status_grenzen = tk.Label(
            status_card, text="AN < -- | AUS > --",
            font=("DejaVu Sans", 13), fg=COLOR_LABEL, bg=COLOR_CARD, anchor="w"
        )
        self.status_grenzen.pack(fill="x", pady=(4, 0))

    def toggle_modus(self):
        cur = self.app.auto_status.get("modus", "auto")
        neu = "manuell" if cur == "auto" else "auto"
        self.app.set_auto_modus(neu)

    def change_schwelle(self, delta):
        cur = self.app.auto_status.get("schwelle")
        if cur is None:
            return
        neu = cur + delta
        if neu < 10:
            neu = 10
        if neu > 1000:
            neu = 1000
        self.app.set_auto_schwelle(neu)

    def on_show(self):
        self.refresh()

    def refresh(self):
        s = self.app.auto_status
        if not s:
            return
        modus = s.get("modus", "--")
        if modus == "auto":
            self.modus_btn.configure(text="AUTO", bg=COLOR_AUTO, fg=COLOR_BG)
        else:
            self.modus_btn.configure(text="MANUELL", bg=COLOR_CARD_ACTIVE, fg=COLOR_TEXT)

        schwelle = s.get("schwelle")
        self.schwelle_label.configure(text=str(schwelle) if schwelle is not None else "--")

        lux = s.get("aktueller_lux")
        self.status_lux.configure(text="Lux: " + (("%.0f" % lux) if lux is not None else "--"))

        zustand = s.get("zustand")
        ztext = {"hell": "HELL", "dunkel": "DUNKEL"}.get(zustand, "--")
        zcolor = {"hell": COLOR_OK, "dunkel": COLOR_WARN}.get(zustand, COLOR_LABEL)
        self.status_zustand.configure(text="Zustand: " + ztext, fg=zcolor)

        an = s.get("an_grenze")
        aus = s.get("aus_grenze")
        self.status_grenzen.configure(
            text="AN < " + str(an) + " | AUS > " + str(aus)
            if an is not None else "AN < -- | AUS > --"
        )


# ============================================================
# VERLAUF-SCREEN (Zeitreihen-Diagramm) - W-HMI-04 / W-DOK-05
# ============================================================

class VerlaufScreen(BaseScreen):
    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.mess_key = "co2"      # aktuelle Messgroesse
        self.stunden = 24          # aktuelles Zeitfenster
        self.daten = []            # [(timestamp, wert), ...]
        self.lade_aktiv = False
        self.build_ui()

    def build_ui(self):
        self.rowconfigure(0, weight=0)
        self.rowconfigure(1, weight=0)
        self.rowconfigure(2, weight=1)
        self.columnconfigure(0, weight=1)

        # Mess-Buttons (oben)
        mess_frame = tk.Frame(self, bg=COLOR_BG)
        mess_frame.grid(row=0, column=0, sticky="ew", padx=8, pady=(8, 2))
        for i in range(len(VERLAUF_MESS)):
            mess_frame.columnconfigure(i, weight=1)

        self.mess_buttons = {}
        for i, (key, name, einheit, farbe) in enumerate(VERLAUF_MESS):
            btn = tk.Button(
                mess_frame, text=name,
                font=("DejaVu Sans", 12, "bold"),
                bg=COLOR_CARD, fg=farbe,
                activebackground=COLOR_CARD_ACTIVE, activeforeground=farbe,
                relief="flat", bd=0,
                command=lambda k=key: self.set_mess(k)
            )
            btn.grid(row=0, column=i, sticky="ew", padx=2, ipady=6)
            self.mess_buttons[key] = btn

        # Zeitfenster-Buttons
        fenster_frame = tk.Frame(self, bg=COLOR_BG)
        fenster_frame.grid(row=1, column=0, sticky="ew", padx=8, pady=2)
        for i in range(len(VERLAUF_FENSTER)):
            fenster_frame.columnconfigure(i, weight=1)

        self.fenster_buttons = {}
        for i, (label, std) in enumerate(VERLAUF_FENSTER):
            btn = tk.Button(
                fenster_frame, text=label,
                font=("DejaVu Sans", 11, "bold"),
                bg=COLOR_CARD, fg=COLOR_LABEL,
                activebackground=COLOR_CARD_ACTIVE, activeforeground=COLOR_TEXT,
                relief="flat", bd=0,
                command=lambda s=std: self.set_fenster(s)
            )
            btn.grid(row=0, column=i, sticky="ew", padx=2, ipady=4)
            self.fenster_buttons[std] = btn

        # Diagramm-Canvas
        self.canvas = tk.Canvas(self, bg=COLOR_CARD, highlightthickness=0)
        self.canvas.grid(row=2, column=0, sticky="nsew", padx=8, pady=(2, 8))
        self.canvas.bind("<Configure>", lambda e: self.zeichne())

    def set_mess(self, key):
        self.mess_key = key
        self.update_buttons()
        self.lade_daten()

    def set_fenster(self, stunden):
        self.stunden = stunden
        self.update_buttons()
        self.lade_daten()

    def update_buttons(self):
        for key, btn in self.mess_buttons.items():
            if key == self.mess_key:
                btn.configure(bg=COLOR_CARD_ACTIVE)
            else:
                btn.configure(bg=COLOR_CARD)
        for std, btn in self.fenster_buttons.items():
            if std == self.stunden:
                btn.configure(bg=COLOR_CARD_ACTIVE, fg=COLOR_TEXT)
            else:
                btn.configure(bg=COLOR_CARD, fg=COLOR_LABEL)

    def on_show(self):
        self.update_buttons()
        self.lade_daten()

    def lade_daten(self):
        if self.lade_aktiv:
            return
        self.lade_aktiv = True
        key = self.mess_key
        stunden = self.stunden

        def worker():
            try:
                r = requests.get(
                    VERLAUF_URL,
                    params={"sensor_type": key, "stunden": stunden, "max_punkte": 300},
                    timeout=8
                )
                j = r.json()
                self.daten = [(d["timestamp"], d["wert"]) for d in j.get("daten", [])]
            except Exception as e:
                print("Verlauf-Fehler:", e)
                self.daten = []
            self.lade_aktiv = False
            self.app.root.after(0, self.zeichne)

        threading.Thread(target=worker, daemon=True).start()

    def aktuelle_farbe(self):
        for key, name, einheit, farbe in VERLAUF_MESS:
            if key == self.mess_key:
                return farbe, name, einheit
        return COLOR_ACCENT, self.mess_key, ""

    def zeichne(self):
        c = self.canvas
        c.delete("all")
        w = c.winfo_width()
        h = c.winfo_height()
        if w < 50 or h < 50:
            return

        farbe, name, einheit = self.aktuelle_farbe()
        rand_l, rand_r, rand_o, rand_u = 55, 15, 30, 30
        plot_w = w - rand_l - rand_r
        plot_h = h - rand_o - rand_u

        if not self.daten:
            c.create_text(w // 2, h // 2, text="(keine Daten)",
                          fill=COLOR_LABEL, font=("DejaVu Sans", 14))
            return

        werte = [v for _, v in self.daten if v is not None]
        if not werte:
            c.create_text(w // 2, h // 2, text="(keine Daten)",
                          fill=COLOR_LABEL, font=("DejaVu Sans", 14))
            return

        vmin, vmax = min(werte), max(werte)
        if vmax == vmin:
            vmax = vmin + 1

        # Titel
        c.create_text(rand_l, 14, anchor="w",
                      text=name + " (" + einheit + ") - letzte " + self.fenster_label(),
                      fill=farbe, font=("DejaVu Sans", 12, "bold"))

        # Achsen
        c.create_line(rand_l, rand_o, rand_l, rand_o + plot_h, fill=COLOR_LABEL)
        c.create_line(rand_l, rand_o + plot_h, rand_l + plot_w, rand_o + plot_h, fill=COLOR_LABEL)

        # Y-Beschriftung (min/max/mitte)
        for frac, val in [(0, vmax), (0.5, (vmin + vmax) / 2), (1, vmin)]:
            y = rand_o + plot_h * frac
            c.create_text(rand_l - 5, y, anchor="e",
                          text=("%.0f" % val), fill=COLOR_LABEL, font=("DejaVu Sans", 9))
            c.create_line(rand_l - 2, y, rand_l, y, fill=COLOR_LABEL)

        # Linie zeichnen
        n = len(self.daten)
        punkte = []
        for i, (ts, v) in enumerate(self.daten):
            if v is None:
                continue
            x = rand_l + plot_w * (i / (n - 1) if n > 1 else 0.5)
            y = rand_o + plot_h * (1 - (v - vmin) / (vmax - vmin))
            punkte.append((x, y))

        if len(punkte) >= 2:
            flat = []
            for x, y in punkte:
                flat.extend([x, y])
            c.create_line(*flat, fill=farbe, width=2, smooth=True)

        # X-Beschriftung (Start/Ende Uhrzeit)
        if self.daten:
            t_start = self.daten[0][0][11:16] if len(self.daten[0][0]) >= 16 else self.daten[0][0]
            t_ende = self.daten[-1][0][11:16] if len(self.daten[-1][0]) >= 16 else self.daten[-1][0]
            c.create_text(rand_l, rand_o + plot_h + 14, anchor="w",
                          text=t_start, fill=COLOR_LABEL, font=("DejaVu Sans", 9))
            c.create_text(rand_l + plot_w, rand_o + plot_h + 14, anchor="e",
                          text=t_ende, fill=COLOR_LABEL, font=("DejaVu Sans", 9))

    def fenster_label(self):
        for label, std in VERLAUF_FENSTER:
            if std == self.stunden:
                return label
        return str(self.stunden) + "h"


# ============================================================
# HAUPT-APP
# ============================================================

class SmartHomeHMI:
    def __init__(self, root):
        self.root = root
        self.root.title("SYS23-61 Smart-Home HMI")
        self.root.configure(bg=COLOR_BG)
        self.root.attributes("-fullscreen", True)
        self.root.bind("<Escape>", lambda e: self.root.destroy())
        self.root.bind("q", lambda e: self.root.destroy())

        self.font_title = tkfont.Font(family="DejaVu Sans", size=18, weight="bold")
        self.font_value = tkfont.Font(family="DejaVu Sans", size=42, weight="bold")
        self.font_unit = tkfont.Font(family="DejaVu Sans", size=14)
        self.font_label = tkfont.Font(family="DejaVu Sans", size=11, weight="bold")
        self.font_status = tkfont.Font(family="DejaVu Sans", size=10)
        self.font_nav = tkfont.Font(family="DejaVu Sans", size=15, weight="bold")

        self.current_screen = None
        self.screens = {}
        self.last_data = None
        self.sensor_status = {"sensor-01": "unknown", "sensor-02": "unknown"}
        self.alarm_visible = False
        # Alarm-Tracking: letzter erfolgreicher Datenempfang pro Sensor (Zeitstempel)
        self.sensor_last_ok = {"sensor-01": None, "sensor-02": None}
        self.api_reachable = True

        # Internet-Daten
        self.weather = {}
        self.quotes = []
        self.quote_index = 0
        self.current_quote = None
        self.auto_status = {}
        self.storen_auto_status = {}

        self.build_ui()
        self.show_screen("overview")
        self.update_data()
        self.update_weather()
        self.update_quotes()
        self.update_auto_status()
        self.update_storen_auto_status()

    def build_ui(self):
        header = tk.Frame(self.root, bg=COLOR_BG, height=50)
        header.pack(fill="x", padx=15, pady=(8, 5))
        header.pack_propagate(False)

        tk.Label(
            header, text="SYS23-61 Smart-Home",
            font=self.font_title, fg=COLOR_ACCENT, bg=COLOR_BG
        ).pack(side="left")

        self.status_frame = tk.Frame(header, bg=COLOR_BG)
        self.status_frame.pack(side="left", padx=20)

        self.s1_status = tk.Label(
            self.status_frame, text="\u25CF sensor-01",
            font=self.font_status, fg=COLOR_LABEL, bg=COLOR_BG
        )
        self.s1_status.pack(side="left", padx=5)

        self.s2_status = tk.Label(
            self.status_frame, text="\u25CF sensor-02",
            font=self.font_status, fg=COLOR_LABEL, bg=COLOR_BG
        )
        self.s2_status.pack(side="left", padx=5)

        self.clock_label = tk.Label(
            header, text="--:--:--",
            font=self.font_title, fg=COLOR_TEXT, bg=COLOR_BG
        )
        self.clock_label.pack(side="right")

        sep1 = tk.Frame(self.root, bg=COLOR_CARD_ACTIVE, height=2)
        sep1.pack(fill="x")

        # Alarm-Balken (nur sichtbar bei Sensorausfall)
        self.alarm_frame = tk.Frame(self.root, bg=COLOR_ALARM_BG, height=44)
        self.alarm_label = tk.Label(
            self.alarm_frame, text="",
            font=("DejaVu Sans", 15, "bold"),
            fg=COLOR_ALARM_FG, bg=COLOR_ALARM_BG
        )
        self.alarm_label.pack(expand=True, fill="both")
        # nicht gepackt -> unsichtbar bis Alarm

        self.screen_container = tk.Frame(self.root, bg=COLOR_BG)
        self.screen_container.pack(fill="both", expand=True, padx=10, pady=5)

        self.screens["overview"] = OverviewScreen(self.screen_container, self)
        self.screens["shutter"] = ShutterScreen(self.screen_container, self)
        self.screens["light1"] = Light1Screen(self.screen_container, self)
        self.screens["light2"] = Light2Screen(self.screen_container, self)
        self.screens["quote"] = QuoteScreen(self.screen_container, self)
        self.screens["auto"] = AutoScreen(self.screen_container, self)
        import shutter_auto_screen
        ShutterAutoScreen = shutter_auto_screen.build_shutter_auto(sys.modules[__name__])
        self.screens["shutter_auto"] = ShutterAutoScreen(self.screen_container, self)
        self.screens["verlauf"] = VerlaufScreen(self.screen_container, self)

        sep2 = tk.Frame(self.root, bg=COLOR_ACCENT, height=2)
        sep2.pack(fill="x", side="bottom")

        nav = tk.Frame(self.root, bg=COLOR_NAV_BG, height=85)
        nav.pack(fill="x", side="bottom")
        nav.pack_propagate(False)

        nav_items = [
            ("overview", "DATEN"),
            ("shutter",  "STOREN"),
            ("light1",   "LICHT 1"),
            ("light2",   "LICHT 2"),
            ("quote",    "ZITAT"),
            ("auto",     "AUTO"),
            ("shutter_auto", "ROLLO-AUTO"),
            ("verlauf",  "VERLAUF"),
        ]

        for i in range(len(nav_items)):
            nav.columnconfigure(i, weight=1)

        self.nav_buttons = {}
        for i, (key, label) in enumerate(nav_items):
            btn = tk.Button(
                nav, text=label,
                font=self.font_nav,
                bg=COLOR_NAV_BG, fg=COLOR_NAV_INACTIVE,
                activebackground=COLOR_CARD_ACTIVE,
                activeforeground=COLOR_NAV_ACTIVE,
                relief="flat", bd=0,
                command=lambda k=key: self.show_screen(k)
            )
            btn.grid(row=0, column=i, sticky="nsew", padx=2, pady=2)
            self.nav_buttons[key] = btn

    def create_card(self, parent, label_text, unit, color, row, col):
        card = tk.Frame(parent, bg=COLOR_CARD, padx=15, pady=12)
        card.grid(row=row, column=col, padx=6, pady=6, sticky="nsew")

        tk.Label(
            card, text=label_text.upper(),
            font=self.font_label, fg=color, bg=COLOR_CARD
        ).pack(anchor="w")

        value_frame = tk.Frame(card, bg=COLOR_CARD)
        value_frame.pack(expand=True)

        value_label = tk.Label(
            value_frame, text="--",
            font=self.font_value, fg=COLOR_TEXT, bg=COLOR_CARD
        )
        value_label.pack(side="left")

        tk.Label(
            value_frame, text=" " + unit,
            font=self.font_unit, fg=COLOR_LABEL, bg=COLOR_CARD
        ).pack(side="left", anchor="s", pady=(0, 10))

        return value_label, card

    def show_screen(self, screen_key):
        if self.current_screen:
            self.current_screen.pack_forget()
            self.current_screen.on_hide()

        self.current_screen = self.screens[screen_key]
        self.current_screen.pack(fill="both", expand=True)
        self.current_screen.on_show()

        if self.last_data:
            self.current_screen.update_data(self.last_data)

        for key, btn in self.nav_buttons.items():
            if key == screen_key:
                btn.configure(fg=COLOR_NAV_ACTIVE, bg=COLOR_CARD)
            else:
                btn.configure(fg=COLOR_NAV_INACTIVE, bg=COLOR_NAV_BG)

    def fetch_data(self):
        try:
            response = requests.get(
                API_BASE_URL + "/api/sensors/readings/latest?limit=10",
                timeout=3
            )
            response.raise_for_status()
            readings = response.json()

            latest = {"scd30": None, "bh1750": None}
            for r in readings:
                if r["sensor_type"] in latest and latest[r["sensor_type"]] is None:
                    latest[r["sensor_type"]] = r
                if all(latest.values()):
                    break

            now = datetime.utcnow()
            for sensor_type, r in latest.items():
                if r:
                    ts = datetime.fromisoformat(r["timestamp"])
                    age = (now - ts).total_seconds()
                    node_id = r["node_id"]
                    if age < 60:
                        self.sensor_status[node_id] = "online"
                    elif age < ALARM_OFFLINE_S:
                        self.sensor_status[node_id] = "warning"
                    else:
                        self.sensor_status[node_id] = "offline"
                    # Zeitpunkt der letzten gueltigen Messung merken (fuer stabilen Alarm)
                    if node_id in self.sensor_last_ok:
                        self.sensor_last_ok[node_id] = ts

            return latest, None
        except requests.exceptions.RequestException as e:
            return None, str(e)

    def update_data(self):
        def worker():
            data, error = self.fetch_data()
            self.root.after(0, lambda: self.apply_data(data, error))

        threading.Thread(target=worker, daemon=True).start()

        now = datetime.now().strftime("%H:%M:%S")
        self.clock_label.configure(text=now)

        self.root.after(UPDATE_INTERVAL_MS, self.update_data)

    def apply_data(self, data, error):
        if error:
            self.s1_status.configure(text="\u25CF sensor-01 ERR", fg=COLOR_ERR)
            self.s2_status.configure(text="\u25CF sensor-02 ERR", fg=COLOR_ERR)
            # API nicht erreichbar -> Alarm pruefen (Alters-/Erreichbarkeitslogik)
            self.api_reachable = False
            self.check_alarm()
            return

        self.last_data = data
        self.api_reachable = True

        status_colors = {
            "online":  COLOR_OK,
            "warning": COLOR_WARN,
            "offline": COLOR_ERR,
            "unknown": COLOR_LABEL,
        }

        s1_color = status_colors[self.sensor_status["sensor-01"]]
        s2_color = status_colors[self.sensor_status["sensor-02"]]

        self.s1_status.configure(text="\u25CF sensor-01", fg=s1_color)
        self.s2_status.configure(text="\u25CF sensor-02", fg=s2_color)

        # Alarm pruefen (Sensor offline = Alarm)
        self.check_alarm()

        if self.current_screen:
            self.current_screen.update_data(data)

    # ----- Wetter (Open-Meteo) -----
    def update_weather(self):
        def worker():
            try:
                r = requests.get(WEATHER_URL, timeout=5)
                j = r.json()
                cur = j.get("current", {})
                daily = j.get("daily", {})
                sr_list = daily.get("sunrise", [])
                ss_list = daily.get("sunset", [])
                sr = sr_list[0] if sr_list else "--"
                ss = ss_list[0] if ss_list else "--"
                self.weather = {
                    "temp": cur.get("temperature_2m"),
                    "code": cur.get("weather_code"),
                    "sunrise": sr[11:16] if len(sr) >= 16 else "--",
                    "sunset": ss[11:16] if len(ss) >= 16 else "--",
                }
            except Exception as e:
                print("Wetter-Fehler:", e)
            self.root.after(0, self.refresh_overview)

        threading.Thread(target=worker, daemon=True).start()
        self.root.after(WEATHER_INTERVAL_MS, self.update_weather)

    def refresh_overview(self):
        ov = self.screens.get("overview")
        if ov:
            ov.update_weather_cards()

    # ----- Zitate (ZenQuotes) -----
    def update_quotes(self):
        def worker():
            try:
                r = requests.get(QUOTE_URL, timeout=5)
                data = r.json()
                if isinstance(data, list) and data:
                    self.quotes = data
                    self.quote_index = 0
                    self.current_quote = self.quotes[0]
            except Exception as e:
                print("Zitat-Fehler:", e)
            self.root.after(0, self.refresh_quote)

        threading.Thread(target=worker, daemon=True).start()
        # Liste alle 6 Stunden neu laden
        self.root.after(6 * 3600 * 1000, self.update_quotes)

    def rotate_quote(self):
        if self.quotes:
            self.quote_index = (self.quote_index + 1) % len(self.quotes)
            self.current_quote = self.quotes[self.quote_index]
            self.refresh_quote()
        self.root.after(QUOTE_ROTATE_MS, self.rotate_quote)

    # ----- Automation (Backend) -----
    def update_auto_status(self):
        def worker():
            try:
                r = requests.get(AUTO_STATUS_URL, timeout=5)
                self.auto_status = r.json()
            except Exception as e:
                print("Auto-Status Fehler:", e)
            self.root.after(0, self.refresh_auto)

        threading.Thread(target=worker, daemon=True).start()
        self.root.after(AUTO_POLL_MS, self.update_auto_status)

    def set_auto_modus(self, modus):
        def worker():
            try:
                requests.post(AUTO_MODUS_URL + modus, timeout=5)
            except Exception as e:
                print("Auto-Modus Fehler:", e)
            self.update_auto_status_once()
        threading.Thread(target=worker, daemon=True).start()

    def set_auto_schwelle(self, wert):
        def worker():
            try:
                requests.post(AUTO_SCHWELLE_URL + str(wert), timeout=5)
            except Exception as e:
                print("Auto-Schwelle Fehler:", e)
            self.update_auto_status_once()
        threading.Thread(target=worker, daemon=True).start()

    def update_auto_status_once(self):
        try:
            r = requests.get(AUTO_STATUS_URL, timeout=5)
            self.auto_status = r.json()
        except Exception as e:
            print("Auto-Status Fehler:", e)
        self.root.after(0, self.refresh_auto)

    def refresh_auto(self):
        a = self.screens.get("auto")
        if a:
            a.refresh()

    # ----- Alarm (Sensorausfall) -----
    def update_storen_auto_status(self):
        def worker():
            try:
                r = requests.get(STOREN_AUTO_STATUS_URL, timeout=5)
                if r.status_code == 200:
                    self.storen_auto_status = r.json()
                    sa = self.screens.get("shutter_auto")
                    if sa:
                        self.root.after(0, sa.refresh)
            except Exception:
                pass
        threading.Thread(target=worker, daemon=True).start()
        self.root.after(AUTO_POLL_MS, self.update_storen_auto_status)

    def set_storen_auto_zeiten(self, hoch, runter):
        def worker():
            try:
                requests.post(
                    STOREN_AUTO_STATUS_URL.replace("/status", "/zeiten"),
                    params={"hoch": hoch, "runter": runter},
                    timeout=5
                )
                r = requests.get(STOREN_AUTO_STATUS_URL, timeout=5)
                if r.status_code == 200:
                    self.storen_auto_status = r.json()
                    sa = self.screens.get("shutter_auto")
                    if sa:
                        self.root.after(0, sa.refresh)
            except Exception:
                pass
        threading.Thread(target=worker, daemon=True).start()

    def set_storen_auto_modus(self, modus):
        def worker():
            try:
                requests.post(STOREN_AUTO_MODUS_URL + modus, timeout=5)
                r = requests.get(STOREN_AUTO_STATUS_URL, timeout=5)
                if r.status_code == 200:
                    self.storen_auto_status = r.json()
                    sa = self.screens.get("shutter_auto")
                    if sa:
                        self.root.after(0, sa.refresh)
            except Exception:
                pass
        threading.Thread(target=worker, daemon=True).start()

    def set_storen_auto_schwelle(self, wert):
        def worker():
            try:
                requests.post(STOREN_AUTO_SCHWELLE_URL + str(wert), timeout=5)
                r = requests.get(STOREN_AUTO_STATUS_URL, timeout=5)
                if r.status_code == 200:
                    self.storen_auto_status = r.json()
                    sa = self.screens.get("shutter_auto")
                    if sa:
                        self.root.after(0, sa.refresh)
            except Exception:
                pass
        threading.Thread(target=worker, daemon=True).start()

    def check_alarm(self):
        """
        Stabiler Alarm:
        - Loest aus, wenn ein Sensor laenger als ALARM_OFFLINE_S kein Signal sendet
          ODER die API nicht erreichbar ist.
        - Entprellt: verschwindet erst, wenn wieder frische Daten ankommen.
        """
        now = datetime.utcnow()
        offline = []
        for node, last_ok in self.sensor_last_ok.items():
            if last_ok is None:
                # Noch nie Daten gesehen -> erst nach erster erfolgreicher Messung bewerten
                continue
            age = (now - last_ok).total_seconds()
            if age > ALARM_OFFLINE_S:
                offline.append(node)

        if not self.api_reachable:
            # API weg: alle bekannten Sensoren als betroffen melden
            for node in self.sensor_last_ok:
                if node not in offline:
                    offline.append(node)

        if offline:
            offline.sort()
            namen = ", ".join(offline)
            text = "\u26A0  ALARM: " + namen + " offline (kein Signal seit > 5 Min)"
            self.show_alarm(text)
        else:
            self.hide_alarm()

    def show_alarm(self, text):
        self.alarm_label.configure(text=text)
        if not self.alarm_visible:
            # Balken direkt unter sep1 einblenden
            self.alarm_frame.pack(fill="x", before=self.screen_container)
            self.alarm_visible = True

    def hide_alarm(self):
        if self.alarm_visible:
            self.alarm_frame.pack_forget()
            self.alarm_visible = False

    def refresh_quote(self):
        qs = self.screens.get("quote")
        if qs:
            qs.refresh()


if __name__ == "__main__":
    root = tk.Tk()
    app = SmartHomeHMI(root)
    # Zitat-Rotation starten
    root.after(QUOTE_ROTATE_MS, app.rotate_quote)
    root.mainloop()