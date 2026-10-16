# ESP32 firmware

Sem patří firmware senzoru (Wi-Fi/BLE). Posílá dávky na `POST http://<IP_PC>:8000/api/v1/events/batch`
s hlavičkou `Authorization: Bearer <SENSOR_TOKEN>`. Formát dávky viz hlavní README.
