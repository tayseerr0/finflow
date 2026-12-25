"""Compose and synthesise the FinFlow music. Run: python tools/make_music.py

One 16-bar tune in G major, the key of the winner's chime, split into four parts. The parts
share a tempo and harmony, so the game can fade any of them in or out while they all loop
together. Every note is synthesised, so no recording is used. Needs NumPy and ffmpeg. Writes
web/music.mp3 and the start and length of each part to web/music.json.
"""
import json
import subprocess

import numpy as np

from make_audio import RATE, WEB, clock, noise

BEAT = 60 / 88
BARS = 16
LENGTH = round(BARS * 4 * BEAT * RATE)
EDGE = round(0.1 * RATE)  # Each part is padded with its own loop, so MP3 smearing leaves no seam.
rng = np.random.default_rng(7)

CHORDS = {  # Low to high, as a guitar would play them.
    "G": "G2 D3 B3 D4 G4", "Em": "E3 B3 D4 G4 B4", "C": "C3 G3 C4 E4 G4",
    "D": "D3 A3 D4 F#4 A4", "Bm": "B2 F#3 A3 D4 F#4", "Am": "A2 E3 G3 C4 E4",
}
SONG = "G Em C D  G Bm Am D  C D Bm Em  Am D G G".split()
TUNE = """
D5 1 G5 1 B5 1.5 A5 .5 | G5 2 E5 1 - 1 | E5 1 G5 1 A5 1.5 G5 .5 | A5 2 D5 1 - 1
D5 1 G5 1 B5 1 D6 1 | D6 1.5 B5 .5 A5 1 F#5 1 | A5 1 G5 .5 E5 .5 G5 1 A5 1 | A5 3 - 1
E6 1.5 D6 .5 C6 1 G5 1 | A5 1.5 B5 .5 A5 1 F#5 1 | D6 1.5 B5 .5 F#5 1 A5 1 | B5 2 G5 1 - 1
C6 1 B5 .5 A5 .5 E5 1 G5 1 | F#5 1 A5 1 D5 1 F#5 1 | G5 3 - 1 | - 4
"""
LULLABY = """
B5 2 D5 1 G5 1 | B5 3 G5 1 | G5 2 E5 1 G5 1 | F#5 3 - 1
G5 2 B5 1 D6 1 | D6 2 A5 2 | G5 2 E5 1 C5 1 | D5 3 - 1
E5 2 G5 1 C6 1 | A5 2 F#5 2 | F#5 2 D5 1 F#5 1 | G5 3 - 1
E5 2 G5 1 A5 1 | F#5 2 D5 2 | G5 3 D5 1 | B4 3 - 1
"""


def pitch(name):
    semitone = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}[name[0]] + name.count("#")
    return 440 * 2 ** ((semitone - 9) / 12 + int(name[-1]) - 4)


def melody(text):
    """Yield the start beat, length in beats and pitch of each note."""
    beat, tokens = 0, text.replace("|", " ").split()
    for name, length in zip(tokens[::2], map(float, tokens[1::2]), strict=True):
        if name != "-":
            yield beat, length, pitch(name)
        beat += length
    assert beat == BARS * 4, f"The melody lasts {beat} beats"


def attack(wave, seconds):
    n = round(seconds * RATE)
    wave[:n] *= np.linspace(0, 1, n)
    return wave


def release(wave, seconds):
    n = round(seconds * RATE)
    wave[-n:] *= np.linspace(1, 0, n)
    return wave


def partials(seconds, hz, parts):
    """Ringing partials, each given as a frequency ratio, level and decay rate."""
    t = clock(seconds)
    wave = sum(level * np.sin(2 * np.pi * hz * ratio * t) * np.exp(-t * decay)
               for ratio, level, decay in parts if hz * ratio < 9000)
    return release(attack(wave, 0.003), 0.05)


def guitar(hz):
    """A nylon string plucked a fifth of the way along."""
    return partials(2.6, hz, [(k, np.sin(np.pi * k * 0.2) / k ** 1.4, 1.1 + 0.55 * k + hz / 400)
                              for k in range(1, 14)])


def marimba(hz):
    return partials(1.0, hz, ((1, 1, 6), (3.98, 0.22, 16), (9.2, 0.05, 40)))


def kalimba(hz):
    return partials(2.8, hz, ((1, 1, 2.1), (2, 0.12, 4), (5.4, 0.1, 18)))


def bass(hz):
    return partials(0.9, hz, ((1, 1, 2.6), (2, 0.45, 4), (3, 0.16, 7)))


def flute(hz, seconds):
    t = clock(seconds)
    vibrato = 0.004 * np.clip((t - 0.25) / 0.4, 0, 1) * np.sin(2 * np.pi * 4.8 * t)
    phase = 2 * np.pi * hz * np.cumsum(1 + vibrato) / RATE
    wave = np.sin(phase) + 0.22 * np.sin(2 * phase) + 0.07 * np.sin(3 * phase)
    breath = noise(seconds, hz * 0.8, hz * 2.5) * (0.03 + 0.12 * np.exp(-t * 18))
    return release(attack(wave + breath, 0.06), 0.12)


