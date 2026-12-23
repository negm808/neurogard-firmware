import numpy as np
import pytest

from memory import embeddings_manager as em
from memory import people_manager as pm
from memory import memory_manager as mm


def test_people_crud_and_cascade():
    pid = pm.add_person("Ahmed", "Son", "Oldest son", "")
    assert pm.get_person(pid).name == "Ahmed"
    pm.update_person(pid, description="Your eldest son")
    assert pm.get_person(pid).description == "Your eldest son"
    em.add_embedding(pid, np.ones(512) / np.sqrt(512))
    mm.add_memory("Visits", "Ahmed visits every Friday.", pid, verified=True)
    assert em.count_for_person(pid) == 1
    assert pm.delete_person(pid)
    assert pm.get_person(pid) is None
    assert em.count_for_person(pid) == 0 and mm.list_memories() == []   # cascade


def test_name_required():
    with pytest.raises(ValueError):
        pm.add_person("  ")


def test_embedding_roundtrip_and_dim_check():
    v = np.random.default_rng(0).normal(size=512).astype(np.float32)
    assert np.allclose(em.from_blob(em.to_blob(v)), v)
    with pytest.raises(ValueError):
        em.to_blob(np.ones(10))


def test_gallery_groups_multiple_embeddings():
    a, b = pm.add_person("A"), pm.add_person("B")
    for _ in range(2):
        em.add_embedding(a, np.random.default_rng().normal(size=512))
    em.add_embedding(b, np.random.default_rng().normal(size=512))
    g = em.load_gallery()
    assert g[a].shape == (2, 512) and g[b].shape == (1, 512)
