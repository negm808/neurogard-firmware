"""Audio loading and preprocessing shared by STT and playback.

Decoding uses libsndfile (via `soundfile`): WAV, FLAC, OGG/Vorbis, OPUS-in-OGG and MP3
(libsndfile >= 1.1). Containers that need ffmpeg (m4a/aac, webm, mp4) are rejected with
a clear error instead of being guessed at.
"""
from __future__ import annotations

import io
from math import gcd
from pathlib import Path
from typing import Union

import numpy as np

AudioInput = Union[str, Path, bytes, bytearray, io.IOBase, tuple]


class AudioError(ValueError):
    """Base class for audio input problems (safe to show to the caregiver)."""


class EmptyAudioError(AudioError):
    pass


class UnsupportedAudioFormatError(AudioError):
    pass


def _read_with_soundfile(src) -> tuple[np.ndarray, int]:
    import soundfile as sf
    try:
        data, sr = sf.read(src, dtype="float32", always_2d=True)
    except (sf.LibsndfileError, RuntimeError, TypeError) as exc:
        raise UnsupportedAudioFormatError(
            "Unsupported or corrupt audio. Use WAV, FLAC, OGG or MP3 "
            f"(m4a/webm need ffmpeg, which is not used). Details: {exc}") from exc
    return data, int(sr)


def decode(audio_input: AudioInput) -> tuple[np.ndarray, int]:
    """Return (samples float32 shaped (n, channels) or (n,), sample_rate)."""
    if isinstance(audio_input, tuple):
        if len(audio_input) != 2:
            raise AudioError("Array input must be a (samples, sample_rate) tuple.")
        data, sr = audio_input
        data = np.asarray(data)
        if not isinstance(sr, (int, np.integer)) or sr <= 0:
            raise AudioError("Sample rate must be a positive integer.")
        return data, int(sr)
    if isinstance(audio_input, (str, Path)):
        p = Path(audio_input)
        if not p.exists():
            raise AudioError(f"Audio file not found: {p}")
        if p.stat().st_size == 0:
            raise EmptyAudioError("Audio file is empty.")
        return _read_with_soundfile(str(p))
    if isinstance(audio_input, (bytes, bytearray)):
        if not audio_input:
            raise EmptyAudioError("Audio data is empty.")
        return _read_with_soundfile(io.BytesIO(bytes(audio_input)))
    if hasattr(audio_input, "read"):
        raw = audio_input.read()
        if not raw:
            raise EmptyAudioError("Audio data is empty.")
        return _read_with_soundfile(io.BytesIO(raw))
    if hasattr(audio_input, "getvalue"):          # Streamlit UploadedFile / audio_input
        return decode(bytes(audio_input.getvalue()))
    raise AudioError(f"Unsupported audio input type: {type(audio_input).__name__}")


def to_float32(data: np.ndarray) -> np.ndarray:
    """Integer PCM -> float32 in [-1, 1]; float input is passed through as float32."""
    if np.issubdtype(data.dtype, np.integer):
        info = np.iinfo(data.dtype)
        if info.min == 0:                          # unsigned (e.g. uint8 WAV)
            mid = (info.max + 1) / 2
            return ((data.astype(np.float32) - mid) / mid).astype(np.float32)
        return (data.astype(np.float32) / max(abs(info.min), info.max)).astype(np.float32)
    return data.astype(np.float32, copy=False)


def to_mono(data: np.ndarray) -> np.ndarray:
    if data.ndim == 1:
        return data
    if data.ndim == 2:
        # soundfile gives (n, ch); a (ch, n) array from callers is detected by shape
        return data.mean(axis=1) if data.shape[0] >= data.shape[1] else data.mean(axis=0)
    raise AudioError(f"Audio array must be 1-D or 2-D, got {data.ndim}-D.")


def resample(data: np.ndarray, sr_in: int, sr_out: int) -> np.ndarray:
    if sr_in == sr_out:
        return data
    from scipy.signal import resample_poly
    g = gcd(sr_in, sr_out)
    return resample_poly(data, sr_out // g, sr_in // g).astype(np.float32)


def load_audio(audio_input: AudioInput, target_sr: int = 16000, min_seconds: float = 0.3,
               max_seconds: float | None = None) -> np.ndarray:
    """Decode -> float32 -> mono -> resample to target_sr. Raises AudioError subclasses.

    No loudness normalisation is applied here on purpose: the HuBERT feature extractor
    does zero-mean/unit-variance normalisation itself (do_normalize=true). Only a clip
    guard is applied to out-of-range float input.
    """
    data, sr = decode(audio_input)
    data = to_mono(to_float32(np.asarray(data)))
    if data.size == 0:
        raise EmptyAudioError("Audio contains no samples.")
    if not np.all(np.isfinite(data)):
        raise AudioError("Audio contains NaN or infinite values.")
    peak = float(np.max(np.abs(data)))
    if peak > 1.0:
        data = data / peak
    data = resample(data, sr, target_sr)
    dur = data.size / target_sr
    if dur < min_seconds:
        raise EmptyAudioError(f"Audio is too short ({dur:.2f}s).")
    if max_seconds is not None and dur > max_seconds:
        raise AudioError(f"Audio is too long ({dur:.0f}s > {max_seconds:.0f}s).")
    if float(np.max(np.abs(data))) < 1e-4:
        raise EmptyAudioError("Audio is silent.")
    return np.ascontiguousarray(data, dtype=np.float32)


def write_wav(path: Path, audio: np.ndarray, sr: int) -> Path:
    import soundfile as sf
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(path), np.asarray(audio, dtype=np.float32), sr, subtype="PCM_16")
    return path


def pcm16_bytes(audio: np.ndarray) -> bytes:
    a = np.clip(np.asarray(audio, dtype=np.float32), -1.0, 1.0)
    return (a * 32767.0).astype("<i2").tobytes()
