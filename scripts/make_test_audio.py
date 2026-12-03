"""Erzeugt Test-Audio für Smoke-Tests (Sinus, 16 kHz mono).

    python scripts/make_test_audio.py out.wav --seconds 14
    python scripts/make_test_audio.py chunk.raw --seconds 4 --raw
"""

from __future__ import annotations

import argparse
import wave
from pathlib import Path

import numpy as np


def main() -> int:
    parser = argparse.ArgumentParser(description="Smemo Test-Audio-Generator")
    parser.add_argument("path", help="Zieldatei (.wav oder .raw)")
    parser.add_argument("--seconds", type=float, default=14.0)
    parser.add_argument("--freq", type=float, default=220.0)
    parser.add_argument("--sample-rate", type=int, default=16_000)
    parser.add_argument("--raw", action="store_true", help="Rohes PCM (int16 LE) statt WAV")
    args = parser.parse_args()

    sample_rate = int(args.sample_rate)
    timeline = np.arange(int(args.seconds * sample_rate), dtype=np.float32) / sample_rate
    samples = (0.2 * np.sin(2 * np.pi * args.freq * timeline) * 32767).astype("<i2")
    target = Path(args.path)
    target.parent.mkdir(parents=True, exist_ok=True)

    if args.raw:
        target.write_bytes(samples.tobytes())
    else:
        with wave.open(str(target), "wb") as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(sample_rate)
            handle.writeframes(samples.tobytes())
    print(target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
