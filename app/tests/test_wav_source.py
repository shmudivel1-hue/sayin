import wave

import numpy as np

from diktovka.audio_capture import WavSource, read_wav_mono


def write_wav(path, samples, rate, channels=1):
    data = (np.clip(samples, -1, 1) * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(data.tobytes())


def test_read_stereo_wav_to_mono(tmp_path):
    stereo = np.stack([np.full(100, 0.5), np.full(100, -0.5)], axis=1).reshape(-1)
    write_wav(tmp_path / "s.wav", stereo, 44100, channels=2)
    mono, rate = read_wav_mono(str(tmp_path / "s.wav"))
    assert rate == 44100 and len(mono) == 100 and np.allclose(mono, 0, atol=1e-4)


def test_wav_source_delivers_all_samples_fast_mode(tmp_path):
    x = np.linspace(-0.5, 0.5, 22050).astype(np.float32)
    write_wav(tmp_path / "a.wav", x, 22050)
    got = []
    src = WavSource(str(tmp_path / "a.wav"), on_audio=lambda s, sr: got.append((s, sr)), speed=0, trailing_silence=0.5)
    src.start()
    assert src.finished.wait(3)
    src.stop()
    total = np.concatenate([s for s, _ in got])
    assert len(total) == 22050 + 11025 and all(sr == 22050 for _, sr in got)
    assert not src.is_running
