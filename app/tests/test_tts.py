"""Real synthesis with espeak-ng when installed. Verifies audio is produced and valid;
it cannot judge pronunciation quality (needs human listening)."""
import wave

import pytest

from audio.audio_manager import AnnouncementGate, AudioManager
from audio.tts_engine import EspeakBackend, TTSEngine, detect_language


def test_language_detection():
    assert detect_language("هذا أحمد ابنك") == "ar"
    assert detect_language("This is Ahmed") == "en"


def test_no_backend_returns_none(tmp_path):
    class Dead(EspeakBackend):
        def available(self): return False
    assert TTSEngine([Dead()], tmp_path).synthesize("hello") is None


def test_gate_suppresses_repeats():
    t = [0.0]
    g = AnnouncementGate(60, clock=lambda: t[0])
    assert g.allow("p1") and not g.allow("p1") and g.allow("p2")
    t[0] = 61
    assert g.allow("p1")


@pytest.mark.skipif(not EspeakBackend().available(), reason="espeak-ng not installed")
@pytest.mark.parametrize("text", ["This is Ahmed, your son.", "ده أحمد ابنك"])
def test_espeak_produces_valid_nonsilent_wav(text, tmp_path):
    wav = TTSEngine([EspeakBackend()], tmp_path).synthesize(text)
    assert wav is not None
    with wave.open(str(wav)) as w:
        frames = w.readframes(w.getnframes())
        assert w.getnframes() > 1000 and any(frames)


def test_audio_manager_cooldown(tmp_path):
    if not EspeakBackend().available():
        pytest.skip("espeak-ng not installed")
    am = AudioManager(TTSEngine([EspeakBackend()], tmp_path), cooldown_s=60)
    assert am.speak("Hello", key="p1") is not None
    assert am.speak("Hello", key="p1") is None
