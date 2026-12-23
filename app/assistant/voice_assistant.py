"""Voice pipeline: audio -> HuBERT STT -> intent -> response (DB data only) -> KemeTone TTS.

Hardware-facing pieces are injected so this module stays testable and never fakes a
device: `frame_provider` returns a real camera frame or None, `notify_caregiver` posts a
real alert (dashboard) and returns whether it was delivered.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import numpy as np

from assistant import responses as R
from assistant.intents import Intent, IntentName, recognize_intent
from audio.audio_io import AudioError, AudioInput
from memory import people_manager as pm

log = logging.getLogger(__name__)

FrameProvider = Callable[[], "np.ndarray | None"]
Notifier = Callable[[str], bool]


@dataclass
class AssistantTurn:
    transcript: str
    intent: Intent
    reply_text: str
    wav_path: Path | None = None
    errors: list[str] = field(default_factory=list)


class VoiceAssistant:
    def __init__(self, stt=None, speaker=None, frame_provider: FrameProvider | None = None,
                 recognizer=None, notify_caregiver: Notifier | None = None) -> None:
        """stt: object with transcribe(audio)->str (default: HuBERT singleton).
        speaker: object with speak(text, key=None, host_playback=False)->Path|None
                 (default: existing AudioManager behaviour via a TTSEngine).
        recognizer: callable(frame)-> (person_id|None, faces_seen)."""
        self._stt = stt
        self.speaker = speaker
        self.frame_provider = frame_provider
        self.recognizer = recognizer
        self.notify_caregiver = notify_caregiver

    @property
    def stt(self):
        if self._stt is None:
            from audio.stt_engine import get_stt
            self._stt = get_stt()
        return self._stt

    # ---- entry points ------------------------------------------------------------
    def handle_audio(self, audio: AudioInput, speak: bool = True) -> AssistantTurn:
        from audio.stt_engine import STTError
        try:
            text = self.stt.transcribe(audio)
        except AudioError as exc:
            return AssistantTurn("", Intent(IntentName.UNKNOWN, 0.0), "مسمعتش كويس. ممكن تقول تاني؟",
                                 self._say("مسمعتش كويس. ممكن تقول تاني؟", speak), [str(exc)])
        except STTError as exc:
            log.error("STT failed: %s", exc)
            return AssistantTurn("", Intent(IntentName.UNKNOWN, 0.0),
                                 "في مشكلة في سماع الصوت دلوقتي.", None, [str(exc)])
        if not text:
            msg = "مسمعتش كلام. ممكن تقول تاني؟"
            return AssistantTurn("", Intent(IntentName.UNKNOWN, 0.0), msg, self._say(msg, speak))
        return self.handle_text(text, speak=speak)

    def handle_text(self, text: str, speak: bool = True) -> AssistantTurn:
        people = [(p.id, p.name) for p in pm.list_people()]
        intent = recognize_intent(text, people)
        reply = self.respond(intent)
        return AssistantTurn(text, intent, reply, self._say(reply, speak))

    # ---- response manager -------------------------------------------------------
    def respond(self, intent: Intent) -> str:
        if intent.name is IntentName.IDENTIFY_PERSON:
            return self._identify()
        if intent.name is IntentName.CONTACT_CAREGIVER:
            ids = intent.entities.get("person_ids", [])
            target = pm.get_person(ids[0]).name if len(ids) == 1 and pm.get_person(ids[0]) else None
            sent = self._notify(f"Patient asked to contact {target or 'the caregiver'} "
                                f"(said: “{intent.normalized_text}”).")
            return R.caregiver_reply(sent, target)
        if intent.name is IntentName.MEDICAL_QUESTION:
            if intent.entities.get("kind") == "symptom":
                sent = self._notify(f"Patient reported feeling unwell (said: “{intent.normalized_text}”).")
                return R.SYMPTOM_REPLY if sent else R.SYMPTOM_NO_ALERT
            return R.MEDICAL_DEFLECT
        reply = R.simple_reply(intent)
        return reply if reply is not None else R.NOT_UNDERSTOOD

    def _identify(self) -> str:
        frame = self.frame_provider() if self.frame_provider else None
        if frame is None or self.recognizer is None:
            return R.identify_reply(None, 0, camera_ok=False)
        try:
            result = self.recognizer(frame)
        except Exception:
            log.exception("Recognition failed")
            return "في مشكلة في التعرف دلوقتي."
        person_id, faces = result[0], result[1]
        usable = result[2] if len(result) > 2 else faces     # older 2-tuple recognizers
        return R.identify_reply(person_id, faces, camera_ok=True, usable_faces=usable)

    def _notify(self, message: str) -> bool:
        if self.notify_caregiver is None:
            return False
        try:
            return bool(self.notify_caregiver(message))
        except Exception:
            log.exception("Caregiver notification failed")
            return False

    def _say(self, text: str, speak: bool) -> Path | None:
        if not speak or self.speaker is None:
            return None
        try:
            return self.speaker.speak(text)
        except Exception:
            log.exception("TTS failed")
            return None


def recognize_largest_known(pipeline, gallery_loader) -> Callable[[np.ndarray], tuple[int | None, int, int]]:
    """Adapter over the existing RecognitionPipeline -> (person_id | None, faces_seen,
    usable_faces). The largest usable face decides; Unknown/Ambiguous is None (never guessed);
    faces too blurry/small/uncertain to analyse are counted but not matched."""
    def _run(frame: np.ndarray) -> tuple[int | None, int, int]:
        results = pipeline.analyze(frame, gallery=gallery_loader())
        usable = [r for r in results if r.match is not None]
        if not usable:
            return None, len(results), 0
        first = usable[0]                       # detector sorts by face area, largest first
        return (first.match.person_id if first.match.is_known else None), len(results), len(usable)
    return _run
