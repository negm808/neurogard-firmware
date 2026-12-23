"""Audio preprocessing for STT. Signals are generated numerically (tones/noise) only to test
format handling; they are not used to claim speech-recognition accuracy."""
import io

import numpy as np
import pytest
import soundfile as sf

from audio.audio_io import (AudioError, EmptyAudioError, UnsupportedAudioFormatError, load_audio,
                            pcm16_bytes, to_float32)


def tone(sr=16000, secs=1.0, ch=1):
    t = np.arange(int(sr * secs)) / sr
    x = 0.3 * np.sin(2 * np.pi * 220 * t).astype(np.float32)
    return np.stack([x] * ch, axis=1) if ch > 1 else x


def wav_bytes(data, sr, subtype="PCM_16", fmt="WAV"):
    buf = io.BytesIO()
    sf.write(buf, data, sr, subtype=subtype, format=fmt)
    return buf.getvalue()


def test_resamples_44100_to_16000():
    out = load_audio(wav_bytes(tone(44100, 2.0), 44100))
    assert out.dtype == np.float32 and abs(out.size - 32000) <= 2


def test_stereo_to_mono():
    out = load_audio(wav_bytes(tone(16000, 1.0, ch=2), 16000))
    assert out.ndim == 1 and out.size == 16000


def test_flac_and_ogg_supported():
    for fmt, sub in (("FLAC", "PCM_16"), ("OGG", "VORBIS")):
        assert load_audio(wav_bytes(tone(22050, 1.0), 22050, sub, fmt)).size > 15000


def test_array_tuple_input_int16():
    pcm = (tone() * 32767).astype(np.int16)
    out = load_audio((pcm, 16000))
    assert np.max(np.abs(out)) <= 1.0 and out.size == 16000


def test_empty_bytes_rejected():
    with pytest.raises(EmptyAudioError):
        load_audio(b"")


def test_silence_rejected():
    with pytest.raises(EmptyAudioError):
        load_audio(wav_bytes(np.zeros(16000, np.float32), 16000))


def test_too_short_rejected():
    with pytest.raises(EmptyAudioError):
        load_audio(wav_bytes(tone(secs=0.1), 16000))


def test_too_long_rejected():
    with pytest.raises(AudioError):
        load_audio(wav_bytes(tone(secs=3), 16000), max_seconds=2)


def test_unsupported_format_rejected():
    with pytest.raises(UnsupportedAudioFormatError):
        load_audio(b"\x00\x00\x00\x20ftypM4A not really audio" * 10)


def test_missing_file(tmp_path):
    with pytest.raises(AudioError):
        load_audio(tmp_path / "nope.wav")


def test_nan_rejected():
    x = tone()
    x[10] = np.nan
    with pytest.raises(AudioError):
        load_audio((x, 16000))


def test_uint8_conversion_centered():
    assert abs(float(to_float32(np.array([128], np.uint8))[0])) < 1e-6


def test_pcm16_roundtrip():
    b = pcm16_bytes(np.array([0.0, 1.0, -1.0], np.float32))
    assert np.frombuffer(b, "<i2").tolist() == [0, 32767, -32767]
