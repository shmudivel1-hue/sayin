import numpy as np

from diktovka.audio_resample import StreamResampler, resample_whole


def sine(freq, seconds, rate):
    t = np.arange(int(seconds * rate)) / rate
    return np.sin(2 * np.pi * freq * t).astype(np.float32)


def dominant_freq(x, rate):
    spec = np.abs(np.fft.rfft(x * np.hanning(len(x))))
    return np.fft.rfftfreq(len(x), 1 / rate)[np.argmax(spec)]


def test_length_and_pitch_preserved_44100():
    out = resample_whole(sine(440, 2.0, 44100), 44100)
    assert abs(len(out) - 32000) <= 2
    assert abs(dominant_freq(out, 16000) - 440) < 2


def test_chunked_equals_whole():
    x = sine(300, 1.0, 48000)
    whole = resample_whole(x, 48000)
    r = StreamResampler(48000)
    chunked = np.concatenate([r.process(x[i:i + 1440]) for i in range(0, len(x), 1440)])
    n = min(len(whole), len(chunked))
    assert abs(len(whole) - len(chunked)) <= 1
    assert np.max(np.abs(whole[:n] - chunked[:n])) < 1e-4


def test_alias_suppressed():
    # 12 kHz tone is above the 8 kHz Nyquist of 16 kHz: must be mostly filtered out
    out = resample_whole(sine(12000, 1.0, 44100), 44100)
    assert np.sqrt(np.mean(out[200:] ** 2)) < 0.1


def test_passthrough_16k_and_upsample_8k():
    x = sine(200, 0.5, 16000)
    assert np.array_equal(StreamResampler(16000).process(x), x)
    up = resample_whole(sine(200, 1.0, 8000), 8000)
    assert abs(len(up) - 16000) <= 2
