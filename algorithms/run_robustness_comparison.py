"""Compare equal 32-bit payloads under the A053 and experimental watermark profiles."""

import argparse
from hashlib import file_digest
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
from scipy.io import wavfile

from run_experiments import _KEY, _simulate_attack, mp3_roundtrip
from src.robust_watermark import DetectionError, STEP_DB_CHOICES, embed_robust_wav, extract_robust_wav
from src.watermark import SAMPLE_RATE, embed_wav, extract_wav


_CLIP_SECONDS = 8
_STARTS = (10, 20, 30, 40)
_PAYLOAD_BYTES = 4
_SEED = 8053


def _shift(samples, lag):
    result = np.zeros_like(samples)
    if lag > 0:
        result[lag:] = samples[:-lag]
    else:
        result[:lag] = samples[-lag:]
    return result


def _attacks(directory, source, pcm):
    yield "clean", source
    for rate in (128, 64, 32):
        path = directory / f"mp3-{rate}.wav"
        mp3_roundtrip(source, path, rate)
        yield f"mp3_{rate}_kbps", path
        if rate == 64:
            audio_rate, decoded = wavfile.read(path)
            combined = directory / "mp3-64-shift-50.wav"
            wavfile.write(combined, audio_rate, _shift(decoded, 50))
            yield "mp3_64_kbps_shift_+50", combined
    for lag in (5, -5, 50, -50, 150):
        path = directory / f"shift-{lag}.wav"
        wavfile.write(path, SAMPLE_RATE, _shift(pcm, lag))
        yield f"shift_{lag:+d}", path
    path = directory / "awgn.wav"
    _simulate_attack(source, path, "awgn_30_db", SAMPLE_RATE, pcm)
    yield "awgn_30_db", path


def _evaluate(path, profile, payload, bits, step_db, max_shift):
    if profile == "a053":
        restored = extract_wav(path, bits.size, _KEY)
        return {"wrong_bits": int(np.count_nonzero(bits != restored))}
    try:
        restored, lag, score = extract_robust_wav(path, len(payload), step_db=step_db, max_shift=max_shift)
    except DetectionError as exc:
        return {"rejected": str(exc)}
    return {
        "wrong_bits": sum((a ^ b).bit_count() for a, b in zip(restored, payload, strict=True)),
        "lag_samples": lag,
        "sync_score": score,
    }


def _compare(path, starts, rng, step_db, max_shift):
    rate, pcm = wavfile.read(path)
    if rate != SAMPLE_RATE or pcm.ndim != 1 or pcm.dtype != np.int16:
        raise ValueError(f"{path}: expected 44.1 kHz mono PCM16")
    for start in starts:
        clip = pcm[start * rate : (start + _CLIP_SECONDS) * rate]
        if clip.size != _CLIP_SECONDS * rate:
            raise ValueError(f"{path}: need {_CLIP_SECONDS} seconds of audio at offset {start}")
        payload = rng.bytes(_PAYLOAD_BYTES)
        bits = np.unpackbits(np.frombuffer(payload, dtype=np.uint8))
        original = clip.astype(float)
        with TemporaryDirectory() as scratch:
            directory = Path(scratch)
            source = directory / "input.wav"
            wavfile.write(source, rate, clip)
            try:
                extract_robust_wav(source, len(payload), step_db=step_db, max_shift=max_shift)
                false_accept = True
            except DetectionError:
                false_accept = False
            cases = {}
            for profile in ("a053", "dct_ratio"):
                case_directory = directory / profile
                case_directory.mkdir()
                marked = case_directory / "marked.wav"
                if profile == "a053":
                    embed_wav(source, marked, bits, _KEY, calibrate=True, calibration_margin=0.20)
                else:
                    embed_robust_wav(source, marked, payload, step_db=step_db)
                _, marked_pcm = wavfile.read(marked)
                noise = original - marked_pcm
                distortion_energy = np.dot(noise, noise)
                snr = float(10 * np.log10(np.dot(original, original) / distortion_energy)) if distortion_energy else None
                cases[profile] = {
                    "snr_db": snr,
                    "attacks": {
                        name: _evaluate(attacked, profile, payload, bits, step_db, max_shift)
                        for name, attacked in _attacks(case_directory, marked, marked_pcm)
                    },
                }
            yield {
                "clip_start_seconds": start,
                "payload_hex": payload.hex(),
                "unmarked_false_accept": false_accept,
                "profiles": cases,
            }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wav", nargs="+", type=Path)
    parser.add_argument("--start", type=int, action="append", help="clip start in seconds; repeatable")
    parser.add_argument("--output", type=Path, required=True, help="new result JSON file")
    parser.add_argument("--step-db", type=float, choices=STEP_DB_CHOICES, default=1.0)
    parser.add_argument("--max-shift", type=int, default=64)
    args = parser.parse_args()
    if not 0 <= args.max_shift <= 512:
        parser.error("--max-shift must be between 0 and 512 samples")
    if args.start and min(args.start) < 0:
        parser.error("--start must be nonnegative")
    if args.output.exists():
        parser.error("--output must be a new file")
    rng = np.random.default_rng(_SEED)
    ffmpeg = subprocess.check_output(["ffmpeg", "-version"], text=True).splitlines()[0]
    tracks = []
    for path in args.wav:
        with path.open("rb") as stream:
            fingerprint = file_digest(stream, "sha256").hexdigest()
        cases = list(_compare(path, args.start or _STARTS, rng, args.step_db, args.max_shift))
        tracks.append({"file": path.name, "sha256": fingerprint, "cases": cases})
        print(f"Evaluated {path.name}: {len(cases)} clips", flush=True)
    report = {"ffmpeg": ffmpeg, "payload_seed": _SEED, "clip_seconds": _CLIP_SECONDS,
              "payload_bytes": _PAYLOAD_BYTES, "step_db": args.step_db, "max_shift": args.max_shift, "tracks": tracks}
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    main()
