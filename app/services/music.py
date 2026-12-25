"""Arka plan müziği üretimi (tamamen yerel, telifsiz).

NumPy ile basit bir sentezleyici yazıldı: yumuşak akor pedi, bas ve
hafif arp katmanlarından oluşan döngüsel bir ambient parça üretilir.
Kullanıcı isterse kendi müzik dosyasını da yükleyebilir.
"""
from __future__ import annotations

import math
import wave
from pathlib import Path

import numpy as np

SR = 44100

# La minör dizisinde akorlar: Am - F - C - G (MIDI kök sesleri)
PROGRESSION = [
    (57, [0, 3, 7, 12]),   # Am
    (53, [0, 4, 7, 12]),   # F
    (48, [0, 4, 7, 12]),   # C
    (55, [0, 4, 7, 12]),   # G
]


def _freq(midi: float) -> float:
    return 440.0 * (2.0 ** ((midi - 69.0) / 12.0))


def _adsr(n: int, attack: float, release: float) -> np.ndarray:
    env = np.ones(n, dtype=np.float32)
    a = min(int(attack * SR), n // 2)
    r = min(int(release * SR), n // 2)
    if a > 0:
        env[:a] = np.linspace(0.0, 1.0, a, dtype=np.float32)
    if r > 0:
        env[-r:] = np.linspace(1.0, 0.0, r, dtype=np.float32)
    return env


def _sine(freq: float, n: int, detune: float = 0.0) -> np.ndarray:
    t = np.arange(n, dtype=np.float32) / SR
    return np.sin(2 * math.pi * (freq + detune) * t).astype(np.float32)


def generate_ambient(path: str | Path, seconds: int = 60, bpm: int = 70) -> Path:
    """Döngüsel ambient arka plan parçası üretir (WAV 44.1 kHz stereo)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    beat = 60.0 / bpm
    bar = beat * 4
    chord_dur = bar * 2                      # akor başına 2 ölçü
    cycle = chord_dur * len(PROGRESSION)     # tam döngü süresi
    cycles = max(1, math.ceil(seconds / cycle))
    total_n = int(cycles * cycle * SR)

    left = np.zeros(total_n, dtype=np.float32)
    right = np.zeros(total_n, dtype=np.float32)

    # --- Ped (akor) katmanı ---
    for ci, (root, intervals) in enumerate(PROGRESSION):
        for k in range(cycles):
            start = int((ci * chord_dur + k * cycle) * SR)
            n = int(chord_dur * SR)
            if start + n > total_n:
                n = total_n - start
                if n <= 0:
                    break
            env = _adsr(n, attack=1.4, release=1.6)
            for j, iv in enumerate(intervals):
                f = _freq(root + iv)
                tone = _sine(f, n, detune=1.5 if j % 2 else -1.5) * 0.22
                tone += _sine(f * 2, n) * 0.05
                pan = 0.5 + 0.28 * ((j % 3) - 1) / 1.0
                seg = tone * env
                left[start:start + n] += seg * (1.0 - pan)
                right[start:start + n] += seg * pan

    # --- Bas katmanı ---
    for ci, (root, _iv) in enumerate(PROGRESSION):
        for k in range(cycles):
            for b in range(2):  # ölçü başına iki bas vuruşu
                t0 = ci * chord_dur + k * cycle + b * bar
                start = int(t0 * SR)
                n = int((bar - 0.15) * SR)
                if start + n > total_n:
                    n = total_n - start
                    if n <= 0:
                        break
                env = _adsr(n, attack=0.04, release=0.4)
                bass = _sine(_freq(root - 12), n) * 0.30 + _sine(_freq(root - 24), n) * 0.10
                seg = bass * env
                left[start:start + n] += seg
                right[start:start + n] += seg

    # --- Arp (nazik pluck) katmanı ---
    eighth = beat / 2.0
    steps = int(round(cycle / eighth))
    for s in range(steps):
        ci = (s // int(round((bar * 2) / eighth))) % len(PROGRESSION)
        root, intervals = PROGRESSION[ci]
        note = root + 12 + intervals[s % len(intervals)]
        start = int(s * eighth * SR)
        n = int(min(0.9, eighth * 2.2) * SR)
        if start + n > total_n:
            break
        env = np.exp(-np.arange(n, dtype=np.float32) / (0.28 * SR)).astype(np.float32)
        pluck = _sine(_freq(note), n) * 0.13 + _sine(_freq(note) * 2, n) * 0.03
        seg = pluck * env
        if s % 2 == 0:
            left[start:start + n] += seg * 0.7
            right[start:start + n] += seg * 1.0
        else:
            left[start:start + n] += seg * 1.0
            right[start:start + n] += seg * 0.7

    # --- Sade reverb yankısı (gecikmeli karışım) ---
    delay = int(0.24 * SR)
    fb = 0.28
    for ch in (left, right):
        echo = ch.copy()
        echo[delay:] += ch[:-delay] * fb
        echo[delay * 2:] += ch[:-delay * 2] * fb * 0.5
        ch += echo * 0.35

    # --- Normalizasyon ve geçişler ---
    peak = max(float(np.max(np.abs(left))), float(np.max(np.abs(right))), 1e-6)
    gain = 0.55 / peak
    left *= gain
    right *= gain
    fade = int(1.5 * SR)
    ramp = np.linspace(0.0, 1.0, fade, dtype=np.float32)
    for ch in (left, right):
        ch[:fade] *= ramp
        ch[-fade:] *= ramp[::-1]

    stereo = np.empty(total_n * 2, dtype=np.int16)
    stereo[0::2] = np.clip(left * 32767, -32767, 32767).astype(np.int16)
    stereo[1::2] = np.clip(right * 32767, -32767, 32767).astype(np.int16)

    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(stereo.tobytes())
    return path
