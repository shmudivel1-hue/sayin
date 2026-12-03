"""Сторож залипшей записи: отпускание в окне администратора, отпускание мимо хука, предел длины."""
from diktovka.held_key_watchdog import MAX_HOLD_SEC, HeldKeyWatchdog, PressWatch


class FakeHook:
    def __init__(self, swallowed=False):
        self.key_is_down = True
        self.key_is_swallowed = swallowed
        self.released = 0

    def force_release(self):
        if not self.key_is_down:
            return False
        self.key_is_down = False
        self.released += 1
        return True


def make(hook, down=True, elevated=False):
    state = {"down": down, "elevated": elevated, "now": 0.0}
    dog = HeldKeyWatchdog(hook, lambda: state["down"], lambda: state["elevated"], clock=lambda: state["now"])
    return dog, state


def test_admin_window_in_front_ends_hold():
    hook = FakeHook()
    dog, state = make(hook)
    watch = dog.check_once(None)
    assert watch is not None and hook.released == 0
    state["elevated"], state["now"] = True, 1.0
    assert dog.check_once(watch) is None
    assert hook.released == 1


def test_key_up_unseen_needs_two_reads_after_seen_down():
    hook = FakeHook()
    dog, state = make(hook)
    watch = dog.check_once(None)            # видел зажатой
    state["down"] = False
    watch = dog.check_once(watch)
    assert hook.released == 0                # одно чтение «отпущена» — ещё не верим
    dog.check_once(watch)
    assert hook.released == 1


def test_async_state_never_seen_down_is_not_trusted():
    hook = FakeHook()
    dog, state = make(hook, down=False)
    watch = None
    for _ in range(10):
        watch = dog.check_once(watch)
    assert hook.released == 0


def test_swallowed_key_is_not_polled():
    hook = FakeHook(swallowed=True)
    calls = []
    dog = HeldKeyWatchdog(hook, lambda: calls.append(1) or False, lambda: False, clock=lambda: 0.0)
    watch = None
    for _ in range(5):
        watch = dog.check_once(watch)
    assert calls == [] and hook.released == 0


def test_max_hold_releases():
    watch = PressWatch(started_at=0.0)
    assert watch.reason_to_release(MAX_HOLD_SEC - 1, True, False) is None
    assert watch.reason_to_release(MAX_HOLD_SEC, True, False) == "max_hold"


def test_key_not_down_resets_watch():
    hook = FakeHook()
    hook.key_is_down = False
    dog, _ = make(hook)
    assert dog.check_once(PressWatch(0.0)) is None
