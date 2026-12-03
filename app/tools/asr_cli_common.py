"""Shared CLI bits for the ASR tools: model choice flags, CPU affinity, process memory."""
import argparse
import glob
import os
import sys

import _bootstrap  # noqa: F401

from diktovka import model_profiles as mp


def add_model_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--profile", default=mp.MAIN_PROFILE, choices=sorted(mp.CATALOGUE))
    parser.add_argument("--threads", type=int, default=0, help="0 = auto from CPU cores")
    parser.add_argument("--affinity", type=int, default=0, help="pin process to the first N CPU cores (weak PC simulation)")
    parser.add_argument("--models-dir", default=None)


def apply_affinity(cores: int) -> None:
    if cores <= 0:
        return
    if sys.platform == "win32":
        import ctypes
        k = ctypes.windll.kernel32
        k.GetCurrentProcess.restype = ctypes.c_void_p
        k.SetProcessAffinityMask.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
        if not k.SetProcessAffinityMask(k.GetCurrentProcess(), (1 << cores) - 1):
            raise OSError("SetProcessAffinityMask failed")
    else:
        os.sched_setaffinity(0, set(range(cores)))
    print(f"AFFINITY_CORES={cores}")


def profile_from_args(args) -> mp.ModelProfile:
    models_dir = args.models_dir or mp.find_models_dir()
    if not models_dir:
        sys.exit("ERROR=models_dir_not_found (set DIKTOVKA_MODELS_DIR or --models-dir)")
    return mp.get_profile(args.profile, models_dir, args.threads or mp.auto_threads())


def memory_mb() -> tuple[int, int]:
    """(current, peak) working set in MB on Windows; (rss, maxrss) elsewhere."""
    if sys.platform == "win32":
        import ctypes
        import ctypes.wintypes as wt

        class Counters(ctypes.Structure):
            _fields_ = [("cb", wt.DWORD), ("PageFaultCount", wt.DWORD), ("PeakWorkingSetSize", ctypes.c_size_t),
                        ("WorkingSetSize", ctypes.c_size_t)] + [(n, ctypes.c_size_t) for n in "abcdef"]
        c = Counters()
        c.cb = ctypes.sizeof(c)
        k = ctypes.windll.kernel32
        k.GetCurrentProcess.restype = wt.HANDLE
        k.K32GetProcessMemoryInfo.argtypes = [wt.HANDLE, ctypes.c_void_p, wt.DWORD]
        k.K32GetProcessMemoryInfo(k.GetCurrentProcess(), ctypes.byref(c), c.cb)
        return c.WorkingSetSize >> 20, c.PeakWorkingSetSize >> 20
    import resource
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return 0, peak >> 20 if sys.platform == "darwin" else peak >> 10


def expand_wavs(patterns: list[str]) -> list[str]:
    """Windows shells do not expand ``*.wav``; do it here."""
    out = []
    for p in patterns:
        out.extend(sorted(glob.glob(p)) if any(c in p for c in "*?[") else [p])
    return out
