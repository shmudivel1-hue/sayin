"""Download the light speech model on demand (slow PC): official sherpa-onnx release archive → size + SHA256
check → unpack into the user's models folder. A dropped or stalled connection is retried and continues where it
stopped (HTTP Range); the partial file is never unpacked or used. When all attempts fail, the partial files are
removed and FetchError is raised; the caller stays on the main model. http is allowed only for localhost (tests)."""
from __future__ import annotations

import hashlib
import logging
import shutil
import tarfile
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Callable, Optional

from . import VERSION
from .model_assets import RELEASE, SKIP_IN_ARCHIVE, ModelAsset, asset

log = logging.getLogger("diktovka.light_model_fetcher")

LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
MARKER_SUFFIX = ".sha256"
READ_TIMEOUT_SEC = 60          # one stalled read; the attempt is then retried from the bytes already on disk
RETRY_PAUSES_SEC = (2, 5, 10, 20, 30, 30)   # pauses between attempts (7 attempts in all)
CHUNK = 256 * 1024


class FetchError(Exception):
    pass


def marker_path(dest: Path, model: ModelAsset) -> Path:
    return Path(dest) / f".{model.key}{MARKER_SUFFIX}"


def is_fetched(dest: Path, model: ModelAsset) -> bool:
    marker = marker_path(dest, model)
    return (Path(dest) / model.folder).is_dir() and marker.is_file() and marker.read_text().strip() == model.sha256


def _open(url: str, timeout: float, start: int = 0):
    parts = urllib.parse.urlparse(url)
    if not (parts.scheme == "https" or (parts.scheme == "http" and parts.hostname in LOCAL_HOSTS)):
        raise FetchError(f"not https: {url}")
    headers = {"User-Agent": f"Skazal/{VERSION}"}
    if start:
        headers["Range"] = f"bytes={start}-"
    return urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout)


def _resumed_from(response, start: int) -> int:
    """Where the server's answer starts: start for 206 with a matching Content-Range, 0 for a full 200 answer."""
    if not start or getattr(response, "status", 200) != 206:
        return 0
    content_range = (response.headers.get("Content-Range") or "") if hasattr(response, "headers") else ""
    if not content_range.startswith(f"bytes {start}-"):
        raise FetchError(f"unexpected Content-Range {content_range!r} for start {start}")
    return start


def _download_once(url: str, part: Path, size: int, timeout: float,
                   on_progress: Optional[Callable[[int, int], None]]) -> int:
    """One attempt: continue part from its current length. Returns the length on disk afterwards."""
    start = part.stat().st_size if part.exists() else 0
    if start >= size:
        return start
    with _open(url, timeout, start) as response:
        start = _resumed_from(response, start)
        with open(part, "r+b" if start else "wb") as out:
            out.seek(start)
            out.truncate()
            done = start
            while chunk := response.read(CHUNK):
                done += len(chunk)
                if done > size:
                    raise FetchError(f"larger than expected ({size} bytes)")
                out.write(chunk)
                if on_progress:
                    on_progress(done, size)
    return done


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def download_verified(url: str, part: Path, size: int, sha256: str, timeout: float = READ_TIMEOUT_SEC,
                      on_progress: Optional[Callable[[int, int], None]] = None,
                      pauses: tuple = RETRY_PAUSES_SEC, sleep: Callable[[float], None] = time.sleep) -> None:
    """Download url into part with retries that continue the partial file; then size + SHA256 must match.
    Raises FetchError (part is removed) when the size or checksum is wrong or every attempt failed."""
    done = 0
    for attempt in range(len(pauses) + 1):
        try:
            done = _download_once(url, part, size, timeout, on_progress)
            if done == size:
                break
            error: Exception = FetchError(f"connection closed at {done}/{size}")
        except FetchError:
            part.unlink(missing_ok=True)
            raise
        except OSError as exc:            # timeout, reset, HTTP error (urllib errors are OSError)
            error = exc
            done = part.stat().st_size if part.exists() else 0
        log.warning("LIGHT_MODEL_DOWNLOAD_RETRY ATTEMPT=%d BYTES=%d ERROR=%s", attempt + 1, done, error)
        if attempt < len(pauses):
            sleep(pauses[attempt])
    else:
        raise FetchError(f"gave up after {len(pauses) + 1} attempts at {done}/{size}")
    if _sha256(part) != sha256:
        part.unlink(missing_ok=True)
        raise FetchError(f"sha256 mismatch ({size} bytes)")


def fetch_light_model(dest: Path, release: str = RELEASE, timeout: float = READ_TIMEOUT_SEC,
                      on_progress: Optional[Callable[[int, int], None]] = None,
                      model: Optional[ModelAsset] = None, pauses: tuple = RETRY_PAUSES_SEC,
                      sleep: Callable[[float], None] = time.sleep) -> Path:
    """Download + verify + unpack. Returns the folder that contains the model's subfolder (dest)."""
    model = model or asset("light")
    dest = Path(dest)
    if is_fetched(dest, model):
        return dest
    staging = dest / ".download"
    staging.mkdir(parents=True, exist_ok=True)
    part = staging / model.file
    try:
        download_verified(release + model.file, part, model.size, model.sha256, timeout, on_progress, pauses, sleep)
        shutil.rmtree(dest / model.folder, ignore_errors=True)
        with tarfile.open(part, "r:bz2") as tar:
            members = [m for m in tar.getmembers()
                       if m.name.lstrip("./").startswith(model.folder + "/")
                       and not set(Path(m.name).parts) & set(SKIP_IN_ARCHIVE)]
            tar.extractall(dest, members=members, filter="data")
    except (OSError, tarfile.TarError, FetchError) as error:
        shutil.rmtree(staging, ignore_errors=True)
        shutil.rmtree(dest / model.folder, ignore_errors=True)
        log.warning("LIGHT_MODEL_FETCH_FAILED ERROR=%s", error)
        raise error if isinstance(error, FetchError) else FetchError(str(error)) from error
    shutil.rmtree(staging, ignore_errors=True)
    marker_path(dest, model).write_text(model.sha256)
    log.info("LIGHT_MODEL_FETCHED=%s BYTES=%d", dest / model.folder, model.size)
    return dest
