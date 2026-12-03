"""Композиция без Windows: жесты → контроллер → рабочий поток вставки (фейковые микрофон, сессия, вставка)."""
import threading
import time
from types import SimpleNamespace

from diktovka.dictation_controller import DictationController
from diktovka.gestures import DictationGestures
from diktovka.paste_worker import NOT_CONFIRMED_TEXT, PasteWorker


class FakeMic:
    def __init__(self):
        self.is_running = False
        self.starts = 0

    def start(self):
        self.is_running = True
        self.starts += 1

    def stop(self):
        self.is_running = False


class FakeSession:
    """Текст куска = всё, что «сказали» после прошлого отреза; отрез метится сразу, текст отдаётся позже."""
    def __init__(self):
        self.heard = []
        self.discards = 0

    def say(self, words):
        self.heard.append(words)

    def request_cut(self):
        text, self.heard = " ".join(self.heard), []
        return lambda timeout=30.0: text

    def discard(self):
        self.heard = []
        self.discards += 1


class Recorder:
    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        return lambda *a: self.calls.append((name,) + a)


class FakeDictionary:
    def reload_if_changed(self):
        return False

    def apply(self, text):
        return text.replace("гитхаб", "GitHub")


def make_flow(insert_result=None, windows=None):
    pasted, notes, done = [], [], threading.Event()
    windows = windows or [0x10]

    def insert(text, press_enter=False):
        pasted.append((text, press_enter))
        return insert_result or SimpleNamespace(ok=True, read_by_target=True, reason="")

    settings = SimpleNamespace(press_enter=False, learn_corrections=False)
    window_iter = iter(windows)
    current = {"hwnd": windows[0]}

    def current_window():
        current["hwnd"] = next(window_iter, current["hwnd"])
        return current["hwnd"]

    worker = PasteWorker(FakeDictionary(), lambda: settings, lambda *a: notes.append(a), None,
                         on_idle=done.set, insert=insert, current_window=current_window)
    mic, session, overlay, tray = FakeMic(), FakeSession(), Recorder(), Recorder()
    controller = DictationController(mic, session, worker, overlay, tray, lambda *a: notes.append(a))
    gestures = DictationGestures(controller.handle)
    return SimpleNamespace(pasted=pasted, notes=notes, done=done, mic=mic, session=session, overlay=overlay,
                           tray=tray, gestures=gestures, worker=worker)


def wait_pasted(flow, count):
    deadline = time.time() + 2
    while len(flow.pasted) < count and time.time() < deadline:
        time.sleep(0.01)
    return flow.pasted


def test_hold_records_and_pastes_through_dictionary():
    f = make_flow()
    press = f.gestures.key_down(0.0)
    assert f.mic.is_running                      # микрофон открыт сразу на нажатии
    f.gestures.hold_timer_fired(press)
    f.session.say("открой гитхаб")
    f.gestures.key_up(1.0)
    assert not f.mic.is_running
    assert wait_pasted(f, 1) == [("открой GitHub", False)]
    assert ("show", "hold") in f.overlay.calls and ("hide",) in f.overlay.calls


def test_short_tap_discards_audio_and_pastes_nothing():
    f = make_flow()
    f.gestures.key_down(0.0)
    f.session.say("шум")
    f.gestures.key_up(0.1)
    time.sleep(0.05)
    assert f.pasted == [] and f.session.discards == 1 and not f.mic.is_running


def test_pieces_into_same_window_are_joined_by_space_new_window_starts_clean():
    f = make_flow(windows=[0x10, 0x10, 0x20])
    for start, words in ((10.0, "Раз."), (20.0, "Два."), (30.0, "Три.")):
        press = f.gestures.key_down(start); f.gestures.hold_timer_fired(press)
        f.session.say(words)
        f.gestures.key_up(start + 1)
    assert [t for t, _ in wait_pasted(f, 3)] == ["Раз.", " Два.", "Три."]


