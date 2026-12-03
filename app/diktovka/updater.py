"""Обновления через GitHub Releases: проверить latest, скачать установщик, сверить размер
и SHA256, запустить тихую установку.

Ответ API: /repos/<repo>/releases/latest → tag_name «vX.Y.Z», ассет «Skazal-Setup.exe» (имя без версии).
Эталон: `digest` ассета («sha256:<hex>») и `size` ассета; нет digest → строки «SHA256:» и «Size:» в теле релиза
(release-notes.txt). Нет эталона / недокачано / не совпало → файл удалён, ничего не ставим (UpdateError,
в трей — DOWNLOAD_FAILED_MESSAGE). 404 (релизов нет) → None, «обновлений нет». http — только localhost (тесты).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import logging
import os
import re
import subprocess
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from . import VERSION
from .release_notes import parse_release_notes

log = logging.getLogger("diktovka.updater")

ASSET_NAME = "Skazal-Setup.exe"
DOWNLOAD_FAILED_MESSAGE = "Обновление не скачалось, попробую позже"
SILENT_INSTALL_ARGS = ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"]
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
CHECK_INTERVAL = dt.timedelta(hours=6)
DOWNLOAD_SUBDIR = "Skazal-update"


class UpdateError(Exception):
    pass


@dataclass
class UpdateInfo:
    version: str
    url: str
    sha256: str
    size: int
    notes: str = ""          # «Что нового» по-русски
    display_text: str = ""   # тело релиза без служебных строк SHA256/Size — для окна «Обновление»
    first_change: str = ""   # первая строка изменений — для уведомления

    @property
    def short_version(self) -> str:
        """«1.1.0» → «1.1», «1.1.2» → «1.1.2»."""
        parts = self.version.split(".")
        return ".".join(parts[:2]) if len(parts) == 3 and parts[2] == "0" else self.version


def parse_version(text: str) -> tuple[int, ...]:
    """«v1.2.3» → (1, 2, 3); мусор → ()."""
    match = re.fullmatch(r"\s*[vV]?(\d+(?:\.\d+)*)\s*", text or "")
    return tuple(int(part) for part in match.group(1).split(".")) if match else ()


def is_newer(remote: str, local: str) -> bool:
    remote_v, local_v = parse_version(remote), parse_version(local)
    if not remote_v or not local_v:
        return False
    width = max(len(remote_v), len(local_v))
    return remote_v + (0,) * (width - len(remote_v)) > local_v + (0,) * (width - len(local_v))


def _sha_from_digest(digest: str) -> str:
    match = re.fullmatch(r"sha256:([0-9a-fA-F]{64})", (digest or "").strip())
    return match.group(1).lower() if match else ""


def parse_release(release: dict, current: str = VERSION) -> Optional[UpdateInfo]:
    """Ответ releases/latest → UpdateInfo, если версия новее current и есть эталон (SHA256 + размер), иначе None."""
    if release.get("draft") or release.get("prerelease"):
        return None
    tag = str(release.get("tag_name", ""))
    if not is_newer(tag, current):
        return None
    asset = next((a for a in release.get("assets") or []
                  if isinstance(a, dict) and a.get("name") == ASSET_NAME), None)
    if not asset or not asset.get("browser_download_url"):
        log.warning("UPDATE_ASSET_MISSING=%s TAG=%s", ASSET_NAME, tag)
        return None
    notes = parse_release_notes(str(release.get("body") or ""))
    sha256 = _sha_from_digest(str(asset.get("digest") or "")) or notes.sha256
    try:
        size = int(asset.get("size") or 0) or notes.size
    except (TypeError, ValueError):
        size = notes.size
    if not sha256 or size <= 0:
        log.warning("UPDATE_NO_CHECKSUM TAG=%s SHA256=%s SIZE=%s", tag, bool(sha256), size)
        return None
    return UpdateInfo(version=".".join(str(n) for n in parse_version(tag)), url=asset["browser_download_url"],
                      sha256=sha256, size=size, notes=notes.whats_new or str(release.get("body") or ""),
                      display_text=notes.display_text, first_change=notes.first_change)


def _check_url_allowed(url: str) -> None:
    parts = urllib.parse.urlparse(url)
    if parts.scheme == "https" or (parts.scheme == "http" and parts.hostname in LOCAL_HOSTS):
        return
    raise UpdateError(f"адрес не https: {url}")


def _open(url: str, timeout: float, accept: str = "*/*"):
    _check_url_allowed(url)
    request = urllib.request.Request(url, headers={"Accept": accept, "User-Agent": f"Skazal/{VERSION}"})
    return urllib.request.urlopen(request, timeout=timeout)


def check(repo: str, api_base: str = "https://api.github.com", current: str = VERSION,
          timeout: float = 15) -> Optional[UpdateInfo]:
    """Есть ли версия новее current. None — обновлений нет. Сетевые/форматные сбои → UpdateError."""
    url = f"{api_base.rstrip('/')}/repos/{repo}/releases/latest"
    try:
        with _open(url, timeout, "application/vnd.github+json") as response:
            release = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None  # релизов ещё нет
        raise UpdateError(f"API ответил {error.code}") from error
    except (OSError, ValueError) as error:
        raise UpdateError(f"не удалось проверить обновления: {error}") from error
    info = parse_release(release, current) if isinstance(release, dict) else None
    if info:
        log.info("UPDATE_AVAILABLE=%s URL=%s SIZE=%d", info.version, info.url, info.size)
    return info


def download(info: UpdateInfo, dest_dir: Optional[Path] = None, timeout: float = 30,
             on_progress: Optional[Callable[[int, int], None]] = None) -> Path:
    """Скачать Skazal-Setup.exe и сверить размер + SHA256. Недокачка/лишнее/не совпало → файл удалён, UpdateError."""
    folder = Path(dest_dir or download_dir())
    folder.mkdir(parents=True, exist_ok=True)
    final = folder / ASSET_NAME
    partial = final.with_name(final.name + ".part")
    final.unlink(missing_ok=True)  # старый файл прошлой попытки не должен запуститься
    digest = hashlib.sha256()
    done = 0
    try:
        with _open(info.url, timeout) as response, open(partial, "wb") as out:
            while chunk := response.read(256 * 1024):
                done += len(chunk)
                if done > info.size:
                    raise UpdateError(f"файл больше ожидаемого ({info.size} байт)")
                out.write(chunk)
                digest.update(chunk)
                if on_progress:
                    on_progress(done, info.size)
    except (OSError, UpdateError) as error:
        partial.unlink(missing_ok=True)
        log.error("UPDATE_DOWNLOAD_FAILED BYTES=%d ERROR=%s", done, error)
        if isinstance(error, UpdateError):
            raise
        raise UpdateError(f"не удалось скачать: {error}") from error
    actual = digest.hexdigest()
    if done != info.size or actual != info.sha256.lower():
        partial.unlink(missing_ok=True)
        log.error("UPDATE_VERIFY_FAILED SIZE=%d/%d SHA256_EXPECTED=%s ACTUAL=%s", done, info.size, info.sha256, actual)
        raise UpdateError("недокачано или контрольная сумма не совпала — файл удалён")
    os.replace(partial, final)
    log.info("UPDATE_DOWNLOADED=%s BYTES=%d SHA256=%s", final, done, actual)
    return final


def download_dir() -> Path:
    return Path(tempfile.gettempdir()) / DOWNLOAD_SUBDIR


def cleanup_downloads(folder: Optional[Path] = None) -> int:
    """Звать при старте программы: установщик прошлого обновления (~200 МБ) уже отработал — удалить.
    Вернёт число удалённых файлов; занятый файл пропускается (удалится при следующем старте)."""
    folder = Path(folder or download_dir())
    removed = 0
    for path in folder.glob("Skazal-Setup.exe*") if folder.is_dir() else ():
        try:
            path.unlink()
            removed += 1
        except OSError as error:
            log.info("UPDATE_CLEANUP_SKIPPED=%s ERROR=%s", path, error)
    if removed:
        log.info("UPDATE_CLEANUP_REMOVED=%d DIR=%s", removed, folder)
    return removed


def run_installer(setup_path: Path) -> subprocess.Popen:
    """Запустить установщик тихо и отдельно от нас; вызывающий после этого выходит из программы."""
    flags = 0
    if os.name == "nt":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    log.info("UPDATE_INSTALL=%s", setup_path)
    return subprocess.Popen([str(setup_path), *SILENT_INSTALL_ARGS], creationflags=flags, close_fds=True)


def download_and_install(info: UpdateInfo, on_progress=None) -> subprocess.Popen:
    return run_installer(download(info, on_progress=on_progress))


def due_for_check(last_check_iso: str, now: Optional[dt.datetime] = None) -> bool:
    """Тихая проверка раз в 6 часов: пусто/битое/прошло ≥ 6 ч → пора."""
    now = now or dt.datetime.now(dt.timezone.utc)
    try:
        last = dt.datetime.fromisoformat(last_check_iso)
    except (TypeError, ValueError):
        return True
    if last.tzinfo is None:
        last = last.replace(tzinfo=dt.timezone.utc)
    return now - last >= CHECK_INTERVAL or last > now
