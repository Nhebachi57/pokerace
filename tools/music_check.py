#!/usr/bin/env python3
"""The music copied at normal speed (FAST FORWARD MUSIC) against the game's own music at 1x.

Two headless runs from the same snapshot, both with --relative and SSR_AUDIO_RAW=FILE (48 kHz,
16-bit stereo): one whose input script holds pad:rt (fast forward: the copy plays), one without.
For each 2-second window, the lag where the two sounds line up best and how alike they are there.
A constant lag (no drift: the tempo is right) and correlations around 0.9 mean the copy plays
what the game plays; sound effects in either run lower it for their window.

    python3 tools/music_check.py FAST.raw ONEX.raw
"""
import sys

import numpy as np

RATE = 48000
WINDOW = 2 * RATE
MAX_LAG = RATE // 10


def mono(path):
    return np.fromfile(path, dtype=np.int16).reshape(-1, 2).astype(np.float64).mean(axis=1)


def alike(x, y):
    return float(np.dot(x, y) / (np.linalg.norm(x) * np.linalg.norm(y) + 1e-9))


def best_lag(x, ref, start):
    # Coarse, then to the sample.
    best = max((alike(x, ref[start + lag:start + lag + len(x)]), lag) for lag in range(-MAX_LAG, MAX_LAG + 1, 24))
    return max((alike(x, ref[start + lag:start + lag + len(x)]), lag) for lag in range(best[1] - 24, best[1] + 25))


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    fast, ref = mono(sys.argv[1]), mono(sys.argv[2])
    n = min(len(fast), len(ref))
    if n < WINDOW + 2 * MAX_LAG:
        sys.exit("too short: at least %.1f s of sound in each" % ((WINDOW + 2 * MAX_LAG) / RATE))
    rms = lambda a: np.sqrt(np.mean(a[:n] ** 2))
    print("loudness: copy %.0f, game %.0f" % (rms(fast), rms(ref)))
    for start in range(MAX_LAG, n - WINDOW - MAX_LAG, WINDOW):
        corr, lag = best_lag(fast[start:start + WINDOW], ref, start)
        print("  %5.1f s  lag %+7.2f ms  correlation %.3f" % (start / RATE, lag * 1000 / RATE, corr))


if __name__ == "__main__":
    main()
