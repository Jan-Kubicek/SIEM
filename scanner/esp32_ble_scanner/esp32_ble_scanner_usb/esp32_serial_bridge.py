"""
Cte data z ESP32 pres USB (seriovy port) a uklada je do MongoDB, kolekce `devices`.
Pocita s radky ve tvaru "DATA:{...json...}", jak je posila esp32_ble_scanner_usb.ino.

INSTALACE (normalni PowerShell staci):
    pip install pyserial pymongo

NASTAVENI: uprav 3 hodnoty hned pod timto komentarem.

DULEZITE: seriovy port smi mit otevreny jen jeden program najednou. Pred spustenim
tohoto skriptu ZAVRI Serial Monitor v Arduino IDE, jinak dostanes chybu "could not
open port" / "PermissionError".

SPUSTENI:
    python esp32_serial_bridge.py
Ukonceni: Ctrl+C
"""

import json
import os
import time
from datetime import datetime, timezone

import serial
from pymongo import MongoClient, UpdateOne
from pymongo.errors import PyMongoError

# ───────────────────────── NASTAVENI ─────────────────────────
SERIAL_PORT = "COM6"           # zjistis ve Spravci zarizeni -> Porty (COM a LPT)
BAUD_RATE = 115200             # musi sedet s Serial.begin() ve sketchi
MONGO_PASSWORD = os.getenv("MONGO_APP_PASSWORD", "")  # načítá se z proměnné prostředí MONGO_APP_PASSWORD (např. ze .env)
MONGO_HOST = "localhost"
# ───────────────────────────────────────────────────────────────


def open_serial() -> serial.Serial:
    while True:
        try:
            return serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=2)
        except serial.SerialException as exc:
            print(f"Nejde otevrit {SERIAL_PORT}: {exc}")
            print("-> je deska pripojena a ma spravne cislo portu? Je zavreny Serial Monitor v Arduino IDE?")
            print("Zkousim znovu za 5 s ...")
            time.sleep(5)


def store_devices(db, batch: dict) -> None:
    devices = batch.get("devices", [])
    if not devices:
        return
    now = datetime.now(timezone.utc)   # cas prideluje PC, deska bez Wi-Fi presny cas nezna
    ops = []
    for dev in devices:
        mac = str(dev.pop("mac", "")).upper().replace("-", ":")
        if not mac:
            continue
        dev.update(sensor_id=batch.get("sensor_id"), last_seen=now)
        ops.append(UpdateOne(
            {"device_key": mac},
            {"$set": dev, "$setOnInsert": {"first_seen": now}},
            upsert=True,
        ))
    if not ops:
        return
    try:
        result = db.devices.bulk_write(ops, ordered=False)
        print(f"  -> ulozeno: {result.upserted_count} novych, {len(ops) - result.upserted_count} aktualizovano")
    except PyMongoError as exc:
        print(f"  -> chyba zapisu do Mongo: {exc}")


def main() -> None:
    client = MongoClient(
        MONGO_HOST, 27017,
        username="siem_app", password=MONGO_PASSWORD,
        authSource="mongo_siemdb",
        serverSelectionTimeoutMS=5000,
    )
    db = client["mongo_siemdb"]

    ser = open_serial()
    print(f"Poslouchám na {SERIAL_PORT} @ {BAUD_RATE} ...")

    while True:
        try:
            raw = ser.readline()
        except serial.SerialException:
            print("Spojeni s deskou vypadlo, zkousim znovu otevrit port ...")
            ser.close()
            ser = open_serial()
            continue

        if not raw:
            continue  # timeout bez dat, normalni stav mezi davkami
        line = raw.decode("utf-8", errors="ignore").strip()
        if not line:
            continue

        if not line.startswith("DATA:"):
            print("[ESP32]", line)   # ladici vypisy z desky (ne nase data)
            continue

        try:
            batch = json.loads(line[len("DATA:"):])
        except json.JSONDecodeError:
            print("Nevalidni JSON, preskakuji:", line[:120])
            continue

        print(f"Prijato {len(batch.get('devices', []))} zarizeni od {batch.get('sensor_id')}")
        store_devices(db, batch)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nKonec.")
