import json

from diktovka.stats_payload import MAX_COUNT
from diktovka.usage_stats import UsageStats, today_key


def make(tmp_path, enabled=True):
    state = {"on": enabled}
    return UsageStats(lambda: state["on"], tmp_path / "stats.json"), state


def test_disabled_counts_nothing_and_writes_no_file(tmp_path):
    stats, _ = make(tmp_path, enabled=False)
    stats.add_inserted(10)
    stats.add_corrected(2)
    assert stats.totals() == (0, 0) and not (tmp_path / "stats.json").exists()


def test_counts_and_persists_between_runs(tmp_path):
    stats, _ = make(tmp_path)
    stats.add_inserted(5)
    stats.add_inserted(7)
    stats.add_corrected(2)
    again, _ = make(tmp_path)
    assert again.totals() == (12, 2)
    assert set(json.loads((tmp_path / "stats.json").read_text(encoding="utf-8"))) == {
        "words_inserted", "words_corrected", "last_sent_day", "stopped_day"}      # только числа и даты, текста нет


def test_ignores_non_positive_and_clamps_to_one_million(tmp_path):
    stats, _ = make(tmp_path)
    stats.add_inserted(0)
    stats.add_inserted(-5)
    stats.add_inserted(MAX_COUNT + 500)
    stats.add_inserted(10)
    assert stats.totals() == (MAX_COUNT, 0)


def test_mark_sent_zeroes_what_was_sent_and_marks_day(tmp_path):
    stats, _ = make(tmp_path)
    stats.add_inserted(10)
    stats.add_corrected(3)
    stats.add_inserted(4)                         # пришло, пока шла отправка 10/3
    stats.mark_sent("2026-12-04", 10, 3)
    assert stats.totals() == (4, 0) and stats.is_done_for_day("2026-12-04") and not stats.is_done_for_day("2026-12-05")


def test_stopped_day_keeps_counters(tmp_path):
    stats, _ = make(tmp_path)
    stats.add_inserted(10)
    stats.mark_stopped_for_day("2026-12-04")
    assert stats.totals() == (10, 0) and stats.is_done_for_day("2026-12-04")


def test_reset_erases_counters(tmp_path):
    stats, _ = make(tmp_path)
    stats.add_inserted(10)
    stats.reset()
    assert stats.totals() == (0, 0)


def test_broken_file_gives_zeros(tmp_path):
    (tmp_path / "stats.json").write_text("{nope", encoding="utf-8")
    assert make(tmp_path)[0].totals() == (0, 0)
    (tmp_path / "stats.json").write_text(json.dumps({"words_inserted": "many", "last_sent_day": "yesterday"}), encoding="utf-8")
    stats, _ = make(tmp_path)
    assert stats.totals() == (0, 0) and not stats.is_done_for_day("yesterday")


def test_today_key_is_iso_day():
    import datetime as dt
    assert today_key(dt.datetime(2026, 12, 4, 23, 59)) == "2026-12-04"
