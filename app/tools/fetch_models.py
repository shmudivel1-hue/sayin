"""Download the speech models from the official sherpa-onnx releases and check their SHA256.

    python tools/fetch_models.py [--dest models] [--only main,light,vad]
    python tools/fetch_models.py --cache-key      # CACHE_KEY=models-<hash of names and checksums> (for CI caches)

Prints KEY=value lines: MODELS_DIR=<folder>, then MODEL_<NAME>=downloaded|cached per model, RESULT=ok.
Already fetched models (marker file with the checksum) are not downloaded again, so CI can cache the folder.
Standard library only: runs before ``pip install``.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import sys
import tarfile
import time
import urllib.request
from pathlib import Path

import _bootstrap  # noqa: F401  (import diktovka from the repo)
from diktovka.model_assets import MODELS, RELEASE, SKIP_IN_ARCHIVE, ModelAsset  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def download(url: str, target: Path, attempts: int = 3) -> None:
    for attempt in range(1, attempts + 1):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "skazal-fetch-models"})
            with urllib.request.urlopen(request, timeout=60) as response, open(target, "wb") as out:
                shutil.copyfileobj(response, out, 1 << 20)
            return
        except OSError as error:
            print(f"DOWNLOAD_RETRY={attempt} URL={url} ERROR={error}", file=sys.stderr)
            if attempt == attempts:
                raise
            time.sleep(5 * attempt)


def marker(dest: Path, asset: ModelAsset) -> Path:
    return dest / f".{asset.key}.sha256"


def is_fetched(dest: Path, asset: ModelAsset) -> bool:
    target = dest / (asset.folder or asset.file)
    m = marker(dest, asset)
    return target.exists() and m.is_file() and m.read_text().strip() == asset.sha256


def extract(archive: Path, dest: Path, asset: ModelAsset) -> None:
    shutil.rmtree(dest / asset.folder, ignore_errors=True)
    with tarfile.open(archive, "r:bz2") as tar:
        members = [m for m in tar.getmembers()
                   if m.name.lstrip("./").startswith(asset.folder + "/")
                   and not set(Path(m.name).parts) & set(SKIP_IN_ARCHIVE)]
        tar.extractall(dest, members=members, filter="data")


def fetch(asset: ModelAsset, dest: Path) -> str:
    if is_fetched(dest, asset):
        return "cached"
    staging = dest / ".download"
    staging.mkdir(parents=True, exist_ok=True)
    part = staging / asset.file
    download(RELEASE + asset.file, part)
    size, digest = part.stat().st_size, sha256_of(part)
    if size != asset.size or digest != asset.sha256:
        part.unlink()
        raise RuntimeError(f"checksum mismatch for {asset.file}: size {size}/{asset.size} sha256 {digest}")
    if asset.folder:
        extract(part, dest, asset)
        part.unlink()
    else:
        os.replace(part, dest / asset.file)
    marker(dest, asset).write_text(asset.sha256)
    shutil.rmtree(staging, ignore_errors=True)
    return "downloaded"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dest", default=os.environ.get("SKAZAL_MODELS_DIR") or str(ROOT / "models"))
    parser.add_argument("--only", default="main,vad", help="comma list of: main, light, vad (light is not shipped)")
    parser.add_argument("--cache-key", action="store_true", help="print the cache key of the model set and exit")
    args = parser.parse_args(argv)
    if args.cache_key:
        listing = "\n".join(f"{m.key} {m.file} {m.sha256}" for m in MODELS)
        print(f"CACHE_KEY=models-{hashlib.sha256(listing.encode()).hexdigest()[:16]}")
        return 0
    wanted = {k.strip() for k in args.only.split(",") if k.strip()}
    unknown = wanted - {m.key for m in MODELS}
    if unknown:
        print(f"ERROR=unknown_model NAMES={','.join(sorted(unknown))}", file=sys.stderr)
        return 2
    dest = Path(args.dest).resolve()
    dest.mkdir(parents=True, exist_ok=True)
    print(f"MODELS_DIR={dest}")
    for asset in MODELS:
        if asset.key in wanted:
            print(f"MODEL_{asset.key.upper()}={fetch(asset, dest)} FILE={asset.file}", flush=True)
    print("RESULT=ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
