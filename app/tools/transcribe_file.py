"""Transcribe wav files with the app's recognizer. Prints FILE=, DUR_S=, DECODE_S=, TEXT=.

  python tools/transcribe_file.py a.wav [b.wav ...] [--profile NAME] [--threads N] [--segmented]
--segmented runs the full SpeechSession (VAD + background phrases) fast, like the app does.
"""
import argparse
import os
import time

import _bootstrap  # noqa: F401
from asr_cli_common import add_model_args, apply_affinity, expand_wavs, memory_mb, profile_from_args

from diktovka.audio_capture import read_wav_mono
from diktovka.model_profiles import vad_model_path
from diktovka.recognizer import Recognizer
from diktovka.speech_segmenter import SpeechSession


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wavs", nargs="+")
    parser.add_argument("--segmented", action="store_true")
    add_model_args(parser)
    args = parser.parse_args()
    args.wavs = expand_wavs(args.wavs)
    apply_affinity(args.affinity)
    profile = profile_from_args(args)
    rec = Recognizer(profile)
    print(f"MODEL={profile.name} THREADS={profile.num_threads} LOAD_S={rec.load_seconds:.2f}")
    for path in args.wavs:
        samples, rate = read_wav_mono(path)
        t0 = time.perf_counter()
        if args.segmented:
            session = SpeechSession(rec, vad_model=vad_model_path(profile.models_dir))
            step = rate // 50
            for pos in range(0, len(samples), step):
                session.feed(samples[pos:pos + step], rate)
            text = session.close()
        else:
            text = rec.transcribe(samples, rate)
        dt = time.perf_counter() - t0
        print(f"FILE={os.path.basename(path)} DUR_S={len(samples) / rate:.2f} DECODE_S={dt:.2f} TEXT={text}")
    cur, peak = memory_mb()
    print(f"MEM_MB={cur} PEAK_MEM_MB={peak}")


if __name__ == "__main__":
    main()
