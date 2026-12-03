"""Make ``import diktovka`` work when a tool is run as ``python tools/x.py`` from the repo."""
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO not in sys.path:
    sys.path.insert(0, REPO)
