import threading
import time
from types import SimpleNamespace

from diktovka.correction_learner import CorrectionLearner
from diktovka.dictionary import Dictionary
from diktovka.paste_worker import PasteWorker


class PlainDictionary:
    def reload_if_changed(self):
        return False

    def apply(self, text):
        return text


def run_paste(result, text="раз два три"):
    counted, done = [], threading.Event()
    worker = PasteWorker(PlainDictionary(), lambda: SimpleNamespace(press_enter=False, learn_corrections=False),
                         lambda *a: None, None, on_idle=done.set, insert=lambda t, press_enter=False: result,
                         current_window=lambda: 1, on_words_inserted=counted.append)
    worker.submit(lambda timeout: text, time.perf_counter())
    assert done.wait(2)
    return counted


def test_confirmed_paste_counts_words():
    assert run_paste(SimpleNamespace(ok=True, read_by_target=True, reason="")) == [3]


def test_unconfirmed_or_failed_paste_counts_nothing():
    assert run_paste(SimpleNamespace(ok=True, read_by_target=False, reason="")) == []
    assert run_paste(SimpleNamespace(ok=False, read_by_target=False, reason="admin_window")) == []


def test_learner_reports_number_of_corrected_words_once_per_correction(tmp_path):
    class Field:
        text = ""

        def read(self):
            return self.text

    field, counted = Field(), []
    dictionary = Dictionary(tmp_path / "base.json", tmp_path / "user.json")
    learner = CorrectionLearner(dictionary, capture=lambda: field, watch_seconds=0.6, poll_seconds=0.1,
                                on_words_corrected=counted.append)
    learner.watch("открой клод и проверь")
    field.text = "открой Claude и проверь"
    deadline = time.time() + 3
    while not counted and time.time() < deadline:
        time.sleep(0.02)
    time.sleep(0.3)
    learner.stop()
    assert counted == [1]
