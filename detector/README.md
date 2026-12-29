# Detector – vyhodnocování pravidel a alerting

Kontejner `siem_detector` čte `rules/rules.yaml`, pravidla vyhodnocuje proti datům
v Mongu (kolekce `events`, `devices`) a shody ukládá do `alerts`. Opakovaná shoda
stejného pravidla u stejné entity NEvytváří nový alert, jen obnoví `last_seen` a
zvýší `hit_count` – jinak by jedna otevřená síť zaplavila `alerts` novým dokumentem
při každém běhu.

## Typy pravidel (`type` v rules.yaml)

- **new_value** – alert při PRVNÍM výskytu nové hodnoty pole (`field`) v `collection`.
  Příklad: nová SSID, kterou ESP32 ještě neviděl (možný rogue AP).
- **threshold** – alert, když `field` překročí `value` (`operator`: `>=` `>` `<=` `<` `==`).
  Příklad: BLE zařízení se silným signálem (fyzicky blízko).
- **rate** – alert, když počet dokumentů za posledních `window_minutes` (volitelně
  po skupinách `group_by`) dosáhne `threshold`. Příklad: opakované připojení zařízení.
- **distinct_rate** – alert, když jedna skupina během `window_minutes` dosáhne
  počtu unikátních hodnot `distinct_field`. Příklad: jedna IP osloví mnoho cílových portů.

Společné klíče: `id`, `description`, `severity` (`low`/`medium`/`high`), `enabled`,
`collection`, `match` (filtr), `time_field` (výchozí `timestamp`; u kolekce `devices`
použij `last_seen`, protože tam `timestamp` není).

## Přidání pravidla

Uprav `rules/rules.yaml` a restartuj kontejner:
```powershell
docker compose restart detector
```
Žádný rebuild, žádná změna kódu – `rules/` je připojená jako read-only svazek.

## Správa alertů

`alerts_cli.py` v kořeni projektu (`pip install pymongo PyYAML`):
```powershell
python alerts_cli.py list
python alerts_cli.py show <alert_key>
python alerts_cli.py ack <alert_key>
python alerts_cli.py close <alert_key>
python alerts_cli.py rules
```

## Testy

```powershell
cd detector
pip install -r requirements-dev.txt
pytest
```
