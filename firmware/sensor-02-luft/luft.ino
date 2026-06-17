/*
 * SYS23-61 Sensorknoten 02: SCD30 (CO2/Temp/Hum)
 * 
 * Hardware: Arduino UNO R4 WiFi (R7FA4 PLUS B)
 * Sensor: SCD30 via I²C (Sensirion CO2-Sensor)
 * 
 * Sendet alle 30s einen HTTP-POST mit CO2, Temperatur, Luftfeuchtigkeit.
 * 
 * Autor: Florin
 * Diplomarbeit HFSH 2026
 */

#include <WiFiS3.h>
#include <ArduinoHttpClient.h>
#include <Wire.h>
#include <SparkFun_SCD30_Arduino_Library.h>
#include "arduino_secrets.h"   // WLAN/API-Konfiguration (nicht versioniert)

// ============================================================
// KONFIGURATION
// ============================================================

const char* WIFI_SSID     = SECRET_WIFI_SSID;
const char* WIFI_PASSWORD = SECRET_WIFI_PASSWORD;

const char* API_HOST   = SECRET_API_HOST;
const int   API_PORT   = SECRET_API_PORT;
const char* API_PATH    = "/api/sensors/readings";
const char* API_KEY    = SECRET_API_KEY;

const char* NODE_ID     = "sensor-02";
const char* SENSOR_TYPE = "scd30";

const unsigned long SEND_INTERVAL = 30000UL;  // 30 Sekunden

// ============================================================
// GLOBALE OBJEKTE
// ============================================================

SCD30 scd30;
WiFiClient wifi;
HttpClient httpClient = HttpClient(wifi, API_HOST, API_PORT);

unsigned long lastSendTime = 0;
int sendSuccessCount = 0;
int sendErrorCount = 0;

#define STATUS_LED LED_BUILTIN

// ============================================================
// SETUP
// ============================================================
void setup() {
  Serial.begin(115200);
  while (!Serial && millis() < 3000);
  
  Serial.println(F("\n========================================"));
  Serial.println(F("SYS23-61 Sensorknoten 02 (SCD30)"));
  Serial.println(F("========================================"));
  
  pinMode(STATUS_LED, OUTPUT);
  digitalWrite(STATUS_LED, LOW);
  
  Wire.begin();
  
  if (scd30.begin()) {
    Serial.println(F("[OK] SCD30 initialisiert"));
    scd30.setMeasurementInterval(15);  // Sekunden zwischen internen Messungen
  } else {
    Serial.println(F("[FEHLER] SCD30 nicht gefunden!"));
    blinkLED(10, 100);
  }
  
  connectWiFi();
  
  Serial.println(F("Setup abgeschlossen. Sende alle 30s.\n"));
  Serial.println(F("Hinweis: SCD30 braucht ~15s nach Boot fuer ersten Messwert."));
}

// ============================================================
// MAIN LOOP
// ============================================================
void loop() {
  if (WiFi.status() != WL_CONNECTED) {
    Serial.println(F("[WARN] WLAN getrennt, reconnect..."));
    connectWiFi();
  }
  
  if (millis() - lastSendTime >= SEND_INTERVAL) {
    lastSendTime = millis();
    
    if (!scd30.dataAvailable()) {
      Serial.println(F("[WARN] SCD30 hat noch keinen neuen Messwert"));
      return;
    }
    
    float co2  = scd30.getCO2();
    float temp = scd30.getTemperature();
    float hum  = scd30.getHumidity();
    
    Serial.print(F("Messwerte: CO2="));
    Serial.print(co2, 0);
    Serial.print(F("ppm, Temp="));
    Serial.print(temp, 1);
    Serial.print(F("C, Hum="));
    Serial.print(hum, 1);
    Serial.println(F("%"));
    
    sendReading(co2, temp, hum);
    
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
void sendReading(float co2, float temp, float hum) {
  String body = "{\"node_id\":\"";
  body += NODE_ID;
  body += "\",\"sensor_type\":\"";
  body += SENSOR_TYPE;
  body += "\",\"co2\":";
  body += String(co2, 1);
  body += ",\"temperature\":";
  body += String(temp, 2);
  body += ",\"humidity\":";
  body += String(hum, 2);
  body += "}";
  
  Serial.print(F("HTTP-POST: "));
  Serial.println(body);
  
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
  Serial.println(response.substring(0, 80));
  
  if (statusCode == 201) {
    Serial.println(F("[OK] Daten gespeichert"));
    sendSuccessCount++;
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