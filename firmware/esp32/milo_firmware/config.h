#pragma once

// ---- General settings ---------------------------------------------------
#define DEVICE_NAME          "milo-esp32s3"
#define FIRMWARE_VERSION     "0.1.0"
#define SERVER_PORT          8765      // must match PORT in backend/hardware/protocol.py
#define HEARTBEAT_INTERVAL_MS 2000     // how often to tell the laptop "I am alive"
#define WIFI_TIMEOUT_MS      30000     // restart the board if Wi-Fi fails this long

// ---- Pin assignments ----------------------------------------------------
// NOT FINALIZED. Do NOT fill these in until the wiring is verified
// (see docs/milohardware.md, section 7).
// Never use GPIO 26-32 (flash) or 35-37 (PSRAM) on the ESP32-S3-N16R8.
//
// #define PIN_MIC_SCK   -1
// #define PIN_MIC_WS    -1
// #define PIN_MIC_SD    -1
// #define PIN_AMP_BCLK  -1
// #define PIN_AMP_LRC   -1
// #define PIN_AMP_DIN   -1
// #define PIN_OLED_SDA  -1
// #define PIN_OLED_SCL  -1
