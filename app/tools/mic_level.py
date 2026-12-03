"""Record N seconds from the microphone (nothing is played) and print open time and signal level.

  python tools/mic_level.py [--seconds 3] [--device NAME|INDEX] [--list] [--save out.wav]
"""
import argparse
import time
import wave

import numpy as np

import _bootstrap  # noqa: F401

from diktovka.audio_capture import MicCapture, list_input_devices


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=float, default=3.0)
    parser.add_argument("--device", default=None)
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--save", default=None)
    args = parser.parse_args()
    if args.list:
        for index, name in list_input_devices():
            print(f"DEVICE={index} NAME={name}")
        return
    device = int(args.device) if args.device and args.device.isdigit() else args.device
    chunks = []
    first = {}
    t_call = 0.0

    def on_audio(samples, sr):
        first.setdefault("ms", (time.perf_counter() - t_call) * 1000)
        chunks.append(samples)

    mic = MicCapture(device, on_audio)
    mic.prepare()                    # the app does this once at start
    t_call = time.perf_counter()     # key press -> start()
    mic.start()
    time.sleep(args.seconds)
    t_stop = time.perf_counter()
    mic.stop()
    stop_ms = (time.perf_counter() - t_stop) * 1000
    mic.close()
    audio = np.concatenate(chunks) if chunks else np.zeros(0, np.float32)
    rms = float(np.sqrt(np.mean(audio ** 2))) if len(audio) else 0.0
    peak = float(np.max(np.abs(audio))) if len(audio) else 0.0
    print(f"PREPARE_MS={mic.open_ms:.0f} START_MS={mic.start_ms:.0f} FIRST_AUDIO_MS={first.get('ms', -1):.0f} STOP_MS={stop_ms:.0f} RATE={mic.sample_rate} "
          f"SECONDS={len(audio) / max(mic.sample_rate, 1):.2f} RMS={rms:.5f} PEAK={peak:.4f} "
          f"RMS_DBFS={20 * np.log10(max(rms, 1e-9)):.1f}")
    if args.save:
        with wave.open(args.save, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(mic.sample_rate)
            w.writeframes((np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes())


if __name__ == "__main__":
    main()
