"""ASR benchmark: model load, RTF, memory and cut latency with audio fed in real time.

  python tools/bench_asr.py a.wav [b.wav ...] [--threads N] [--affinity N] [--profile NAME] [--speed 1.0]
For every wav: WavSource plays it in real time (+0.3 s silence) into SpeechSession, the cut fires
right at the end (like releasing the key). Prints CUT_MS (cut -> text), TAIL_S, BG_PHRASES, RTF_FULL.
"""
import argparse
import os
import statistics
import time

import _bootstrap  # noqa: F401
from asr_cli_common import add_model_args, apply_affinity, expand_wavs, memory_mb, profile_from_args

from diktovka.audio_capture import WavSource, read_wav_mono
from diktovka.model_profiles import vad_model_path
from diktovka.recognizer import Recognizer
from diktovka.speech_segmenter import SpeechSession


def run_one(rec, vad_path, path, speed, release_after):
    samples, rate = read_wav_mono(path)
    t0 = time.perf_counter()
    full_text = rec.transcribe(samples, rate)
    full_s = time.perf_counter() - t0
    session = SpeechSession(rec, vad_model=vad_path)
    src = WavSource(samples=samples, sample_rate=rate, on_audio=session.feed, speed=speed,
                    trailing_silence=release_after)
    src.start()
    src.finished.wait()
    text = session.cut()
    stats = session.last_cut
    session.close()
    return dict(file=os.path.basename(path), dur=len(samples) / rate, full_s=full_s, cut_ms=stats.wait_ms,
                tail_s=stats.tail_seconds, bg=stats.background_phrases, text=text, full_text=full_text)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wavs", nargs="+")
    parser.add_argument("--speed", type=float, default=1.0)
    parser.add_argument("--release-after", type=float, default=0.15, help="silence after speech before the cut, s")
    add_model_args(parser)
    args = parser.parse_args()
    args.wavs = expand_wavs(args.wavs)
    apply_affinity(args.affinity)
    profile = profile_from_args(args)
    mem0 = memory_mb()[0]
    rec = Recognizer(profile)
    print(f"MODEL={profile.name} THREADS={profile.num_threads} AFFINITY={args.affinity or 'all'} "
          f"LOAD_S={rec.load_seconds:.2f} MEM_BEFORE_MB={mem0} MEM_LOADED_MB={memory_mb()[0]}")
    rec.transcribe(read_wav_mono(args.wavs[0])[0][:16000], 16000)  # warm-up
    cuts, rtfs = [], []
    for path in args.wavs:
        r = run_one(rec, vad_model_path(profile.models_dir), path, args.speed, args.release_after)
        cuts.append(r["cut_ms"])
        rtfs.append(r["full_s"] / r["dur"])
        print(f"FILE={r['file']} DUR_S={r['dur']:.1f} RTF_FULL={r['full_s'] / r['dur']:.3f} CUT_MS={r['cut_ms']:.0f} "
              f"TAIL_S={r['tail_s']:.2f} BG_PHRASES={r['bg']}\n  TEXT_SEGMENTED={r['text']}\n  TEXT_WHOLE={r['full_text']}")
    cur, peak = memory_mb()
    print(f"SUMMARY CUT_MS_MEDIAN={statistics.median(cuts):.0f} CUT_MS_MAX={max(cuts):.0f} "
          f"RTF_MEDIAN={statistics.median(rtfs):.3f} MEM_MB={cur} PEAK_MEM_MB={peak}")


if __name__ == "__main__":
    main()
