"""``--selftest`` of the app (source or a built exe): models load, the built-in clip is recognised, RESULT=PASS."""
import os
import subprocess
import sys

import pytest

from tests import speech_clips as sc

pytestmark = pytest.mark.integration


def test_selftest_passes(tmp_path):
    models = sc.models_dir()
    if not models:
        pytest.skip("speech models not found: run tools/fetch_models.py and set SKAZAL_MODELS_DIR")
    exe = os.environ.get("SKAZAL_E2E_EXE")
    cmd = [exe] if exe else [sys.executable, "-m", "diktovka"]
    env = dict(os.environ, DIKTOVKA_MODELS_DIR=models, PYTHONIOENCODING="utf-8")
    out = tmp_path / "selftest.txt"   # a windowed exe has no stdout: the report goes to a file
    done = subprocess.run(cmd + ["--selftest", "--out", str(out)], env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=180, cwd=os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    text = out.read_text(encoding="utf-8") if out.exists() else ""
    print(text)
    report = dict(line.split("=", 1) for line in text.splitlines() if "=" in line)
    assert done.returncode == 0 and report.get("RESULT") == "PASS", text + done.stdout + done.stderr
