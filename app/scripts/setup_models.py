"""Download model weights once.

    python scripts/setup_models.py            # everything
    python scripts/setup_models.py --stt --tts

Sizes: InsightFace buffalo_l ~280 MB, HuBERT Egyptian ~1.26 GB, KemeTone ~330 MB.
Set HF_HOME in .env to keep the Hugging Face cache off a full system drive.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config.voice_settings import VoiceSettings  # noqa: E402  (loads .env, incl. HF_HOME)

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--faces", action="store_true")
    ap.add_argument("--stt", action="store_true")
    ap.add_argument("--tts", action="store_true")
    a = ap.parse_args()
    everything = not (a.faces or a.stt or a.tts)
    vs = VoiceSettings.from_env()
    if a.faces or everything:
        from insightface.app import FaceAnalysis
        FaceAnalysis(name="buffalo_l", providers=["CPUExecutionProvider"])
        print("buffalo_l ready.")
    if a.stt or everything:
        from huggingface_hub import snapshot_download
        p = snapshot_download(vs.stt_model_id, allow_patterns=["*.json", "model.safetensors"])
        print("STT ready:", p)
    if a.tts or everything:
        from huggingface_hub import snapshot_download
        p = snapshot_download(vs.tts_model_id, revision=vs.tts_model_revision)
        print("TTS ready:", p)
