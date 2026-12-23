// Minimal ESP32-CAM firmware for the Alzheimer Assistant.
// STATUS: IMPLEMENTED – NOT HARDWARE VALIDATED.
//
// Responsibilities (only): camera init, Wi-Fi, HTTP snapshot, MJPEG stream, status JSON.
//   http://<ip>/capture   -> one JPEG               (ESP32_CAM_SNAPSHOT_URL)
//   http://<ip>:81/stream -> multipart MJPEG        (ESP32_CAM_STREAM_URL)
//   http://<ip>/status    -> JSON (sensor, size, RSSI, uptime)  (ESP32_CAM_STATUS_URL)
//
// Build: Arduino IDE / arduino-cli with the official "esp32" core by Espressif (2.x or 3.x),
// board "AI Thinker ESP32-CAM", PSRAM enabled. The camera driver is the official
// esp32-camera component bundled with that core; it supports OV2640 and OV3660 and
// detects the sensor at runtime.
//
// BOARD: identified from photos of the real module (2026-11-28): AI-Thinker layout
// (headers 3V3/IO16/IO0/GND/VCC/U0R/U0T/GND and 5V/GND/IO12/IO13/IO15/IO14/IO2/IO4,
// flash LED, microSD slot) on an ESP32-CAM-MB programmer; ribbon marked OV3660.
// camera_pins.h holds the official AI-Thinker map from Espressif's examples.
//
// Wi-Fi credentials: copy secrets.h.example -> secrets.h (git-ignored).

#define CAMERA_MODEL_AI_THINKER
#include "camera_pins.h"
#include "secrets.h"

#include <Arduino.h>
#include <WiFi.h>
#include "esp_camera.h"
#include "esp_http_server.h"

static httpd_handle_t web_httpd = NULL;
static httpd_handle_t stream_httpd = NULL;
static const char *sensor_name = "unknown";
static uint16_t sensor_pid = 0;
static bool camera_ok = false;

#define PART_BOUNDARY "123456789000000000000987654321"
static const char *STREAM_CONTENT_TYPE = "multipart/x-mixed-replace;boundary=" PART_BOUNDARY;
static const char *STREAM_BOUNDARY = "\r\n--" PART_BOUNDARY "\r\n";
static const char *STREAM_PART = "Content-Type: image/jpeg\r\nContent-Length: %u\r\n\r\n";

static bool init_camera() {
  camera_config_t c = {};
  c.ledc_channel = LEDC_CHANNEL_0;
  c.ledc_timer = LEDC_TIMER_0;
  c.pin_d0 = Y2_GPIO_NUM;  c.pin_d1 = Y3_GPIO_NUM;  c.pin_d2 = Y4_GPIO_NUM;  c.pin_d3 = Y5_GPIO_NUM;
  c.pin_d4 = Y6_GPIO_NUM;  c.pin_d5 = Y7_GPIO_NUM;  c.pin_d6 = Y8_GPIO_NUM;  c.pin_d7 = Y9_GPIO_NUM;
  c.pin_xclk = XCLK_GPIO_NUM;  c.pin_pclk = PCLK_GPIO_NUM;
  c.pin_vsync = VSYNC_GPIO_NUM; c.pin_href = HREF_GPIO_NUM;
  c.pin_sccb_sda = SIOD_GPIO_NUM; c.pin_sccb_scl = SIOC_GPIO_NUM;
  c.pin_pwdn = PWDN_GPIO_NUM;  c.pin_reset = RESET_GPIO_NUM;
  c.xclk_freq_hz = 20000000;
  c.pixel_format = PIXFORMAT_JPEG;
  c.grab_mode = CAMERA_GRAB_LATEST;      // always serve the newest frame
  if (psramFound()) {
    c.frame_size = FRAMESIZE_VGA;        // 640x480 is enough for face recognition at 1-2 m
    c.jpeg_quality = 12;
    c.fb_count = 2;
    c.fb_location = CAMERA_FB_IN_PSRAM;
  } else {
    c.frame_size = FRAMESIZE_QVGA;
    c.jpeg_quality = 14;
    c.fb_count = 1;
    c.fb_location = CAMERA_FB_IN_DRAM;
  }
  esp_err_t err = esp_camera_init(&c);
  if (err != ESP_OK) {
    Serial.printf("[cam] init failed 0x%x (check ribbon cable, sensor, board model)\n", err);
    return false;
  }
  sensor_t *s = esp_camera_sensor_get();
  sensor_pid = s->id.PID;
  if (sensor_pid == OV3660_PID) {
    sensor_name = "OV3660";
    // Same adjustments the official CameraWebServer example applies to OV3660.
    s->set_vflip(s, 1);
    s->set_brightness(s, 1);
    s->set_saturation(s, -2);
  } else if (sensor_pid == OV2640_PID) {
    sensor_name = "OV2640";
  } else {
    sensor_name = "other";
  }
  s->set_framesize(s, psramFound() ? FRAMESIZE_VGA : FRAMESIZE_QVGA);
  Serial.printf("[cam] sensor %s (PID 0x%04x), PSRAM %s\n", sensor_name, sensor_pid,
                psramFound() ? "yes" : "no");
  return true;
}

