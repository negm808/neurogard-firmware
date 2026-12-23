"""Voice assistant from the terminal.

    python scripts/voice_cli.py --file question.wav     # transcribe + answer a recording
    python scripts/voice_cli.py --mic 5                 # record 5 s from the microphone
    python scripts/voice_cli.py --say "صباح الخير يا حاج"  # TTS only, writes + plays a WAV
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config.settings import setup_logging  # noqa: E402
from config.voice_settings import VoiceSettings  # noqa: E402

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--file")
    g.add_argument("--mic", type=float, metavar="SECONDS")
    g.add_argument("--say")
    a = ap.parse_args()
    setup_logging()
    vs = VoiceSettings.from_env()
    from database.db import init_db
    from audio.audio_manager import AudioManager
    init_db()
    from config.hardware_settings import HardwareSettings
    from hardware.pico_audio import PicoAudioClient
    speaker = AudioManager(output=vs.audio_output, pico_player=PicoAudioClient(HardwareSettings.from_env()))
    if a.say:
        wav = speaker.engine.synthesize(a.say)
        print("WAV:", wav, "| backend:", speaker.engine.last_backend)
        if wav:
            print("playback:", speaker.play(wav), speaker.last_playback)
        sys.exit(0 if wav else 1)
    if a.mic:
        import sounddevice as sd
        print(f"Recording {a.mic:.0f}s… speak now")
        rec = sd.rec(int(a.mic * 16000), samplerate=16000, channels=1, dtype="float32",
                     device=vs.audio_input_device)
        sd.wait()
        audio = (rec[:, 0], 16000)
    else:
        audio = a.file
    from assistant.voice_assistant import VoiceAssistant
    turn = VoiceAssistant(speaker=speaker).handle_audio(audio)
    print("Heard :", turn.transcript)
    print("Intent:", turn.intent.name.value, f"({turn.intent.confidence:.2f})")
    print("Reply :", turn.reply_text)
    print("WAV   :", turn.wav_path, "|", speaker.last_playback)
    for e in turn.errors:
        print("Error :", e)
