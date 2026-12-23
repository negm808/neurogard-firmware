"""Real-model tests (pytest -m model). Skipped when weights/dependencies are missing.

- STT on REAL speech: put recordings in tests/data/audio/<name>.wav with the expected text in
  <name>.txt. None ship with the repo (no consented recordings available).
- TTS -> STT round trip uses SYNTHETIC KemeTone speech; it checks the plumbing, not real-world
  accuracy. Pronunciation must be judged by a human listening to data/audio/eval/*.wav.
"""
import os
import wave
from pathlib import Path

import numpy as np
import pytest

from audio.arabic_text import normalize_for_matching
from config.settings import SETTINGS

pytestmark = pytest.mark.model
AUDIO_DIR = Path(__file__).resolve().parent / "data" / "audio"
EVAL_DIR = SETTINGS.audio_dir / "eval"

SENTENCES = {
    "sample_sara": "صباح الخير يا حاج، دي بنتك سارة. هي جاية تزورك النهارده، تحب أكلمها؟",
    "reminder_med": "يا حاج، دلوقتي معاد الدوا اللي الدكتور كتبهولك.",
    "appointment": "عندك معاد مع الدكتور بكرة الساعة 10:30 الصبح.",
    "unknown": "معنديش معلومة عن ده. ممكن تسأل اللي بيراعيك.",
    "jeem_qaf": "قال لي إن الجو جميل النهارده وعايز يقعد في الجنينة.",
}


def _stt():
    from audio.stt_engine import HubertSTT, STTModelError
    stt = HubertSTT()
    try:
        stt.load()
    except STTModelError as exc:
        pytest.skip(f"STT model unavailable: {exc}")
    return stt


def _tts():
    from audio.kemetone_tts import KemeToneTTS, TTSModelError
    tts = KemeToneTTS()
    if not tts.dependencies_present():
        pytest.skip("kokoro not installed")
    try:
        tts.load()
    except TTSModelError as exc:
        pytest.skip(f"KemeTone unavailable: {exc}")
    return tts


@pytest.fixture(scope="module")
def stt():
    return _stt()


@pytest.fixture(scope="module")
def tts():
    return _tts()


def test_stt_bad_model_id_raises():
    from audio.stt_engine import HubertSTT, STTModelError
    from config.voice_settings import VoiceSettings
    with pytest.raises(STTModelError):
        HubertSTT(VoiceSettings(stt_model_id="this-org/does-not-exist-xyz")).load(local_files_only=True)


def test_stt_empty_audio(stt):
    from audio.audio_io import EmptyAudioError
    with pytest.raises(EmptyAudioError):
        stt.transcribe(b"")


def test_stt_silence_like_noise_returns_text_or_empty(stt):
    rng = np.random.default_rng(0)
    out = stt.transcribe((0.01 * rng.standard_normal(16000 * 2).astype(np.float32), 16000))
    assert isinstance(out, str)


@pytest.mark.skipif(not any(AUDIO_DIR.glob("*.wav")), reason="no real recordings in tests/data/audio")
def test_stt_real_recordings(stt):
    for wav in sorted(AUDIO_DIR.glob("*.wav")):
        ref = wav.with_suffix(".txt").read_text(encoding="utf-8").strip()
        hyp = stt.transcribe(wav)
        ref_w, hyp_w = normalize_for_matching(ref).split(), normalize_for_matching(hyp).split()
        print(f"{wav.name}: REF={ref} | HYP={hyp}")
        assert hyp_w, f"{wav.name}: empty transcript"
        overlap = len(set(ref_w) & set(hyp_w)) / max(1, len(set(ref_w)))
        assert overlap >= 0.3, f"{wav.name}: low word overlap {overlap:.2f}"


def test_tts_empty_and_non_arabic(tts):
    from audio.kemetone_tts import InvalidTextError
    for bad in ("", "   ", "hello world", "1234"):
        if bad == "1234":
            audio, sr = tts.synthesize(bad)          # digits become Arabic words
            assert audio.size > 0
            continue
        with pytest.raises(InvalidTextError):
            tts.synthesize(bad)


def test_tts_generates_24k_nonsilent_and_saves_eval_set(tts):
    EVAL_DIR.mkdir(parents=True, exist_ok=True)
    for name, text in SENTENCES.items():
        audio, sr = tts.synthesize(text)
        assert sr == 24000 and audio.dtype == np.float32
        assert audio.size > sr * 0.8 and float(np.abs(audio).max()) > 0.05
        path = tts.save(audio, EVAL_DIR / f"{name}.wav")
        with wave.open(str(path)) as w:
            assert w.getframerate() == 24000 and w.getnchannels() == 1
        (EVAL_DIR / f"{name}.txt").write_text(text + "\n" + tts.phonemize(text), encoding="utf-8")


def test_tts_output_is_speech_not_noise(tts):
    """Guards against silently unloaded weights (output turns into broadband noise)."""
    from scipy.signal import stft
    audio, sr = tts.synthesize(SENTENCES["sample_sara"])
    f, _, Z = stft(audio, sr, nperseg=1024)
    P = np.abs(Z) ** 2 + 1e-12
    e = P.sum(0)
    v = e > e.max() * 0.01
    flatness = float(np.median((np.exp(np.log(P).mean(0)) / P.mean(0))[v]))
    centroid = float(np.median(((f[:, None] * P).sum(0) / P.sum(0))[v]))
    assert flatness < 0.05 and centroid < 1500, (flatness, centroid)


def test_tts_long_text_is_segmented(tts):
    long = " ".join([SENTENCES["sample_sara"]] * 8)
    audio, sr = tts.synthesize(long)
    assert audio.size / sr > 10


def test_g2p_applies_cairene_rules(tts):
    ipa = tts.phonemize("جميل")
    assert "ɡ" in ipa and "ʤ" not in ipa


def test_roundtrip_synthetic_tts_to_stt(tts, stt):
    """SYNTHETIC speech: validates the pipeline wiring, not real-world STT accuracy."""
    audio, sr = tts.synthesize(SENTENCES["sample_sara"])
    hyp = normalize_for_matching(stt.transcribe((audio, sr)))
    print("round-trip transcript:", hyp)
    assert "صباح" in hyp or "الخير" in hyp


def test_engine_prefers_kemetone_for_arabic(tts, tmp_path):
    from audio.tts_engine import KemeToneBackend, TTSEngine
    eng = TTSEngine([KemeToneBackend(tts)], tmp_path)
    assert eng.synthesize("ده اختبار") is not None and eng.last_backend == "kemetone"


def test_full_voice_turn(tts, stt, tmp_path):
    from assistant.voice_assistant import VoiceAssistant
    from audio.audio_manager import AudioManager
    from audio.tts_engine import KemeToneBackend, TTSEngine
    from memory import people_manager as pm
    pm.add_person("سارة", "Daughter")
    audio, sr = tts.synthesize("صباح الخير، عندي ايه النهارده؟")
    speaker = AudioManager(TTSEngine([KemeToneBackend(tts)], tmp_path), output="none")
    turn = VoiceAssistant(stt=stt, speaker=speaker).handle_audio((audio, sr))
    print("transcript:", turn.transcript, "| intent:", turn.intent.name, "| reply:", turn.reply_text)
    assert turn.wav_path is not None and turn.reply_text
