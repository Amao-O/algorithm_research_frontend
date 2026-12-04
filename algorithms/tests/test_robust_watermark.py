from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np
from scipy.io import wavfile

from src.robust_watermark import DetectionError, embed_robust_wav, extract_robust_wav
from src.watermark import SAMPLE_RATE


class RobustWatermarkTests(unittest.TestCase):
    def test_payload_recovers_without_reference_after_shifts_and_gain(self):
        payload = b"A0\x005"
        samples = np.random.default_rng(8053).integers(-18000, 18000, 8 * SAMPLE_RATE, dtype=np.int16)
        with TemporaryDirectory() as directory:
            source = Path(directory) / "input.wav"
            output = Path(directory) / "marked.wav"
            wavfile.write(source, SAMPLE_RATE, samples)
            embed_robust_wav(source, output, payload)
            source.unlink()
            self.assertEqual(extract_robust_wav(output, len(payload))[:2], (payload, 0))

            _, marked = wavfile.read(output)
            scaled = np.rint(marked * 0.7).astype(np.int16)
            for lag in (-64, 5, 64):
                with self.subTest(lag=lag):
                    shifted = np.zeros_like(scaled)
                    if lag < 0:
                        shifted[:lag] = scaled[-lag:]
                    else:
                        shifted[lag:] = scaled[:-lag]
                    wavfile.write(output, SAMPLE_RATE, shifted)
                    self.assertEqual(extract_robust_wav(output, len(payload))[:2], (payload, lag))

    def test_extended_search_and_matched_step_decode_a_larger_shift(self):
        samples = np.random.default_rng(15).integers(-14000, 14000, 8 * SAMPLE_RATE, dtype=np.int16)
        with TemporaryDirectory() as directory:
            source = Path(directory) / "input.wav"
            output = Path(directory) / "marked.wav"
            wavfile.write(source, SAMPLE_RATE, samples)
            embed_robust_wav(source, output, b"A053", step_db=1.5)
            _, pcm = wavfile.read(output)
            shifted = np.pad(pcm[150:], (0, 150))
            wavfile.write(output, SAMPLE_RATE, shifted)
            with self.assertRaises(DetectionError):
                extract_robust_wav(output, 4, step_db=1.5)
            self.assertEqual(
                extract_robust_wav(output, 4, step_db=1.5, max_shift=256)[:2],
                (b"A053", -150),
            )

    def test_short_and_silent_audio_rejected_without_overwriting_source(self):
        with TemporaryDirectory() as directory:
            source = Path(directory) / "input.wav"
            output = Path(directory) / "marked.wav"
            wavfile.write(source, SAMPLE_RATE, np.zeros(SAMPLE_RATE, dtype=np.int16))
            with self.assertRaisesRegex(ValueError, "paths must differ"):
                embed_robust_wav(source, source, b"A053")
            with self.assertRaisesRegex(ValueError, "at least"):
                embed_robust_wav(source, output, b"A053")
            wavfile.write(source, SAMPLE_RATE, np.zeros(8 * SAMPLE_RATE, dtype=np.int16))
            with self.assertRaisesRegex(ValueError, "energy"):
                embed_robust_wav(source, output, b"A053")
            with self.assertRaisesRegex(DetectionError, "sync score"):
                extract_robust_wav(source, 4)
            self.assertFalse(output.exists())
