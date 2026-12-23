"""Modular offline TTS. Backends, in order: KemeTone (primary, Egyptian Arabic), Piper
(needs a downloaded .onnx voice) and espeak-ng (fallback; also the only English option).

Nothing here is faked: if no backend works, `available()` is False and callers
show that status. Arabic voice QUALITY (especially Egyptian dialect) has NOT been
evaluated by ear; see README "TTS evaluation".
"""
from __future__ import annotations

import hashlib
import logging
import os
import re
import shutil
import subprocess
import wave
from abc import ABC, abstractmethod
from pathlib import Path

from config.settings import SETTINGS

log = logging.getLogger(__name__)
_AR = re.compile(r"[\u0600-\u06FF]")


def detect_language(text: str) -> str:
    return "ar" if _AR.search(text) else "en"


class TTSBackend(ABC):
    name = "base"

    @abstractmethod
    def available(self) -> bool: ...

    @abstractmethod
    def synthesize(self, text: str, lang: str, out_path: Path) -> bool: ...

    def cache_tag(self, text: str) -> str:
        """Extra cache-key material; changes whenever the spoken form would change."""
        return ""


class KemeToneBackend(TTSBackend):
    """Rabe3/kemetone — the selected Egyptian Arabic voice. Arabic only."""
    name = "kemetone"

    def __init__(self, tts=None) -> None:
        self._tts = tts

    @property
    def tts(self):
        if self._tts is None:
            from audio.kemetone_tts import get_kemetone
            self._tts = get_kemetone()
        return self._tts

    def available(self) -> bool:
        return self.tts.loaded or (self.tts.dependencies_present() and not self.tts.load_error)

    def cache_tag(self, text: str) -> str:
        from audio.arabic_text import prepare_for_tts
        return f"{prepare_for_tts(text)}|{self.tts.settings.tts_speed}"

    def synthesize(self, text: str, lang: str, out_path: Path) -> bool:
        if lang != "ar":
            return False
        from audio.kemetone_tts import TTSError
        try:
            audio, sr = self.tts.synthesize(text)
            self.tts.save(audio, out_path, sr)
            return True
        except TTSError as exc:
            log.warning("KemeTone could not speak: %s", exc)
            return False


class PiperBackend(TTSBackend):
    """Set PIPER_VOICE_AR / PIPER_VOICE_EN to .onnx voice files (with .onnx.json beside them).
    NOT yet tested with a real voice: voice downloads were blocked in the dev sandbox."""
    name = "piper"

    def __init__(self) -> None:
        self._paths = {"ar": os.getenv("PIPER_VOICE_AR", ""), "en": os.getenv("PIPER_VOICE_EN", "")}
        self._voices: dict[str, object] = {}

    def available(self) -> bool:
        try:
            import piper  # noqa: F401
        except ImportError:
            return False
        return any(p and Path(p).exists() for p in self._paths.values())

    def synthesize(self, text: str, lang: str, out_path: Path) -> bool:
        path = self._paths.get(lang, "")
        if not path or not Path(path).exists():
            return False
        try:
            from piper import PiperVoice
            voice = self._voices.get(lang) or PiperVoice.load(path)
            self._voices[lang] = voice
            with wave.open(str(out_path), "wb") as wf:
                voice.synthesize_wav(text, wf)
            return True
        except Exception:
            log.exception("Piper synthesis failed")
            return False


class EspeakBackend(TTSBackend):
    name = "espeak-ng"
    _VOICES = {"ar": "ar", "en": "en-us"}

    def available(self) -> bool:
        return shutil.which("espeak-ng") is not None

    def synthesize(self, text: str, lang: str, out_path: Path) -> bool:
        try:
            subprocess.run(["espeak-ng", "-v", self._VOICES.get(lang, "en-us"), "-s", "140",
                            "-w", str(out_path), text], check=True, timeout=30,
                           capture_output=True)
            return out_path.exists() and out_path.stat().st_size > 44
        except (subprocess.SubprocessError, OSError):
            log.exception("espeak-ng synthesis failed")
            return False


class TTSEngine:
    """Tries backends in order; caches generated audio by text hash."""

    def __init__(self, backends: list[TTSBackend] | None = None, cache_dir: Path | None = None) -> None:
        self.backends = backends if backends is not None else [KemeToneBackend(), PiperBackend(), EspeakBackend()]
        self.cache_dir = cache_dir or SETTINGS.audio_dir
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.last_backend: str | None = None

    def available(self) -> bool:
        return any(b.available() for b in self.backends)

    def status(self) -> str:
        ok = [b.name for b in self.backends if b.available()]
        return f"TTS backends available: {', '.join(ok)}" if ok else "No TTS backend available."

    def synthesize(self, text: str) -> Path | None:
        """Return a WAV path, or None when no backend can speak this text."""
        text = " ".join(text.split())
        if not text:
            return None
        lang = detect_language(text)
        for b in self.backends:
            if not b.available():
                continue
            key = b.name + lang + text + b.cache_tag(text)
            out = self.cache_dir / f"{hashlib.sha1(key.encode()).hexdigest()[:16]}.wav"
            if out.exists():
                self.last_backend = b.name
                return out
            if b.synthesize(text, lang, out):
                self.last_backend = b.name
                return out
        log.warning("No TTS backend could speak (%s).", lang)
        return None