def test_continuous_two_cuts_and_tail_get_spaces_between_pieces():
    f = make_flow()
    f.gestures.key_down(10.0); f.gestures.key_up(10.05)    # время монотонное, не с нуля (как perf_counter)
    f.gestures.key_down(10.2)                    # второе нажатие — непрерывная вкл
    f.gestures.key_up(10.25)
    assert f.mic.is_running
    f.session.say("Первая.")
    f.gestures.key_down(12.0); f.gestures.key_up(12.05)      # отрез
    f.session.say("Вторая.")
    f.gestures.key_down(14.0); f.gestures.key_up(14.05)      # отрез
    f.session.say("Хвост.")
    f.gestures.key_down(16.0); f.gestures.key_up(16.05)      # первое из двойного = отрез
    f.gestures.key_down(16.2); f.gestures.key_up(16.25)      # второе — выкл, хвост
    texts = [t for t, _ in wait_pasted(f, 3)]
    # п.U: отрезы вставляются сразу; первое нажатие закрывающего двойного своего куска не вставляет,
    # завершение вставляет весь текст сессии
    assert texts == ["Первая.", " Вторая.", " Первая. Вторая. Хвост."]
    assert not f.mic.is_running


def test_session_without_cuts_pastes_tail_once():
    f = make_flow()
    f.gestures.key_down(10.0); f.gestures.key_up(10.05)
    f.gestures.key_down(10.2); f.gestures.key_up(10.25)
    f.session.say("Всё одним куском.")
    f.gestures.key_down(16.0); f.gestures.key_up(16.05)
    f.gestures.key_down(16.2); f.gestures.key_up(16.25)
    f.done.wait(2)
    time.sleep(0.1)
    assert [t for t, _ in f.pasted] == ["Всё одним куском."]


def test_empty_session_pastes_nothing():
    f = make_flow()
    f.gestures.key_down(10.0); f.gestures.key_up(10.05)
    f.gestures.key_down(10.2); f.gestures.key_up(10.25)
    f.gestures.key_down(16.0); f.gestures.key_up(16.05)
    f.gestures.key_down(16.2); f.gestures.key_up(16.25)
    f.done.wait(2)
    time.sleep(0.1)
    assert f.pasted == []


def test_hold_outside_continuous_unchanged_after_a_session():
    f = make_flow()
    f.gestures.key_down(10.0); f.gestures.key_up(10.05)
    f.gestures.key_down(10.2); f.gestures.key_up(10.25)
    f.session.say("Сессия.")
    f.gestures.key_down(16.0); f.gestures.key_up(16.05)
    f.gestures.key_down(16.2); f.gestures.key_up(16.25)
    press = f.gestures.key_down(30.0); f.gestures.hold_timer_fired(press)
    f.session.say("Удержание.")
    f.gestures.key_up(31.0)
    assert [t for t, _ in wait_pasted(f, 2)] == ["Сессия.", " Удержание."]


def test_cut_point_is_marked_before_next_audio():
    """Слова после отпускания не попадают в уже отпущенный кусок, даже если рабочий поток занят."""
    f = make_flow()
    press = f.gestures.key_down(0.0); f.gestures.hold_timer_fired(press)
    f.session.say("раз")
    f.gestures.key_up(1.0)
    press = f.gestures.key_down(1.5); f.gestures.hold_timer_fired(press)
    f.session.say("два")
    f.gestures.key_up(12.0)
    assert [t for t, _ in wait_pasted(f, 2)] == ["раз", " два"]


def test_unconfirmed_paste_notifies_and_keeps_text(monkeypatch):
    kept = []
    monkeypatch.setattr("diktovka.paste_worker.PasteWorker._leave_in_clipboard", staticmethod(kept.append))
    f = make_flow(SimpleNamespace(ok=True, read_by_target=False, reason=""))
    press = f.gestures.key_down(0.0); f.gestures.hold_timer_fired(press)
    f.session.say("текст")
    f.gestures.key_up(1.0)
    wait_pasted(f, 1)
    f.done.wait(1)
    assert kept == ["текст"]
    assert any(NOT_CONFIRMED_TEXT in note for note in map(str, f.notes))


def test_empty_piece_pastes_nothing():
    f = make_flow()
    press = f.gestures.key_down(0.0); f.gestures.hold_timer_fired(press)
    f.gestures.key_up(1.0)
    f.done.wait(1)
    assert f.pasted == []
