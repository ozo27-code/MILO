/*
  MILO firmware - step 1: connection test only

  What it does:
    - checks that the PSRAM and flash are detected
    - connects to Wi-Fi
    - connects to the laptop's WebSocket server
    - sends "hello" once, then a "heartbeat" every 2 seconds
    - prints everything it receives from the laptop to the Serial Monitor

  What it does NOT do yet: microphone, speaker, OLED, sensors.

  Required library (Arduino IDE -> Library Manager):
    "WebSockets" by Markus Sattler
*/

#include <WiFi.h>
#include <WebSocketsClient.h>

#include "config.h"
#include "secrets.h"

WebSocketsClient ws;
bool wsConnected = false;
unsigned long lastHeartbeat = 0;

void sendHello() {
  String msg = "{\"type\":\"hello\",\"device\":\"";
  msg += DEVICE_NAME;
  msg += "\",\"firmware\":\"";
  msg += FIRMWARE_VERSION;
  msg += "\",\"psram\":";
  msg += String(psramFound() ? ESP.getPsramSize() : 0);
  msg += "}";
  ws.sendTXT(msg);
}

void sendHeartbeat() {
  String msg = "{\"type\":\"heartbeat\",\"uptime_ms\":";
  msg += String(millis());
  msg += ",\"rssi\":";
  msg += String(WiFi.RSSI());
  msg += "}";
  ws.sendTXT(msg);
}

void onWsEvent(WStype_t type, uint8_t *payload, size_t length) {
  switch (type) {
    case WStype_DISCONNECTED:
      Serial.println("[WS] Disconnected from laptop");
      wsConnected = false;
      break;
    case WStype_CONNECTED:
      Serial.println("[WS] Connected to laptop");
      wsConnected = true;
      sendHello();
      break;
    case WStype_TEXT:
      Serial.print("[WS] From laptop: ");
      Serial.println((char *)payload);
      break;
    default:
      break;
  }
}

void connectWifi() {
  Serial.printf("[WiFi] Connecting to %s ", WIFI_SSID);
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);

  unsigned long start = millis();
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
    if (millis() - start > WIFI_TIMEOUT_MS) {
      Serial.println("\n[WiFi] Failed. Check name/password (2.4 GHz only). Restarting...");
      ESP.restart();
    }
  }
  Serial.printf("\n[WiFi] Connected. ESP32 IP: %s\n", WiFi.localIP().toString().c_str());
}

void setup() {
  Serial.begin(115200);
  delay(1500);  // give the Serial Monitor time to open

  Serial.println();
  Serial.println("=== MILO firmware " FIRMWARE_VERSION " ===");
  Serial.printf("Flash size: %u MB\n", (unsigned)(ESP.getFlashChipSize() / (1024 * 1024)));
  if (psramFound()) {
    Serial.printf("PSRAM: OK (%u MB)\n", (unsigned)(ESP.getPsramSize() / (1024 * 1024)));
  } else {
    Serial.println("PSRAM: NOT FOUND - check Tools -> PSRAM = OPI PSRAM");
  }

  connectWifi();

  ws.begin(SERVER_HOST, SERVER_PORT, "/");
  ws.onEvent(onWsEvent);
  ws.setReconnectInterval(5000);
  ws.enableHeartbeat(15000, 3000, 2);
  Serial.printf("[WS] Connecting to ws://%s:%d/\n", SERVER_HOST, SERVER_PORT);
}

void loop() {
  ws.loop();

  if (wsConnected && millis() - lastHeartbeat >= HEARTBEAT_INTERVAL_MS) {
    lastHeartbeat = millis();
    sendHeartbeat();
  }
}
