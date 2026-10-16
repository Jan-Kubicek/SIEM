# SIEM

Domácí SIEM: **MongoDB** (`mongo_siemdb`) + **collector API** (FastAPI, bulk příjem dat) + **automatické zálohy** + **Portainer** (vizualizace Dockeru). Zdroje dat: ESP32 senzor, síťový scanner, router.

## Rychlý start

```bash
./scripts/gen-secrets.sh            # vytvoří .env s náhodnými hesly a tokeny
docker compose up -d --build
docker compose ps                   # mongo musí být "healthy"
./scripts/smoke-test.sh             # health, bulk zápis, duplicity, 401 bez tokenu
```

Skripty v `scripts/` jsou bash – na Windows spouštěj z Git Bash nebo WSL.

## Porty

| Služba | Port (host) | Výchozí dostupnost | Změna v `.env` | Auth |
|---|---|---|---|---|
| MongoDB | 27017 | jen tento PC (`127.0.0.1`) | `MONGO_BIND_IP` | uživatel + heslo |
| Collector API | 8000 | celá LAN (`0.0.0.0`) | `API_BIND_IP` | Bearer token |
| Portainer (HTTPS) | 9443 | jen tento PC (`127.0.0.1`) | `PORTAINER_BIND_IP` | účet vytvořený při prvním přihlášení |

- Swagger UI collectoru: `http://localhost:8000/docs`
- Portainer: `https://localhost:9443` (účet admin vytvoř **do 5 minut** po prvním startu, jinak se musí kontejner restartovat)

## Přístup z jiných zařízení

1. V `.env` nastav `*_BIND_IP` na LAN IP tohoto PC (např. `192.0.2.50`) nebo `0.0.0.0`.
2. `docker compose up -d`
3. Povol port ve firewallu jen pro domácí podsíť, např. Windows:
   `New-NetFirewallRule -DisplayName "SIEM API" -Direction Inbound -Protocol TCP -LocalPort 8000 -RemoteAddress 192.0.2.0/24 -Action Allow`
   Na Linuxu **ufw publikované porty Dockeru nefiltruje** – bindni port na konkrétní LAN IP nebo použij řetěz `DOCKER-USER`.
4. Compass z jiného PC: `mongodb://siem_reader:HESLO@192.0.2.50:27017/mongo_siemdb?authSource=mongo_siemdb`

Pozor: spojení zatím **není šifrované (bez TLS)** – vhodné jen pro důvěryhodnou LAN. Mimo domov nikdy nevystavuj port 27017 do internetu; použij VPN (WireGuard/Tailscale) nebo SSH tunel.

## Účty a tokeny

| Účet | Práva | Použití |
|---|---|---|
| `siem_root` | správce | jen správa a obnova záloh |
| `siem_app` | readWrite na `mongo_siemdb` | collector, bulk-import |
| `siem_reader` | read na `mongo_siemdb` | Compass, zálohy |
| `SENSOR_TOKEN` | jen zápis dat | ESP32 |
| `API_READ_TOKEN` | jen čtení | dashboard / skripty |

## Bulk příjem dat

```bash
curl -X POST http://localhost:8000/api/v1/events/batch \
  -H "Authorization: Bearer $SENSOR_TOKEN" -H "Content-Type: application/json" \
  -d '{"sensor_id":"esp32-livingroom","batch_id":"batch-000042","events":[
        {"event_id":"esp32-livingroom-000123","timestamp":"2026-10-16T08:40:00Z",
         "event_type":"wifi_observation","bssid":"AA:BB:CC:DD:EE:FF","channel":6,"rssi":-61}]}'
```

- Až `MAX_BATCH_EVENTS` (1000) událostí na dávku, tělo max. `MAX_BODY_BYTES` (5 MB).
- Zápis je idempotentní (upsert podle unikátního `event_id`) – opakovaná dávka nevytvoří duplicity, odpověď říká `inserted` / `duplicates`.
- Velké jednorázové importy ze souborů: `./scripts/bulk-import.sh events data.ndjson`.

Další endpointy: `POST /api/v1/scans`, `GET /api/v1/summary`, `GET /api/v1/events`, `GET /api/v1/alerts`, `GET /health`.

## Zálohy

- Služba `backup` dělá `mongodump` každých `BACKUP_INTERVAL_HOURS` (24 h) do `./backups/` a maže zálohy starší než `BACKUP_RETENTION_DAYS` (14 dní).
- Hned teď: `./scripts/backup-now.sh`
- Obnova: `./scripts/restore.sh backups/mongo_siemdb_<čas>.archive.gz` (přepíše data!)
- `./backups` je mimo git. Pro skutečnou ochranu je kopíruj i na jiný disk/NAS.

## Struktura repozitáře

```
siem/
├── docker-compose.yml
├── .env.example            # šablona (do gitu); .env je v .gitignore
├── mongo/init/             # inicializace DB: kolekce, indexy, uživatelé (jen při prvním startu)
├── collector/              # FastAPI: app/ (routes, schemas, auth, db) + tests/
├── backup/                 # kontejner s mongodump + rotací
├── scripts/                # gen-secrets, smoke-test, backup-now, restore, bulk-import
├── esp32-firmware/         # (připraveno) firmware senzoru
├── scanner/                # (připraveno) Nmap skener sítě
├── docs/                   # dokumentace a návrh
└── backups/                # zálohy (mimo git)
```

## Údržba a řešení problémů

- Init skripty běží **jen při prázdném svazku**. Změna hesel v `.env` stávající uživatele nezmění. Úplný reset (SMAŽE DATA): `docker compose down -v`.
- Testy collectoru bez Dockeru: `cd collector && pip install -r requirements-dev.txt && pytest`
- Chyba `bad interpreter` / `\r` ve skriptech = Windows konce řádků; repozitář to řeší přes `.gitattributes` (`eol=lf`).
- Portainer má přístup k `docker.sock` (= efektivně root na hostiteli), proto je výchozí bind jen na `127.0.0.1`.
- Verze obrazů (`mongo:8.0`, `portainer-ce:lts`) před ostrým provozem připni na konkrétní otestovaný tag.
