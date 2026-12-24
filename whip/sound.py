"""Synthesized whip cracks, so there are no audio files to ship."""

import math
import random
import shutil
import struct
import subprocess
import sys
import wave

RATE = 44100
VARIANTS = 4


def synthesize(path, seed):
    rng = random.Random(seed)
    decay, echo_at = rng.uniform(45, 75), rng.uniform(0.04, 0.09)
    whoosh = 0.12
    frames = bytearray()
    low = 0.0
    for i in range(int(RATE * 0.45)):
        t = i / RATE
        noise = rng.uniform(-1, 1)
        low += 0.12 * (noise - low)
        level = low * 0.9 * (t / whoosh) ** 2 if t < whoosh else 0.0
        for start, gain, fall in ((whoosh, 1.0, decay), (whoosh + echo_at, 0.25, 30)):
            if t >= start:
                level += noise * gain * math.exp(-(t - start) * fall)
        frames += struct.pack("<h", int(max(-1.0, min(1.0, level)) * 26000))
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(RATE)
        out.writeframes(bytes(frames))


def load(folder):
    """Paths of the crack sounds, generated on first use."""
    paths = [folder / f"crack-{n}.wav" for n in range(1, VARIANTS + 1)]
    for seed, path in enumerate(paths):
        if not path.exists():
            synthesize(path, seed)
    return [str(path) for path in paths]


def play(path):
    if sys.platform == "win32":
        import winsound

        winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC)
        return
    for player in ("afplay", "pw-play", "paplay", "aplay"):
        if shutil.which(player):
            subprocess.Popen([player, path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
