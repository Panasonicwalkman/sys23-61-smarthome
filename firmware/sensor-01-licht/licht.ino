/*
 * SYS23-61 Sensorknoten 01: BH1750 (Lichtsensor)
 * 
 * Hardware: Arduino UNO R4 WiFi (R7FA4 PLUS B)
 * Sensor: BH1750 via I²C
 * 
 * Sendet alle 30s einen HTTP-POST an die FastAPI auf dem Pi.
 * 
 * Autor: Florin
 * Diplomarbeit HFSH 2026
 */

#include <WiFiS3.h>
#include <ArduinoHttpClient.h>
#include <Wire.h>
#include <BH1750.h>
#include "arduino_secrets.h"   // WLAN/API-Konfiguration (nicht versioniert)

// ============================================================
// KONFIGURATION
// ============================================================

// WLAN-Credentials
const char* WIFI_SSID     = SECRET_WIFI_SSID;
const char* WIFI_PASSWORD = SECRET_WIFI_PASSWORD;

// API-Konfiguration
const char* API_HOST   = SECRET_API_HOST;
const int   API_PORT   = SECRET_API_PORT;
const char* API_PATH   = "/api/sensors/readings";
const char* API_KEY    = SECRET_API_KEY;

// Sensorknoten-Identifikation
const char* NODE_ID    = "sensor-01";
const char* SENSOR_TYPE = "bh1750";

// Intervall
const unsigned long SEND_INTERVAL = 30000UL;  // 30 Sekunden

// ============================================================
// GLOBALE OBJEKTE
// ============================================================

BH1750 lightMeter;
WiFiClient wifi;
HttpClient httpClient = HttpClient(wifi, API_HOST, API_PORT);

unsigned long lastSendTime = 0;
int sendSuccessCount = 0;
int sendErrorCount = 0;

// Onboard-LED (orange) für Status-Feedback
#define STATUS_LED LED_BUILTIN

// ============================================================
// SETUP
// ============================================================
void setup() {
  Serial.begin(115200);
  while (!Serial && millis() < 3000);  // max 3s auf Serial warten
  
  Serial.println(F("\n========================================"));
  Serial.println(F("SYS23-61 Sensorknoten 01 (BH1750)"));
  Serial.println(F("========================================"));
  
  pinMode(STATUS_LED, OUTPUT);
  digitalWrite(STATUS_LED, LOW);
  
  // I²C und BH1750 starten
  Wire.begin();
  if (lightMeter.begin(BH1750::CONTINUOUS_HIGH_RES_MODE)) {
    Serial.println(F("[OK] BH1750 initialisiert"));
  } else {
    Serial.println(F("[FEHLER] BH1750 nicht gefunden!"));
    blinkLED(10, 100);  // Schnellblinken bei Sensor-Fehler
  }
  
  // WLAN verbinden
  connectWiFi();
  
  Serial.println(F("Setup abgeschlossen. Sende alle 30s.\n"));
}

// ============================================================
// MAIN LOOP
// ============================================================
void loop() {
  // Wenn WLAN abgerissen: reconnect
  if (WiFi.status() != WL_CONNECTED) {
    Serial.println(F("[WARN] WLAN getrennt, reconnect..."));
    connectWiFi();
  }
  
  // Alle SEND_INTERVAL Millisekunden senden
  if (millis() - lastSendTime >= SEND_INTERVAL) {
    lastSendTime = millis();
    
    float lux = lightMeter.readLightLevel();
    if (lux < 0) {
      Serial.println(F("[FEHLER] BH1750-Read fehlgeschlagen"));
      return;
    }
    
    Serial.print(F("Messwert: "));
    Serial.print(lux);
    Serial.println(F(" lx"));
    
    sendReading(lux);
    
    Serial.print(F("Statistik: "));
    Serial.print(sendSuccessCount);
    Serial.print(F(" erfolgreich, "));
    Serial.print(sendErrorCount);
    Serial.println(F(" Fehler\n"));
  }
}

// ============================================================
// WLAN-VERBINDUNG
// ============================================================
void connectWiFi() {
  if (WiFi.status() == WL_CONNECTED) return;
  
  Serial.print(F("WLAN: Verbinde mit "));
  Serial.println(WIFI_SSID);
  
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  
  int retries = 0;
  while (WiFi.status() != WL_CONNECTED && retries < 30) {
    delay(500);
    Serial.print(F("."));
    retries++;
  }
  Serial.println();
  
  if (WiFi.status() == WL_CONNECTED) {
    Serial.print(F("[OK] WLAN verbunden, IP: "));
    Serial.println(WiFi.localIP());
    digitalWrite(STATUS_LED, HIGH);
  } else {
    Serial.println(F("[FEHLER] WLAN-Verbindung fehlgeschlagen"));
    blinkLED(5, 200);
  }
}

// ============================================================
// HTTP-POST AN API
// ============================================================
void sendReading(float lux) {
  // JSON-Body manuell bauen (kein ArduinoJson nötig für so wenig)
  String body = "{\"node_id\":\"";
  body += NODE_ID;
  body += "\",\"sensor_type\":\"";
  body += SENSOR_TYPE;
  body += "\",\"lux\":";
  body += String(lux, 2);
  body += "}";
  
  Serial.print(F("HTTP-POST: "));
  Serial.println(body);
  
  // Manueller HTTP-Request mit Custom-Headers
  httpClient.beginRequest();
  httpClient.post(API_PATH);
  httpClient.sendHeader("Content-Type", "application/json");
  httpClient.sendHeader("X-API-Key", API_KEY);
  httpClient.sendHeader("Content-Length", body.length());
  httpClient.beginBody();
  httpClient.print(body);
  httpClient.endRequest();
  
  int statusCode = httpClient.responseStatusCode();
  String response = httpClient.responseBody();
  
  Serial.print(F("Antwort: "));
  Serial.print(statusCode);
  Serial.print(F(" "));
  Serial.println(response.substring(0, 60));
  
  if (statusCode == 201) {
    Serial.println(F("[OK] Daten gespeichert"));
    sendSuccessCount++;
    // LED kurz ausblinken als Erfolg-Signal
    digitalWrite(STATUS_LED, LOW);
    delay(100);
    digitalWrite(STATUS_LED, HIGH);
  } else {
    Serial.print(F("[FEHLER] HTTP "));
    Serial.println(statusCode);
    sendErrorCount++;
  }
}

// ============================================================
// HILFSFUNKTIONEN
// ============================================================
void blinkLED(int count, int delayMs) {
  for (int i = 0; i < count; i++) {
    digitalWrite(STATUS_LED, HIGH);
    delay(delayMs);
    digitalWrite(STATUS_LED, LOW);
    delay(delayMs);
  }
}