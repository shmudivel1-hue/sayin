"""Жесты клавиши диктовки без клавиатуры и часов (порт stand/mac_reference/test_right_option_gestures.py)."""
from diktovka.gestures import DictationGestures


def make():
    sent = []
    return DictationGestures(sent.append), sent


def tap(g, start, length=0.1):
    press = g.key_down(start)
    g.key_up(start + length)
    return press


def hold(g, start, length=1.0):
    press = g.key_down(start)
    g.hold_timer_fired(press)
    g.key_up(start + length)


def turn_continuous_on(g, start=10.0):
    tap(g, start)
    g.key_down(start + 0.3)
    g.key_up(start + 0.4)


# --- вне непрерывной ---

def test_press_opens_mic_early_and_returns_press_id_for_hold_timer():
    g, sent = make()
    assert g.key_down(10.0) == 1
    assert sent == ['mic_open']


def test_single_short_tap_outside_continuous_does_nothing_but_drops_mic():
    g, sent = make()
    tap(g, 10.0)
    assert sent == ['mic_open', 'mic_discard']


def test_hold_records_while_held_and_pastes_on_release():
    g, sent = make()
    hold(g, 10.0)
    assert sent == ['mic_open', 'hold_start', 'hold_end']


def test_double_tap_turns_continuous_on_and_second_release_is_silent():
    g, sent = make()
    tap(g, 10.0)
    assert g.key_down(10.3) is None
    g.key_up(10.4)
    assert sent == ['mic_open', 'mic_discard', 'continuous_on']
    assert g.continuous


def test_double_tap_threshold_is_measured_from_first_press_start():
    g, sent = make()
    tap(g, 10.0)
    g.key_down(10.45); g.key_up(10.5)
    assert sent[-1] == 'continuous_on'


def test_slow_second_tap_is_another_single_tap():
    g, sent = make()
    tap(g, 10.0)
    tap(g, 10.6)
    assert sent == ['mic_open', 'mic_discard', 'mic_open', 'mic_discard']
    assert not g.continuous


def test_hold_does_not_arm_double_tap():
    g, sent = make()
    hold(g, 10.0, length=0.3)
    tap(g, 10.4)
    assert sent == ['mic_open', 'hold_start', 'hold_end', 'mic_open', 'mic_discard']


def test_autorepeat_key_down_is_ignored():
    g, sent = make()
    press = g.key_down(10.0)
    assert g.key_down(10.05) is None
    assert g.key_down(10.1) is None
    g.hold_timer_fired(press)
    g.key_up(11.0)
    assert sent == ['mic_open', 'hold_start', 'hold_end']


def test_key_up_without_key_down_is_ignored():
    g, sent = make()
    g.key_up(10.0)
    assert sent == []


# --- аккорды (правый Ctrl + другая клавиша) ---

def test_fast_chord_like_ctrl_c_is_not_a_gesture():
    g, sent = make()
    press = g.key_down(10.0)
    g.other_key_down()
    g.hold_timer_fired(press)
    g.key_up(10.5)
    assert sent == ['mic_open', 'mic_discard']


def test_slow_chord_after_hold_started_cancels_recording_once():
    g, sent = make()
    press = g.key_down(10.0)
    g.hold_timer_fired(press)
    g.other_key_down()
    g.other_key_down()
    g.key_up(10.8)
    assert sent == ['mic_open', 'hold_start', 'mic_discard']


def test_chord_does_not_arm_double_tap():
    g, sent = make()
    g.key_down(10.0); g.other_key_down(); g.key_up(10.1)
    tap(g, 10.3)
    assert 'continuous_on' not in sent


def test_other_key_without_held_key_is_ignored():
    g, sent = make()
    g.other_key_down()
    tap(g, 10.0)
    assert sent == ['mic_open', 'mic_discard']


def test_stale_hold_timer_from_previous_press_is_ignored():
    g, sent = make()
    old = tap(g, 10.0)
    g.key_down(11.0)
    g.hold_timer_fired(old)
    g.key_up(11.1)
    assert 'hold_start' not in sent


def test_hold_timer_after_release_is_ignored():
    g, sent = make()
    press = tap(g, 10.0)
    g.hold_timer_fired(press)
    assert sent == ['mic_open', 'mic_discard']


# --- непрерывная запись ---

def test_in_continuous_single_tap_cuts_and_mic_is_not_reopened():
    g, sent = make()
    turn_continuous_on(g)
    sent.clear()
    tap(g, 12.0)
    assert sent == ['cut']
    assert g.continuous


def test_in_continuous_double_tap_cuts_then_turns_off_with_tail():
    g, sent = make()
    turn_continuous_on(g)
    sent.clear()
    tap(g, 12.0)
    g.key_down(12.3); g.key_up(12.4)
    assert sent == ['cut', 'continuous_off']
    assert not g.continuous


def test_in_continuous_hold_sends_piece_on_release():
    g, sent = make()
    turn_continuous_on(g)
    sent.clear()
    hold(g, 12.0, length=2.0)
    assert sent == ['cut']
    assert g.continuous


def test_in_continuous_hold_does_not_arm_double_tap():
    g, sent = make()
    turn_continuous_on(g)
    sent.clear()
    hold(g, 12.0, length=0.3)
    tap(g, 12.4)
    assert sent == ['cut', 'cut']
    assert g.continuous


def test_in_continuous_chord_sends_nothing():
    g, sent = make()
    turn_continuous_on(g)
    sent.clear()
    press = g.key_down(12.0)
    g.other_key_down()
    g.hold_timer_fired(press)
    g.key_up(12.5)
    assert sent == []
    assert g.continuous


def test_in_continuous_chord_during_hold_sends_nothing():
    g, sent = make()
    turn_continuous_on(g)
    sent.clear()
    press = g.key_down(12.0)
    g.hold_timer_fired(press)
    g.other_key_down()
    g.key_up(12.5)
    assert sent == []


def test_triple_tap_outside_is_on_then_cut():
    g, sent = make()
    for start in (10.0, 10.3, 10.6):
        tap(g, start)
    assert [s for s in sent if s not in ('mic_open', 'mic_discard')] == ['continuous_on', 'cut']


def test_quadruple_tap_is_on_then_off():
    g, sent = make()
    for start in (10.0, 10.3, 10.6, 10.9):
        tap(g, start)
    assert [s for s in sent if s not in ('mic_open', 'mic_discard')] == ['continuous_on', 'cut', 'continuous_off']
    assert not g.continuous


def test_after_continuous_off_next_tap_is_plain_single():
    g, sent = make()
    turn_continuous_on(g)
    tap(g, 12.0); g.key_down(12.3); g.key_up(12.4)
    sent.clear()
    tap(g, 14.0)
    assert sent == ['mic_open', 'mic_discard']


def test_continuous_on_fires_on_press_but_off_waits_for_release():
    g, sent = make()
    tap(g, 10.0)
    g.key_down(10.3)
    assert sent[-1] == 'continuous_on'
    g.key_up(10.4)
    tap(g, 12.0)
    sent.clear()
    g.key_down(12.3)
    assert sent == [] and g.continuous
    g.key_up(12.4)
    assert sent == ['continuous_off'] and not g.continuous


def test_hold_on_second_press_of_double_does_not_start_hold():
    g, sent = make()
    tap(g, 10.0)
    assert g.key_down(10.3) is None          # таймер удержания не заводится
    g.hold_timer_fired(g.press_id)
    g.key_up(11.5)
    assert sent == ['mic_open', 'mic_discard', 'continuous_on']
