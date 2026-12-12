"""CYRUS's voice: Kokoro, tuned to be calm and dry, a little like TARS."""
import re

import numpy as np
from kokoro_onnx import Kokoro

from . import config


class Voice:
    def __init__(self, blend=None, speed=None, polish=None):
        folder = config.ROOT / "models" / "kokoro"
        self.model = Kokoro(str(folder / "kokoro-v1.0.onnx"), str(folder / "voices-v1.0.bin"))
        blend = blend or config.VOICE_BLEND
        self.style = sum(share * self.model.get_voice_style(name) for name, share in blend.items())
        self.speed = speed or config.VOICE_SPEED
        self.polish = config.VOICE_POLISH if polish is None else polish

    def render(self, text):
        """(float audio, sample rate) for one piece of text."""
        audio, rate = self.model.create(text, voice=self.style, speed=self.speed, lang="en-us")
        return (soften(audio, rate, self.polish) if self.polish else audio), rate


def sentences(text):
    return [s for s in re.split(r"(?<=[.!?:])\s+", text.strip()) if s]


def soften(audio, rate, amount):
    """A touch warmer and slightly 'through a speaker'. amount: 0 (off) to 1."""
    if len(audio) == 0:
        return audio
    spectrum = np.fft.rfft(audio)
    freqs = np.fft.rfftfreq(len(audio), 1 / rate)
    gain = 1 + 0.35 * amount * np.exp(-(((freqs - 140) / 90) ** 2))  # chest warmth
    gain *= 1 - 0.6 * amount * np.clip((freqs - 7000) / 3000, 0, 1)  # less air
    out = np.fft.irfft(spectrum * gain, len(audio))
    delay = int(rate * 0.009)  # one faint, very short reflection
    if delay < len(out):
        out[delay:] += 0.12 * amount * out[:-delay].copy()
    peak = np.max(np.abs(out))
    if peak > 0.97:
        out *= 0.97 / peak
    return out.astype("float32")
