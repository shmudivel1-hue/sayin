"""Test markers by folder: tests/integration -> integration, tests/e2e -> e2e, the rest -> unit.

e2e tests press keys and open windows, so they run only on Windows and only when SKAZAL_E2E=1
(CI sets it); integration tests skip themselves when the speech models are missing.
Pick a layer with ``pytest -m unit`` / ``-m integration`` / ``-m e2e``.
"""
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent


def pytest_collection_modifyitems(config, items):
    skip_e2e = None
    if sys.platform != "win32":
        skip_e2e = pytest.mark.skip(reason="e2e tests need a Windows desktop")
    elif os.environ.get("SKAZAL_E2E") != "1":
        skip_e2e = pytest.mark.skip(reason="e2e tests press keys and open windows: set SKAZAL_E2E=1 to run")
    for item in items:
        parts = Path(str(item.fspath)).resolve().relative_to(ROOT).parts
        layer = parts[1] if len(parts) > 2 and parts[0] == "tests" else ""
        if layer == "integration":
            item.add_marker(pytest.mark.integration)
        elif layer == "e2e":
            item.add_marker(pytest.mark.e2e)
            if skip_e2e:
                item.add_marker(skip_e2e)
        else:
            item.add_marker(pytest.mark.unit)
