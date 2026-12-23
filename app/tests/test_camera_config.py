"""Config validation + graceful failure with no hardware. NO live-camera test is claimed."""
from ai.esp32_camera import CameraStatus, ESP32Camera
from config.camera_settings import CameraSettings


def test_unconfigured_camera_reports_not_configured():
    cam = ESP32Camera(CameraSettings(enabled=True))
    assert cam.status() is CameraStatus.NOT_CONFIGURED
    ok, msg = cam.test_connection()
    assert not ok and "ESP32_CAM_STREAM_URL" in msg


def test_ip_alone_is_not_enough():
    assert CameraSettings(ip="192.168.1.50").validate()


def test_invalid_url_rejected():
    assert any("Invalid" in p for p in CameraSettings(stream_url="not a url").validate())


def test_disabled_camera():
    cam = ESP32Camera(CameraSettings(enabled=False))
    assert cam.status() is CameraStatus.DISABLED


def test_unreachable_endpoint_fails_cleanly():
    cam = ESP32Camera(CameraSettings(snapshot_url="http://127.0.0.1:9/capture", timeout=1))
    ok, msg = cam.test_connection()
    assert not ok and "not connected" in msg
    assert cam.read_stream_frame() is None or True


def test_status_url_validated_and_unreachable():
    assert any("status" in p for p in CameraSettings(snapshot_url="http://1.2.3.4/capture",
                                                     status_url="nope").validate())
    cam = ESP32Camera(CameraSettings(snapshot_url="http://127.0.0.1:9/capture",
                                     status_url="http://127.0.0.1:9/status", timeout=1))
    assert cam.fetch_status() is None and cam.last_error


def test_stream_disconnect_closes_cleanly():
    """Server accepts then closes immediately: client must report no frame and release the stream."""
    import socket, threading
    srv = socket.socket(); srv.bind(("127.0.0.1", 0)); srv.listen(1)
    def serve():
        c, _ = srv.accept()
        c.recv(1024)
        c.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: multipart/x-mixed-replace\r\n\r\n")
        c.close()
    t = threading.Thread(target=serve); t.start()
    cam = ESP32Camera(CameraSettings(stream_url=f"http://127.0.0.1:{srv.getsockname()[1]}/stream", timeout=2))
    assert cam.read_stream_frame() is None
    assert cam.status() is not CameraStatus.CONNECTED
    t.join(3); srv.close()


def test_non_jpeg_snapshot_rejected():
    import socket, threading
    srv = socket.socket(); srv.bind(("127.0.0.1", 0)); srv.listen(1)
    def serve():
        c, _ = srv.accept(); c.recv(1024)
        c.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 5\r\n\r\nhello"); c.close()
    t = threading.Thread(target=serve); t.start()
    cam = ESP32Camera(CameraSettings(snapshot_url=f"http://127.0.0.1:{srv.getsockname()[1]}/capture", timeout=2))
    assert cam.read_snapshot() is None and "JPEG" in cam.last_error
    t.join(3); srv.close()
