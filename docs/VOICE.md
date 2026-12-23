# Voice: STT, TTS and the assistant

## Environment
KemeTone needs `kokoro`, which supports Python 3.10–3.12 only. The project uses a Python 3.11 venv:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python -m pip install torch --index-url https://download.pytorch.org/whl/cu126
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python scripts\setup_models.py --stt --tts
```
On this PC the C: drive is almost full: set `HF_HOME=D:\dev_cache\huggingface` in `.env` (and
`TMP`/`PIP_CACHE_DIR` on D: while installing). If the torch download keeps failing, download the
wheel with a resumable tool (e.g. `curl -C -`) and `pip install` the local file.

## STT — `omarxadel/hubert-large-arabic-egyptian`
- Architecture verified from the repo: `HubertForCTC`, `Wav2Vec2Processor`
  (16 kHz, `do_normalize=true`, attention mask), `Wav2Vec2CTCTokenizer`, greedy CTC, no LM.
- Loaded with `AutoProcessor` / `AutoModelForCTC` (model card usage); loading is separate from
  inference and happens once (`audio.stt_engine.get_stt()`).
- Preprocessing (`audio/audio_io.py`): WAV/FLAC/OGG/MP3 via libsndfile → float32 → mono → resample
  to 16 kHz (`scipy.signal.resample_poly`). Empty, silent, too short (<0.3 s), too long (>120 s),
  NaN and undecodable input raise clear errors. No extra loudness normalisation (the feature
  extractor normalises). m4a/webm are rejected (ffmpeg is not used).
- `vocab.json` has 43 tokens but the head has 45 outputs → ids 43–44 are masked.
- Output has no diacritics and no أ/إ/آ; corpus markers `* + / 2 [ ] ~` are stripped.
- Long audio is processed in 30 s chunks.
- **Resources:** 1.26 GB download (safetensors); ~1.3 GB RAM on CPU (fp32); ~0.7 GB VRAM on CUDA (fp16).
- **License: CC-BY-NC-4.0 — non-commercial use only.** Reported test WER ≈ 25.6–25.9 % (model card, self-reported).

```python
from audio.stt_engine import transcribe
text = transcribe("question.wav")
```

## TTS — `Rabe3/kemetone`
- Kokoro/StyleTTS2 fine-tune (82 M params), single female Cairene voice, 24 kHz, **Apache-2.0**.
- Loading follows the repo's `example.py`: `KModel(repo_id, config, model)`, `voices/kemetone.pt`,
  `EgyptianG2P` (ships inside the HF repo, so the repo is snapshot-downloaded at pinned revision
  `9d65fab` and added to `sys.path`).
- Needs espeak-ng (through `misaki`/`phonemizer`). If it is not found, install eSpeak NG and set
  `KEMETONE_ESPEAK_LIB` (and `KEMETONE_ESPEAK_DATA`).
- Text preprocessing (`audio/arabic_text.py`): digits and times → Egyptian Arabic words
  (`10:30` → «عشرة ونص الصبح»), Latin removed, punctuation normalised, split into sentences,
  each kept under the 510-phoneme context; 250 ms pause between sentences.
- Diacritics improve vowels (the model card recommends diacritized input). Fixed reply templates
  are short and use Egyptian spelling; no automatic diacritizer is added.
- `TTS_SPEED` (default 0.9) is passed to `KModel.forward(speed=…)` when that argument exists.
- **Resources:** ~330 MB download, ~300 MB VRAM; runs on CPU too.

```python
from audio.kemetone_tts import synthesize, get_kemetone
audio, sr = synthesize("صباح الخير يا حاج، دي بنتك سارة.")
get_kemetone().save(audio, "out.wav")
```
In the app, `TTSEngine` tries KemeTone first for Arabic, then Piper, then espeak-ng.

### Egyptian tashkeel (added after the first listening test)
First listening test (2026-11-28): voice and tone judged good, pronunciation wrong without tashkeel.
Second listening test (same day, with the lexicon): pronunciation judged better by the project owner.
Fix: `prepare_for_tts` now diacritizes every word it knows from
`audio/lexicon/egyptian_tashkeel.tsv` (Cairene vowels: النَّهَارْدَه، دِلْوَقْتِي، عَشَان، كِدَه …),
including all assistant reply templates, numbers and time phrases (enforced by
`tests/test_tashkeel.py`). Words that already carry tashkeel are never changed.
Names and other words: caregivers add them on **Voice Assistant → Pronunciation**
(saved to `data/pronunciation.tsv`, which overrides the built-in list); the page lists words the
voice would have to guess. Cached audio is regenerated automatically when a pronunciation changes.
Listening clips: `python scripts	ts_eval.py` writes `<name>.wav` (with tashkeel) and
`<name>_no_tashkeel.wav` (before) plus the exact text/phonemes.

### Pronunciation evaluation (needs a human)
`pytest -m model` writes `data/audio/eval/*.wav` plus the text and phonemes for each sentence
(including «صباح الخير يا حاج، دي بنتك سارة. هي جاية تزورك النهارده، تحب أكلمها؟»). Listen and check:
ج as /g/, ق as glottal stop, natural Cairene vowels, calm pace. This has **not** been judged by ear yet.

## Voice assistant
Intents (rule-based, `assistant/intents.py`): identify person (camera), person info, memories,
reminders, appointments (reminders whose type is Appointment / Family visit), contact caregiver,
medical question (deflect), time, greeting, thanks, unknown.

- UI: **Voice Assistant** page (browser microphone via `st.audio_input`, upload, or typed text).
- CLI: `python scripts\voice_cli.py --mic 5` / `--file q.wav` / `--say "…"`.
- Names are matched as stored. HuBERT outputs Arabic script, so enter people's names in Arabic
  (e.g. «سارة») for voice questions to find them.

## Verification (2026-11-28, RTX 4060 laptop, Python 3.11, torch 2.14.1+cu126, transformers 4.57.6, kokoro 0.9.4)
- HuBERT on KemeTone's own published sample clip (`samples/voice-notes/voice-note-02-morning.wav`):
  near-verbatim transcript; identical on CPU fp32, CUDA fp16 and CUDA fp32.
- KemeTone → HuBERT round trip, test sentence: «صباح الخير ي حاجه جدي بنت كيسار ا هي جايد زورك النهارده تحب بيكلمها»
  (names/short words degrade; this is synthetic speech, **not** a real-world accuracy measure).
- Full turn (synthetic audio → STT → intent → reply → KemeTone WAV): «صباح الخير عندي ايه النهارده» → `reminders` → spoken reply.
- Very short utterances (e.g. «مين سارة») are often mis-heard; ask users to speak a full sentence.
- No real recordings of the patient/family were available, so real-speech WER is **not measured**.

### Known issue fixed in this project: KemeTone produced noise with kokoro 0.9.4
The checkpoint stores weight-normalised layers as `parametrizations.weight.original0/1`, while
kokoro 0.9.4 builds legacy `weight_g/weight_v` layers and silently loads with `strict=False`,
leaving ~300 decoder/predictor tensors random (output = broadband noise). `audio/kemetone_tts.py`
remaps the keys and re-loads every module, failing loudly if anything else is missing
(`load_weights_strict`). Regression tests: `tests/test_kemetone_weights.py` and
`test_tts_output_is_speech_not_noise`.
