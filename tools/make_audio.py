"""Synthesise every FinFlow sound into one file. Run: python tools/make_audio.py

Each sound is built from noise and sine waves, so no recording is used. Needs NumPy and
ffmpeg. Writes web/harbor.mp3 and the start and length of each sound to web/sounds.json.
"""
import json
import subprocess
from pathlib import Path

import numpy as np

WEB = Path(__file__).parent.parent / "web"
RATE = 44100
GAP = 0.1  # Silence between sounds, so MP3 smearing cannot leak from one into the next.
rng = np.random.default_rng(42)


def clock(seconds):
    return np.arange(round(seconds * RATE)) / RATE


def noise(seconds, low, high):
    """Noise limited to a frequency band. It repeats without a seam, so it can loop."""
    n = round(seconds * RATE)
    spectrum = np.fft.rfft(rng.standard_normal(n))
    hz = np.fft.rfftfreq(n, 1 / RATE)
    spectrum *= np.exp(-(low / np.maximum(hz, 1)) ** 4) * np.exp(-(hz / high) ** 2)
    wave = np.fft.irfft(spectrum, n)
    return wave / np.abs(wave).max()


def tone(seconds, hz, decay):
    t = clock(seconds)
    return np.sin(2 * np.pi * hz * t) * np.exp(-t * decay)


def mix(seconds, *parts):
    """Add sounds at the given start times, keeping whatever fits."""
    out = np.zeros(round(seconds * RATE))
    for start, wave in parts:
        i = round(start * RATE)
        wave = wave[:len(out) - i]
        out[i:i + len(wave)] += wave
    return out


def knock(hz, seconds=0.2):
    return tone(seconds, hz, 38) + 0.5 * tone(seconds, hz * 2.7, 60) + 0.3 * noise(seconds, 300, 3000) * np.exp(
        -clock(seconds) * 90)


def swell(seconds, cycles, floor):
    """A loudness wave that ends where it began."""
    return floor + (1 - floor) * (0.5 - 0.5 * np.cos(2 * np.pi * cycles * clock(seconds) / seconds)) ** 2


def surf():
    return noise(12, 90, 900) * swell(12, 2, 0.3) + 0.25 * noise(12, 1500, 5000) * swell(12, 2, 0.05)


def wash():
    t = clock(2.5)
    return noise(2.5, 200, 2600) * np.sin(np.pi * t / 2.5) ** 2


def reel():
    clicks = [(0.05 * i, 0.7 * knock(1500 + 60 * (i % 3), 0.04)) for i in range(20)]
    return mix(1.1, *clicks)


def splash():
    t = clock(0.3)
    return noise(0.3, 400, 5000) * np.exp(-t * 16) + 0.4 * np.sin(2 * np.pi * (300 * t + 900 * t ** 2)) * np.exp(-t * 14)


def bell():
    return sum(tone(1.1, 660 * ratio, decay) / (i + 1)
               for i, (ratio, decay) in enumerate(((1, 3.5), (2.01, 5), (2.76, 7), (5.4, 11))))


def chime():
    return mix(1.1, *((0.09 * i, tone(0.9, hz, 5) + 0.3 * tone(0.9, 2 * hz, 9))
                      for i, hz in enumerate((784, 988, 1175, 1568))))


def catch():
    return mix(0.65, *((0.11 * i, knock(hz)) for i, hz in enumerate((210, 260, 180, 230))))


def steps():
    t = clock(0.12)
    return mix(1.6, *((0.27 * i + 0.02 * (i % 2), noise(0.12, 250, 1800) * np.exp(-t * 45)) for i in range(6)))


def coins():
    return mix(0.55, *((start, tone(0.35, hz, 16) + 0.6 * tone(0.35, hz * 1.51, 22))
                       for start, hz in ((0, 2300), (0.07, 2750), (0.13, 2100), (0.21, 3000))))


def meal():
    bowl = tone(0.5, 520, 14) + 0.5 * tone(0.5, 1370, 20)
    spoon = tone(0.3, 1900, 30) + 0.4 * tone(0.3, 3100, 40)
    return mix(1.3, (0, bowl), (0.45, 0.5 * spoon), (0.75, 0.6 * spoon), (0.78, 0.3 * bowl))


def fish():
    t = clock(0.09)
    return mix(0.5, *((start, noise(0.09, 150, 1600) * np.exp(-t * 50)) for start in (0, 0.1, 0.19, 0.31)))


def card():
    t = clock(0.35)
    return noise(0.35, 900, 7000) * np.exp(-((t - 0.06) / 0.035) ** 2)


def night():
    """Two crickets over a faint breeze. Chirps stay inside the loop."""
    chirp = clock(0.03)
    pulse = np.sin(np.pi * chirp / 0.03) ** 2
    parts = []
    for hz, period, offset, level in ((4300, 1.0, 0.1, 0.5), (3750, 1.5, 0.6, 0.35)):
        for start in np.arange(offset, 23.5, period):
            for i in range(4):
                parts.append((start + 0.045 * i, level * pulse * np.sin(2 * np.pi * hz * chirp)))
    return mix(24, *parts) + 0.12 * noise(24, 120, 700) * swell(24, 3, 0.4)


def market():
    """A murmuring crowd: many soft voices, each a short vowel-like burst."""
    seconds, parts = 24, []
    for _ in range(420):
        length = rng.uniform(0.12, 0.32)
        t = clock(length)
        pitch = rng.uniform(95, 230) * (1 + 0.08 * np.sin(2 * np.pi * rng.uniform(2, 5) * t))
        phase = 2 * np.pi * np.cumsum(pitch) / RATE
        formant = rng.uniform(400, 900)
        voice = sum(np.sin(k * phase) * np.exp(-((k * pitch - formant) / 350) ** 2) for k in range(1, 9))
        parts.append((rng.uniform(0, seconds - 0.4), rng.uniform(0.2, 0.7) * voice * np.sin(np.pi * t / length) ** 2))
    return mix(seconds, *parts) + 0.25 * noise(seconds, 150, 900)


SOUNDS = {
    "surf": surf, "wash": wash, "reel": reel, "splash": splash, "bell": bell, "chime": chime,
    "catch": catch, "tap": lambda: knock(190, 0.35), "steps": steps, "tick": lambda: knock(1100, 0.15),
    "coins": coins, "meal": meal, "fish": fish, "night": night, "market": market, "card": card,
}


def main():
    ranges, track, position = {}, [], GAP
    track.append(np.zeros(round(GAP * RATE)))
    for key, make in SOUNDS.items():
        wave = make()
        ranges[key] = [round(position, 5), round(len(wave) / RATE, 5)]
        track += [0.8 * wave / np.abs(wave).max(), np.zeros(round(GAP * RATE))]
        position += len(wave) / RATE + GAP
    samples = (np.concatenate(track) * 32767).astype("<i2").tobytes()
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "s16le", "-ar", str(RATE), "-ac", "1", "-i", "-",
                    "-b:a", "80k", str(WEB / "harbor.mp3")], input=samples, check=True)
    (WEB / "sounds.json").write_text(json.dumps(ranges, indent=2) + "\n")


if __name__ == "__main__":
    main()
