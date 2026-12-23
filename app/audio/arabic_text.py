"""Arabic text utilities shared by STT post-processing, intent matching and TTS.

- normalize_for_matching(): makes keyword matching robust to how HuBERT spells words
  (its vocabulary has no diacritics and no hamza-on-alef forms).
- prepare_for_tts() / split_sentences(): KemeTone does not handle digits or Latin script
  and has a 510-token context, so numbers become Egyptian Arabic words and long text is
  split at sentence boundaries.
"""
from __future__ import annotations

import re
import threading
from datetime import datetime
from pathlib import Path

TASHKEEL = re.compile(r"[ؐ-ًؚ-ٰٟۖ-ۭ]")
TATWEEL = "ـ"
_AR_LETTER = re.compile(r"[ء-ي]")
_LATIN = re.compile(r"[A-Za-z]+")
_EAST_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

ONES = ["صفر", "واحد", "اتنين", "تلاتة", "أربعة", "خمسة", "ستة", "سبعة", "تمانية", "تسعة", "عشرة",
        "حداشر", "اتناشر", "تلتاشر", "أربعتاشر", "خمستاشر", "ستاشر", "سبعتاشر", "تمنتاشر", "تسعتاشر"]
TENS = {20: "عشرين", 30: "تلاتين", 40: "أربعين", 50: "خمسين", 60: "ستين", 70: "سبعين",
        80: "تمانين", 90: "تسعين"}
HUNDREDS = {1: "مية", 2: "ميتين", 3: "تلتمية", 4: "ربعمية", 5: "خمسمية", 6: "ستمية",
            7: "سبعمية", 8: "تمنمية", 9: "تسعمية"}
HOURS = ["اتناشر", "واحدة", "اتنين", "تلاتة", "أربعة", "خمسة", "ستة", "سبعة", "تمانية", "تسعة",
         "عشرة", "حداشر"]


def has_arabic(text: str) -> bool:
    return bool(_AR_LETTER.search(text or ""))


def strip_diacritics(text: str) -> str:
    return TASHKEEL.sub("", text).replace(TATWEEL, "")


def normalize_for_matching(text: str) -> str:
    """Lower-variance form for keyword/name matching (never used for display or TTS)."""
    t = strip_diacritics(text or "")
    t = re.sub("[إأآٱ]", "ا", t)
    t = t.replace("ى", "ي").replace("ة", "ه").replace("ؤ", "و").replace("ئ", "ي")
    t = re.sub(r"[^\w\s]", " ", t)
    return re.sub(r"\s+", " ", t).strip().lower()


def number_to_words(n: int) -> str:
    """Egyptian colloquial cardinal for 0..9999 (digits read one by one beyond that)."""
    if n < 0:
        return "سالب " + number_to_words(-n)
    if n < 20:
        return ONES[n]
    if n < 100:
        t, o = divmod(n, 10)
        return TENS[t * 10] if o == 0 else f"{ONES[o]} و{TENS[t * 10]}"
    if n < 1000:
        h, r = divmod(n, 100)
        return HUNDREDS[h] if r == 0 else f"{HUNDREDS[h]} و{number_to_words(r)}"
    if n < 10000:
        th, r = divmod(n, 1000)
        head = {1: "ألف", 2: "ألفين"}.get(th, f"{ONES[th]} تلاف")
        return head if r == 0 else f"{head} و{number_to_words(r)}"
    return " ".join(ONES[int(d)] for d in str(n))


def day_period(hour: int) -> str:
    if 5 <= hour < 12:
        return "الصبح"
    if 12 <= hour < 15:
        return "الضهر"
    if 15 <= hour < 18:
        return "العصر"
    if 18 <= hour < 20:
        return "المغرب"
    return "بالليل"


