"""Write KemeTone listening-test clips to data/audio/eval/.

    python scripts/tts_eval.py              # with and without tashkeel, side by side
    python scripts/tts_eval.py --only-new

For each sentence: <name>.wav (with Egyptian tashkeel) and <name>_no_tashkeel.wav, plus
<name>.txt with the exact text and phonemes sent to the model.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from audio.arabic_text import prepare_for_tts, untashkeeled_words  # noqa: E402
from audio.kemetone_tts import KemeToneTTS  # noqa: E402
from config.settings import SETTINGS  # noqa: E402

# Names are diacritized by hand here; in the app, caregivers add them on the Voice page.
SENTENCES = {
    "sample_sara": "صباح الخير يا حاج، دي بنتك سَارَة. هي جاية تزورك النهارده، تحب أكلمها؟",
    "reminder_med": "يا حاج، دلوقتي معاد الدوا اللي الدكتور كتبهولك.",
    "appointment": "عندك معاد مع الدكتور بكرة الساعة 10:30 الصبح.",
    "unknown": "معنديش معلومة عن ده. ممكن تسأل اللي بيراعيك.",
    "jeem_qaf": "قال لي إن الجو جميل النهارده وعايز يقعد في الجنينة.",
}

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--only-new", action="store_true")
    a = ap.parse_args()
    out = SETTINGS.audio_dir / "eval"
    out.mkdir(parents=True, exist_ok=True)
    tts = KemeToneTTS()
    tts.load()
    for name, text in SENTENCES.items():
        prepared = prepare_for_tts(text)
        audio, sr = tts.synthesize(text)
        tts.save(audio, out / f"{name}.wav", sr)
        info = [f"input:     {text}", f"tashkeel:  {prepared}", f"phonemes:  {tts.phonemize(prepared)}"]
        if not a.only_new:
            bare, sr = tts.synthesize(text, tashkeel=False)
            tts.save(bare, out / f"{name}_no_tashkeel.wav", sr)
            info.append(f"phonemes without tashkeel: {tts.phonemize(prepare_for_tts(text, tashkeel=False))}")
        missing = untashkeeled_words(text)
        if missing:
            info.append("no tashkeel for: " + "، ".join(missing))
        (out / f"{name}.txt").write_text("\n".join(info) + "\n", encoding="utf-8")
        print(name, "->", prepared)
    print("written to", out)
