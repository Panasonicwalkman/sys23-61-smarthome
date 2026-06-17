/*
 * ============================================================
 *  SYS23-61  Watchdog  -  ESP32-S3 (N8R2)
 * ============================================================
 *  Unabhaengiger Waechter fuer den Raspberry Pi 5.
 *  Pingt zyklisch die Backend-API. Antwortet der Pi mehrmals
 *  hintereinander nicht, wird per Telegram alarmiert.
 *  Zusaetzlich: regelmaessiges Lebenszeichen (Heartbeat).
 *
 *  Status ueber die eingebaute RGB-LED (GPIO 48):
 *    - GELB  beim Start / WLAN-Verbindung
 *    - GRUEN kurzes Pulsen  = Pi erreichbar (alles ok)
 *    - BLAU  kurzer Blitz    = gerade ein Ping
 *    - ROT   schnelles Blinken = Pi NICHT erreichbar (Alarm)
 *
 *  Board (Arduino IDE):  "ESP32S3 Dev Module"
 *    USB CDC On Boot: Enabled | Flash 8MB | PSRAM QSPI
 * ============================================================
 */

#include <WiFi.h>
#include <HTTPClient.h>
#include <WiFiClientSecure.h>

// ---------- Konfiguration ----------
// Alle geheimen Werte (WLAN, Telegram-Token, Ziel-IP) stehen in secrets.h.
// Diese Datei wird NICHT versioniert (siehe .gitignore).
// Vorlage: secrets.h.example -> nach secrets.h kopieren und ausfuellen.
#include "secrets.h"

// ---------- 4) Verhalten ----------
const unsigned long CHECK_INTERVAL_MS = 60000UL;       // alle 60 s pruefen
const int           FEHL_GRENZE       = 5;             // 5 Fehlversuche -> Alarm (~5 Min)
const int           HTTP_TIMEOUT_MS   = 8000;          // 8 s pro Ping
const unsigned long HEARTBEAT_MS      = 6UL*60UL*60UL*1000UL;  // Lebenszeichen alle 6 h

// ---------- RGB-LED ----------
// DevKitC-1 / N8R2 nutzt ueblicherweise GPIO 48 fuer die WS2812-RGB-LED.
// Falls deine LED dunkel bleibt: auf 47 oder 38 aendern (boardabhaengig).
#define RGB_PIN 48
void ledFarbe(uint8_t r, uint8_t g, uint8_t b) {
  rgbLedWrite(RGB_PIN, r, g, b);
}

// ---------- interner Zustand ----------
int  fehlversuche  = 0;
bool alarmGesendet = false;        // true = Pi gilt als "down", Alarm bereits raus
unsigned long letzterHeartbeat = 0;
unsigned long startMillis = 0;

String urlEncode(const String& s) {
  String out = "";
  const char* hex = "0123456789ABCDEF";
  for (size_t i = 0; i < s.length(); i++) {
    char c = s[i];
    if (('a'<=c&&c<='z')||('A'<=c&&c<='Z')||('0'<=c&&c<='9')||c=='-'||c=='_'||c=='.'||c=='~') out += c;
    else { out += '%'; out += hex[(c>>4)&0xF]; out += hex[c&0xF]; }
  }
  return out;
}

bool sendeTelegram(const String& text) {
  if (WiFi.status() != WL_CONNECTED) return false;
  WiFiClientSecure client;
  client.setInsecure();
  HTTPClient https;
  String url = "https://api.telegram.org/bot" + String(TG_TOKEN) + "/sendMessage";
  if (!https.begin(client, url)) return false;
  https.addHeader("Content-Type", "application/x-www-form-urlencoded");
  String body = "chat_id=" + String(TG_CHAT_ID) + "&text=" + urlEncode(text);
  int code = https.POST(body);
  https.end();
  Serial.printf("Telegram HTTP %d\n", code);
  return (code == 200);
}

