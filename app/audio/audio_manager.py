"""Speech orchestration: avoid repeated announcements and (optionally) play on the host."""
from __future__ import annotations

import logging
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

from audio.tts_engine import TTSEngine


class AnnouncementGate:
    """Suppress the same announcement key (e.g. a person id) within `cooldown_s`."""

    def __init__(self, cooldown_s: float = 60.0, clock=time.monotonic) -> None:
        self.cooldown_s, self._clock = cooldown_s, clock
        self._last: dict[object, float] = {}
        self._lock = threading.Lock()

    def allow(self, key: object) -> bool:
        now = self._clock()
        with self._lock:
            last = self._last.get(key)
            if last is not None and now - last < self.cooldown_s:
                return False
            self._last[key] = now
            return True


log = logging.getLogger(__name__)


def _play_blocking_sounddevice(wav: Path) -> None:
    import sounddevice as sd
    import soundfile as sf
    data, sr = sf.read(str(wav), dtype="float32")
    sd.play(data, sr)
    sd.wait()


def _play_blocking_windows(wav: Path) -> None:
    """sounddevice first (winsound raised 'Failed to play sound' on the project laptop),
    winsound as a fallback. Errors are logged, never raised into the thread."""
    try:
        _play_blocking_sounddevice(wav)
        return
    except Exception as exc:
        log.warning("sounddevice playback failed (%s); trying winsound", exc)
    try:
        import winsound
        winsound.PlaySound(str(wav), winsound.SND_FILENAME)
    except Exception as exc:
        log.error("Host audio playback failed: %s", exc)


def play_on_host(wav: Path) -> bool:
    """Best-effort local playback in a background thread (never blocks the UI)."""
    if sys.platform == "win32":
        threading.Thread(target=_play_blocking_windows, args=(Path(wav),), daemon=True).start()
        return True
    player = shutil.which("aplay") or shutil.which("afplay") or shutil.which("ffplay")
    if not player:
        return False
    args = [player, str(wav)] if "ffplay" not in player else [player, "-nodisp", "-autoexit", "-loglevel", "quiet", str(wav)]
    threading.Thread(target=lambda: subprocess.run(args, capture_output=True), daemon=True).start()
    return True


class AudioManager:
    def __init__(self, engine: TTSEngine | None = None, cooldown_s: float = 60.0,
                 output: str | None = None, pico_player=None) -> None:
        self.engine = engine or TTSEngine()
        self.gate = AnnouncementGate(cooldown_s)
        self.output = output            # host | pico | none; None = legacy (host_playback flag)
        self.pico_player = pico_player  # hardware.pico_audio.PicoAudioClient
        self.last_playback: str = ""

    def play(self, wav: Path) -> bool:
        """Route a WAV to the configured output. Returns True only if playback started."""
        if self.output == "none":
            self.last_playback = "disabled (AUDIO_OUTPUT=none)"
            return False
        if self.output == "pico":
            if self.pico_player is None:
                self.last_playback = "Pico audio not configured"
                return False
            ok, msg = self.pico_player.play_wav(wav)
            self.last_playback = msg
            return ok
        ok = play_on_host(wav)
        self.last_playback = "host speakers" if ok else "no host audio player found"
        return ok

    def speak(self, text: str, key: object | None = None, host_playback: bool = False) -> Path | None:
        """Returns the WAV (for st.audio) or None if suppressed/unavailable."""
        if key is not None and not self.gate.allow(key):
            return None
        wav = self.engine.synthesize(text)
        if wav and (host_playback or self.output in ("host", "pico")):
            if self.output in (None, "host"):
                play_on_host(wav)
            else:
                threading.Thread(target=self.play, args=(wav,), daemon=True).start()
        return wav
