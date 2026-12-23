from memory import memory_manager as mm
from memory import people_manager as pm


def test_message_uses_only_verified_memories():
    pid = pm.add_person("Ahmed", "Son", "Ahmed is your oldest son.")
    mm.add_memory("Visits", "He visits every Friday.", pid, verified=True)
    mm.add_memory("Unchecked", "He lives in Paris.", pid, verified=False)
    msg = mm.build_person_message(pid, max_memories=5)
    assert "Ahmed" in msg and "Friday" in msg and "Paris" not in msg


def test_custom_announcement_wins():
    pid = pm.add_person("Mona", "Daughter", "", "Look, your daughter Mona is here!")
    assert mm.build_person_message(pid).startswith("Look, your daughter Mona")


def test_no_facts_invented_without_relationship():
    pid = pm.add_person("Sam")
    assert mm.build_person_message(pid) == "This is Sam."
