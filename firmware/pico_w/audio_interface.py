"""Explicit hardware boundary for later microphone/codec integration.

No capture/playback pins or codecs are selected until the actual audio modules
and interface are confirmed. The current laptop audio demo remains independent.
"""


class AudioInterface:
    def __init__(self, capture_callback=None, playback_callback=None):
        self.capture_callback = capture_callback
        self.playback_callback = playback_callback

    @property
    def configured(self):
        return self.capture_callback is not None and self.playback_callback is not None

    def capture(self, duration_ms):
        if not self.configured:
            raise RuntimeError("Audio hardware interface is not configured")
        return self.capture_callback(duration_ms)

    def playback(self, audio_bytes):
        if not self.configured:
            raise RuntimeError("Audio hardware interface is not configured")
        return self.playback_callback(audio_bytes)
