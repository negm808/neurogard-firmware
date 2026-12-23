"""Egyptian Arabic text-to-speech with Rabe3/kemetone (Kokoro / StyleTTS2, 82M, Apache-2.0).

Loading follows the model card and the repo's example.py exactly:
    model = KModel(repo_id=REPO, config="config.json", model="kemetone.pth").to(device).eval()
    voice = torch.load("voices/kemetone.pt", map_location=device)
    ipa   = EgyptianG2P()(text)                 # Cairene G2P shipped inside the HF repo
    audio = model(ipa, voice[len(ipa) - 1])     # 24 kHz mono

The `kemetone` G2P package is not on PyPI; it lives in the model repo, so the repo is
snapshot-downloaded at a pinned revision and that directory is put on sys.path.
Runtime needs: kokoro>=0.9.4 (pulls misaki + phonemizer-fork), torch, soundfile, and an
espeak-ng library (KEMETONE_ESPEAK_LIB to override). ~330 MB download, ~300 MB VRAM.
"""
from __future__ import annotations

import hashlib
import inspect
import logging
import os
import sys
import threading
import time
from pathlib import Path

import numpy as np

from audio.arabic_text import has_arabic, prepare_for_tts, split_sentences
from audio.audio_io import write_wav
from config.voice_settings import VoiceSettings, resolve_device

log = logging.getLogger(__name__)

SAMPLE_RATE = 24000
MAX_PHONEMES = 510          # the voice pack has one style vector per phoneme length
PAUSE_S = 0.25


class TTSError(RuntimeError):
    pass


class InvalidTextError(TTSError, ValueError):
    pass


class TTSModelError(TTSError):
    pass


class TTSInferenceError(TTSError):
    pass


def _remap_weight_norm(state_dict: dict, target_keys: set) -> dict:
    """Convert between torch weight-norm conventions so every tensor actually loads.

    The KemeTone checkpoint stores weight-normalised layers as
    `*.parametrizations.weight.original0/1` (torch.nn.utils.parametrizations.weight_norm),
    while kokoro 0.9.4 builds them with the legacy `*.weight_g / *.weight_v`. kokoro's own
    loader falls back to strict=False, which silently leaves ~300 decoder/predictor tensors
    at random init and produces noise. original0 == g and original1 == v, so a rename is exact.
    """
    out = {}
    for k, v in state_dict.items():
        k = k[7:] if k.startswith("module.") else k
        if k not in target_keys:
            for old, new in (("parametrizations.weight.original0", "weight_g"),
                             ("parametrizations.weight.original1", "weight_v"),
                             ("weight_g", "parametrizations.weight.original0"),
                             ("weight_v", "parametrizations.weight.original1")):
                if k == old or k.endswith("." + old):
                    alt = k[:len(k) - len(old)] + new
                    if alt in target_keys:
                        k = alt
                    break
        out[k] = v
    return out


def load_weights_strict(model, checkpoint_path: str) -> None:
    """Reload every KModel sub-module from the checkpoint and verify nothing was skipped.

    The only tolerated gaps are InstanceNorm affine parameters (`*.norm.weight/bias` inside
    AdaIN blocks), which the checkpoint does not contain and which keep their neutral
    initial values (1 / 0) — exactly as in kokoro's own loading."""
    import torch
    ckpt = torch.load(checkpoint_path, map_location="cpu", weights_only=True)
    for key, sd in ckpt.items():
        module = getattr(model, key)
        res = module.load_state_dict(_remap_weight_norm(sd, set(module.state_dict())), strict=False)
        bad_missing = [k for k in res.missing_keys if not k.endswith((".norm.weight", ".norm.bias"))]
        if bad_missing or res.unexpected_keys:
            raise RuntimeError(f"KemeTone weights did not load for '{key}': missing {bad_missing[:5]}, "
                               f"unexpected {list(res.unexpected_keys)[:5]}")


