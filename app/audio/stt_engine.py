"""Egyptian Arabic speech-to-text with omarxadel/hubert-large-arabic-egyptian.

Verified against the model repo (config.json / preprocessor_config.json / vocab.json):
- HubertForCTC + Wav2Vec2Processor (Wav2Vec2FeatureExtractor @ 16 kHz, do_normalize=true,
  return_attention_mask=true) + Wav2Vec2CTCTokenizer ("|" word delimiter).
- vocab.json has 43 entries but config says vocab_size=45 -> logits 43..44 are masked.
- Output alphabet: 33 Arabic letters, no diacritics, no hamza-on-alef forms, plus corpus
  markers (* + / 2 [ ] ~) which are stripped from the transcript.
- No language model: greedy CTC decoding.
- License: CC-BY-NC-4.0 (non-commercial use only).

Resources: ~1.26 GB weights; ~1.3 GB RAM on CPU (fp32), ~0.7 GB VRAM on CUDA (fp16).
"""
from __future__ import annotations

import logging
import re
import threading
import time

import numpy as np

from audio.audio_io import AudioInput, load_audio
from config.voice_settings import VoiceSettings, resolve_device

log = logging.getLogger(__name__)

_MARKERS = re.compile(r"[*+/\[\]~2]|\[UNK\]|\[PAD\]|<s>|</s>")
_SPACES = re.compile(r"\s+")


class STTError(RuntimeError):
    pass


class STTModelError(STTError):
    """The model could not be loaded (not downloaded, no network, wrong id, OOM)."""


class STTInferenceError(STTError):
    pass


def clean_transcript(text: str) -> str:
    text = text.replace("[UNK]", " ").replace("[PAD]", " ")
    text = _MARKERS.sub(" ", text)
    return _SPACES.sub(" ", text).strip()


class HubertSTT:
    def __init__(self, settings: VoiceSettings | None = None) -> None:
        self.settings = settings or VoiceSettings.from_env()
        self._model = None
        self._processor = None
        self._device = "cpu"
        self._dtype = None
        self._vocab_len = None
        self._lock = threading.Lock()
        self.load_error: str = ""

    # ---- loading (separate from inference) ---------------------------------------
    @property
    def loaded(self) -> bool:
        return self._model is not None

    def load(self, local_files_only: bool = False) -> None:
        with self._lock:
            if self._model is not None:
                return
            try:
                import torch
                from transformers import AutoModelForCTC, AutoProcessor
            except ImportError as exc:
                self.load_error = f"Missing dependency: {exc.name}"
                raise STTModelError(self.load_error) from exc
            mid = self.settings.stt_model_id
            device = resolve_device(self.settings.stt_device)
            dtype = torch.float16 if device == "cuda" else torch.float32
            t = time.time()
            try:
                processor = AutoProcessor.from_pretrained(mid, local_files_only=local_files_only)
                model = AutoModelForCTC.from_pretrained(mid, local_files_only=local_files_only,
                                                        dtype=dtype)
                model.to(device).eval()
            except Exception as exc:
                self.load_error = f"Could not load STT model '{mid}': {type(exc).__name__}: {exc}"
                log.error(self.load_error)
                raise STTModelError(self.load_error) from exc
            self._processor, self._model = processor, model
            self._device, self._dtype = device, dtype
            self._vocab_len = len(processor.tokenizer.get_vocab())
            self.load_error = ""
            log.info("STT model %s loaded on %s in %.1fs", mid, device, time.time() - t)

    def status(self) -> str:
        if self.loaded:
            return f"HuBERT Egyptian loaded on {self._device}"
        return f"Not loaded{': ' + self.load_error if self.load_error else ''}"

    # ---- inference --------------------------------------------------------------
    def _infer(self, chunk: np.ndarray) -> str:
        import torch
        sr = self.settings.stt_sample_rate
        inputs = self._processor.feature_extractor(chunk, sampling_rate=sr, return_tensors="pt",
                                                   return_attention_mask=True)
        values = inputs.input_values.to(self._device, dtype=self._dtype)
        mask = inputs.attention_mask.to(self._device) if "attention_mask" in inputs else None
        with torch.inference_mode():
            logits = self._model(values, attention_mask=mask).logits
        if self._vocab_len and logits.shape[-1] > self._vocab_len:
            logits[..., self._vocab_len:] = float("-inf")    # ids with no vocab entry
        ids = torch.argmax(logits, dim=-1)
        return self._processor.tokenizer.batch_decode(ids.cpu())[0]

    def transcribe(self, audio_input: AudioInput) -> str:
        """audio file path / bytes / file-like / (samples, sr) -> clean Arabic text.
        Returns "" when the model hears no speech. Raises AudioError for bad input,
        STTModelError / STTInferenceError for model problems."""
        s = self.settings
        audio = load_audio(audio_input, target_sr=s.stt_sample_rate,
                           min_seconds=s.stt_min_seconds, max_seconds=s.stt_max_seconds)
        if not self.loaded:
            self.load()
        step = int(s.stt_chunk_seconds * s.stt_sample_rate)
        parts: list[str] = []
        try:
            with self._lock:
                for i in range(0, audio.size, step):
                    chunk = audio[i:i + step]
                    if chunk.size < int(s.stt_min_seconds * s.stt_sample_rate):
                        continue
                    parts.append(self._infer(chunk))
        except Exception as exc:
            if "out of memory" in str(exc).lower():
                try:
                    import torch
                    torch.cuda.empty_cache()
                except Exception:
                    pass
            raise STTInferenceError(f"STT inference failed: {type(exc).__name__}: {exc}") from exc
        return clean_transcript(" ".join(parts))


_instance: HubertSTT | None = None
_inst_lock = threading.Lock()


def get_stt() -> HubertSTT:
    """Process-wide instance: the model is loaded once and reused."""
    global _instance
    with _inst_lock:
        if _instance is None:
            _instance = HubertSTT()
        return _instance


def transcribe(audio_input: AudioInput) -> str:
    return get_stt().transcribe(audio_input)
