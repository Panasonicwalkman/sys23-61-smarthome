"""
SYS23-61 HMI - Storen-Automatik-Reiter (M-AUT-02)
Separate Datei, wird von hmi.py importiert.
Drei Modi: MANUELL / ZEIT / LUX.
- LUX:  Lux-Schwelle einstellbar (+/-)
- ZEIT: Oeffnen/Schliessen-Zeit per +/- (Std) einstellbar,
        Sonnenauf-/untergang werden nur zur Info angezeigt.
Orientiert sich am AutoScreen (Lichtautomatik).
"""
import tkinter as tk
import threading
import requests


def build_shutter_auto(hmi_module):
    m = hmi_module
    BaseScreen = m.BaseScreen

    MODI = ["manuell", "zeit", "lux"]
    MODUS_LABEL = {"manuell": "MANUELL", "zeit": "ZEIT", "lux": "LUX"}

    class ShutterAutoScreen(BaseScreen):
        def __init__(self, parent, app):
            super().__init__(parent, app)
            self.build_ui()

        def build_ui(self):
            self.rowconfigure(0, weight=0)
            self.rowconfigure(1, weight=1)
            self.rowconfigure(2, weight=1)
            self.columnconfigure(0, weight=1)
            self.columnconfigure(1, weight=1)

            title = tk.Label(
                self, text="STOREN-AUTOMATIK",
                font=self.app.font_label, fg=m.COLOR_AUTO, bg=m.COLOR_BG
            )
            title.grid(row=0, column=0, columnspan=2, sticky="w", padx=12, pady=(8, 4))

            # Modus-Umschalter (links, ueber 2 Zeilen)
            modus_card = tk.Frame(self, bg=m.COLOR_CARD, padx=15, pady=12)
            modus_card.grid(row=1, column=0, rowspan=2, padx=6, pady=6, sticky="nsew")
            tk.Label(
                modus_card, text="MODUS (tippen zum Wechseln)",
                font=self.app.font_label, fg=m.COLOR_LABEL, bg=m.COLOR_CARD
            ).pack(anchor="w")
            self.modus_btn = tk.Button(
                modus_card, text="--",
                font=("DejaVu Sans", 22, "bold"),
                bg=m.COLOR_CARD_ACTIVE, fg=m.COLOR_TEXT,
                activebackground=m.COLOR_AUTO, activeforeground=m.COLOR_BG,
                relief="flat", bd=0,
                command=self.cycle_modus
            )
            self.modus_btn.pack(expand=True, fill="both", pady=(8, 0))

            # Rechte obere Karte: wechselt je nach Modus (Schwelle ODER Zeiten)
            self.dynamic_card = tk.Frame(self, bg=m.COLOR_CARD, padx=15, pady=12)
            self.dynamic_card.grid(row=1, column=1, padx=6, pady=6, sticky="nsew")

            # --- LUX-Variante: Schwelle ---
            self.lux_frame = tk.Frame(self.dynamic_card, bg=m.COLOR_CARD)
            tk.Label(
                self.lux_frame, text="LUX-SCHWELLE",
                font=self.app.font_label, fg=m.COLOR_LABEL, bg=m.COLOR_CARD
            ).pack(anchor="w")
            sch_row = tk.Frame(self.lux_frame, bg=m.COLOR_CARD)
            sch_row.pack(expand=True, fill="both")
            tk.Button(
                sch_row, text="\u2212", font=("DejaVu Sans", 24, "bold"),
                bg=m.COLOR_CARD_ACTIVE, fg=m.COLOR_TEXT,
                activebackground=m.COLOR_ERR, activeforeground=m.COLOR_TEXT,
                relief="flat", bd=0, width=3,
                command=lambda: self.change_schwelle(-m.SCHWELLE_STEP)
            ).pack(side="left", fill="y", padx=(0, 8))
            self.schwelle_label = tk.Label(
                sch_row, text="--", font=("DejaVu Sans", 30, "bold"),
                fg=m.COLOR_TEXT, bg=m.COLOR_CARD
            )
            self.schwelle_label.pack(side="left", expand=True)
            tk.Button(
                sch_row, text="+", font=("DejaVu Sans", 24, "bold"),
                bg=m.COLOR_CARD_ACTIVE, fg=m.COLOR_TEXT,
                activebackground=m.COLOR_OK, activeforeground=m.COLOR_TEXT,
                relief="flat", bd=0, width=3,
                command=lambda: self.change_schwelle(m.SCHWELLE_STEP)
            ).pack(side="left", fill="y", padx=(8, 0))

            # --- ZEIT-Variante: Oeffnen/Schliessen-Einsteller ---
            self.zeit_frame = tk.Frame(self.dynamic_card, bg=m.COLOR_CARD)
            self._build_zeit_einsteller(self.zeit_frame, "OEFFNEN", "hoch")
            self._build_zeit_einsteller(self.zeit_frame, "SCHLIESSEN", "runter")

            # Status (rechts unten): Sonnenzeiten + Lux
            status_card = tk.Frame(self, bg=m.COLOR_CARD, padx=15, pady=12)
            status_card.grid(row=2, column=1, padx=6, pady=6, sticky="nsew")
            tk.Label(
                status_card, text="INFO",
                font=self.app.font_label, fg=m.COLOR_LABEL, bg=m.COLOR_CARD
            ).pack(anchor="w")
            self.status_sonne = tk.Label(
                status_card, text="Sonne: --",
                font=("DejaVu Sans", 14), fg=m.COLOR_SUN, bg=m.COLOR_CARD, anchor="w"
            )
            self.status_sonne.pack(fill="x", pady=(6, 0))
            self.status_lux = tk.Label(
                status_card, text="Lux: --",
                font=("DejaVu Sans", 14), fg=m.COLOR_LABEL, bg=m.COLOR_CARD, anchor="w"
            )
            self.status_lux.pack(fill="x", pady=(4, 0))

        def _build_zeit_einsteller(self, parent, label, feld):
            """Eine Zeile: LABEL  [-]  HH:MM  [+]  mit grosszuegigen Abstaenden."""
            row = tk.Frame(parent, bg=m.COLOR_CARD)
            row.pack(fill="x", pady=10)
            tk.Label(
                row, text=label, width=11, anchor="w",
                font=("DejaVu Sans", 13, "bold"), fg=m.COLOR_LABEL, bg=m.COLOR_CARD
            ).pack(side="left", padx=(0, 10))

            minus = tk.Button(
                row, text="\u2212", font=("DejaVu Sans", 20, "bold"),
                bg=m.COLOR_CARD_ACTIVE, fg=m.COLOR_TEXT,
                activebackground=m.COLOR_ERR, activeforeground=m.COLOR_TEXT,
                relief="flat", bd=0, width=2,
                command=lambda: self.change_zeit(feld, "h", -1)
            )
            minus.pack(side="left", padx=(0, 16), ipady=4)

            lbl = tk.Label(
                row, text="--:--", width=6, font=("DejaVu Sans", 26, "bold"),
                fg=m.COLOR_TEXT, bg=m.COLOR_CARD
            )
            lbl.pack(side="left", padx=4)

            plus = tk.Button(
                row, text="+", font=("DejaVu Sans", 20, "bold"),
                bg=m.COLOR_CARD_ACTIVE, fg=m.COLOR_TEXT,
                activebackground=m.COLOR_OK, activeforeground=m.COLOR_TEXT,
                relief="flat", bd=0, width=2,
                command=lambda: self.change_zeit(feld, "h", +1)
            )
            plus.pack(side="left", padx=(16, 0), ipady=4)
            setattr(self, "zeit_lbl_" + feld, lbl)

        def cycle_modus(self):
            cur = self.app.storen_auto_status.get("modus", "manuell")
            try:
                idx = MODI.index(cur)
            except ValueError:
                idx = 0
            neu = MODI[(idx + 1) % len(MODI)]
            self.app.set_storen_auto_modus(neu)

        def change_schwelle(self, delta):
            cur = self.app.storen_auto_status.get("schwelle")
            if cur is None:
                return
            neu = max(10, min(1000, cur + delta))
            self.app.set_storen_auto_schwelle(neu)

        def change_zeit(self, feld, teil, delta):
            s = self.app.storen_auto_status
            key = "zeit_hoch" if feld == "hoch" else "zeit_runter"
            cur = s.get(key, "07:00")
            try:
                hh, mm = [int(x) for x in cur.split(":")]
            except Exception:
                hh, mm = 7, 0
            if teil == "h":
                hh = (hh + delta) % 24
            neu = "%02d:%02d" % (hh, mm)
            hoch = neu if feld == "hoch" else s.get("zeit_hoch", "07:30")
            runter = neu if feld == "runter" else s.get("zeit_runter", "21:00")
            self.app.set_storen_auto_zeiten(hoch, runter)

        def on_show(self):
            self.refresh()

        def refresh(self):
            s = self.app.storen_auto_status
            if not s:
                return
            modus = s.get("modus", "--")
            label = MODUS_LABEL.get(modus, "--")
            if modus == "manuell":
                self.modus_btn.configure(text=label, bg=m.COLOR_CARD_ACTIVE, fg=m.COLOR_TEXT)
            else:
                self.modus_btn.configure(text=label, bg=m.COLOR_AUTO, fg=m.COLOR_BG)

            self.lux_frame.pack_forget()
            self.zeit_frame.pack_forget()
            if modus == "lux":
                self.lux_frame.pack(fill="both", expand=True)
            elif modus == "zeit":
                self.zeit_frame.pack(fill="both", expand=True)

            schwelle = s.get("schwelle")
            self.schwelle_label.configure(text=str(schwelle) if schwelle is not None else "--")

            zh = s.get("zeit_hoch", "--")
            zr = s.get("zeit_runter", "--")
            if hasattr(self, "zeit_lbl_hoch"):
                self.zeit_lbl_hoch.configure(text=zh)
            if hasattr(self, "zeit_lbl_runter"):
                self.zeit_lbl_runter.configure(text=zr)

            auf = s.get("sonnenaufgang") or "--"
            unter = s.get("sonnenuntergang") or "--"
            self.status_sonne.configure(text="Sonne: \u2191" + auf + "  \u2193" + unter)

            lux = s.get("aktueller_lux")
            self.status_lux.configure(text="Lux: " + (("%.0f" % lux) if lux is not None else "--"))

    return ShutterAutoScreen