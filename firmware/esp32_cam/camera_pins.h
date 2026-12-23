// Camera pin map for the AI-Thinker ESP32-CAM, as published in Espressif's official
// CameraWebServer example (camera_pins.h, CAMERA_MODEL_AI_THINKER) and esp32-camera docs.
// Board identity confirmed from photos of the real module; the same map is used by the
// team project's esp32cam_firmware/camera_project/camera_pins.h.
#pragma once

#if defined(CAMERA_MODEL_AI_THINKER)
#define PWDN_GPIO_NUM     32
#define RESET_GPIO_NUM    -1
#define XCLK_GPIO_NUM      0
#define SIOD_GPIO_NUM     26
#define SIOC_GPIO_NUM     27
#define Y9_GPIO_NUM       35
#define Y8_GPIO_NUM       34
#define Y7_GPIO_NUM       39
#define Y6_GPIO_NUM       36
#define Y5_GPIO_NUM       21
#define Y4_GPIO_NUM       19
#define Y3_GPIO_NUM       18
#define Y2_GPIO_NUM        5
#define VSYNC_GPIO_NUM    25
#define HREF_GPIO_NUM     23
#define PCLK_GPIO_NUM     22
#define LED_GPIO_NUM       4   // white flash LED
#else
#error "Only the AI-Thinker ESP32-CAM map is provided; it matches the board in the photos."
#endif
