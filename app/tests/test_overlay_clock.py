import pytest

from diktovka.overlay_clock import OverlayClock, format_elapsed


def test_format():
    assert format_elapsed(0) == "00:00"
    assert format_elapsed(72.9) == "01:12"
    assert format_elapsed(-3) == "00:00"


def test_clock_modes_and_reset():
    now = [100.0]
    clock = OverlayClock(lambda: now[0])
    clock.show("continuous")
    now[0] = 112.4
    assert clock.label() == "00:12"
    clock.show("continuous")          # тот же режим — не сбрасывает
    assert clock.label() == "00:12"
    clock.reset()                     # отрез
    now[0] = 115.0
    assert clock.label() == "00:02"
    clock.show("hold")                # смена режима — с нуля
    assert clock.label() == "00:00"
    with pytest.raises(ValueError):
        clock.show("other")
