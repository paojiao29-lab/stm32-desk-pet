/*
 * DeskPet ESP-01 bridge firmware v1.2 (diagnostics build).
 * Same UART/MQTT protocol as v1/v1.1; only WiFi bring-up logging and
 * retry timing changed. DBG: lines are ignored by the STM32 parser.
 *
 *
 * The ESP-01 owns WiFi + MQTT; the STM32 only speaks text lines
 * over UART (115200, 8N1):
 *   ESP -> STM32 : CMD:forward / CMD:forward:hold / TTS:<text> / PING
 *   STM32 -> ESP : STATUS:<name> / ASR:<command word>
 *
 * MQTT topics (DEVICE_ID = pet001):
 *   subscribe deskpet/pet001/cmd       payload: forward, hello, ...
 *   subscribe deskpet/pet001/tts_text  payload: reply text
 *   publish   deskpet/pet001/status    online / offline / <action>
 *   publish   deskpet/pet001/asr_text  recognised voice command word
 *
 * Requires the PubSubClient library (Arduino Library Manager).
 */
#include <ESP8266WiFi.h>
#include <PubSubClient.h>
#include "config.h"

static const char *TOPIC_CMD    = "deskpet/" DEVICE_ID "/cmd";
static const char *TOPIC_TTS    = "deskpet/" DEVICE_ID "/tts_text";
static const char *TOPIC_STATUS = "deskpet/" DEVICE_ID "/status";
static const char *TOPIC_ASR    = "deskpet/" DEVICE_ID "/asr_text";
static const char *CLIENT_ID    = "deskpet_esp_" DEVICE_ID;

WiFiClient wifiClient;
PubSubClient mqtt(wifiClient);

static char lineBuf[384];
static size_t lineLen = 0;
static unsigned long lastReconnect = 0;
static unsigned long lastWiFiAttempt = 0;
static unsigned long lastWiFiStatusPrint = 0;
static bool wifiWasConnected = false;

static void onMqtt(char *topic, byte *payload, unsigned int len) {
  if (strcmp(topic, TOPIC_CMD) == 0) {
    Serial.print("CMD:");
    Serial.write(payload, len);
    Serial.print("\n");
  } else if (strcmp(topic, TOPIC_TTS) == 0) {
    if (len > 300) len = 300;  // keep the STM32 line buffer safe
    Serial.print("TTS:");
    Serial.write(payload, len);
    Serial.print("\n");
  }
}

static void handleStm32Line(char *line) {
  if (strncmp(line, "STATUS:", 7) == 0) {
    mqtt.publish(TOPIC_STATUS, line + 7, false);
  } else if (strncmp(line, "ASR:", 4) == 0) {
    mqtt.publish(TOPIC_ASR, line + 4, false);
  }
  // anything else (boot noise etc.) is ignored
}

static bool connectMqtt() {
  // Last-will: broker publishes retained "offline" if we drop.
  if (!mqtt.connect(CLIENT_ID, TOPIC_STATUS, 1, true, "offline")) {
    return false;
  }
  mqtt.subscribe(TOPIC_CMD, 1);
  mqtt.subscribe(TOPIC_TTS, 1);
  mqtt.publish(TOPIC_STATUS, "online", true);
  Serial.println("DBG:MQTT connected");
  Serial.print("PING\n");  // ask STM32 to report itself too
  return true;
}

void setup() {
  Serial.begin(115200);
  delay(100);
  Serial.println("DBG:boot");
  WiFi.mode(WIFI_STA);
  WiFi.persistent(false);
  WiFi.setAutoReconnect(true);
  // One scan before connecting, so the serial log can tell apart
  // "this 2.4 GHz network is not visible at all" (wrong band, out of
  // range, or a hidden SSID) from "visible but association/DHCP or
  // the password failed". The SSID itself is never printed.
  int found = WiFi.scanNetworks();
  bool ssidVisible = false;
  for (int i = 0; i < found; i++) {
    if (WiFi.SSID(i) == WIFI_SSID) {
      ssidVisible = true;
      Serial.print("DBG:scan ssid_visible=1 rssi=");
      Serial.print(WiFi.RSSI(i));
      Serial.print(" channel=");
      Serial.println(WiFi.channel(i));
      break;
    }
  }
  if (!ssidVisible) {
    Serial.print("DBG:scan ssid_visible=0 networks_seen=");
    Serial.println(found < 0 ? 0 : found);
  }
  WiFi.scanDelete();
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  lastWiFiAttempt = millis();
  lastWiFiStatusPrint = millis();
  mqtt.setServer(MQTT_BROKER, MQTT_PORT);
  mqtt.setCallback(onMqtt);
  mqtt.setBufferSize(1024);
  mqtt.setKeepAlive(60);
}

void loop() {
  if (WiFi.status() != WL_CONNECTED) {
    wifiWasConnected = false;
    unsigned long now = millis();
    // Report progress every 5 s so a stuck connection is visible in
    // the log, but give association/DHCP a full 20 s before retrying:
    // restarting the attempt every 500 ms (the v1 bug) can prevent it
    // from ever completing. Retry with begin() rather than
    // reconnect(), since persistent storage is off.
    if (now - lastWiFiStatusPrint > 5000) {
      lastWiFiStatusPrint = now;
      Serial.print("DBG:WiFi status=");
      Serial.println((int)WiFi.status());
    }
    if (now - lastWiFiAttempt > 20000) {
      lastWiFiAttempt = now;
      WiFi.disconnect(false);
      WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
    }
    delay(100);
    return;
  }
  if (!wifiWasConnected) {
    wifiWasConnected = true;
    Serial.print("DBG:WiFi connected IP=");
    Serial.println(WiFi.localIP());
  }
  if (!mqtt.connected()) {
    unsigned long now = millis();
    if (now - lastReconnect > 3000) {
      lastReconnect = now;
      if (!connectMqtt()) {
        Serial.print("DBG:MQTT failed state=");
        Serial.println(mqtt.state());
      }
    }
  } else {
    mqtt.loop();
  }

  while (Serial.available() > 0) {
    char ch = (char)Serial.read();
    if (ch == '\n' || ch == '\r') {
      if (lineLen > 0) {
        lineBuf[lineLen] = '\0';
        lineLen = 0;
        if (mqtt.connected()) handleStm32Line(lineBuf);
      }
    } else if (lineLen < sizeof(lineBuf) - 1) {
      lineBuf[lineLen++] = ch;
    } else {
      lineLen = 0;
    }
  }
}
