"""
Tichy ARP sken domaci LAN site -> ulozi vysledek do MongoDB (kolekce network_scans).

INSTALACE (PowerShell JAKO SPRAVCE):
    1) Npcap: https://npcap.com/#download  (zaskrtni "WinPcap API-compatible Mode")
    2) pip install scapy pymongo

NASTAVENI: uprav 3 hodnoty hned pod timto komentarem.

SPUSTENI (PowerShell JAKO SPRAVCE - ARP sken potrebuje raw sockets):
    python arp_scan.py
"""

import socket
import os
from datetime import datetime, timezone
from uuid import uuid4

from scapy.all import ARP, Ether, srp
from pymongo import MongoClient

# ───────────────────────── NASTAVENI ─────────────────────────
SUBNET = os.getenv("SCAN_SUBNET", "192.0.2.0/24")      # tvoje sit, zjistis pres ipconfig (IPv4 Address + Subnet Mask)
MONGO_PASSWORD = os.getenv("MONGO_APP_PASSWORD", "")  # načítá se z proměnné prostředí MONGO_APP_PASSWORD (např. ze .env)
MONGO_HOST = "127.0.0.1"       # pokud mas v .env MONGO_BIND_IP jinou nez 127.0.0.1, dej ji sem
# ───────────────────────────────────────────────────────────────


def arp_scan(subnet: str) -> list[dict]:
    pkt = Ether(dst="ff:ff:ff:ff:ff:ff") / ARP(pdst=subnet)
    answered, _ = srp(pkt, timeout=3, retry=1, verbose=False)
    devices = []
    for sent, received in answered:
        ip = received.psrc
        mac = received.hwsrc.upper()
        try:
            hostname = socket.gethostbyaddr(ip)[0]
        except (socket.herror, socket.gaierror):
            hostname = None
        devices.append({"ip": ip, "mac": mac, "hostname": hostname})
    return devices


def main() -> None:
    print(f"Skenuji {SUBNET} ...")
    devices = arp_scan(SUBNET)
    print(f"Nalezeno {len(devices)} zarizeni.")

    now = datetime.now(timezone.utc)
    scan = {
        "scan_id": f"lan-{now.strftime('%Y%m%dT%H%M%SZ')}-{uuid4().hex[:6]}",
        "scan_time": now,
        "target": SUBNET,
        "devices_total": len(devices),
        "devices": devices,
    }

    # username/password jako samostatne parametry (ne v retezci) - resi to problem se
    # specialnimi znaky jako & nebo @ v hesle, ktere by se jinak musely escapovat.
    client = MongoClient(
        MONGO_HOST, 27017,
        username="siem_app", password=MONGO_PASSWORD,
        authSource="mongo_siemdb",
    )
    client["mongo_siemdb"].network_scans.insert_one(scan)
    print(f"Ulozeno do network_scans jako {scan['scan_id']}")


if __name__ == "__main__":
    main()
