// ESP32 BLE sensor v0.1 - kazdou minutu oskenuje dostupna Bluetooth LE zarizeni v dosahu
// a posle je na collector API -> ulozi se do kolekce `devices` (aktualni stav, ne historie).
// Deska: ESP32 Dev Module | Knihovny: ArduinoJson 7.x (Benoit Blanchon) + BLE (soucast jadra ESP32)
//
// POZOR: potrebuje nove zapojeny endpoint POST /api/v1/devices/batch v collectoru.
// Pokud ho jeste nemas, nejdriv aktualizuj collector/app/schemas.py a
// collector/app/routes/ingest.py (viz zprava v chatu) a spust:
//   docker compose up -d --build collector
//
// secrets.h je stejny jako u Wi-Fi sketche (esp32-firmware/esp32_siem_sensor/secrets.h) -
// pouzij stejnou slozku/soubor, nebo si zkopiruj secrets.example.h znovu sem.

#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include <BLEDevice.h>
#include <BLEUtils.h>
#include <BLEScan.h>
#include <BLEAdvertisedDevice.h>
#include <time.h>
#include "secrets.h"

const uint32_t LOOP_INTERVAL_MS = 60000;   // jak casto se cely cyklus (sken + odeslani) opakuje
const int      BLE_SCAN_SECONDS = 5;       // delka jednoho BLE skenu
const int      SEND_RETRIES     = 3;

static BLEScan* bleScan;
static uint32_t bootId;
static uint32_t batchCounter = 0;

void connectWiFi() {
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  Serial.printf("Pripojuji k Wi-Fi %s ", WIFI_SSID);
  uint32_t start = millis();
  while (WiFi.status() != WL_CONNECTED) {
    if (millis() - start > 20000) {
      Serial.println("\nNepodarilo se pripojit, restart.");
      ESP.restart();
    }
    delay(500);
    Serial.print(".");
  }
  Serial.printf("\nOK, IP ESP32: %s\n", WiFi.localIP().toString().c_str());
}

bool postBatch(const String& payload) {
  for (int attempt = 1; attempt <= SEND_RETRIES; attempt++) {
    HTTPClient http;
    http.begin(String(API_HOST) + "/api/v1/devices/batch");
    http.setTimeout(10000);
    http.addHeader("Content-Type", "application/json");
    http.addHeader("Authorization", String("Bearer ") + SENSOR_TOKEN);
    int code = http.POST(payload);
    String body = (code > 0) ? http.getString() : http.errorToString(code);
    http.end();
    Serial.printf("POST pokus %d -> %d %s\n", attempt, code, body.c_str());
    if (code == 200) return true;
    if (code == 401 || code == 422) return false;   // spatny token / data - opakovani nepomuze
    delay(2000);
  }
  return false;
}

void scanAndSendBLE() {
  Serial.println("Spoustim BLE sken...");
  BLEScanResults found = bleScan->start(BLE_SCAN_SECONDS, false);
  int n = found.getCount();
  Serial.printf("Nalezeno %d BLE zarizeni v dosahu.\n", n);

  if (n == 0) { bleScan->clearResults(); return; }

  JsonDocument doc;
  doc["sensor_id"] = SENSOR_ID;
  doc["batch_id"]  = String(SENSOR_ID) + "-ble-" + String(bootId, HEX) + "-" + String(batchCounter++);
  JsonArray devices = doc["devices"].to<JsonArray>();

  for (int i = 0; i < n; i++) {
    BLEAdvertisedDevice d = found.getDevice(i);
    JsonObject dev = devices.add<JsonObject>();
    dev["mac"]        = String(d.getAddress().toString().c_str());
    dev["rssi"]       = d.getRSSI();
    dev["connection"] = "ble";
    if (d.haveName()) dev["name"] = String(d.getName().c_str());
  }
  bleScan->clearResults();   // uvolni pamet pred dalsim cyklem

  String payload;
  serializeJson(doc, payload);
  Serial.printf("Odesilam %d zarizeni (%u B)\n", n, (unsigned)payload.length());
  if (!postBatch(payload)) Serial.println("Davka se nepodarila odeslat (v0.1 ji zahazuje).");
}

void setup() {
  Serial.begin(115200);
  delay(500);
  bootId = esp_random();
  connectWiFi();   // BLE sken funguje i bez Wi-Fi, ale odeslani vysledku potrebuje pripojeni

  BLEDevice::init("");
  bleScan = BLEDevice::getScan();
  bleScan->setActiveScan(true);   // aktivni sken ziska i jmeno zarizeni, ne jen MAC
  bleScan->setInterval(100);
  bleScan->setWindow(99);
}

void loop() {
  if (WiFi.status() != WL_CONNECTED) connectWiFi();
  scanAndSendBLE();
  uint32_t elapsed = BLE_SCAN_SECONDS * 1000UL;
  if (LOOP_INTERVAL_MS > elapsed) delay(LOOP_INTERVAL_MS - elapsed);
}