def pad(hz, seconds):
    t = clock(seconds)
    wave = sum(np.sin(2 * np.pi * hz * detune * t + phase) + 0.25 * np.sin(4 * np.pi * hz * detune * t)
               for detune, phase in ((0.997, 0), (1, 2), (1.003, 4)))
    return release(attack(wave, 0.8), 0.9)


def shaker(level):
    return level * noise(0.09, 3500, 9000) * np.exp(-clock(0.09) * 45)


class Part:
    """One loop. Notes that ring past its end carry on at its start."""

    def __init__(self):
        self.wave = np.zeros(LENGTH)

    def add(self, beat, level, wave, loose=0.006):
        start = round(beat * BEAT * RATE + rng.normal(0, loose) * RATE)
        where = (start + np.arange(len(wave))) % LENGTH
        np.add.at(self.wave, where, level * rng.uniform(0.9, 1.1) * wave)

    def room(self, amount, seconds=1.6):
        """Blend in a small room's echo, also carried round the loop."""
        t = clock(seconds)
        echo = np.zeros(LENGTH)
        echo[:len(t)] = noise(seconds, 200, 3500) * np.exp(-t * 4.2 / seconds)
        echo /= np.sqrt((echo ** 2).sum())
        wet = np.fft.irfft(np.fft.rfft(self.wave) * np.fft.rfft(echo), LENGTH)
        self.wave += amount * wet
        return self.wave


def chords():
    for bar, name in enumerate(SONG):
        yield bar * 4, [pitch(note) for note in CHORDS[name].split()]


def base():
    """Picked guitar over a soft pad: the island itself."""
    part = Part()
    for beat, notes in chords():
        for i, (string, level) in enumerate(zip((0, 2, 3, 1, 4, 3, 2, 3), (1, .5, .6, .8, .75, .5, .65, .4))):
            swing = 0.06 * (i % 2)
            part.add(beat + i / 2 + swing, level, guitar(notes[string]))
        for hz in notes[1:4]:
            part.add(beat, 0.045, pad(hz, 4.6 * BEAT), 0)
    return part.room(0.3)


def tune():
    """A flute melody for mornings and some of the sales."""
    part = Part()
    for beat, length, hz in melody(TUNE):
        part.add(beat, 0.5, flute(hz, length * BEAT + 0.06), 0.01)
    return part.room(0.4)


def groove():
    """Marimba, bass and shaker for the busy market."""
    part = Part()
    for bar, (beat, notes) in enumerate(chords()):
        for when, (low, high) in zip(((0, 1.5, 2.5, 3), (0.5, 1.5, 2, 3.5))[bar % 2], ((2, 4), (3, 4), (2, 3), (3, 4))):
            part.add(beat + when, 0.42, marimba(notes[low]))
            part.add(beat + when, 0.5, marimba(notes[high]))
        root = notes[0] if notes[0] < 125 else notes[0] / 2
        for when, hz, level in ((0, root, 1), (1.5, root * 1.5, 0.7), (3, root, 0.8)):
            part.add(beat + when, 0.6 * level, bass(hz))
        for i in range(8):
            part.add(beat + i / 2, 1, shaker(0.17 if i % 2 else 0.08), 0.004)
    return part.room(0.2)


def lullaby():
    """A kalimba over a low pad for dinner and the night."""
    part = Part()
    for beat, _, hz in melody(LULLABY):
        part.add(beat, 0.5, kalimba(hz), 0.012)
    for beat, notes in chords():
        for hz in notes[:4]:
            part.add(beat, 0.06, pad(hz, 4.8 * BEAT), 0)
    return part.room(0.5, 2.2)


# Loudness of each part next to the others. The guitar carries on under most of the day.
PARTS = {"base": (base, 0.085), "tune": (tune, 0.06), "groove": (groove, 0.075), "lullaby": (lullaby, 0.08)}


def main():
    ranges, track, position = {}, [], 0
    for key, (make, loudness) in PARTS.items():
        wave = make()
        wave *= loudness / np.sqrt((wave ** 2).mean())
        ranges[key] = [round((position + EDGE) / RATE, 5), round(LENGTH / RATE, 5)]
        track += [wave[-EDGE:], wave, wave[:EDGE]]
        position += LENGTH + 2 * EDGE
    track = np.concatenate(track)
    assert np.abs(track).max() < 1, "The music clips"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "s16le", "-ar", str(RATE), "-ac", "1", "-i", "-",
                    "-b:a", "72k", str(WEB / "music.mp3")], input=(track * 32767).astype("<i2").tobytes(), check=True)
    (WEB / "music.json").write_text(json.dumps(ranges, indent=2) + "\n")


if __name__ == "__main__":
    main()
