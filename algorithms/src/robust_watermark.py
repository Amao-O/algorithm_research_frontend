"""Experimental blind watermark with DCT band-energy ratios and a sync word."""

import argparse
import json
from operator import index
from pathlib import Path
from zlib import crc32

import numpy as np
from scipy.fft import dct, idct

from .watermark import _read_wav, _write_wav


_FRAME = 2048
_GUARD = _FRAME
_MAX_LAG = 64
_MIN_SYNC_SCORE = 0.55
STEP_DB_CHOICES = (1.0, 1.5, 2.0)
_REPEATS = 3
_SYNC = np.random.default_rng(62053).integers(0, 2, size=47)
# Interleaved DCT-II bins in approximately 260–1,590 Hz at 44.1 kHz.
_BAND_A = slice(24, 148, 2)
_BAND_B = slice(25, 148, 2)
_MIN_BAND_ENERGY = 1e-10


class DetectionError(ValueError):
    """The input did not yield a packet with valid sync and checksum."""


def _checksum(payload):
    return (crc32(payload) & 0xFF).to_bytes(1, "big")


def _measure(frames):
    spectrum = dct(frames, norm="ortho", axis=-1)
    a = np.sum(spectrum[..., _BAND_A] ** 2, axis=-1)
    b = np.sum(spectrum[..., _BAND_B] ** 2, axis=-1)
    return spectrum, a, b


def _ratio(a, b):
    return 10 * np.log10(np.maximum(a, _MIN_BAND_ENERGY) / np.maximum(b, _MIN_BAND_ENERGY))


def _soft_bits(frames, step_db):
    _, a, b = _measure(frames)
    scores = np.cos(np.pi * _ratio(a, b) / step_db)
    return np.where((a >= _MIN_BAND_ENERGY) & (b >= _MIN_BAND_ENERGY), scores, 0)


def _find_sync(samples, last_start, step_db, max_shift):
    starts = np.arange(_GUARD - max_shift, min(_GUARD + max_shift, last_start) + 1)
    if not starts.size:
        raise DetectionError("WAV is too short for this payload")
    frame_offsets = np.arange(_SYNC.size) * _FRAME
    windows = np.lib.stride_tricks.sliding_window_view(samples, _FRAME)
    polarity = 1 - 2 * _SYNC
    scores = np.empty(starts.size)
    for i in range(0, starts.size, 8):
        batch = starts[i : i + 8]
        frames = windows[batch[:, None] + frame_offsets]
        scores[i : i + batch.size] = _soft_bits(frames, step_db) @ polarity / _SYNC.size
    best = int(scores.argmax())
    if scores[best] < _MIN_SYNC_SCORE:
        raise DetectionError("sync score is below the detection threshold")
    return int(starts[best]), float(scores[best])


def embed_robust_wav(source, destination, payload: bytes, *, step_db=1.0) -> None:
    """Embed a byte payload using the experimental energy-ratio profile."""
    if step_db not in STEP_DB_CHOICES:
        raise ValueError("unsupported quantization step (dB)")
    if Path(source).resolve() == Path(destination).resolve():
        raise ValueError("input and output WAV paths must differ")
    if not isinstance(payload, bytes) or not payload:
        raise ValueError("payload must be nonempty bytes")
    packet = np.unpackbits(np.frombuffer(payload + _checksum(payload), dtype=np.uint8))
    bits = np.concatenate((_SYNC, np.tile(packet, _REPEATS)))
    samples = _read_wav(source)
    end = _GUARD + bits.size * _FRAME
    if end > samples.size:
        raise ValueError(f"WAV must have at least {end} samples for this payload")
    spectrum, a, b = _measure(samples[_GUARD:end].reshape(-1, _FRAME))
    if np.any((a < _MIN_BAND_ENERGY) | (b < _MIN_BAND_ENERGY)):
        raise ValueError("packet contains frames without enough energy in both DCT bands")

    ratios = _ratio(a, b) / step_db
    target_db = step_db * (2 * np.rint((ratios - bits) / 2) + bits)
    ratio = 10 ** (target_db / 10)
    new_b = (a + b) / (1 + ratio)
    new_a = ratio * new_b
    spectrum[:, _BAND_A] *= np.sqrt(new_a / a)[:, None]
    spectrum[:, _BAND_B] *= np.sqrt(new_b / b)[:, None]
    samples[_GUARD:end] = idct(spectrum, norm="ortho", axis=-1).ravel()
    # A uniform gain preserves energy ratios and prevents clipping near full scale.
    peak = np.max(np.abs(samples))
    if peak > 32767 / 32768:
        samples *= (32767 / 32768) / peak
    _write_wav(destination, samples)


def extract_robust_wav(
    source, payload_bytes: int, *, step_db=1.0, max_shift=_MAX_LAG,
) -> tuple[bytes, int, float]:
    """Blindly recover payload, estimated sample offset and sync score."""
    if step_db not in STEP_DB_CHOICES:
        raise ValueError("unsupported quantization step (dB)")
    max_shift = index(max_shift)
    if not 0 <= max_shift <= 512:
        raise ValueError("maximum shift must be between 0 and 512 samples")
    payload_bytes = index(payload_bytes)
    if payload_bytes < 1:
        raise ValueError("payload byte count must be positive")
    samples = _read_wav(source)
    packet_bits = (payload_bytes + 1) * 8
    payload_samples = packet_bits * _REPEATS * _FRAME
    last_start = samples.size - _SYNC.size * _FRAME - payload_samples
    start, score = _find_sync(samples, last_start, step_db, max_shift)
    first = start + _SYNC.size * _FRAME
    frames = samples[first : first + payload_samples].reshape(-1, _FRAME)
    votes = _soft_bits(frames, step_db).reshape(_REPEATS, packet_bits)
    packet = np.packbits(votes.sum(axis=0) < 0).tobytes()
    payload, checksum = packet[:-1], packet[-1:]
    if checksum != _checksum(payload):
        raise DetectionError("payload checksum failed")
    return payload, start - _GUARD, score


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    embed = commands.add_parser("embed")
    embed.add_argument("input")
    embed.add_argument("output")
    embed.add_argument("--text", required=True)
    extract = commands.add_parser("extract")
    extract.add_argument("input")
    extract.add_argument("--bytes", type=int, required=True, dest="payload_bytes")
    for command in (embed, extract):
        command.add_argument("--step-db", type=float, choices=STEP_DB_CHOICES, default=1.0)
    extract.add_argument("--max-shift", type=int, default=_MAX_LAG)
    args = parser.parse_args()
    try:
        if args.command == "embed":
            payload = args.text.encode("utf-8")
            embed_robust_wav(args.input, args.output, payload, step_db=args.step_db)
            print(json.dumps({"payload_bytes": len(payload), "output": args.output}))
        else:
            payload, lag, score = extract_robust_wav(
                args.input, args.payload_bytes, step_db=args.step_db, max_shift=args.max_shift,
            )
            print(json.dumps({"text": payload.decode("utf-8", errors="replace"),
                              "hex": payload.hex(), "lag_samples": lag, "sync_score": score},
                             ensure_ascii=False))
    except (ValueError, OSError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
