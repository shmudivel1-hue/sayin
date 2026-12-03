"""Нажатия через SendInput по виртуальным кодам (не по символам → от раскладки не зависит).

Каждое наше событие помечено DIKTOVKA_INPUT_MARK — хук клавиши диктовки их пропускает.
"""
import ctypes

from . import win32_api as w

EXTENDED_KEYS = {w.VK_RCONTROL, w.VK_RMENU}


def key_event(vk: int, key_up: bool = False, mark: int = w.DIKTOVKA_INPUT_MARK) -> 'w.INPUT':
    flags = (w.KEYEVENTF_KEYUP if key_up else 0) | (w.KEYEVENTF_EXTENDEDKEY if vk in EXTENDED_KEYS else 0)
    event = w.INPUT(type=w.INPUT_KEYBOARD)
    event.u.ki = w.KEYBDINPUT(wVk=vk, wScan=0, dwFlags=flags, time=0, dwExtraInfo=mark)
    return event


def send_events(events: list) -> int:
    array = (w.INPUT * len(events))(*events)
    sent = w.user32.SendInput(len(events), array, ctypes.sizeof(w.INPUT))
    if sent != len(events):
        raise OSError(f'SendInput sent {sent}/{len(events)}, error {ctypes.get_last_error()}')
    return sent


def chord_events(modifier_vk: int, key_vk: int) -> list:
    return [key_event(modifier_vk), key_event(key_vk), key_event(key_vk, True), key_event(modifier_vk, True)]


def send_ctrl_v() -> None:
    send_events(chord_events(w.VK_CONTROL, w.VK_V))


def send_enter() -> None:
    send_events([key_event(w.VK_RETURN), key_event(w.VK_RETURN, True)])

