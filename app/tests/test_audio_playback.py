from pathlib import Path

from audio.audio_manager import AudioManager
from audio.tts_engine import TTSBackend, TTSEngine


class Dead(TTSBackend):
    name = "dead"
    def available(self): return False
    def synthesize(self, *a): return False


class FakePico:
    def __init__(self): self.played = []
    def play_wav(self, wav):
        self.played.append(wav)
        return True, "ok"


def mgr(tmp_path, **kw):
    return AudioManager(TTSEngine([Dead()], tmp_path), **kw)


def test_output_none_never_plays(tmp_path):
    m = mgr(tmp_path, output="none")
    assert m.play(Path("x.wav")) is False and "disabled" in m.last_playback


def test_output_pico_without_device(tmp_path):
    m = mgr(tmp_path, output="pico")
    assert m.play(Path("x.wav")) is False and "not configured" in m.last_playback


def test_output_pico_routes_to_player(tmp_path):
    p = FakePico()
    m = mgr(tmp_path, output="pico", pico_player=p)
    assert m.play(Path("x.wav")) and p.played == [Path("x.wav")]


def test_speak_without_backend_returns_none(tmp_path):
    assert mgr(tmp_path, output="host").speak("ده اختبار") is None