static esp_err_t capture_handler(httpd_req_t *req) {
  camera_fb_t *fb = esp_camera_fb_get();
  if (!fb) { httpd_resp_send_500(req); return ESP_FAIL; }
  httpd_resp_set_type(req, "image/jpeg");
  httpd_resp_set_hdr(req, "Cache-Control", "no-store");
  esp_err_t res = httpd_resp_send(req, (const char *)fb->buf, fb->len);
  esp_camera_fb_return(fb);
  return res;
}

static esp_err_t stream_handler(httpd_req_t *req) {
  char part[64];
  esp_err_t res = httpd_resp_set_type(req, STREAM_CONTENT_TYPE);
  if (res != ESP_OK) return res;
  while (true) {
    camera_fb_t *fb = esp_camera_fb_get();
    if (!fb) { res = ESP_FAIL; break; }
    size_t hlen = snprintf(part, sizeof(part), STREAM_PART, fb->len);
    res = httpd_resp_send_chunk(req, STREAM_BOUNDARY, strlen(STREAM_BOUNDARY));
    if (res == ESP_OK) res = httpd_resp_send_chunk(req, part, hlen);
    if (res == ESP_OK) res = httpd_resp_send_chunk(req, (const char *)fb->buf, fb->len);
    esp_camera_fb_return(fb);
    if (res != ESP_OK) break;            // client disconnected
  }
  return res;
}

static esp_err_t status_handler(httpd_req_t *req) {
  char json[256];
  sensor_t *s = esp_camera_sensor_get();
  int fs = s ? s->status.framesize : -1;
  snprintf(json, sizeof(json),
           "{\"camera_ok\":%s,\"sensor\":\"%s\",\"sensor_pid\":%u,\"framesize\":%d,"
           "\"psram\":%s,\"rssi\":%d,\"ip\":\"%s\",\"uptime_s\":%lu,\"free_heap\":%u}",
           camera_ok ? "true" : "false", sensor_name, sensor_pid, fs,
           psramFound() ? "true" : "false", WiFi.RSSI(), WiFi.localIP().toString().c_str(),
           (unsigned long)(millis() / 1000), (unsigned)ESP.getFreeHeap());
  httpd_resp_set_type(req, "application/json");
  return httpd_resp_send(req, json, strlen(json));
}

