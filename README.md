# SIEM

Domácí, plně kontejnerizovaný systém pro sběr, uložení a vizualizaci bezpečnostních událostí.
**Zdroje dat** (router, síťový scanner, volitelně metadata z Wireshark/tshark) → **Collector API** (FastAPI) → **MongoDB** → **Metabase** dashboardy,
vše s automatickými zálohami a oddělenými oprávněními.

Architekturu jsem navrhl sám, implementaci jsem dělal s pomocí AI (vibe-coding). Cílem bylo prakticky si vyzkoušet
kontejnerizaci a návrh s ohledem na bezpečnost, ne vytvořit produkční SIEM (viz [Známá omezení](#známá-omezení)).

![Architektura](docs/siem-architecture.png)

## Komponenty

| Služba | Úloha |
|---|---|
| `mongo` (MongoDB 4.4) | Úložiště událostí. Vynucené přihlášení, init skript vytváří kolekce, indexy a uživatele; zvolená kvůli kompatibilitě se staršími CPU bez AVX |
| `collector` (FastAPI) | Bulk příjem dat ze senzorů, autentizace tokeny, limity velikosti dávky i těla požadavku |
| `router-collector` | Volitelně čte připojená zařízení z podporovaného TP-Link routeru a zapisuje změny do `devices` a `events` |
| `lan-scanner` | Volitelný pravidelný ARP sken vlastní IPv4 LAN; ukládá nálezy do `network_scans` a `devices` přes Collector API |
| `wireshark-capture` | Volitelný profil s `tshark`; ukládá metadata, porty a omezený payload viditelných paketů do `events`, bez publikovaného portu |
| `metabase` + `metabase_db` (PostgreSQL 16) | Dashboardy a analytika nad daty v MongoDB. Metabase si vlastní data drží v Postgresu |
| `mongo-express` | Webový prohlížeč dat (read-only účet, basic auth) |
| `backup` | `mongodump` v intervalu s rotací starých záloh |
| `metabase_db_backup` | Pravidelný `pg_dump` databáze Metabase (dashboardy, uživatelé, nastavení) |
| `portainer` | Vizualizace a správa Dockeru |

MongoDB 4.4 je po konci podpory. Použij ji jen na důvěryhodném domácím serveru, nevystavuj databázi do internetu a plánuj migraci na AVX kompatibilní hardware.

## Rychlý start

```bash
./scripts/gen-secrets.sh            # vytvoří .env s náhodnými hesly a tokeny
docker compose up -d --build
docker compose ps                   # mongo musí být "healthy"
./scripts/smoke-test.sh             # health, bulk zápis, duplicity, 401 bez tokenu
```

Skripty v `scripts/` jsou bash. Na Windows je spouštěj z Git Bash nebo WSL.
Ručně: `cp .env.example .env` (Windows: `copy .env.example .env`) a vyplň všechny hodnoty.
Tajemství generuj příkazy `openssl rand -base64 32` nebo `openssl rand -hex 32`.

První start Metabase trvá 1 až 3 minuty. Admin účet v ní vytvoř hned po spuštění, dokud ho nikdo jiný nevytvoří před tebou.

## Porty

| Služba | Port (host) | Výchozí dostupnost | Změna v `.env` | Auth |
|---|---|---|---|---|
| MongoDB | 27017 | jen tento PC (`127.0.0.1`) | `MONGO_BIND_IP` | uživatel + heslo |
| Collector API | 8000 | celá LAN (`0.0.0.0`) | `API_BIND_IP` | Bearer token |
| Metabase | 3000 | jen tento PC (`127.0.0.1`) | `METABASE_BIND_IP`, `METABASE_PORT` | účet vytvořený při prvním přihlášení |
| mongo-express | 8081 | jen tento PC (`127.0.0.1`) | `ME_BIND_IP`, `ME_PORT` | basic auth (`ME_USER` / `ME_PASSWORD`) |
| Portainer (HTTPS) | 9443 | jen tento PC (`127.0.0.1`) | `PORTAINER_BIND_IP` | účet vytvořený při prvním přihlášení |

PostgreSQL Metabase se na hostitele nepublikuje, je dostupný jen uvnitř Docker sítě.
Wireshark/tshark služba také nepublikuje žádný port, takže nekoliduje s AI asistentem na `5173` ani Jellyfinem na `8096`.

- Swagger UI collectoru: `http://localhost:8000/docs`
- Metabase: `http://localhost:3000`
- mongo-express: `http://localhost:8081`
- Portainer: `https://localhost:9443` (účet admin vytvoř **do 5 minut** po prvním startu, jinak se musí kontejner restartovat)

## Přístup z jiných zařízení

1. V `.env` nastav `*_BIND_IP` na LAN IP tohoto PC (např. `192.0.2.50`) nebo `0.0.0.0`.
2. `docker compose up -d`
3. Povol port ve firewallu jen pro domácí podsíť, např. Windows:
   `New-NetFirewallRule -DisplayName "SIEM API" -Direction Inbound -Protocol TCP -LocalPort 8000 -RemoteAddress 192.0.2.0/24 -Action Allow`
   Na Linuxu **ufw publikované porty Dockeru nefiltruje**. Bindni port na konkrétní LAN IP nebo použij řetěz `DOCKER-USER`.
4. Compass z jiného PC: `mongodb://siem_reader:HESLO@192.0.2.50:27017/mongo_siemdb?authSource=mongo_siemdb`

Pozor: spojení zatím **není šifrované (bez TLS)**, vhodné jen pro důvěryhodnou LAN. Mimo domov nikdy nevystavuj port 27017 do internetu.
Použij VPN (WireGuard/Tailscale) nebo SSH tunel. Metabase a mongo-express nech na `127.0.0.1` a přistupuj k nim přes SSH tunel:
`ssh -L 3000:localhost:3000 -L 8081:localhost:8081 uzivatel@server`.

## Účty a tokeny

| Účet | Práva | Použití |
|---|---|---|
| `siem_root` | správce | jen správa a obnova záloh |
| `siem_app` | readWrite na `mongo_siemdb` | collector, bulk-import |
| `siem_reader` | read na `mongo_siemdb` | Compass, zálohy, Metabase, mongo-express |
| `SENSOR_TOKEN` | jen zápis dat | router collector, LAN scanner, Wireshark/tshark a případné senzory |
| `API_READ_TOKEN` | jen čtení | dashboard / skripty |

Další tajemství v `.env`:

| Proměnná | K čemu |
|---|---|
| `METABASE_DB_PASSWORD` | heslo k PostgreSQL, ve kterém Metabase drží svá data |
| `METABASE_ENCRYPTION_KEY` | šifruje hesla k připojeným databázím uložená v Metabase. **Po nasazení neměnit a zálohovat** |
| `METABASE_SESSION_SECRET` | podepisuje session klíče Metabase |
| `ME_USER`, `ME_PASSWORD`, `ME_SECRET` | přihlášení do mongo-express a podpis jeho cookies |

## Bulk příjem dat

```bash
curl -X POST http://localhost:8000/api/v1/events/batch \
  -H "Authorization: Bearer $SENSOR_TOKEN" -H "Content-Type: application/json" \
  -d '{"sensor_id":"router-site","batch_id":"batch-000042","events":[
        {"event_id":"router-site-000123","timestamp":"2026-10-16T08:40:00Z",
         "event_type":"router_clients_snapshot","clients_total":8,"wifi_clients_total":6,"wired_total":2}]}'
```

- Až `MAX_BATCH_EVENTS` (1000) událostí na dávku, tělo max. `MAX_BODY_BYTES` (5 MB).
- Zápis je idempotentní (upsert podle unikátního `event_id`). Opakovaná dávka nevytvoří duplicity, odpověď říká `inserted` / `duplicates`.
- Velké jednorázové importy ze souborů: `./scripts/bulk-import.sh events data.ndjson`.

Další endpointy: `POST /api/v1/scans`, `GET /api/v1/summary`, `GET /api/v1/events`, `GET /api/v1/alerts`, `GET /health`.

## Sběr z routeru a Wireshark/tshark

### Router

Služba `router-collector` už pravidelně čte připojená zařízení z routeru TP-Link podporovaného knihovnou `tplinkrouterc6u`.
Do `.env` nastav `ROUTER_URL`, `ROUTER_USER`, `ROUTER_PASSWORD` a `ROUTER_POLL_INTERVAL_SECONDS`; interval je v sekundách.
Zapisuje změny připojení/odpojení i periodický souhrn do připravených kolekcí `devices` a `events`.
U jiných značek/modelů routeru tato integrace nemusí fungovat.

### Wireshark na serveru

Na serveru bez grafického prostředí se používá `tshark`, příkazová část Wiresharku. Instalace je součástí image a proběhne přes Docker:

```bash
bash scripts/install-wireshark.sh
bash scripts/wireshark-capture.sh start
bash scripts/wireshark-capture.sh status
bash scripts/wireshark-capture.sh logs
bash scripts/wireshark-capture.sh stop
```

Sběr je ve výchozím stavu vypnutý. Příkaz `start` jej zapne; `stop` jej vypne. Rozvrh nastav v `.env` přes `WIRESHARK_CAPTURE_DURATION_SECONDS` (délka jednoho okna), `WIRESHARK_CAPTURE_INTERVAL_SECONDS` (čas mezi začátky oken), `WIRESHARK_INTERFACE` a `WIRESHARK_MAX_PACKETS_PER_WINDOW`. Výchozí režim snímá nejvýše 1000 paketů po dobu 30 sekund každých 5 minut. Po změně hodnot službu restartuj příkazem `bash scripts/wireshark-capture.sh restart`.

Do MongoDB se ukládají čas, protokol, délka, MAC/IP adresy a číselné zdrojové/cílové porty. Payload se ukládá jako Base64, nejvýše prvních `WIRESHARK_MAX_PAYLOAD_BYTES` bajtů z každého paketu (výchozí limit 4096). Payload může obsahovat citlivý obsah spojení; omez přístup k SIEM databázi a nastav limit podle potřeby. Služba nemá publikované porty. `WIRESHARK_INTERFACE=any` sleduje provoz viditelný serveru; běžná síťová karta neuvidí všechen provoz ostatních zařízení v přepínané LAN. Pro úplný přehled LAN je potřeba export logů routeru nebo port mirroring na routeru/switchi.

Sběr lze prohlížet v Metabase nad kolekcí `events`, například filtrem `event_type = packet_metadata` nebo `sensor_id = wireshark-server`.

### Zařízení a sken vlastní LAN

Pro naplnění `network_scans` a `devices` zapni pravidelný ARP skener:

```bash
bash scripts/lan-scan.sh start
bash scripts/lan-scan.sh status
bash scripts/lan-scan.sh logs
```

Výchozí cíl je `192.168.0.0/24`, interval 300 sekund. Uprav `LAN_SCAN_SUBNET` podle vlastní sítě; skener záměrně odmítne rozsah větší než 4096 IPv4 adres. Kontejner používá host networking a `NET_RAW`, aby mohl vysílat ARP dotazy. Nálezy odesílá přes Collector API; nevyžaduje přímý přístup skeneru do MongoDB. ARP uvidí jen zařízení ve stejné L2 síti, ne klienty oddělené VLAN nebo routerem.

`devices` může současně plnit podporovaný TP-Link router collector. Ten nastav přes `ROUTER_URL`, `ROUTER_USER` a `ROUTER_PASSWORD` v `.env`.

Detektor pravidelně vyhodnocuje `rules/rules.yaml`. První pozorované zdrojové/cílové IP a porty, nová zařízení z ARP skeneru a nová zařízení z routeru vytvářejí záznamy v `alerts`. Pravidlo `packet_port_scan` upozorní na jednu IP, která během 15 minut osloví alespoň 20 různých cílových portů; `packet_host_scan` hledá alespoň 25 různých cílových IP. Jde o výchozí heuristiky, které mohou upozornit i na běžný provoz a mají se doladit podle prostředí. `rule_state` je interní stav pro průběžná pravidla a vytváří ho detektor automaticky.

## Dashboardy v Metabase

Metabase se k MongoDB připojuje jako zdroj dat jen pro čtení.
*Admin settings → Databases → Add database → MongoDB* a vyplň:

| Pole | Hodnota |
|---|---|
| Host | `mongo` (název služby v Docker síti, ne `localhost`) |
| Port | `27017` |
| Database name | hodnota `MONGO_DB` (výchozí `mongo_siemdb`) |
| Username / Password | účet `siem_reader` |
| Authentication database | `mongo_siemdb` |

Složitější dotazy píšeš jako *Native query* (agregační pipeline v JSON). Pokud jsou kolekce prázdné, spusť po příchodu dat
*Sync database schema now* a *Re-scan field values now*.

## Zálohy

- **MongoDB**: služba `backup` dělá `mongodump` každých `BACKUP_INTERVAL_HOURS` (24 h) do `./backups/` a maže zálohy starší než `BACKUP_RETENTION_DAYS` (14 dní).
  - Hned teď: `./scripts/backup-now.sh`
  - Obnova: `./scripts/restore.sh backups/mongo_siemdb_<čas>.archive.gz` (přepíše data!)
- **Metabase (PostgreSQL)**: služba `metabase_db_backup` dělá `pg_dump` ve formátu `custom` do `./backups-metabase/` se stejným intervalem a retencí. První záloha vznikne hned po startu.
  Obnova:
  ```bash
  docker compose stop metabase
  docker compose cp backups-metabase/metabase_<čas>.dump metabase_db:/tmp/restore.dump
  docker compose exec metabase_db pg_restore -U metabase -d metabase --clean --if-exists --no-owner /tmp/restore.dump
  docker compose start metabase
  ```
- `./backups` a `./backups-metabase` jsou mimo git. Pro skutečnou ochranu je kopíruj i na jiný disk/NAS.
- Zálohu Metabase přečteš jen s původním `METABASE_ENCRYPTION_KEY`. Ulož si `.env` bezpečně.

## Bezpečnostní návrh

- **Nejmenší oprávnění**: collector zapisuje účtem `siem_app`, Metabase, mongo-express a zálohy čtou účtem `siem_reader` (jen čtení). Samostatné tokeny pro zápis a čtení API
- **Autentizace všude**: MongoDB `--auth`, tokeny pro API, přihlášení do webových rozhraní
- **Limity požadavků** na collectoru (velikost dávky i těla)
- **Malá útočná plocha**: MongoDB, Metabase, mongo-express i Portainer jsou ve výchozím stavu jen na `127.0.0.1`
- **Tajemství** jsou v `.env` (mimo git), Metabase šifruje uložená hesla k připojeným databázím
- **Idempotentní příjem** událostí chrání před duplicitami při opakovaném odeslání dávky
- **Healthchecky a pořadí startu**: služby startují až po zdravých závislostech

## Známá omezení

Uvádím je záměrně:

- **Bez TLS** na collector API, které navíc ve výchozím stavu poslouchá na všech rozhraních (`API_BIND_IP=0.0.0.0`)
- **Společný token pro všechny senzory** místo tokenu na každý senzor
- **Portainer** má přístup k `docker.sock`, což je při kompromitaci efektivně root na hostiteli. Proto je jen na `127.0.0.1`
- **Zálohy** jsou na stejném stroji. Kopíruj je i mimo něj
- **Pokročilá detekční pravidla a notifikace** (Telegram/e-mail) zatím chybí
- Obrazy `latest` (Metabase, mongo-express) je před ostrým provozem vhodné připnout na konkrétní verzi

## Plány dalšího rozvoje

1. Detekční pravidla (brute force, výpadek senzoru, hodnoty mimo rozsah) s upozorněním přes Telegram nebo e-mail
2. TLS přes reverse proxy, tokeny pro každý senzor, rate limiting
3. **AI analytik**: agent, který vyhodnocuje alerty a logy, s možností zvolit libovolný model (včetně lokálního)
4. Normalizace událostí, indexy a retence (TTL)
5. CI (lint, testy, skenování obrazů)

## Struktura repozitáře

```
siem/
├── docker-compose.yml
├── .env.example            # šablona (do gitu); .env je v .gitignore
├── mongo/init/             # inicializace DB: kolekce, indexy, uživatelé (jen při prvním startu)
├── collector/              # FastAPI: app/ (routes, schemas, auth, db) + tests/
├── backup/                 # kontejner s mongodump + rotací
├── scripts/                # gen-secrets, smoke-test, backup-now, restore, bulk-import, Wireshark capture
├── esp32-firmware/         # volitelný/legacy firmware senzoru
├── scanner/                # síťový scanner
├── lan-scanner/            # volitelný Linux ARP scanner v Dockeru
├── wireshark-capture/      # volitelný tshark sběr metadat bez hostitelských portů
├── docs/                   # dokumentace, návrh a diagram architektury
└── backups/                # zálohy (mimo git)
```

## Údržba a řešení problémů

- Init skripty MongoDB běží **jen při prázdném svazku**. Změna hesel v `.env` stávající uživatele nezmění. Úplný reset (SMAŽE DATA): `docker compose down -v`.
- **PostgreSQL Metabase** si heslo pamatuje ve svém svazku z prvního startu. Když po něm změníš `METABASE_DB_PASSWORD`, Metabase se nepřipojí (v logu `password authentication failed`).
  Smaž jen svazek Metabase: `docker compose down` a pak `docker volume rm siem_metabase_db_data`. Nepoužívej `down -v`, ten smaže i data MongoDB.
- Metabase nejde otevřít: zkontroluj `docker compose ps` a `docker compose logs metabase`. Úspěšný start končí hláškou `Metabase Initialization COMPLETE`.
- Pokud první start MongoDB 4.4 skončil chybou z inicializačního skriptu, aktualizuj repozitář a spusť inicializaci existujícího svazku ručně: `sudo docker compose exec mongo bash /docker-entrypoint-initdb.d/01-init.sh`. Skript bezpečně doplní kolekce, indexy a aplikační účty; potom spusť `sudo docker compose up -d --build`.
- Změny v `.env` se projeví až po `docker compose up -d`.
- Testy collectoru bez Dockeru: `cd collector && pip install -r requirements-dev.txt && pytest`
- Chyba `bad interpreter` / `\r` ve skriptech = Windows konce řádků. Repozitář to řeší přes `.gitattributes` (`eol=lf`).
- Portainer má přístup k `docker.sock` (= efektivně root na hostiteli), proto je výchozí bind jen na `127.0.0.1`.
- Verze obrazů (`mongo:4.4.29`, `portainer-ce:lts`, Metabase, mongo-express) před ostrým provozem připni na konkrétní otestovaný tag.
