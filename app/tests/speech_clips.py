"""Shared helpers for speech tests: test clips with reference texts, text normalisation, WER, models folder."""
from __future__ import annotations

import json
import os
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import numpy as np

DATA_DIR = Path(__file__).resolve().parent / "data"
MAIN_MODEL_SUBDIR = "sherpa-onnx-nemo-transducer-punct-giga-am-v4-ru-en-2026-11-28"
JOIN_PAUSE_SECONDS = 1.0   # a sentence break: different speakers glued closer confuse any model


@dataclass
class Clip:
    name: str
    group: str            # ru | en | mixed
    text: str             # reference
    samples: np.ndarray   # float32 mono
    sample_rate: int

    @property
    def seconds(self) -> float:
        return len(self.samples) / self.sample_rate


def read_wav(path: Path) -> tuple[np.ndarray, int]:
    from diktovka.audio_capture import read_wav_mono
    return read_wav_mono(str(path))


def load_clips() -> dict[str, Clip]:
    manifest = json.loads((DATA_DIR / "clips.json").read_text(encoding="utf-8"))
    clips = {}
    for item in manifest["clips"]:
        samples, rate = read_wav(DATA_DIR / item["file"])
        name = item["file"].rsplit(".", 1)[0]
        clips[name] = Clip(name, item["group"], item["text"], samples, rate)
    return clips


def join_clips(first: Clip, second: Clip, pause: float = JOIN_PAUSE_SECONDS) -> Clip:
    """Two clips with a short pause -> one 'mixed' utterance (language changes mid-recording)."""
    assert first.sample_rate == second.sample_rate
    gap = np.zeros(int(first.sample_rate * pause), np.float32)
    return Clip(f"{first.name}+{second.name}", "mixed", f"{first.text} {second.text}",
                np.concatenate([first.samples, gap, second.samples]), first.sample_rate)


def normalize(text: str) -> list[str]:
    """Lower case, ё -> е, hyphens and punctuation dropped: 'Wi-Fi,' == 'wifi'."""
    text = unicodedata.normalize("NFC", text).lower().replace("ё", "е")
    text = re.sub(r"(?<=\w)[-‐‑’'](?=\w)", "", text)
    text = re.sub(r"[^\w\s]", " ", text)
    return text.split()


def edit_distance(ref: list[str], hyp: list[str]) -> int:
    row = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        prev, row[0] = row[0], i
        for j, h in enumerate(hyp, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (r != h))
    return row[-1]


def word_errors(reference: str, hypothesis: str) -> tuple[int, int]:
    """(errors, reference words)."""
    ref, hyp = normalize(reference), normalize(hypothesis)
    return edit_distance(ref, hyp), len(ref)


def wer(reference: str, hypothesis: str) -> float:
    errors, words = word_errors(reference, hypothesis)
    return errors / max(1, words)


def models_dir() -> Optional[str]:
    """SKAZAL_MODELS_DIR (tests, CI) or DIKTOVKA_MODELS_DIR (the app's own override) with the main model inside."""
    for key in ("SKAZAL_MODELS_DIR", "DIKTOVKA_MODELS_DIR"):
        path = os.environ.get(key)
        if path and (Path(path) / MAIN_MODEL_SUBDIR / "tokens.txt").is_file():
            return path
    return None


def write_wav(path: Path, samples: np.ndarray, sample_rate: int) -> None:
    import wave
    pcm = (np.clip(samples, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(sample_rate)
        out.writeframes(pcm.tobytes())
