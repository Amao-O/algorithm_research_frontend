"""Experimental blind gain and frame-offset compensation for A053 watermarks."""

import argparse
from dataclasses import dataclass
import json
from operator import index

import numpy as np

from .dtcwt_transform import FRAME_SIZE, LOWPASS_SIZE, forward_frame_lowpasses
from .frct import frct_matrix
from .henon import HenonKey, mask_watermark
from .quantization import _step
from .watermark import _read_wav


_MIN_FIT_FRAMES = 16
_MAX_FIT_FRAMES = 256
_MIN_SCORE = 0.35
_GAINS = np.linspace(0.8, 1.2, 801)


@dataclass(frozen=True)
class CompensatedResult:
    bits: np.ndarray
    first_bit: int
    lag_samples: int
    gain: float
    score: float


def _energies(frames, matrix):
    values = np.empty(len(frames))
    for start in range(0, len(frames), 128):
        lowpass = forward_frame_lowpasses(frames[start : start + 128])
        transformed = lowpass @ matrix.T
        values[start : start + len(lowpass)] = np.sum(np.abs(transformed)**2, axis=1)
    return values


def _scores(energy, gains, delta):
    # Both quarter-bin centers give +1, regardless of the encoded bit.
    phase = (4 * np.pi / delta) * energy[..., None, :] / gains[:, None]**2
    return -np.mean(np.cos(phase), axis=-1)


def _fit(samples, bit_count, max_shift, matrix, delta):
    first = (max_shift + FRAME_SIZE - 1) // FRAME_SIZE
    end = min(bit_count, (samples.size - max_shift) // FRAME_SIZE)
    count = min(_MAX_FIT_FRAMES, end - first)
    if count < _MIN_FIT_FRAMES:
        raise ValueError("not enough complete frames for blind gain and shift estimation")

    starts = np.linspace(first, end - 1, count, dtype=int) * FRAME_SIZE
    windows = np.lib.stride_tricks.sliding_window_view(samples, FRAME_SIZE)
    lags = np.arange(-max_shift, max_shift + 1)
    scores = np.empty((lags.size, _GAINS.size))
    frame_energies = np.empty((lags.size, count))
    for row in range(0, lags.size, 8):
        batch = lags[row : row + 8]
        positions = (starts[None, :] + batch[:, None]).ravel()
        energy = _energies(windows[positions], matrix).reshape(batch.size, count)
        frame_energies[row : row + batch.size] = energy
        scores[row : row + batch.size] = _scores(energy, _GAINS, delta)

    row, column = np.unravel_index(scores.argmax(), scores.shape)
    lo = _GAINS[max(0, column - 1)]
    hi = _GAINS[min(_GAINS.size - 1, column + 1)]
    fine_gains = np.linspace(lo, hi, 21)
    fine_scores = _scores(frame_energies[row], fine_gains, delta)
    best = int(fine_scores.argmax())
    if fine_scores[best] < _MIN_SCORE:
        raise ValueError("watermark energy is too far from a quantization center for reliable compensation")
    return int(lags[row]), float(fine_gains[best]), float(fine_scores[best])


def extract_compensated_wav(
    source, bit_count: int, key: HenonKey, *, delta=0.2, alpha=0.2, a1=0.16, max_shift=12,
) -> CompensatedResult:
    """Extract intact bits and report their first original index (zero-based)."""
    bit_count = index(bit_count)
    max_shift = index(max_shift)
    if bit_count < _MIN_FIT_FRAMES:
        raise ValueError("at least 16 watermark bits are required")
    if not 0 <= max_shift <= 64:
        raise ValueError("maximum shift must be between 0 and 64 samples")
    delta = _step(delta)
    samples = _read_wav(source)
    # A fixed shift may cut a boundary frame. Avoid allocating a mask for
    # arbitrary declared payloads the WAV could never have held.
    if bit_count > (samples.size + max_shift) // FRAME_SIZE:
        raise ValueError("watermark length exceeds WAV frame capacity")
    matrix = frct_matrix(LOWPASS_SIZE, alpha, a1=a1)
    lag, gain, score = _fit(samples, bit_count, max_shift, matrix, delta)
    first = (max(0, -lag) + FRAME_SIZE - 1) // FRAME_SIZE
    end = min(bit_count, (samples.size - lag) // FRAME_SIZE)
    frames = samples[first * FRAME_SIZE + lag : end * FRAME_SIZE + lag].reshape(-1, FRAME_SIZE)
    energy = _energies(frames, matrix) / gain**2
    encoded = np.remainder(energy, delta) >= delta / 2
    mask = mask_watermark(np.zeros(bit_count, dtype=np.uint8), key)
    bits = encoded.astype(np.uint8) ^ mask[first:end]
    return CompensatedResult(bits, first, lag, gain, score)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wav")
    parser.add_argument("--bits", type=int, required=True)
    parser.add_argument("--delta", type=float, default=0.2)
    parser.add_argument("--max-shift", type=int, default=12)
    args = parser.parse_args()
    key = HenonKey(a=1.4, b=0.3, c=0.2, d=0.4, x0=0.3, y0=0.5)
    try:
        result = extract_compensated_wav(
            args.wav, args.bits, key, delta=args.delta, max_shift=args.max_shift,
        )
    except (ValueError, OSError) as exc:
        parser.exit(1, f"{exc}\n")
    print(json.dumps({
        "bits": result.bits.tolist(),
        "first_bit": result.first_bit,
        "lag_samples": result.lag_samples,
        "gain": result.gain,
        "score": result.score,
    }))


if __name__ == "__main__":
    main()
