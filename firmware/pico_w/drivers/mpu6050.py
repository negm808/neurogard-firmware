"""Minimal MPU6050 register driver. Values are converted to m/s² and deg/s."""


class MPU6050:
    ADDRESS = 0x68
    WHO_AM_I = 0x75
    ACCEL_CONFIG = 0x1C
    GYRO_CONFIG = 0x1B
    ACCEL_XOUT_H = 0x3B
    ACCEL_SCALE = 16384.0
    GYRO_SCALE = 131.0

    def __init__(self, i2c, address=ADDRESS):
        if address not in (0x68, 0x69):
            raise ValueError("MPU6050 address must be 0x68 or 0x69")
        self.i2c, self.address = i2c, address
        identity = self.read_u8(self.WHO_AM_I)
        if identity not in (0x68, 0x69):
            raise OSError("MPU6050 WHO_AM_I mismatch: 0x%02x" % identity)
        self.write_u8(0x6B, 0x00)  # Wake from sleep.
        self.write_u8(self.ACCEL_CONFIG, 0x00)  # +/-2 g.
        self.write_u8(self.GYRO_CONFIG, 0x00)  # +/-250 deg/s.
        self.write_u8(0x1A, 0x03)  # DLPF.

    def read_u8(self, register):
        return self.i2c.readfrom_mem(self.address, register, 1)[0]

    def write_u8(self, register, value):
        self.i2c.writeto_mem(self.address, register, bytes((value,)))

    def _signed(self, high, low):
        value = (high << 8) | low
        return value - 65536 if value & 0x8000 else value

    def read(self):
        raw = self.i2c.readfrom_mem(self.address, self.ACCEL_XOUT_H, 14)
        if len(raw) != 14:
            raise OSError("Incomplete MPU6050 sample")
        values = [self._signed(raw[i], raw[i + 1]) for i in (0, 2, 4, 8, 10, 12)]
        ax, ay, az = [v * 9.80665 / self.ACCEL_SCALE for v in values[:3]]
        gx, gy, gz = [v / self.GYRO_SCALE for v in values[3:]]
        return {"ax": ax, "ay": ay, "az": az, "gx": gx, "gy": gy, "gz": gz}