static void start_servers() {
  httpd_config_t cfg = HTTPD_DEFAULT_CONFIG();
  httpd_uri_t capture_uri = {"/capture", HTTP_GET, capture_handler, NULL};
  httpd_uri_t status_uri = {"/status", HTTP_GET, status_handler, NULL};
  if (httpd_start(&web_httpd, &cfg) == ESP_OK) {
    httpd_register_uri_handler(web_httpd, &capture_uri);
    httpd_register_uri_handler(web_httpd, &status_uri);
  }
  cfg.server_port += 1;                  // stream on port 81 so snapshots stay responsive
  cfg.ctrl_port += 1;
  httpd_uri_t stream_uri = {"/stream", HTTP_GET, stream_handler, NULL};
  if (httpd_start(&stream_httpd, &cfg) == ESP_OK) {
    httpd_register_uri_handler(stream_httpd, &stream_uri);
  }
}

static void on_wifi_disconnect(WiFiEvent_t, WiFiEventInfo_t info) {
  // Reason codes from esp_wifi_types.h, e.g. 2 AUTH_EXPIRE, 15 4WAY_HANDSHAKE_TIMEOUT
  // (usually wrong password), 201 NO_AP_FOUND, 202 AUTH_FAIL, 203 ASSOC_FAIL,
  // 204 HANDSHAKE_TIMEOUT, 205 CONNECTION_FAIL.
  static uint8_t last = 0;
  uint8_t r = info.wifi_sta_disconnected.reason;
  if (r != last) Serial.printf("[wifi] disconnect reason %u\n", r);
  last = r;
}

static void connect_wifi() {
  WiFi.onEvent(on_wifi_disconnect, ARDUINO_EVENT_WIFI_STA_DISCONNECTED);
  WiFi.mode(WIFI_STA);
  WiFi.setSleep(false);                  // lower latency for streaming
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  Serial.print("[wifi] connecting");
  for (int i = 0; i < 40 && WiFi.status() != WL_CONNECTED; i++) { delay(500); Serial.print("."); }
  Serial.println();
  if (WiFi.status() == WL_CONNECTED) {
    Serial.printf("[wifi] connected, IP %s, RSSI %d\n", WiFi.localIP().toString().c_str(), WiFi.RSSI());
    Serial.printf("[http] snapshot http://%s/capture\n", WiFi.localIP().toString().c_str());
    Serial.printf("[http] stream   http://%s:81/stream\n", WiFi.localIP().toString().c_str());
    Serial.printf("[http] status   http://%s/status\n", WiFi.localIP().toString().c_str());
  } else {
    // Diagnostics: is the network visible at all (2.4 GHz only), and why did it fail?
    int st = WiFi.status();
    const char *why = st == WL_NO_SSID_AVAIL ? "SSID not found (hotspot off / 5 GHz only?)" :
                      st == WL_CONNECT_FAILED ? "connect failed (wrong password?)" :
                      st == WL_DISCONNECTED ? "disconnected" : "other";
    Serial.printf("[wifi] failed, status %d: %s\n", st, why);
    WiFi.disconnect();                     // a scan fails (-2) while a connect is pending
    delay(200);
    int n = WiFi.scanNetworks();
    bool seen = false;
    for (int i = 0; i < n; i++) {
      if (WiFi.SSID(i) == WIFI_SSID) {
        seen = true;
        Serial.printf("[wifi] configured SSID IS visible, RSSI %d dBm\n", WiFi.RSSI(i));
      }
    }
    if (!seen) Serial.printf("[wifi] configured SSID NOT visible among %d networks\n", n);
    WiFi.scanDelete();
    WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
    Serial.println("[wifi] will keep retrying");
  }
}

void setup() {
  Serial.begin(115200);
  Serial.println("\n[boot] Alzheimer Assistant ESP32-CAM firmware");
  camera_ok = init_camera();
  connect_wifi();
  start_servers();
}

void loop() {
  static unsigned long last = 0;
  if (millis() - last > 10000) {         // simple Wi-Fi watchdog
    last = millis();
    if (WiFi.status() != WL_CONNECTED) {
      Serial.println("[wifi] reconnecting");
      WiFi.reconnect();
    }
  }
  delay(100);
}
