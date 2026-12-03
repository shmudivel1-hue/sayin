"""Speech model archives in the official sherpa-onnx releases: one table for tools/fetch_models.py and for the
app, which downloads the light model on demand on a slow PC. Standard library only."""
from __future__ import annotations

from dataclasses import dataclass

RELEASE = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/"


@dataclass(frozen=True)
class ModelAsset:
    key: str          # main | light | vad
    file: str         # asset name in the release
    sha256: str
    size: int
    folder: str = ""  # folder inside the archive (empty: a single file)


# Checksums: GitHub asset digest, checked against our own download (03.12.2026).
MODELS = (
    ModelAsset("main", "sherpa-onnx-nemo-transducer-punct-giga-am-v4-ru-en-2026-11-28.tar.bz2",
               "e4221f872c942dd8b552df3c855eb7a7a01ab11893a0aceae7578bef2b5b2b23", 166999918,
               "sherpa-onnx-nemo-transducer-punct-giga-am-v4-ru-en-2026-11-28"),
    ModelAsset("light", "sherpa-onnx-nemo-fast-conformer-transducer-be-de-en-es-fr-hr-it-pl-ru-uk-20k-int8.tar.bz2",
               "06072bad277f0f4c29cc866d7c62b0e47936da39afafeae453faa925025ccad6", 106546673,
               "sherpa-onnx-nemo-fast-conformer-transducer-be-de-en-es-fr-hr-it-pl-ru-uk-20k-int8"),
    ModelAsset("vad", "silero_vad.onnx",
               "9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6", 643854),
)
SKIP_IN_ARCHIVE = ("test_wavs",)   # sample audio is not needed by the app


def asset(key: str) -> ModelAsset:
    return next(a for a in MODELS if a.key == key)
