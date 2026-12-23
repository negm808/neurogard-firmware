"""Egyptian tashkeel lexicon applied before KemeTone (pronunciation fix requested after
listening tests: tone OK, vowels wrong without tashkeel)."""
import pytest

from audio import arabic_text as at

SAMPLE = "صباح الخير يا حاج، دي بنتك سارة. هي جاية تزورك النهارده، تحب أكلمها؟"


def test_sample_sentence_fully_diacritized_except_name():
    out = at.prepare_for_tts(SAMPLE)
    assert "صَبَاح الْخِير يَا حَاجّ" in out and "النَّهَارْدَه" in out and "أَكَلِّمْهَا" in out
    assert at.untashkeeled_words(SAMPLE) == ["سارة"]


def test_existing_tashkeel_is_never_overwritten():
    assert at.add_tashkeel("دَى") == "دَى"


def test_spelling_variants_match():
    lex = at.load_lexicon()
    assert at.add_tashkeel("النهاردة", lex) == at.add_tashkeel("النهارده", lex)
    assert at.add_tashkeel("إيه", lex) == at.add_tashkeel("ايه", lex)


def test_proclitic_waw():
    assert at.add_tashkeel("وبعد") == "وِبَعْد"


def test_times_spoken_with_tashkeel_and_no_repeated_period():
    out = at.prepare_for_tts("بكرة الساعة 10:30 الصبح")
    assert out == "بُكْرَة السَّاعَة عَشَرَة وِنُصّ الصُّبْح"


def test_all_assistant_templates_are_covered():
    """Every fixed reply the assistant can say must be fully diacritized."""
    from assistant import responses as R
    templates = [R.UNKNOWN_INFO, R.NOT_UNDERSTOOD, R.MEDICAL_DEFLECT, R.SYMPTOM_REPLY,
                 R.SYMPTOM_NO_ALERT, R.caregiver_reply(True), R.caregiver_reply(False),
                 R.identify_reply(None, 0, False), R.identify_reply(None, 0, True),
                 R.identify_reply(None, 2, True), R.FACE_UNCLEAR, "أهلًا بيك. أنا معاك، تحب تسأل عن إيه؟",
                 "العفو، أنا موجود لو احتجت حاجة.", "مفيش مواعيد متسجلة جاية.",
                 "مفيش تفكير متسجل في اليوم الجاي.", "معنديش ذكريات متسجلة دلوقتي."]
    missing = {w for t in templates for w in at.untashkeeled_words(t)}
    assert not missing, missing


def test_time_words_fully_covered():
    for h in range(24):
        for m in (0, 5, 15, 20, 30, 40, 45, 52):
            words = at.untashkeeled_words(at.time_to_words(h, m))
            assert not words, (h, m, words)


def test_user_entry_overrides_and_validates(tmp_path):
    path = tmp_path / "pron.tsv"
    at.save_user_pronunciation("سارة", "سَارَة", path)
    lex = at.load_lexicon(path)
    assert at.add_tashkeel("دي سارة", lex).endswith("سَارَة")
    with pytest.raises(ValueError):
        at.save_user_pronunciation("سارة", "سَلْمَى", path)      # different word
    with pytest.raises(ValueError):
        at.save_user_pronunciation("سارة", "سارة", path)         # no tashkeel added
    assert at.delete_user_pronunciation("سارة", path)
    assert at.add_tashkeel("سارة", at.load_lexicon(path)) == "سارة"


def test_tts_cache_key_changes_with_pronunciation(tmp_path, monkeypatch):
    from audio.tts_engine import KemeToneBackend

    class T:
        class settings:
            tts_speed = 0.9
    b = KemeToneBackend(T())
    before = b.cache_tag("دي سارة")
    path = tmp_path / "p.tsv"
    monkeypatch.setattr(at, "user_lexicon_path", lambda: path)
    at.save_user_pronunciation("سارة", "سَارَة", path)
    assert b.cache_tag("دي سارة") != before