def time_to_words(hour: int, minute: int, with_period: bool = True) -> str:
    """14:30 -> 'اتنين ونص الضهر'. Uses the usual Egyptian quarter/third/half phrasing."""
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError("invalid time")
    h, period_hour = hour, hour
    if minute in (40, 45):
        h = (hour + 1) % 24
    name = HOURS[h % 12]
    suffix = {0: "", 15: " وربع", 20: " وتلت", 30: " ونص", 40: " إلا تلت", 45: " إلا ربع"}
    if minute in suffix:
        words = name + suffix[minute]
    elif minute == 1:
        words = f"{name} ودقيقة"
    elif minute == 2:
        words = f"{name} ودقيقتين"
    elif minute <= 10:
        words = f"{name} و{number_to_words(minute)} دقايق"
    else:
        words = f"{name} و{number_to_words(minute)} دقيقة"
    return f"{words} {day_period(period_hour)}" if with_period else words


def datetime_to_words(when: datetime, now: datetime | None = None) -> str:
    now = now or datetime.now()
    delta = (when.date() - now.date()).days
    day = {0: "النهارده", 1: "بكرة", 2: "بعد بكرة"}.get(delta)
    if day is None:
        days = ["الاتنين", "التلات", "الأربع", "الخميس", "الجمعة", "السبت", "الحد"]
        day = f"يوم {days[when.weekday()]}"
    return f"{day} الساعة {time_to_words(when.hour, when.minute)}"


# ---- Egyptian tashkeel lexicon --------------------------------------------------------
BUILTIN_LEXICON = Path(__file__).resolve().parent / "lexicon" / "egyptian_tashkeel.tsv"
_WORD = re.compile(r"[ء-يً-ْٰ]+")
_HAS_TASHKEEL = re.compile(r"[ً-ْٰ]")
_PREFIX_TASHKEEL = {"و": "وِ", "ب": "بِ", "ف": "فَ", "ل": "لِ"}
_lex_cache: dict[str, dict[str, str]] = {}
_lex_lock = threading.Lock()


def lexicon_key(word: str) -> str:
    w = strip_diacritics(word)
    w = re.sub("[إأآٱ]", "ا", w)
    return w.replace("ى", "ي").replace("ة", "ه")


def read_lexicon(path: Path | None) -> dict[str, str]:
    out: dict[str, str] = {}
    if not path or not Path(path).exists():
        return out
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "\t" not in line:
            continue
        bare, vocal = (x.strip() for x in line.split("\t", 1))
        if bare and vocal and " " not in bare:
            out[lexicon_key(bare)] = vocal
    return out


def user_lexicon_path() -> Path:
    from config.settings import SETTINGS
    return SETTINGS.base_dir / "data" / "pronunciation.tsv"


def load_lexicon(user_path: Path | None = None, refresh: bool = False) -> dict[str, str]:
    """Built-in Egyptian lexicon, overridden by the caregiver's data/pronunciation.tsv."""
    user_path = user_path or user_lexicon_path()
    key = str(user_path)
    with _lex_lock:
        if refresh or key not in _lex_cache:
            lex = read_lexicon(BUILTIN_LEXICON)
            lex.update(read_lexicon(user_path))
            _lex_cache[key] = lex
        return _lex_cache[key]


def save_user_pronunciation(bare: str, vocalized: str, user_path: Path | None = None) -> None:
    """Add/replace one caregiver entry (e.g. a family member's name)."""
    bare, vocalized = bare.strip(), vocalized.strip()
    if not bare or not vocalized or " " in bare or " " in vocalized:
        raise ValueError("Enter one word and the same word with tashkeel.")
    if not _HAS_TASHKEEL.search(vocalized):
        raise ValueError("The second field has no tashkeel.")
    if lexicon_key(vocalized) != lexicon_key(bare):
        raise ValueError("The diacritized form must spell the same word (only add tashkeel).")
    path = user_path or user_lexicon_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    entries = read_lexicon(path)
    entries[lexicon_key(bare)] = vocalized
    lines = ["# Caregiver pronunciation entries: word<TAB>word with tashkeel"]
    lines += [f"{k}\t{v}" for k, v in sorted(entries.items())]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    load_lexicon(path, refresh=True)


def delete_user_pronunciation(bare: str, user_path: Path | None = None) -> bool:
    path = user_path or user_lexicon_path()
    entries = read_lexicon(path)
    if entries.pop(lexicon_key(bare), None) is None:
        return False
    lines = ["# Caregiver pronunciation entries: word<TAB>word with tashkeel"]
    lines += [f"{k}\t{v}" for k, v in sorted(entries.items())]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    load_lexicon(path, refresh=True)
    return True


