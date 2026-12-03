"""Хук клавиатуры + автомат жестов + таймер удержания — одной связкой.

GestureListener(key_name, emit): emit(command) получает команды DictationGestures
('mic_open', 'hold_start', 'cut', …) из потока обработчиков хука.
Используют tools/hook_probe.py и композитор приложения.
"""
import threading

from .gestures import HOLD_THRESHOLD_SEC, DictationGestures
from .held_key_watchdog import windows_watchdog
from .keyboard_hook import KeyboardHook


class GestureListener:
    def __init__(self, key_name: str, emit) -> None:
        self.gestures = DictationGestures(emit)
        self.hook = KeyboardHook(key_name, self._on_key_down, self.gestures.key_up,
                                 self.gestures.other_key_down)
        self.watchdog = windows_watchdog(self.hook)   # отпускание в окне администратора хук не видит

    def _on_key_down(self, now: float) -> None:
        press_id = self.gestures.key_down(now)
        if press_id is not None:
            timer = threading.Timer(HOLD_THRESHOLD_SEC, self.gestures.hold_timer_fired, (press_id,))
            timer.daemon = True
            timer.start()

    def start(self) -> None:
        self.hook.start()
        self.watchdog.start()

    def set_key(self, key_name: str) -> None:
        self.hook.set_key(key_name)

    def stop(self) -> None:
        self.watchdog.stop()
        self.hook.stop()
