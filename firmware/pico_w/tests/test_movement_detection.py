import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from movement_detection import MovementDetector


REST = {"ax": 0.0, "ay": 0.0, "az": 9.80665}
STILL = {"gx": 0.0, "gy": 0.0, "gz": 0.0}


def test_normal_movement_does_not_raise_event():
    detector = MovementDetector()
    for tick in range(20):
        assert detector.update(REST, STILL, tick * 40) is None


def test_repeated_unusual_samples_create_unconfirmed_event():
    detector = MovementDetector(impact_threshold_g=5, movement_threshold_g=2)
    impact = {"ax": 0.0, "ay": 0.0, "az": 25.0}
    result = None
    for tick in range(5):
        result = detector.update(impact, STILL, tick * 40)
    assert result["event_type"] == "unusual_movement"
    assert result["details"]["classification"] == "unconfirmed"


def test_possible_fall_requires_impact_then_stillness_and_recovers():
    detector = MovementDetector(impact_threshold_g=2.8, stillness_ms=1000)
    detector.update({"ax": 0, "ay": 0, "az": 30}, STILL, 100)
    assert detector.update(REST, STILL, 500) is None
    result = detector.update(REST, STILL, 1200)
    assert result["event_type"] == "possible_fall"
    assert detector.update(REST, STILL, 1300) is None


def test_missing_or_invalid_samples_clear_pending_candidate():
    detector = MovementDetector(stillness_ms=100)
    detector.update({"ax": 0, "ay": 0, "az": 30}, STILL, 100)
    assert detector.update(None, STILL, 500) is None
    assert detector.state == "monitoring"
    assert detector.update({"ax": float("nan"), "ay": 0, "az": 9.8}, STILL, 700) is None


def test_unusual_events_are_rate_limited():
    detector = MovementDetector(impact_threshold_g=5, movement_threshold_g=2)
    impact = {"ax": 0.0, "ay": 0.0, "az": 25.0}
    first = None
    for tick in range(5):
        first = detector.update(impact, STILL, tick * 40)
    assert first is not None
    repeated = None
    for tick in range(5, 10):
        repeated = detector.update(impact, STILL, tick * 40)
    assert repeated is None
