"""Voice (STT / TTS / audio I/O) configuration. All values come from .env; defaults are the
selected models. Nothing secret lives here."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

from config.settings import BASE_DIR, SETTINGS

load_dotenv(BASE_DIR / ".env")

AUDIO_OUTPUTS = ("host", "pico", "none")
DEVICES = ("auto", "cpu", "cuda")


def _float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, "") or default)
    except ValueError:
        return default


def _opt(name: str) -> str | None:
    v = os.getenv(name, "").strip()
    return v or None


@dataclass
class VoiceSettings:
    # --- STT: HuBERT large, fine-tuned on Egyptian Arabic (CTC, no LM) ---------------
    stt_model_id: str = "omarxadel/hubert-large-arabic-egyptian"
    stt_device: str = "auto"
    stt_sample_rate: int = 16000          # from the model's preprocessor_config.json
    stt_max_seconds: float = 120.0        # reject longer input (memory guard)
    stt_chunk_seconds: float = 30.0       # long audio is transcribed in chunks
    stt_min_seconds: float = 0.3

    # --- TTS: KemeTone (Kokoro/StyleTTS2 fine-tune, Cairene Arabic) ------------------
    tts_model_id: str = "Rabe3/kemetone"
    tts_model_revision: str = "9d65fab"   # pinned: the repo ships Python G2P code we import
    tts_device: str = "auto"
    tts_speed: float = 0.9                # slightly slower for elderly listeners
    tts_output_dir: Path = SETTINGS.audio_dir
    espeak_lib: str | None = None         # KEMETONE_ESPEAK_LIB (path to libespeak-ng.dll/.so)
    espeak_data: str | None = None        # KEMETONE_ESPEAK_DATA

    # --- audio routing --------------------------------------------------------------
    audio_output: str = "host"            # host speakers | pico (I2S amp) | none
    audio_output_device: str | None = None
    audio_input_device: str | None = None

    @classmethod
    def from_env(cls) -> "VoiceSettings":
        return cls(
            stt_model_id=os.getenv("STT_MODEL_ID", cls.stt_model_id).strip(),
            stt_device=os.getenv("STT_DEVICE", "auto").strip().lower(),
            stt_sample_rate=int(_float("STT_SAMPLE_RATE", 16000)),
            stt_max_seconds=_float("STT_MAX_SECONDS", 120.0),
            stt_chunk_seconds=_float("STT_CHUNK_SECONDS", 30.0),
            tts_model_id=os.getenv("TTS_MODEL_ID", cls.tts_model_id).strip(),
            tts_model_revision=os.getenv("TTS_MODEL_REVISION", cls.tts_model_revision).strip(),
            tts_device=os.getenv("TTS_DEVICE", "auto").strip().lower(),
            tts_speed=_float("TTS_SPEED", 0.9),
            tts_output_dir=Path(os.getenv("TTS_OUTPUT_DIR", "") or SETTINGS.audio_dir),
            espeak_lib=_opt("KEMETONE_ESPEAK_LIB"),
            espeak_data=_opt("KEMETONE_ESPEAK_DATA"),
            audio_output=os.getenv("AUDIO_OUTPUT", "host").strip().lower(),
            audio_output_device=_opt("AUDIO_OUTPUT_DEVICE"),
            audio_input_device=_opt("AUDIO_INPUT_DEVICE"),
        )

    def validate(self) -> list[str]:
        p: list[str] = []
        if not self.stt_model_id:
            p.append("STT_MODEL_ID is empty.")
        if not self.tts_model_id:
            p.append("TTS_MODEL_ID is empty.")
        for label, dev in (("STT_DEVICE", self.stt_device), ("TTS_DEVICE", self.tts_device)):
            if dev not in DEVICES:
                p.append(f"{label} must be one of {DEVICES}, got {dev!r}.")
        if self.stt_sample_rate != 16000:
            p.append("STT_SAMPLE_RATE must be 16000 (the HuBERT model was trained at 16 kHz).")
        if self.stt_chunk_seconds <= 0 or self.stt_max_seconds <= 0:
            p.append("STT_CHUNK_SECONDS and STT_MAX_SECONDS must be > 0.")
        if not 0.5 <= self.tts_speed <= 1.5:
            p.append("TTS_SPEED should be between 0.5 and 1.5.")
        if self.audio_output not in AUDIO_OUTPUTS:
            p.append(f"AUDIO_OUTPUT must be one of {AUDIO_OUTPUTS}.")
        if self.espeak_lib and not Path(self.espeak_lib).exists():
            p.append(f"KEMETONE_ESPEAK_LIB points to a missing file: {self.espeak_lib}")
        return p


def resolve_device(choice: str) -> str:
    """'auto' -> 'cuda' when a CUDA GPU is usable, else 'cpu'. Explicit 'cuda' without a GPU
    falls back to CPU instead of crashing."""
    try:
        import torch
        has_cuda = torch.cuda.is_available()
    except ImportError:
        has_cuda = False
    if choice == "cpu":
        return "cpu"
    return "cuda" if has_cuda else "cpu"
