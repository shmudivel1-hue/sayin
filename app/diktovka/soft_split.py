"""Where to split decoded speech that has no pause, and which words belong to which piece.

Pure functions over token timestamps from the recognizer and the 16 kHz audio.
"""
from __future__ import annotations

import numpy as np


def max_frame_rms(audio: np.ndarray, frame: int = 480) -> float:
    n = len(audio) // frame
    if n == 0:
        return float(np.sqrt(np.mean(audio ** 2))) if len(audio) else 0.0
    frames = audio[:n * frame].reshape(n, frame)
    return float(np.sqrt((frames ** 2).mean(axis=1)).max())


def word_starts(tokens: list) -> list[int]:
    return [i for i, tok in enumerate(tokens) if i > 0 and tok.startswith((" ", "\u2581"))]


def frame_energy(audio: np.ndarray, sr: int, frame_s: float = 0.02) -> np.ndarray:
    frame = max(1, int(sr * frame_s))
    n = len(audio) // frame
    return (audio[:n * frame].reshape(n, frame) ** 2).mean(axis=1) if n else np.zeros(0)


def choose_split(tokens: list, timestamps: list, audio: np.ndarray, sr: int, limit_s: float,
                 min_s: float = 0.8, frame_s: float = 0.02):
    """Best place to cut decoded audio between two words, before ``limit_s``.

    A token is emitted after its sound starts, so the real gap between word i-1 and word i lies in
    [ts(last token of i-1), ts(first token of i)]; inside it take the quietest 20 ms frame. Among all word boundaries
    pick the quietest one (a real micro-pause). Returns (index of the first token after the cut,
    cut sample) or None.
    """
    if not tokens or len(tokens) != len(timestamps):
        return None
    energy = frame_energy(audio, sr, frame_s)
    best = None
    for i in word_starts(tokens):
        if timestamps[i] > limit_s:
            break
        lo = max(min_s, timestamps[i - 1])
        hi = timestamps[i]
        f_lo, f_hi = int(lo / frame_s + 1e-6), int(hi / frame_s + 1e-6)  # cut ends before word i is stamped
        if f_hi <= f_lo or f_lo >= len(energy):
            continue
        k = f_lo + int(np.argmin(energy[f_lo:f_hi]))
        if best is None or energy[k] <= best[0]:
            best = (float(energy[k]), i, k)
    if best is None:
        return None
    _, i, k = best
    return i, int((k + 0.5) * frame_s * sr)


def tokens_text(tokens: list) -> str:
    return "".join(tokens).replace("\u2581", " ").strip()


STAMP_JITTER_S = 0.06  # the same token may be stamped a frame or so earlier in another decode
REPEAT_WINDOW_S = 0.4  # the light model (80 ms frames) may stamp the same word ~0.3 s later in the next decode


def first_word_from(tokens: list, timestamps: list, t: float, previous_text: str = ""):
    """Index of the first word whose first token is stamped at/after ``t`` (None if none).

    Tokens are emitted a little after their sound starts, so a word stamped before ``t`` began
    in the left context and belongs to the previous piece. Words stamped just before ``t``
    (decode jitter) are kept. A word that repeats the last word of ``previous_text`` and is stamped
    within REPEAT_WINDOW_S after ``t`` is the same word heard twice and is skipped (once)."""
    starts = [0] + word_starts(tokens)
    words = previous_text.split()
    last = _bare(words[-1]) if words else ""
    for n, i in enumerate(starts):
        if timestamps[i] < t - STAMP_JITTER_S:
            continue
        end = starts[n + 1] if n + 1 < len(starts) else len(tokens)
        if last and timestamps[i] < t + REPEAT_WINDOW_S and _bare(tokens_text(tokens[i:end])) == last:
            last = ""
            continue
        return i
    return None


def _bare(word: str) -> str:
    return "".join(ch for ch in word.lower() if ch.isalnum())


def text_after_context(result, context_s: float, previous_text: str = "") -> str:
    if context_s <= 0 or not result.tokens or len(result.tokens) != len(result.timestamps):
        return result.text
    first = first_word_from(result.tokens, result.timestamps, context_s, previous_text)
    return "" if first is None else tokens_text(result.tokens[first:])


SENTENCE_END = (".", "!", "?", "…")


def continue_sentence(previous_text: str, text: str) -> str:
    """A piece cut out of running speech often comes back capitalized like a new sentence.
    If the previous piece did not end a sentence, lower its first letter (only for an ordinary
    word: 'Сколько' -> 'сколько'; 'GitHub', 'API', 'Я' stay)."""
    if not text or not previous_text or previous_text.rstrip().endswith(SENTENCE_END):
        return text
    first = text.split(" ", 1)[0].rstrip(",.!?…:;")
    if len(first) > 1 and first[0].isupper() and first[1:].isalpha() and first[1:].islower():
        return text[0].lower() + text[1:]
    return text
