"""Pipeline wiring: audio -> STT -> intent -> response -> TTS (components injected).
Real-model end-to-end runs are in test_voice_models.py (-m model)."""
import io

import numpy as np
import soundfile as sf

from assistant.intents import IntentName
from assistant.voice_assistant import VoiceAssistant
from audio.stt_engine import STTInferenceError
from memory import people_manager as pm


class FixedSTT:
    def __init__(self, text): self.text = text
    def transcribe(self, audio): return self.text


class RecordingSpeaker:
    def __init__(self): self.said = []
    def speak(self, text, **kw):
        self.said.append(text)
        return None


def wav():
    buf = io.BytesIO()
    sf.write(buf, 0.3 * np.sin(np.arange(16000) / 5).astype(np.float32), 16000, format="WAV")
    return buf.getvalue()


def test_audio_to_reply_to_speaker():
    pm.add_person("سارة", "Daughter")
    spk = RecordingSpeaker()
    turn = VoiceAssistant(stt=FixedSTT("مين ساره"), speaker=spk).handle_audio(wav())
    assert turn.transcript == "مين ساره" and turn.intent.name is IntentName.PERSON_INFO
    assert spk.said == ["دي سارة، بنتك."]


def test_empty_transcript_asks_again():
    spk = RecordingSpeaker()
    turn = VoiceAssistant(stt=FixedSTT(""), speaker=spk).handle_audio(wav())
    assert "مسمعتش" in turn.reply_text and spk.said


def test_bad_audio_handled():
    class RealLoadSTT:
        def transcribe(self, a):
            from audio.audio_io import load_audio
            load_audio(a)
    turn = VoiceAssistant(stt=RealLoadSTT(), speaker=RecordingSpeaker()).handle_audio(b"")
    assert turn.errors and "مسمعتش" in turn.reply_text


def test_stt_failure_reported():
    class Broken:
        def transcribe(self, a): raise STTInferenceError("boom")
    turn = VoiceAssistant(stt=Broken()).handle_audio(wav())
    assert turn.errors == ["boom"] and turn.wav_path is None


def test_tts_failure_does_not_crash():
    class BadSpeaker:
        def speak(self, t, **k): raise RuntimeError("no audio device")
    turn = VoiceAssistant(speaker=BadSpeaker()).handle_text("صباح الخير")
    assert turn.reply_text and turn.wav_path is None
