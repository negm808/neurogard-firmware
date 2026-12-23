"""Stream TTS audio to the Pico W, which plays it on the MAX98357A I2S amplifier.

IMPLEMENTED – NOT HARDWARE VALIDATED.
"""
from __future__ import annotations

import logging
import socket
from pathlib import Path

import numpy as np

from audio.audio_io import AudioError, load_audio, pcm16_bytes
from config.hardware_settings import HardwareSettings
from hardware.protocol import pack_audio_header

log = logging.getLogger(__name__)
CHUNK = 4096
PRE_ROLL_S = 0.15     # silence first, so the amp/I2S settle before speech (no click)
TAIL_S = 0.30


def loudness_for_speaker(audio: np.ndarray, target_dbfs: float = -16.0, max_gain_db: float = 18.0,
                         knee: float = 0.7) -> np.ndarray:
    """Raise quiet speech to a target RMS level for the small Pico W speaker.

    KemeTone output sits around -23 dBFS RMS with peaks near 0.5, using half the range. A
    global gain brings speech to `target_dbfs`; peaks above `knee` are rounded off by a soft
    limiter so the result never exceeds full scale (no hard clipping)."""
    a = np.asarray(audio, dtype=np.float32)
    rms = float(np.sqrt(np.mean(a ** 2))) if a.size else 0.0
    if rms < 1e-5:
        return a
    gain_db = min(max_gain_db, target_dbfs - 20.0 * np.log10(rms))
    a = a * (10.0 ** (gain_db / 20.0))
    mag = np.abs(a)
    over = mag > knee
    a[over] = np.sign(a[over]) * (knee + (1.0 - knee) * np.tanh((mag[over] - knee) / (1.0 - knee)))
    return a.astype(np.float32)


class PicoAudioClient:
    def __init__(self, settings: HardwareSettings) -> None:
        self.settings = settings

    def play_wav(self, wav: Path) -> tuple[bool, str]:
        try:
            audio = load_audio(wav, target_sr=self.settings.pico_audio_rate, min_seconds=0.01)
        except AudioError as exc:
            return False, f"Bad audio: {exc}"
        return self.play_pcm(audio)

    def play_pcm(self, audio: np.ndarray) -> tuple[bool, str]:
        s = self.settings
        if not s.audio_configured:
            return False, "Pico audio not configured (set PICO_ENABLED and PICO_AUDIO_HOST)."
        rate = s.pico_audio_rate
        audio = loudness_for_speaker(audio, s.pico_audio_target_dbfs)
        audio = np.concatenate([np.zeros(int(PRE_ROLL_S * rate), np.float32), audio,
                                np.zeros(int(TAIL_S * rate), np.float32)])
        pcm = pcm16_bytes(audio)
        duration = len(pcm) / 2 / s.pico_audio_rate
        try:
            with socket.create_connection((s.pico_audio_host, s.pico_audio_port), timeout=s.pico_timeout) as sock:
                sock.sendall(pack_audio_header(s.pico_audio_rate, len(pcm)))
                for i in range(0, len(pcm), CHUNK):
                    sock.sendall(pcm[i:i + CHUNK])
                sock.settimeout(duration + s.pico_timeout + 2)
                reply = sock.recv(64).decode("ascii", errors="replace").strip()
        except OSError as exc:
            log.warning("Pico audio failed: %s", exc)
            return False, f"Pico W not reachable at {s.pico_audio_host}:{s.pico_audio_port} ({type(exc).__name__})"
        if reply.startswith("OK"):
            return True, f"Played {duration:.1f}s on the Pico W speaker."
        return False, f"Pico W reported: {reply or 'no reply'}"
