// Hodnoty se čtou z proměnných prostředí (process.env funguje v mongo shellu),
// takže hesla se nikdy nevkládají do řetězců ani do repozitáře.
const dbName = process.env.MONGO_DB;
const siem = db.getSiblingDB(dbName);

// 1) kolekce
const existing = siem.getCollectionNames();
["events", "network_scans", "devices", "alerts"].forEach((name) => {
  if (!existing.includes(name)) siem.createCollection(name);
});

// 2) indexy
siem.events.createIndex({ event_id: 1 }, { unique: true });
siem.events.createIndex({ timestamp: -1 });
siem.events.createIndex({ event_type: 1, timestamp: -1 });
siem.events.createIndex({ sensor_id: 1, timestamp: -1 });
siem.network_scans.createIndex({ scan_id: 1 }, { unique: true });
siem.network_scans.createIndex({ scan_time: -1 });
siem.devices.createIndex({ device_key: 1 }, { unique: true });
siem.alerts.createIndex({ created_at: -1 });

// 3) uživatelé – "reader" musí být POSLEDNÍ (healthcheck na něm závisí)
function ensureUser(user, pwd, roles) {
  if (siem.getUser(user)) {
    print(`[init] uživatel ${user} už existuje`);
    return;
  }
  siem.createUser({ user, pwd, roles });
  print(`[init] vytvořen uživatel ${user}`);
}

ensureUser(process.env.MONGO_APP_USER, process.env.MONGO_APP_PASSWORD,
  [{ role: "readWrite", db: dbName }]);
ensureUser(process.env.MONGO_READER_USER, process.env.MONGO_READER_PASSWORD,
  [{ role: "read", db: dbName }]);