def _vocalize_word(word: str, lex: dict[str, str]) -> str:
    if _HAS_TASHKEEL.search(word):
        return word                       # caregiver-supplied tashkeel always wins
    k = lexicon_key(word)
    if k in lex:
        return lex[k]
    # one fused proclitic: و / ب / ف / ل + a known word (e.g. وبعد -> وِبَعْد)
    if len(k) > 3 and k[0] in _PREFIX_TASHKEEL and k[1:] in lex:
        return _PREFIX_TASHKEEL[k[0]] + lex[k[1:]]
    return word


def add_tashkeel(text: str, lex: dict[str, str] | None = None) -> str:
    """Add Egyptian tashkeel to words found in the lexicon; unknown words stay bare
    (KemeTone then guesses their vowels, usually in MSA style)."""
    lex = load_lexicon() if lex is None else lex
    return _WORD.sub(lambda m: _vocalize_word(m.group(), lex), text or "")


def untashkeeled_words(text: str, lex: dict[str, str] | None = None) -> list[str]:
    """Words KemeTone would have to guess — shown to caregivers so they can add them."""
    lex = load_lexicon() if lex is None else lex
    voc = add_tashkeel(prepare_for_tts(text, tashkeel=False), lex)
    seen: list[str] = []
    for w in _WORD.findall(voc):
        if len(w) > 1 and not _HAS_TASHKEEL.search(w) and w not in seen:
            seen.append(w)
    return seen


_TIME = re.compile(r"\b([01]?\d|2[0-3])[:٫.]([0-5]\d)\b")
_NUM = re.compile(r"\d+")


_PERIOD_WORDS = ("الصبح", "صباحا", "صباحًا", "الضهر", "الظهر", "العصر", "المغرب", "بالليل", "مساء", "مساءً", "بليل")


def _time_match_to_words(m: re.Match) -> str:
    """Skip the time-of-day word when the text already says it ("10:30 الصبح")."""
    after = strip_diacritics(m.string[m.end():m.end() + 12]).strip()
    said = any(after.startswith(w) for w in _PERIOD_WORDS)
    return time_to_words(int(m.group(1)), int(m.group(2)), with_period=not said)


def prepare_for_tts(text: str, tashkeel: bool = True) -> str:
    """Normalise text so KemeTone can read it: digits -> words, times -> words, no Latin,
    then Egyptian tashkeel from the lexicon (the model card: diacritized input is needed
    for correct Egyptian vowels)."""
    t = (text or "").translate(_EAST_DIGITS)
    t = _TIME.sub(_time_match_to_words, t)
    t = _NUM.sub(lambda m: number_to_words(int(m.group())), t)
    t = _LATIN.sub(" ", t)
    t = t.replace(TATWEEL, "")
    t = re.sub(r"[\"'`«»()\[\]{}<>*_#|\\/]", " ", t)
    t = re.sub(r"\s*([،,؛;.!؟?])\s*", r"\1 ", t)
    t = t.replace(",", "،").replace(";", "؛").replace("?", "؟")
    t = re.sub(r"\s+", " ", t).strip()
    return add_tashkeel(t) if tashkeel else t


_SENT_END = re.compile(r"(?<=[.!؟?؛\n])\s+")


def split_sentences(text: str, max_chars: int = 220) -> list[str]:
    """Split at sentence punctuation; overly long pieces are split again at commas, then
    at word boundaries, so each piece stays well inside the model's 510-token context."""
    out: list[str] = []
    for sent in _SENT_END.split(text.strip()):
        sent = sent.strip()
        if not sent:
            continue
        if len(sent) <= max_chars:
            out.append(sent)
            continue
        buf = ""
        for piece in re.split(r"(?<=،)\s*", sent):
            if len(piece) > max_chars:
                for word in piece.split():
                    if len(buf) + len(word) + 1 > max_chars and buf:
                        out.append(buf.strip())
                        buf = ""
                    buf += word + " "
                continue
            if len(buf) + len(piece) + 1 > max_chars and buf:
                out.append(buf.strip())
                buf = ""
            buf += piece + " "
        if buf.strip():
            out.append(buf.strip())
    return [s for s in out if has_arabic(s)]
