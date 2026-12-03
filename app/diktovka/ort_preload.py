"""Load sherpa-onnx's own onnxruntime.dll before ``import sherpa_onnx``.

Windows ships an old ``C:\\Windows\\System32\\onnxruntime.dll`` that wins the DLL
search and breaks sherpa-onnx ("The given version [28] is not supported").
Loading the bundled DLL by absolute path first pins the right one in the process.
"""
from __future__ import annotations

import importlib.util
import logging
import os
import sys

log = logging.getLogger("diktovka.ort_preload")
_DLL_NAME = "onnxruntime.dll"
_loaded_path: str | None = None


def candidate_dll_paths() -> list[str]:
    """Places where the sherpa-onnx copy of onnxruntime.dll may live (repo run and PyInstaller build)."""
    paths = []
    frozen_root = getattr(sys, "_MEIPASS", None)
    if frozen_root:
        paths.append(os.path.join(frozen_root, "sherpa_onnx", "lib", _DLL_NAME))
        paths.append(os.path.join(frozen_root, _DLL_NAME))
    spec = importlib.util.find_spec("sherpa_onnx")
    if spec and spec.origin:
        paths.append(os.path.join(os.path.dirname(spec.origin), "lib", _DLL_NAME))
    return paths


def preload_onnxruntime() -> str | None:
    """Pin sherpa-onnx's onnxruntime.dll; return its path, or None when not on Windows / not found."""
    global _loaded_path
    if _loaded_path or sys.platform != "win32":
        return _loaded_path
    import ctypes

    for path in candidate_dll_paths():
        if os.path.isfile(path):
            ctypes.WinDLL(path)
            os.add_dll_directory(os.path.dirname(path))
            _loaded_path = path
            log.info("ORT_PRELOADED=%s", path)
            return path
    log.warning("ORT_PRELOAD=not_found CANDIDATES=%s", candidate_dll_paths())
    return None


def import_sherpa_onnx():
    """Import sherpa_onnx safely (preload first). Use this instead of a bare import."""
    preload_onnxruntime()
    import sherpa_onnx

    return sherpa_onnx
