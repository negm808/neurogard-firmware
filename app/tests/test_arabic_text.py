from datetime import datetime

from audio.arabic_text import (datetime_to_words, has_arabic, normalize_for_matching,
                               number_to_words, prepare_for_tts, split_sentences, time_to_words)


def test_normalize_variants():
    assert normalize_for_matching("أَحْمَد") == normalize_for_matching("احمد") == "احمد"
    assert normalize_for_matching("سارة؟") == "ساره"
    assert normalize_for_matching("مستشفى") == "مستشفي"


def test_numbers():
    assert number_to_words(3) == "تلاتة"
    assert number_to_words(11) == "حداشر"
    assert number_to_words(25) == "خمسة وعشرين"
    assert number_to_words(100) == "مية"
    assert number_to_words(2025) == "ألفين وخمسة وعشرين"


def test_times():
    assert time_to_words(15, 30) == "تلاتة ونص العصر"
    assert time_to_words(9, 15) == "تسعة وربع الصبح"
    assert time_to_words(8, 45) == "تسعة إلا ربع الصبح"
    assert time_to_words(0, 0) == "اتناشر بالليل"


def test_datetime_words_today_tomorrow():
    now = datetime(2026, 11, 28, 8, 0)
    assert datetime_to_words(datetime(2026, 11, 28, 10, 0), now).startswith("النهارده")
    assert datetime_to_words(datetime(2026, 11, 29, 10, 0), now).startswith("بكرة")


def test_prepare_for_tts_removes_digits_and_latin():
    t = prepare_for_tts("المعاد الساعة 3:30 مع Dr. Ali و ٢ حباية", tashkeel=False)
    assert not any(c.isdigit() for c in t) and "Dr" not in t
    assert "تلاتة ونص" in t and "اتنين" in t


def test_split_sentences():
    s = split_sentences("صباح الخير يا حاج. دي بنتك سارة؟ هي جاية النهارده!")
    assert len(s) == 3
    long = "، ".join(["دي جملة طويلة شوية"] * 40)
    parts = split_sentences(long, max_chars=100)
    assert len(parts) > 1 and all(len(p) <= 100 for p in parts)


def test_split_drops_non_arabic():
    assert split_sentences("hello. world.") == []
    assert has_arabic("اهلا") and not has_arabic("hello")
