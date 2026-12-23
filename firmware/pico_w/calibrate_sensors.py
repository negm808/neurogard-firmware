"""Run from the Thonny REPL with the Pico stationary and flat, +Z upward."""

import time
from sensor_manager import SensorManager
from calibration import calibrate, save_calibration


manager = SensorManager()
manager.initialize()
if manager.mpu is None:
    raise RuntimeError("MPU6050 identity check failed; calibration was not saved")
print("Keep the board still and flat while samples are collected.")
samples = []
for _ in range(100):
    samples.append(manager.mpu.read())
    time.sleep_ms(20)
result = calibrate(samples)
save_calibration("calibration.json", result)
print("Calibration saved to calibration.json:", result)
