# MILO — ESP32 ↔ Laptop Protocol (v0.1)

Status: **draft, partly implemented.** Only the connection, `hello`, `heartbeat`
and the test messages have been written. Nothing here has been tested on real
ESP32 hardware yet.

## Connection

- Transport: **WebSocket** over local Wi-Fi.
- The **laptop is the server** (`ws://<laptop-ip>:8765/`), the **ESP32 is the client**.
- Port is defined in `backend/hardware/protocol.py` (`PORT`) and in
  `firmware/esp32/milo_firmware/config.h` (`SERVER_PORT`). Keep them equal.
- Only one ESP32 at a time. If a new connection arrives, it replaces the old one.
- The ESP32 reconnects automatically every 5 seconds if the connection drops.

## Frame types

| WebSocket frame | Content |
|---|---|
| Text | One JSON object with a `"type"` field |
| Binary | Raw microphone audio (ESP32 → laptop) |

## Audio format (binary frames)

- PCM, signed 16-bit little-endian, **mono, 16 000 Hz**.
- Planned chunk size: 20 ms = 320 samples = 640 bytes.
- Audio direction laptop → ESP32 (speaker) is **not defined yet**.

## JSON messages: ESP32 → laptop

| type | Fields | Meaning |
|---|---|---|
| `hello` | `device`, `firmware`, `psram` | Sent once after connecting |
| `heartbeat` | `uptime_ms`, `rssi` | Sent every 2 s |
| `sensor` | `name`, `value` | Sensor reading (not used until sensors are confirmed) |

## JSON messages: laptop → ESP32

| type | Fields | Meaning |
|---|---|---|
| `welcome` | `server` | Reply to `hello` |
| `display` | `text` | Text for the OLED (OLED not implemented yet) |

## Rules

- Unknown message types must be ignored, not treated as errors.
- Add every new message type to this file **before** using it in code.
