"""The test audio and the WER helper used by the integration and e2e tests."""
import hashlib
import json

from tests import speech_clips as sc


def test_normalize_ignores_case_punctuation_and_hyphens():
    assert sc.normalize("Он сказал, что создал звонок от Wi-Fi.") == ["он", "сказал", "что", "создал", "звонок", "от", "wifi"]
    assert sc.normalize("Ещё ЁЖ!") == ["еще", "еж"]


def test_word_errors_counts_substitutions_insertions_deletions():
    assert sc.word_errors("a b c d", "a b c d") == (0, 4)
    assert sc.word_errors("a b c d", "a x c d") == (1, 4)
    assert sc.word_errors("a b c d", "a b d") == (1, 4)
    assert sc.word_errors("a b c d", "a b c d e") == (1, 4)
    assert sc.wer("", "") == 0


def test_clips_match_manifest_and_stay_small():
    manifest = json.loads((sc.DATA_DIR / "clips.json").read_text(encoding="utf-8"))
    total = 0
    for item in manifest["clips"]:
        data = (sc.DATA_DIR / item["file"]).read_bytes()
        total += len(data)
        assert hashlib.sha256(data).hexdigest() == item["sha256"], item["file"]
    assert total < 2 * 1024 * 1024
    clips = sc.load_clips()
    assert {c.group for c in clips.values()} == {"ru", "en", "mixed"}
    assert all(c.sample_rate == 16000 and 3 < c.seconds < 10 for c in clips.values())


def test_join_clips_keeps_both_texts():
    clips = sc.load_clips()
    joined = sc.join_clips(clips["ru_season"], clips["en_islands"])
    assert joined.text.startswith(clips["ru_season"].text) and joined.text.endswith(clips["en_islands"].text)
    assert abs(joined.seconds - clips["ru_season"].seconds - clips["en_islands"].seconds - sc.JOIN_PAUSE_SECONDS) < 0.01
