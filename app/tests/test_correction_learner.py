import time

from diktovka.correction_learner import CorrectionLearner
from diktovka.dictionary import Dictionary


class FakeField:
    def __init__(self, text):
        self.text = text

    def read(self):
        return self.text


def wait_for(predicate, seconds=3.0):
    end = time.time() + seconds
    while time.time() < end:
        if predicate():
            return True
        time.sleep(0.02)
    return False


def test_learns_on_second_same_fix(tmp_path):
    dictionary = Dictionary(tmp_path / "base.json", tmp_path / "user.json")
    events = []
    fields = []

    def capture():
        fields.append(FakeField(""))
        return fields[-1]

    learner = CorrectionLearner(dictionary, lambda *e: events.append(e), capture=capture,
                                watch_seconds=0.6, poll_seconds=0.1)
    learner.watch("открой клод и проверь")
    assert wait_for(lambda: fields)
    fields[0].text = "раньше. открой Claude и проверь"
    assert wait_for(lambda: events)
    assert events == [("suggested", "клод", "Claude")]
    time.sleep(0.3)
    assert len(events) == 1                       # та же правка в том же поле не считается дважды
    learner.watch("спроси клод ещё раз")
    assert wait_for(lambda: len(fields) == 2)
    fields[1].text = "спроси Claude ещё раз"
    assert wait_for(lambda: len(events) == 2)
    assert events[1] == ("enabled", "клод", "Claude")
    assert dictionary.apply("клод") == "Claude"
    learner.stop()


def test_unreadable_field_is_silent(tmp_path):
    dictionary = Dictionary(tmp_path / "base.json", tmp_path / "user.json")
    learner = CorrectionLearner(dictionary, capture=lambda: None, poll_seconds=0.05, watch_seconds=0.1)
    learner.watch("какой-то текст тут")
    time.sleep(0.2)
    assert dictionary.suggestions == []
    learner.stop()
