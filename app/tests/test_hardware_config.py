import ast
from pathlib import Path

from config.hardware_settings import HardwareSettings
from config.voice_settings import VoiceSettings, resolve_device

ROOT = Path(__file__).resolve().parent.parent
PROJECT = ROOT.parent


def test_pico_disabled_has_no_problems():
    assert HardwareSettings(pico_enabled=False).validate() == []


def test_pico_enabled_needs_port():
    assert any("PICO_SERIAL_PORT" in p for p in HardwareSettings(pico_enabled=True).validate())


def test_pico_bad_ip_and_rate():
    s = HardwareSettings(pico_enabled=True, pico_serial_port="COM5", pico_audio_host="pico.local",
                         pico_audio_rate=44100)
    probs = " ".join(s.validate())
    assert "PICO_AUDIO_HOST" in probs and "PICO_AUDIO_RATE" in probs


def test_pico_valid():
    s = HardwareSettings(pico_enabled=True, pico_serial_port="COM5", pico_audio_host="192.168.1.40")
    assert s.validate() == [] and s.serial_configured and s.audio_configured


def test_voice_defaults_are_selected_models():
    v = VoiceSettings()
    assert v.stt_model_id == "omarxadel/hubert-large-arabic-egyptian"
    assert v.tts_model_id == "Rabe3/kemetone"
    assert v.validate() == []


def test_voice_invalid_values():
    probs = " ".join(VoiceSettings(stt_device="tpu", stt_sample_rate=8000, audio_output="hdmi",
                                   tts_speed=3).validate())
    for key in ("STT_DEVICE", "STT_SAMPLE_RATE", "AUDIO_OUTPUT", "TTS_SPEED"):
        assert key in probs


def test_resolve_device_cpu_forced():
    assert resolve_device("cpu") == "cpu"


def test_pico_config_pins_are_consistent():
    """Static check of firmware/pico_w/config.py — the firmware running on the board."""
    tree = ast.parse((PROJECT / "firmware" / "pico_w" / "config.py").read_text(encoding="utf-8"))
    vals = {}
    for n in tree.body:
        if isinstance(n, ast.Assign):
            for t in n.targets:
                if isinstance(t, ast.Name):
                    try:
                        vals[t.id] = ast.literal_eval(n.value)
                    except ValueError:
                        pass                  # values read from device_secrets at runtime
    assert (vals["GPS_TX_PIN"], vals["GPS_RX_PIN"], vals["GPS_BAUDRATE"]) == (8, 9, 9600)   # verified
    assert (vals["I2C_SDA_PIN"], vals["I2C_SCL_PIN"]) == (4, 5)                           # verified
    i2s = (vals["I2S_SCK_PIN"], vals["I2S_WS_PIN"], vals["I2S_SD_PIN"])
    assert i2s == (18, 19, 21) and i2s[1] == i2s[0] + 1                                # speaker verified
    reserved = {4, 5, 8, 9, vals["MAX30100_INT_PIN"], vals["MIC_SD_PIN"]}
    assert not set(i2s) & reserved
    assert vals["AUDIO_ENABLED"] is True and vals["USB_JSON_ENABLED"] is True


def test_no_secrets_committed():
    ignore = (PROJECT / ".gitignore").read_text(encoding="utf-8")
    for pattern in ("device_secrets.py", "secrets.h", ".env", "firmware/**/build/"):
        assert pattern in ignore
    # Local copies with real values may exist on the developer's PC; they must stay git-ignored
    # (checked above) and must never be submitted. The templates must stay empty:
    ex = (PROJECT / "firmware" / "esp32_cam" / "secrets.h.example").read_text()
    assert 'WIFI_PASSWORD ""' in ex
    env_ex = (PROJECT / ".env.example").read_text(encoding="utf-8")
    lines = env_ex.splitlines()
    assert "BRACELET_DEVICE_TOKEN=" in lines and "BRACELET_ADMIN_TOKEN=" in lines   # empty tokens
    tmpl = (PROJECT / "firmware" / "pico_w" / "device_secrets.example.py").read_text(encoding="utf-8")
    assert 'DEVICE_TOKEN = ""' in tmpl and 'WIFI_PASSWORD = ""' in tmpl
