"""Capture packet metadata with tshark and send it to the SIEM collector."""

from __future__ import annotations

import base64
import json
import logging
import os
import subprocess
import time
from datetime import datetime, timezone
from urllib.error import URLError
from urllib.request import Request, urlopen
from uuid import uuid4


LOG = logging.getLogger("wireshark-capture")
COLLECTOR_URL = os.getenv("COLLECTOR_URL", "http://127.0.0.1:8000").rstrip("/")
SENSOR_TOKEN = os.environ["SENSOR_TOKEN"]
SENSOR_ID = os.getenv("SENSOR_ID", "wireshark-server")
INTERFACE = os.getenv("CAPTURE_INTERFACE", "any")
DURATION = int(os.getenv("CAPTURE_DURATION_SECONDS", "30"))
INTERVAL = int(os.getenv("CAPTURE_INTERVAL_SECONDS", "300"))
MAX_PACKETS = int(os.getenv("CAPTURE_MAX_PACKETS", "1000"))
MAX_PAYLOAD_BYTES = int(os.getenv("CAPTURE_MAX_PAYLOAD_BYTES", "4096"))
BATCH_SIZE = 100

FIELDS = (
    "frame.number",
    "frame.time_epoch",
    "frame.len",
    "eth.src",
    "eth.dst",
    "ip.src",
    "ip.dst",
    "ipv6.src",
    "ipv6.dst",
    "_ws.col.Protocol",
    "tcp.srcport",
    "tcp.dstport",
    "udp.srcport",
    "udp.dstport",
    "@tcp.payload",
    "@udp.payload",
    "@data.data",
)


def packet_event(row: list[str], capture_id: str) -> dict | None:
    if len(row) != len(FIELDS):
        return None
    try:
        frame_number = int(row[0])
        timestamp = datetime.fromtimestamp(float(row[1]), timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
        frame_length = int(row[2])
    except (ValueError, OverflowError, OSError):
        return None

    tcp_source_port = _port(row[10])
    tcp_destination_port = _port(row[11])
    udp_source_port = _port(row[12])
    udp_destination_port = _port(row[13])
    payload_hex = row[14] or row[15] or row[16]
    payload = _decode_payload(payload_hex)
    original_payload_length = len(payload)
    truncated = original_payload_length > MAX_PAYLOAD_BYTES
    if truncated:
        payload = payload[:MAX_PAYLOAD_BYTES]

    event = {
        "event_id": f"tshark-{capture_id}-{frame_number}",
        "timestamp": timestamp,
        "event_type": "packet_metadata",
        "interface": INTERFACE,
        "frame_number": frame_number,
        "frame_length": frame_length,
        "protocol": row[9] or "unknown",
        "transport": "tcp" if tcp_source_port is not None or tcp_destination_port is not None else "udp" if udp_source_port is not None or udp_destination_port is not None else None,
        "source_port": tcp_source_port if tcp_source_port is not None else udp_source_port,
        "destination_port": tcp_destination_port if tcp_destination_port is not None else udp_destination_port,
    }
    optional = {
        "source_mac": row[3],
        "destination_mac": row[4],
        "source_ip": row[5] or row[7],
        "destination_ip": row[6] or row[8],
        "tcp_source_port": tcp_source_port,
        "tcp_destination_port": tcp_destination_port,
        "udp_source_port": udp_source_port,
        "udp_destination_port": udp_destination_port,
    }
    event.update({key: value for key, value in optional.items() if value is not None and value != ""})
    if payload:
        event["payload_base64"] = base64.b64encode(payload).decode("ascii")
        event["payload_length_bytes"] = len(payload)
        event["payload_original_length_bytes"] = original_payload_length
        event["payload_truncated"] = truncated
    return event


def _port(value: str) -> int | None:
    try:
        return int(value) if value else None
    except ValueError:
        return None


def _decode_payload(value: str) -> bytes:
    if not value:
        return b""
    try:
        return bytes.fromhex(value.replace(":", "").replace(" ", ""))
    except ValueError:
        return b""


def send_batch(events: list[dict], batch_id: str) -> None:
    if not events:
        return
    body = json.dumps({"sensor_id": SENSOR_ID, "batch_id": batch_id, "events": events}, separators=(",", ":")).encode()
    last_error: Exception | None = None
    for attempt in range(3):
        request = Request(
            f"{COLLECTOR_URL}/api/v1/events/batch",
            data=body,
            headers={"Authorization": f"Bearer {SENSOR_TOKEN}", "Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=15) as response:
                result = json.loads(response.read())
            LOG.info("Zapsáno do events: inserted=%s duplicates=%s", result.get("inserted"), result.get("duplicates"))
            return
        except (URLError, TimeoutError, ValueError) as exc:
            last_error = exc
            time.sleep(2**attempt)
    LOG.error("Dávku %s se nepodařilo odeslat po 3 pokusech: %s", batch_id, type(last_error).__name__)


def capture_window() -> None:
    capture_id = uuid4().hex
    command = ["tshark", "-n", "-p", "-l", "-i", INTERFACE, "-a", f"duration:{DURATION}", "-T", "fields", "-E", "separator=|", "-E", "quote=n", "-E", "occurrence=f"]
    for field in FIELDS:
        command.extend(("-e", field))
    if MAX_PACKETS > 0:
        command.extend(("-c", str(MAX_PACKETS)))

    LOG.info("Zahajuji okno capture=%s interface=%s duration=%ss max_packets=%s", capture_id, INTERFACE, DURATION, MAX_PACKETS)
    started = time.monotonic()
    events: list[dict] = []
    batch_number = 0
    packet_count = 0
    process = subprocess.Popen(command, stdout=subprocess.PIPE, text=True, bufsize=1)
    assert process.stdout is not None
    for line in process.stdout:
        row = line.rstrip("\r\n").split("|")
        event = packet_event(row, capture_id)
        if event is None:
            continue
        packet_count += 1
        events.append(event)
        if len(events) >= BATCH_SIZE:
            batch_number += 1
            send_batch(events, f"{capture_id}-{batch_number}")
            events.clear()

    return_code = process.wait()
    if events:
        batch_number += 1
        send_batch(events, f"{capture_id}-{batch_number}")
    LOG.info("Okno dokončeno: packets=%s exit_code=%s elapsed=%.1fs", packet_count, return_code, time.monotonic() - started)
    if return_code != 0:
        raise RuntimeError(f"tshark skončil s kódem {return_code}")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if DURATION <= 0 or INTERVAL <= 0 or DURATION > INTERVAL:
        raise ValueError("CAPTURE_DURATION_SECONDS musí být > 0 a nesmí být větší než CAPTURE_INTERVAL_SECONDS")
    if MAX_PAYLOAD_BYTES <= 0:
        raise ValueError("CAPTURE_MAX_PAYLOAD_BYTES musí být kladné")
    LOG.info("Spuštěno: collector=%s sensor_id=%s", COLLECTOR_URL, SENSOR_ID)
    while True:
        started = time.monotonic()
        try:
            capture_window()
        except Exception as exc:  # noqa: BLE001
            LOG.error("Capture okno selhalo: %s: %s", type(exc).__name__, exc)
        time.sleep(max(0, INTERVAL - (time.monotonic() - started)))


if __name__ == "__main__":
    main()
