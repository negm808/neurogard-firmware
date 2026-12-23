"""Small-sample accelerometer and gyroscope bias calibration for a stationary board."""

import json


def calibrate(samples, gravity=9.80665):
    if len(samples) < 20:
        raise ValueError("At least 20 stationary samples are required")
    names = ("ax", "ay", "az", "gx", "gy", "gz")
    values = {name: [float(s[name]) for s in samples] for name in names}
    if any(value != value or abs(value) == float("inf") for column in values.values() for value in column):
        raise ValueError("Calibration samples must be finite numbers")
    means = {name: sum(values[name]) / len(samples) for name in names}
    # Board is expected to rest flat with +Z facing up; verify placement before storing.
    offsets = {"ax": means["ax"], "ay": means["ay"], "az": means["az"] - gravity,
               "gx": means["gx"], "gy": means["gy"], "gz": means["gz"]}
    variances = {name: sum((value - means[name]) ** 2 for value in values[name]) / len(samples) for name in names}
    if any(v > 2.0 for v in variances.values()):
        raise ValueError("Calibration samples are too noisy; keep the board still and retry")
    return {"offsets": offsets, "variances": variances, "sample_count": len(samples)}


def apply_calibration(sample, calibration):
    offsets = calibration["offsets"]
    result = {key: float(sample[key]) - offsets.get(key, 0.0) for key in ("ax", "ay", "az", "gx", "gy", "gz")}
    if any(value != value or abs(value) == float("inf") for value in result.values()):
        raise ValueError("Calibrated values must be finite")
    return result


def save_calibration(path, calibration):
    with open(path, "w") as stream:
        json.dump(calibration, stream)


def load_calibration(path):
    with open(path) as stream:
        return json.load(stream)