// Betriebszeit als Text (z. B. "2 d 5 h" oder "3 h 12 min")
String laufzeitText() {
  unsigned long s = (millis() - startMillis) / 1000UL;
  unsigned long tage = s / 86400UL; s %= 86400UL;
  unsigned long std  = s / 3600UL;  s %= 3600UL;
  unsigned long min  = s / 60UL;
  String t = "";
  if (tage > 0) t += String(tage) + " d ";
  if (std  > 0 || tage > 0) t += String(std) + " h ";
  t += String(min) + " min";
  return t;
}

void wifiVerbinden() {
  if (WiFi.status() == WL_CONNECTED) return;
  Serial.print("WLAN verbinden");
  ledFarbe(40, 30, 0);  // gelb
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  int versuche = 0;
  while (WiFi.status() != WL_CONNECTED && versuche < 40) { delay(500); Serial.print("."); versuche++; }
  Serial.println();
  if (WiFi.status() == WL_CONNECTED) { Serial.print("WLAN OK, IP: "); Serial.println(WiFi.localIP()); }
  else Serial.println("WLAN fehlgeschlagen");
}

bool pingPi() {
  ledFarbe(0, 0, 40);  // blau: Ping laeuft
  if (WiFi.status() != WL_CONNECTED) {
    wifiVerbinden();
    if (WiFi.status() != WL_CONNECTED) return false;
  }
  HTTPClient http;
  http.setConnectTimeout(HTTP_TIMEOUT_MS);
  http.setTimeout(HTTP_TIMEOUT_MS);
  if (!http.begin(PI_STATUS_URL)) return false;
  int code = http.GET();
  http.end();
  Serial.printf("Ping Pi -> HTTP %d\n", code);
  return (code > 0 && code < 500);
}

// Rotes / gruenes Statuslicht waehrend der Wartezeit
void warteMitStatus(bool alarm) {
  unsigned long ende = millis() + CHECK_INTERVAL_MS;
  while (millis() < ende) {
    if (alarm) { ledFarbe(60,0,0); delay(200); ledFarbe(0,0,0); delay(200); }   // schnelles Rot
    else       { ledFarbe(0,25,0); delay(80);  ledFarbe(0,0,0); delay(1920); }  // ruhiges Gruen-Puls
  }
}

void setup() {
  Serial.begin(115200);
  delay(800);
  Serial.println("\nSYS23-61 Watchdog (ESP32-S3) startet...");
  startMillis = millis();
  letzterHeartbeat = millis();   // erstes Lebenszeichen erst nach HEARTBEAT_MS
  ledFarbe(40, 30, 0);  // gelb
  wifiVerbinden();
  sendeTelegram("\xF0\x9F\x9F\xA2 SYS23-61 Watchdog aktiv - ueberwache Pi 5");
}

void loop() {
  bool erreichbar = pingPi();

  if (erreichbar) {
    if (alarmGesendet) { sendeTelegram("\xF0\x9F\x9F\xA2 SYS23-61: Pi 5 wieder erreichbar"); alarmGesendet = false; }
    fehlversuche = 0;
    ledFarbe(0, 40, 0);  // gruen
  } else {
    fehlversuche++;
    Serial.printf("Fehlversuch %d/%d\n", fehlversuche, FEHL_GRENZE);
    ledFarbe(60, 0, 0);  // rot
    if (fehlversuche >= FEHL_GRENZE && !alarmGesendet) {
      sendeTelegram("\xF0\x9F\x94\xB4 SYS23-61: Pi 5 NICHT erreichbar! (moeglicher Absturz)");
      alarmGesendet = true;
    }
  }

  // ----- Regelmaessiges Lebenszeichen (Heartbeat) -----
  if (millis() - letzterHeartbeat >= HEARTBEAT_MS) {
    String status = erreichbar ? "Pi 5 erreichbar" : "Pi 5 NICHT erreichbar";
    sendeTelegram("\xF0\x9F\x92\x93 SYS23-61 Watchdog laeuft (" + laufzeitText() + ") - " + status);
    letzterHeartbeat = millis();
  }

  warteMitStatus(alarmGesendet);
}
