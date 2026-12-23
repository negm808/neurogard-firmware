"""Regression test for the silent KemeTone weight-loading bug (no model download needed).

kokoro 0.9.4 builds legacy weight_norm layers (weight_g/weight_v) but the KemeTone
checkpoint uses torch parametrizations (original0/original1). Without remapping, kokoro's
strict=False fallback leaves those layers random and the voice becomes noise."""
import torch
from torch import nn

from audio.kemetone_tts import _remap_weight_norm


def test_remap_parametrized_checkpoint_into_legacy_module():
    legacy = nn.utils.weight_norm(nn.Conv1d(2, 3, 1))                       # weight_g / weight_v
    new = nn.utils.parametrizations.weight_norm(nn.Conv1d(2, 3, 1))         # original0 / original1
    sd = {"module." + k: v for k, v in new.state_dict().items()}
    remapped = _remap_weight_norm(sd, set(legacy.state_dict()))
    res = legacy.load_state_dict(remapped, strict=True)
    assert not res.missing_keys and not res.unexpected_keys
    x = torch.randn(1, 2, 5)
    assert torch.allclose(legacy(x), new(x), atol=1e-6)


def test_remap_legacy_checkpoint_into_parametrized_module():
    legacy = nn.utils.weight_norm(nn.Conv1d(2, 3, 1))
    new = nn.utils.parametrizations.weight_norm(nn.Conv1d(2, 3, 1))
    new.load_state_dict(_remap_weight_norm(legacy.state_dict(), set(new.state_dict())), strict=True)
    x = torch.randn(1, 2, 5)
    assert torch.allclose(legacy(x), new(x), atol=1e-6)