class KemeToneTTS:
    def __init__(self, settings: VoiceSettings | None = None) -> None:
        self.settings = settings or VoiceSettings.from_env()
        self._model = None
        self._voice = None
        self._g2p = None
        self._device = "cpu"
        self._speed_kw = False
        self._lock = threading.Lock()
        self.load_error = ""
        self.repo_dir: Path | None = None

    @property
    def loaded(self) -> bool:
        return self._model is not None

    def dependencies_present(self) -> bool:
        try:
            import kokoro  # noqa: F401
            import misaki  # noqa: F401
            return True
        except ImportError:
            return False

    def load(self, local_files_only: bool = False) -> None:
        with self._lock:
            if self._model is not None:
                return
            s = self.settings
            try:
                import torch
                from huggingface_hub import snapshot_download
            except ImportError as exc:
                self.load_error = f"Missing dependency: {exc.name}"
                raise TTSModelError(self.load_error) from exc
            t = time.time()
            try:
                if s.espeak_lib:
                    os.environ["KEMETONE_ESPEAK_LIB"] = s.espeak_lib
                if s.espeak_data:
                    os.environ["KEMETONE_ESPEAK_DATA"] = s.espeak_data
                repo = Path(snapshot_download(s.tts_model_id, revision=s.tts_model_revision,
                                              local_files_only=local_files_only))
                if str(repo) not in sys.path:
                    sys.path.insert(0, str(repo))
                from kokoro import KModel
                from kemetone import EgyptianG2P

                device = resolve_device(s.tts_device)
                model = KModel(repo_id=s.tts_model_id, config=str(repo / "config.json"),
                               model=str(repo / "kemetone.pth"))
                load_weights_strict(model, str(repo / "kemetone.pth"))   # see _remap_weight_norm
                model = model.to(device).eval()
                voice = torch.load(str(repo / "voices" / "kemetone.pt"), map_location=device,
                                   weights_only=True)
                g2p = EgyptianG2P()
            except Exception as exc:
                self.load_error = f"Could not load KemeTone: {type(exc).__name__}: {exc}"
                log.error(self.load_error)
                raise TTSModelError(self.load_error) from exc
            self._speed_kw = "speed" in inspect.signature(model.forward).parameters
            self._model, self._voice, self._g2p = model, voice, g2p
            self._device, self.repo_dir = device, repo
            self.load_error = ""
            log.info("KemeTone loaded on %s in %.1fs", device, time.time() - t)

    def status(self) -> str:
        if self.loaded:
            return f"KemeTone loaded on {self._device}"
        if not self.dependencies_present():
            return "KemeTone unavailable: install `kokoro` (Python 3.10-3.12)"
        return f"KemeTone not loaded{': ' + self.load_error if self.load_error else ''}"

    # ---- inference -------------------------------------------------------------
    def phonemize(self, sentence: str) -> str:
        if not self.loaded:
            self.load()
        return self._g2p(sentence)

    def _speak_phonemes(self, ipa: str) -> np.ndarray:
        import torch
        ref = self._voice[len(ipa) - 1]
        with torch.no_grad():
            if self._speed_kw:
                out = self._model(ipa, ref, speed=self.settings.tts_speed)
            else:
                out = self._model(ipa, ref)
        audio = out.audio if hasattr(out, "audio") else out
        return audio.detach().float().cpu().numpy().reshape(-1)

    def synthesize(self, text: str, tashkeel: bool = True) -> tuple[np.ndarray, int]:
        """Arabic text -> (float32 mono audio, 24000). Raises InvalidTextError for empty /
        non-Arabic text, TTSModelError / TTSInferenceError for model problems."""
        if not isinstance(text, str) or not text.strip():
            raise InvalidTextError("Text is empty.")
        prepared = prepare_for_tts(text, tashkeel=tashkeel)
        if not has_arabic(prepared):
            raise InvalidTextError("KemeTone speaks Arabic only; no Arabic text found.")
        sentences = split_sentences(prepared)
        if not sentences:
            raise InvalidTextError("Nothing speakable after text normalisation.")
        if not self.loaded:
            self.load()
        pause = np.zeros(int(PAUSE_S * SAMPLE_RATE), dtype=np.float32)
        pieces: list[np.ndarray] = []
        try:
            with self._lock:
                for sent in sentences:
                    ipa = self._g2p(sent)
                    if not ipa.strip():
                        continue
                    for chunk in self._fit(ipa):
                        pieces += [self._speak_phonemes(chunk), pause]
        except TTSError:
            raise
        except Exception as exc:
            raise TTSInferenceError(f"KemeTone inference failed: {type(exc).__name__}: {exc}") from exc
        if not pieces:
            raise InvalidTextError("The phonemiser produced no output for this text.")
        audio = np.concatenate(pieces[:-1])
        peak = float(np.max(np.abs(audio))) if audio.size else 0.0
        if peak > 1.0:
            audio = audio / peak
        return audio.astype(np.float32), SAMPLE_RATE

    @staticmethod
    def _fit(ipa: str) -> list[str]:
        """Split a phoneme string at spaces so no piece exceeds the 510-phoneme context."""
        limit = MAX_PHONEMES - 10
        if len(ipa) <= limit:
            return [ipa]
        out, buf = [], ""
        for w in ipa.split(" "):
            if len(buf) + len(w) + 1 > limit and buf:
                out.append(buf.strip())
                buf = ""
            buf += w[:limit] + " "
        if buf.strip():
            out.append(buf.strip())
        return out

    def save(self, audio: np.ndarray, path: Path | None = None, sr: int = SAMPLE_RATE) -> Path:
        if path is None:
            h = hashlib.sha1(audio.tobytes()).hexdigest()[:16]
            path = self.settings.tts_output_dir / f"kemetone_{h}.wav"
        return write_wav(Path(path), audio, sr)

    def synthesize_to_file(self, text: str, path: Path) -> Path:
        audio, sr = self.synthesize(text)
        return write_wav(Path(path), audio, sr)


_instance: KemeToneTTS | None = None
_inst_lock = threading.Lock()


def get_kemetone() -> KemeToneTTS:
    global _instance
    with _inst_lock:
        if _instance is None:
            _instance = KemeToneTTS()
        return _instance


def synthesize(text: str) -> tuple[np.ndarray, int]:
    return get_kemetone().synthesize(text)
