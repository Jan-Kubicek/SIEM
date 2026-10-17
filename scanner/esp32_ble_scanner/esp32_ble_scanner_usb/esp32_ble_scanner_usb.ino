// ESP32 BLE sensor v0.2 (USB/seriova varianta) - kazdou minutu oskenuje BLE zarizeni
// v dosahu a vypise je jako jeden radek JSON na Serial (USB kabel), s predponou "DATA:".
// Na PC to cte skript esp32_serial_bridge.py a uklada do kolekce `devices` v Mongu.
//
// Zadnou Wi-Fi, heslo ani token sketch nepotrebuje - vsechno jde po USB. Casove razitko
// (last_seen) priradi az PC pri prijmu, deska bez Wi-Fi nema jak zjistit presny cas (NTP).
//
// Deska: ESP32 Dev Module | Knihovny: ArduinoJson 7.x (Benoit Blanchon) + BLE (soucast jadra ESP32)

#include <ArduinoJson.h>
#include <BLEDevice.h>
#include <BLEUtils.h>
#include <BLEScan.h>
#include <BLEAdvertisedDevice.h>

#define SENSOR_ID "esp32-ble-01"

const uint32_t LOOP_INTERVAL_MS = 60000;   // jak casto se cely cyklus opakuje
const int      BLE_SCAN_SECONDS = 5;       // delka jednoho BLE skenu

static BLEScan* bleScan;
static uint32_t bootId;
static uint32_t batchCounter = 0;

void scanAndPrintBLE() {
  BLEScanResults found = *bleScan->start(BLE_SCAN_SECONDS, false);
  int n = found.getCount();
  if (n == 0) { bleScan->clearResults(); return; }

  JsonDocument doc;
  doc["sensor_id"] = SENSOR_ID;
  doc["batch_id"]  = String(SENSOR_ID) + "-" + String(bootId, HEX) + "-" + String(batchCounter++);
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

  // Jeden radek = jedna davka. Predpona "DATA:" odlisi data od ladicich vypisu.
  Serial.print("DATA:");
  serializeJson(doc, Serial);
  Serial.println();
}

void setup() {
  Serial.begin(115200);
  delay(500);
  bootId = esp_random();

  BLEDevice::init("");
  bleScan = BLEDevice::getScan();
  bleScan->setActiveScan(true);   // aktivni sken ziska i jmeno zarizeni, ne jen MAC
  bleScan->setInterval(100);
  bleScan->setWindow(99);
}

void loop() {
  scanAndPrintBLE();
  uint32_t elapsed = BLE_SCAN_SECONDS * 1000UL;
  if (LOOP_INTERVAL_MS > elapsed) delay(LOOP_INTERVAL_MS - elapsed);
}
