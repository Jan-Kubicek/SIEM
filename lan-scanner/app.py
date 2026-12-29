"""Periodically discover LAN devices with ARP and submit scans to the SIEM API."""

from __future__ import annotations

import ipaddress
import json
import logging
import os
import time
from datetime import datetime, timezone
from urllib.error import URLError
from urllib.request import Request, urlopen
from uuid import uuid4

from scapy.all import ARP, Ether, srp


LOG = logging.getLogger("lan-scanner")
COLLECTOR_URL = os.getenv("COLLECTOR_URL", "http://127.0.0.1:8000").rstrip("/")
SENSOR_TOKEN = os.environ["SENSOR_TOKEN"]
SENSOR_ID = os.getenv("SENSOR_ID", "lan-arp-scanner")
SUBNET = os.getenv("SCAN_SUBNET", "192.168.0.0/24")
INTERVAL = int(os.getenv("SCAN_INTERVAL_SECONDS", "300"))


def validate_config() -> None:
    network = ipaddress.ip_network(SUBNET, strict=False)
    if not isinstance(network, ipaddress.IPv4Network):
        raise ValueError("SCAN_SUBNET musí být IPv4 podsíť")
    if network.num_addresses > 4096:
        raise ValueError("SCAN_SUBNET je příliš velká; povoleno je nejvýše 4096 adres")
    if INTERVAL < 30:
        raise ValueError("SCAN_INTERVAL_SECONDS musí být alespoň 30")


def discover_devices() -> list[dict]:
    answered, _ = srp(
        Ether(dst="ff:ff:ff:ff:ff:ff") / ARP(pdst=SUBNET),
        timeout=3,
        retry=1,
        verbose=False,
    )
    found: dict[str, dict] = {}
    for _, received in answered:
        mac = str(received.hwsrc).upper().replace("-", ":")
        found[mac] = {
            "mac": mac,
            "ip": str(received.psrc),
            "connection": "lan",
        }
    return sorted(found.values(), key=lambda device: (device["ip"], device["mac"]))


def post_json(path: str, payload: dict) -> dict:
    body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    request = Request(
        f"{COLLECTOR_URL}{path}",
        data=body,
        headers={
            "Authorization": f"Bearer {SENSOR_TOKEN}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urlopen(request, timeout=20) as response:
        return json.loads(response.read())


def scan_once() -> None:
    started = time.monotonic()
    now = datetime.now(timezone.utc)
    scan_id = f"lan-{now.strftime('%Y%m%dT%H%M%SZ')}-{uuid4().hex[:8]}"
    devices = discover_devices()
    scan = {
        "scan_id": scan_id,
        "scan_time": now.isoformat(timespec="seconds").replace("+00:00", "Z"),
        "target": SUBNET,
        "devices_total": len(devices),
        "devices": devices,
    }
    post_json("/api/v1/scans", scan)
    device_result = None
    if devices:
        device_result = post_json(
            "/api/v1/devices/batch",
            {
                "sensor_id": SENSOR_ID,
                "batch_id": scan_id,
                "devices": devices,
            },
        )
    LOG.info(
        "Sken uložen: subnet=%s nalezeno=%d devices_new=%s devices_updated=%s elapsed=%.1fs",
        SUBNET,
        len(devices),
        device_result.get("new_devices", 0) if device_result else 0,
        device_result.get("updated", 0) if device_result else 0,
        time.monotonic() - started,
    )


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    validate_config()
    LOG.info("Spuštěno: subnet=%s interval=%ss collector=%s", SUBNET, INTERVAL, COLLECTOR_URL)
    while True:
        started = time.monotonic()
        try:
            scan_once()
        except (OSError, ValueError, URLError) as exc:
            LOG.exception("Sken se nepodařil: %s", exc)
        time.sleep(max(0, INTERVAL - (time.monotonic() - started)))


if __name__ == "__main__":
    main()
